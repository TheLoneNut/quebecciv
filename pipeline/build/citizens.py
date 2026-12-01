"""citizens.json: who lives in each city, as five or six rows of categories (the City View draws them as figures).

Rows: workforce (employed people by NOC 2021 broad occupation category), age, commute (how people get to work, or
that they do not), education (adults 25 and over), nativity (immigrant status, every city) and birthplace (Quebec,
elsewhere in Canada, abroad; the seven census metropolitan areas only). Every number comes from the 2021 Census
(`statcan_citizens`); each row of a city carries its counts, shares, the figures the browser draws (largest-remainder
rounding, so the figures add up to the row's N) and a `reliable` flag from the table's 95 % confidence interval.

A row with any category unknown (the census withholds small cells) is null for that city, never zero-filled. A city
is compared with Quebec as a whole; the categories where it differs most are its specialists.
"""

from __future__ import annotations

import json
from pathlib import Path

from ..core.paths import WEB_DATA
from ..core.store import load_interim_payload, write_web

REQUIRES = ["statcan_citizens", "cities.json"]
PRODUCES = ["citizens.json"]

RELIABLE_MAX = 0.10  # half the 95 % interval as a share of the row's total
SPECIALIST_HIGH = 1.5
SPECIALIST_LOW = 0.67
SPECIALIST_MIN_SHARE = 0.01
SPECIALIST_MIN_TOTAL = 1000
FIGURES = {"workforce": 20, "age": 10, "commute": 10, "education": 10, "nativity": 10, "birthplace": 10}
SPECIALIST_ROWS = ("workforce", "commute", "education", "nativity", "birthplace")

ROWS = {
    "workforce": "personnes en emploi",
    "age": "résidents",
    "commute": "personnes en emploi",
    "education": "adultes de 25 ans et plus",
    "nativity": "résidents",
    "birthplace": "résidents",
}

GROUPS = {
    "workforce": [
        ("executive", "Gestion", "0"),
        ("engineer", "Sciences naturelles et appliquées", "2"),
        ("scholar", "Enseignement, droit, services sociaux et communautaires, arts, culture et sport", "4, 5"),
        ("healer", "Santé", "3"),
        ("service", "Vente et services", "6"),
        ("clerk", "Affaires, finance et administration", "1"),
        ("farmer", "Ressources naturelles, agriculture et production connexe", "8"),
        ("builder", "Métiers, transport et machinerie", "7"),
        ("maker", "Fabrication et services d'utilité publique", "9"),
    ],
    "age": [
        ("child", "Moins de 18 ans", None), ("young", "18 à 34 ans", None), ("midlife", "35 à 64 ans", None),
        ("elder", "65 ans et plus", None),
    ],
    "commute": [
        ("drove_alone", "Auto, conducteur seul", None), ("carpool", "Auto, avec d'autres personnes", None),
        ("transit", "Transport en commun", None), ("walk", "À pied", None), ("other", "Vélo, moto et autres moyens", None),
        ("home", "Travail à domicile", None),
    ],
    "education": [
        ("less_than_hs", "Aucun certificat, diplôme ou grade", None),
        ("high_school", "Diplôme d'études secondaires ou équivalence", None),
        ("some_college", "Certificat ou diplôme d'apprenti, de cégep ou universitaire inférieur au baccalauréat", None),
        ("bachelors", "Baccalauréat", None),
        ("graduate", "Supérieur au baccalauréat (certificat, maîtrise, doctorat, médecine)", None),
    ],
    "nativity": [
        ("non_immigrant", "Non-immigrants (nés au Canada ou citoyens canadiens de naissance)", None),
        ("immigrant_early", "Immigrants arrivés avant 2001", None),
        ("immigrant_recent", "Immigrants arrivés de 2001 à 2021", None),
        ("non_permanent", "Résidents non permanents", None),
    ],
    "birthplace": [
        ("born_in_state", "Nés au Québec", None), ("other_state", "Nés ailleurs au Canada", None),
        ("foreign_born", "Nés à l'étranger", None),
    ],
}

