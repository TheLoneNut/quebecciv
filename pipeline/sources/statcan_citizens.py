"""Who lives in each Quebec city, from the 2021 Census (Statistics Canada): age, education, origin, commute, occupation.

Nine tables of the 98-10 series, asked through the Web Data Service for only the cells the Citizens rows need, for every
census metropolitan area and agglomeration of Quebec ("with parts" tables give the Quebec part of Ottawa–Gatineau,
Campbellton and Hawkesbury) and for Quebec as a whole:

* 98-10-0020-01  age in single years, median age (100 % data, no confidence interval);
* 98-10-0309-01  highest certificate, diploma or degree, people 25 and over;
* 98-10-0300-01  immigrant status and period of immigration, all residents;
* 98-10-0302-01  place of birth (Quebec, elsewhere in Canada, outside Canada); the table only has the census
  metropolitan areas, so agglomerations stay null;
* 98-10-0457-01  main mode of commuting and average commuting duration, people with a usual place of work or none fixed;
* 98-10-0455-01  place of work status (the people who worked at home join the commute row);
* 98-10-0594-01  employed people by NOC 2021 broad occupation category;
* 98-10-0061-01  median total income of households in 2020 (100 % data), all households;
* 98-10-0253-01  median monthly shelter cost of renter households (the table has no "parts": Ottawa–Gatineau, Campbellton and
  Hawkesbury are not in it as Quebec parts, so their rent stays unknown).

Counts are randomly rounded to a multiple of 5. Long-form tables (all but the age table) come with a 95 % confidence
interval, kept for the total of each row so the builder can flag a row whose total is too uncertain.

Every dimension member is addressed by its id, and `EXPECT` checks the ids against the cube's own metadata on each
fetch, so a renumbered table fails loudly instead of silently reading the wrong cell.
"""

from __future__ import annotations

import hashlib
import json
import re

from ..core import fetch
from ..core.source import Source, SourceInfo
from . import _wds

PIDS = {
    "age": 98100020, "education": 98100309, "nativity": 98100300, "birthplace": 98100302,
    "commute": 98100457, "home": 98100455, "workforce": 98100594, "income": 98100061, "rent": 98100253,
}
FILE = "citizens_quebec.json"
PAGE = "https://www150.statcan.gc.ca/t1/tbl1/fr/tv.action?pid=9810030901"

# The dimension members each table is read at, as {dimension position: {member id: start of its English name}}.
TOTAL_AGE, TOTAL_GENDER, COUNT, CI_LOW, CI_HIGH = 1, 1, 1, 2, 3
EXPECT = {
    "age": {2: {1: "2021"}, 4: {1: "Total - Gender"}, 3: {1: "Total - Age", 128: "Median age", 2: "0 to 14 years", 82: "65 years and over"}},
    "education": {
        2: {1: "Total - Highest", 2: "No certificate", 3: "High (secondary)", 5: "Postsecondary certificate or diploma below", 11: "Bachelor’s degree or higher",
            12: "Bachelor's degree"},
        3: {1: "Total - Immigrant"}, 4: {5: "25 to 64 years", 13: "65 years and over"}, 5: {1: "Total - Gender"},
        6: {1: "Count", 2: "95% confidence interval lower", 3: "95% confidence interval upper"},
        7: {1: "Total - Labour force status"}, 8: {1: "Total - Mother tongue"},
    },
    "nativity": {
        2: {1: "Total - Single"}, 3: {1: "Total - Age"}, 4: {1: "Total - Gender"},
        5: {1: "Count", 2: "95% confidence interval lower", 3: "95% confidence interval upper"}, 6: {1: "Total - Mother tongue"},
        7: {1: "Total - Immigrant", 2: "Non-immigrants", 3: "Immigrants", 7: "2001 to 2010",
            8: "2011 to 2021", 11: "Non-permanent residents"},
    },
    "birthplace": {
        2: {1: "Total - Citizenship"}, 3: {1: "Total - Age"}, 4: {1: "Total - Gender"},
        5: {1: "Count", 2: "95% confidence interval lower", 3: "95% confidence interval upper"},
        6: {1: "Total", 2: "Inside Canada", 7: "Quebec", 16: "Outside Canada"}, 7: {1: "Total - Immigrant"},
    },
    "commute": {
        2: {1: "Total - Time leaving"}, 3: {1: "Total - Age"}, 4: {1: "Total - Gender"},
        5: {1: "Count", 2: "95% confidence interval lower", 3: "95% confidence interval upper"},
        6: {1: "Total - Main mode", 2: "Car, truck or van", 4: "Driver (only", 12: "Public transit", 18: "Walked"},
        7: {1: "Total - Commuting duration", 7: "Average commuting duration"},
    },
    "home": {
        2: {1: "Total - Occupation"}, 3: {1: "Total - Age"}, 4: {1: "Total - Gender"}, 5: {1: "Count"}, 6: {1: "Total - Industry"},
        7: {1: "Total - Place of work", 2: "Worked at home"},
    },
    "income": {
        2: {1: "Total"}, 3: {1: "Total - Structural type"}, 4: {2: "Median total income of households"},
    },
    "rent": {
        2: {1: "Total - Shelter-cost-to-income"}, 3: {1: "Total - Household type"}, 4: {1: "Number of private households"},
        5: {1: "Total - Total income"}, 6: {12: "Median shelter cost"}, 7: {5: "Renter"},
    },
    "workforce": {
        2: {1: "Total - Industry"}, 3: {1: "Total - Age"}, 4: {1: "Total - Gender"},
        5: {1: "Count", 2: "95% confidence interval lower", 3: "95% confidence interval upper"},
        6: {1: "Total - Occupation", 3: "All occupations"}, 7: {2: "Employed"},
    },
}

