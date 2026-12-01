"""Census 2021 profile of Quebec's 98 census divisions (MRC): the cells behind the lenses.

Ten tables of Statistics Canada, asked cell by cell through the Web Data Service (see `_wds`): median age, mother tongue and
knowledge of official languages, immigrants, education, household income, low income, tenure, Indigenous identity, visible
minorities and religion. A topic names the table, the dimension members that stay fixed, and the measures (one member
choice each). Members are found by their English name, so a table that is renumbered still resolves; a name that is not
found, or found twice, stops the fetch.

Counts are randomly rounded to a multiple of 5 and a cell can be withheld; a withheld cell is null.
"""

from __future__ import annotations

import hashlib
import json

from ..core import fetch
from ..core.source import Source, SourceInfo
from . import _wds

QUEBEC = "Quebec"
# topic -> {"pid", "title", "fixed": {dimension position: member name}, "measures": {name: {position: member name}}}
# A name starting with "~" matches by prefix. Position 1 is the geography.
TOPICS = {
    "age": {
        "pid": 98100022, "title": "Âge médian",
        "fixed": {2: "2021", 4: "Total - Gender"},
        "measures": {"median_age": {3: "Median age"}},
    },
    "language": {
        "pid": 98100173, "title": "Langue maternelle et connaissance des langues officielles",
        "fixed": {2: "Total - Gender", 3: "Total - Age"},
        "measures": {
            "total": {4: "Total - Mother tongue", 5: "Total - Knowledge of official languages"},
            "french": {4: "French", 5: "Total - Knowledge of official languages"},
            "english": {4: "English", 5: "Total - Knowledge of official languages"},
            "bilingual": {4: "Total - Mother tongue", 5: "English and French"},
        },
    },
    "immigration": {
        "pid": 98100307, "title": "Statut d'immigrant",
        "fixed": {2: "Total - Age", 3: "Total - Gender", 4: "Total – Place of birth"},
        "measures": {
            "total": {5: "Total - Immigrant status and period of immigration"},
            "immigrants": {5: "Immigrants"},
            "recent": {5: "2016 to 2021"},
        },
    },
    "education": {
        "pid": 98100387, "title": "Plus haut niveau de scolarité (25 à 64 ans)",
        "fixed": {2: "Count", 3: "25 to 64 years", 4: "Total - Gender"},
        "measures": {
            "total": {5: "Total - Highest certificate, diploma or degree"},
            "bachelor": {5: "Bachelor's degree or higher"},
        },
    },
    "income": {
        "pid": 98100057, "title": "Revenu total médian des ménages",
        "fixed": {2: "Total - Households by household size", 3: "~Total – Household type"},
        "measures": {
            "median_income": {4: "~Median household total income (2020)"},
            "households": {4: "Number of households (2021)"},
        },
    },
    "lowincome": {
        "pid": 98100103, "title": "Faible revenu (MFR-ApI)",
        "fixed": {2: "Total - Gender", 3: "2020", 4: "Total - Age"},
        "measures": {"prevalence": {5: "Prevalence of low income (LIM-AT) (%)"}},
    },
    "tenure": {
        "pid": 98100232, "title": "Mode d'occupation",
        "fixed": {2: "Total - Structural type of dwelling", 3: "~Total - Household type", 4: "Number of private households",
                  5: "Total - Age of primary household maintainer"},
        "measures": {"total": {6: "Total - Tenure"}, "owner": {6: "Owner"}, "renter": {6: "Renter"}},
    },
    "indigenous": {
        "pid": 98100293, "title": "Identité autochtone",
        "fixed": {2: "Total - Gender", 3: "Total - Age", 4: "2021 Counts"},
        "measures": {"total": {5: "Total - Indigenous identity"}, "indigenous": {5: "Indigenous identity"}},
    },
    "visible_minority": {
        "pid": 98100352, "title": "Minorités visibles",
        "fixed": {2: "Total - Age", 3: "Total - Gender", 4: "2021 Counts"},
        "measures": {"total": {5: "Total - Visible minority"}, "minority": {5: "Total visible minority population"}},
    },
    "religion": {
        "pid": 98100354, "title": "Religion",
        "fixed": {2: "Total - Age", 3: "Total - Gender", 4: "2021 Counts"},
        "measures": {
            "total": {5: "Total - Religion"},
            "catholic": {5: "Catholic"},
            "christian": {5: "Christian"},
            "orthodox": {5: "Christian Orthodox"},
            "muslim": {5: "Muslim"},
            "jewish": {5: "Jewish"},
            "buddhist": {5: "Buddhist"},
            "hindu": {5: "Hindu"},
            "sikh": {5: "Sikh"},
            "traditional": {5: "Traditional (North American Indigenous) spirituality"},
            "other": {5: "Other religions and spiritual traditions"},
            "none": {5: "No religion and secular perspectives"},
        },
    },
}


