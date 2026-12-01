"""A territory too small to win a hex by vote (the Îles-de-la-Madeleine) still gets one: which hex, and which is free."""

import unittest

from pipeline.build import world
from pipeline.core.hexgrid import HexGrid

GRID = HexGrid(10.0, 12, 10)
WATER, FOREIGN = world.WATER, world.FOREIGN


def island(cell, half):
    """A square island of side 2*half km centred on a hex."""
    x, y = GRID.center(*GRID.col_row(cell))
    return [(x - half, y - half), (x + half, y - half), (x + half, y + half), (x - half, y + half)]


class IslandCellTest(unittest.TestCase):
    A, B = GRID.index(3, 4), GRID.index(8, 4)

    def test_the_hex_under_the_biggest_island(self):
        rings = [island(self.A, 3), island(self.B, 1)]
        self.assertEqual(world.island_cell(GRID, rings), self.A)

    def test_a_cluster_of_small_islands_beats_one_bigger_island(self):
        """Votes are the areas summed per hex: three islands of 16 km² in one hex outweigh one of 36 km² elsewhere."""
        rings = [island(self.A, 3), island(self.B, 2), island(self.B, 2), island(self.B, 2)]
        self.assertEqual(world.island_cell(GRID, rings), self.B)

    def test_nothing_to_vote_with(self):
        self.assertEqual(world.island_cell(GRID, []), -1)
        self.assertEqual(world.island_cell(GRID, [[(5.0, 5.0), (5.0, 5.0), (5.0, 5.0)]]), -1)  # a degenerate ring has no area
        self.assertEqual(world.island_cell(GRID, [island(self.A, 1)]), self.A)

    def test_a_ring_outside_the_grid_does_not_vote(self):
        far = [(-900.0, -900.0), (-890.0, -900.0), (-890.0, -890.0)]
        self.assertEqual(world.island_cell(GRID, [far, island(self.B, 1)]), self.B)


class FreeWaterCellTest(unittest.TestCase):
    def setUp(self):
        self.owner = [WATER] * GRID.size
        self.cell = GRID.index(5, 5)

    def test_open_water_is_taken_where_it_is(self):
        self.assertEqual(world.free_water_cell(GRID, self.owner, self.cell, set()), self.cell)

    def test_a_claimed_hex_is_not_taken_twice(self):
        got = world.free_water_cell(GRID, self.owner, self.cell, {self.cell})
        self.assertNotEqual(got, self.cell)
        self.assertIn(got, GRID.neighbours(self.cell))  # the nearest ring

    def test_land_is_never_taken_so_the_nearest_water_is_used(self):
        self.owner[self.cell] = 3  # a region's land
        got = world.free_water_cell(GRID, self.owner, self.cell, set())
        self.assertIn(got, GRID.neighbours(self.cell))

    def test_foreign_land_is_never_taken(self):
        for c in [self.cell, *GRID.neighbours(self.cell)]:
            self.owner[c] = FOREIGN
        got = world.free_water_cell(GRID, self.owner, self.cell, set())
        self.assertEqual(self.owner[got], WATER)  # it had to reach the second ring
        self.assertNotIn(got, GRID.neighbours(self.cell))

    def test_no_water_within_reach_is_no_hex(self):
        reach = {self.cell}
        for _ in range(2):
            reach |= {n for c in reach for n in GRID.neighbours(c)}
        for c in reach:
            self.owner[c] = 3
        self.assertEqual(world.free_water_cell(GRID, self.owner, self.cell, set()), -1)
        self.assertEqual(world.free_water_cell(GRID, self.owner, -1, set()), -1)


if __name__ == "__main__":
    unittest.main()
