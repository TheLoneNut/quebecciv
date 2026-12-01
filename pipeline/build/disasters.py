"""disasters.json: civil security events (since 2020) and the costly disasters of the Canadian Disaster Database.

Two halves for the Culture advisor's "Sinistres" section:

* `events` (`msp_securite_civile`): every finished civil security event since June 2020, by hazard group, region and MRC,
  and the ones of the last year. An event is one operational file of the ministry; it can touch many municipalities.
* `costly` (`cdd`): the events that affected Quebec and cost at least COST_MIN dollars (dollars of the year of the event,
  not adjusted), by year, the costliest ones, and the regions they touched.

Neither half measures damage evenly: the first counts events the ministry recorded (more are recorded since it
publishes), the second only events whose cost is published. The rule text says so.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path

from ..core.store import load_interim, load_interim_payload, write_web
from .locator import Locator

REQUIRES = ["msp_securite_civile", "cdd", "_world", "statcan_boundaries", "cities.json"]
PRODUCES = ["disasters.json"]

COST_MIN = 50_000_000
RECENT_DAYS = 365
RECENT_MAX = 60
COSTLIEST = 8

# Hazard group → (name, the ministry's hazards). A hazard the table does not list falls into `other`.
TYPES = [
    ("flood", "Inondations et eaux", ["Inondation", "Submersion côtière", "Défaillance d’un ouvrage de contrôle des eaux"]),
    ("ground", "Mouvements de terrain et érosion", ["Mouvement de terrain", "Érosion", "Avalanche", "Séisme"]),
    ("fire", "Incendies", ["Feu de forêt", "Incendie d'infrastructures"]),
    ("storm", "Orages et vents violents", ["Orage violent", "Vent violent", "Tornade", "Ouragan"]),
    ("winter", "Tempêtes hivernales et froid", ["Tempête hivernale", "Pluie verglaçante", "Vague de froid"]),
    ("outage", "Pannes et défaillances de services",
     ["Panne d'électricité", "Panne de télécommunication", "Défaillance d'infrastructure de transport", "Pénurie d'eau potable",
      "Effondrement de bâtiment"]),
    ("hazmat", "Matières dangereuses et accidents",
     ["Matières dangereuses", "Accident routier", "Accident ferroviaire", "Accident maritime", "Accident aérien",
      "Contamination ou mauvaise qualité de l'air"]),
    ("other", "Autres", ["Autre", "Vague de chaleur", "Épidémie"]),
]
TYPE_OF = {h: tid for tid, _, hs in TYPES for h in hs}
TYPE_IDS = [t[0] for t in TYPES]


def hazard_type(hazard: str | None) -> str:
    return TYPE_OF.get(hazard or "", "other")


def event_id(name: str) -> str:
    return hashlib.sha1(name.encode("utf-8")).hexdigest()[:8]


def _top(counter: Counter):
    return counter.most_common(1)[0][0] if counter else None


def events_half(loc: Locator, rows: list[dict]) -> dict:
    """Aggregate the ministry's rows (one per event and municipality) by region, MRC and hazard group."""
    placed, unplaced = [], 0
    for r in rows:
        p = loc.place(r["lon"], r["lat"])
        if p is None or not r["reported"] or not r["event"]:
            unplaced += 1
            continue
        placed.append({**r, "type": hazard_type(r["hazard"]), "state": p["state"], "county": p["county"]})
    by_event: dict[str, list[dict]] = defaultdict(list)
    for r in placed:
        by_event[r["event"]].append(r)

    def tally(key):
        total: dict[str, set] = defaultdict(set)
        typed: dict[str, dict[str, set]] = defaultdict(lambda: defaultdict(set))
        last: dict[str, str] = {}
        for name, rs in by_event.items():
            for r in rs:
                k = r[key]
                if k is None:
                    continue
                total[k].add(name)
                typed[k][r["type"]].add(name)
                last[k] = max(last.get(k, ""), r["reported"])
        return total, typed, last

    nat_by_type: dict[str, set] = defaultdict(set)
    for name, rs in by_event.items():
        for r in rs:
            nat_by_type[r["type"]].add(name)
    s_total, s_typed, _ = tally("state")
    c_total, c_typed, c_last = tally("county")

    regions = {k: {"total": len(v), "by_type": {t: len(s_typed[k][t]) for t in TYPE_IDS if s_typed[k][t]}} for k, v in sorted(s_total.items())}
    columns = ["geoid", "total"] + TYPE_IDS + ["last_date"]
    county_rows = [[g, len(v)] + [len(c_typed[g][t]) for t in TYPE_IDS] + [c_last[g]] for g, v in sorted(c_total.items())]

    as_of = max(r["reported"] for r in placed)
    since = (date.fromisoformat(as_of) - timedelta(days=RECENT_DAYS)).isoformat()
    recent = []
    for name, rs in by_event.items():
        first = min(r["reported"] for r in rs)
        if max(r["reported"] for r in rs) < since:
            continue
        sev = min((r["severity_code"] for r in rs if r["severity_code"] is not None), default=None)
        recent.append({
            "id": event_id(name), "date": first, "state": _top(Counter(r["state"] for r in rs)), "type": _top(Counter(r["type"] for r in rs)),
            "title": name, "incident_type": _top(Counter(r["hazard"] for r in rs if r["hazard"])),
            "areas": len({r["code"] or r["municipality"] for r in rs}), "statewide": False,
            "counties": sorted({r["county"] for r in rs if r["county"]}),
            "severity": next((r["severity"] for r in rs if r["severity_code"] == sev), None),
        })
    recent.sort(key=lambda e: (e["date"], e["id"]), reverse=True)

    first = min(r["reported"] for r in placed)
    return {
        "window": [first, as_of], "as_of": as_of, "recent_days": RECENT_DAYS,
        "rule": (f"Un événement est un dossier opérationnel du ministère de la Sécurité publique : un sinistre terminé qui a "
                 f"eu des conséquences sur les citoyens, les biens ou les services, signalé entre {first} et {as_of}, pour "
                 "lequel un point est connu au Québec. Un événement qui touche plusieurs municipalités compte une fois par "
                 "région et par MRC touchée, et une fois dans le total; les régions et les MRC ne s'additionnent donc pas. "
                 "Les événements en cours ne sont pas publiés, et ceux qui sont mineurs y sont inclus. Le nombre "
                 "d'événements dépend de ce que le ministère consigne, non seulement de ce qui se produit."),
        "types": [{"id": tid, "name": name} for tid, name, _ in TYPES],
        "national": {"total": len(by_event), "by_type": {t: len(nat_by_type[t]) for t in TYPE_IDS if nat_by_type[t]}},
        "regions": regions,
        "counties": {"columns": columns, "rows": county_rows},
        "recent": recent[:RECENT_MAX],
        "placed": len(placed), "unplaced": unplaced,
    }


