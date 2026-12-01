"""Hydroelectric stations: Hydro-Québec's station table, the CEHQ dam repertoire and how the resources builder joins them."""

import unittest

from pipeline.build import resources
from pipeline.sources import cehq_dams, hydroquebec_stations

PAGE = """
<html><body><p>Last update: January 1 st , 2026.</p>
<table><tr><th>Name</th><th>Watersheds</th><th>River or other watercourse</th><th>Type</th>
<th>Installed capacity <sup>1</sup>&nbsp;(MW)</th><th>Number of units</th><th>Head <sup>2</sup>&nbsp;(m)</th>
<th>Commissioning date <sup>3</sup></th></tr>
<tr><td>Manic-5</td><td>Manicouagan</td><td>Manicouagan</td><td>Reservoir</td><td>1,596</td><td>8</td><td>141.8</td><td>1970-1971</td></tr>
<tr><td>Jean-Lesage&nbsp;(Manic-2)</td><td>Manicouagan</td><td>Manicouagan</td><td>Run-of-river</td><td>1,229</td><td>8</td><td>70.11</td><td>1965-1967</td></tr>
<tr><td>McCormick <sup>4</sup></td><td>Manicouagan</td><td>Manicouagan</td><td>Run-of-river</td><td>235</td><td>7</td><td>37.8</td><td>1952</td></tr>
<tr><td>Romaine-4</td><td>Romaine</td><td>Romaine</td><td>Reservoir</td><td>245</td><td>2</td><td>88,54</td><td>2022</td></tr>
<tr><td>Sarcelle</td><td>La Grande</td><td>Eastmain</td><td>Run-of-river</td><td>150</td><td>3</td><td>8.7 to 16.1</td><td>2013</td></tr>
</table>
<table><tr><th>Name</th><th>Type</th><th>Installed capacity (MW)</th></tr><tr><td>Bécancour</td><td>Gas-fired</td><td>411</td></tr></table>
</body></html>
"""


class StationTableTest(unittest.TestCase):
    def setUp(self):
        self.stations, self.updated = hydroquebec_stations.parse_stations(PAGE)
        self.by = {s["name"]: s for s in self.stations}

    def test_reads_the_hydro_table_only(self):
        self.assertEqual(len(self.stations), 5)  # the thermal table has no "Watersheds" column
        self.assertEqual(self.updated, "2026-01-01")

    def test_numbers_and_words(self):
        m5 = self.by["Manic-5"]
        self.assertEqual((m5["mw"], m5["units"], m5["head_m"], m5["kind"]), (1596.0, 8, 141.8, "reservoir"))
        self.assertEqual((m5["first_year"], m5["last_year"]), (1970, 1971))
        self.assertEqual(self.by["Jean-Lesage (Manic-2)"]["kind"], "fil")  # a non-breaking space inside the name is a space
        self.assertEqual(self.by["Romaine-4"]["head_m"], 88.54)  # decimal comma
        self.assertEqual(self.by["Sarcelle"]["head_m"], 16.1)  # a range: the largest value, as the page's note says

    def test_footnote_marks_are_not_part_of_the_name(self):
        self.assertIn("McCormick", self.by)
        self.assertEqual((self.by["McCormick"]["first_year"], self.by["McCormick"]["last_year"]), (1952, 1952))

    def test_a_page_without_the_table_is_an_error(self):
        with self.assertRaises(ValueError):
            hydroquebec_stations.parse_stations("<html><table><tr><th>Name</th></tr></table></html>")


def sheet_row(**kw):
    return {"id": "X1", "name": "Dam", "region": "R", "mrc": "M", "municipality": "T", "lat": 50.0, "lon": -70.0,
            "reservoir": None, "amenagement": None, "watercourse": None, "use": "Hydroélectricité", "height_m": 10.0,
            "built": 1960.0, "reservoir_m3": 5.0, "owner": "HYDRO-QUÉBEC", **kw}


def as_rows(records):
    header = ["Numéro du barrage", "Nom du barrage", "Région administrative", "MRC", "Municipalité", "Latitude (NAD 83)",
              "Longitude (NAD 83)", "Nom du réservoir", "Aménagement", "Cours d'eau", "Utilisation", "Hauteur aval (m)",
              "Année de construction ", "Capacité de retenue (m3)", "Propriétaire"]  # the sheet pads one header
    keys = ["id", "name", "region", "mrc", "municipality", "lat", "lon", "reservoir", "amenagement", "watercourse", "use",
            "height_m", "built", "reservoir_m3", "owner"]
    return [["IDENTIFICATION"], header] + [[r[k] for k in keys] for r in records]


