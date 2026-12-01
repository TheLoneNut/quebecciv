"""Cities = the census metropolitan areas (RMR) and census agglomerations (AR) of Quebec.

Each city keeps its true position (x, y), the centre of its largest population centre (Statistics Canada's
urban-core polygons), and gets one land cell for its banner: the cell under that point, snapped to the nearest
Quebec land cell when it is water or foreign, and nudged up to 2 rings away when a bigger city already holds it.

* Population and growth: July 1 estimates on 2021 borders (table 17-10-0148-01); growth = latest / 2021 - 1.
* Gold: GDP at basic prices, current dollars, by industry (ISQ regional GDP, latest year an estimate). Published for
  the 7 CMAs only; AR have `null`.
* Food, Production, Science, Culture: employed people by industry sector where they live (Census 2021, 98-10-0594-01).
* Footprint: the hexes where at least 4 of 7 sample points fall inside the CMA/CA outline.
* Earnings: the tax filers' income by source (Canada Revenue Agency, tax year 2024): average employment income per
  earner and the mix of income sources. A mean over filers, not the Census household median.
* Household income and housing: `median_income` is the Census median total income of households in 2020 (table
  98-10-0061, the Quebec part for the three cities that straddle a border); `home_value` is the average standardized
  assessment of a single-dwelling residence (MAMH financial profile), the mean of the MRC the city's footprint touches,
  each weighted by its population inside the footprint: an estimate, and an assessed average, not a market median.
  `median_rent` is the median monthly shelter cost of renter households (table 98-10-0253; null for the three cities that
  straddle a border, which the table only has whole) and `rent_burden` is that rent × 12 ÷ `median_income`.
* Ranks and peers: see add_ranks. Fields Quebec's sources do not carry are `null`.

"Ottawa–Gatineau", "Campbellton" and "Hawkesbury" are only their Quebec parts: every figure here is for that part.
"""

from __future__ import annotations

import json
import math
from collections import Counter
from pathlib import Path

from ..core.geo import MapProjection, Shape
from ..core.hexgrid import HexGrid
from ..core.store import load_interim, load_interim_payload, write_web
from .growth import rate
from .yields import GDP_INDUSTRIES, INDUSTRY_LINES, YIELDS, economy

REQUIRES = ["_world", "statcan_boundaries", "statcan_population", "isq_gdp", "statcan_industry", "cra_sipr", "statcan_citizens",
            "mamh_profil_financier"]
PRODUCES = ["cities.json", "nation.json"]

EARNINGS_SOURCES = ["employment", "pension", "investment", "self_employment", "benefits", "other"]  # = cra_sipr.SOURCES keys

CAPITAL_UID = "421"  # Québec (RMR)
PARTIAL = {"330", "502", "505"}  # areas that extend outside Quebec; only the Quebec part is mapped
BASELINE_YEAR = 2021  # growth = population(latest) / population(2021) - 1
SERIES_FROM = 2011  # first year of the population series
PROVINCE_UID = "24"


def ring_search(grid: HexGrid, start: int, max_rings: int):
    """Yield (ring, cell) for every cell within `max_rings` steps of `start`, nearest rings first."""
    seen = {start}
    frontier = [start]
    yield 0, start
    for ring in range(1, max_rings + 1):
        nxt = []
        for c in frontier:
            for n in grid.neighbours(c):
                if n not in seen:
                    seen.add(n)
                    nxt.append(n)
                    yield ring, n
        frontier = nxt


def nearest_land(grid: HexGrid, owner: list[int], cell: int, x: float, y: float, state: int, max_rings=8):
    """Nearest Quebec land cell to (x, y), preferring `state`: the first ring with land, plus one more."""
    found_ring = None
    best = None
    for ring, c in ring_search(grid, cell, max_rings):
        if found_ring is not None and ring > found_ring + 1:
            break
        if owner[c] < 0:
            continue
        found_ring = ring if found_ring is None else found_ring
        cx, cy = grid.center(*grid.col_row(c))
        score = (owner[c] != state, math.hypot(cx - x, cy - y))
        if best is None or score < best[0]:
            best = (score, c)
    return best[1] if best else -1