def costly_half(loc: Locator, events: list[dict]) -> dict:
    """The Canadian Disaster Database's costly events that touched Quebec."""
    with_cost = [e for e in events if e["start"] and e["cost"] is not None]
    big = sorted((e for e in with_cost if e["cost"] >= COST_MIN), key=lambda e: e["start"])
    if not big:
        raise RuntimeError(f"no CDD event of {COST_MIN:,} dollars or more touches Quebec")
    last_year = max(int(e["start"][:4]) for e in events if e["start"])
    first_year = int(big[0]["start"][:4])
    unknown = sum(1 for e in events if e["start"] and int(e["start"][:4]) >= first_year and e["cost"] is None)

    def regions_of(e) -> set[str]:
        g = e["geometry"]
        if not g:
            return set()
        if "point" in g:
            p = loc.place(*g["point"])
            return {p["state"]} if p else set()
        cells = loc.covered_cells([loc.shape(g["rings"])])
        return {loc.abbrs[loc.owner[c]] for c in cells}

    by_year = {y: {"year": y, "events": 0, "cost": 0} for y in range(first_year, last_year + 1)}
    regions: dict[str, dict] = {}
    items = []
    for e in big:
        year = int(e["start"][:4])
        by_year[year]["events"] += 1
        by_year[year]["cost"] += int(e["cost"])
        touched = regions_of(e)
        for a in touched:
            r = regions.setdefault(a, {"count": {}, "cost": {}})
            r["count"][e["type"]] = r["count"].get(e["type"], 0) + 1
            r["cost"][e["type"]] = r["cost"].get(e["type"], 0) + int(e["cost"])
        items.append({"name": f"{e['type']} – {e['place']} ({year})" if e["place"] else f"{e['type']} ({year})", "year": year,
                      "cost": int(e["cost"]), "deaths": None if e["dead"] is None else int(e["dead"]),
                      "shared": e["provinces"] != ["QC"], "regions": sorted(touched)})
    costliest = sorted(items, key=lambda i: -i["cost"])[:COSTLIEST]
    return {
        "years": [first_year, last_year], "unit": "dollars canadiens de l'année de l'événement, non ajustés",
        "threshold": COST_MIN, "final": False,
        "rule": (f"Événements de la Base de données canadienne sur les catastrophes qui ont touché le Québec et dont le coût "
                 f"total estimé est d'au moins {COST_MIN // 1_000_000} M$, en dollars de l'année de l'événement (non ajustés "
                 f"de l'inflation). Depuis {first_year}, {unknown} événements touchant le Québec n'ont pas de coût publié et "
                 f"ne sont pas comptés : les totaux sont donc des minimums. L'extrait s'arrête en {last_year}. Un événement "
                 "qui a touché plusieurs provinces garde son coût entier (il est marqué comme partagé); le coût d'une région "
                 "est celui des événements dont la géométrie la recoupe, et les régions ne s'additionnent pas."),
        "national": {"events": len(big), "cost": sum(i["cost"] for i in items), "by_year": list(by_year.values()), "costliest": costliest},
        "regions": dict(sorted(regions.items())),
    }


