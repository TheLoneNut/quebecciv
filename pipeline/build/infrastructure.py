"""infrastructure.json: roads, railways, ports and airports of Quebec (Transports Québec open data).

Lines are never shipped as polylines. Each line is sampled every SAMPLE_KM along its length, each sample is mapped to
its hex, repeats in a row are dropped, a cell whose neighbours on the line already touch is dropped (the line only
clipped its corner; this keeps a road along a row boundary from zigzagging), and every step between two cells becomes a
link between neighbouring cells (a step that skips cells is filled with a hex line walk). The browser draws a link as a
road or rail segment from hex centre to hex centre.

A sample that falls in a water or foreign hex touching Quebec land is moved onto the nearest of those land hexes (the
ragged coasts of the Côte-Nord and the Gaspésie put the road in a hex that is mostly sea, next to the land hex that holds
the shore). A line then only keeps the links between Quebec land cells, plus the bridges: a stretch of up to MAX_BRIDGE non-land cells (a
water or foreign hex that the line really crosses: a bridge, a causeway, a coast road whose hex counts as water) that has
Quebec land at both ends. A longer stretch, or one with land on one side only (a line leaving the province), is dropped.

Junctions: a line that ends as a dead end within WELD_KM of another line (an interchange whose ramps are not drawn, a route
ending on a highway) is joined to that line when its nearest cell is at most WELD_HEXES hexes away, so the two do not stop
one hex short of each other.

Roads: every active autoroute (class 0) and national route (class 1) of the ministry's RTSS network; a national-route
link that already carries an autoroute is dropped. Rail: operating main tracks; tier 0 = essential or important
sections and any passenger line, tier 1 = the others. Ports: every installation with a commercial, industrial,
regional-distribution or ferry vocation, or a federal designation. Airports: the ministry's "airport" infrastructure
type (aerodromes, heliports and seaplane bases are left out). There is no traffic data: `tons`, `enplanements` and the
like are absent, never 0. A site's `cell` is the land cell at its point, or the nearest one up to SITE_RINGS hexes away
(ports on bays and rivers); x/y stay the true position.
"""

from __future__ import annotations

import json
import math
from collections import Counter, defaultdict
from pathlib import Path

from ..core.geo import MapProjection
from ..core.hexgrid import HexGrid
from ..core.paths import WEB_DATA
from ..core.store import load_interim, load_interim_payload, write_web

REQUIRES = ["_world", "mtq_roads", "mtq_rail", "mtq_ports", "mtq_airports", "statcan_boundaries", "cities.json"]
PRODUCES = ["infrastructure.json"]

SAMPLE_KM = 4.0
MAX_BRIDGE = 3  # non-land cells a road or track may cross between two land cells
WELD_KM = 20.0  # a line's end this close to another line (about one hex and a bit) is a junction the data left out
WELD_HEXES = 2  # ... and is joined to it when the other line's nearest cell is at most this many hexes away
SITE_RINGS = 2
ROAD_CLASSES = [{"id": "autoroute", "name": "Autoroute"}, {"id": "nationale", "name": "Route nationale"}]
RAIL_TIERS = [{"id": "main", "name": "Voie principale"}, {"id": "secondary", "name": "Voie secondaire"}]
HUBS = {"M": "Aéroport majeur", "N": "Autre aéroport"}
PORT_VOCATIONS = {"Commercial", "Industriel", "Distribution région", "Traverse"}

RULES = {
    "roads": "Réseau routier supérieur (RTSS) du ministère des Transports, échantillonné tous les 4 km et ramené à des "
             "liens entre centres d'hexagones. Classe 0 : toutes les autoroutes actives. Classe 1 : les routes "
             "nationales actives, là où aucune autoroute ne relie déjà les deux mêmes hexagones. Un pont ou une route "
             "côtière qui traverse jusqu'à 3 hexagones d'eau entre deux hexagones de terre reste tracé.",
    "rail": "Voies principales en exploitation du réseau ferroviaire du Québec, échantillonnées tous les 4 km. "
            "Voie principale : tronçons essentiels ou importants et toute ligne de voyageurs; voie secondaire : les "
            "autres. Aucune donnée d'exploitant ni de trafic n'est tracée sur la carte.",
    "ports": "Installations portuaires de vocation commerciale, industrielle, de distribution en région ou de traverse, "
             "et celles qui ont une désignation fédérale. Le tonnage n'est pas publié en données ouvertes : la "
             "carte ne classe pas les ports.",
    "airports": "Les aéroports du ministère des Transports (les aérodromes, hydroaérodromes et héliports sont exclus). "
                "« Majeur » est la classification cartographique du ministère. Aucune donnée de passagers.",
}


