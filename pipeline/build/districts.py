"""Districts: real industry specialisation (Census 2021, 20 NAICS sectors) as strategy-game districts, per city and MRC.

Employment is the census count of employed residents by sector (place of residence, not of the employer), randomly
rounded to a multiple of 5; the census withholds some sectors of small areas. A district sums its sectors; a withheld
sector is left out of the sum, so such a value is a lower bound (`suppressed` counts them, `lower_bound` flags it); a
district whose sectors are all withheld is null, never 0.

Location quotient (LQ) = (area jobs in the district's sectors ÷ area jobs in all sectors) ÷ (the same ratio for Quebec).

The rule (published in the file as `rule`):
* A district **appears** when its LQ is at least MIN_LQ and it has at least MIN_JOBS jobs or MIN_SHARE of the area's jobs.
* Districts are ranked by strength = jobs above the provincial norm (emp - emp / LQ); up to MAX_PER_CITY are kept.
  Harbor needs a footprint hex on or next to water or on a mapped river.
* The city type `badge` comes from the strongest district, unless another listed district is extreme (LQ >= BADGE_LQ and
  >= BADGE_SHARE of the area's jobs), in which case the strongest such district wins. Its label is the sector's
  nickname when that sector alone has an LQ of at least SPECIALTY_LQ, else the district's generic nickname. No district
  means no badge ("diversified"). The national capital's government district is labelled "Capitale nationale".

The census has no wages, jobs by employer, military or detailed industries, so there is no Encampment or Aerodrome
district, no average pay and no year-on-year change (`avg_pay`, `oty_pct` are null).
"""

from __future__ import annotations

import json
from pathlib import Path

from ..core.hexgrid import HexGrid
from ..core.paths import WEB_DATA
from ..core.store import load_interim, load_interim_payload, write_web

REQUIRES = ["statcan_industry", "_world", "cities.json", "world.json"]
PRODUCES = ["districts.json"]

MIN_LQ = 1.25
MIN_JOBS = 500
MIN_SHARE = 0.02
SPECIALTY_LQ = 3.0
MAX_PER_CITY = 5
TOP_INDUSTRIES = 8
BADGE_LQ = 4.0
BADGE_SHARE = 0.05
MIN_TOP_JOBS = 200

SECTORS = {
    "11": "Agriculture, foresterie, pêche et chasse", "21": "Extraction minière, exploitation en carrière, pétrole et gaz",
    "22": "Services publics", "23": "Construction", "31-33": "Fabrication", "41": "Commerce de gros",
    "44-45": "Commerce de détail", "48-49": "Transport et entreposage",
    "51": "Industrie de l'information et industrie culturelle", "52": "Finance et assurances",
    "53": "Services immobiliers et location", "54": "Services professionnels, scientifiques et techniques",
    "55": "Gestion de sociétés et d'entreprises", "56": "Services administratifs et de soutien, gestion des déchets",
    "61": "Services d'enseignement", "62": "Soins de santé et assistance sociale", "71": "Arts, spectacles et loisirs",
    "72": "Hébergement et restauration", "81": "Autres services (sauf les administrations publiques)",
    "91": "Administrations publiques",
}

RULE_TEXT = (
    f"Un district apparaît quand les emplois de ses secteurs ont un quotient de localisation (la part des emplois de la "
    f"ville dans ces secteurs divisée par la part du Québec) d'au moins {MIN_LQ:g} et qu'ils sont au moins "
    f"{MIN_JOBS:,} ou {MIN_SHARE:.0%} des emplois de la ville. Les districts sont classés selon le nombre d'emplois "
    f"au-dessus de la norme provinciale (emplois moins emplois divisés par le quotient); au plus {MAX_PER_CITY} par ville. "
    "Un Port exige aussi un hexagone de la ville sur l'eau, au bord de l'eau ou sur un cours d'eau cartographié. Les "
    "emplois sont ceux des personnes en emploi selon leur lieu de résidence (Recensement de 2021, 20 secteurs du SCIAN), "
    "arrondis aléatoirement à un multiple de 5; un secteur supprimé par le recensement est laissé de côté, de sorte que "
    f"la valeur est un minimum. Le type de la ville porte le nom de son district le plus fort, ou d'un district extrême "
    f"(quotient d'au moins {BADGE_LQ:g} et {BADGE_SHARE:.0%} des emplois de la ville) quand il y en a un."
)


def _d(id, name, color, sectors, badge, labels, description, caveat=None):
    return {
        "id": id, "name": name, "icon": "d-" + id.replace("_", "-"), "color": color, "naics": sectors,
        "sub": {s: SECTORS[s] for s in sectors}, "badge": {"id": badge[0], "label": badge[1], "labels": labels},
        "description": description, "caveat": caveat,
    }