# Age bands as the names of the single-year members and 5-year groups that make them (the table has no 18-year edge).
AGE_BANDS = {
    "child": ["0 to 14 years", "15", "16", "17"],
    "young": ["18", "19", "20 to 24 years", "25 to 29 years", "30 to 34 years"],
    "midlife": [f"{a} to {a + 4} years" for a in range(35, 65, 5)],
    "elder": ["65 years and over"],
}
NOC = {"executive": [0], "clerk": [1], "engineer": [2], "healer": [3], "scholar": [4, 5], "service": [6], "builder": [7], "farmer": [8], "maker": [9]}


def plans(age_ids: dict[str, int], noc_ids: dict[int, int]) -> dict[str, dict[str, dict[int, int]]]:
    """{table: {cell name: {dimension position: member id}}}: every cell the Citizens rows need, per geography."""
    p: dict[str, dict[str, dict[int, int]]] = {}
    p["age"] = {"total": {2: 1, 3: 1, 4: 1}, "median": {2: 1, 3: 128, 4: 1}}
    for band, names in AGE_BANDS.items():
        for n in names:
            p["age"][f"{band}:{n}"] = {2: 1, 3: age_ids[n], 4: 1}
    ed = {}
    for cert in (1, 2, 3, 5, 11, 12):
        for age in (5, 13):  # 25 to 64 and 65 and over
            ed[f"e{cert}.{age}"] = {2: cert, 3: 1, 4: age, 5: 1, 6: COUNT, 7: 1, 8: 1}
    for age in (5, 13):
        ed[f"lo.{age}"] = {2: 1, 3: 1, 4: age, 5: 1, 6: CI_LOW, 7: 1, 8: 1}
        ed[f"hi.{age}"] = {2: 1, 3: 1, 4: age, 5: 1, 6: CI_HIGH, 7: 1, 8: 1}
    p["education"] = ed
    nat = {}
    for imm in (1, 2, 3, 7, 8, 11):
        nat[f"n{imm}"] = {2: 1, 3: 1, 4: 1, 5: COUNT, 6: 1, 7: imm}
    nat["lo"], nat["hi"] = ({2: 1, 3: 1, 4: 1, 5: s, 6: 1, 7: 1} for s in (CI_LOW, CI_HIGH))
    p["nativity"] = nat
    bp = {f"b{b}": {2: 1, 3: 1, 4: 1, 5: COUNT, 6: b, 7: 1} for b in (1, 2, 7, 16)}
    bp["lo"], bp["hi"] = ({2: 1, 3: 1, 4: 1, 5: s, 6: 1, 7: 1} for s in (CI_LOW, CI_HIGH))
    p["birthplace"] = bp
    com = {f"c{m}": {2: 1, 3: 1, 4: 1, 5: COUNT, 6: m, 7: 1} for m in (1, 2, 4, 12, 18)}
    com["avg"] = {2: 1, 3: 1, 4: 1, 5: COUNT, 6: 1, 7: 7}
    com["lo"], com["hi"] = ({2: 1, 3: 1, 4: 1, 5: s, 6: 1, 7: 1} for s in (CI_LOW, CI_HIGH))
    p["commute"] = com
    p["home"] = {"home": {2: 1, 3: 1, 4: 1, 5: COUNT, 6: 1, 7: 2}}
    wf = {}
    for d, mid in noc_ids.items():
        wf[f"o{d}"] = {2: 1, 3: 1, 4: 1, 5: COUNT, 6: mid, 7: 2}
    wf["total"] = {2: 1, 3: 1, 4: 1, 5: COUNT, 6: 3, 7: 2}
    wf["lo"], wf["hi"] = ({2: 1, 3: 1, 4: 1, 5: s, 6: 3, 7: 2} for s in (CI_LOW, CI_HIGH))
    p["workforce"] = wf
    p["income"] = {"median": {2: 1, 3: 1, 4: 2}}
    p["rent"] = {"median": {2: 1, 3: 1, 4: 1, 5: 1, 6: 12, 7: 5}}
    return p


