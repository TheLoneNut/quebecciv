"""Wonders: the ranking rules (largest parks, heritage sites by area, curated buildings) and wonders.json's check()."""

import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline.build import wonders

from test_check import dataset

SQUARE = [(0.0, 0.0), (0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)]


class FakeLoc:
    """Places everything on cell 0 except points with lon > 100 (not on Quebec land)."""

    proj = staticmethod(lambda lon, lat: (lon * 100.0, lat * 100.0))

    def place(self, lon, lat, rings=2):
        if lon is None or lon > 100:
            return None
        return {"x": 1.0, "y": 1.0, "cell": 0, "county": "0101", "cbsa": "10000", "state": "03"}

    def shape(self, rings):
        return rings

    def covered_cells(self, shapes):
        return [0, 1]


def park(name, ha, designation="Parc national", lon=-70.0):
    ring = [(lon, 50.0), (lon, 51.0), (lon + 1, 51.0), (lon + 1, 50.0), (lon, 50.0)]
    return {"id": name, "name": name, "designation": designation, "group": "g", "manager": "m", "ha": ha,
            "created": "1985-02-06", "federal": False, "marine": False, "rings": [ring]}


class NamesTest(unittest.TestCase):
    def test_short_names(self):
        self.assertEqual(wonders.short_name("Parc national du Mont-Tremblant"), "Mont-Tremblant")
        self.assertEqual(wonders.short_name("Parc national d'Anticosti"), "Anticosti")
        self.assertEqual(wonders.short_name("Parc national du Canada de la Mauricie"), "Mauricie")
        self.assertEqual(wonders.short_name("Réserve de parc national Assinica"), "Assinica")
        self.assertEqual(wonders.short_name("Parc de la Gatineau"), "Gatineau")

    def test_slug_and_year(self):
        self.assertEqual(wonders.slug("Île-d'Orléans"), "ile-d-orleans")
        self.assertEqual(wonders.year_of("2003-11-13"), 2003)
        self.assertIsNone(wonders.year_of(None))


class ParkRulesTest(unittest.TestCase):
    def test_parks_and_reserves_rank_by_area_in_their_own_rule(self):
        data = [park("Parc national A", 1000), park("Parc national B", 5000), park("Parc national C", 3000),
                park("Réserve de parc national D", 9000, "Réserve de parc national du Québec"),
                park("Parc national E", 100, lon=200.0),  # not on Quebec land
                park("Parc national F", None)]  # no legal area
        with mock.patch.object(wonders, "N_PARKS", 2):
            out = wonders.parks(FakeLoc(), data)
        main = [w for w in out if w["rule"] == "national_park"]
        self.assertEqual([w["name"] for w in main], ["Parc national B", "Parc national C"])
        self.assertEqual([w["rank"] for w in main], [1, 2])
        self.assertEqual(main[0]["metrics"]["area_km2"], 50.0)  # hectares to km²
        units = [w for w in out if w["rule"] == "park_unit"]
        self.assertEqual([w["name"] for w in units], ["Réserve de parc national D"])
        self.assertTrue(all(w["kind"] == "natural" and not w["curated"] and w["cells"] == [0, 1] for w in out))

    def test_ids_are_unique_and_readable(self):
        out = wonders.parks(FakeLoc(), [park("Parc national du Bic", 10), park("Parc national d'Oka", 20)])
        self.assertEqual(sorted(w["id"] for w in out), ["parc-bic", "parc-oka"])


class HeritageTest(unittest.TestCase):
    def test_sites_rank_by_polygon_area(self):
        big = [(0.0, 0.0), (0.0, 0.1), (0.1, 0.1), (0.1, 0.0), (0.0, 0.0)]
        small = [(0.0, 0.0), (0.0, 0.01), (0.01, 0.01), (0.01, 0.0), (0.0, 0.0)]
        sites = [
            {"id": 1, "name": "Site patrimonial de Petit", "date": "1964-01-01", "municipality": "M", "region": "R",
             "url": "u", "lon": -70.0, "lat": 46.0, "rings": [small]},
            {"id": 2, "name": "Site patrimonial du Grand", "date": "1964-01-01", "municipality": "M", "region": "R",
             "url": "u", "lon": -70.0, "lat": 46.0, "rings": [big]},
            {"id": 3, "name": "Site patrimonial d'Ailleurs", "date": "1964-01-01", "municipality": "M", "region": "R",
             "url": "u", "lon": 300.0, "lat": 46.0, "rings": [big]},
        ]
        out = wonders.heritage_sites(FakeLoc(), sites)
        self.assertEqual([w["short"] for w in out], ["Grand", "Petit"])
        self.assertEqual([w["rank"] for w in out], [1, 2])
        self.assertGreater(out[0]["metrics"]["area_km2"], out[1]["metrics"]["area_km2"])
        self.assertTrue(all(w["rule"] == "heritage_site" and w["metrics"]["declared"] == 1964 for w in out))


