"""Builder helpers for the City view, Explorer and Advisors: footprints, ranks, peers, pop series,
resource summaries and state land shares / energy (pure functions on tiny inputs)."""

import unittest

from pipeline.build import cities, counties, resources, states


class FootprintTest(unittest.TestCase):
    def test_majority_of_samples(self):
        world = {
            "owner": [0, 0, 0, -1],
            "counties": ["0101", "0103", "01005"],
            # cell 0: 4 of 7 in CBSA A → A; cell 1: 3 A + 3 B + 1 none → nobody; cell 2: all B; cell 3: water
            "county_samples": [[0, 0, 1, 1, -1, 0, 0], [0, 0, 0, 2, 2, 2, -1], [2] * 7, []],
        }
        members = {"A": ["0101", "0103"], "B": ["01005"]}
        # samples in 0101 or 0103 count for A: cell 0 has 6, cell 1 has 3
        self.assertEqual(cities.footprints(world, members), {"A": {0}, "B": {2}})

    def test_water_cell_never_in_footprint(self):
        world = {"owner": [-1], "counties": ["0101"], "county_samples": [[0] * 7]}
        self.assertEqual(cities.footprints(world, {"A": ["0101"]}), {})


class RanksTest(unittest.TestCase):
    def city(self, id, pop, gdp, growth, food):
        return {"id": id, "population": pop, "gdp": gdp, "growth": growth,
                "yields": {"food": food, "production": 1, "gold": gdp, "science": None, "culture": 1}}

    def test_ranks_and_peers(self):
        cs = [self.city("A", 1000, 100.0, 0.01, 5), self.city("B", 500, 100.0, None, 9),
              self.city("C", 450, None, 0.05, 1), self.city("D", 100, 1.0, 0.02, 1)]
        cities.add_ranks(cs)
        r = {c["id"]: c["ranks"] for c in cs}
        self.assertEqual([r[i]["population"] for i in "ABCD"], [1, 2, 3, 4])
        self.assertEqual([r[i]["gdp_per_capita"] for i in "ABCD"], [2, 1, None, 3])
        self.assertEqual([r[i]["growth"] for i in "ABCD"], [3, None, 1, 2])
        self.assertEqual([r[i]["food"] for i in "ABCD"], [2, 1, 3, 4])  # tie C/D keeps population order
        self.assertIsNone(r["A"]["science"])
        self.assertEqual(set(r["A"]), set(cities.RANK_KEYS))
        self.assertEqual(cs[1]["peers"][:2], ["C", "A"])  # by ratio: 450/500 is closer than 1000/500
        self.assertTrue(all(c["id"] not in c["peers"] and len(c["peers"]) == 3 for c in cs))


class PopSeriesTest(unittest.TestCase):
    pep = {"years": [2020, 2021, 2022], "cbsa": {"A": {"pop": [10.0, None, 12.4], "counties": ["0101", "0103"]}}}

    def test_series(self):
        self.assertEqual(cities.pop_series(self.pep, "A", ["0103", "0101"]), {"2020": 10, "2021": None, "2022": 12})

    def test_missing_or_different_counties(self):
        self.assertIsNone(cities.pop_series(self.pep, "B", None))
        self.assertIsNone(cities.pop_series(self.pep, "A", ["0101"]))
        self.assertIsNone(cities.pop_series(None, "A", None))


