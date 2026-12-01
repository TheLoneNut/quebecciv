"""The map itself: hex grid, land/water, relief, land cover, regions (the "states"), MRCs (the "counties"), rivers.

Also saves interim "_world" (grid + projection + per-cell state/county/water/cover)
so the other builders can drop their data onto the same hexes.
"""

from __future__ import annotations

import math
from collections import Counter

from ..core.geo import LambertConformal, MapProjection, Shape, ShapeIndex
from ..core.hexgrid import SQRT3, HexGrid
from ..core.store import load_interim, save_interim, write_web

REQUIRES = ["statcan_boundaries", "natural_earth", "etopo", "nrcan_landcover"]
PRODUCES = ["_world", "world.json"]

HEX_RADIUS_KM = 10.0
MARGIN_KM = 200.0

# Cell owner codes (besides state index >= 0)
WATER, FOREIGN = -1, -2

# --- tables (written to world.json so the frontend and Almanac read one definition) ---------

LAND, OCEAN, COAST, LAKE = range(4)
TIDAL_SEA_SHARE = 0.5  # share of ETOPO samples below 0 m that keeps a sea-centred hex as water
COAST_DEPTH_M = -200
WATER_TABLE = [
    {"id": LAND, "name": "Terre", "rule": "Au moins 4 des 7 points d'échantillonnage de l'hexagone (centre + 6) tombent dans les contours des régions du Québec ou de la terre voisine de Natural Earth, sauf si le centre est en mer et que la moyenne ETOPO1 est au niveau de la mer ou en dessous, ou qu'au moins la moitié de ses échantillons ETOPO1 le sont (les baies à marée, comme la baie James, restent de l'eau). Une MRC trop petite pour gagner un hexagone au vote (les Îles-de-la-Madeleine) reçoit quand même celui qui porte la plus grande partie de ses îles : il devient de la terre de sa région, quelle que soit la majorité de ses points."},
    {"id": OCEAN, "name": "Océan", "color": "#1b4266", "rule": "Mer de plus de 200 m de profondeur et non adjacente à la terre."},
    {"id": COAST, "name": "Côte", "color": "#2d6d97", "rule": "Mer adjacente à un hexagone de terre, ou de moins de 200 m de profondeur (moyenne ETOPO1)."},
    {"id": LAKE, "name": "Lac", "color": "#3a80b0", "rule": "Hexagone d'eau (la plupart de ses 7 points hors de la terre) dont les points de lacs Natural Earth 1:50m dépassent ceux de la mer, ou situé au-dessus du niveau de la mer."},
]

WATER_NOTE = (
    "Les contours de Statistique Canada (régions du Recensement de 2021) et ceux de Natural Earth 1:50m (terres voisines et lacs) "
    "ne se rejoignent pas exactement. Un hexagone de mer dont la moyenne ETOPO1 est au-dessus du niveau de la mer "
    "(et dont moins de la moitié des échantillons sont en dessous) devient de la terre quand au moins 4 de ses 6 voisins sont "
    "de la terre, ou quand il touche à la fois le Québec et une terre voisine; il prend le propriétaire majoritaire de ses voisins. "
    "Les réservoirs étroits qui couvrent moins d'un demi-hexagone sont de la terre, et leur rivière les traverse. Les baies à marée "
    "restent de l'eau quand le centre de l'hexagone est en mer et que sa moyenne ETOPO1 est au niveau de la mer ou en dessous, "
    "ou qu'au moins la moitié de ses échantillons ETOPO1 le sont. L'altitude d'un hexagone de mer est la moyenne de ses "
    "échantillons ETOPO1 sous le niveau de la mer (sa profondeur). Une MRC plus petite qu'un demi-hexagone, les "
    "Îles-de-la-Madeleine (environ 200 km² de terre en chapelet sur 60 km), ne gagnerait aucun hexagone au vote des sept "
    "points : elle reçoit l'hexagone sous la plus grande partie de ses îles, qui devient de la terre de la région "
    "Gaspésie–Îles-de-la-Madeleine. Cet hexagone représente donc tout l'archipel : sa densité (habitants ÷ hexagone) est "
    "plus basse que celle des îles elles-mêmes, et son relief et son couvert sont ceux d'un hexagone insulaire."
)