CATALOG = [
    _d("campus", "Campus", "#4a7bd0", ["54", "61"], ("scientific", "Ville du savoir"),
       {"54": "Ville technoscientifique", "61": "Ville de l'enseignement"},
       "Science et savoir : services professionnels, scientifiques et techniques, et services d'enseignement.",
       "Le secteur de l'enseignement compte aussi les écoles primaires et secondaires, présentes partout."),
    _d("commercial_hub", "Plaque commerciale", "#d0a23a", ["52"], ("commercial", "Ville financière"),
       {"52": "Ville financière"}, "Finance et assurances : banques, courtiers, assureurs."),
    _d("industrial_zone", "Zone industrielle", "#c2643a", ["31-33", "21"], ("industrial", "Ville d'usines"),
       {"31-33": "Ville d'usines", "21": "Ville minière"},
       "Fabrication, ainsi qu'extraction minière et exploitation en carrière (le foyer des centrales et des mines)."),
    _d("harbor", "Port", "#2f8fb0", ["48-49"], ("maritime", "Ville de transport"), {"48-49": "Ville de transport"},
       "Transport et entreposage : transport par eau, camion, rail et air, manutention et entrepôts.",
       "Seulement pour les villes qui ont un hexagone sur l'eau, au bord de l'eau ou sur un cours d'eau cartographié. "
       "Le recensement ne sépare pas le transport maritime des autres modes."),
    _d("theater_square", "Place des spectacles", "#a15bc4", ["51", "71"], ("cultural", "Ville culturelle"),
       {"51": "Ville des médias", "71": "Ville des arts"},
       "Culture et médias : industrie de l'information et industrie culturelle, arts, spectacles et loisirs."),
    _d("entertainment_complex", "Complexe de divertissement", "#d0508a", ["72"], ("entertainment", "Ville touristique"),
       {"72": "Ville touristique"}, "Hébergement et restauration : hôtels, auberges, restaurants, bars."),
    _d("government_plaza", "Place du gouvernement", "#8a9a5b", ["91"], ("governmental", "Ville gouvernementale"),
       {"91": "Ville gouvernementale"},
       "Administrations publiques : fédérale, provinciale, municipale et autochtone, y compris la défense civile."),
    _d("aqueduct", "Aqueduc et barrage", "#3aa0a0", ["22"], ("utility", "Ville de l'énergie"),
       {"22": "Ville de l'énergie"}, "Services publics : production et distribution d'électricité, eau, gaz."),
]
BY_ID = {d["id"]: d for d in CATALOG}


class Metrics:
    """Sector jobs of one area (None for a sector the census withheld) against the province."""

    def __init__(self, province: dict):
        self.total = province["employed"]
        self.sectors = province["sectors"]

    def prov(self, codes: list[str]) -> int:
        return sum(self.sectors[c] or 0 for c in codes)

    def industry(self, area: dict, codes: list[str]) -> dict:
        """{emp, suppressed}; emp None when every sector is withheld."""
        vals = [area["sectors"].get(c) for c in codes]
        known = [v for v in vals if v is not None]
        return {"emp": sum(known) if known else None, "suppressed": len(vals) - len(known)}


def _r(x, nd=3):
    return None if x is None else round(x, nd)


def lq(emp, total, prov_emp, prov_total):
    if emp is None or not total or not prov_emp or not prov_total:
        return None
    return (emp / total) / (prov_emp / prov_total)


def excess(emp, q) -> float:
    """Jobs above the provincial norm: emp - emp / LQ (0 when LQ <= 1)."""
    return emp * (1 - 1 / q) if emp and q and q > 1 else 0.0


def evaluate(m: Metrics, area: dict, wet: bool = True) -> list[dict]:
    """Every district that passes the rule for this area, strongest first (max MAX_PER_CITY)."""
    out = []
    total = area["employed"]
    if not total:
        return out
    for d in CATALOG:
        if d["id"] == "harbor" and not wet:
            continue
        v = m.industry(area, d["naics"])
        if v["emp"] is None:
            continue
        dlq = lq(v["emp"], total, m.prov(d["naics"]), m.total)
        share = v["emp"] / total
        if not (dlq is not None and dlq >= MIN_LQ and (v["emp"] >= MIN_JOBS or share >= MIN_SHARE)):
            continue
        subs = []
        for code in d["naics"]:
            s = m.industry(area, [code])
            if s["emp"] is None or not s["emp"]:
                continue
            slq = lq(s["emp"], total, m.prov([code]), m.total)
            if slq is not None and slq > 1:
                subs.append((code, slq, s["emp"], excess(s["emp"], slq)))
        best = max(subs, key=lambda x: x[3], default=None)
        out.append({
            "id": d["id"], "lq": _r(dlq, 2), "emp": v["emp"], "share": _r(share, 4), "avg_pay": None,
            "sub": best[0] if best else None, "sub_lq": _r(best[1], 2) if best else None,
            "sub_emp": best[2] if best else None, "sub_lower_bound": False if best else None,
            "via": "broad", "strength": round(excess(v["emp"], dlq)),
            "suppressed": v["suppressed"], "lower_bound": v["suppressed"] > 0,
        })
    out.sort(key=lambda r: -r["strength"])
    return out[:MAX_PER_CITY]


