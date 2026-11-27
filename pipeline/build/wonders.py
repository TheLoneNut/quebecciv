"""Wonders: national parks, declared heritage sites and a few classified buildings, each picked by a published rule.

* national_park: the 15 largest national parks (Quebec's Sépaq parks and Parks Canada's), by legal area.
* park_unit: the 5 largest other park units: national park reserves, the Saguenay–St. Lawrence marine park and the
  National Capital Commission's Gatineau Park.
* heritage_site: every heritage site declared by the Quebec government (Vieux-Québec, Vieux-Montréal, Percé ...),
  ranked by area.
* landmark: a short hand-picked list of buildings classified by the minister, spread across the regions.

No visitor, enrolment or research-spending figure is published as open data for Quebec, so nothing is ranked by
attendance and there is no university rule. Writes web/data/wonders.json (loaded eagerly; a few tens of kB).
"""

from __future__ import annotations

import json
import math
import re
import unicodedata
from collections import Counter
from pathlib import Path

from ..core.store import load_interim, load_interim_payload, write_web
from .cities import largest_ring, ring_centroid
from .locator import Locator

REQUIRES = ["_world", "melccfp_parks", "mcc_heritage", "statcan_boundaries", "cities.json"]
PRODUCES = ["wonders.json"]

N_PARKS, N_UNITS = 15, 5
PARK_DESIGNATIONS = {"Parc national", "Parc national du Canada"}

# Hand-picked classified buildings (Répertoire du patrimoine culturel bien_id → name), spread across the regions.
LANDMARKS = {
    92771: "Basilique-cathédrale Notre-Dame-de-Québec",
    92534: "Château De Ramezay",
    93438: "Cathédrale d'Amos",
    93235: "Cathédrale du Christ-Roi",
    156222: "Chapelle de l'Oratoire-Saint-Joseph",
    92985: "Église Notre-Dame-de-la-Visitation",
    111541: "Cathédrale de Saint-Germain",
    92934: "Hôtel de ville de Sherbrooke",
    123185: "Château Logue",
    93641: "Chapelle Sainte-Anne-de-l'Île-Providence",
    92932: "Séminaire de Nicolet",
    92963: "Co-cathédrale Saint-Antoine-de-Padoue",
}

RULES = [
    {"id": "national_park", "kind": "natural", "year": None,
     "text": f"Les {N_PARKS} plus grands parcs nationaux du Québec et du Canada situés au Québec, selon la superficie "
             "légale (Registre des aires protégées du ministère de l'Environnement). Aucune donnée de fréquentation "
             "n'est publiée : la taille, non la popularité, les classe."},
    {"id": "park_unit", "kind": "natural", "year": None,
     "text": f"Les {N_UNITS} plus grandes autres unités de parc, selon la superficie légale : réserves de parc national, "
             "parc marin du Saguenay–Saint-Laurent et parc de la Gatineau (Commission de la capitale nationale)."},
    {"id": "heritage_site", "kind": "landmark", "year": None,
     "text": "Tous les sites patrimoniaux déclarés par le gouvernement du Québec, classés selon leur superficie "
             "(Répertoire du patrimoine culturel du Québec). La déclaration est la protection la plus haute que la loi "
             "accorde à un territoire."},
    {"id": "landmark", "kind": "landmark", "curated": True,
     "text": f"Choisis à la main par ce projet, non classés selon les données : {len(LANDMARKS)} immeubles patrimoniaux "
             "classés par la ministre de la Culture, répartis dans les régions administratives et à travers les "
             "siècles. Classés par ordre alphabétique."},
]


def slug(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:48] or "site"


PREFIX = re.compile(r"^(Parc national|Réserve de parc national|Parc marin|Parc)( du Canada)?\s*"
                    r"(de la |de l'|des |du |de |d')?", re.I)


def short_name(name: str) -> str:
    s = PREFIX.sub("", name).strip()
    return (s[:1].upper() + s[1:]) if s and s != name else name


def ring_area_km2(proj, rings) -> float:
    total = 0.0
    for ring in rings:
        pts = [proj(lon, lat) for lon, lat in ring]
        a = sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]))
        total += abs(a) / 2
    return total


def year_of(date) -> int | None:
    m = re.match(r"(\d{4})", str(date or ""))
    return int(m.group(1)) if m else None