def free_cell(grid: HexGrid, owner, taken: set, cell: int, x: float, y: float, state: int, max_rings=2):
    """Nearest untaken land cell within `max_rings`, preferring `state`; None if there is none."""
    best = None
    for ring, c in ring_search(grid, cell, max_rings):
        if owner[c] < 0 or c in taken:
            continue
        cx, cy = grid.center(*grid.col_row(c))
        score = (owner[c] != state, math.hypot(cx - x, cy - y))
        if best is None or score < best[0]:
            best = (score, c)
    return best[1] if best else None


FOOTPRINT_MAJORITY = 4  # of a cell's 7 county samples
PEERS = 5
PROVINCE_KEY = "24"  # the province's key in the statcan_citizens areas
RANK_KEYS = ["population", "gdp", "gdp_per_capita", "growth"] + [y["key"] for y in YIELDS]


def footprints(world: dict, members: dict[str, list[str]]) -> dict[str, set[int]]:
    """CBSA code → Quebec land cells where at least FOOTPRINT_MAJORITY of the 7 county samples are member counties."""
    cbsa_of = {g: code for code, geoids in members.items() for g in geoids}
    by_index = [cbsa_of.get(g) for g in world["counties"]]
    out: dict[str, set[int]] = {}
    for cell, s in enumerate(world["county_samples"]):
        if not s or world["owner"][cell] < 0:
            continue
        votes: dict[str, int] = {}
        for k in s:
            code = by_index[k] if k >= 0 else None
            if code:
                votes[code] = votes.get(code, 0) + 1
        for code, n in votes.items():
            if n >= FOOTPRINT_MAJORITY:
                out.setdefault(code, set()).add(cell)
    return out


def pop_series(pep: dict | None, code: str, members: list[str] | None) -> dict | None:
    """{year: population} from the PEP metro file, or None (missing, or a different county list, as for growth)."""
    rec = pep["cbsa"].get(code) if pep else None
    if not rec or not rec.get("pop") or (members is not None and set(members) != set(rec["counties"])):
        return None
    return {str(y): (round(v) if v is not None else None) for y, v in zip(pep["years"], rec["pop"])}


def add_ranks(cities: list[dict]) -> None:
    """ranks: 1 = highest among all cities, null where the value is null (cities are sorted by population,
    so ties keep population order). peers: the PEERS cities closest in population (by ratio)."""
    def value(c, key):
        if key == "gdp_per_capita":
            return c["gdp"] / c["population"] if c.get("gdp") is not None and c.get("population") else None
        if key in ("population", "gdp", "growth"):
            return c.get(key)
        return c["yields"].get(key)

    for c in cities:
        c["ranks"] = {}
    for key in RANK_KEYS:
        have = [c for c in cities if value(c, key) is not None]
        have.sort(key=lambda c: -value(c, key))  # stable: ties stay in population order
        for r, c in enumerate(have, 1):
            c["ranks"][key] = r
        for c in cities:
            c["ranks"].setdefault(key, None)
    for i, c in enumerate(cities):
        lp = math.log(c["population"])
        near = sorted((abs(math.log(o["population"]) - lp), j) for j, o in enumerate(cities) if j != i)
        c["peers"] = [cities[j]["id"] for _, j in near[:PEERS]]


def norm_name(name: str) -> str:
    return name.replace("–", "-").strip().lower()


def earnings(rec: dict | None, year: int) -> dict | None:
    """The `earnings` object (see docs/DATA_CONTRACTS.md) from a cra_sipr record {returns, total, <source>: [n, $]},
    or None when the CRA has no such area. A figure the CRA withholds is None, never 0; averages are means."""
    if not rec or not rec.get("returns"):
        return None
    earners, dollars = rec["employment"]
    total = rec.get("total")
    return {
        "year": year,
        "returns": rec["returns"],
        "earners": earners,
        "average_employment": round(dollars / earners) if earners and dollars is not None else None,
        "average_total": round(total / rec["returns"]) if total is not None else None,
        "mix": {k: round(rec[k][1] / total, 4) if total and rec[k][1] is not None else None for k in EARNINGS_SOURCES},
    }


