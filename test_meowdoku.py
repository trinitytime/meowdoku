"""python test_meowdoku.py  (스샷이 같은 폴더에 있어야 함)"""
import glob
import os

from meowdoku import CAT, BLOCK, read_grid, solve, to_pixels

HERE = os.path.dirname(os.path.abspath(__file__))
EMPTY_SHOT = os.path.join(HERE, "signal-2026-11-29-11-50-16-463_002.jpg")
MARKED_SHOT = os.path.join(HERE, "signal-2026-11-29-12-06-58-477_002.jpg")


def check_valid(g, cells):
    n = g.n
    assert len(cells) == n
    assert sorted(r for r, _ in cells) == list(range(n))
    assert sorted(c for _, c in cells) == list(range(n))
    assert len({g.region[r][c] for r, c in cells}) == n
    for (r1, c1), (r2, c2) in zip(cells, cells[1:]):
        assert abs(c1 - c2) > 1, "인접"
    for r, c in cells:
        assert g.state[r][c] != BLOCK


g = read_grid(EMPTY_SHOT)
assert g.n == 9 and all(s != CAT and s != BLOCK for row in g.state for s in row)
cells = solve(g)
check_valid(g, cells)
print("빈 판:", cells, to_pixels(g, cells)[:2])

g = read_grid(MARKED_SHOT)
cats = sorted((r, c) for r in range(g.n) for c in range(g.n) if g.state[r][c] == CAT)
assert cats == [(5, 8), (6, 5), (8, 4)], cats
cells = solve(g)
check_valid(g, cells)
assert len(to_pixels(g, cells)) == g.n - 3
print("진행 중 판:", cells)
g = read_grid(os.path.join(HERE, "v01.jpg"))
blocked = {(r, c) for r in range(g.n) for c in range(g.n) if g.state[r][c] == BLOCK}
assert blocked == {(0, 8), (4, 4)}, blocked  # 주황 X만 제약
cells = solve(g)
check_valid(g, cells)
assert cells == [(0, 4), (1, 2), (2, 5), (3, 3), (4, 7), (5, 0), (6, 6), (7, 8), (8, 1)]
g = read_grid(os.path.join(HERE, "v02.jpg"))  # (5,0)에 흰색 X가 있어도 해가 나와야 함
assert sorted((r, c) for r in range(g.n) for c in range(g.n) if g.state[r][c] == CAT) == [(6, 6), (7, 8), (8, 1)]
cells = solve(g)
assert cells == [(0, 4), (1, 2), (2, 5), (3, 3), (4, 7), (5, 0), (6, 6), (7, 8), (8, 1)]
assert len(to_pixels(g, cells)) == 6
print("OK")