FLAT, HILLS, MOUNTAINS, PEAKS = range(4)
LAND_MIN_ALT_M = -100  # ETOPO samples below this inside a land hex are treated as sea floor
RELIEF_TABLE = [
    {"id": FLAT, "name": "Plat", "rule": "Écart-type de l'altitude dans l'hexagone inférieur à 85 m."},
    {"id": HILLS, "name": "Collines", "rule": "Écart-type de l'altitude ≥ 85 m."},
    {"id": MOUNTAINS, "name": "Montagnes", "rule": "Écart-type de l'altitude ≥ 260 m, ou altitude moyenne ≥ 2 300 m."},
    {"id": PEAKS, "name": "Sommets", "rule": "Altitude moyenne ≥ 2 700 m (alpin)."},
]
RELIEF_NOTE = (
    "À partir d'échantillons ETOPO1 (espacés d'environ 5,5 km, une dizaine par hexagone) d'altitude ≥ -100 m, afin que "
    "les baies et les fonds marins ne comptent pas; tous les échantillons servent si aucun ne qualifie. Les hexagones "
    "d'eau sont toujours plats."
)

URBAN_MIN_PCT = 30
# id, key, name, colour, rule. Ids are fixed by docs/DATA_CONTRACTS.md.
COVER = [
    (1, "forest_deciduous", "Forêt feuillue", "#4f7a35", "La forêt est le groupe le plus étendu et les feuillus en sont le type principal."),
    (2, "forest_evergreen", "Forêt de conifères", "#2f5a3a", "La forêt est le groupe le plus étendu et les conifères (forêt boréale et taïga) en sont le type principal."),
    (3, "forest_mixed", "Forêt mixte", "#43703f", "La forêt est le groupe le plus étendu et la forêt mixte en est le type principal."),
    (4, "scrub", "Arbustaie et toundra", "#c9b07a", "Les arbustes, y compris la toundra arbustive à lichens et mousses, sont le groupe le plus étendu."),
    (5, "grassland", "Prairie", "#a9b35a", "Les prairies, y compris la toundra herbeuse à lichens et mousses, sont le groupe le plus étendu."),
    (6, "pasture", "Pâturage", "#8fb04e", "Non distinguée : la carte de RNCan classe les pâturages et les foins avec les terres cultivées."),
    (7, "cropland", "Terres cultivées", "#c2b84e", "Les terres cultivées (cultures, foin et pâturages) sont le groupe le plus étendu."),
    (8, "wetland", "Milieu humide", "#4f8a6e", "Les milieux humides (tourbières, marais) sont le groupe le plus étendu."),
    (9, "urban", "Urbain", "#8a8378", f"Le bâti représente au moins {URBAN_MIN_PCT} % de la terre de l'hexagone, quoi qu'il y ait d'autre."),
    (10, "barren", "Terrain nu", "#bfae95", "Le roc, le sol nu et la toundra nue à lichens et mousses sont le groupe le plus étendu."),
    (11, "ice", "Glace et neige", "#e8eef2", "La neige et la glace permanentes sont le groupe le plus étendu."),
]
COVER_NOTE = (
    "Issue de la Couverture terrestre du Canada de 2020 (Ressources naturelles Canada, 19 classes à 30 m), échantillonnée "
    "à un point par kilomètre, soit environ 350 points par hexagone. L'eau et les points sans donnée sont ignorés; les "
    "parts sont celles de la terre restante, arrondies au pour cent, et le seuil urbain s'applique à la part arrondie. "
    "Les pâturages ne sont pas distingués des terres cultivées, donc leur part est inconnue (nulle). Les hexagones hors du "
    "Québec n'ont pas de couverture."
)
# NRCan class codes grouped for the dominant cover (urban is decided by its threshold first).
GROUPS = {
    "forest": (1, 2, 5, 6), "scrub": (8, 11), "grassland": (10, 12), "cropland": (15),
    "wetland": (14,), "barren": (13, 16), "ice": (19,),
}
GROUPS["cropland"] = (15,)
FOREST_ID = {5: 1, 1: 2, 2: 2, 6: 3}  # broadleaf, needleleaf (temperate and taiga), mixed
FOREST_TYPES = {1: (5,), 2: (1, 2), 3: (6,)}
GROUP_ID = {"scrub": 4, "grassland": 5, "cropland": 7, "wetland": 8, "barren": 10, "ice": 11}
URBAN_ID = 9
URBAN_CODE = 17
WATER_CODE = 18
PCT = {  # share of the land samples; "pasture" has no NRCan class (null)
    "forest": (1, 2, 5, 6), "crop": (15,), "grass": (10, 12), "shrub": (8, 11), "wetland": (14,), "developed": (17,),
}
COVER_STEP_KM = 1.0  # spacing of the land-cover samples inside a hex (the WCS answers at 1 km)