RULE_TEXT = (
    "Chaque rangée compte des personnes selon leur lieu de résidence (Recensement de 2021, comptes arrondis "
    "aléatoirement à un multiple de 5). Les figures sont arrondies par la méthode du plus fort reste, de sorte que chaque "
    "rangée en compte toujours le même nombre. Une rangée dont une catégorie est supprimée par le recensement est omise, "
    "jamais complétée par des zéros. La profession suit les grands groupes de la CNP 2021 (la gestion; les affaires, la "
    "finance et l'administration; les sciences; la santé; l'enseignement, le droit et les services sociaux avec les arts, "
    "la culture et le sport; la vente et les services; les métiers et le transport; les ressources naturelles; la "
    "fabrication). Le trajet compte les personnes en emploi ayant un lieu de travail habituel ou sans adresse fixe, plus "
    "celles qui travaillent à domicile; les travailleurs à l'étranger sont exclus. Le lieu de naissance n'est publié que "
    "pour les RMR. Un spécialiste est une catégorie dont la part dans la ville est au moins "
    f"{SPECIALIST_HIGH:g} fois (ou au plus {SPECIALIST_LOW:g} fois) la part du Québec, d'au moins "
    f"{SPECIALIST_MIN_SHARE:.0%} des gens de la rangée, pour une rangée d'au moins {SPECIALIST_MIN_TOTAL:,} personnes; "
    "la rangée de l'âge n'en a pas. Une rangée est « peu fiable » quand la demi-largeur de l'intervalle de confiance à "
    f"95 % de son total dépasse {RELIABLE_MAX:.0%} de ce total; la ville l'est alors aussi."
)


def largest_remainder(counts: dict[str, int], keys: list[str], n: int) -> dict[str, int]:
    """Round the shares of `counts` to whole figures that add up to n (largest remainder, ties to the earlier key)."""
    total = sum(counts[k] for k in keys)
    raw = [counts[k] / total * n for k in keys]
    out = [int(r) for r in raw]
    order = sorted(range(len(keys)), key=lambda j: (-(raw[j] - out[j]), j))
    for j in order[: n - sum(out)]:
        out[j] += 1
    return dict(zip(keys, out))


def make_row(name: str, src: dict | None) -> dict | None:
    """One row of one area from the source's record, or None when the row is missing or has an unknown category."""
    if not src:
        return None
    keys = [g[0] for g in GROUPS[name]]
    counts = src["counts"]
    if any(counts.get(k) is None for k in keys):
        return None
    total = sum(counts[k] for k in keys)
    if total <= 0:
        return None
    ci = src.get("ci")
    row = {
        "total": total,
        "counts": {k: counts[k] for k in keys},
        "shares": {k: round(counts[k] / total, 5) for k in keys},
        "figures": largest_remainder(counts, keys, FIGURES[name]),
        "reliable": None if ci is None else ci <= RELIABLE_MAX,
        "ci": ci,
    }
    if name == "age":
        row["median"] = src.get("median")
    elif name == "education":
        plus = src.get("bachelors_plus")
        row["bachelors_plus"] = None if plus is None else round(plus / total, 5)
    elif name == "nativity":
        imm = src.get("immigrants")
        row["immigrants"] = None if imm is None else round(imm / total, 5)
    elif name == "commute":
        row["avg_minutes"] = src.get("avg_minutes")
    return row


def specialists(rows: dict[str, dict | None], national: dict[str, dict]) -> list[dict]:
    out = []
    for name in SPECIALIST_ROWS:
        row = rows.get(name)
        if not row or row["total"] < SPECIALIST_MIN_TOTAL:
            continue
        for k, share in row["shares"].items():
            nat = national[name]["shares"][k]
            if nat <= 0 or share < SPECIALIST_MIN_SHARE:
                continue
            ratio = share / nat
            if ratio >= SPECIALIST_HIGH or ratio <= SPECIALIST_LOW:
                out.append({"row": name, "key": k, "share": share, "national": nat, "ratio": round(ratio, 3)})
    return sorted(out, key=lambda s: -s["ratio"])


def build() -> None:
    payload = load_interim_payload("statcan_citizens")
    areas = payload["data"]["areas"]
    qc = areas["24"]
    national = {name: make_row(name, qc[name]) for name in GROUPS}
    for name, row in national.items():
        if row is None:
            raise RuntimeError(f"citizens: Quebec has no {name} row")
    cities = json.loads((WEB_DATA / "cities.json").read_text(encoding="utf-8"))

    out: dict[str, dict | None] = {}
    for c in cities:
        area = areas.get(c["id"][-3:])
        rows = {name: make_row(name, area.get(name) if area else None) for name in GROUPS}
        if not any(rows.values()):
            out[c["id"]] = None
            continue
        flags = [r["reliable"] for r in rows.values() if r]
        out[c["id"]] = {**rows, "reliable": False if False in flags else True, "specialists": specialists(rows, national)}

    doc = {
        "version": 1,
        "vintage": payload.get("vintage") or "Recensement de 2021",
        "year": 2021,
        "sources": ["statcan_citizens"],
        "rows": ROWS,
        "groups": {r: [{"key": k, "label": label, **({"noc": noc} if noc else {})} for k, label, noc in gs] for r, gs in GROUPS.items()},
        "figures": FIGURES,
        "rule": {"specialist_high": SPECIALIST_HIGH, "specialist_low": SPECIALIST_LOW, "specialist_min_share": SPECIALIST_MIN_SHARE,
                 "specialist_min_total": SPECIALIST_MIN_TOTAL, "reliable_max": RELIABLE_MAX, "text": RULE_TEXT},
        "national": national,
        "cities": out,
    }
    write_web("citizens.json", doc)
    n_rows = sum(1 for c in out.values() if c for name in GROUPS if c.get(name))
    print(f"    {sum(1 for c in out.values() if c)} villes, {n_rows} rangées; {sum(1 for c in out.values() if c and not c['reliable'])} peu fiables")