def badge_district(dists: list[dict]) -> dict | None:
    """The district the city type is named after: the strongest, unless a listed district is extreme."""
    if not dists:
        return None
    extreme = [d for d in dists if d["lq"] is not None and d["lq"] >= BADGE_LQ and (d["share"] or 0) >= BADGE_SHARE]
    return max(extreme, key=lambda d: d["strength"]) if extreme else dists[0]


def badge_for(best: dict | None, capital: bool = False) -> dict | None:
    if not best:
        return None
    d = BY_ID[best["id"]]
    sub = best["sub"]
    use_sub = sub is not None and best["sub_lq"] is not None and best["sub_lq"] >= SPECIALTY_LQ
    label = d["badge"]["labels"].get(sub, d["badge"]["label"]) if use_sub else d["badge"]["label"]
    if capital and d["id"] == "government_plaza":
        label = "Capitale nationale"
    nb = lambda x: f"{x:.1f}".replace(".", ",")  # noqa: E731
    if use_sub:
        ge = "≥ " if best.get("sub_lower_bound") else ""
        text = f"{d['sub'][sub]} : {ge}{nb(best['sub_lq'])} × la part provinciale des emplois"
    else:
        ge = "≥ " if best.get("lower_bound") else ""
        text = f"{d['name']} : {ge}{nb(best['lq'])} × la part provinciale des emplois"
    return {"id": d["badge"]["id"], "label": label, "district": d["id"], "text": text, "basis": "recensement"}


