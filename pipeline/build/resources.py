"""Tile resources: Quebec's hydroelectric stations, wind farms and critical-mineral mines, placed on the hex map.

Like strategic resources on a Civ tile, but only meaningful sites. Hydro: every Hydro-Québec station (or group of
stations on one dam) of at least HYDRO_MIN_MW, with its installed capacity from Hydro-Québec's station table, placed at the
station's main dam in the Répertoire des barrages (CEHQ): the repertoire gives positions but no power, the table gives
power but no positions, and HYDRO_SITES is the hand-checked link between them. Wind: every farm of at least WIND_MIN_MW
(the whole project's capacity, from the Canadian Wind Turbine Database), placed at the mean position of its turbines.
Mines: every producing mine in NRCan's critical-minerals list, typed by its first listed commodity; its size is not
published, so its value is null (unknown), never 0.

A station with no dam in the repertoire (Romaine-4) is not placed and is reported when the builder runs, never guessed.
The dam can be several kilometres from the powerhouse; at 10 km hexes that rarely changes the hex.

Each item is tagged with its region and the cities.json id of the city holding its hex (if any), and `summary` totals the
mapped sites per type, for the nation and per region.
"""

from __future__ import annotations

import json
import re
import unicodedata
from collections import Counter
from pathlib import Path

from ..core.store import load_interim, load_interim_payload, write_web
from .locator import Locator

REQUIRES = ["_world", "nrcan_wind", "nrcan_mines", "hydroquebec_stations", "cehq_dams", "statcan_boundaries", "cities.json"]
PRODUCES = ["resources.json"]

WIND_MIN_MW = 100
HYDRO_MIN_MW = 100
SOURCE_WIND, SOURCE_MINES, SOURCE_HYDRO = "nrcan_wind", "nrcan_mines", "hydroquebec_stations"


def _t(id, name, category, emoji, color, unit, description, source):
    return {"id": id, "name": name, "category": category, "emoji": emoji, "icon": f"r-{id}", "color": color,
            "unit": unit, "description": description, "source": source}


def _mine(id, name, emoji, color, what):
    return _t(id, name, "mineral", emoji, color, "mines",
              f"{what} Mines en production de la liste des minéraux critiques de Ressources naturelles Canada, classées "
              "selon leur première substance. La taille n'est pas publiée : la valeur est inconnue.", SOURCE_MINES)


# Rank order: rarest / most significant first.
TYPES = [
    _mine("lithium", "Mine de lithium", "🧪", "#c7e3f0", "Mines de lithium."),
    _mine("niobium", "Mine de niobium", "🔩", "#7f8fa6", "Mines de niobium."),
    _mine("nickel", "Mine de nickel", "🪙", "#8fa3a8", "Mines de nickel, avec leurs métaux du groupe du platine, cuivre et cobalt."),
    _mine("titanium", "Mine de titane", "🔧", "#a9b5c0", "Mines d'ilménite (titane, fer, scandium)."),
    _mine("graphite", "Mine de graphite", "✏️", "#4a4a52", "Mines de graphite."),
    _mine("gold", "Mine d'or", "🥇", "#d4af37", "Mines d'or (avec cuivre, zinc, argent)."),
    _mine("iron", "Mine de fer", "⛓️", "#8a4b2a", "Mines de minerai de fer à haute teneur."),
    _t("hydro", "Centrales hydroélectriques", "energy", "💧", "#4aa3d8", "MW",
       f"Centrales hydroélectriques d'Hydro-Québec d'au moins {HYDRO_MIN_MW} MW (puissance installée, tableau des centrales "
       "d'Hydro-Québec), placées à leur barrage principal du Répertoire des barrages du Québec : le barrage peut se "
       "trouver à quelques kilomètres de la centrale. Les centrales voisines d'un même barrage sont additionnées.",
       SOURCE_HYDRO),
    _t("wind", "Parcs éoliens", "energy", "🌬️", "#9fd8cb", "MW",
       f"Parcs éoliens d'au moins {WIND_MIN_MW} MW (puissance totale du parc, Base de données canadienne des éoliennes), "
       "placés à la position moyenne de leurs éoliennes.", SOURCE_WIND),
]
RANK = {t["id"]: k for k, t in enumerate(TYPES)}

COMMODITY_TYPE = [("lithium", "lithium"), ("niobium", "niobium"), ("nickel", "nickel"), ("titanium", "titanium"),
                  ("graphite", "graphite"), ("gold", "gold"), ("iron", "iron")]