def _geo(m: dict) -> bool:
    """A Quebec census metropolitan area or agglomeration (its Quebec part when it straddles a border), or the province."""
    n = m["memberNameEn"]
    return n.endswith(", Que.") or n == "Quebec"


def _expect(table: str, dims: dict[int, dict]) -> None:
    for pos, members in EXPECT[table].items():
        have = {m["memberId"]: m["memberNameEn"].strip() for m in dims[pos]["member"]}
        for mid, start in members.items():
            if not have.get(mid, "").startswith(start):
                raise RuntimeError(f"table {PIDS[table]}: member {mid} of dimension {pos} is {have.get(mid)!r}, expected {start!r}...")


def _ids(meta: dict, table: str):
    dims = {d["dimensionPositionId"]: d for d in meta["dimension"]}
    _expect(table, dims)
    return dims


def _unique(members: list[dict], name: str) -> int:
    hits = [m["memberId"] for m in members if m["memberNameEn"].strip() == name]
    if len(hits) != 1:
        raise RuntimeError(f"expected one member named {name!r}, found {len(hits)}")
    return hits[0]


def _value(cells: dict, name: str):
    c = cells.get(name)
    return None if c is None or c.get("value") is None else c["value"]


def _sum(cells: dict, names: list[str]) -> int | None:
    vals = [_value(cells, n) for n in names]
    return None if any(v is None for v in vals) else int(round(sum(vals)))


def _halfwidth(total, lo, hi) -> float | None:
    """Half the 95 % interval as a share of the total, or None when any of the three is unknown."""
    if total is None or lo is None or hi is None or total <= 0:
        return None
    return round((hi - lo) / 2 / total, 4)


def record(cells: dict[str, dict[str, dict]]) -> dict:
    """One geography's rows from its cells ({table: {cell name: cell}}). A count whose cells are missing stays null."""
    a, e, n, b, c, h, w, inc, rent = (cells.get(t, {}) for t in ("age", "education", "nativity", "birthplace", "commute", "home", "workforce", "income", "rent"))
    out: dict = {}

    out["age"] = {"counts": {band: _sum(a, [f"{band}:{x}" for x in names]) for band, names in AGE_BANDS.items()},
                  "median": _value(a, "median"), "ci": None}

    ed = lambda cert: _sum(e, [f"e{cert}.{x}" for x in (5, 13)])  # noqa: E731 - 25 to 64 plus 65 and over
    bplus, bach = ed(11), ed(12)  # master's and above = "bachelor's or higher" minus bachelor's: the four small members are often suppressed
    out["education"] = {
        "counts": {"less_than_hs": ed(2), "high_school": ed(3), "some_college": ed(5), "bachelors": ed(12),
                   "graduate": None if bplus is None or bach is None else bplus - bach},
        "bachelors_plus": bplus,
        "ci": _halfwidth(ed(1), _sum(e, ["lo.5", "lo.13"]), _sum(e, ["hi.5", "hi.13"])),
    }

    recent = _sum(n, ["n7", "n8"])
    imm = _sum(n, ["n3"])
    early = None if imm is None or recent is None else imm - recent  # the three older periods are each suppressed more often than their sum
    out["nativity"] = {
        "counts": {"non_immigrant": _sum(n, ["n2"]), "immigrant_early": early, "immigrant_recent": recent,
                   "non_permanent": _sum(n, ["n11"])},
        "immigrants": imm,
        "ci": _halfwidth(_value(n, "n1"), _value(n, "lo"), _value(n, "hi")),
    }

    if _value(b, "b1") is None:
        out["birthplace"] = None  # agglomerations are not in the table
    else:
        inside, quebec = _value(b, "b2"), _value(b, "b7")
        out["birthplace"] = {
            "counts": {"born_in_state": None if quebec is None else int(quebec),
                       "other_state": None if inside is None or quebec is None else int(inside - quebec),
                       "foreign_born": _sum(b, ["b16"])},
            "ci": _halfwidth(_value(b, "b1"), _value(b, "lo"), _value(b, "hi")),
        }

    tot, car, alone, tr, wk = (_sum(c, [x]) for x in ("c1", "c2", "c4", "c12", "c18"))
    # carpool = every car trip but the lone driver's; other = bicycle, motorcycle and the rest, taken from the total
    other = None if None in (tot, car, tr, wk) else tot - car - tr - wk
    out["commute"] = {
        "counts": {"drove_alone": _sum(c, ["c4"]), "carpool": None if car is None or alone is None else car - alone,
                   "transit": _sum(c, ["c12"]), "walk": _sum(c, ["c18"]), "other": other, "home": _sum(h, ["home"])},
        "avg_minutes": _value(c, "avg"),
        "ci": _halfwidth(_value(c, "c1"), _value(c, "lo"), _value(c, "hi")),
    }

    out["workforce"] = {
        "counts": {k: _sum(w, [f"o{d}" for d in ds]) for k, ds in NOC.items()},
        "ci": _halfwidth(_value(w, "total"), _value(w, "lo"), _value(w, "hi")),
    }
    median = _value(inc, "median")
    out["income"] = {"median": None if median is None else int(round(median))}  # dollars, 2020; null when suppressed
    rent_median = _value(rent, "median")
    out["rent"] = {"median": None if rent_median is None else int(round(rent_median))}  # dollars a month, renter households
    return out