def gdp_profile(rec: dict | None, years: list[int], sectors: dict[str, str], year: int) -> dict:
    """The `gdp` argument of economy() from an isq_gdp area record {"T001": [per year], "<NAICS code>": [per year]}.

    `undisclosed` is the total minus the industries that are published, when some are withheld ("X"), so shares can
    be taken of the real total."""
    if not rec:
        return {"total": None, "year": year, "by_industry": None, "undisclosed": None}
    i = years.index(year)
    total = rec["T001"][i]
    by = {key: rec[code][i] for code, key in sectors.items()}
    undisclosed = None
    if total is not None and any(v is None for v in by.values()):
        undisclosed = max(0, total - sum(v for v in by.values() if v is not None))
    return {"total": total, "year": year, "by_industry": by, "undisclosed": undisclosed}


def ring_centroid(ring: list[tuple[float, float]]) -> tuple[float, float]:
    """Area-weighted centroid of a ring (falls back to the vertex mean for a degenerate ring)."""
    a = cx = cy = 0.0
    for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]):
        cross = x0 * y1 - x1 * y0
        a += cross
        cx += (x0 + x1) * cross
        cy += (y0 + y1) * cross
    if abs(a) < 1e-12:
        return sum(p[0] for p in ring) / len(ring), sum(p[1] for p in ring) / len(ring)
    return cx / (3 * a), cy / (3 * a)


def largest_ring(rings: list) -> list:
    def area(r):
        return abs(sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(r, r[1:] + r[:1])))

    return max(rings, key=area)


def city_point(cma: dict, centres: list[dict]) -> tuple[float, float, str]:
    """(lon, lat, how): the centre of the largest population centre whose centroid lies in the CMA/CA outline,
    else the centroid of the outline's largest ring."""
    shape = Shape(cma["rings"])
    best = None
    for c in centres:
        lon, lat = ring_centroid(largest_ring(c["rings"]))
        if shape.contains(lon, lat) and (best is None or c["land_km2"] > best[0]):
            best = (c["land_km2"], lon, lat, c["name"])
    if best:
        return best[1], best[2], "centre"
    lon, lat = ring_centroid(largest_ring(cma["rings"]))
    return lon, lat, "contour"


def cma_footprints(grid: HexGrid, owner: list[int], proj: MapProjection, cmas: list[dict]) -> dict[str, set[int]]:
    """uid → land cells where at least FOOTPRINT_MAJORITY of the 7 sample points fall inside the CMA/CA outline."""
    r = grid.radius
    offsets = [(0.0, 0.0)] + [
        (0.6 * r * math.cos(math.radians(60 * k - 30)), 0.6 * r * math.sin(math.radians(60 * k - 30))) for k in range(6)
    ]
    out: dict[str, set[int]] = {}
    for cma in cmas:
        shape = Shape([[proj(lon, lat) for lon, lat in ring] for ring in cma["rings"]])
        x0, y0, x1, y1 = shape.bbox
        cells = set()
        for i in range(grid.size):
            if owner[i] < 0:
                continue
            cx, cy = grid.center(*grid.col_row(i))
            if cx < x0 - r or cx > x1 + r or cy < y0 - r or cy > y1 + r:
                continue
            if sum(shape.contains(cx + dx, cy + dy) for dx, dy in offsets) >= FOOTPRINT_MAJORITY:
                cells.add(i)
        out[cma["uid"]] = cells
    return out


def rent_burden(rent: int | None, income: int | None) -> float | None:
    """Median monthly rent × 12 ÷ median household income: a ratio of two medians, not the share of renters in difficulty."""
    return round(rent * 12 / income, 4) if rent and income else None


