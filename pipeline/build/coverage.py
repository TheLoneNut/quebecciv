"""Cellular coverage of the hexes, from the ministry's 9-1-1 coverage layers (`msp_couverture_cellulaire`).

A helper for the lens and the county column (not a builder). Each land hex is sampled at 19 points (its centre and two rings);
a point is covered, uncovered or unknown (outside every municipality: unorganized territory or water). A hex's coverage is
covered ÷ (covered + uncovered) over its known points, or None when none is known.
"""

from __future__ import annotations

import math

from ..core.geo import LambertConformal, MapProjection
from ..core.hexgrid import HexGrid
from ..core.rasterize import from_runs

LCC = dict(lat1=46.0, lat2=60.0, lat0=44.0, lon0=-68.5)  # EPSG:32198, the layers' projection (metres)
COVERED, UNCOVERED = 1, 2


class CoverageMap:
    def __init__(self, payload: dict):
        g = payload["grid"]
        self.x0, self.y0, self.cell, self.w, self.h = g["x0"], g["y0"], g["cell"], g["w"], g["h"]
        self.rows = from_runs(payload["runs"], self.w)

    def at(self, x: float, y: float) -> int:
        """0 unknown, 1 covered, 2 uncovered, for a point in EPSG:32198 metres."""
        c, r = int((x - self.x0) // self.cell), int((y - self.y0) // self.cell)
        return self.rows[r][c] if 0 <= r < self.h and 0 <= c < self.w else 0


def sample_offsets(radius: float) -> list[tuple[float, float]]:
    out = [(0.0, 0.0)]
    for k in range(6):
        a = math.radians(60 * k)
        out.append((0.45 * radius * math.cos(a), 0.45 * radius * math.sin(a)))
    for k in range(12):
        a = math.radians(30 * k)
        out.append((0.85 * radius * math.cos(a), 0.85 * radius * math.sin(a)))
    return out


def hex_counts(world: dict, cov: CoverageMap) -> tuple[list[int], list[int]]:
    """(covered, known) sample counts per hex (0 for water hexes)."""
    grid, proj, owner = HexGrid(**world["grid"]), MapProjection(**world["projection"]), world["owner"]
    lcc = LambertConformal(**LCC)
    offsets = sample_offsets(grid.radius)
    covered, known = [0] * grid.size, [0] * grid.size
    for i in range(grid.size):
        if owner[i] < 0:
            continue
        cx, cy = grid.center(*grid.col_row(i))
        for dx, dy in offsets:
            x, y = lcc(*proj.inverse(cx + dx, cy + dy))
            v = cov.at(x, y)
            if v:
                known[i] += 1
                covered[i] += v == COVERED
    return covered, known