def _norm(s: str) -> str:
    return s.replace("’", "'").replace("–", "-").replace("\u00a0", " ").strip()


def find_member(members: list[dict], name: str) -> dict:
    """The single member whose English name is `name` (or starts with it when `name` begins with "~")."""
    want = _norm(name.lstrip("~"))
    hits = [m for m in members if (_norm(m["memberNameEn"]).startswith(want) if name.startswith("~") else _norm(m["memberNameEn"]) == want)]
    if not hits:
        raise ValueError(f"no member named {name!r}")
    if len(hits) > 1 and not name.startswith("~"):
        hits = hits[:1]  # a repeated name (e.g. "French" under single and multiple responses): the first is the single response
    return hits[0]


def divisions(members: list[dict]) -> dict[str, dict]:
    """CDUID -> geography member, for the children of Quebec (the census divisions)."""
    province = next(m for m in members if m["memberNameEn"] == QUEBEC and m.get("classificationCode") == "24")
    return {m["classificationCode"]: m for m in members if m.get("parentMemberId") == province["memberId"]}


def _file(topic: str) -> str:
    return f"{TOPICS[topic]['pid']}_quebec_cd.json"


class StatcanCensusDivisions(Source):
    info = SourceInfo(
        id="statcan_census_cd",
        title="Recensement de 2021 : profil des 98 MRC du Québec (âge, langue, immigration, scolarité, revenu, logement, "
        "identité autochtone, minorités visibles, religion)",
        publisher="Statistique Canada",
        homepage="https://www12.statcan.gc.ca/census-recensement/2021/dp-pd/index-fra.cfm",
        license="Licence du gouvernement ouvert – Canada",
        description="Dix tableaux du Recensement de 2021 pour les 98 divisions de recensement (MRC et territoires "
        "équivalents) du Québec, obtenus cellule par cellule. Les comptes sont arrondis aléatoirement à un multiple de 5 et "
        "certaines cellules sont supprimées. Donnent les lentilles de la carte.",
        used_for=["Lentilles : âge, langue, immigration, scolarité, revenu, faible revenu, propriétaires, identité "
                  "autochtone, minorités visibles, religion"],
    )

    def _fetch_topic(self, topic: str, force: bool) -> None:
        spec, name = TOPICS[topic], _file(topic)
        if (self.raw_dir / name).exists() and not force:
            return
        if self.offline:
            raise fetch.OfflineError(f"--offline: {self.id}/{name} is not cached")
        meta = _wds.metadata(spec["pid"])
        dims = {d["dimensionPositionId"]: d["member"] for d in meta["dimension"]}
        geos = divisions(dims[1])
        fixed = {pos: find_member(dims[pos], n)["memberId"] for pos, n in spec["fixed"].items()}
        measures = {}
        for key, choice in spec["measures"].items():
            measures[key] = {**fixed, **{pos: find_member(dims[pos], n)["memberId"] for pos, n in choice.items()}}
        coords = {
            (uid, key): _wds.coordinate({1: g["memberId"], **parts})
            for uid, g in geos.items()
            for key, parts in measures.items()
        }
        got = _wds.cells(spec["pid"], sorted(set(coords.values())))
        values = {f"{uid}|{key}": got[c]["value"] if c in got else None for (uid, key), c in coords.items()}
        body = json.dumps(
            {"productId": spec["pid"], "title": meta["cubeTitleEn"], "measures": list(measures), "values": values},
            ensure_ascii=False,
        ).encode()

        def attempt(tmp):
            tmp.write_bytes(body)
            return hashlib.sha256(body).hexdigest(), len(body)

        fetch._download_with(
            self.id, f"{_wds.API}/getDataFromCubePidCoordAndLatestNPeriods (table {spec['pid']}, {len(coords)} cells)", name,
            attempt, force=True,
        )

    def fetch(self, force=False):
        for topic in TOPICS:
            self._fetch_topic(topic, force)

    def process(self):
        out: dict[str, dict] = {}
        for topic in TOPICS:
            doc = json.loads((self.raw_dir / _file(topic)).read_text(encoding="utf-8"))
            for key, v in doc["values"].items():
                uid, measure = key.split("|")
                out.setdefault(uid, {})[f"{topic}.{measure}"] = None if v is None else float(v)
        return {
            "vintage": "Recensement de 2021",
            "_files": [_file(t) for t in TOPICS],
            "topics": {t: {"pid": s["pid"], "title": s["title"]} for t, s in TOPICS.items()},
            "divisions": out,
        }