class StatcanCitizens(Source):
    info = SourceInfo(
        id="statcan_citizens",
        title="Profil des citoyens des villes du Québec, Recensement de 2021 (tableaux 98-10-0020, 0300, 0302, 0309, 0455, "
        "0457 et 0594)",
        publisher="Statistique Canada",
        homepage=PAGE,
        license="Licence du gouvernement ouvert – Canada",
        description="Âge, scolarité, statut d'immigrant, lieu de naissance, mode de déplacement vers le travail et "
        "profession des résidents de chaque RMR et AR du Québec (partie québécoise des régions qui chevauchent une "
        "frontière), selon le Recensement de 2021. Les comptes sont arrondis aléatoirement à un multiple de 5; les "
        "tableaux de l'échantillon (25 %) donnent un intervalle de confiance à 95 %. Le lieu de naissance n'existe que "
        "pour les RMR.",
        used_for=["Citoyens (vue de la ville) : main-d'œuvre, âge, trajet, scolarité, origines"],
    )

    def fetch(self, force=False):
        if (self.raw_dir / FILE).exists() and not force:
            return
        if self.offline:
            raise fetch.OfflineError(f"--offline: {self.id}/{FILE} is not cached")
        metas = {t: _wds.metadata(pid) for t, pid in PIDS.items()}
        dims = {t: _ids(m, t) for t, m in metas.items()}
        age_members = dims["age"][3]["member"]
        age_ids = {n: _unique(age_members, n) for names in AGE_BANDS.values() for n in names}
        noc = [m for m in dims["workforce"][6]["member"] if re.fullmatch(r"\d ", m["memberNameEn"][:2]) and m.get("parentMemberId") == 3]
        noc_ids = {int(m["memberNameEn"][0]): m["memberId"] for m in noc}
        if sorted(noc_ids) != list(range(10)):
            raise RuntimeError(f"table {PIDS['workforce']}: expected the 10 NOC broad categories, found {sorted(noc_ids)}")
        plan = plans(age_ids, noc_ids)

        geos: dict[str, dict] = {}
        out: dict[str, dict[str, dict[str, dict]]] = {}
        for table, pid in PIDS.items():
            members = [m for m in dims[table][1]["member"] if _geo(m)]
            coords, back = [], {}
            for g in members:
                code = g["classificationCode"]
                geos.setdefault(code, {"en": g["memberNameEn"], "fr": g["memberNameFr"]})
                for name, parts in plan[table].items():
                    co = _wds.coordinate({1: g["memberId"], **parts})
                    coords.append(co)
                    back[co] = (code, name)
            print(f"    {table}: {len(members)} territoires, {len(coords)} cellules")
            for co, cell in _wds.cells(pid, coords).items():
                code, name = back[co]
                out.setdefault(table, {}).setdefault(code, {})[name] = cell
        body = json.dumps({"pids": PIDS, "geos": geos, "cells": out}, ensure_ascii=False).encode()

        def attempt(tmp):
            tmp.write_bytes(body)
            return hashlib.sha256(body).hexdigest(), len(body)

        fetch._download_with(self.id, f"{_wds.API}/getDataFromCubePidCoordAndLatestNPeriods (9 tables)", FILE, attempt, force=True)

    def process(self):
        doc = json.loads((self.raw_dir / FILE).read_text(encoding="utf-8"))
        areas = {}
        for code, g in doc["geos"].items():
            key = code if code == "24" else code[-3:]  # "24505" (Quebec part) and "462" both become the 3-digit area id
            cells = {t: doc["cells"].get(t, {}).get(code, {}) for t in PIDS}
            areas[key] = {"name_fr": g["fr"], **record(cells)}
        return {"vintage": "Recensement de 2021", "_files": [FILE], "areas": areas}

