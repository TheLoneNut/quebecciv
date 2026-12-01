"""A reader for .xlsx workbooks (zip of XML), standard library only.

Only what the pipeline needs: the cell values of the first worksheet, as rows of text (str) and numbers (float), with
None for an empty cell. Dates stay the serial numbers Excel stores; `excel_date` turns one into a `datetime.date`.
Raises ``UnsupportedXlsx`` for anything that is not an .xlsx workbook.
"""

from __future__ import annotations

import datetime
import io
import re
import zipfile
import xml.etree.ElementTree as ET

M = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


class UnsupportedXlsx(ValueError):
    pass


def _column(ref: str) -> int:
    n = 0
    for ch in re.match(r"[A-Z]+", ref).group():
        n = n * 26 + ord(ch) - 64
    return n - 1


def read_xlsx(data: bytes) -> list[list]:
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        names = set(z.namelist())
        if "xl/workbook.xml" not in names:
            raise UnsupportedXlsx("not an .xlsx workbook (no xl/workbook.xml)")
    except zipfile.BadZipFile as exc:
        raise UnsupportedXlsx("not a zip file") from exc
    strings: list[str] = []
    if "xl/sharedStrings.xml" in names:
        for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall(M + "si"):
            strings.append("".join(t.text or "" for t in si.iter(M + "t")))
    sheet = "xl/worksheets/sheet1.xml"
    if sheet not in names:
        sheet = sorted(n for n in names if n.startswith("xl/worksheets/sheet") and n.endswith(".xml"))[0]
    rows: list[list] = []
    for r in ET.fromstring(z.read(sheet)).iter(M + "row"):
        row: list = []
        for c in r.findall(M + "c"):
            col = _column(c.get("r"))
            row.extend([None] * (col + 1 - len(row)))
            t = c.get("t")
            v = c.find(M + "v")
            if t == "inlineStr":
                row[col] = "".join(x.text or "" for x in c.iter(M + "t"))
            elif v is None or v.text is None:
                continue
            elif t == "s":
                row[col] = strings[int(v.text)]
            elif t in ("str", "e"):
                row[col] = v.text
            elif t == "b":
                row[col] = float(v.text)
            else:
                row[col] = float(v.text)
        rows.append(row)
    return rows


def excel_date(serial: float) -> datetime.date:
    """The date of an Excel serial number (1900 date system; day 1 is 1900-01-01, with Excel's fake 29 Feb 1900)."""
    return datetime.date(1899, 12, 30) + datetime.timedelta(days=int(serial))
