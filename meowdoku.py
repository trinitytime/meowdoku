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


def _tiles(flags, coords):
    """True 구간 중 '길이가 비슷한 구간이 가장 길게 이어진 묶음' = 타일 행/열.
    헤더 고양이, 광고 같은 단독 구간은 길이가 달라 자연히 빠진다."""
    runs = [(coords[a], coords[b]) for a, b in _runs(flags, 1)]
    best = []
    for i, (s0, e0) in enumerate(runs):
        chain = [runs[i]]
        for r in runs[i + 1:]:
            if abs((r[1] - r[0]) - (e0 - s0)) > 0.25 * (e0 - s0):
                break
            chain.append(r)
        if len(chain) > len(best):
            best = chain
    return best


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


ORANGE_X = (252, 106, 46)


def _marker(px, x0, y0, x1, y1, bg):
    """타일 중앙부에서 고양이(검정+흰색)/엑스(흰색)/없음 판별."""
    pix = [px[x, y][:3]
           for x in range(int(x0 + (x1 - x0) * .2), int(x0 + (x1 - x0) * .8), 2)
           for y in range(int(y0 + (y1 - y0) * .2), int(y0 + (y1 - y0) * .8), 2)]
    dark = sum(max(p) < 70 for p in pix) / len(pix)
    white = sum(min(p) > 235 for p in pix) / len(pix)
    # 주황 X = 게임이 "오답"이라고 알려준 칸. 타일 색이 주황 X와 비슷하면(빨강-주황 타일)
    # 색으로 구분이 안 되므로 판별하지 않는다. shortcut: 그 타일 위의 주황 X는 못 본다
    far = sum((a - b) ** 2 for a, b in zip(bg, ORANGE_X)) > 40 ** 2
    orange = far and sum(p[0] > 235 and 90 < p[1] < 125 and p[2] < 75 for p in pix) / len(pix)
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

    # 헤더는 보지 않고 그리드에서 직접 칸 수를 센다 (행/열 모두 같아야 함)
    ys, xs = list(range(0, h, STEP)), list(range(0, w, STEP))
    rows = _tiles([sum(_saturated(px[x, y]) for x in xs) / len(xs) > 0.1 for y in ys], ys)
    if len(rows) < 3:
        raise ValueError("그리드를 찾지 못함")
    top, bottom = rows[0][0], rows[-1][1]
    ny = max(1, (bottom - top) // STEP)
    cols = _tiles([sum(_saturated(px[x, y]) for y in range(top, bottom, STEP)) / ny > 0.1
                   for x in xs], xs)
    n = len(rows)
    if len(cols) != n:
        raise ValueError(f"타일 행 {n}개, 열 {len(cols)}개")

    bgs, state = [], []
    for (ya, yb) in rows:
        state.append([])
        for (xa, xb) in cols:
            bg = _bg_color(px, xa, ya, xb, yb)
            bgs.append(bg)
            state[-1].append(_marker(px, xa, ya, xb, yb, bg))
    ids, k = _cluster(bgs)
    if k != n:
        raise ValueError(f"색 영역이 {k}개 (타일은 {n}x{n})")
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
