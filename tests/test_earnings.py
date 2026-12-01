"""Earnings from the CRA tax statistics: the table-4 parser, the per-city figures and cities.json's check()."""

import json
import tempfile
import unittest
from pathlib import Path

from pipeline.build import cities
from pipeline.sources import cra_sipr

HEADER = (
    '"Prov/Terr","CMA-CA/RMR-AR","Classification","Description","Total number of returns / Nombre total des déclarations",'
    '"Total income in dollars / Revenu total, dollars","Employment Income (#)/Revenu d\'emploi (#)",'
    '"Employment Income ($)/Revenu d\'emploi ($)","Pension Income (#)/Revenu de pension (#)",'
    '"Pension Income ($)/Revenu de pension ($)","Investment Income (#)/Revenu de placements ($)",'
    '"Investment Income ($)/Revenu de placements ($)","Self-Employment Income (#)/Revenu d\'un travail indépendant (#)",'
    '"Self-Employment Income ($)/Revenu d\'un travail indépendant ($)",'
    '"Social Benefit Payments(#)/Paiments de prestations sociales(#)","Social Benefit Payments($)/Paiments de prestations sociales($)",'
    '"Other Income (#)/Autres revenus (#)","Other Income ($)/Autres revenus ($)"'
)
CSV = f"""'

{HEADER}
10,001,"CMA/RMR","St. John's",178810,11614108000,100,5000,100,2000,100,1000,10,500,100,800,100,300
24,421,"CMA/RMR","Québec",716590,46803436000,497160,30170400000,256630,8585988000,354260,3573557000,59570,1408042000,160810,1333815000,143150,1141841000
24,,"TOTAL","TOTAL FOR ALL CMA/TOTAL POUR TOUTES LES RMR",5090610,1,1,1,1,1,1,1,1,1,1,1,1,1
24,330,"CA/AR","Campbellton (Quebec part)",2330,100000000,1380,31000000,,,-,,,,,,,
24,,"TOTAL","PROVINCE GRAND TOTAL/TOTAL GENERAL DE LA PROVINCE",7115700,500000000000,4819480,277238000000,1,1,1,1,1,1,1,1,1,1
35,505,"CMA/RMR","Ottawa - Gatineau (Ontario part / partie de l'Ontario)",957150,1,1,1,1,1,1,1,1,1,1,1,1,1
"""


class ParseTest(unittest.TestCase):
    def setUp(self):
        self.areas, self.province = cra_sipr.parse_table4(CSV)

    def test_keeps_quebec_areas_by_five_digit_id(self):
        self.assertEqual(sorted(self.areas), ["24330", "24421"])  # not Newfoundland, not Ontario, not the TOTAL rows
        q = self.areas["24421"]
        self.assertEqual((q["name"], q["returns"], q["total"]), ("Québec", 716590, 46803436000))
        self.assertEqual(q["employment"], [497160, 30170400000])
        self.assertEqual(q["benefits"], [160810, 1333815000])

    def test_the_province_grand_total_is_kept_apart(self):
        self.assertEqual(self.province["returns"], 7115700)
        self.assertEqual(self.province["employment"], [4819480, 277238000000])

    def test_a_withheld_cell_is_unknown_not_zero(self):
        c = self.areas["24330"]
        self.assertEqual(c["pension"], [None, None])  # blank
        self.assertEqual(c["investment"][0], None)  # a dash
        self.assertEqual(c["employment"], [1380, 31000000])

    def test_a_changed_layout_is_an_error(self):
        with self.assertRaises(ValueError):
            cra_sipr.parse_table4("<html>a bot page, not the file</html>")
        with self.assertRaises(ValueError):
            cra_sipr.parse_table4(CSV.replace("Pension Income ($)", "Pension Revenue ($)"))
        with self.assertRaises(ValueError):  # two source columns swapped
            cra_sipr.parse_table4(CSV.replace("Employment Income (#)", "Employment Income ($)", 1))

    def test_the_download_sends_a_browser_style_accept_header(self):
        # The CRA server stalls on requests without one (see the module docstring).
        self.assertTrue(cra_sipr.HEADERS["Accept"].startswith("text/html"))


