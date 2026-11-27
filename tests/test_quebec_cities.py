"""Quebec cities: where a city is placed, and how the census record becomes yields."""

import unittest

from pipeline.build import cities
from pipeline.build.yields import GDP_INDUSTRIES, YIELDS, economy
from pipeline.sources import isq_gdp


def square(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


class PlacementTest(unittest.TestCase):
    def test_centroid_of_a_square(self):
        self.assertEqual(cities.ring_centroid(square(0, 0, 4, 2)), (2.0, 1.0))

    def test_largest_population_centre_inside_the_area_sets_the_point(self):
        cma = {"rings": [square(0, 0, 10, 10)]}
        centres = [
            {"name": "small", "land_km2": 5, "rings": [square(1, 1, 2, 2)]},
            {"name": "big", "land_km2": 50, "rings": [square(6, 6, 8, 8)]},
            {"name": "outside", "land_km2": 500, "rings": [square(20, 20, 30, 30)]},
        ]
        self.assertEqual(cities.city_point(cma, centres), (7.0, 7.0, "centre"))

    def test_falls_back_to_the_outline_centroid(self):
        cma = {"rings": [square(0, 0, 10, 10)]}
        far = [{"name": "far", "land_km2": 9, "rings": [square(50, 50, 51, 51)]}]
        self.assertEqual(cities.city_point(cma, far), (5.0, 5.0, "contour"))


class EconomyTest(unittest.TestCase):
    REC = {
        "population": 1000,
        "employed": 450,
        "unemployed": 50,
        "sectors": {"11": 10, "21": 5, "23": 40, "31-33": 100, "54": 30, "51": 20, "71": None},
    }

    def test_yields_sum_their_sectors(self):
        y = economy(self.REC, {"total": 3_000_000_000, "year": 2022})["yields"]
        self.assertEqual((y["food"], y["production"], y["science"], y["gold"]), (10, 145, 50, 3_000_000_000))

    def test_an_unpublished_sector_makes_the_yield_null_not_zero(self):
        self.assertIsNone(economy(self.REC)["yields"]["culture"])

    def test_no_gdp_means_no_gold(self):
        self.assertIsNone(economy(self.REC)["yields"]["gold"])

    def test_unemployment_is_a_share_of_the_labour_force(self):
        self.assertEqual(economy(self.REC)["unemployment"], 0.1)

    def test_fields_without_a_quebec_source_are_null(self):
        e = economy(self.REC)
        for key in ("median_income", "median_rent", "home_value", "rent_burden", "gdp_by_industry"):
            self.assertIsNone(e[key], key)

    def test_every_yield_is_defined_in_french(self):
        self.assertEqual([y["key"] for y in YIELDS], ["food", "production", "gold", "science", "culture"])
        self.assertEqual([y["label"] for y in YIELDS], ["Nourriture", "Production", "Or", "Science", "Culture"])


class IsqGdpTest(unittest.TestCase):
    ROWS = [
        {"A": "Produit intérieur brut aux prix de base par industrie, en milliers de dollars"},
        {"A": "Industrie", "B": "Saguenay--\nLac-Saint-Jean", "C": "Hors RMR, \nQuébec", "D": "Total"},
        {"A": "Agriculture, foresterie, pêche et chasse (11)", "B": "100.5", "C": "X", "D": "300"},
        {"A": "Cultures agricoles et élevage (111, 112)", "B": "60", "C": "X", "D": "200"},  # detail line: skipped
        {"A": "Finance et assurances, services immobiliers et gestion de sociétés (52, 53, 55)", "B": "7", "C": "8", "D": "15"},
        {"A": "Ensemble des industries (T001)", "B": "1000", "C": "2000", "D": "3000"},
        {"A": "Notes"},
    ]

    def test_header_names_are_cleaned(self):
        self.assertEqual(set(isq_gdp.parse_sheet(self.ROWS)), {"Saguenay–Lac-Saint-Jean", "Hors RMR, Québec", "Total"})

    def test_values_are_dollars_and_withheld_cells_are_null(self):
        out = isq_gdp.parse_sheet(self.ROWS)
        self.assertEqual(out["Saguenay–Lac-Saint-Jean"]["11"], 100500)  # thousands of dollars -> dollars
        self.assertIsNone(out["Hors RMR, Québec"]["11"])  # "X"
        self.assertEqual(out["Total"]["T001"], 3_000_000)

    def test_only_sector_lines_and_the_total_are_kept(self):
        self.assertEqual(set(isq_gdp.parse_sheet(self.ROWS)["Total"]), {"11", "52, 53, 55", "T001"})

    def test_every_sector_has_a_french_label(self):
        self.assertEqual(set(isq_gdp.SECTOR_KEYS.values()), set(GDP_INDUSTRIES))

    def test_gdp_profile_reports_what_is_withheld(self):
        rec = {"T001": [None, 2000], **{code: [None, 100] for code in isq_gdp.SECTOR_KEYS}}
        rec["21"] = [None, None]
        g = cities.gdp_profile(rec, [2023, 2024], isq_gdp.SECTOR_KEYS, 2024)
        self.assertEqual(g["total"], 2000)
        self.assertIsNone(g["by_industry"]["mining"])
        self.assertEqual(g["undisclosed"], 2000 - 17 * 100)  # 17 published sectors, mining withheld

    def test_no_record_means_no_gdp(self):
        g = cities.gdp_profile(None, [2024], isq_gdp.SECTOR_KEYS, 2024)
        self.assertEqual((g["total"], g["by_industry"], g["undisclosed"]), (None, None, None))

if __name__ == "__main__":
    unittest.main()