class DamRepertoireTest(unittest.TestCase):
    def test_keeps_hydro_quebec_dams_once_each_with_all_their_uses(self):
        rows = as_rows([
            sheet_row(id="X1", name="Manic-5", use="Hydroélectricité", amenagement="Aménagement Hydro-Québec - Manic Cinq"),
            sheet_row(id="X1", name="Manic-5", use="Régularisation", amenagement="Aménagement Hydro-Québec - Manic Cinq"),
            sheet_row(id="X2", name="A farm pond", owner="Personne physique"),
            sheet_row(id="X3", name="Other owner, HQ aménagement", owner="Ministère", amenagement="Aménagement Hydro-Québec - Armagh"),
            sheet_row(id="X4", name="McCormick", owner="SOCIÉTÉ EN COMMANDITE HYDROÉLECTRIQUE MANICOUAGAN"),
        ])
        dams = cehq_dams.parse_dams(rows)
        self.assertEqual([d["id"] for d in dams], ["X1", "X3", "X4"])
        self.assertEqual(dams[0]["uses"], ["Hydroélectricité", "Régularisation"])
        self.assertEqual(dams[0]["built"], 1960)
        self.assertNotIn("use", dams[0])

    def test_text_in_a_number_column_is_unknown_not_zero(self):
        d = cehq_dams.parse_dams(as_rows([sheet_row(lat="n/d", height_m=None)]))[0]
        self.assertIsNone(d["lat"])
        self.assertIsNone(d["height_m"])

    def test_a_changed_layout_is_an_error(self):
        with self.assertRaises(ValueError):
            cehq_dams.parse_dams([["x"], ["y"]])
        rows = as_rows([sheet_row()])
        rows[1][5] = "Lat"  # a renamed column
        with self.assertRaises(ValueError):
            cehq_dams.parse_dams(rows)


class FakeLoc:
    """Puts a point on a 1-cell world: anything south of 45°N is off the map."""

    def place(self, lon, lat, rings=2):
        return None if lat < 45 else {"x": lon, "y": lat, "cell": 7, "state": "09", "cbsa": None}


def station(name, mw, kind="reservoir"):
    return {"name": name, "mw": mw, "kind": kind, "river": "Rivière", "units": 2, "head_m": 10.0, "first_year": 1970,
            "last_year": 1971}


def dam(id, name, lat=50.0, lon=-70.0):
    return {"id": id, "name": name, "lat": lat, "lon": lon}


class HydroPlantsTest(unittest.TestCase):
    SITES = [
        {"stations": ["A", "A-bis"], "dam": "X1", "hint": "alpha", "name": "A et A-bis"},
        {"stations": ["B"], "dam": "X2", "hint": "beta"},
        {"stations": ["Small"], "dam": "X3", "hint": "small"},
        {"stations": ["Gone"], "dam": "X4", "hint": "gone"},
        {"stations": ["Offshore"], "dam": "X5", "hint": "offshore"},
        {"stations": ["Renamed"], "dam": "X2", "hint": "gamma"},
    ]
    STATIONS = [station("A", 600), station("A-bis", 400), station("B", 150, "fil"), station("Small", 50),
                station("Offshore", 300), station("Renamed", 200), station("Nobody", 245)]
    DAMS = [dam("X1", "Alpha, Barrage"), dam("X2", "Beta, Barrage de la"), dam("X3", "Small, Barrage"),
            dam("X5", "Offshore, Barrage", lat=40.0)]

    def run_plants(self):
        return resources.hydro_plants(FakeLoc(), self.STATIONS, self.DAMS, self.SITES)

    def test_stations_on_one_dam_are_one_site_with_their_capacities_added(self):
        items, _ = self.run_plants()
        a = next(i for i in items if i["name"] == "A et A-bis")
        self.assertEqual((a["type"], a["value"], a["state"]), ("hydro", 1000.0, "09"))
        self.assertIn("A 600\u00a0MW + A-bis 400\u00a0MW", a["detail"])
        self.assertIn("4 groupes", a["detail"])
        self.assertIn("mise en service 1970-1971", a["detail"])

    def test_single_station_detail_is_french(self):
        b = next(i for i in self.run_plants()[0] if i["name"] == "B")
        self.assertEqual(b["detail"], "Rivière · centrale au fil de l'eau · 2 groupes · mise en service 1970-1971")

    def test_small_stations_are_left_out(self):
        self.assertNotIn("Small", [i["name"] for i in self.run_plants()[0]])

    def test_what_is_not_placed_is_reported_never_guessed(self):
        items, notes = self.run_plants()
        names = [i["name"] for i in items]
        self.assertEqual(names, ["A et A-bis", "B"])
        text = " | ".join(notes)
        self.assertIn("Gone : absente du tableau", text)  # a station that left Hydro-Québec's table
        self.assertIn("Offshore : barrage hors de la carte", text)
        self.assertIn("Renamed : le barrage X2 (gamma)", text)  # the dam number now names another dam
        self.assertIn("Nobody (245 MW) : sans barrage dans le répertoire", text)  # a big station nobody mapped

    def test_every_item_has_a_value_above_zero(self):
        self.assertTrue(all(i["value"] > 0 for i in self.run_plants()[0]))


class SiteTableTest(unittest.TestCase):
    def test_the_table_is_consistent(self):
        names = [n for s in resources.HYDRO_SITES for n in s["stations"]]
        self.assertEqual(len(names), len(set(names)), "a station is in two sites")
        dams = [s["dam"] for s in resources.HYDRO_SITES]
        self.assertTrue(all(d.startswith("X") for d in dams))
        for s in resources.HYDRO_SITES:
            self.assertEqual(s["hint"], resources._plain(s["hint"]), f"{s['stations']}: hint must be lower-case ASCII")
            if len(s["stations"]) > 1:
                self.assertIn("name", s, f"{s['stations']}: a site of several stations needs a name")

    def test_hydro_is_a_megawatt_type_with_a_source(self):
        t = next(t for t in resources.TYPES if t["id"] == "hydro")
        self.assertEqual((t["unit"], t["category"], t["source"]), ("MW", "energy", "hydroquebec_stations"))
        self.assertIn(str(resources.HYDRO_MIN_MW), t["description"])  # the published rule names the threshold


if __name__ == "__main__":
    unittest.main()