def footprint_mean(fp: Counter, geoids: list[str], cells_in: Counter, pop: dict, values: dict) -> int | None:
    """Mean of the MRC values over a city's footprint, each MRC weighted by its population inside the footprint
    (its population × the share of its hexes the footprint holds); None when no touched MRC has a value."""
    num = den = 0.0
    for k, n in fp.items():
        g = geoids[k]
        v, p = values.get(g), pop.get(g)
        if v is None or not p:
            continue
        w = p * n / cells_in[k]
        num, den = num + v * w, den + w
    return int(round(num / den)) if den else None


def build() -> None:
    world = load_interim("_world")
    bounds = load_interim("statcan_boundaries")
    pop_payload = load_interim_payload("statcan_population")
    pop = pop_payload["data"]
    gdp_payload = load_interim_payload("isq_gdp")
    gdp = gdp_payload["data"]
    isq_rmr = {norm_name(name): rec for name, rec in gdp["rmr"].items()}
    census_payload = load_interim_payload("statcan_industry")
    census = census_payload["data"]["areas"]
    cra_payload = load_interim_payload("cra_sipr")
    cra = cra_payload["data"]
    incomes = load_interim("statcan_citizens")["areas"]
    housing = load_interim("mamh_profil_financier")
    proj = MapProjection(**world["projection"])
    grid = HexGrid(**world["grid"])
    owner = world["owner"]

    region_abbr = {s["fips"]: s["abbr"] for s in bounds["states"]}
    region_abbr_by_index = [region_abbr[f] for f in world["states"]]
    years = pop["years"]
    end, start = years[-1], BASELINE_YEAR
    i_end, i_start = years.index(end), years.index(start)
    series_years = [y for y in years if y >= SERIES_FROM]

    cities, how_placed, no_pop, no_census = [], {}, [], []
    for cma in bounds["cmas"]:
        uid = cma["uid"]
        area = pop["areas"].get(uid)
        if not area or not area["pop"][i_end]:
            no_pop.append(cma["name"])
            continue
        lon, lat, how = city_point(cma, bounds["centres"])
        how_placed.setdefault(how, []).append(cma["name"])
        x, y = proj(lon, lat)

        rec = dict(census.get(uid) or {})
        if not rec:
            no_census.append(cma["name"])
        rec["population"] = area["pop"][i_end]
        g = gdp_profile(isq_rmr.get(norm_name(cma["name"])), gdp["years"], gdp["sectors"], gdp["year"])
        growth = rate(area["pop"][i_end], area["pop"][i_start])
        full = f"{cma['name']} ({cma['kind']}{', partie du Québec' if uid in PARTIAL else ''})"
        cities.append(
            {
                "id": cma["puid"],
                "name": cma["name"],
                "full": full,
                "states": [],  # filled from the footprint below
                "metro": cma["kind"] == "RMR",
                "capital": uid == CAPITAL_UID,
                "x": round(x, 1),
                "y": round(y, 1),
                "cell": grid.cell_at(x, y),
                **economy(rec, g),
                "earnings": earnings(cra["areas"].get(cma["puid"]), cra["year"]),
                "growth": growth,
                "growth_years": [start, end],
                "counties": [],  # filled from the footprint below
                "pop_series": {str(y): area["pop"][years.index(y)] for y in series_years},
                "_uid": uid,
            }
        )
    cities.sort(key=lambda c: -c["population"])

    # Banner cells: on Quebec land, one city per cell where possible (bigger cities choose first).
    taken: set[int] = set()
    snapped, moved, shared = [], [], []
    for c in cities:
        cell = c["cell"]
        if cell < 0 or owner[cell] < 0:
            cell = nearest_land(grid, owner, max(cell, 0), c["x"], c["y"], -1)
            snapped.append(c["name"])
        if cell in taken:
            alt = free_cell(grid, owner, taken, cell, c["x"], c["y"], owner[cell])
            if alt is None:
                shared.append(c["name"])
            else:
                cell = alt
                moved.append(c["name"])
        taken.add(cell)
        c["cell"] = cell

    feet = cma_footprints(grid, owner, proj, bounds["cmas"])
    county_geoid = world["counties"]
    cells_in = Counter(k for k in world["county"] if k >= 0)  # land hexes of each MRC
    mrc_pop = {g: (pop["divisions"].get(g, {}).get("pop") or [None] * (i_end + 1))[i_end] for g in county_geoid}
    mrc_home = {g: d["home_value"] for g, d in housing["divisions"].items()}
    own_only = []
    for c in cities:
        cells = set(feet.get(c["_uid"], set()))
        if not cells:
            own_only.append(c["name"])
        cells.add(c["cell"])
        c["footprint"] = sorted(cells)
        # Regions and MRCs of the footprint, the banner cell's first.
        count: dict[int, int] = {}
        for k in c["footprint"]:
            count[owner[k]] = count.get(owner[k], 0) + 1
        first = owner[c["cell"]]
        order = sorted(count, key=lambda o: (o != first, -count[o]))
        c["states"] = [region_abbr_by_index[o] for o in order if o >= 0]
        c["counties"] = sorted({county_geoid[world["county"][k]] for k in c["footprint"] if world["county"][k] >= 0})
        area = incomes.get(c["id"][-3:]) or {}
        c["median_income"] = area.get("income", {}).get("median")
        c["median_rent"] = area.get("rent", {}).get("median")
        c["rent_burden"] = rent_burden(c["median_rent"], c["median_income"])
        c["home_value"] = footprint_mean(Counter(world["county"][k] for k in c["footprint"] if world["county"][k] >= 0),
                                         county_geoid, cells_in, mrc_pop, mrc_home)
        del c["_uid"]
    add_ranks(cities)
    no_growth = [c["name"] for c in cities if c["growth"] is None]
    no_gold = [c["name"] for c in cities if c["yields"]["gold"] is None]

    print(f"    {len(cities)} villes ({sum(c['metro'] for c in cities)} RMR, {sum(not c['metro'] for c in cities)} AR)")
    for label, items in (
        ("sans estimation de population", no_pop),
        ("sans données du recensement", no_census),
        ("placées au centre de leur contour (aucun centre de population)", how_placed.get("contour", [])),
        ("ramenées d'une cellule d'eau ou étrangère", snapped),
        ("déplacées vers une cellule voisine libre", moved),
        ("partageant encore une cellule", shared),
        ("avec une empreinte d'un seul hexagone (aucune cellule à majorité)", own_only),
        ("sans croissance", no_growth),
        ("sans PIB (AR)", no_gold),
    ):
        if items:
            print(f"    {len(items)} {label}: {', '.join(items[:8])}{' …' if len(items) > 8 else ''}")

    # The "nation" of this map is Quebec.
    q_rec = dict(census[PROVINCE_UID])
    q_rec["population"] = pop["quebec"][i_end]
    nation = economy(q_rec, gdp_profile(gdp["ra"]["Total"], gdp["years"], gdp["sectors"], gdp["year"]))
    nation["growth"] = rate(pop["quebec"][i_end], pop["quebec"][i_start])
    nation["growth_years"] = [start, end]
    nation["median_income"] = incomes[PROVINCE_KEY]["income"]["median"]
    nation["median_rent"] = incomes[PROVINCE_KEY]["rent"]["median"]
    nation["rent_burden"] = rent_burden(nation["median_rent"], nation["median_income"])
    nation["home_value"] = housing["province"]
    nation["earnings"] = earnings(cra["province"], cra["year"])
    no_earnings = [c["name"] for c in cities if c["earnings"] is None]
    if no_earnings:
        print(f"    {len(no_earnings)} sans déclarations de revenus de l'ARC: {', '.join(no_earnings)}")
    write_web("cities.json", cities)
    write_web(
        "nation.json",
        {
            "vintage": f"{census_payload['vintage']}; {pop_payload['vintage']}",
            "year": 2021,
            "gdp_vintage": gdp_payload["vintage"],
            "earnings_vintage": cra_payload["vintage"],
            "nation": nation,
            "yields": YIELDS,
            "industries": {k: label for k, (_, label) in INDUSTRY_LINES.items()},
            "gdp_industries": GDP_INDUSTRIES,
        },
    )


