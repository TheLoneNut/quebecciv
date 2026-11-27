"""The valley-floor relief rule (build/world.py)."""

import unittest

from pipeline.build.world import is_valley_floor


class ValleyFloorTest(unittest.TestCase):
    def test_flat_lowland_with_a_range_at_the_edge(self):
        self.assertTrue(is_valley_floor([20, 25, 30, 35, 40, 45, 50, 900, 1500, 2200]))

    def test_real_mountains(self):
        self.assertFalse(is_valley_floor([800, 1100, 1400, 1700, 2000, 2300, 2600, 2900]))

    def test_too_few_samples(self):
        self.assertFalse(is_valley_floor([10, 20, 1500]))


if __name__ == "__main__":
    unittest.main()