class EarningsTest(unittest.TestCase):
    def rec(self, **kw):
        base = {"returns": 1000, "total": 60_000_000, "employment": [700, 42_000_000], "pension": [300, 9_000_000],
                "investment": [200, 3_000_000], "self_employment": [50, 1_500_000], "benefits": [300, 3_000_000],
                "other": [100, 600_000]}
        return {**base, **kw}

    def test_averages_and_mix(self):
        e = cities.earnings(self.rec(), 2024)
        self.assertEqual((e["year"], e["returns"], e["earners"]), (2024, 1000, 700))
        self.assertEqual(e["average_employment"], 60000)  # 42 M ÷ 700 earners
        self.assertEqual(e["average_total"], 60000)  # 60 M ÷ 1,000 returns
        self.assertEqual(e["mix"]["employment"], 0.7)
        self.assertEqual(e["mix"]["self_employment"], 0.025)
        self.assertEqual(set(e["mix"]), set(cities.EARNINGS_SOURCES))

    def test_no_record_means_no_earnings(self):
        self.assertIsNone(cities.earnings(None, 2024))
        self.assertIsNone(cities.earnings(self.rec(returns=0), 2024))

    def test_what_is_withheld_stays_null_never_zero(self):
        e = cities.earnings(self.rec(employment=[None, None], pension=[None, None]), 2024)
        self.assertIsNone(e["average_employment"])
        self.assertIsNone(e["mix"]["employment"])
        self.assertIsNone(e["mix"]["pension"])
        self.assertEqual(e["average_total"], 60000)  # the other figures are still there
        self.assertIsNone(cities.earnings(self.rec(employment=[0, 0]), 2024)["average_employment"])  # no earners: no mean
        self.assertIsNone(cities.earnings(self.rec(total=None), 2024)["average_total"])


class CheckTest(unittest.TestCase):
    GOOD = {"year": 2024, "returns": 1000, "earners": 700, "average_employment": 60000, "average_total": 60000,
            "mix": {"employment": 0.64, "pension": 0.18, "investment": 0.06, "self_employment": 0.03, "benefits": 0.06,
                    "other": 0.03}}

    def run_check(self, city_list=None, nation=None, write_nation=True):
        with tempfile.TemporaryDirectory() as d:
            if city_list is not None:
                Path(d, "cities.json").write_text(json.dumps(city_list), encoding="utf-8")
            if write_nation:
                Path(d, "nation.json").write_text(json.dumps({"nation": {"earnings": nation}}), encoding="utf-8")
            return cities.check(d)

    def levels(self, out):
        return [lv for lv, _ in out]

    def city(self, id="24462", **earn):
        return {"id": id, "name": id, "earnings": {**self.GOOD, **earn}}

    def test_missing_output_or_an_older_file_is_a_note(self):
        self.assertEqual(self.levels(self.run_check(None, write_nation=False)), ["NOTE"])
        self.assertEqual(self.levels(self.run_check([{"id": "1", "name": "x"}], write_nation=False)), ["NOTE"])

    def test_valid_file_passes(self):
        out = self.run_check([self.city("24462"), self.city("24421", average_employment=55000)], dict(self.GOOD))
        self.assertEqual(self.levels(out), ["PASS"])
        self.assertIn("2 villes", out[0][1])
        self.assertIn("55 000 $ à 60 000 $", out[0][1])

    def test_violations_fail(self):
        bad = [
            self.city(average_employment=0),  # a zero standing in for an unknown
            self.city(returns=-5),
            self.city(earners=5000),  # more earners than returns
            self.city(mix={"employment": 1.4}),  # wrong keys and out of range
        ]
        for c in bad:
            with self.subTest(c=c["earnings"]):
                self.assertIn("FAIL", self.levels(self.run_check([c], dict(self.GOOD))))

    def test_a_city_without_data_or_an_odd_value_is_a_warning_not_a_failure(self):
        out = self.run_check([self.city("24462"), {"id": "24999", "name": "Nowhere", "earnings": None},
                              self.city("24421", average_employment=900_000)], dict(self.GOOD))
        self.assertNotIn("FAIL", self.levels(out))
        text = " | ".join(m for _, m in out)
        self.assertIn("24999 Nowhere : aucune donnée", text)
        self.assertIn("hors de la plage plausible", text)

    def test_the_mix_should_add_up(self):
        mix = {**self.GOOD["mix"], "employment": 0.2}
        out = self.run_check([self.city(mix=mix)], dict(self.GOOD))
        self.assertIn("WARN", self.levels(out))
        self.assertNotIn("FAIL", self.levels(out))


if __name__ == "__main__":
    unittest.main()