EARNINGS_KEYS = ["year", "returns", "earners", "average_employment", "average_total", "mix"]
PLAUSIBLE_AVERAGE = (15_000, 200_000)  # CAD per filer: outside this, a unit slip is more likely than a real city


def _earnings_problems(tag: str, e) -> tuple[list[str], list[str]]:
    """(failures, warnings) for one `earnings` object (a city's or the nation's)."""
    if not isinstance(e, dict) or set(e) != set(EARNINGS_KEYS):
        return [f"{tag} : earnings doit avoir exactement les clés {EARNINGS_KEYS}"], []
    fails, warns = [], []
    num = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)  # noqa: E731
    if not (isinstance(e["returns"], int) and e["returns"] > 0):
        fails.append(f"{tag} : returns doit être un entier > 0")
    elif e["earners"] is not None and not (isinstance(e["earners"], int) and 0 <= e["earners"] <= e["returns"]):
        fails.append(f"{tag} : earners doit être un entier entre 0 et returns")
    for k in ("average_employment", "average_total"):
        v = e[k]
        if v is not None and not (num(v) and v > 0):
            fails.append(f"{tag} : {k} doit être nul ou > 0 (jamais 0 pour une donnée absente)")
        elif v is not None and not PLAUSIBLE_AVERAGE[0] <= v <= PLAUSIBLE_AVERAGE[1]:
            warns.append(f"{tag} : {k} {v} hors de la plage plausible {PLAUSIBLE_AVERAGE}")
    mix = e["mix"]
    if not (isinstance(mix, dict) and set(mix) == set(EARNINGS_SOURCES)
            and all(v is None or (num(v) and 0 <= v <= 1) for v in mix.values())):
        fails.append(f"{tag} : mix doit avoir les sources {EARNINGS_SOURCES}, chacune nulle ou entre 0 et 1")
    elif all(v is not None for v in mix.values()) and not 0.9 <= sum(mix.values()) <= 1.1:
        warns.append(f"{tag} : les parts du mix totalisent {sum(mix.values()):.3f}")
    return fails, warns


