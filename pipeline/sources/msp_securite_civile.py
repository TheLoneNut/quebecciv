"""Événements de sécurité civile (ministère de la Sécurité publique du Québec), depuis juin 2020.

One row per event and municipality: the hazard (`alea`), its severity, the dates, the municipality and a point, and the
name of the operational file (`dossier`) that groups the rows of one event. Only finished events that had consequences
for citizens, property or services are published (CC BY 4.0). The hazard labels were renamed in 2026.

The file is a WFS answer in CSV: the server answers any caller, but only the first request of a session is quick.
"""

from __future__ import annotations

import csv
import io

from ..core.source import Source, SourceInfo

URL = ("https://geoegl.msp.gouv.qc.ca/apis/wss/historiquesc.fcgi?service=wfs&version=1.1.0&request=getfeature"
       "&typename=risc_evenement_igo_public_dq&outputformat=CSV")
FILE = "evenements_securite_civile.csv"
PAGE = "https://www.donneesquebec.ca/recherche/fr/dataset/evenements-de-securite-civile"
COLUMNS = ["alea", "code_municipalite", "municipalite", "code_severite", "severite", "date_signalement", "date_debut",
           "date_fin", "etat", "coord_x", "coord_y", "dossier"]


def _float(s: str) -> float | None:
    try:
        return float(s)
    except (TypeError, ValueError):
        return None  # blank: unknown, never 0


def parse_events(text: str) -> list[dict]:
    """The CSV's rows with the keys the builder uses (lon/lat as numbers, empty text as None)."""
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
    missing = [c for c in COLUMNS if c not in (reader.fieldnames or [])]
    if missing:
        raise ValueError(f"the civil security events lost columns {missing}: did the layout change?")
    out = []
    for r in reader:
        out.append({
            "hazard": (r["alea"] or "").strip() or None, "code": (r["code_municipalite"] or "").strip() or None,
            "municipality": (r["municipalite"] or "").strip() or None, "severity_code": _float(r["code_severite"]),
            "severity": (r["severite"] or "").strip() or None, "reported": (r["date_signalement"] or "").strip() or None,
            "start": (r["date_debut"] or "").strip() or None, "end": (r["date_fin"] or "").strip() or None,
            "state": (r["etat"] or "").strip() or None, "lon": _float(r["coord_x"]), "lat": _float(r["coord_y"]),
            "event": (r["dossier"] or "").strip() or None,
        })
    return out


class MspSecuriteCivile(Source):
    info = SourceInfo(
        id="msp_securite_civile",
        title="Événements de sécurité civile",
        publisher="Ministère de la Sécurité publique du Québec",
        homepage=PAGE,
        license="Attribution (CC-BY 4.0)",
        description="Sinistres terminés ayant eu des conséquences sur les citoyens, les biens ou les services à la "
        "population depuis juin 2020 : l'aléa, la municipalité, la sévérité, les dates et un point. Chaque ligne est un "
        "événement dans une municipalité; le dossier opérationnel regroupe les lignes d'un même événement. Les "
        "événements en cours ne sont pas publiés.",
        used_for=["Sinistres : événements par région et par MRC"],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force, headers={"Accept": "text/csv,*/*"})

    def process(self):
        rows = parse_events((self.raw_dir / FILE).read_text(encoding="utf-8"))
        if not rows:
            raise ValueError("no civil security events")
        print(f"    {len(rows):,} lignes, {len({r['event'] for r in rows if r['event']}):,} dossiers")
        return {"vintage": "Événements de sécurité civile, depuis juin 2020", "_files": [FILE], "rows": rows}
