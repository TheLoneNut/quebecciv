"""infrastructure builder: hex rasterisation of lines, site placement rules and its check()."""

import json
import tempfile
import unittest
from pathlib import Path

from pipeline.build import infrastructure as infra
from pipeline.core.hexgrid import HexGrid

GRID = HexGrid(10.0, 12, 10)


class IdentityProj:
    """lon/lat are already map km in these tests."""

    def __call__(self, lon, lat):
        return lon, lat


def centre(cell):
    return GRID.center(*GRID.col_row(cell))


class HexLineTest(unittest.TestCase):
    def test_walk_steps_are_neighbours_and_ends_are_kept(self):
        for a, b in [(0, GRID.size - 1), (13, 58), (5, 5), (40, 41), (GRID.index(11, 0), GRID.index(0, 9))]:
            path = infra.hex_walk(GRID, a, b)
            self.assertEqual(path[0], a)
            self.assertEqual(path[-1], b)
            self.assertEqual(len(path), infra.hex_distance(GRID, a, b) + 1)
            for u, v in zip(path, path[1:]):
                self.assertIn(v, GRID.neighbours(u))

    def test_straighten_drops_corner_clips(self):
        # Row 2 → row 3 → row 2 along a row boundary: the row-3 cell only clips a corner.
        a, b, c = GRID.index(2, 2), GRID.index(2, 3), GRID.index(3, 2)
        self.assertIn(c, GRID.neighbours(a))
        self.assertEqual(infra.straighten(GRID, [a, b, c]), [a, c])

    def test_horizontal_line_along_row_boundary_does_not_zigzag(self):
        # y halfway between rows 2 and 3: plain sampling alternates between the two rows.
        y = (centre(GRID.index(0, 2))[1] + centre(GRID.index(0, 3))[1]) / 2
        runs = infra.sample_cells(GRID, [(1.0, y), (180.0, y)])
        links = {l for run in runs for l in infra.links_of(GRID, run)}
        cells = {c for l in links for c in l}
        rows = [GRID.col_row(c)[1] for c in cells]
        self.assertGreater(len(links), 5)
        # Each column is crossed once: no up-down sawtooth.
        self.assertLessEqual(len(links), len(cells) - 1)
        self.assertTrue(set(rows) <= {2, 3})

    def test_keep_breaks_runs(self):
        y = centre(GRID.index(0, 4))[1]
        runs = infra.sample_cells(GRID, [(1.0, y), (180.0, y)], keep=lambda x, _: not 80 < x < 110)
        self.assertEqual(len(runs), 2)


class RoadsTest(unittest.TestCase):
    def test_classes_names_and_land_rules(self):
        owner = [0] * GRID.size
        foreign = GRID.index(9, 5)
        owner[foreign] = -2
        y = centre(GRID.index(0, 5))[1]
        y2 = centre(GRID.index(0, 7))[1]
        roads_in = [
            {"class": 0, "route": 20, "lines": [[(1.0, y), (190.0, y)]]},
            {"class": 1, "route": 132, "lines": [[(1.0, y), (60.0, y)], [(1.0, y2), (100.0, y2)]]},
        ]
        roads = infra.build_roads(GRID, IdentityProj(), owner, roads_in)
        pairs = [(a, b) for a, b, *_ in roads]
        self.assertEqual(len(pairs), len(set(pairs)))
        for a, b, cls, name in roads:
            self.assertLess(a, b)
            self.assertIn(b, GRID.neighbours(a))
            self.assertEqual(name, {0: "A-20", 1: "R-132"}[cls])
        # a single foreign hex on the autoroute is a bridge between two land hexes: the road stays continuous through it
        self.assertTrue(any(foreign in (a, b) for a, b, *_ in roads))
        row5 = [r for r in roads if GRID.col_row(r[0])[1] == 5 and GRID.col_row(r[1])[1] == 5]
        self.assertTrue(row5 and all(r[2] == 0 for r in row5), "the autoroute wins over the national route on shared links")
        self.assertTrue(any(r[2] == 1 for r in roads))

    def test_a_long_water_stretch_or_a_line_leaving_the_land_is_dropped(self):
        y = centre(GRID.index(0, 5))[1]
        line = [{"class": 0, "route": 20, "lines": [[(1.0, y), (190.0, y)]]}]
        # land at both ends of row 5 and six water hexes between: the ones touching land are snapped onto it, the four in the
        # middle are more than a bridge, so no link crosses them
        owner = [-1] * GRID.size
        for col in (0, 1, 2, 9, 10, 11):
            owner[GRID.index(col, 5)] = 0
        roads = infra.build_roads(GRID, IdentityProj(), owner, line)
        self.assertTrue(roads)
        self.assertTrue(all(owner[c] >= 0 for a, b, *_ in roads for c in (a, b)))
        # land only at the west: the road ends at the shore instead of running into the sea
        owner = [-1] * GRID.size
        for col in range(0, 5):
            owner[GRID.index(col, 5)] = 0
        roads = infra.build_roads(GRID, IdentityProj(), owner, line)
        self.assertTrue(roads)
        self.assertTrue(all(owner[c] >= 0 for a, b, *_ in roads for c in (a, b)))

    def test_a_shore_road_in_a_water_hex_is_moved_onto_the_land_hex_beside_it(self):
        owner = [-1] * GRID.size
        land = [GRID.index(c, 5) for c in range(0, 6)]
        for c in land:
            owner[c] = 0
        wet = GRID.index(2, 4)  # a water hex above the shore row: the road runs in it
        x, y = centre(wet)
        snap = infra.snap_to_land(GRID, owner)
        self.assertEqual(owner[snap(wet, x, y)], 0)
        self.assertIn(snap(wet, x, y), GRID.neighbours(wet))
        self.assertEqual(snap(land[0], 1.0, 1.0), land[0])  # a land hex stays as it is

    def test_a_route_that_stops_one_hex_short_of_another_is_joined_to_it(self):
        owner = [0] * GRID.size
        y5 = centre(GRID.index(0, 5))[1]
        x4, y4 = centre(GRID.index(6, 4))
        road = {"class": 0, "route": 20, "lines": [[(1.0, y5), (190.0, y5)]]}
        # a national route coming down from the north that ends in the hex above the autoroute's row, one hex short of it
        spur = {"class": 1, "route": 138, "lines": [[(x4, 1.0), (x4, y4)]]}
        roads = infra.build_roads(GRID, IdentityProj(), owner, [road, spur])
        end = GRID.cell_at(x4, y4)
        joined = [r for r in roads if end in r[:2] and GRID.col_row(r[0] if r[1] == end else r[1])[1] == 5]
        self.assertTrue(joined, "the spur must reach the autoroute's row")
        # the same route cannot join itself (its other carriageway runs beside it)
        twin = {"class": 1, "route": 20, "lines": [[(x4, 1.0), (x4, y4)]]}
        roads = infra.build_roads(GRID, IdentityProj(), owner, [road, twin])
        self.assertFalse([r for r in roads if end in r[:2] and GRID.col_row(r[0] if r[1] == end else r[1])[1] == 5])

    def test_a_far_route_end_is_left_alone(self):
        owner = [0] * GRID.size
        y8 = centre(GRID.index(0, 8))[1]
        x1, y1 = centre(GRID.index(6, 1))
        roads = infra.build_roads(GRID, IdentityProj(), owner, [
            {"class": 0, "route": 20, "lines": [[(1.0, y8), (190.0, y8)]]},
            {"class": 1, "route": 138, "lines": [[(x1, 1.0), (x1, y1)]]}])  # six rows away: no junction
        self.assertFalse([r for r in roads if r[2] == 1 and any(GRID.col_row(c)[1] >= 7 for c in r[:2])])

    def test_route_name_order(self):
        self.assertEqual(min(["A-440", "A-40", "A-5"], key=infra._route_key), "A-5")

    def test_rail_keeps_the_best_tier_and_stays_on_land(self):
        owner = [0] * GRID.size
        y = centre(GRID.index(0, 4))[1]
        rail = infra.build_rail(GRID, IdentityProj(), owner, [
            {"tier": 1, "lines": [[(1.0, y), (120.0, y)]]},
            {"tier": 0, "lines": [[(1.0, y), (60.0, y)]]},
        ])
        self.assertTrue(rail)
        self.assertEqual(min(r[2] for r in rail), 0)
        self.assertEqual(max(r[2] for r in rail), 1)
        owner = [-1] * GRID.size
        self.assertEqual(infra.build_rail(GRID, IdentityProj(), owner, [{"tier": 0, "lines": [[(1.0, y), (60.0, y)]]}]), [])


