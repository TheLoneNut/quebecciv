"""The MTQ road source keeps the open autoroutes and national routes: active, transitional and under-works segments."""

import unittest

from pipeline.sources import mtq_transport as mtq


def feature(cls="Autoroute", status="A", name="Autoroute Guy-Lafleur", route="00050"):
    return {"properties": {"des_clasf_": cls, "sta_sous_r": status, "nom_sous_r": name, "num_route": route, "dah_cretn": "20260306"},
            "geometry": {"type": "LineString", "coordinates": [[-74.0, 45.5], [-74.1, 45.6]]}}


class RoadsFilterTest(unittest.TestCase):
    def roads(self, *features):
        src = mtq.MtqRoads()
        src.features = lambda: list(features)  # the raw file is not needed
        return src.process()["roads"]

    def test_transitional_and_works_segments_are_kept_closed_ones_are_not(self):
        got = self.roads(feature(status="A"), feature(status="T"), feature(status="R"), feature(status="F"))
        self.assertEqual(len(got), 3)

    def test_ramps_and_other_classes_are_dropped(self):
        got = self.roads(feature(name="Bretelle aut. 50 / Paiement"), feature(cls="Régionale"), feature(cls="Nationale", route="00132"))
        self.assertEqual([(r["class"], r["route"]) for r in got], [(1, 132)])


if __name__ == "__main__":
    unittest.main()