COMMODITY_FR = {
    "titanium": "titane", "iron": "fer", "scandium": "scandium", "ilmenite": "ilménite", "high-purity iron ore": "minerai de fer à haute teneur",
    "niobium": "niobium", "nickel": "nickel", "platinum group metals": "métaux du groupe du platine", "copper": "cuivre",
    "cobalt": "cobalt", "gold": "or", "silver": "argent", "graphite": "graphite", "zinc": "zinc", "lithium": "lithium",
}


def mine_type(commodities: str | None) -> str | None:
    """Type id of a mine from its first listed commodity (iron ore → iron), or None if it matches no type."""
    first = (commodities or "").split(",")[0].lower()
    for word, tid in COMMODITY_TYPE:
        if word in first:
            return tid
    return None


def commodities_fr(commodities: str | None) -> str:
    parts = [c.strip() for c in (commodities or "").split(",") if c.strip()]
    def fr(p):
        inner = re.sub(r"\(([^)]*)\)", lambda m: "(" + COMMODITY_FR.get(m.group(1).lower(), m.group(1)) + ")", p)
        return COMMODITY_FR.get(inner.lower(), inner)

    return ", ".join(fr(p) for p in parts)


def _item(type_id, name, pos, value, detail):
    return {"type": type_id, "name": name, "x": pos["x"], "y": pos["y"], "cell": pos["cell"], "value": value,
            "detail": detail, "state": pos["state"], "cbsa": pos["cbsa"]}


# Hydro-Québec station names (as in its table) → the dam where the station is put (CEHQ dam number; `hint` must appear in
# the dam's name, so a renumbered or renamed dam is caught instead of silently moving a station). Stations listed together
# share a dam (a station and its extension, or two powerhouses side by side) and become one site with their capacities
# added; `name` overrides the site's name. Stations under HYDRO_MIN_MW alone need no entry. Hand-checked against the
# repertoire: the registered dam is the one named for the station, or the main dam of its aménagement.
HYDRO_SITES = [
    {"stations": ["Beauharnois"], "dam": "X0005902", "hint": "beauharnois"},
    {"stations": ["Beaumont"], "dam": "X0002328", "hint": "beaumont"},
    {"stations": ["Bernard-Landry (Eastmain-1-A)", "Eastmain-1"], "dam": "X2012604", "hint": "bernard-landry",
     "name": "Eastmain-1 et Bernard-Landry"},
    {"stations": ["Bersimis-1"], "dam": "X0003129", "hint": "bersimis-1"},
    {"stations": ["Bersimis-2"], "dam": "X0003124", "hint": "bersimis-2"},
    {"stations": ["Brisay"], "dam": "X0003301", "hint": "brisay"},
    {"stations": ["Carillon"], "dam": "X0004816", "hint": "carillon"},
    {"stations": ["Chelsea"], "dam": "X0002869", "hint": "chelsea"},
    {"stations": ["Jean-Lesage (Manic-2)"], "dam": "X0003179", "hint": "manic-2"},
    {"stations": ["La Gabelle"], "dam": "X0002174", "hint": "gabelle"},
    {"stations": ["La Grande-1"], "dam": "X0003554", "hint": "la grande-1"},
    {"stations": ["Robert-Bourassa", "La Grande-2-A"], "dam": "X0003383", "hint": "robert-bourassa",
     "name": "Robert-Bourassa et La Grande-2-A"},
    {"stations": ["La Grande-3"], "dam": "X0003492", "hint": "la grande-3"},
    {"stations": ["La Grande-4"], "dam": "X0003474", "hint": "la grande-4"},
    {"stations": ["La Tuque"], "dam": "X0002322", "hint": "la tuque"},
    {"stations": ["Laforge-1"], "dam": "X0003303", "hint": "laforge-1"},
    {"stations": ["Laforge-2"], "dam": "X0003536", "hint": "laforge-2"},
    {"stations": ["Les Cèdres"], "dam": "X0005911", "hint": "cedres"},
    {"stations": ["Manic-1"], "dam": "X0003178", "hint": "manic-1"},
    {"stations": ["Manic-5", "Manic-5-PA"], "dam": "X0003233", "hint": "daniel-johnson",
     "name": "Manic-5 et Manic-5-PA"},
    {"stations": ["McCormick"], "dam": "X0003172", "hint": "mccormick"},
    {"stations": ["Outardes-2"], "dam": "X0003188", "hint": "outardes-2"},
    {"stations": ["Outardes-3"], "dam": "X0003223", "hint": "outardes-3"},
    {"stations": ["Outardes-4"], "dam": "X0003213", "hint": "outardes-4"},
    {"stations": ["Paugan"], "dam": "X0002887", "hint": "paugan"},
    {"stations": ["Première-Chute"], "dam": "X0003007", "hint": "premiere-chute"},
    {"stations": ["Péribonka"], "dam": "X2060548", "hint": "peribonka"},
    {"stations": ["Rapide-Blanc"], "dam": "X0002325", "hint": "rapide-blanc"},
    {"stations": ["Rapides-des-Quinze"], "dam": "X0003012", "hint": "rapides-des-quinze"},
    {"stations": ["Rapides-des-Îles"], "dam": "X0003002", "hint": "rapides-des-iles"},
    {"stations": ["René-Lévesque (Manic-3)"], "dam": "X0003180", "hint": "manic-3"},
    {"stations": ["Rocher-de-Grand-Mère"], "dam": "X0007548", "hint": "grand-mere"},
    {"stations": ["Romaine-1"], "dam": "X2140243", "hint": "romaine-1"},
    {"stations": ["Romaine-2"], "dam": "X2125477", "hint": "romaine-2"},
    {"stations": ["Romaine-3"], "dam": "X2137423", "hint": "romaine-3"},
    {"stations": ["Sainte-Marguerite-3"], "dam": "X2023173", "hint": "denis-perron"},
    {"stations": ["Sarcelle"], "dam": "X0003500", "hint": "sarcelle"},
    {"stations": ["Shawinigan-2", "Shawinigan-3"], "dam": "X0002079", "hint": "shawinigan-2",
     "name": "Shawinigan-2 et Shawinigan-3"},
    {"stations": ["Toulnustouc"], "dam": "X2007557", "hint": "toulnustouc"},
    {"stations": ["Trenche"], "dam": "X0002329", "hint": "trenche"},
]
KIND_FR = {"fil": "au fil de l'eau", "reservoir": "à réservoir"}