def classify_relief(mean: float, std: float) -> int:
    if mean >= 2700:
        return PEAKS
    if std >= 260 or mean >= 2300:
        return MOUNTAINS
    if std >= 85:
        return HILLS
    return FLAT


def is_valley_floor(samples: list) -> bool:
    """True when the lower 60% of a hex's land samples is flat lowland (within 60 m, under 400 m): the hex is mostly
    valley floor even if a range at its edge makes the whole hex's spread look hilly or mountainous."""
    if len(samples) < 6:
        return False
    v = sorted(samples)
    lo = v[: max(3, int(len(v) * 0.6))]
    return lo[-1] < 400 and lo[-1] - lo[0] < 60


def dominant_cover(counts: Counter, land: int) -> int:
    """Cover id for a hex from its NRCan class counts (land = samples that are not water or no-data)."""
    if not land:
        return 0
    if round(100 * counts[URBAN_CODE] / land) >= URBAN_MIN_PCT:  # same rounding as pct.developed
        return URBAN_ID
    best, best_n = None, 0
    for g, codes in GROUPS.items():  # dict order breaks ties
        n = sum(counts[c] for c in codes)
        if n > best_n:
            best, best_n = g, n
    if best is None:
        return 0  # only a little built-up land, below the urban threshold
    if best == "forest":
        # the forest type with the most samples (broadleaf, needleleaf or mixed); a tie goes to the lower id
        return max((1, 2, 3), key=lambda i: (sum(counts[c] for c in FOREST_TYPES[i]), -i))
    return GROUP_ID[best]


def simplify(points: list[tuple[float, float]], min_km: float) -> list[tuple[float, float]]:
    out = [points[0]]
    for p in points[1:-1]:
        if math.dist(p, out[-1]) >= min_km:
            out.append(p)
    out.append(points[-1])
    return out


def clip_segment(p, q, w, h):
    """Liang–Barsky: the part of segment p→q inside [0,w]×[0,h], or None."""
    (x0, y0), (x1, y1) = p, q
    dx, dy = x1 - x0, y1 - y0
    t0, t1 = 0.0, 1.0
    for pk, qk in ((-dx, x0), (dx, w - x0), (-dy, y0), (dy, h - y0)):
        if pk == 0:
            if qk < 0:
                return None
            continue
        t = qk / pk
        if pk < 0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
        if t0 > t1:
            return None
    return (x0 + t0 * dx, y0 + t0 * dy), (x0 + t1 * dx, y0 + t1 * dy)


def clip_polyline(pts, w, h) -> list[list[tuple[float, float]]]:
    """Split a polyline into the pieces that lie inside the map rectangle."""
    pieces, cur = [], []
    for p, q in zip(pts, pts[1:]):
        seg = clip_segment(p, q, w, h)
        if seg is None:
            if len(cur) >= 2:
                pieces.append(cur)
            cur = []
            continue
        a, b = seg
        if cur and math.dist(cur[-1], a) < 1e-9:
            cur.append(b)
        else:
            if len(cur) >= 2:
                pieces.append(cur)
            cur = [a, b]
        if b != q:  # left the map inside this segment
            pieces.append(cur)
            cur = []
    if len(cur) >= 2:
        pieces.append(cur)
    return pieces


