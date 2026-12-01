"""Canada Revenue Agency, individual tax statistics by geographic area (SIPR / ITSA): income by source per city.

Table 4 of the yearly edition gives, for every census metropolitan area and agglomeration (RMR/AR) and for each
province, the number of tax returns and their total dollars: total income and each source of income (employment,
pension, investment, self-employment, social benefits, other). The tax filers are counted where they live. Counts are
rounded to 10 and dollars to 1,000; the CRA suppresses small cells (none in Quebec's rows in the 2024 edition).

The file is a CSV in Windows-1252 with a bilingual header. The server only answers requests that look like a browser's:
without a browser-style `Accept` header the connection stalls until it times out, so the download sends one.

Next year's edition has another URL (edition and tax year are in it): change YEAR and URL when it is published.
"""

from __future__ import annotations

import csv
import io
import re

from ..core.source import Source, SourceInfo

YEAR = 2024
EDITION = 2026
URL = f"https://www.canada.ca/content/dam/cra-arc/prog-policy/stats/itsa-stats/{YEAR}-tax-year/tbl4all{YEAR}.csv"
FILE = f"tbl4all{YEAR}.csv"
PAGE = ("https://www.canada.ca/fr/agence-revenu/programmes/a-propos-agence-revenu-canada-arc/statistiques-revenu-"
        "statistiques-tps-tvh/statistiques-impot-particuliers-region-sipr/statistiques-impot-particuliers-region-sipr-"
        f"edition-{EDITION}-annee-imposition-{YEAR}.html")
HEADERS = {"Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8", "Accept-Language": "fr-CA,fr;q=0.9,en;q=0.8"}

QUEBEC = "24"
# Our key → the English label that starts the CSV column's header. Columns come in (count, dollars) pairs from the 7th.
SOURCES = [("employment", "Employment Income"), ("pension", "Pension Income"), ("investment", "Investment Income"),
           ("self_employment", "Self-Employment Income"), ("benefits", "Social Benefit Payments"), ("other", "Other Income")]


def _int(s: str) -> int | None:
    s = (s or "").strip()
    return int(s) if re.fullmatch(r"\d+", s) else None  # blank, "-" or a suppression mark: unknown, never 0


def _english(label: str) -> str:
    return label.split("/")[0].strip()


def parse_table4(text: str) -> tuple[dict[str, dict], dict | None]:
    """(areas, province): Quebec's CMA/CA rows by 5-digit id, and Quebec's grand total, each
    {"name", "returns", "total", <source>: [returns with it, dollars]}."""
    start = text.find('"Prov/Terr"')
    if start < 0:
        raise ValueError("table 4 has no 'Prov/Terr' header row: did the CRA change the layout?")
    rows = list(csv.reader(io.StringIO(text[start:])))
    header = rows[0]
    if len(header) < 6 + 2 * len(SOURCES) or not _english(header[4]).startswith("Total number of returns") \
            or not _english(header[5]).startswith("Total income"):
        raise ValueError(f"unexpected table 4 header: {header[:6]}")
    for k, (_, label) in enumerate(SOURCES):
        for col, mark in ((6 + 2 * k, "(#)"), (7 + 2 * k, "($)")):
            h = _english(header[col])
            if not (h.startswith(label) and h.endswith(mark)):
                raise ValueError(f"table 4 column {col} is {h!r}, expected {label} {mark}: did the CRA change the layout?")

    def record(r):
        out = {"name": r[3].strip(), "returns": _int(r[4]), "total": _int(r[5])}
        for k, (key, _) in enumerate(SOURCES):
            out[key] = [_int(r[6 + 2 * k]), _int(r[7 + 2 * k])]
        return out

    areas, province = {}, None
    for r in rows[1:]:
        if len(r) < 6 + 2 * len(SOURCES) or r[0].strip() != QUEBEC:
            continue
        if r[1].strip() and r[2].strip() in ("CMA/RMR", "CA/AR"):
            areas[QUEBEC + r[1].strip()] = record(r)
        elif r[3].strip().upper().startswith("PROVINCE GRAND TOTAL"):
            province = record(r)
    return areas, province


class CraSipr(Source):
    info = SourceInfo(
        id="cra_sipr",
        title="Statistiques sur l'impôt des particuliers par région (SIPR), année d'imposition 2024",
        publisher="Agence du revenu du Canada",
        homepage=PAGE,
        license="Licence du gouvernement ouvert – Canada",
        description="Déclarations de revenus des particuliers selon le lieu de résidence (RMR et AR) : nombre de "
        "déclarations et montants du revenu total, du revenu d'emploi, de pensions, de placements, d'un travail "
        "indépendant, des prestations sociales et des autres revenus. Les nombres sont arrondis à la dizaine et les "
        "montants au millier; ce sont des moyennes de déclarants, non des revenus médians de ménages.",
        used_for=["Villes : revenu d'emploi moyen et composition du revenu"],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force, headers=HEADERS, expect_binary=True)

    def process(self):
        text = (self.raw_dir / FILE).read_bytes().decode("cp1252")
        areas, province = parse_table4(text)
        if not areas or province is None:
            raise ValueError("no Quebec rows in the CRA table 4")
        print(f"    {len(areas)} RMR/AR du Québec, {province['returns']:,} déclarations pour l'ensemble de la province")
        return {"vintage": f"ARC, année d'imposition {YEAR} (édition {EDITION})", "year": YEAR, "_files": [FILE],
                "areas": areas, "province": province}