def build() -> None:
    loc = Locator(load_interim("_world"))
    msp, cdd = load_interim_payload("msp_securite_civile"), load_interim_payload("cdd")
    events = events_half(loc, msp["data"]["rows"])
    costly = costly_half(loc, cdd["data"]["events"])
    doc = {
        "version": 1, "vintage": {"events": msp.get("vintage") or "Événements de sécurité civile", "costly": cdd.get("vintage") or "BDC"},
        "sources": ["msp_securite_civile", "cdd"], "events": events, "costly": costly,
    }
    write_web("disasters.json", doc)
    print(f"    {events['national']['total']} événements ({events['placed']} lignes, {events['unplaced']} hors carte), "
          f"{costly['national']['events']} événements coûteux ({costly['years'][0]}–{costly['years'][1]})")


# ---------------------------------------------------------------------------------------------- check


def check(web_dir: Path) -> list[tuple[str, str]]:
    path = Path(web_dir) / "disasters.json"
    if not path.exists():
        return [("NOTE", "disasters.json non construit (facultatif)")]
    d = json.loads(path.read_text(encoding="utf-8"))
    bad: list[str] = []
    if d.get("version") != 1:
        bad.append("version doit valoir 1")
    ev, co = d.get("events") or {}, d.get("costly") or {}
    types = [t["id"] for t in ev.get("types") or []]
    if not types or not isinstance(ev.get("rule"), str) or not isinstance(co.get("rule"), str):
        bad.append("types ou règles manquants")
        return [("FAIL", f"disasters.json : {m}") for m in bad]
    nat = ev.get("national") or {}
    if not isinstance(nat.get("total"), int) or nat["total"] <= 0 or set(nat.get("by_type") or {}) - set(types):
        bad.append("événements : total ou types invalides")
    for a, r in (ev.get("regions") or {}).items():
        if set(r["by_type"]) - set(types) or r["total"] > nat.get("total", 0) or sum(r["by_type"].values()) < r["total"]:
            bad.append(f"région {a} : total incohérent")
    cols = (ev.get("counties") or {}).get("columns") or []
    if cols != ["geoid", "total"] + types + ["last_date"]:
        bad.append("colonnes des MRC inattendues")
    geoids = None
    world = Path(web_dir) / "world.json"
    if world.exists():
        geoids = {c["geoid"] for c in json.loads(world.read_text(encoding="utf-8")).get("counties") or []}
    for row in (ev.get("counties") or {}).get("rows") or []:
        if len(row) != len(cols):
            bad.append(f"MRC {row[0]} : longueur de ligne invalide")
        elif geoids and row[0] not in geoids:
            bad.append(f"MRC {row[0]} absente de world.json")
    recent = ev.get("recent") or []
    if any(e["date"] > ev.get("as_of", "") or e["type"] not in types for e in recent) or len(recent) > RECENT_MAX:
        bad.append("événements récents invalides")
    n = co.get("national") or {}
    years = n.get("by_year") or []
    if sum(y["events"] for y in years) != n.get("events") or sum(y["cost"] for y in years) != n.get("cost"):
        bad.append("coûteux : les années ne totalisent pas le national")
    if any(i["cost"] < co.get("threshold", 0) for i in n.get("costliest") or []) or \
            [i["cost"] for i in n.get("costliest") or []] != sorted((i["cost"] for i in n.get("costliest") or []), reverse=True):
        bad.append("coûteux : liste des plus coûteux invalide")
    out = [("FAIL", f"disasters.json : {m}") for m in bad[:10]]
    if len(bad) > 10:
        out.append(("FAIL", f"disasters.json : … et {len(bad) - 10} autres problèmes"))
    if not bad:
        out.append(("PASS", f"disasters.json : {nat['total']} événements depuis {ev['window'][0]}, {n['events']} événements coûteux"))
    return out