def check(web_dir) -> list[tuple[str, str]]:
    """The `earnings` of cities.json and nation.json. A missing file, or a file built before earnings, is a NOTE."""
    base = Path(web_dir)
    path = base / "cities.json"
    if not path.exists():
        return [("NOTE", "cities.json non construit : revenus de l'ARC non vérifiés")]
    cities = [c for c in json.loads(path.read_text(encoding="utf-8")) if isinstance(c, dict)]
    if not any("earnings" in c for c in cities):
        return [("NOTE", "cities.json sans revenus de l'ARC (champ earnings absent)")]
    fails, warns, values = [], [], []
    for c in cities:
        e = c.get("earnings", "missing")
        if e is None or e == "missing":
            warns.append(f"{c.get('id')} {c.get('name')} : aucune donnée de l'ARC")
            continue
        f, w = _earnings_problems(f"cities.json {c.get('id')}", e)
        fails += f
        warns += w
        if e.get("average_employment") is not None:
            values.append(e["average_employment"])
    nation_path = base / "nation.json"
    nat = None
    if nation_path.exists():
        nat = (json.loads(nation_path.read_text(encoding="utf-8")).get("nation") or {}).get("earnings")
        if nat is None:
            warns.append("nation.json : nation.earnings absent")
        else:
            f, w = _earnings_problems("nation.json nation", nat)
            fails += f
            warns += w
    out = [("FAIL", m) for m in fails[:10]] + [("WARN", m) for m in warns[:10]]
    if not fails and values:
        money = lambda v: f"{v:,}".replace(",", " ")  # noqa: E731
        qc = f" (Québec : {money(nat['average_employment'])} $)" if nat and nat.get("average_employment") else ""
        out.insert(0, ("PASS", f"revenus de l'ARC : {len(values)} villes, revenu d'emploi moyen de "
                               f"{money(min(values))} $ à {money(max(values))} ${qc}"))
    return out