def _plain(s: str) -> str:
    return unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()


def _mw(v: float) -> str:
    return f"{v:,.0f}".replace(",", "\u00a0") + "\u00a0MW"


def _hydro_detail(group: list[dict]) -> str:
    first = group[0]
    parts = []
    if len(group) > 1:
        parts.append(" + ".join(f"{s['name'].split(' (')[0]} {_mw(s['mw'])}" for s in group))
    if first.get("river"):
        parts.append(first["river"].replace(" and ", " et "))
    kinds = {s["kind"] for s in group if s.get("kind")}
    if len(kinds) == 1:
        parts.append("centrale " + KIND_FR[kinds.pop()])
    units = sum(s["units"] or 0 for s in group)
    if units:
        parts.append(f"{units} groupe{'s' if units > 1 else ''}")
    years = [y for s in group for y in (s.get("first_year"), s.get("last_year")) if y]
    if years:
        a, b = min(years), max(years)
        parts.append(f"mise en service {a}" if a == b else f"mise en service {a}-{b}")
    return " · ".join(parts)


def hydro_plants(loc: Locator, stations: list[dict], dams: list[dict], sites=None,
                 min_mw: float = HYDRO_MIN_MW) -> tuple[list[dict], list[str]]:
    """(items, notes): one item per site at or above `min_mw`. `notes` lists what could not be placed and why."""
    sites = HYDRO_SITES if sites is None else sites
    by_name = {s["name"]: s for s in stations}
    dam_by_id = {d["id"]: d for d in dams}
    items, notes, known = [], [], set()
    for site in sites:
        group = []
        for n in site["stations"]:
            if n in by_name:
                group.append(by_name[n])
            else:
                notes.append(f"{n} : absente du tableau d'Hydro-Québec (renommée ?)")
        if not group:
            continue
        known.update(s["name"] for s in group)
        total = sum(s["mw"] for s in group)
        if total < min_mw:
            continue
        label = site.get("name") or group[0]["name"]
        dam = dam_by_id.get(site["dam"])
        if dam is None or site["hint"] not in _plain(dam["name"]):
            notes.append(f"{label} : le barrage {site['dam']} ({site['hint']}) n'est plus dans le répertoire")
            continue
        pos = loc.place(dam["lon"], dam["lat"]) if dam.get("lon") is not None and dam.get("lat") is not None else None
        if not pos:
            notes.append(f"{label} : barrage hors de la carte")
            continue
        items.append(_item("hydro", label, pos, round(total, 1), _hydro_detail(group)))
    for s in stations:
        if s["name"] not in known and s["mw"] >= min_mw:
            notes.append(f"{s['name']} ({s['mw']:.0f} MW) : sans barrage dans le répertoire, non placée")
    return items, notes


def wind_farms(loc: Locator, projects: list[dict]) -> list[dict]:
    out = []
    for p in projects:
        if not p["mw"] or p["mw"] < WIND_MIN_MW:
            continue
        pos = loc.place(p["lon"], p["lat"], rings=1)
        if not pos:
            continue
        kw = f" de {p['kw'] / 1000:g} MW".replace(".", ",") if p["kw"] else ""
        when = f" · mis en service {p['commissioning']}" if p["commissioning"] else ""
        out.append(_item("wind", p["name"], pos, round(p["mw"], 1), f"{p['listed_turbines']} éoliennes{kw}{when}"))
    return out