# ------------------------------------------------------------------ hex helpers


def _axial(grid: HexGrid, cell: int) -> tuple[int, int]:
    col, row = grid.col_row(cell)
    return col - (row - (row & 1)) // 2, row


def _from_axial(grid: HexGrid, q: int, r: int) -> int:
    col = q + (r - (r & 1)) // 2
    if 0 <= col < grid.cols and 0 <= r < grid.rows:
        return grid.index(col, r)
    return -1


def hex_distance(grid: HexGrid, a: int, b: int) -> int:
    (q1, r1), (q2, r2) = _axial(grid, a), _axial(grid, b)
    return (abs(q1 - q2) + abs(r1 - r2) + abs((q1 + r1) - (q2 + r2))) // 2


def hex_walk(grid: HexGrid, a: int, b: int) -> list[int]:
    """Cells on the hex line from a to b, both included (cube lerp with a tiny nudge to break ties)."""
    n = hex_distance(grid, a, b)
    if n <= 1:
        return [a, b] if a != b else [a]
    (q1, r1), (q2, r2) = _axial(grid, a), _axial(grid, b)
    out = []
    for i in range(n + 1):
        t = i / n
        x = q1 + (q2 - q1) * t + 1e-6
        z = r1 + (r2 - r1) * t + 1e-6
        y = -x - z
        rx, ry, rz = round(x), round(y), round(z)
        dx, dy, dz = abs(rx - x), abs(ry - y), abs(rz - z)
        if dx > dy and dx > dz:
            rx = -ry - rz
        elif dy <= dz:
            rz = -rx - ry
        c = _from_axial(grid, rx, rz)
        if c >= 0 and (not out or out[-1] != c):
            out.append(c)
    return out


def snap_to_land(grid: HexGrid, owner: list[int]):
    """snap(cell, x, y) → the cell itself when it is Quebec land, else the neighbouring land cell whose centre is nearest to the
    point (the cell itself when no neighbour is land)."""
    def snap(c: int, x: float, y: float) -> int:
        if owner[c] >= 0:
            return c
        land = [n for n in grid.neighbours(c) if owner[n] >= 0]
        return min(land, key=lambda n: math.dist(grid.center(*grid.col_row(n)), (x, y))) if land else c
    return snap


def sample_cells(grid: HexGrid, pts: list[tuple[float, float]], keep=None, snap=None) -> list[list[int]]:
    """Runs of distinct consecutive cells along a projected line, sampled every SAMPLE_KM (`snap` may move a sample's cell)."""
    runs, run = [], []

    def add(x, y):
        nonlocal run
        if keep is not None and not keep(x, y):
            if len(run) > 1:
                runs.append(run)
            run = []
            return
        c = grid.cell_at(x, y)
        if c < 0:
            return
        if snap is not None:
            c = snap(c, x, y)
        if not run or run[-1] != c:
            run.append(c)

    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        steps = max(1, math.ceil(math.hypot(x1 - x0, y1 - y0) / SAMPLE_KM))
        for i in range(steps):
            t = i / steps
            add(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t)
    if pts:
        add(*pts[-1])
    if len(run) > 1:
        runs.append(run)
    return runs


def straighten(grid: HexGrid, run: list[int]) -> list[int]:
    """Drop detour cells: where the cells before and after a cell are neighbours themselves, the line only clipped
    that cell's corner. Without this, a road running along a row boundary zigzags between two rows."""
    out = []
    for c in run:
        while len(out) >= 2 and c in grid.neighbours(out[-2]):
            out.pop()
        if not out or out[-1] != c:
            out.append(c)
    return out


def links_of(grid: HexGrid, run: list[int], owner: list[int] | None = None) -> list[tuple[int, int]]:
    """The links of a run of cells, each as (low, high). With `owner`, only the links between land cells and the bridges
    over up to MAX_BRIDGE non-land cells are kept (see the module docstring)."""
    pairs = []
    run = straighten(grid, [c for path in ([run[0]], *(hex_walk(grid, a, b)[1:] for a, b in zip(run, run[1:])))
                            for c in path])
    for a, b in zip(run, run[1:]):
        path = hex_walk(grid, a, b)
        for u, v in zip(path, path[1:]):
            if u != v:
                pairs.append((u, v))
    if owner is not None:
        pairs = _bridged(pairs, owner)
    return [(u, v) if u < v else (v, u) for u, v in pairs]