def _position(loc: Locator, rings, lon=None, lat=None):
    if lon is None:
        lon, lat = ring_centroid(largest_ring(rings))
    return loc.place(lon, lat)


def parks(loc: Locator, data: list[dict]):
    out, big, other = [], [], []
    for p in data:
        if not p["ha"]:
            continue
        (big if p["designation"] in PARK_DESIGNATIONS else other).append(p)
    for rule, items, n in (("national_park", big, N_PARKS), ("park_unit", other, N_UNITS)):
        items.sort(key=lambda p: -p["ha"])
        rank = 0
        for p in items:
            pos = _position(loc, p["rings"])
            if not pos:
                continue
            rank += 1
            cells = loc.covered_cells([loc.shape(p["rings"])]) or None
            out.append({"id": f"parc-{slug(short_name(p['name']))}", "name": p["name"], "short": short_name(p["name"]),
                        "kind": "natural", "rule": rule, "rank": rank,
                        "metrics": {"area_km2": round(p["ha"] / 100, 1), "created": year_of(p["created"]),
                                    "designation": p["designation"], "manager": p["manager"]},
                        **pos, "cells": cells, "curated": False})
            if rank == n:
                break
    return out


def heritage_sites(loc: Locator, sites: list[dict]):
    rows = []
    for s in sites:
        pos = loc.place(s["lon"], s["lat"])
        if not pos:
            continue
        area = ring_area_km2(loc.proj, s["rings"]) if s["rings"] else None
        rows.append((area or 0, s, pos))
    rows.sort(key=lambda t: -t[0])
    out = []
    for rank, (area, s, pos) in enumerate(rows, 1):
        cells = loc.covered_cells([loc.shape(s["rings"])]) if s["rings"] else None
        out.append({"id": f"patrimoine-{s['id']}", "name": s["name"], "short": re.sub(r"^Site patrimonial (de la |de l'|du |de |d')?", "", s["name"]),
                    "kind": "landmark", "rule": "heritage_site", "rank": rank,
                    "metrics": {"area_km2": round(area, 2) if area else None, "declared": year_of(s["date"]),
                                "municipality": s["municipality"], "region": s["region"], "url": s["url"]},
                    **pos, "cells": cells if cells and len(cells) > 1 else None, "curated": False})
    return out


def landmarks(loc: Locator, buildings: list[dict]):
    by_id = {b["id"]: b for b in buildings}
    picked, missing = [], []
    for bid, name in LANDMARKS.items():
        b = by_id.get(bid)
        pos = b and loc.place(b["lon"], b["lat"])
        if not pos:
            missing.append(name)
            continue
        picked.append({"id": f"immeuble-{bid}", "name": name, "short": name, "kind": "landmark", "rule": "landmark",
                       "rank": None, "metrics": {"classified": year_of(b["date"]), "built": b.get("built") or None,
                                                 "municipality": b["municipality"], "region": b["region"], "url": b["url"]},
                       **pos, "cells": None, "curated": True, "listed_as": b["name"]})
    picked.sort(key=lambda w: w["name"])
    for k, w in enumerate(picked, 1):
        w["rank"] = k
    return picked, missing


def build() -> None:
    world = load_interim("_world")
    loc = Locator(world)
    parks_p, her_p = load_interim_payload("melccfp_parks"), load_interim_payload("mcc_heritage")
    w = parks(loc, parks_p["data"]["parks"])
    w += heritage_sites(loc, her_p["data"]["sites"])
    lm, missing = landmarks(loc, her_p["data"]["buildings"])
    w += lm
    doc = {
        "version": 1,
        "vintage": {"parks": parks_p.get("vintage"), "heritage": her_p.get("vintage")},
        "sources": ["melccfp_parks", "mcc_heritage"],
        "rules": RULES,
        "national": {"parks": len(parks_p["data"]["parks"]), "declared_sites": len(her_p["data"]["sites"]),
                     "classified_buildings": len(her_p["data"]["buildings"])},
        "wonders": w,
    }
    write_web("wonders.json", doc)
    print(f"    {len(w)} merveilles : {dict(Counter(x['rule'] for x in w))}"
          + (f"; immeubles introuvables : {missing}" if missing else ""))


# --- check --------------------------------------------------------------------------------

KINDS = {"natural", "landmark"}


