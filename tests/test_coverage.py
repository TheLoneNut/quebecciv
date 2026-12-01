"""Cellular coverage and faith: polygon filling, the coverage map, the hex sampling and the religion lens formulas."""

import unittest

from pipeline.build import lenses
from pipeline.build.coverage import CoverageMap, sample_offsets
from pipeline.core import rasterize
from pipeline.sources import msp_couverture_cellulaire as cell

SQUARE = [(0, 0), (10, 0), (10, 10), (0, 10)]
HOLE = [(4, 4), (6, 4), (6, 6), (4, 6)]


class RasterizeTest(unittest.TestCase):
    def test_a_square_fills_the_cells_whose_centre_is_inside(self):
        rows = rasterize.fill([[SQUARE]], 0, 0, 1, 12, 12)
        self.assertEqual(sum(r.count(1) for r in rows), 100)
        self.assertEqual(list(rows[0][:12]), [1] * 10 + [0, 0])
        self.assertEqual(list(rows[10]), [0] * 12)  # the row above the square

    def test_a_hole_is_left_empty(self):
        rows = rasterize.fill([[SQUARE, HOLE]], 0, 0, 1, 12, 12)
        self.assertEqual(sum(r.count(1) for r in rows), 96)
        self.assertEqual(rows[5][5], 0)

    def test_later_polygons_override_with_their_own_value(self):
        rows = rasterize.fill([[SQUARE]], 0, 0, 1, 12, 12, value=1)
        rows = rasterize.fill([[[(0, 0), (5, 0), (5, 10), (0, 10)]]], 0, 0, 1, 12, 12, value=2, rows=rows)
        self.assertEqual((rows[3][2], rows[3][7]), (2, 1))

    def test_runs_round_trip(self):
        rows = rasterize.fill([[SQUARE, HOLE]], 0, 0, 1, 12, 12)
        back = rasterize.from_runs(rasterize.runs(rows), 12)
        self.assertEqual([bytes(r) for r in back], [bytes(r) for r in rows])


class CoverageTest(unittest.TestCase):
    def test_lookup_in_metres_and_outside_the_grid(self):
        rows = rasterize.fill([[SQUARE]], 0, 0, 1, 12, 12)
        cov = CoverageMap({"grid": {"x0": 0, "y0": 0, "cell": 1, "w": 12, "h": 12}, "runs": rasterize.runs(rows)})
        self.assertEqual((cov.at(5.5, 5.5), cov.at(11.5, 5.5), cov.at(-3, 4), cov.at(5, 99)), (1, 0, 0, 0))

    def test_nineteen_sample_points_inside_the_hex(self):
        pts = sample_offsets(10.0)
        self.assertEqual(len(pts), 19)
        self.assertTrue(all(x * x + y * y <= 10.0**2 for x, y in pts))

    def test_polygons_of_a_feature_collection_and_multipolygons(self):
        doc = {"features": [{"geometry": {"type": "Polygon", "coordinates": [SQUARE]}},
                            {"geometry": {"type": "MultiPolygon", "coordinates": [[SQUARE], [HOLE]]}}, {"geometry": None}]}
        self.assertEqual(len(cell.polygons(doc)), 3)


class FaithTest(unittest.TestCase):
    REC = {"religion.total": 1000.0, "religion.catholic": 700.0, "religion.christian": 760.0, "religion.orthodox": 10.0,
           "religion.muslim": 40.0, "religion.jewish": 5.0, "religion.buddhist": 5.0, "religion.hindu": None,
           "religion.sikh": None, "religion.traditional": None, "religion.other": 10.0, "religion.none": 200.0}

    def test_share_of_residents_who_declare_a_religion(self):
        self.assertEqual(lenses.faith_share(self.REC), 80.0)
        self.assertIsNone(lenses.faith_share({"religion.total": 1000.0}))

    def test_a_withheld_small_group_does_not_hide_the_dominant_tradition(self):
        ids = [t[0] for t in lenses.FAITH_TRADITIONS]
        self.assertEqual(ids[lenses.faith_dominant(self.REC)], "catholic")
        counts = lenses.faith_counts(self.REC)
        self.assertEqual(counts["protestant"], 760 - 700 - 10)  # other Christians = Christians - Catholics - Orthodox
        self.assertEqual(counts["other"], 15)  # the withheld cells count as 0

    def test_without_the_main_cells_the_tradition_is_unknown(self):
        self.assertIsNone(lenses.faith_dominant({"religion.total": 10.0}))

    def test_the_no_religion_group_can_be_the_dominant_one(self):
        rec = dict(self.REC, **{"religion.none": 900.0, "religion.catholic": 50.0, "religion.christian": 60.0})
        self.assertEqual(lenses.FAITH_TRADITIONS[lenses.faith_dominant(rec)][0], "none")


if __name__ == "__main__":
    unittest.main()