def wet_cities(cities: list[dict], world_i: dict, world: dict) -> set[str]:
    """Ids of cities with a footprint hex on or next to water, or on a mapped river."""
    grid = HexGrid(**world_i["grid"])
    water = world_i["water"]
    river_cells = set()
    for r in world.get("rivers") or []:
        pts = r.get("pts") or []
        for i in range(0, len(pts) - 3, 2):
            x0, y0, x1, y1 = pts[i], pts[i + 1], pts[i + 2], pts[i + 3]
            n = max(1, int(((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5 / 4))
            for k in range(n + 1):
                c = grid.cell_at(x0 + (x1 - x0) * k / n, y0 + (y1 - y0) * k / n)
                if c is not None and 0 <= c < len(water):
                    river_cells.add(c)
    out = set()
    for c in cities:
        cells = c.get("footprint") or ([c["cell"]] if c.get("cell") is not None else [])
        for cell in cells:
            if cell in river_cells or any(water[n] > 0 for n in [cell, *grid.neighbours(cell)]):
                out.add(c["id"])
                break
    return out


def top_industries(m: Metrics, area: dict) -> list[dict]:
    total, top = area["employed"], []
    for code in SECTORS:
        emp = area["sectors"].get(code)
        if emp is None or emp < MIN_TOP_JOBS:
            continue
        ilq = lq(emp, total, m.prov([code]), m.total)
        if ilq is None:
            continue
        top.append({"naics": code, "emp": emp, "lq": _r(ilq, 2), "avg_pay": None, "oty_pct": None,
                    "suppressed": 0, "lower_bound": False})
    top.sort(key=lambda r: -r["lq"])
    return top[:TOP_INDUSTRIES]


def build() -> None:
    payload = load_interim_payload("statcan_industry")
    data = payload["data"]
    areas, divisions = data["areas"], data["divisions"]
    m = Metrics(areas["24"])
    world_i = load_interim("_world")
    cities = json.loads((WEB_DATA / "cities.json").read_text(encoding="utf-8"))
    world = json.loads((WEB_DATA / "world.json").read_text(encoding="utf-8"))
    wet = wet_cities(cities, world_i, world)

    out_cities: dict[str, dict | None] = {}
    for c in cities:
        area = areas.get(c["id"][-3:])
        if not area or not area.get("employed"):
            out_cities[c["id"]] = None
            continue
        dists = evaluate(m, area, c["id"] in wet)
        known = sum(1 for s in SECTORS if area["sectors"].get(s) is not None)
        out_cities[c["id"]] = {
            "emp": area["employed"], "avg_pay": None, "counties": [known, len(SECTORS)],
            "top": top_industries(m, area), "districts": dists,
            "badge": badge_for(badge_district(dists), bool(c.get("capital"))),
        }

    out_counties = {}
    for geoid, area in sorted(divisions.items()):
        if not area.get("employed"):
            continue
        dists = evaluate(m, area, True)
        out_counties[geoid] = {"emp": area["employed"], "districts": [[d["id"], d["lq"], d["emp"]] for d in dists]}

    doc = {
        "version": 1,
        "vintage": payload.get("vintage") or "Recensement de 2021",
        "year": 2021,
        "sources": ["statcan_industry"],
        "rule": {"min_lq": MIN_LQ, "min_jobs": MIN_JOBS, "min_share": MIN_SHARE, "specialty_lq": SPECIALTY_LQ,
                 "max_per_city": MAX_PER_CITY, "harbor_needs_water": True, "badge_lq": BADGE_LQ,
                 "badge_share": BADGE_SHARE, "text": RULE_TEXT,
                 "county_note": "Les districts des MRC suivent la même règle, sans l'exigence d'eau du Port."},
        "catalog": [dict(d, naics=list(d["naics"])) for d in CATALOG],
        "industries": {c: {"title": t, "us_emp": m.prov([c]), "qc_emp": m.prov([c])} for c, t in SECTORS.items()},
        "national": {"emp": m.total, "avg_pay": None},
        "cities": out_cities,
        "counties": out_counties,
    }
    write_web("districts.json", doc)
    withs = [c for c in out_cities.values() if c and c["districts"]]
    print(f"    {len(withs)} villes avec au moins un district; {sum(1 for c in out_cities.values() if c and c['badge'])} avec un type")


# ---------------------------------------------------------------------------------------------- check


def check(web_dir: Path) -> list[tuple[str, str]]:
    path = Path(web_dir) / "districts.json"
    if not path.exists():
        return [("NOTE", "districts.json non construit (facultatif)")]
    d = json.loads(path.read_text(encoding="utf-8"))
    bad = []
    if d.get("version") != 1:
        bad.append("version doit valoir 1")
    ids = {c.get("id") for c in d.get("catalog") or []}
    if not ids or not isinstance(d.get("rule", {}).get("text"), str):
        bad.append("catalogue ou règle manquants")
    cities_path = Path(web_dir) / "cities.json"
    city_ids = {c["id"] for c in json.loads(cities_path.read_text(encoding="utf-8"))} if cities_path.exists() else None
    industries = d.get("industries") or {}
    for cid, row in (d.get("cities") or {}).items():
        if city_ids is not None and cid not in city_ids:
            bad.append(f"ville {cid} absente de cities.json")
        if row is None:
            continue
        if not isinstance(row.get("emp"), int) or row["emp"] <= 0:
            bad.append(f"ville {cid} : emp doit être un entier > 0")
        seen = set()
        for x in row.get("districts") or []:
            if x["id"] not in ids or x["id"] in seen:
                bad.append(f"ville {cid} : district {x['id']!r} inconnu ou en double")
            seen.add(x["id"])
            if x.get("lq") is None or x["lq"] < d["rule"]["min_lq"]:
                bad.append(f"ville {cid} : district {x['id']} sous le quotient minimal")
            if not isinstance(x.get("emp"), int) or x["emp"] <= 0:
                bad.append(f"ville {cid} : district {x['id']} sans emplois")
        if len(row.get("districts") or []) > d["rule"]["max_per_city"]:
            bad.append(f"ville {cid} : trop de districts")
        for t in row.get("top") or []:
            if t["naics"] not in industries:
                bad.append(f"ville {cid} : secteur {t['naics']} inconnu")
        b = row.get("badge")
        if b is not None and b.get("district") not in ids:
            bad.append(f"ville {cid} : insigne d'un district inconnu")
    for geoid, row in (d.get("counties") or {}).items():
        for x in row.get("districts") or []:
            if x[0] not in ids:
                bad.append(f"MRC {geoid} : district {x[0]!r} inconnu")
    out = [("FAIL", f"districts.json : {m}") for m in bad[:10]]
    if len(bad) > 10:
        out.append(("FAIL", f"districts.json : … et {len(bad) - 10} autres problèmes"))
    if not bad:
        n = sum(1 for r in (d.get("cities") or {}).values() if r and r.get("districts"))
        out.append(("PASS", f"districts.json : {n} villes avec districts, {len(d.get('counties') or {})} MRC"))
    return out
