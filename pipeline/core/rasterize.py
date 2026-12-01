"""Even-odd polygon filling onto a regular grid, standard library only.

A grid cell is filled when its centre is inside a polygon (outer ring minus holes). Built for the coverage maps of Quebec's
civil security ministry: a few million vertices become a one-kilometre mask that the builders can sample in microseconds.

  fill(polygons, x0, y0, cell, w, h) → list of h bytearrays (row 0 = lowest y), 1 where a polygon covers the cell centre
  runs(rows) → [[start, length, start, length, ...] per row]        a compact form for the interim JSON
  from_runs(runs, w) → list of bytearrays                           the inverse
  A polygon is a list of rings; a ring is a list of (x, y) points (closed or not).
"""

from __future__ import annotations

import math


def fill(polygons, x0: float, y0: float, cell: float, w: int, h: int, value: int = 1, rows: list[bytearray] | None = None) -> list[bytearray]:
    rows = rows if rows is not None else [bytearray(w) for _ in range(h)]
    ceil = math.ceil
    for rings in polygons:
        crossings: dict[int, list[float]] = {}
        for ring in rings:
            n = len(ring)
            if n < 3:
                continue
            xa, ya = ring[-1]  # the closing edge is implicit, a repeated last point only adds a zero-length edge
            for xb, yb in ring:
                if ya != yb:
                    if ya < yb:
                        lo_x, lo_y, hi_x, hi_y = xa, ya, xb, yb
                    else:
                        lo_x, lo_y, hi_x, hi_y = xb, yb, xa, ya
                    # rows whose centre y satisfies lo_y <= centre < hi_y
                    r0 = ceil((lo_y - y0) / cell - 0.5)
                    r1 = ceil((hi_y - y0) / cell - 0.5)
                    if r0 < 0:
                        r0 = 0
                    if r1 > h:
                        r1 = h
                    if r0 < r1:
                        slope = (hi_x - lo_x) / (hi_y - lo_y)
                        for r in range(r0, r1):
                            crossings.setdefault(r, []).append(lo_x + (y0 + (r + 0.5) * cell - lo_y) * slope)
                xa, ya = xb, yb
        for r, xs in crossings.items():
            xs.sort()
            row = rows[r]
            for k in range(0, len(xs) - 1, 2):
                c0 = max(0, ceil((xs[k] - x0) / cell - 0.5))
                c1 = min(w, ceil((xs[k + 1] - x0) / cell - 0.5))
                if c0 < c1:
                    row[c0:c1] = bytes([value]) * (c1 - c0)
    return rows


def runs(rows: list[bytearray]) -> list[list[int]]:
    out = []
    for row in rows:
        r, i, n = [], 0, len(row)
        while i < n:
            if row[i]:
                j = i
                while j < n and row[j] == row[i]:
                    j += 1
                r += [i, j - i, row[i]]
                i = j
            else:
                i += 1
        out.append(r)
    return out


def from_runs(rr: list[list[int]], w: int) -> list[bytearray]:
    rows = []
    for r in rr:
        row = bytearray(w)
        for k in range(0, len(r), 3):
            row[r[k] : r[k] + r[k + 1]] = bytes([r[k + 2]]) * r[k + 1]
        rows.append(row)
    return rows
