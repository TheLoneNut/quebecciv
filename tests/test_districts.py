"""Districts: location quotients over the census sectors, the appearance rule, badges and districts.json's check()."""

import copy
import json
import tempfile
import unittest
from pathlib import Path

from pipeline.build import districts as D

SECTOR_CODES = list(D.SECTORS)


def area(total, **jobs):
    """An area whose sectors are all 0 except the ones given (keys use '_' for '-': 31_33 → '31-33'); None = withheld."""
    sectors = {c: 0 for c in SECTOR_CODES}
    for k, v in jobs.items():
        sectors[k.replace("_", "-").lstrip("s")] = v
    return {"employed": total, "sectors": sectors}


# A province of 1,000,000 jobs: 10% manufacturing, 5% finance, 5% utilities-free, the rest elsewhere.
PROVINCE = area(1_000_000, s31_33=100_000, s52=50_000, s22=10_000, s72=60_000, s48_49=45_000, s91=70_000, s21=10_000)


class MetricsTest(unittest.TestCase):
    def setUp(self):
        self.m = D.Metrics(PROVINCE)

    def test_withheld_sectors_are_left_out_and_counted(self):
        a = area(10_000, s31_33=None, s21=300)
        v = self.m.industry(a, ["31-33", "21"])
        self.assertEqual(v, {"emp": 300, "suppressed": 1})

    def test_all_withheld_is_null_and_absent_is_zero(self):
        self.assertIsNone(self.m.industry(area(10_000, s52=None), ["52"])["emp"])
        self.assertEqual(self.m.industry(area(10_000), ["52"]), {"emp": 0, "suppressed": 0})

    def test_lq(self):
        self.assertAlmostEqual(D.lq(200, 1000, 100_000, 1_000_000), 2.0)
        self.assertIsNone(D.lq(None, 1000, 1, 1))
        self.assertIsNone(D.lq(5, 0, 1, 1))
        self.assertEqual(D.excess(200, 2.0), 100.0)
        self.assertEqual(D.excess(50, 0.8), 0.0)


class RuleTest(unittest.TestCase):
    def setUp(self):
        self.m = D.Metrics(PROVINCE)

    def ids(self, a, wet=True):
        return [d["id"] for d in D.evaluate(self.m, a, wet)]

    def test_broad_district_with_lower_bound(self):
        a = area(10_000, s31_33=2000, s21=None)  # the zone sums manufacturing and mining; mining is withheld
        out = D.evaluate(self.m, a)
        z = next(d for d in out if d["id"] == "industrial_zone")
        self.assertAlmostEqual(z["lq"], 1.82, places=2)  # 2,000 of 10,000 against 110,000 of 1,000,000
        self.assertTrue(z["lower_bound"])
        self.assertEqual(z["suppressed"], 1)
        self.assertEqual(z["sub"], "31-33")

    def test_needs_the_quotient_and_the_jobs(self):
        self.assertNotIn("industrial_zone", self.ids(area(10_000, s31_33=1100)))  # LQ 1.1
        self.assertIn("commercial_hub", self.ids(area(1000, s52=70)))  # LQ 1.4, only 70 jobs but 7% of the area
        self.assertNotIn("commercial_hub", self.ids(area(1000, s52=60)))  # LQ 1.2 is under the minimum
        self.assertNotIn("commercial_hub", self.ids(area(100_000, s52=450)))  # LQ 0.9

    def test_small_count_and_share(self):
        # 400 jobs: below MIN_JOBS but 4% of the area's jobs (≥ MIN_SHARE) with LQ 4 → appears
        self.assertIn("commercial_hub", self.ids(area(10_000, s52=2000)))
        # below both the job count and the share
        self.assertNotIn("aqueduct", self.ids(area(100_000, s22=300)))

    def test_harbor_needs_water(self):
        a = area(10_000, s48_49=1500)
        self.assertIn("harbor", self.ids(a, wet=True))
        self.assertNotIn("harbor", self.ids(a, wet=False))

    def test_ranked_by_strength_and_capped(self):
        a = area(10_000, s31_33=3000, s52=900, s72=900, s91=900, s22=500, s48_49=900)
        out = D.evaluate(self.m, a)
        self.assertLessEqual(len(out), D.MAX_PER_CITY)
        strengths = [d["strength"] for d in out]
        self.assertEqual(strengths, sorted(strengths, reverse=True))
        self.assertEqual(out[0]["id"], "industrial_zone")

    def test_badges(self):
        dists = D.evaluate(self.m, area(10_000, s31_33=2500))
        b = D.badge_for(D.badge_district(dists))
        self.assertEqual((b["district"], b["label"], b["basis"]), ("industrial_zone", "Ville d'usines", "recensement"))
        self.assertIsNone(D.badge_for(D.badge_district([])))

    def test_specialty_sector_names_the_badge(self):
        dists = D.evaluate(self.m, area(10_000, s21=1500, s31_33=1500))  # mining LQ 15, manufacturing LQ 1.5
        b = D.badge_for(D.badge_district(dists))
        self.assertEqual(b["label"], "Ville minière")

    def test_capital_label(self):
        dists = D.evaluate(self.m, area(10_000, s91=2000))
        self.assertEqual(D.badge_for(D.badge_district(dists), capital=True)["label"], "Capitale nationale")
        self.assertEqual(D.badge_for(D.badge_district(dists), capital=False)["label"], "Ville gouvernementale")

    def test_extreme_district_wins_the_badge(self):
        dists = D.evaluate(self.m, area(10_000, s31_33=2200, s22=900))  # utilities LQ 9, 9% of jobs
        self.assertEqual(D.badge_district(dists)["id"], "aqueduct")

    def test_catalog_is_consistent(self):
        for d in D.CATALOG:
            for s in d["naics"]:
                self.assertIn(s, D.SECTORS)
            self.assertEqual(d["icon"], "d-" + d["id"].replace("_", "-"))
            self.assertIn(d["badge"]["id"], {"scientific", "commercial", "industrial", "maritime", "cultural",
                                             "entertainment", "governmental", "utility"})