def _load(web_dir, name):
    p = Path(web_dir) / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def _is_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def check(web_dir) -> list[tuple[str, str]]:
    path = Path(web_dir) / "wonders.json"
    if not path.exists():
        return [("NOTE", "wonders.json non construit (facultatif)")]
    d = json.loads(path.read_text(encoding="utf-8"))
    world = _load(web_dir, "world.json") or {}
    cities = _load(web_dir, "cities.json") or []
    g = world.get("grid") or {}
    n_cells = (g.get("cols") or 0) * (g.get("rows") or 0)
    owner = world.get("owner") or []
    counties = {c["geoid"] for c in world.get("counties") or [] if isinstance(c, dict)}
    city_ids = {c["id"] for c in cities}

    def cell_ok(c):
        return isinstance(c, int) and not isinstance(c, bool) and (not n_cells or 0 <= c < n_cells) and \
            (not owner or (c < len(owner) and owner[c] >= 0))

    bad = []
    if d.get("version") != 1:
        bad.append("version doit valoir 1")
    if not isinstance(d.get("sources"), list) or not d.get("sources"):
        bad.append("sources doit être une liste non vide")
    rules = {r.get("id"): r for r in d.get("rules") or []}
    if not rules or not all(isinstance(r.get("text"), str) and r.get("kind") in KINDS for r in rules.values()):
        bad.append("chaque règle a un id, un kind et un texte")
    ids, ranks = set(), Counter()
    for x in d.get("wonders") or []:
        tag = f"merveille {x.get('id')!r}"
        if not isinstance(x.get("id"), str) or x["id"] in ids:
            bad.append(f"{tag} : id manquant ou en double")
        ids.add(x.get("id"))
        r = rules.get(x.get("rule"))
        if r is None or x.get("kind") != r.get("kind"):
            bad.append(f"{tag} : règle inconnue ou kind différent de celui de sa règle")
        if not isinstance(x.get("rank"), int) or x["rank"] < 1:
            bad.append(f"{tag} : rank doit être un entier >= 1")
        ranks[(x.get("rule"), x.get("rank"))] += 1
        if not isinstance(x.get("name"), str) or not isinstance(x.get("short"), str):
            bad.append(f"{tag} : name/short manquant")
        if not isinstance(x.get("metrics"), dict):
            bad.append(f"{tag} : metrics doit être un objet")
        if not cell_ok(x.get("cell")) or not _is_num(x.get("x")) or not _is_num(x.get("y")):
            bad.append(f"{tag} : cell/x/y invalides")
        if x.get("cells") is not None and (not x["cells"] or not all(cell_ok(c) for c in x["cells"])):
            bad.append(f"{tag} : cells doit être nul ou une liste non vide d'hexagones de terre")
        if x.get("county") is not None and counties and x["county"] not in counties:
            bad.append(f"{tag} : MRC absente de world.json")
        if x.get("cbsa") is not None and city_ids and x["cbsa"] not in city_ids:
            bad.append(f"{tag} : ville absente de cities.json")
        if not isinstance(x.get("curated"), bool) or x.get("curated") != bool(rules.get(x.get("rule"), {}).get("curated")):
            bad.append(f"{tag} : curated doit correspondre à sa règle")
        a = (x.get("metrics") or {}).get("area_km2")
        if a is not None and not (_is_num(a) and a > 0):
            bad.append(f"{tag} : metrics.area_km2 doit être > 0 ou nul")
    dup = [k for k, v in ranks.items() if v > 1]
    if dup:
        bad.append(f"rangs en double dans une règle : {dup[:3]}")
    out = [("FAIL", f"wonders.json : {m}") for m in bad[:12]]
    if len(bad) > 12:
        out.append(("FAIL", f"wonders.json : … et {len(bad) - 12} autres problèmes"))
    size = path.stat().st_size
    out.append(("WARN" if size > 300_000 else "PASS", f"wonders.json {size / 1e3:.0f} kB (budget ~300 kB)"))
    n = len(d.get("wonders") or [])
    by_rule = Counter(x.get("rule") for x in d.get("wonders") or [])
    if not bad:
        out.append(("PASS", f"wonders.json : {n} merveilles ({', '.join(f'{v} {k}' for k, v in by_rule.items())})"))
    if not 20 <= n <= 60:
        out.append(("WARN", f"wonders.json : {n} merveilles (environ 20 à 60 attendues)"))
    return out
