"""Disasters: the .xlsx reader, the CDD and civil security parsers, and disasters.json's check()."""

import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from pipeline.build import disasters
from pipeline.core import xlsx
from pipeline.sources import cdd, msp_securite_civile

SHEET = """<?xml version="1.0"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>
<row r="1"><c r="A1" t="s"><v>0</v></c><c r="C1" t="s"><v>1</v></c></row>
<row r="2"><c r="A2"><v>117</v></c><c r="B2"><v>2.5</v></c><c r="C2" t="inlineStr"><is><t>x</t></is></c></row></sheetData></worksheet>"""
STRINGS = """<?xml version="1.0"?><sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><si><t>id</t></si><si><r><t>pl</t></r><r><t>ace</t></r></si></sst>"""


def workbook() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("xl/workbook.xml", "<workbook/>")
        z.writestr("xl/worksheets/sheet1.xml", SHEET)
        z.writestr("xl/sharedStrings.xml", STRINGS)
    return buf.getvalue()


class XlsxTest(unittest.TestCase):
    def test_reads_strings_numbers_and_gaps(self):
        rows = xlsx.read_xlsx(workbook())
        self.assertEqual(rows[0], ["id", None, "place"])  # a shared string made of runs, and the empty B column
        self.assertEqual(rows[1], [117.0, 2.5, "x"])

    def test_a_non_workbook_is_refused(self):
        with self.assertRaises(xlsx.UnsupportedXlsx):
            xlsx.read_xlsx(b"<html>not a workbook</html>")

    def test_excel_serial_dates(self):
        self.assertEqual(xlsx.excel_date(117).isoformat(), "1900-04-26")


class CddTest(unittest.TestCase):
    def test_geometry(self):
        self.assertEqual(cdd.parse_geometry("POINT (-73 46)"), {"point": [-73.0, 46.0]})
        poly = cdd.parse_geometry("POLYGON ((0 0, 1 0, 1 1, 0 0))")
        self.assertEqual(len(poly["rings"]), 1)
        self.assertEqual(len(poly["rings"][0]), 4)
        self.assertIsNone(cdd.parse_geometry("NULL"))

    def _rows(self, **over):
        head = [""] * 25
        for pos, start in cdd.HEADER.items():
            head[pos] = start + "..."
        a = [1.0, "c", "g", "Cat", "XX", "Inondation", 0.0, 45000.0, 45001.0, 0.0, 2.0, 5.0, "Saguenay (QC)", "", 3e8] + [None] * 8 + ["POINT (-70.58 48.38)", "QC"]
        b = list(a)
        b[0], b[24] = 2.0, "ON NB"
        c = list(a)
        c[0], c[14] = 3.0, "NULL"
        return [head, a, b, c]

    def test_keeps_quebec_events_and_unknown_costs_stay_null(self):
        ev = cdd.parse_events(self._rows())
        self.assertEqual([e["id"] for e in ev], [1, 3])  # not the Ontario/New Brunswick one
        self.assertEqual(ev[0]["cost"], 3e8)
        self.assertIsNone(ev[1]["cost"])  # "NULL" is unknown, never 0

    def test_a_moved_column_fails_loudly(self):
        rows = self._rows()
        rows[0][14] = "AUTRE"
        with self.assertRaises(ValueError):
            cdd.parse_events(rows)


class MspTest(unittest.TestCase):
    CSV = ("code_alea,alea,code_municipalite,municipalite,adresse,precision_localisation,info_compl_localisation,code_severite,"
           "severite,date_signalement,date_debut,date_debut_imprecise,commentaire_date_debut,date_fin,etat,coord_x,coord_y,dossier\n"
           '"1",Inondation,"95045",Forestville,,Imprécise,,"4",Mineure,2020-03-13,2020-03-13,Non,,2020-11-17,Terminé,-69.07,48.74,Crue 2020\n'
           '"1",Inondation,"97022",Port-Cartier,,Imprécise,,"4",Mineure,2020-03-13,,,,2020-11-17,Terminé,,,\n')

    def test_parse(self):
        rows = msp_securite_civile.parse_events(self.CSV)
        self.assertEqual(rows[0]["event"], "Crue 2020")
        self.assertEqual((rows[0]["lon"], rows[0]["lat"]), (-69.07, 48.74))
        self.assertIsNone(rows[1]["lon"])  # blank coordinates: unknown
        self.assertIsNone(rows[1]["event"])

    def test_a_renamed_column_fails_loudly(self):
        with self.assertRaises(ValueError):
            msp_securite_civile.parse_events(self.CSV.replace("coord_x", "x"))


class BuilderTest(unittest.TestCase):
    def test_hazards_fall_into_groups(self):
        self.assertEqual(disasters.hazard_type("Inondation"), "flood")
        self.assertEqual(disasters.hazard_type("Mouvement de terrain"), "ground")
        self.assertEqual(disasters.hazard_type("Quelque chose de nouveau"), "other")
        self.assertEqual(disasters.hazard_type(None), "other")

    def test_a_missing_file_is_only_a_note(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(disasters.check(Path(d))[0][0], "NOTE")

    def test_the_built_file_passes_and_a_wrong_total_fails(self):
        web = Path(__file__).resolve().parent.parent / "web" / "data"
        if not (web / "disasters.json").exists():
            self.skipTest("disasters.json not built")
        self.assertTrue(all(level in ("PASS", "NOTE") for level, _ in disasters.check(web)))
        d = json.loads((web / "disasters.json").read_text(encoding="utf-8"))
        d["costly"]["national"]["events"] += 1
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / "disasters.json").write_text(json.dumps(d), encoding="utf-8")
            self.assertEqual(disasters.check(Path(t))[0][0], "FAIL")


if __name__ == "__main__":
    unittest.main()
