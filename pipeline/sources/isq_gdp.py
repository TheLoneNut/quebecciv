"""Regional GDP by industry from the Institut de la statistique du Québec (Statistique Québec), 2011 to 2024.

Two full workbooks, one sheet per year: GDP at basic prices in thousands of current dollars, by NAICS sector, for the
17 administrative regions and for the 7 census metropolitan areas (plus "outside the CMAs"). The latest year is an
estimate ("e": estimated; "r": revised), and a cell the ISQ withholds for confidentiality is "X" (stored as null).

Only the Quebec part of Ottawa–Gatineau is covered. The census agglomerations (AR) have no GDP. The ISQ totals add up
to Statistics Canada's provincial GDP; the ISQ's CMA figures differ somewhat from Statistics Canada's own experimental
CMA table (36-10-0468-01): the two methods are not the same, so do not mix them.
"""

from __future__ import annotations

import re
from typing import Iterable

from ..core.source import Source, SourceInfo
from ._resource_util import xlsx_rows

BASE = "https://statistique.quebec.ca/docs-ken/multimedia"
FILES = {"ra": "pib-regional-ensemble-ra.xlsx", "rmr": "pib-regional-ensemble-rmr.xlsx"}

# NAICS code as written in the row label → key. The ISQ publishes finance, real estate and management of companies
# as one line, so there is no separate key for each.
SECTOR_KEYS = {
    "11": "agriculture",
    "21": "mining",
    "22": "utilities",
    "23": "construction",
    "31-33": "manufacturing",
    "41": "wholesale",
    "44-45": "retail",
    "48-49": "transportation",
    "51": "information",
    "52, 53, 55": "finance_real_estate",
    "54": "professional",
    "56": "admin",
    "61": "education",
    "62": "health",
    "71": "arts",
    "72": "accommodation",
    "81": "other",
    "91": "public_admin",
}
TOTAL_CODE = "T001"
LABEL_CODE = re.compile(r"\(([^()]*)\)\s*$")


def clean_header(name: str) -> str:
    """'Saguenay--\\nLac-Saint-Jean' -> 'Saguenay–Lac-Saint-Jean'; 'Hors RMR, \\nQuébec' -> 'Hors RMR, Québec'."""
    return name.replace("\n", "").replace("--", "–").strip()


def number(cell: str | None) -> float | None:
    """Thousands of dollars -> dollars; 'X' (withheld) and empty cells are None."""
    if cell is None:
        return None
    cell = cell.strip()
    try:
        return round(float(cell) * 1000)
    except ValueError:
        return None


def parse_sheet(rows: Iterable[dict]) -> dict[str, dict[str, int | None]]:
    """One year's sheet -> {area name: {NAICS code or T001: dollars | None}} (sector lines and the total only).

    Row 0 is the title, row 1 the header ("Industrie" then one column per area, "Total" last); the data rows follow
    until the notes. Detail lines inside a sector (three-digit codes) are skipped.
    """
    rows = list(rows)
    header = rows[1]
    areas = {col: clean_header(name) for col, name in header.items() if col != "A" and name.strip()}
    out: dict[str, dict] = {name: {} for name in areas.values()}
    for row in rows[2:]:
        m = LABEL_CODE.search(row.get("A", ""))
        if not m:
            continue
        code = m.group(1)
        if code != TOTAL_CODE and code not in SECTOR_KEYS:
            continue
        for col, name in areas.items():
            out[name][code] = number(row.get(col))
    return out


class IsqGdp(Source):
    info = SourceInfo(
        id="isq_gdp",
        title="Produit intérieur brut régional par industrie au Québec (régions administratives et RMR)",
        publisher="Institut de la statistique du Québec (Statistique Québec)",
        homepage="https://statistique.quebec.ca/fr/document/produit-interieur-brut-regional-par-industrie-au-quebec",
        license="Licence Creative Commons Attribution 4.0 International (CC BY 4.0)",
        description="PIB aux prix de base, en dollars courants, par secteur du SCIAN, pour les 17 régions administratives "
        "et les sept régions métropolitaines de recensement (RMR) du Québec, de 2011 à 2024. La dernière année est une "
        "estimation. Les agglomérations de recensement (AR) n'ont pas de PIB. Donne le rendement Or des villes et "
        "des régions.",
        used_for=["Rendement Or (PIB)", "PIB par secteur d'activité"],
    )

    def fetch(self, force=False):
        for kind, name in FILES.items():
            self.download(f"{BASE}/{name}", name, force=force, expect_binary=True)

    def process(self):
        result: dict = {}
        years: list[int] = []
        flags: dict[int, str] = {}
        for kind, name in FILES.items():
            path = self.raw_dir / name
            import zipfile

            with zipfile.ZipFile(path) as z:
                sheets = re.findall(r'<sheet [^>]*name="([^"]+)"', z.read("xl/workbook.xml").decode("utf-8"))
            per_year: dict[int, dict] = {}
            for sheet in sheets:
                year, flag = int(sheet[:4]), sheet[4:]  # "2024e", "2023er", "2011r"
                per_year[year] = parse_sheet(xlsx_rows(path, sheet))
                flags[year] = flag
            years = sorted(per_year)
            areas = {a for sheet in per_year.values() for a in sheet}
            result[kind] = {
                area: {code: [per_year[y].get(area, {}).get(code) for y in years] for code in [TOTAL_CODE, *SECTOR_KEYS]}
                for area in sorted(areas)
            }
        return {
            "vintage": f"PIB régional, {years[-1]}{' (estimation)' if 'e' in flags[years[-1]] else ''}",
            "_files": list(FILES.values()),
            "years": years,
            "flags": {str(y): f for y, f in sorted(flags.items())},
            "year": years[-1],
            "sectors": SECTOR_KEYS,
            "ra": result["ra"],
            "rmr": result["rmr"],
        }
