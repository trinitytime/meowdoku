#!/usr/bin/env python3
"""고양이(동물) 수도쿠 스크린샷 -> 그리드 -> 정답 -> 탭 좌표.

사용: python meowdoku.py screenshot.jpg   (stdout: {"n":9,"taps":[[x,y],...]})
의존성: Pillow 만 (Termux: pkg install python-pillow)
"""
import json
import sys
from dataclasses import dataclass
from statistics import median

from PIL import Image

EMPTY, CAT, BLOCK, MARK = 0, 1, 2, 3  # BLOCK=게임이 확인한 오답(주황 X), MARK=흰색 X
STEP = 4  # 스캔 간격(px). 순수 파이썬이라 폰에서도 빠르도록 성글게 훑는다.


@dataclass
class Grid:
    n: int
    region: list  # region[r][c] = 색 영역 id (0..n-1)
    state: list   # state[r][c] = EMPTY | CAT | BLOCK
    xs: list      # 열 중심 x (스샷 px)
    ys: list      # 행 중심 y (스샷 px)


# ---------- 이미지 분석 ----------

def _runs(flags, min_len):
    """bool 목록에서 True 구간 (시작, 끝) 인덱스 목록."""
    out, start = [], None
    for i, f in enumerate(flags + [False]):
        if f and start is None:
            start = i
        elif not f and start is not None:
            if i - start >= min_len:
                out.append((start, i - 1))
            start = None
    return out


def _saturated(p):
    return max(p[:3]) - min(p[:3]) > 40  # 타일은 채도가 높고 배경(크림/흰색)은 낮다


def _tile_runs(px, w, h):
    """타일이 놓인 행 구간, 열 구간(스샷 px). 첫 타일 행부터 시작한다."""
    ys = list(range(0, h, STEP))
    xs = list(range(0, w, STEP))
    row_f = [sum(_saturated(px[x, y]) for x in xs) / len(xs) > 0.4 for y in ys]
    # 헤더 고양이 머리(낮은 구간)를 버리려고 타일 높이(≈폭의 9%) 기준으로 거른다
    rows = [(ys[a], ys[b]) for a, b in _runs(row_f, int(0.06 * w / STEP))]
    return ys, xs, rows


def _header_count(px, w, board_top):
    """상단 고양이 머리 개수 = N."""
    y0, y1 = int(board_top - 0.055 * w), int(board_top - 0.03 * w)
    flags = []
    for x in range(0, w, 2):
        flags.append(any(max(abs(c - 255) for c in px[x, y][:3]) > 40
                         for y in range(y0, y1, 2)))
    return len(_runs(flags, int(0.015 * w / 2)))


def _patch(px, cx, cy, r=2):
    return [px[x, y][:3] for x in range(int(cx) - r, int(cx) + r + 1)
            for y in range(int(cy) - r, int(cy) + r + 1)]


def _bg_color(px, x0, y0, x1, y1):
    """타일 네 모서리 근처 색의 중앙값. 중앙의 마커/무늬를 피한다."""
    pix = []
    for fx in (0.15, 0.85):
        for fy in (0.15, 0.85):
            pix += _patch(px, x0 + (x1 - x0) * fx, y0 + (y1 - y0) * fy)
    return tuple(median(p[i] for p in pix) for i in range(3))


def _marker(px, x0, y0, x1, y1):
    """타일 중앙부에서 고양이(검정+흰색)/엑스(흰색)/없음 판별."""
    pix = [px[x, y][:3]
           for x in range(int(x0 + (x1 - x0) * .2), int(x0 + (x1 - x0) * .8), 2)
           for y in range(int(y0 + (y1 - y0) * .2), int(y0 + (y1 - y0) * .8), 2)]
    dark = sum(max(p) < 70 for p in pix) / len(pix)
    white = sum(min(p) > 235 for p in pix) / len(pix)
    # 주황 X = 게임이 "오답"이라고 알려준 칸 (252,106,46). 타일 색(B>=90)과 구분됨
    orange = sum(p[0] > 235 and 90 < p[1] < 125 and p[2] < 75 for p in pix) / len(pix)
    if dark > 0.04:
        return CAT
    if orange > 0.04:
        return BLOCK
    # 흰색 X는 플레이어/매크로가 한 번 탭해 찍은 표시일 수 있어 오답일 수도 있다 -> 제약으로 쓰지 않는다
    return MARK if white > 0.04 else EMPTY


