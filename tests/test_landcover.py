"""Land cover: the GeoTIFF reader, the Canada Lambert projection and how class counts become a hex's cover."""

import unittest
from collections import Counter
from pathlib import Path

from pipeline.build import world
from pipeline.core.geo import LambertConformal
from pipeline.core.geotiff import UnsupportedTiff, read_geotiff
from pipeline.sources import nrcan_landcover as lc

FIXTURE = Path(__file__).parent / "fixtures" / "landcover_montreal_60x60.tif"  # a real WCS answer: 60 km around Montréal


class ProjectionTest(unittest.TestCase):
    def test_origin_of_the_atlas_lambert_is_zero(self):
        x, y = LambertConformal()(-95.0, 49.0)
        self.assertAlmostEqual(x, 0, places=3)
        self.assertAlmostEqual(y, 0, places=3)

    def test_montreal_is_where_the_wcs_says(self):
        # The fixture covers x 1,639,500..1,700,500 and y -140,500..-79,500; Montréal downtown is inside it.
        x, y = LambertConformal()(-73.5673, 45.5017)
        self.assertTrue(1639500 < x < 1700500 and -140500 < y < -79500, (x, y))


class GeoTiffTest(unittest.TestCase):
    def test_reads_size_position_and_scale(self):
        r = read_geotiff(FIXTURE)
        self.assertEqual((r.cols, r.rows), (60, 60))
        self.assertEqual((r.x0, r.y0), (1639500.0, -79500.0))
        self.assertAlmostEqual(r.dx, 1016.667, places=2)

    def test_classes_match_the_place(self):
        r = read_geotiff(FIXTURE)
        counts = Counter(v for row in r.data for v in row)
        # farmland south of Montréal, the city itself, the St. Lawrence and lakes, and forest on the mountain
        for code in (15, 17, 18, 6):
            self.assertGreater(counts[code], 100, code)
        lcc = LambertConformal()
        self.assertEqual(r.value_at(*lcc(-73.5673, 45.5017)), 17)  # downtown: urban
        self.assertEqual(r.value_at(*lcc(-73.3, 45.2)), 15)  # south shore plain: cropland
        self.assertIsNone(r.value_at(0, 0))

    def test_rejects_what_is_not_a_tiff(self):
        bad = Path(__file__).parent / "fixtures" / "_not_a_tiff.tmp"
        bad.write_bytes(b"<html>Service unavailable</html>")
        try:
            with self.assertRaises(UnsupportedTiff):
                read_geotiff(bad)
        finally:
            bad.unlink()


class TilesTest(unittest.TestCase):
    def test_tiles_cover_the_window_exactly(self):
        box = lc.window_bbox()
        tiles = lc.tile_boxes(box)
        self.assertEqual((min(t[0] for t in tiles), min(t[1] for t in tiles), max(t[2] for t in tiles), max(t[3] for t in tiles)), box)
        self.assertTrue(all(t[2] - t[0] <= lc.TILE_M and t[3] - t[1] <= lc.TILE_M for t in tiles))
        x, y = LambertConformal()(-73.5673, 45.5017)
        self.assertEqual(sum(t[0] <= x < t[2] and t[1] <= y < t[3] for t in tiles), 1)  # Montréal is in exactly one tile

    def test_request_asks_for_nearest_neighbour_class_codes_at_1_km(self):
        url = lc.coverage_url((1000000, 0, 1600000, 600000))
        self.assertIn("IDENTIFIER=landcover-2020", url)
        self.assertIn("FORMAT=image/geotiff", url)
        self.assertIn("GridOffsets=1000,-1000", url)

    def test_every_class_has_a_character(self):
        self.assertEqual(len(lc.CLASS_CHARS), 20)
        self.assertEqual(set(lc.CLASSES), set(range(1, 20)))


class DominantCoverTest(unittest.TestCase):
    def test_urban_wins_from_30_percent_of_the_land(self):
        self.assertEqual(world.dominant_cover(Counter({17: 30, 1: 70}), 100), world.URBAN_ID)
        self.assertEqual(world.dominant_cover(Counter({17: 29, 1: 71}), 100), 2)  # conifers

    def test_forest_type_follows_the_largest_kind(self):
        self.assertEqual(world.dominant_cover(Counter({5: 50, 1: 20, 6: 10}), 80), 1)  # broadleaf
        self.assertEqual(world.dominant_cover(Counter({1: 30, 2: 30, 6: 40}), 100), 2)  # temperate + taiga conifers beat mixed
        self.assertEqual(world.dominant_cover(Counter({6: 60, 5: 20}), 80), 3)

    def test_tundra_and_wetland_and_farmland(self):
        self.assertEqual(world.dominant_cover(Counter({11: 40, 12: 10, 13: 10}), 60), 4)  # shrub-lichen-moss
        self.assertEqual(world.dominant_cover(Counter({14: 70, 1: 30}), 100), 8)
        self.assertEqual(world.dominant_cover(Counter({15: 60, 1: 40}), 100), 7)

    def test_no_land_means_no_cover(self):
        self.assertEqual(world.dominant_cover(Counter({18: 100}), 0), 0)

    def test_every_pct_class_is_a_real_class(self):
        for codes in world.PCT.values():
            self.assertTrue(set(codes) <= set(lc.CLASSES), codes)


if __name__ == "__main__":
    unittest.main()
