"""Where a site is on the map: lon/lat → (x, y, land cell) and the MRC, city and region that hold it.

Shared by the builders that place point sites (infrastructure, wonders, resources). A site is put on the land cell at its
point, or the nearest land cell within `rings` hexes (ports on bays, islands too small for a hex); x/y stay the true
position unless the point is not inside the chosen hex (see `settle`).
"""

from __future__ import annotations

import json
import math
from collections import Counter

from ..core.geo import MapProjection, Shape, ShapeIndex
from ..core.hexgrid import HexGrid
from ..core.paths import WEB_DATA
from ..core.store import load_interim

SITE_RINGS = 2


class Locator:
    def __init__(self, world: dict):
        self.world = world
        self.proj = MapProjection(**world["projection"])
        self.grid = HexGrid(**world["grid"])
        self.owner, self.county, self.geoids = world["owner"], world["county"], world["counties"]
        bounds = load_interim("statcan_boundaries")
        abbr_of = {s["fips"]: s["abbr"] for s in bounds["states"]}
        self.abbrs = [abbr_of.get(f) for f in world["states"]]
        self.abbr_by_fips = abbr_of
        keep = set(self.geoids)
        self.county_ids, shapes = [], []
        for c in bounds["counties"]:
            if c["geoid"] in keep:
                self.county_ids.append(c["geoid"])
                shapes.append(Shape([[self.proj(lon, lat) for lon, lat in ring] for ring in c["rings"]]))
        self.county_index = ShapeIndex(shapes, 100.0)
        cities = json.loads((WEB_DATA / "cities.json").read_text(encoding="utf-8"))
        by_mrc: dict[str, Counter] = {}
        for c in cities:
            for cell in c["footprint"]:
                k = self.county[cell]
                if k >= 0:
                    by_mrc.setdefault(self.geoids[k], Counter())[c["id"]] += 1
        self.cbsa_of = {g: cnt.most_common(1)[0][0] for g, cnt in by_mrc.items()}

    def land_cell(self, x: float, y: float, rings: int = SITE_RINGS) -> int:
        """The land cell at x/y, else the nearest land cell within `rings` rings; -1 if none."""
        grid, owner = self.grid, self.owner
        cell = grid.cell_at(x, y)
        if cell < 0:
            return -1
        if owner[cell] >= 0:
            return cell
        seen, frontier = {cell}, [cell]
        for _ in range(rings):
            ring = list(dict.fromkeys(n for c in frontier for n in grid.neighbours(c) if n not in seen))
            seen.update(ring)
            land = [n for n in ring if owner[n] >= 0]
            if land:
                return min(land, key=lambda n: math.dist(grid.center(*grid.col_row(n)), (x, y)))
            frontier = ring
        return -1

    def county_at(self, x: float, y: float, cell: int | None = None) -> str | None:
        k = self.county_index.locate(x, y)
        if k >= 0:
            return self.county_ids[k]
        if cell is not None and cell >= 0 and self.county[cell] >= 0:  # just offshore: the hex's MRC
            return self.geoids[self.county[cell]]
        return None

    def settle(self, x: float, y: float, cell: int) -> tuple[float, float]:
        """Rounded x/y, moved to the cell centre when the point is not inside its cell (snapped offshore sites)."""
        x, y = round(x, 1), round(y, 1)
        if self.grid.cell_at(x, y) != cell:
            x, y = (round(v, 1) for v in self.grid.center(*self.grid.col_row(cell)))
        return x, y

    def place(self, lon: float | None, lat: float | None, rings: int = SITE_RINGS) -> dict | None:
        """{x, y, cell, county, cbsa, state} for a point, or None when it is not on or near Quebec land."""
        if lon is None or lat is None:
            return None
        x, y = self.proj(lon, lat)
        cell = self.land_cell(x, y, rings)
        if cell < 0:
            return None
        county = self.county_at(x, y, cell)
        xs, ys = self.settle(x, y, cell)
        return {"x": xs, "y": ys, "cell": cell, "county": county, "cbsa": self.cbsa_of.get(county) if county else None,
                "state": self.abbrs[self.owner[cell]]}

    def shape(self, rings) -> Shape:
        return Shape([[self.proj(lon, lat) for lon, lat in r] for r in rings])

    def covered_cells(self, shapes: list[Shape]) -> list[int]:
        """Land cells whose centre lies inside any of the shapes."""
        g, out = self.grid, set()
        dy = 1.5 * g.radius
        for s in shapes:
            x0, y0, x1, y1 = s.bbox
            for row in range(max(0, int(y0 / dy) - 1), min(g.rows, int(y1 / dy) + 2)):
                for col in range(g.cols):
                    cx, cy = g.center(col, row)
                    if x0 <= cx <= x1 and y0 <= cy <= y1 and s.contains(cx, cy):
                        idx = g.index(col, row)
                        if self.owner[idx] >= 0:
                            out.add(idx)
        return sorted(out)
