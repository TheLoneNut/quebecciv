"""Hydro-Québec's generating stations: installed capacity of every hydroelectric station.

The publisher lists its hydroelectric stations on one web page (name, watershed, river, type, installed capacity in MW,
number of units, head in metres, commissioning years). There is no file and no coordinates: the table is read from the
page's HTML, and the stations are placed with the dam repertoire (`cehq_dams`) in the resources builder.

Hydro-Québec publishes this page without an open licence ("© Hydro-Québec, all rights reserved"). The figures are
facts, used here with attribution; they are not republished as a file.
"""

from __future__ import annotations

import re
from html.parser import HTMLParser

from ..core.source import Source, SourceInfo

URL = "https://www.hydroquebec.com/generation/generating-stations.html"
FILE = "centrales_hydroelectriques.html"
MIN_STATIONS = 40  # the page lists about 60; far fewer means the layout changed

TYPES = {"run-of-river": "fil", "reservoir": "reservoir"}  # the page's wording → our id (fil de l'eau / à réservoir)


class _Tables(HTMLParser):
    """Collects every <table> as a list of rows of cell texts. Superscripts (footnote marks) are dropped."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables: list[list[list[str]]] = []
        self._row: list[str] | None = None
        self._cell: list[str] | None = None
        self._sup = 0
        self.text: list[str] = []  # all visible text, for the "last update" line

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.tables.append([])
        elif tag == "tr" and self.tables:
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._cell = []
        elif tag == "sup":
            self._sup += 1
        elif tag == "br" and self._cell is not None:
            self._cell.append(" ")

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self._cell is not None and self._row is not None:
            self._row.append(_clean("".join(self._cell)))
            self._cell = None
        elif tag == "tr" and self._row is not None and self.tables:
            if self._row:
                self.tables[-1].append(self._row)
            self._row = None
        elif tag == "sup" and self._sup:
            self._sup -= 1

    def handle_data(self, data):
        if self._sup:
            return
        self.text.append(data)
        if self._cell is not None:
            self._cell.append(data)


def _clean(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("\xa0", " ").replace("\u2011", "-")).strip()


def _number(s: str) -> float | None:
    """'1,864' → 1864; '88,54' (decimal comma) → 88.54; '8.7 to 16.1' → 16.1 (the largest, as the page's note says)."""
    vals = []
    for part in re.findall(r"\d[\d,.]*", s):
        if re.fullmatch(r"\d{1,3}(,\d{3})+(\.\d+)?", part):
            part = part.replace(",", "")  # thousands separator
        else:
            part = part.replace(",", ".")
        try:
            vals.append(float(part))
        except ValueError:
            pass
    return max(vals) if vals else None


def _years(s: str) -> tuple[int | None, int | None]:
    ys = [int(y) for y in re.findall(r"\b(1[89]\d\d|20\d\d)\b", s)]
    return (ys[0], ys[-1]) if ys else (None, None)


def parse_stations(html: str) -> tuple[list[dict], str | None]:
    """(stations, update date as YYYY-MM-DD or None) from the page's HTML."""
    p = _Tables()
    p.feed(html)
    table = next((t for t in p.tables if t and any("Watershed" in c for c in t[0])), None)
    if table is None:
        raise ValueError("no hydroelectric stations table on the Hydro-Québec page: did its layout change?")
    stations = []
    for row in table[1:]:
        if len(row) < 8:
            continue
        name, watershed, river, kind, cap, units, head, when = row[:8]
        mw = _number(cap)
        if not name or mw is None:
            continue
        first, last = _years(when)
        stations.append({
            "name": name, "watershed": watershed or None, "river": river or None, "kind": TYPES.get(kind.lower()),
            "mw": mw, "units": int(_number(units)) if _number(units) is not None else None,
            "head_m": _number(head), "first_year": first, "last_year": last,
        })
    text = _clean(" ".join(p.text))
    m = re.search(r"Last update:\s*([A-Za-z]+)\s+(\d+)\s*(?:st|nd|rd|th)?\s*,?\s*(\d{4})", text)
    months = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
              "november", "december"]
    updated = None
    if m and m.group(1).lower() in months:
        updated = f"{m.group(3)}-{months.index(m.group(1).lower()) + 1:02d}-{int(m.group(2)):02d}"
    return stations, updated


class HydroQuebecStations(Source):
    info = SourceInfo(
        id="hydroquebec_stations",
        title="Centrales hydroélectriques d'Hydro-Québec",
        publisher="Hydro-Québec Production",
        homepage=URL,
        license="Page publique d'Hydro-Québec (© Hydro-Québec, tous droits réservés; aucune licence ouverte; "
        "chiffres cités avec attribution)",
        description="Puissance installée (MW), type (au fil de l'eau ou à réservoir), cours d'eau, nombre de groupes, "
        "hauteur de chute et années de mise en service de chaque centrale hydroélectrique d'Hydro-Québec.",
        used_for=["Ressources : centrales hydroélectriques"],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force)

    def process(self):
        html = (self.raw_dir / FILE).read_bytes().decode("utf-8", "replace")
        stations, updated = parse_stations(html)
        if len(stations) < MIN_STATIONS:
            raise ValueError(f"only {len(stations)} stations found on the Hydro-Québec page (expected about 60)")
        print(f"    {len(stations)} centrales, {sum(s['mw'] for s in stations):,.0f} MW"
              + (f", mise à jour du {updated}" if updated else ""))
        return {"vintage": f"Hydro-Québec, état au {updated}" if updated else "Hydro-Québec", "updated": updated,
                "_files": [FILE], "stations": stations}