def _bridged(pairs: list[tuple[int, int]], owner: list[int]) -> list[tuple[int, int]]:
    """Keep the links of an ordered path that join land cells or cross a short non-land stretch between land cells."""
    if not pairs:
        return []
    seq = [pairs[0][0]] + [v for _, v in pairs]
    keep = [False] * len(pairs)  # keep[i]: the link seq[i] → seq[i + 1]
    i, n = 0, len(seq)
    while i < n:
        if owner[seq[i]] >= 0:
            if i + 1 < n and owner[seq[i + 1]] >= 0:
                keep[i] = True
            i += 1
            continue
        j = i
        while j < n and owner[seq[j]] < 0:
            j += 1
        if i > 0 and j < n and j - i <= MAX_BRIDGE:  # land before and after, and a short stretch between
            for k in range(i - 1, j):
                keep[k] = True
        i = j
    return [p for p, k in zip(pairs, keep) if k]


# ------------------------------------------------------------------ roads and rail


def _point_segment(px, py, x0, y0, x1, y1):
    """(distance, nearest x, nearest y) from a point to a segment."""
    dx, dy = x1 - x0, y1 - y0
    length = dx * dx + dy * dy
    t = 0.0 if length == 0 else max(0.0, min(1.0, ((px - x0) * dx + (py - y0) * dy) / length))
    qx, qy = x0 + t * dx, y0 + t * dy
    return math.hypot(px - qx, py - qy), qx, qy