class LandmarkTest(unittest.TestCase):
    def test_curated_alphabetical_and_missing_reported(self):
        buildings = [
            {"id": 11, "name": "Zeta", "date": "2001-01-01", "municipality": "M", "region": "R", "url": "u", "lon": -70.0, "lat": 46.0},
            {"id": 12, "name": "Alpha", "date": "1999-01-01", "municipality": "M", "region": "R", "url": "u", "lon": -70.0, "lat": 46.0},
            {"id": 13, "name": "Loin", "date": "1999-01-01", "municipality": "M", "region": "R", "url": "u", "lon": 300.0, "lat": 46.0},
        ]
        with mock.patch.object(wonders, "LANDMARKS", {11: "Zeta", 12: "Alpha", 13: "Loin", 99: "Inconnu"}):
            out, missing = wonders.landmarks(FakeLoc(), buildings)
        self.assertEqual([w["name"] for w in out], ["Alpha", "Zeta"])
        self.assertEqual([w["rank"] for w in out], [1, 2])
        self.assertTrue(all(w["curated"] and w["rule"] == "landmark" for w in out))
        self.assertEqual(sorted(missing), ["Inconnu", "Loin"])


def good_doc():
    return {
        "version": 1, "sources": ["melccfp_parks"],
        "rules": [{"id": "national_park", "kind": "natural", "text": "t"},
                  {"id": "landmark", "kind": "landmark", "curated": True, "text": "t"}],
        "wonders": [{"id": f"parc-p{k}", "name": "P", "short": "P", "kind": "natural", "rule": "national_park",
                     "rank": k, "metrics": {"area_km2": 10.0}, "x": 1.0, "y": 1.0, "cell": 0,
                     "cells": [0, 1] if k == 1 else None, "county": "0101", "cbsa": "10000", "state": "03",
                     "curated": False} for k in range(1, 31)]
                   + [{"id": "immeuble-1", "name": "L", "short": "L", "kind": "landmark", "rule": "landmark", "rank": 1,
                       "metrics": {}, "x": 1.0, "y": 1.0, "cell": 3, "cells": None, "county": None, "cbsa": None,
                       "state": "03", "curated": True}],
    }


class WondersCheckTest(unittest.TestCase):
    def run_check(self, doc):
        web, _ = dataset()
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("world.json", "cities.json"):
                (Path(tmp) / name).write_text(json.dumps(web[name]))
            if doc is not None:
                (Path(tmp) / "wonders.json").write_text(json.dumps(doc))
            return wonders.check(Path(tmp))

    def test_missing_file_is_a_note(self):
        self.assertEqual([lv for lv, _ in self.run_check(None)], ["NOTE"])

    def test_valid_file_passes(self):
        lines = self.run_check(good_doc())
        self.assertFalse([m for lv, m in lines if lv in ("FAIL", "WARN")], lines)

    def test_violations_fail(self):
        cases = {
            "ocean cell": lambda d: d["wonders"][0].update(cell=2),
            "rule": lambda d: d["wonders"][0].update(rule="nope"),
            "kind": lambda d: d["wonders"][0].update(kind="landmark"),
            "unknown kind": lambda d: d["rules"][0].update(kind="castle"),
            "rank": lambda d: d["wonders"][1].update(rank=1),
            "curated": lambda d: d["wonders"][-1].update(curated=False),
            "area zero": lambda d: d["wonders"][0]["metrics"].update(area_km2=0),
            "cells": lambda d: d["wonders"][0].update(cells=[5]),
            "cbsa": lambda d: d["wonders"][0].update(cbsa="99999"),
        }
        for what, change in cases.items():
            doc = copy.deepcopy(good_doc())
            change(doc)
            with self.subTest(what=what):
                self.assertTrue([m for lv, m in self.run_check(doc) if lv == "FAIL"], what)


if __name__ == "__main__":
    unittest.main()