def land_runs(pts, is_land, step: float = 2.0) -> list[list[tuple[float, float]]]:
    """Split a projected polyline (densified every `step` km) into the runs whose points satisfy is_land."""
    runs, cur = [], []
    for k, (p, q) in enumerate(zip(pts, pts[1:])):
        n = max(1, math.ceil(math.dist(p, q) / step))
        for j in range(0 if k == 0 else 1, n + 1):
            t = j / n
            pt = (p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1]))
            if is_land(pt):
                cur.append(pt)
            else:
                if len(cur) >= 2:
                    runs.append(cur)
                cur = []
    if len(cur) >= 2:
        runs.append(cur)
    return runs


def join_lines(lines: list[list[tuple[float, float]]], tol: float = 0.5) -> list[list[tuple[float, float]]]:
    """Greedily join polylines whose ends meet (within `tol` km), reversing pieces as needed."""
    lines = [list(l) for l in lines]
    joined = True
    while joined:
        joined = False
        for a in range(len(lines)):
            for b in range(len(lines)):
                if a == b or not lines[a] or not lines[b]:
                    continue
                la, lb = lines[a], lines[b]
                for la2, lb2 in ((la, lb), (la, lb[::-1]), (la[::-1], lb), (la[::-1], lb[::-1])):
                    if math.dist(la2[-1], lb2[0]) <= tol:
                        lines[a] = la2 + lb2[1:]
                        lines[b] = []
                        joined = True
                        break
        lines = [l for l in lines if l]
    return lines


def hex_lattice(radius: float, step: float) -> list[tuple[float, float]]:
    """Offsets of a square lattice (spacing `step`) that fall inside a pointy-top hex."""
    half_w = SQRT3 / 2 * radius
    n = int(radius // step) + 1
    out = []
    for iy in range(-n, n + 1):
        for ix in range(-n, n + 1):
            x, y = (ix + 0.5) * step, (iy + 0.5) * step
            if abs(x) <= half_w and abs(y) <= radius - abs(x) / SQRT3:
                out.append((x, y))
    return out


def majority(values: list, centre) -> object:
    """Most common value; ties go to `centre` if it is among the tied, else to the first seen."""
    counts = Counter(values)
    top = max(counts.values())
    tied = [v for v in counts if counts[v] == top]
    return centre if centre in tied else tied[0]


def island_cell(grid: HexGrid, rings: list[list[tuple[float, float]]]) -> int:
    """The hex that holds most of a territory's land: every ring (map km points) votes, with its area, for the hex under
    its centroid. -1 if there is no ring. A cluster of small islands thus lands on the hex that carries most of them."""
    votes: Counter = Counter()
    for ring in rings:
        twice, cx, cy = 0.0, 0.0, 0.0
        for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]):
            cross = x0 * y1 - x1 * y0
            twice += cross
            cx += (x0 + x1) * cross
            cy += (y0 + y1) * cross
        if abs(twice) < 1e-9:
            continue  # a degenerate ring has no area to vote with
        cell = grid.cell_at(cx / (3 * twice), cy / (3 * twice))
        if cell >= 0:
            votes[cell] += abs(twice) / 2
    return max(votes, key=votes.__getitem__) if votes else -1


def free_water_cell(grid: HexGrid, owner: list[int], cell: int, taken: set[int], max_rings: int = 2) -> int:
    """`cell` if it is open water nobody has claimed, else the nearest such hex within `max_rings` rings (-1 if none).
    Hexes of foreign land are never taken."""
    if cell < 0:
        return -1
    seen, frontier = {cell}, [cell]
    for ring in range(max_rings + 1):
        found = [c for c in frontier if owner[c] == WATER and c not in taken]
        if found:
            x, y = grid.center(*grid.col_row(cell))
            return min(found, key=lambda c: math.dist(grid.center(*grid.col_row(c)), (x, y)))
        frontier = list(dict.fromkeys(n for c in frontier for n in grid.neighbours(c) if n not in seen))
        seen.update(frontier)
    return -1


