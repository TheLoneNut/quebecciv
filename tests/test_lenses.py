"""Census lenses: formulas, spreading over hexes, and consistency with the census source's topics."""

import json
import tempfile
import unittest
from pathlib import Path

from pipeline.build import lenses
from pipeline.sources import statcan_census_cd as cd


def record(**kw):
    base = {
        "age.median_age": 41.2,
        "immigration.immigrants": 200.0, "immigration.total": 1000.0,
        "visible_minority.minority": 150.0, "visible_minority.total": 1000.0,
        "indigenous.indigenous": 30.0, "indigenous.total": 1000.0,
        "language.french": 700.0, "language.english": 100.0, "language.bilingual": 400.0, "language.total": 1000.0,
        "income.median_income": 70000.0, "lowincome.prevalence": 12.5,
        "education.bachelor": 300.0, "education.total": 1000.0,
        "tenure.owner": 600.0, "tenure.total": 1000.0,
        "religion.catholic": 500.0, "religion.none": 300.0, "religion.total": 1000.0,
    }
    return {**base, **kw}


class FormulaTest(unittest.TestCase):
    def test_shares_are_fractions(self):
        r = record()
        got = {lid: f(r) for lid, (f, _) in lenses.COUNTY_LENSES.items()}
        self.assertAlmostEqual(got["immigrants"], 0.2)
        self.assertAlmostEqual(got["french"], 0.7)
        self.assertAlmostEqual(got["bilingual"], 0.4)
        self.assertAlmostEqual(got["lowincome"], 0.125)  # a percentage in the table, a fraction on the map
        self.assertAlmostEqual(got["homeownership"], 0.6)
        self.assertEqual(got["income"], 70000.0)
        self.assertEqual(got["median_age"], 41.2)

    def test_missing_cell_is_null_not_zero(self):
        r = record(**{"immigration.immigrants": None})
        self.assertIsNone(lenses.COUNTY_LENSES["immigrants"][0](r))
        self.assertIsNone(lenses.COUNTY_LENSES["income"][0]({}))

    def test_zero_denominator_is_null(self):
        self.assertIsNone(lenses.ratio({"a": 1, "b": 0}, ["a"], "b"))

    def test_every_lens_key_is_a_measure_of_the_source(self):
        keys = lenses.census_keys()
        self.assertGreater(len(keys), 15)
        known = {f"{t}.{m}" for t, s in cd.TOPICS.items() for m in s["measures"]}
        self.assertLessEqual(keys, known)

    def test_the_home_lens_is_complete_and_in_a_known_group(self):
        for field in ("group", "name", "icon", "emoji", "unit", "format", "scale", "higher_is", "ramp", "description"):
            self.assertIn(field, lenses.HOME_LENS)
        self.assertIn(lenses.HOME_LENS["group"], {g["id"] for g in lenses.GROUPS})

    def test_lens_metadata_is_complete(self):
        groups = {g["id"] for g in lenses.GROUPS}
        for lid, (_, m) in lenses.COUNTY_LENSES.items():
            for field in ("group", "name", "icon", "emoji", "unit", "format", "scale", "higher_is", "ramp", "description"):
                self.assertIn(field, m, f"{lid} lacks {field}")
            self.assertIn(m["group"], groups)
            self.assertEqual(len(m["ramp"]), 6)


class SpreadTest(unittest.TestCase):
    def test_weighted_mean_ignores_null_parts(self):
        weights = [[(0, 100.0), (1, 300.0)], [(1, 50.0)], [], [(2, 10.0)]]
        out = lenses.spread(weights, [10.0, 20.0, None], 1)
        self.assertEqual(out, [17.5, 20.0, None, None])


class DomainTest(unittest.TestCase):
    def test_nice_rounds_outward(self):
        self.assertEqual(lenses.nice(1234, True), 1300)
        self.assertEqual(lenses.nice(1234, False), 1200)

    def test_log_domain_skips_zero(self):
        d = lenses.percentile_domain([0, 0, 1, 10, 100, 1000, None], True)
        self.assertGreater(d[0], 0)

    def test_empty_is_none(self):
        self.assertIsNone(lenses.percentile_domain([None, None], False))


class CensusSourceTest(unittest.TestCase):
    MEMBERS = [
        {"memberId": 1, "memberNameEn": "Canada", "classificationCode": "01", "parentMemberId": None},
        {"memberId": 2, "memberNameEn": "Quebec", "classificationCode": "24", "parentMemberId": 1},
        {"memberId": 3, "memberNameEn": "Le Rocher-Percé", "classificationCode": "2402", "parentMemberId": 2},
        {"memberId": 4, "memberNameEn": "Montréal", "classificationCode": "2466", "parentMemberId": 2},
        {"memberId": 5, "memberNameEn": "Ottawa", "classificationCode": "3506", "parentMemberId": 6},
    ]

    def test_divisions_are_the_children_of_quebec(self):
        self.assertEqual(sorted(cd.divisions(self.MEMBERS)), ["2402", "2466"])

    def test_member_by_name_and_prefix(self):
        m = [{"memberId": 1, "memberNameEn": "Bachelor’s degree or higher"},
             {"memberId": 2, "memberNameEn": "Median household total income (2020) ($)"}]
        self.assertEqual(cd.find_member(m, "Bachelor's degree or higher")["memberId"], 1)  # curly apostrophe is normalised
        self.assertEqual(cd.find_member(m, "~Median household total income (2020)")["memberId"], 2)
        with self.assertRaises(ValueError):
            cd.find_member(m, "Master's degree")


class CheckTest(unittest.TestCase):
    def doc(self):
        out = []
        for lid in ["density", *lenses.COUNTY_LENSES, "home", "faith", "faith_tradition", "cellular", *lenses.LAND_LENSES]:
            fmt = "int" if lid in ("density", "median_age", "income", "home") else "pct"
            out.append({"id": lid, "format": fmt, "values": [None, 0.5, 0.25, 0.75]})
        return {"lenses": out}

    def run_check(self, doc):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "lenses.json").write_text(json.dumps(doc), encoding="utf-8")
            return lenses.check(d)

    def test_complete_file_passes(self):
        res = self.run_check(self.doc())
        self.assertTrue(all(s == "PASS" for s, _ in res), res)

    def test_missing_lens_is_a_note(self):
        doc = self.doc()
        doc["lenses"] = [l for l in doc["lenses"] if l["id"] != "french"]
        self.assertTrue(any(s == "NOTE" and "french" in m for s, m in self.run_check(doc)))

    def test_share_out_of_range_fails(self):
        doc = self.doc()
        for l in doc["lenses"]:
            if l["id"] == "french":
                l["values"] = [None, 1.5]
        self.assertTrue(any(s == "FAIL" for s, _ in self.run_check(doc)))


if __name__ == "__main__":
    unittest.main()