def weld(grid: HexGrid, owner, snap, items, feat_cells, links) -> list[tuple[int, int, int]]:
    """Extra (a, b, item) links where a line ends within WELD_KM of another line without a link that joins them.

    A line's end that is a dead end of the link graph (at most one link) and lies within WELD_KM of another item's line is
    joined to that item's nearest cell, if it is at most WELD_HEXES hexes away: the junction (an interchange whose ramps are not
    drawn, a route ending on a highway) falls in the hex beside the highway's, so the two lines stopped one hex short."""
    deg = Counter()
    on_cell: dict[int, set[int]] = defaultdict(set)  # the items whose links touch a cell
    for (a, b), fis in links.items():
        deg[a] += 1
        deg[b] += 1
        on_cell[a].update(fis)
        on_cell[b].update(fis)
    index = defaultdict(list)  # 5 km buckets of segments
    B = 5.0
    for fi, it in enumerate(items):
        for pts in it["lines"]:
            for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
                seg = (fi, x0, y0, x1, y1)
                for gx in range(int(min(x0, x1) // B), int(max(x0, x1) // B) + 1):
                    for gy in range(int(min(y0, y1) // B), int(max(y0, y1) // B) + 1):
                        index[(gx, gy)].append(seg)
    extra = []
    for fi, it in enumerate(items):
        for pts in it["lines"]:
            for ex, ey in (pts[0], pts[-1]):
                c = grid.cell_at(ex, ey)
                if c < 0:
                    continue
                d = snap(c, ex, ey)
                if owner[d] < 0 or deg[d] >= 2:
                    continue
                # another road within WELD_KM of the end: not the same road's other segments or carriageway, and not a line that
                # already reaches this hex
                close, seen = False, set()
                reach = math.ceil(WELD_KM / B)
                for gx in range(int(ex // B) - reach, int(ex // B) + reach + 1):
                    for gy in range(int(ey // B) - reach, int(ey // B) + reach + 1):
                        for seg in index.get((gx, gy), ()):
                            fj = seg[0]
                            if fj == fi or id(seg) in seen or d in feat_cells.get(fj, ()):
                                continue
                            seen.add(id(seg))
                            if it.get("group") is not None and items[fj].get("group") == it["group"]:
                                continue
                            if _point_segment(ex, ey, *seg[1:])[0] <= WELD_KM:
                                close = True
                if not close:
                    continue
                # the cell to join: a cell of the link graph within WELD_HEXES hexes, nearest to the end, that only other roads use
                near = [t for t in on_cell if t != d and hex_distance(grid, d, t) <= WELD_HEXES
                        and all(items[fj].get("group") is None or items[fj].get("group") != it.get("group") for fj in on_cell[t])
                        and math.dist(grid.center(*grid.col_row(t)), (ex, ey)) <= WELD_KM + grid.radius]
                if not near:
                    continue
                t = min(near, key=lambda t: math.dist(grid.center(*grid.col_row(t)), (ex, ey)))
                path = hex_walk(grid, d, t)
                pairs = [(u, v) for u, v in zip(path, path[1:]) if u != v]
                for u, v in _bridged(pairs, owner):
                    extra.append((min(u, v), max(u, v), fi))
                    deg[u] += 1
                    deg[v] += 1
    return extra


def _network(grid, owner, items) -> dict[tuple[int, int], list[int]]:
    """{(a, b): [indices of the items whose line makes that link]} for the items {value, name, lines (projected)}."""
    snap = snap_to_land(grid, owner)
    links: dict[tuple[int, int], list[int]] = defaultdict(list)
    feat_cells: dict[int, set[int]] = defaultdict(set)
    for fi, it in enumerate(items):
        for pts in it["lines"]:
            for run in sample_cells(grid, pts, snap=snap):
                for a, b in links_of(grid, run, owner):
                    links[(a, b)].append(fi)
                    feat_cells[fi].update((a, b))
    for a, b, fi in weld(grid, owner, snap, items, feat_cells, links):
        links[(a, b)].append(fi)
    return links


def build_roads(grid, proj, owner, roads):
    items = []
    for f in roads:
        cls = f["class"]
        name = None if f["route"] is None else (f"A-{f['route']}" if cls == 0 else f"R-{f['route']}")
        items.append({"value": cls, "name": name, "group": f["route"],
                      "lines": [[proj(lon, lat) for lon, lat in line] for line in f["lines"]]})
    out = []
    for (a, b), fis in sorted(_network(grid, owner, items).items()):
        cls = min(items[fi]["value"] for fi in fis)
        names = Counter(items[fi]["name"] for fi in fis if items[fi]["value"] == cls and items[fi]["name"])
        out.append([a, b, cls, min(names, key=_route_key) if names else None])
    return out


def _route_key(name: str) -> tuple:
    digits = "".join(ch for ch in name if ch.isdigit())
    return (len(digits) or 9, int(digits) if digits else 999, name)


def build_rail(grid, proj, owner, rail):
    items = [{"value": f["tier"], "name": None, "group": None, "lines": [[proj(lon, lat) for lon, lat in line] for line in f["lines"]]} for f in rail]
    return [[a, b, min(items[fi]["value"] for fi in fis)] for (a, b), fis in sorted(_network(grid, owner, items).items())]


# ------------------------------------------------------------------ sites


class Locator:
    def __init__(self, world, grid, proj):
        self.grid, self.proj = grid, proj
        self.owner, self.county, self.geoids = world["owner"], world["county"], world["counties"]
        bounds = load_interim("statcan_boundaries")["states"]
        abbr_of = {s["fips"]: s["abbr"] for s in bounds}
        self.abbrs = [abbr_of.get(f) for f in world["states"]]
        cities = {c["id"]: c for c in json.loads((WEB_DATA / "cities.json").read_text(encoding="utf-8"))}
        by_mrc: dict[str, Counter] = {}
        for cid, c in cities.items():
            for cell in c["footprint"]:
                k = self.county[cell]
                if k >= 0:
                    by_mrc.setdefault(self.geoids[k], Counter())[cid] += 1
        self.cbsa_of = {g: cnt.most_common(1)[0][0] for g, cnt in by_mrc.items()}

    def land_cell(self, x, y, rings=SITE_RINGS) -> int:
        grid, owner = self.grid, self.owner
        cell = grid.cell_at(x, y)
        if cell < 0:
            return -1
        if owner[cell] >= 0:
            return cell
        seen, frontier = {cell}, [cell]
        for _ in range(rings):
            ring = [n for c in frontier for n in grid.neighbours(c) if n not in seen]
            ring = list(dict.fromkeys(ring))
            seen.update(ring)
            land = [n for n in ring if owner[n] >= 0]
            if land:
                return min(land, key=lambda n: math.dist(grid.center(*grid.col_row(n)), (x, y)))
            frontier = ring
        return -1

    def place(self, lon, lat) -> dict | None:
        if lon is None or lat is None:
            return None
        x, y = self.proj(lon, lat)
        cell = self.land_cell(x, y)
        if cell < 0:
            return None
        ci = self.county[cell]
        geoid = self.geoids[ci] if ci >= 0 else None
        return {"x": round(x, 1), "y": round(y, 1), "cell": cell, "county": geoid,
                "cbsa": self.cbsa_of.get(geoid) if geoid else None, "state": self.abbrs[self.owner[cell]]}


def build_ports(loc: Locator, ports: list[dict]) -> list[dict]:
    out = []
    for p in ports:
        if p["vocation"] not in PORT_VOCATIONS and not p["designation"]:
            continue  # fishing quays, marinas and access points
        at = loc.place(p["lon"], p["lat"])
        if at is None:
            continue
        out.append({"id": p["id"], "name": p["name"], "type": p["vocation"], "designation": p["designation"], **at})
    return out


def build_airports(loc: Locator, airports: list[dict]) -> list[dict]:
    out = []
    for a in airports:
        at = loc.place(a["lon"], a["lat"])
        if at is None:
            continue
        out.append({"id": a["id"], "name": a["name"], "hub": "M" if a["major"] else "N", "runways": a["runways"],
                    "runway_m": None if a["runway_m"] is None else round(a["runway_m"]), "customs": a["customs"],
                    "owner": a["owner"], **at})
    out.sort(key=lambda a: (a["hub"], a["id"]))
    return out


# ------------------------------------------------------------------ build


def build() -> None:
    world = load_interim("_world")
    grid, proj, owner = HexGrid(**world["grid"]), MapProjection(**world["projection"]), world["owner"]
    roads_p, rail_p = load_interim_payload("mtq_roads"), load_interim_payload("mtq_rail")
    ports_p, air_p = load_interim_payload("mtq_ports"), load_interim_payload("mtq_airports")
    roads = build_roads(grid, proj, owner, roads_p["data"]["roads"])
    rail = build_rail(grid, proj, owner, rail_p["data"]["rail"])

    loc = Locator(world, grid, proj)
    ports = build_ports(loc, ports_p["data"]["ports"])
    airports = build_airports(loc, air_p["data"]["airports"])

    doc = {
        "version": 1,
        "vintage": {"roads": roads_p["vintage"], "rail": rail_p["vintage"], "ports": ports_p["vintage"],
                    "airports": air_p["vintage"]},
        "sources": ["mtq_roads", "mtq_rail", "mtq_ports", "mtq_airports"],
        "rules": RULES,
        "road_classes": ROAD_CLASSES,
        "rail_tiers": RAIL_TIERS,
        "hubs": HUBS,
        "roads": roads,
        "rail": rail,
        "ports": ports,
        "airports": airports,
    }
    write_web("infrastructure.json", doc)
    road_cells = {c for a, b, *_ in roads for c in (a, b)}
    rail_cells = {c for a, b, _ in rail for c in (a, b)}
    land = sum(1 for o in owner if o >= 0)
    n0 = sum(1 for r in roads if r[2] == 0)
    print(f"    routes : {n0} liens d'autoroute + {len(roads) - n0} de routes nationales sur {len(road_cells)} des {land} hexagones; "
          f"rail : {len(rail)} liens sur {len(rail_cells)} hexagones; {len(ports)} ports, {len(airports)} aéroports")


# ------------------------------------------------------------------ check


def _neighbours(grid_doc):
    return HexGrid(grid_doc["radius"], grid_doc["cols"], grid_doc["rows"])


def check(web_dir: Path) -> list[tuple[str, str]]:
    path = Path(web_dir) / "infrastructure.json"
    if not path.exists():
        return [("NOTE", "infrastructure.json not built (optional; run: build infrastructure --deps)")]
    out = []
    doc = json.loads(path.read_text())
    for k in ("version", "vintage", "sources", "road_classes", "roads", "rail", "ports", "airports"):
        if k not in doc:
            out.append(("FAIL", f"infrastructure.json lacks '{k}'"))
    if any(lv == "FAIL" for lv, _ in out):
        return out
    if doc["version"] != 1:
        out.append(("FAIL", f"infrastructure.json version {doc['version']!r} (expected 1)"))
    wpath = Path(web_dir) / "world.json"
    world = json.loads(wpath.read_text()) if wpath.exists() else None
    if not world or "grid" not in world:
        return out + [("NOTE", "infrastructure.json: world.json unavailable, cell checks skipped")]
    grid = _neighbours(world["grid"])
    owner = world.get("owner") or []
    n = grid.size
    county_ids = {c["geoid"] for c in world.get("counties", [])}
    cpath = Path(web_dir) / "cities.json"
    city_ids = {c["id"] for c in json.loads(cpath.read_text())} if cpath.exists() else None
    spath = Path(web_dir) / "sources.json"
    if spath.exists():
        src = json.loads(spath.read_text())
        ids = {s["id"] for s in (src.get("sources", src) if isinstance(src, dict) else src) if isinstance(s, dict)}
        miss = [s for s in doc["sources"] if s not in ids]
        if ids and miss:
            out.append(("WARN", f"infrastructure.json cites sources missing from sources.json: {miss}"))

    def bad_link(link, ncls):
        if not isinstance(link, list) or len(link) < 3:
            return "shape"
        a, b, c = link[:3]
        if not all(isinstance(v, int) for v in (a, b, c)):
            return "types"
        if not (0 <= a < b < n):
            return "order/range"
        if b not in grid.neighbours(a):
            return "not neighbours"
        if len(owner) == n and owner[a] < 0 and owner[b] < 0:
            return "no Quebec land end"
        if not 0 <= c < ncls:
            return "class"
        return None

    for key, ncls in (("roads", len(doc["road_classes"])), ("rail", len(doc.get("rail_tiers") or [0, 1]))):
        links = doc[key]
        bad = [(l, why) for l in links if (why := bad_link(l, ncls))]
        pairs = [tuple(l[:2]) for l in links if isinstance(l, list)]
        dup = len(pairs) - len(set(pairs))
        if bad or dup:
            out.append(("FAIL", f"infrastructure.json {key}: {len(bad)} bad links (e.g. {bad[:2]}), {dup} duplicates"))
        else:
            cells = {c for l in links for c in l[:2]}
            out.append(("PASS", f"infrastructure.json {key}: {len(links)} neighbour links on {len(cells)} hexes"))
    if any(not (r[3] is None or isinstance(r[3], str)) for r in doc["roads"] if len(r) > 3):
        out.append(("FAIL", "infrastructure.json roads: route name must be a string or null"))

    def check_sites(key, num_keys):
        probs = []
        for s in doc[key]:
            c = s.get("cell")
            if not isinstance(c, int) or not 0 <= c < n or (len(owner) == n and owner[c] < 0):
                probs.append(f"{s.get('id')}: cell {c!r} is not Quebec land")
                continue
            if any(s.get(k) is not None and not isinstance(s.get(k), (int, float)) for k in num_keys):
                probs.append(f"{s.get('id')}: non-numeric value")
            cx, cy = grid.center(*grid.col_row(c))
            if not all(isinstance(s.get(k), (int, float)) for k in ("x", "y")) or \
                    math.dist((cx, cy), (s["x"], s["y"])) > (SITE_RINGS + 1) * world["grid"]["radius"] * 2:
                probs.append(f"{s.get('id')}: x/y far from its cell")
            if s.get("county") is not None and county_ids and s["county"] not in county_ids:
                probs.append(f"{s.get('id')}: unknown county {s['county']}")
            if s.get("cbsa") is not None and city_ids is not None and s["cbsa"] not in city_ids:
                probs.append(f"{s.get('id')}: unknown cbsa {s['cbsa']}")
        ids = [s.get("id") for s in doc[key]]
        if len(ids) != len(set(ids)):
            probs.append("duplicate ids")
        return probs

    for key, nums in (("ports", ("tons", "domestic", "foreign", "imports", "exports", "rank")),
                      ("airports", ("enplanements", "enplanements_prev", "cargo_lbs"))):
        probs = check_sites(key, nums)
        if probs:
            out.append(("FAIL", f"infrastructure.json {key}: {len(probs)} problems, e.g. {probs[:3]}"))
        else:
            metro = sum(1 for s in doc[key] if s.get("cbsa"))
            out.append(("PASS", f"infrastructure.json {key}: {len(doc[key])} sites, {metro} in a mapped metro"))
    hubs = Counter(a.get("hub") for a in doc["airports"])
    out.append(("NOTE", "infrastructure.json airports by hub: " + ", ".join(f"{k or 'cargo-only'} {v}" for k, v in
                                                                         sorted(hubs.items(), key=lambda kv: str(kv[0])))))
    size = path.stat().st_size
    if size > 300_000:
        out.append(("WARN", f"infrastructure.json is {size / 1e3:.0f} kB (eager files should stay under ~300 kB)"))
    return out