def build() -> None:
    bounds = load_interim("statcan_boundaries")
    ne = load_interim("natural_earth")
    etopo = load_interim("etopo")

    # "States" are Quebec's 17 administrative regions, in official numbering order; "counties" are the 98 MRCs.
    states = sorted(bounds["states"], key=lambda s: s["abbr"])
    counties = sorted(bounds["counties"], key=lambda c: c["geoid"])

    # Projection: fit Quebec with a margin.
    probe = MapProjection(0, 0, 0)
    xs, ys = [], []
    for s in states:
        for ring in s["rings"]:
            for lon, lat in ring:
                x, y = probe._albers(lon, lat)
                xs.append(x)
                ys.append(y)
    proj = MapProjection(min(xs), max(ys), MARGIN_KM)
    width = max(xs) - min(xs) + 2 * MARGIN_KM
    height = max(ys) - min(ys) + 2 * MARGIN_KM
    grid = HexGrid.covering(width, height, HEX_RADIUS_KM)
    print(f"    grille {grid.cols}×{grid.rows} = {grid.size} hexagones de {HEX_RADIUS_KM:g} km")

    def shape(rings):
        return Shape([[proj(lon, lat) for lon, lat in r] for r in rings])

    state_idx = ShapeIndex([shape(s["rings"]) for s in states])
    county_idx = ShapeIndex([shape(c["rings"]) for c in counties], cell_km=60)
    foreign_idx = ShapeIndex([shape(c["rings"]) for c in ne["countries"]], cell_km=200)
    lake_idx = ShapeIndex([shape(l["rings"]) for l in ne["lakes"]])

    # --- elevation statistics per hex (land samples and all samples) -----------------------------
    stats_all = [[0, 0.0, 0.0] for _ in range(grid.size)]
    stats_land = [[0, 0.0, 0.0] for _ in range(grid.size)]
    samples_land = [[] for _ in range(grid.size)]  # land altitudes, for the peak height and the valley-floor test
    below_sea = [0] * grid.size  # ETOPO samples below 0 m ...
    below_sum = [0.0] * grid.size  # ... and their altitude sum
    for lat, lon, alt in zip(etopo["lat"], etopo["lon"], etopo["alt"]):
        i = grid.cell_at(*proj(lon, lat))
        if i < 0:
            continue
        if alt < 0:
            below_sea[i] += 1
            below_sum[i] += alt
        for st in (stats_all[i], stats_land[i]) if alt >= LAND_MIN_ALT_M else (stats_all[i],):
            st[0] += 1
            st[1] += alt
            st[2] += alt * alt
        if alt >= LAND_MIN_ALT_M:
            samples_land[i].append(alt)

    def sea_share(i):
        return below_sea[i] / stats_all[i][0] if stats_all[i][0] else 0.0

    def mean_std(st):
        n, s1, s2 = st
        if not n:
            return None, None
        m = s1 / n
        return m, math.sqrt(max(0.0, s2 / n - m * m))

    # --- ownership: majority of 7 sample points --------------------------------------------------
    # The centre plus six points 60% of the way to each corner. Each point is lake, a state, foreign
    # land or other water; the majority decides (the centre breaks ties). All seven also give an
    # area-weighted county mix for lenses.
    offsets = [(0.0, 0.0)] + [
        (0.6 * HEX_RADIUS_KM * math.cos(math.radians(60 * k - 30)), 0.6 * HEX_RADIUS_KM * math.sin(math.radians(60 * k - 30)))
        for k in range(6)
    ]
    owner = [WATER] * grid.size
    water = [OCEAN] * grid.size
    for i in range(grid.size):
        cx, cy = grid.center(*grid.col_row(i))
        kinds = []
        for dx, dy in offsets:
            x, y = cx + dx, cy + dy
            if lake_idx.locate(x, y) >= 0:
                kinds.append("lake")
            elif (s := state_idx.locate(x, y)) >= 0:
                kinds.append(s)
            elif foreign_idx.locate(x, y) >= 0:
                kinds.append(FOREIGN)
            else:
                kinds.append("sea")
        land = [k for k in kinds if not isinstance(k, str)]
        m_all, _ = mean_std(stats_all[i])
        # Tidal bays (Chesapeake, Mobile, Biscayne, Puget Sound) are narrower than half a hex; keep them
        # water when the centre is sea and the hex is mostly at or below sea level in ETOPO1.
        tidal = kinds[0] == "sea" and m_all is not None and (m_all <= 0 or sea_share(i) >= TIDAL_SEA_SHARE)
        if len(land) * 2 > len(kinds) and not tidal:
            us = [k for k in land if k >= 0]
            n_foreign = len(land) - len(us)
            if len(us) > n_foreign or (len(us) == n_foreign and kinds[0] != FOREIGN):
                owner[i] = majority(us, kinds[0])
            else:
                owner[i] = FOREIGN
            water[i] = LAND
        else:
            wet = [k for k in kinds if isinstance(k, str)]
            # Points in neither the lake nor the land outlines are usually sea, but next to a lake they are
            # mostly gaps between the two datasets' shorelines, so a lake hex needs only to be above sea level.
            above_sea = m_all is not None and m_all > 0
            lakeish = "lake" in wet and (above_sea or majority(wet, kinds[0] if kinds[0] in wet else "lake") == "lake")
            water[i] = LAKE if lakeish else OCEAN

    # Sliver fix: Census (1:20M) and Natural Earth (1:50m) outlines don't meet exactly, leaving water hexes
    # on land along the land borders. A non-lake water hex whose ETOPO mean is above sea
    # level becomes land if at least 4 of its neighbours are land, or if it touches both Quebec and foreign land.
    # It takes its land neighbours' majority owner.
    slivers = []
    for i in range(grid.size):
        if water[i] != OCEAN:
            continue
        m, _ = mean_std(stats_all[i])
        land_nb = [owner[j] for j in grid.neighbours(i) if water[j] == LAND]
        border = FOREIGN in land_nb and any(o >= 0 for o in land_nb)
        if m is not None and m > 0 and sea_share(i) < TIDAL_SEA_SHARE and (len(land_nb) >= 4 or border):
            slivers.append((i, Counter(land_nb).most_common(1)[0][0]))
    for i, o in slivers:
        owner[i], water[i] = o, LAND
    print(f"    {len(slivers)} sliver water hexes turned into land: {[i for i, _ in slivers]}")

    # --- counties for Quebec cells ---------------------------------------------------------------
    county = [-1] * grid.size
    county_samples: list[list[int]] = [[] for _ in range(grid.size)]
    for i in range(grid.size):
        if owner[i] >= 0:
            cx, cy = grid.center(*grid.col_row(i))
            county_samples[i] = [county_idx.locate(cx + dx, cy + dy) for dx, dy in offsets]
    # Hexes whose seven points all miss the county polygons (e.g. reclaimed slivers) borrow the most
    # common county of their same-state neighbours for the centre sample.
    borrowed = 0
    for i in range(grid.size):
        smp = county_samples[i]
        if smp and max(smp) < 0:
            nb = [k for j in grid.neighbours(i) if owner[j] == owner[i] for k in county_samples[j] if k >= 0]
            if nb:
                smp[0] = Counter(nb).most_common(1)[0][0]
                borrowed += 1
    # The hex's county must lie in its owner state (majority ownership can differ from the centre point):
    # the centre if it does, else the most common in-state sample, else any sample. county_samples keep
    # every point, so lenses still area-weight across state lines.
    county_state = [c["state_fips"] for c in counties]
    off_state = 0
    for i, smp in enumerate(county_samples):
        valid = [k for k in smp if k >= 0]
        if not valid:
            continue
        same = [k for k in valid if county_state[k] == states[owner[i]]["fips"]]
        pool = same or valid
        county[i] = smp[0] if smp[0] in pool else Counter(pool).most_common(1)[0][0]
        off_state += not same
    print(f"    {borrowed} Quebec hexes borrowed a neighbour's county; {off_state} have no county in their own state")

    # --- every MRC owns a hex ----------------------------------------------------------------------
    # The vote above is by majority of 7 points, so a territory smaller than half a hex (the Îles-de-la-Madeleine, 197 km²
    # of islands in a chain of 60 km) wins no hex and would vanish from the map, with its 12,883 people. Such an MRC
    # takes the hex that holds most of its islands: that hex turns into land owned by the MRC's region, and all seven of
    # its samples are the MRC (so the lenses count its people there exactly once).
    hit = {k for smp in county_samples for k in smp if k >= 0} | {k for k in county if k >= 0}
    state_of = {s["fips"]: i for i, s in enumerate(states)}
    taken: set[int] = set()
    for k, c in enumerate(counties):
        if k in hit or c["state_fips"] not in state_of:
            continue
        cell = free_water_cell(grid, owner, island_cell(grid, [[proj(lon, lat) for lon, lat in r] for r in c["rings"]]), taken)
        if cell < 0:
            print(f"    ! {c['name']} : aucun hexagone d'eau libre près de ses îles, elle reste sans hexagone")
            continue
        taken.add(cell)
        owner[cell], water[cell] = state_of[c["state_fips"]], LAND
        county[cell], county_samples[cell] = k, [k] * len(offsets)
        print(f"    {c['name']} ({c['geoid']}) : hexagone {cell} donné à la MRC (trop petite pour le vote des 7 points)")

    # --- elevation, water depth classes and relief -------------------------------------------------
    elev = [0] * grid.size
    relief = [FLAT] * grid.size
    elev_max = [0] * grid.size  # highest land sample (m): snow on high ranges whose mean is held down by valleys
    valley_floor = 0
    no_elev = 0
    for i in range(grid.size):
        if water[i] == LAND:
            m, sd = mean_std(stats_land[i])
            if m is None:
                m, sd = mean_std(stats_all[i])
                m = None if m is None else max(m, 0.0)
            if m is None:
                no_elev += 1
                continue  # elev 0, flat
            elev[i] = round(m)
            relief[i] = classify_relief(max(m, 0.0), sd)
            if relief[i] in (HILLS, MOUNTAINS) and is_valley_floor(samples_land[i]):
                relief[i] -= 1  # mostly flat lowland with a range at one edge (the Central Valley's rim)
                valley_floor += 1
            if samples_land[i]:
                elev_max[i] = max(0, round(max(samples_land[i])))
        else:
            m, _ = mean_std(stats_all[i])
            if m is None:
                no_elev += 1
                elev[i] = -4000  # outside the elevation window: assume deep ocean
            elif water[i] != LAKE and below_sea[i]:
                elev[i] = round(below_sum[i] / below_sea[i])  # sea: mean depth of the samples under water
            else:
                elev[i] = min(round(m), 0)
            if water[i] == OCEAN:
                near_land = any(water[j] == LAND for j in grid.neighbours(i))
                water[i] = COAST if near_land or elev[i] > COAST_DEPTH_M else OCEAN
    print(f"    {no_elev} hexes without elevation samples; {valley_floor} valley-floor hexes eased one relief class")

    # --- land cover (NRCan 2020, class codes sampled at 1 km on EPSG:3978) -------------------------------------
    lc = load_interim("nrcan_landcover")
    lcc = LambertConformal()
    tiles = [
        {"x0": tl["x0"], "y0": tl["y0"], "dx": tl["dx"], "dy": tl["dy"], "cols": tl["cols"], "rows": tl["rows"],
         "x1": tl["x0"] + tl["cols"] * tl["dx"], "y1": tl["y0"] - len(tl["rows"]) * tl["dy"]}
        for tl in lc["tiles"]
    ]
    chars = lc["chars"]
    last = [tiles[0]]

    def land_class(x: float, y: float) -> int:
        """NRCan class code at EPSG:3978 (x, y), 0 outside the data."""
        for tl in (last[0], *tiles):
            if tl["x0"] <= x < tl["x1"] and tl["y1"] < y <= tl["y0"]:
                last[0] = tl
                return chars.index(tl["rows"][int((tl["y0"] - y) // tl["dy"])][int((x - tl["x0"]) // tl["dx"])])
        return 0

    lattice = hex_lattice(HEX_RADIUS_KM, COVER_STEP_KM)
    cover = [0] * grid.size
    pct = {k: [0] * grid.size for k in [*PCT, "pasture"]}
    no_cover = 0
    for i in range(grid.size):
        if owner[i] < 0:
            continue
        cx, cy = grid.center(*grid.col_row(i))
        counts: Counter = Counter()
        for ox, oy in lattice:
            lon, lat = proj.inverse(cx + ox, cy + oy)
            counts[land_class(*lcc(lon, lat))] += 1
        land = sum(n for code, n in counts.items() if code not in (0, WATER_CODE))
        cover[i] = dominant_cover(counts, land)
        if not land:
            no_cover += 1
            continue
        for k, codes in PCT.items():
            pct[k][i] = round(100 * sum(counts[c] for c in codes) / land)
        pct["pasture"][i] = None  # no NRCan class for pasture: unknown, never 0
    print(f"    {len(lattice)} points de couverture par hexagone; {no_cover} hexagones du Québec sans terre échantillonnée")

    # --- rivers ----------------------------------------------------------------------------------
    # Lake centerlines are kept only where they cross land hexes (reservoirs narrower than half a hex,
    # e.g. Lake Sakakawea or Lake Mead), so rivers don't stop in the middle of land; over water hexes they go.
    def on_land(pt):
        c = grid.cell_at(*pt)
        return c >= 0 and water[c] == LAND

    by_river: dict[tuple, list] = {}
    for r in ne["rivers"]:
        if r["rank"] > 8:
            continue
        line = [proj(lon, lat) for lon, lat in r["line"]]
        if (r.get("featurecla") or "").startswith("Lake Centerline"):
            parts = [run for p in clip_polyline(line, width, height) for run in land_runs(p, on_land)]
        else:
            parts = clip_polyline(line, width, height)
        by_river.setdefault((r["name"], r["rank"]), []).extend(parts)
    rivers = []
    for (name, rank), parts in by_river.items():
        for piece in join_lines(parts):
            if sum(math.dist(a, b) for a, b in zip(piece, piece[1:])) < 1.0:
                continue  # a corner clipped down to nothing
            pts = simplify(piece, 4.0)
            if len(pts) >= 2:
                rivers.append({"name": name, "rank": rank, "pts": [round(v, 1) for p in pts for v in p]})

    cover_table = [{"id": 0, "key": "none", "name": "Aucune", "rule": "Eau, terre hors Québec, ou aucune donnée de couverture du sol."}] + [
        {"id": cid, "key": key, "name": name, "color": color, "rule": rule}
        for cid, key, name, color, rule in COVER
    ]
    tables = {
        "water": WATER_TABLE,
        "relief": RELIEF_TABLE,
        "cover": cover_table,
        "notes": {"water": WATER_NOTE, "relief": RELIEF_NOTE, "cover": COVER_NOTE},
    }
    states_out = [{"fips": s["fips"], "abbr": s["abbr"], "name": s["name"]} for s in states]
    write_web(
        "world.json",
        {
            "version": 2,
            "grid": grid.to_dict(),
            "width": round(width, 1),
            "height": round(height, 1),
            "margin": MARGIN_KM,
            "owner": owner,
            "county": county,
            "elev": elev,
            "elev_max": elev_max,
            "water": water,
            "relief": relief,
            "cover": cover,
            "pct": pct,
            "tables": tables,
            "states": states_out,
            "counties": [{"geoid": c["geoid"], "name": c["name"]} for c in counties],
            "rivers": rivers,
        },
    )
    save_interim(
        "_world",
        {
            "grid": grid.to_dict(),
            "projection": proj.to_dict(),
            "owner": owner,
            "county": county,
            "county_samples": county_samples,
            "states": [s["fips"] for s in states],
            "counties": [c["geoid"] for c in counties],
            "water": water,
            "cover": cover,
            "pct": pct,
        },
    )