def good_doc():
    cat = [{"id": d["id"]} for d in D.CATALOG]
    return {
        "version": 1, "rule": {"text": "t", "min_lq": 1.25, "max_per_city": 5},
        "catalog": cat, "industries": {c: {"title": t} for c, t in D.SECTORS.items()},
        "cities": {
            "10100": {"emp": 5000, "top": [{"naics": "52"}], "badge": {"district": "commercial_hub"},
                      "districts": [{"id": "commercial_hub", "lq": 2.0, "emp": 800}]},
            "10200": None,
        },
        "counties": {"0101": {"emp": 100, "districts": [["commercial_hub", 1.5, 30]]}},
    }


class CheckTest(unittest.TestCase):
    def run_check(self, doc):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "cities.json").write_text(json.dumps([{"id": "10100"}, {"id": "10200"}]))
            if doc is not None:
                (Path(tmp) / "districts.json").write_text(json.dumps(doc))
            return D.check(Path(tmp))

    def test_missing_file_is_a_note(self):
        self.assertEqual([lv for lv, _ in self.run_check(None)], ["NOTE"])

    def test_valid(self):
        lines = self.run_check(good_doc())
        self.assertEqual([lv for lv, _ in lines], ["PASS"], lines)

    def test_violations(self):
        cases = {
            "unknown district": lambda d: d["cities"]["10100"]["districts"][0].update(id="nope"),
            "low lq": lambda d: d["cities"]["10100"]["districts"][0].update(lq=1.0),
            "unknown city": lambda d: d["cities"].update({"99999": None}),
            "unknown sector": lambda d: d["cities"]["10100"]["top"][0].update(naics="99"),
            "no jobs": lambda d: d["cities"]["10100"]["districts"][0].update(emp=0),
            "bad county district": lambda d: d["counties"]["0101"]["districts"].append(["nope", 2, 5]),
            "version": lambda d: d.update(version=2),
        }
        for what, change in cases.items():
            doc = copy.deepcopy(good_doc())
            change(doc)
            with self.subTest(what=what):
                self.assertTrue([m for lv, m in self.run_check(doc) if lv == "FAIL"], what)


if __name__ == "__main__":
    unittest.main()