def mines(loc: Locator, rows: list[dict]) -> tuple[list[dict], list[str]]:
    out, skipped = [], []
    for m in rows:
        tid = mine_type(m["commodities"])
        pos = loc.place(m["lon"], m["lat"], rings=1) if tid else None
        if not pos:
            skipped.append(m["name"])
            continue
        detail = " · ".join(x for x in (m["operator"], commodities_fr(m["commodities"])) if x)
        out.append(_item(tid, m["name"], pos, None, detail))
    return out, skipped


def summarize(items: list[dict], types: list[dict]) -> dict:
    """Nation and per-region {type: {count, value, unit}} over the mapped items."""
    def blank(t):
        return {"count": 0, "value": 0 if t["unit"] == "MW" else None, "unit": t["unit"]}

    by_id = {t["id"]: t for t in types}
    national = {t["id"]: blank(t) for t in types}
    regions: dict[str, dict] = {}
    for it in items:
        t = by_id[it["type"]]
        rows = [national[t["id"]]]
        if it["state"]:
            rows.append(regions.setdefault(it["state"], {}).setdefault(t["id"], blank(t)))
        for row in rows:
            row["count"] += 1
            if row["value"] is not None and it["value"] is not None:
                row["value"] += it["value"]
    for row in [*national.values(), *(r for st in regions.values() for r in st.values())]:
        if row["value"] is not None:
            row["value"] = round(row["value"])
    return {"note": "Totaux des sites cartographiés seulement : chaque type a un seuil de taille (voir sa description), "
                    "ce n'est donc pas la capacité ni la production totale d'une région ou du Québec. La taille des mines "
                    "n'est pas publiée : seuls leurs nombres sont comptés.",
            "national": national, "states": dict(sorted(regions.items()))}


def build() -> None:
    world = load_interim("_world")
    loc = Locator(world)
    wind_p, mines_p = load_interim_payload(SOURCE_WIND), load_interim_payload(SOURCE_MINES)
    hydro_p, dams_p = load_interim_payload(SOURCE_HYDRO), load_interim_payload("cehq_dams")
    items, unplaced = hydro_plants(loc, hydro_p["data"]["stations"], dams_p["data"]["dams"])
    items += wind_farms(loc, wind_p["data"]["projects"])
    m, skipped = mines(loc, mines_p["data"]["mines"])
    items += m
    items.sort(key=lambda it: (RANK[it["type"]], -(it["value"] or 0), it["name"]))
    present = {it["type"] for it in items}
    types = [t for t in TYPES if t["id"] in present]
    write_web("resources.json", {"types": types, "items": items, "summary": summarize(items, types)})
    counts = Counter(it["type"] for it in items)
    print("    " + ", ".join(f"{t['id']} {counts[t['id']]}" for t in types))
    if unplaced:
        print(f"    ! centrales hydroélectriques non placées : {unplaced}")
    if skipped:
        print(f"    ! {len(skipped)} mines sans type ou hors de la carte : {skipped}")


def check(web_dir) -> list[tuple[str, str]]:
    path = Path(web_dir) / "resources.json"
    if not path.exists():
        return [("NOTE", "resources.json non construit (facultatif)")]
    d = json.loads(path.read_text(encoding="utf-8"))
    world_path = Path(web_dir) / "world.json"
    owner = json.loads(world_path.read_text(encoding="utf-8")).get("owner") if world_path.exists() else None
    ids = {t.get("id") for t in d.get("types") or []}
    bad = []
    for it in d.get("items") or []:
        tag = f"{it.get('type')}/{it.get('name')}"
        if it.get("type") not in ids:
            bad.append(f"{tag} : type inconnu")
        c = it.get("cell")
        if not isinstance(c, int) or (owner and (c < 0 or c >= len(owner) or owner[c] < 0)):
            bad.append(f"{tag} : hexagone invalide ou hors terre")
        v = it.get("value")
        if v is not None and not (isinstance(v, (int, float)) and v > 0):
            bad.append(f"{tag} : value doit être > 0 ou nulle")
        if not isinstance(it.get("x"), (int, float)) or not isinstance(it.get("y"), (int, float)):
            bad.append(f"{tag} : x/y manquants")
    out = [("FAIL", f"resources.json : {m}") for m in bad[:10]]
    if not bad:
        n = Counter(it["type"] for it in d.get("items") or [])
        out.append(("PASS", f"resources.json : {sum(n.values())} sites ({', '.join(f'{v} {k}' for k, v in n.items())})"))
    return out
