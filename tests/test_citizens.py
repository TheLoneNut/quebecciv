"""Citizens rows: the census cells -> a record per area (statcan_citizens), then rows, figures and specialists (citizens)."""

import json
import tempfile
import unittest
from pathlib import Path

from pipeline.build import citizens
from pipeline.sources import statcan_citizens as sc


def cell(v):
    return {"value": v, "symbol": 0, "status": 0}


def cells(**tables):
    return {t: {k: cell(v) for k, v in c.items()} for t, c in tables.items()}


EDU = {"e1.5": 1000, "e1.13": 200, "lo.5": 990, "lo.13": 195, "hi.5": 1010, "hi.13": 205,
       "e2.5": 100, "e2.13": 100, "e3.5": 200, "e3.13": 20, "e5.5": 300, "e5.13": 30, "e11.5": 400, "e11.13": 50,
       "e12.5": 300, "e12.13": 40}
COMMUTE = {"c1": 1000, "c2": 800, "c4": 600, "c12": 100, "c18": 50, "avg": 24.5, "lo": 990, "hi": 1010}


class RecordTest(unittest.TestCase):
    def test_education_derives_the_graduate_row_from_the_published_totals(self):
        r = sc.record(cells(education=EDU))["education"]
        self.assertEqual(r["counts"], {"less_than_hs": 200, "high_school": 220, "some_college": 330, "bachelors": 340, "graduate": 110})
        self.assertEqual(r["bachelors_plus"], 450)
        self.assertEqual(r["ci"], round(15 / 1200, 4))  # (1010 + 205 - 990 - 195) / 2 / 1200

    def test_commute_other_is_what_the_published_modes_leave(self):
        r = sc.record(cells(commute=COMMUTE, home={"home": 300}))["commute"]
        self.assertEqual(r["counts"], {"drove_alone": 600, "carpool": 200, "transit": 100, "walk": 50, "other": 50, "home": 300})
        self.assertEqual(r["avg_minutes"], 24.5)

    def test_a_suppressed_cell_is_unknown_never_zero(self):
        broken = dict(COMMUTE, c12=None)
        r = sc.record(cells(commute=broken, home={"home": 300}))["commute"]
        self.assertIsNone(r["counts"]["transit"])
        self.assertIsNone(r["counts"]["other"])  # it needs the transit count
        self.assertEqual(r["counts"]["walk"], 50)

    def test_birthplace_is_null_for_an_area_the_table_does_not_cover(self):
        self.assertIsNone(sc.record(cells())["birthplace"])
        r = sc.record(cells(birthplace={"b1": 100, "b2": 70, "b7": 60, "b16": 30, "lo": 99, "hi": 101}))["birthplace"]
        self.assertEqual(r["counts"], {"born_in_state": 60, "other_state": 10, "foreign_born": 30})

    def test_nativity_splits_the_immigrants_by_arrival(self):
        r = sc.record(cells(nativity={"n1": 100, "n2": 70, "n3": 25, "n7": 5, "n8": 10, "n11": 5, "lo": 100, "hi": 100}))["nativity"]
        self.assertEqual(r["counts"], {"non_immigrant": 70, "immigrant_early": 10, "immigrant_recent": 15, "non_permanent": 5})
        self.assertEqual(r["immigrants"], 25)

    def test_the_noc_broad_categories_fold_into_the_nine_groups(self):
        w = {f"o{d}": 10 * (d + 1) for d in range(10)}
        w.update(total=550, lo=540, hi=560)
        c = sc.record(cells(workforce=w))["workforce"]["counts"]
        self.assertEqual(c["scholar"], 50 + 60)  # NOC 4 and 5
        self.assertEqual(c["executive"], 10)
        self.assertEqual(sum(c.values()), 550)

    def test_age_bands_add_the_groups_that_make_them(self):
        a = {"median": 40.2}
        for band, names in sc.AGE_BANDS.items():
            for n in names:
                a[f"{band}:{n}"] = 10
        r = sc.record(cells(age=a))["age"]
        self.assertEqual(r["counts"], {"child": 40, "young": 50, "midlife": 60, "elder": 10})
        self.assertEqual(r["median"], 40.2)


class RowTest(unittest.TestCase):
    def test_figures_add_up_to_n_by_largest_remainder(self):
        out = citizens.largest_remainder({"a": 1, "b": 1, "c": 1}, ["a", "b", "c"], 10)
        self.assertEqual(sum(out.values()), 10)
        self.assertEqual(out, {"a": 4, "b": 3, "c": 3})  # the tie goes to the earlier key

    def test_a_row_with_an_unknown_category_is_dropped(self):
        rec = {"counts": {"child": 1, "young": None, "midlife": 3, "elder": 4}, "ci": None, "median": 40}
        self.assertIsNone(citizens.make_row("age", rec))
        self.assertIsNone(citizens.make_row("age", None))

    def test_reliable_follows_the_interval_width(self):
        counts = {"less_than_hs": 1, "high_school": 1, "some_college": 1, "bachelors": 1, "graduate": 1}
        self.assertTrue(citizens.make_row("education", {"counts": counts, "ci": 0.05})["reliable"])
        self.assertFalse(citizens.make_row("education", {"counts": counts, "ci": 0.2})["reliable"])
        self.assertIsNone(citizens.make_row("education", {"counts": counts, "ci": None})["reliable"])

    def test_specialists_are_the_categories_far_from_quebec_sorted_by_ratio(self):
        keys = ["drove_alone", "carpool", "transit", "walk", "other", "home"]
        nat = {"commute": {"shares": dict(zip(keys, [0.6, 0.1, 0.1, 0.05, 0.05, 0.1]))}}
        counts = dict(zip(keys, [2000, 200, 300, 50, 50, 400]))
        row = citizens.make_row("commute", {"counts": counts, "ci": 0.01})
        sp = citizens.specialists({"commute": row}, nat)
        self.assertEqual([s["key"] for s in sp], ["carpool", "walk", "other"])  # ratios 0.67, 0.33, 0.33; none is over 1.5
        self.assertTrue(all(s["ratio"] >= 1.5 or s["ratio"] <= 0.67 for s in sp))


class CheckTest(unittest.TestCase):
    def test_a_missing_file_is_only_a_note(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(citizens.check(Path(d))[0][0], "NOTE")

    def test_the_built_file_passes(self):
        web = Path(__file__).resolve().parent.parent / "web" / "data"
        if not (web / "citizens.json").exists():
            self.skipTest("citizens.json not built")
        res = citizens.check(web)
        self.assertTrue(all(level in ("PASS", "NOTE") for level, _ in res), res)

    def test_a_figure_total_that_is_wrong_fails(self):
        web = Path(__file__).resolve().parent.parent / "web" / "data"
        if not (web / "citizens.json").exists():
            self.skipTest("citizens.json not built")
        d = json.loads((web / "citizens.json").read_text(encoding="utf-8"))
        d["national"]["age"]["figures"]["child"] += 1
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / "citizens.json").write_text(json.dumps(d), encoding="utf-8")
            self.assertEqual(citizens.check(Path(t))[0][0], "FAIL")


if __name__ == "__main__":
    unittest.main()
