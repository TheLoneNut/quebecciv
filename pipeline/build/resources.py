"""Tile resources: Quebec's wind farms and critical-mineral mines, placed on the hex map.

Like strategic resources on a Civ tile, but only meaningful sites. Wind: every farm of at least WIND_MIN_MW (the whole
project's capacity, from the Canadian Wind Turbine Database), placed at the mean position of its turbines. Mines: every
producing mine in NRCan's critical-minerals list, typed by its first listed commodity; its size is not published, so
its value is null (unknown), never 0.

Hydroelectric stations, Quebec's largest resource, are not here: no open dataset gives a capacity per station.

Each item is tagged with its region and the cities.json id of the city holding its hex (if any), and `summary` totals the
mapped sites per type, for the province and per region.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

from ..core.store import load_interim, load_interim_payload, write_web
from .locator import Locator

REQUIRES = ["_world", "nrcan_wind", "nrcan_mines", "statcan_boundaries", "cities.json"]
PRODUCES = ["resources.json"]

WIND_MIN_MW = 100
SOURCE_WIND, SOURCE_MINES = "nrcan_wind", "nrcan_mines"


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
    """Province and per-region {type: {count, value, unit}} over the mapped items."""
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
    items = wind_farms(loc, wind_p["data"]["projects"])
    m, skipped = mines(loc, mines_p["data"]["mines"])
    items += m
    items.sort(key=lambda it: (RANK[it["type"]], -(it["value"] or 0), it["name"]))
    present = {it["type"] for it in items}
    types = [t for t in TYPES if t["id"] in present]
    write_web("resources.json", {"types": types, "items": items, "summary": summarize(items, types)})
    counts = Counter(it["type"] for it in items)
    print("    " + ", ".join(f"{t['id']} {counts[t['id']]}" for t in types))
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
