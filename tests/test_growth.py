"""Population growth rate (pipeline/build/growth.py)."""

import unittest

from pipeline.build import growth


class RateTest(unittest.TestCase):
    def test_rate(self):
        self.assertEqual(growth.rate(110, 100), 0.1)
        self.assertEqual(growth.rate(95, 100), -0.05)
        self.assertIsNone(growth.rate(None, 100))
        self.assertIsNone(growth.rate(100, 0))
        self.assertIsNone(growth.rate(126, 100), "more than 25% is an artefact, not growth")
        self.assertIsNone(growth.rate(70, 100))
        self.assertEqual(growth.rate(125, 100), 0.25)


if __name__ == "__main__":
    unittest.main()
