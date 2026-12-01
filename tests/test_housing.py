"""Home value and household income: the MAMH financial profile parser, the MRC rollup of a city, and the income cell."""

import json
import unittest
from collections import Counter
from pathlib import Path

from pipeline.build import cities
from pipeline.sources import mamh_profil_financier as mamh
from pipeline.sources import statcan_citizens as sc

MUNICIPAL = (
    "an_edition,an_donnee,cod_geo,nom_organisme,desi_org,cod_mrc,nom_mrc,cod_cm,nom_cm,cod_ra,nom_ra,type_org,population,cod_cp,desc_cp,FIALX02009\n"
    "2024,2025,66023,Montréal,V,,,CM663,CMM,6,Montréal,Municipalité locale,1000,CP5,x,600000\n"
    "2024,2025,66058,Westmount,V,,,CM663,CMM,6,Montréal,Municipalité locale,3000,CP5,x,1000000\n"
    "2024,2025,66099,Sans valeur,V,,,CM663,CMM,6,Montréal,Municipalité locale,500,CP5,x,\n"
    "2024,2025,02005,Percé,V,AR020,Le Rocher-Percé,,,11,Gaspésie,Municipalité locale,3000,CP2,x,180000\n"
)
MRC = "an_edition,an_donnee,cod_mrc,nom_mrc,FIALC02009\n2024,2025,AR020,Le Rocher-Percé,189930\n2024,2025,AR030,Autre,\n"


class MamhTest(unittest.TestCase):
    def test_mrc_codes_become_division_ids(self):
        self.assertEqual(mamh.parse_mrc(MRC), {"2402": 189930.0, "2403": None})  # a blank value stays unknown

    def test_a_territory_without_an_mrc_is_rebuilt_from_its_municipalities_by_population(self):
        div = mamh.divisions(mamh.parse_municipal(MUNICIPAL), mamh.parse_mrc(MRC))
        self.assertEqual(div["2466"], {"home_value": 900000, "from": "municipalities"})  # (600k·1000 + 1M·3000) ÷ 4000; the blank is ignored
        self.assertEqual(div["2402"], {"home_value": 189930, "from": "mrc"})  # the ministry's own figure wins over Percé's
        self.assertIsNone(div["2403"]["home_value"])

    def test_a_renamed_column_fails_loudly(self):
        with self.assertRaises(ValueError):
            mamh.parse_mrc(MRC.replace("FIALC02009", "AUTRE"))


class RollupTest(unittest.TestCase):
    def test_mrc_are_weighted_by_their_population_inside_the_footprint(self):
        geoids = ["2401", "2402"]
        fp = Counter({0: 10, 1: 5})  # 10 of 20 hexes of MRC 0, 5 of 5 of MRC 1
        got = cities.footprint_mean(fp, geoids, Counter({0: 20, 1: 5}), {"2401": 2000, "2402": 500},
                                    {"2401": 300000, "2402": 600000})
        self.assertEqual(got, 400000)  # weights 1000 and 500: (300k·1000 + 600k·500) ÷ 1500

    def test_a_missing_value_is_skipped_and_none_is_returned_without_any(self):
        geoids = ["2401", "2402"]
        self.assertEqual(cities.footprint_mean(Counter({0: 1, 1: 1}), geoids, Counter({0: 1, 1: 1}), {"2401": 10, "2402": 10},
                                               {"2401": 100, "2402": None}), 100)
        self.assertIsNone(cities.footprint_mean(Counter({1: 1}), geoids, Counter({1: 1}), {"2402": 10}, {"2402": None}))


class IncomeTest(unittest.TestCase):
    def test_the_median_household_income_is_read_and_a_suppressed_one_is_null(self):
        self.assertEqual(sc.record({"income": {"median": {"value": 76000.0}}})["income"], {"median": 76000})
        self.assertEqual(sc.record({"income": {"median": {"value": None}}})["income"], {"median": None})
        self.assertEqual(sc.record({})["income"], {"median": None})


class BuiltDataTest(unittest.TestCase):
    web = Path(__file__).resolve().parent.parent / "web" / "data"

    def test_cities_and_counties_carry_the_values(self):
        if not (self.web / "counties.json").exists():
            self.skipTest("not built")
        c = json.loads((self.web / "counties.json").read_text(encoding="utf-8"))
        i = c["columns"].index("home_value")
        self.assertTrue(all(r[i] and r[i] > 0 for r in c["rows"]))
        for city in json.loads((self.web / "cities.json").read_text(encoding="utf-8")):
            self.assertGreater(city["home_value"], 0)
            self.assertGreater(city["median_income"], 0)
            if city["median_rent"] is not None:
                self.assertEqual(city["rent_burden"], round(city["median_rent"] * 12 / city["median_income"], 4))
        rents = [c["median_rent"] for c in json.loads((self.web / "cities.json").read_text(encoding="utf-8"))]
        self.assertGreaterEqual(sum(r is not None for r in rents), 25)  # the three cities that straddle a border have none


if __name__ == "__main__":
    unittest.main()