def write_world(web, owner=None):
    owner = owner if owner is not None else [0] * GRID.size
    (web / "world.json").write_text(json.dumps({
        "grid": GRID.to_dict(), "owner": owner, "counties": [{"geoid": "0101", "name": "A"}]}))
    (web / "cities.json").write_text(json.dumps([{"id": "10100"}]))


def good_doc():
    a = GRID.index(3, 3)
    b = GRID.neighbours(a)[0]
    x, y = centre(a)
    return {
        "version": 1, "vintage": {"roads": "v"}, "sources": ["natural_earth_roads"],
        "road_classes": infra.ROAD_CLASSES, "rail_tiers": infra.RAIL_TIERS,
        "roads": [[min(a, b), max(a, b), 0, "I-1"]], "rail": [[min(a, b), max(a, b), 1]],
        "ports": [{"id": "1", "name": "P", "tons": 5, "domestic": None, "foreign": 0, "imports": None, "exports": None,
                   "rank": 1, "x": x, "y": y, "cell": a, "county": "0101", "cbsa": "10100"}],
        "airports": [{"id": "AAA", "hub": "L", "enplanements": 10, "enplanements_prev": None, "cargo_lbs": None,
                      "x": x + 3, "y": y, "cell": a, "county": None, "cbsa": None}],
    }


class CheckTest(unittest.TestCase):
    def run_check(self, doc, owner=None):
        with tempfile.TemporaryDirectory() as tmp:
            web = Path(tmp)
            write_world(web, owner)
            if doc is not None:
                (web / "infrastructure.json").write_text(json.dumps(doc))
            return infra.check(web)

    def levels(self, lines):
        return {lv for lv, _ in lines}

    def test_missing_file_is_a_note(self):
        lines = self.run_check(None)
        self.assertEqual(self.levels(lines), {"NOTE"})

    def test_good_file_passes(self):
        lines = self.run_check(good_doc())
        self.assertNotIn("FAIL", self.levels(lines), lines)
        self.assertIn("PASS", self.levels(lines))

    def test_violations_fail(self):
        def non_neighbour(d):
            d["roads"][0][1] = d["roads"][0][0] + 5

        def dup(d):
            d["rail"].append(list(d["rail"][0]))

        def water_site(d):
            d["ports"][0]["cell"] = 0

        def bad_cbsa(d):
            d["airports"][0]["cbsa"] = "99999"

        def missing_key(d):
            del d["airports"]

        owner = [0] * GRID.size
        owner[0] = -1
        for change in (non_neighbour, dup, water_site, bad_cbsa, missing_key):
            doc = good_doc()
            change(doc)
            with self.subTest(change.__name__):
                self.assertIn("FAIL", self.levels(self.run_check(doc, owner)))


if __name__ == "__main__":
    unittest.main()