def _cluster(colors, thresh=30):
    """색을 그리디하게 묶어 영역 id 부여 (처음 등장한 순서)."""
    centers, ids = [], []
    for c in colors:
        for i, m in enumerate(centers):
            if sum((a - b) ** 2 for a, b in zip(c, m)) < thresh ** 2:
                ids.append(i)
                break
        else:
            centers.append(c)
            ids.append(len(centers) - 1)
    return ids, len(centers)


def read_grid(path):
    """함수 1: 스크린샷 -> Grid (크기, 색 영역, 고양이/불가 상태, 셀 중심 좌표)."""
    img = Image.open(path).convert("RGB")
    w, h = img.size
    px = img.load()

    ys, xs, rows = _tile_runs(px, w, h)
    if not rows:
        raise ValueError("그리드를 찾지 못함")
    n = _header_count(px, w, rows[0][0])
    rows = rows[:n]
    if len(rows) != n:
        raise ValueError(f"헤더는 {n}칸인데 타일 행은 {len(rows)}개")

    top, bottom = rows[0][0], rows[-1][1]
    col_f = [sum(_saturated(px[x, y]) for y in range(top, bottom, STEP))
             / ((bottom - top) / STEP) > 0.4 for x in xs]
    cols = [(xs[a], xs[b]) for a, b in _runs(col_f, 3)]
    if len(cols) != n:
        raise ValueError(f"헤더는 {n}칸인데 타일 열은 {len(cols)}개")

    bgs, state = [], []
    for (ya, yb) in rows:
        state.append([])
        for (xa, xb) in cols:
            bgs.append(_bg_color(px, xa, ya, xb, yb))
            state[-1].append(_marker(px, xa, ya, xb, yb))
    ids, k = _cluster(bgs)
    if k != n:
        raise ValueError(f"색 영역이 {k}개 (기대 {n})")
    region = [ids[r * n:(r + 1) * n] for r in range(n)]
    return Grid(n, region, state,
                [(a + b) // 2 for a, b in cols], [(a + b) // 2 for a, b in rows])


# ---------- 풀이 ----------

def solve(grid):
    """함수 2: 고양이가 놓일 모든 (행, 열) 반환(이미 놓인 것 포함). 해가 없으면 None."""
    n, reg, st = grid.n, grid.region, grid.state
    cols, used = [], set()

    def ok(r, c):
        return (st[r][c] != BLOCK and c not in cols and reg[r][c] not in used
                and not (cols and abs(c - cols[-1]) <= 1))

    def go(r):
        if r == n:
            return True
        given = [c for c in range(n) if st[r][c] == CAT]
        for c in (given or range(n)):
            if ok(r, c):
                cols.append(c)
                used.add(reg[r][c])
                if go(r + 1):
                    return True
                cols.pop()
                used.discard(reg[r][c])
        return False

    return list(enumerate(cols)) if go(0) else None


def to_pixels(grid, cells):
    """함수 3: (행, 열) 목록 -> 아직 놓이지 않은 칸의 스샷 해상도 (x, y) 목록."""
    return [(grid.xs[c], grid.ys[r]) for r, c in cells if grid.state[r][c] != CAT]


if __name__ == "__main__":
    g = read_grid(sys.argv[1])
    cells = solve(g)
    if cells is None:
        sys.exit("해 없음")
    print(json.dumps({"n": g.n, "taps": to_pixels(g, cells)}))
