"""Shape.contains must give the same answer as a plain even-odd test over every ring, whatever indexing it uses."""

import math
import random
import unittest

from pipeline.core.geo import Shape, ring_contains


def brute(rings, x, y):
    inside = False
    for r in rings:
        if len(r) >= 3 and ring_contains(r, x, y):
            inside = not inside
    return inside


def blob(cx, cy, r, n, rnd):
    return [
        (cx + r * (0.7 + 0.3 * rnd.random()) * math.cos(2 * math.pi * k / n),
         cy + r * (0.7 + 0.3 * rnd.random()) * math.sin(2 * math.pi * k / n))
        for k in range(n)
    ]


class ShapeTest(unittest.TestCase):
    def check(self, rings, seed=1):
        rnd = random.Random(seed)
        shape = Shape(rings)
        for _ in range(3000):
            x, y = rnd.uniform(-5, 105), rnd.uniform(-5, 105)
            self.assertEqual(shape.contains(x, y), brute(rings, x, y), (x, y))

    def test_few_short_rings(self):
        rnd = random.Random(2)
        self.check([blob(50, 50, 40, 12, rnd), blob(50, 50, 10, 8, rnd)])  # a hole in the middle

    def test_long_ring_uses_edge_buckets(self):
        rnd = random.Random(3)
        ring = blob(50, 50, 45, 2000, rnd)
        self.assertGreaterEqual(len(ring), 400)
        self.check([ring, blob(50, 50, 12, 600, rnd)])

    def test_many_island_rings_use_the_grid(self):
        rnd = random.Random(4)
        rings = [blob(50, 50, 40, 500, rnd)]
        rings += [blob(rnd.uniform(0, 100), rnd.uniform(0, 100), rnd.uniform(0.2, 2), 6, rnd) for _ in range(300)]
        shape = Shape(rings)
        self.assertIsNotNone(shape._grid)
        self.check(rings, seed=5)


if __name__ == "__main__":
    unittest.main()