class ResourceSummaryTest(unittest.TestCase):
    def test_summary(self):
        types = [{"id": "wind", "unit": "MW"}, {"id": "nickel", "unit": "mines"}, {"id": "gold", "unit": "mines"}]
        items = [{"type": "wind", "value": 500, "state": "01"}, {"type": "wind", "value": 700.4, "state": "01"},
                 {"type": "wind", "value": 600, "state": "03"}, {"type": "nickel", "value": None, "state": "10"},
                 {"type": "nickel", "value": None, "state": "10"}]
        s = resources.summarize(items, types)
        self.assertEqual(s["national"]["wind"], {"count": 3, "value": 1800, "unit": "MW"})
        self.assertEqual(s["national"]["nickel"], {"count": 2, "value": None, "unit": "mines"})  # unknown size: counted, not summed
        self.assertEqual(s["national"]["gold"], {"count": 0, "value": None, "unit": "mines"})
        self.assertEqual(list(s["states"]), ["01", "03", "10"])
        self.assertEqual(s["states"]["01"]["wind"]["value"], 1200)
        self.assertNotIn("gold", s["states"]["10"])
        self.assertTrue(s["note"])

    def test_mine_types_and_french_commodities(self):
        self.assertEqual(resources.mine_type("High-purity iron ore"), "iron")
        self.assertEqual(resources.mine_type("Titanium, iron, scandium (ilmenite)"), "titanium")
        self.assertEqual(resources.mine_type("Gold, copper"), "gold")
        self.assertIsNone(resources.mine_type("Potash"))
        self.assertEqual(resources.commodities_fr("Titanium, iron, scandium (ilmenite)"), "titane, fer, scandium (ilménite)")

    def test_wind_threshold_and_null_size_for_mines(self):
        class Loc:
            def place(self, lon, lat, rings=1):
                return {"x": 1.0, "y": 1.0, "cell": 0, "county": None, "cbsa": None, "state": "01"}

        farms = resources.wind_farms(Loc(), [
            {"name": "Grand", "mw": 150.0, "lon": -70, "lat": 48, "kw": 2000.0, "listed_turbines": 75, "commissioning": "2013"},
            {"name": "Petit", "mw": 40.0, "lon": -70, "lat": 48, "kw": 2000.0, "listed_turbines": 20, "commissioning": "2013"},
            {"name": "Inconnu", "mw": None, "lon": -70, "lat": 48, "kw": None, "listed_turbines": 3, "commissioning": None},
        ])
        self.assertEqual([f["name"] for f in farms], ["Grand"])
        self.assertEqual(farms[0]["value"], 150.0)
        m, skipped = resources.mines(Loc(), [
            {"name": "M1", "operator": "Op", "commodities": "Nickel, copper", "lon": -70, "lat": 60},
            {"name": "M2", "operator": "Op", "commodities": "Potash", "lon": -70, "lat": 60}])
        self.assertEqual([x["type"] for x in m], ["nickel"])
        self.assertIsNone(m[0]["value"])
        self.assertEqual(skipped, ["M2"])


class StateLandTest(unittest.TestCase):
    def test_land_shares(self):
        keys = states.PCT_KEYS
        world = {"owner": [0, 0, 0, 1], "cover": [1, 7, 0, 1],
                 "pct": {k: ([100, 50, 0, 10] if k == "forest" else [0, 50, 0, 0] if k == "crop" else [0] * 4) for k in keys}}
        land = states.land_shares(world, 0)  # cell 2 has no land-cover samples: left out
        self.assertEqual(land["forest"], 0.75)
        self.assertEqual(land["crop"], 0.25)
        self.assertIsNone(states.land_shares(world, 5))


class CountyFieldsTest(unittest.TestCase):
    def test_fields_cover_requested_metrics(self):
        keys = [f["key"] for f in counties.fields()]
        for k in ("geoid", "name", "state", "population", "land_km2", "density", "growth", "employed", "unemployment",
                  "median_age", "income", "lowincome", "bachelors", "immigrants", "french", "homeownership", "forest", "crop", "pasture", "developed", "cbsa", "cell"):
            self.assertIn(k, keys)
        self.assertEqual(len(keys), len(set(keys)))
        # Only the land shares, the city column (it counts hexes) and the map-hex column are about hexes.
        self.assertTrue(all("hexagone" not in f["description"].lower() or f["key"] in counties.LAND or f["key"] in ("cell", "cbsa")
                            for f in counties.fields()))


if __name__ == "__main__":
    unittest.main()
