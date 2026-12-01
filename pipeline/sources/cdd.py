"""Base de données canadienne sur les catastrophes (BDC, Sécurité publique Canada): the events that affected Quebec.

The open extract is an Excel workbook of every disaster since 1900 that met the database's criteria (10 or more dead, 100
or more affected, an appeal for help, historical significance...), with the dead, the injured, the evacuated, the place,
a total cost (dollars of the year of the event, often unknown) and a point or polygon. We read the French edition and keep
the events whose list of affected provinces includes Quebec; events that touched several provinces are kept whole.

The extract ends in 2022. The database publishes an event only once its costs are known, and the latest ones are
preliminary. The resource URL changes if the publisher replaces the file: update URL then.
"""

from __future__ import annotations

import re

from ..core.source import Source, SourceInfo
from ..core.xlsx import excel_date, read_xlsx
from ._resource_util import download_checked

URL = ("https://open.canada.ca/data/dataset/1c3d15f9-9cfa-4010-8462-0d67e493d9b9/resource/"
       "25a85034-72db-4878-8086-6c3b510b603a/download/extrait-de-bdc.xlsx")
FILE = "extrait-de-bdc.xlsx"
PAGE = "https://open.canada.ca/data/fr/dataset/1c3d15f9-9cfa-4010-8462-0d67e493d9b9"

# The French edition's columns by position, with the start of the header each must have (a moved column fails loudly).
COL = {"id": 0, "group": 3, "type": 5, "start": 7, "end": 8, "injured": 9, "dead": 10, "evacuated": 11, "place": 12,
       "cost": 14, "geometry": 23, "provinces": 24}
HEADER = {0: "ID D", 3: "SOUS-GROUPE", 5: "TYPE D", 7: "DATE DU D", 8: "DATE DE FIN", 9: "BLESS", 10: "VICTIMES", 11: "ÉVACU",
          12: "ENDROIT", 14: "COÛT TOTAL", 23: "GEOG_OBJ", 24: "PROVINCES_AFFECTED"}
NUMBER = re.compile(r"-?\d+(?:\.\d+)?")


def parse_geometry(wkt: str | None) -> dict | None:
    """{"point": [lon, lat]} or {"rings": [[[lon, lat], ...], ...]} from a POINT / POLYGON / MULTIPOLYGON."""
    if not wkt or wkt == "NULL":
        return None
    kind = wkt.strip().split("(", 1)[0].strip().upper()
    if kind == "POINT":
        nums = [float(x) for x in NUMBER.findall(wkt)]
        return {"point": nums[:2]} if len(nums) >= 2 else None
    if kind in ("POLYGON", "MULTIPOLYGON"):
        rings = []
        for part in re.findall(r"\(([^()]+)\)", wkt):  # every innermost coordinate list (a hole counts as a ring: rare)
            nums = [float(x) for x in NUMBER.findall(part)]
            if len(nums) >= 6:
                rings.append([[nums[i], nums[i + 1]] for i in range(0, len(nums) - 1, 2)])
        return {"rings": rings} if rings else None
    return None


def _num(v):
    return float(v) if isinstance(v, (int, float)) else None  # "NULL" and blanks: unknown, never 0


def parse_events(rows: list[list]) -> list[dict]:
    """The events whose provinces include Quebec, in sheet order."""
    head = rows[0]
    for pos, start in HEADER.items():
        if pos >= len(head) or not str(head[pos]).strip().upper().startswith(start):
            raise ValueError(f"CDD column {pos} is {head[pos] if pos < len(head) else None!r}, expected {start}...: did the layout change?")
    out = []
    for r in rows[1:]:
        r = r + [None] * (max(COL.values()) + 1 - len(r))
        provinces = str(r[COL["provinces"]] or "").split()
        if "QC" not in provinces:
            continue
        start, end = _num(r[COL["start"]]), _num(r[COL["end"]])
        out.append({
            "id": int(r[COL["id"]]), "group": r[COL["group"]], "type": r[COL["type"]], "place": (r[COL["place"]] or "").strip() or None,
            "start": excel_date(start).isoformat() if start is not None else None,
            "end": excel_date(end).isoformat() if end is not None else None,
            "dead": _num(r[COL["dead"]]), "injured": _num(r[COL["injured"]]), "evacuated": _num(r[COL["evacuated"]]),
            "cost": _num(r[COL["cost"]]), "provinces": provinces, "geometry": parse_geometry(r[COL["geometry"]]),
        })
    return out


class Cdd(Source):
    info = SourceInfo(
        id="cdd",
        title="Base de données canadienne sur les catastrophes (BDC)",
        publisher="Sécurité publique Canada, Secrétariat de la BDC",
        homepage=PAGE,
        license="Licence du gouvernement ouvert – Canada",
        description="Catastrophes naturelles, technologiques et conflits (hors guerre) qui ont touché des Canadiens "
        "depuis 1900 : lieu, dates, victimes, blessés, évacués, coût total estimé (en dollars de l'année de l'événement) "
        "et une géométrie. Un événement n'est publié que lorsqu'il est terminé et que ses coûts sont connus; l'extrait "
        "s'arrête en 2022 et ses données récentes sont préliminaires.",
        used_for=["Sinistres : événements coûteux"],
    )

    def fetch(self, force=False):
        download_checked(self, URL, FILE, force=force, magic=b"PK", binary=True)

    def process(self):
        events = parse_events(read_xlsx((self.raw_dir / FILE).read_bytes()))
        if not events:
            raise ValueError("no Quebec events in the CDD extract")
        years = sorted(e["start"][:4] for e in events if e["start"])
        print(f"    {len(events)} événements touchant le Québec ({years[0]}–{years[-1]}), "
              f"{sum(1 for e in events if e['cost'] is not None)} avec un coût")
        return {"vintage": f"BDC, extrait jusqu'en {years[-1]}", "_files": [FILE], "events": events}