# ---------------------------------------------------------------------------------------------- check


def _check_row(label: str, name: str, row: dict, keys: list[str], bad: list[str]) -> None:
    if set(row["counts"]) != set(keys) or set(row["shares"]) != set(keys) or set(row["figures"]) != set(keys):
        bad.append(f"{label} : catégories différentes de celles de la rangée")
        return
    if any(not isinstance(v, int) or v < 0 for v in row["counts"].values()):
        bad.append(f"{label} : effectifs invalides")
    if row["total"] != sum(row["counts"].values()) or row["total"] <= 0:
        bad.append(f"{label} : le total n'est pas la somme des effectifs")
    if abs(sum(row["shares"].values()) - 1) > 0.001:
        bad.append(f"{label} : les parts ne totalisent pas 1")
    if sum(row["figures"].values()) != FIGURES[name]:
        bad.append(f"{label} : les figures ne totalisent pas {FIGURES[name]}")
    if row.get("reliable") not in (True, False, None):
        bad.append(f"{label} : reliable doit être true, false ou null")


def check(web_dir: Path) -> list[tuple[str, str]]:
    path = Path(web_dir) / "citizens.json"
    if not path.exists():
        return [("NOTE", "citizens.json non construit (facultatif)")]
    d = json.loads(path.read_text(encoding="utf-8"))
    bad: list[str] = []
    if d.get("version") != 1:
        bad.append("version doit valoir 1")
    groups = {r: [g["key"] for g in gs] for r, gs in (d.get("groups") or {}).items()}
    if set(groups) != set(ROWS) or not isinstance((d.get("rule") or {}).get("text"), str):
        bad.append("rangées ou règle manquantes")
        return [("FAIL", f"citizens.json : {m}") for m in bad]
    for name in ROWS:
        nat = (d.get("national") or {}).get(name)
        if not nat:
            bad.append(f"Québec : rangée {name} manquante")
        else:
            _check_row(f"Québec {name}", name, nat, groups[name], bad)
    cities_path = Path(web_dir) / "cities.json"
    pop = {c["id"]: c.get("population") for c in json.loads(cities_path.read_text(encoding="utf-8"))} if cities_path.exists() else None
    warn, note = [], []
    for cid, c in (d.get("cities") or {}).items():
        if pop is not None and cid not in pop:
            bad.append(f"ville {cid} absente de cities.json")
        if c is None:
            continue
        for name in ROWS:
            if c.get(name):
                _check_row(f"ville {cid} {name}", name, c[name], groups[name], bad)
        for s in c.get("specialists") or []:
            if s["row"] not in SPECIALIST_ROWS or s["key"] not in groups.get(s["row"], []):
                bad.append(f"ville {cid} : spécialiste {s['row']}.{s['key']} inconnu")
        age, p = c.get("age"), (pop or {}).get(cid)
        if age and p and not 0.8 <= age["total"] / p <= 1.2:
            (warn if p >= 5000 else note).append(f"ville {cid} : l'âge compte {age['total']:,} personnes pour une population de {p:,}")
    out = [("FAIL", f"citizens.json : {m}") for m in bad[:10]]
    if len(bad) > 10:
        out.append(("FAIL", f"citizens.json : … et {len(bad) - 10} autres problèmes"))
    out += [("WARN", f"citizens.json : {m}") for m in warn[:5]]
    out += [("NOTE", f"citizens.json : {m} (la population de cities.json est une estimation, ou couvre un autre territoire)") for m in note[:3]]
    if not bad:
        n = sum(1 for c in (d.get("cities") or {}).values() if c)
        out.append(("PASS", f"citizens.json : {n} villes, {sum(1 for c in d['cities'].values() if c and c.get('birthplace'))} avec le lieu de naissance"))
    return out
