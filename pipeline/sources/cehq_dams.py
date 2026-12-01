"""Répertoire des barrages (Centre d'expertise hydrique du Québec): where Hydro-Québec's dams are.

The downloadable repertoire is a binary Excel file (.xls) of every dam subject to the Dam Safety Act, one row per dam and
use, with its coordinates (NAD83), municipality, reservoir, height and owner. It has no power output: this source keeps
only the dams of Hydro-Québec's "aménagements" (and of the Manicouagan partnership that owns McCormick), de-duplicated by
dam number, so the resources builder can put each generating station at its main dam.

The publisher states that the download is refreshed irregularly and that its data are not systematically validated.
"""

from __future__ import annotations

from ..core.source import Source, SourceInfo
from ..core.xls import MAGIC, read_xls
from ._resource_util import download_checked

URL = "https://www.cehq.gouv.qc.ca/depot/Barrages/bd/repertoire_des_barrages.xls"
FILE = "repertoire_des_barrages.xls"

# Column header → key. Headers are matched after stripping blanks, because the sheet pads some of them.
COLUMNS = {
    "Numéro du barrage": "id", "Nom du barrage": "name", "Région administrative": "region", "MRC": "mrc",
    "Municipalité": "municipality", "Latitude (NAD 83)": "lat", "Longitude (NAD 83)": "lon",
    "Nom du réservoir": "reservoir", "Aménagement": "amenagement", "Cours d'eau": "watercourse",
    "Utilisation": "use", "Hauteur aval (m)": "height_m", "Année de construction": "built",
    "Capacité de retenue (m3)": "reservoir_m3", "Propriétaire": "owner",
}
HQ_PREFIX = "aménagement hydro-québec"


def is_hydro_quebec(amenagement: str | None, owner: str | None) -> bool:
    """A dam of one of Hydro-Québec's aménagements, or owned by Hydro-Québec or the Manicouagan partnership."""
    a, o = (amenagement or "").lower(), (owner or "").lower()
    return a.startswith(HQ_PREFIX) or "hydro-québec" in o or "hydro-quebec" in o or "hydroélectrique manicouagan" in o


def _clean(v):
    if isinstance(v, str):
        v = v.strip()
        return v or None
    return v


def parse_dams(rows: list[list]) -> list[dict]:
    """The Hydro-Québec dams of the sheet's rows, one per dam number (a dam repeated for each use keeps all its uses)."""
    head = next((i for i, r in enumerate(rows) if any(isinstance(c, str) and c.strip() == "Numéro du barrage" for c in r)), None)
    if head is None:
        raise ValueError("the dam repertoire has no 'Numéro du barrage' header row: did the layout change?")
    index = {}
    for col, label in enumerate(rows[head]):
        key = COLUMNS.get(label.strip()) if isinstance(label, str) else None
        if key:
            index[key] = col
    missing = sorted(set(COLUMNS.values()) - set(index))
    if missing:
        raise ValueError(f"the dam repertoire lost columns {missing}: did the layout change?")
    dams: dict[str, dict] = {}
    for r in rows[head + 1:]:
        rec = {k: _clean(r[c]) if c < len(r) else None for k, c in index.items()}
        if not rec["id"] or not is_hydro_quebec(rec["amenagement"], rec["owner"]):
            continue
        for k in ("lat", "lon", "height_m", "reservoir_m3"):
            if not isinstance(rec[k], (int, float)):
                rec[k] = None
        if isinstance(rec["built"], float):
            rec["built"] = int(rec["built"])
        d = dams.get(rec["id"])
        if d is None:
            dams[rec["id"]] = {**rec, "uses": [rec["use"]] if rec["use"] else []}
        elif rec["use"] and rec["use"] not in d["uses"]:
            d["uses"].append(rec["use"])
    for d in dams.values():
        d.pop("use")
    return list(dams.values())


class CehqDams(Source):
    info = SourceInfo(
        id="cehq_dams",
        title="Répertoire des barrages du Québec (barrages d'Hydro-Québec)",
        publisher="Centre d'expertise hydrique du Québec (ministère de l'Environnement, de la Lutte contre les changements "
        "climatiques, de la Faune et des Parcs)",
        homepage="https://www.cehq.gouv.qc.ca/barrages/default.asp",
        license="Données publiques du gouvernement du Québec (aucune licence précisée sur la page de diffusion)",
        description="Position, hauteur, année de construction et réservoir des barrages d'Hydro-Québec (coordonnées NAD83). "
        "Le répertoire ne donne pas la puissance : elle vient du tableau des centrales d'Hydro-Québec. Le diffuseur "
        "précise que la version téléchargeable est mise à jour de façon irrégulière et que ses données ne sont pas "
        "validées systématiquement.",
        used_for=["Ressources : position des centrales hydroélectriques"],
    )

    def fetch(self, force=False):
        if download_checked(self, URL, FILE, force=force, magic=MAGIC, binary=True) is None:
            raise RuntimeError(f"the dam repertoire is not at {URL} any more (the page is "
                               "https://www.cehq.gouv.qc.ca/barrages/default.asp)")

    def process(self):
        dams = parse_dams(read_xls(self.raw_dir / FILE))
        groups = {d["amenagement"] for d in dams if d["amenagement"]}
        print(f"    {len(dams)} barrages d'Hydro-Québec, {len(groups)} aménagements")
        return {"vintage": "Répertoire des barrages du Québec", "_files": [FILE], "dams": dams}
