"""
Couvertures appelées par l'IA : variées contre une attaque ordinaire, adaptées contre une attaque qui abuse d'une profondeur.
    python -m unittest Tests.test_coverage_variety -v
"""
import collections
import os
import random
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import ai as A  # noqa: E402
from FootballEngine.roster import Coach  # noqa: E402
from FootballEngine.playbook import COVERAGES  # noqa: E402

CALLS = 3000


def shares(depths, scheme="Multiple (Hybrid)"):
    """Part de chaque couverture sur des 1re et 10 contre une attaque dont on a déjà vu 200 passes réparties selon `depths`."""
    dc, hc, oc = Coach(scheme=scheme, gameplanning=80.0), Coach(), Coach()
    tend = A.Tendencies()
    for d, share in depths.items():
        tend.depth["them"][d] = int(200 * share)
    ai = A.DefenseAI(dc, hc, random.Random(4))
    state = A.State(quarter=1, clock=600, down=1, distance=10, yard_line=35, diff=0)
    seen = collections.Counter(ai.call(state, "11", tend, "them", oc).coverage for _ in range(CALLS))
    return {c: n / CALLS for c, n in seen.items()}


class Variety(unittest.TestCase):
    def test_an_ordinary_offense_changes_nothing(self):
        for c in COVERAGES.values():
            self.assertAlmostEqual(A.depth_fit(c, A.DEPTH_NORMAL), 0.0)

    def test_no_coverage_takes_over_against_an_ordinary_offense(self):
        s = shares(A.DEPTH_NORMAL)
        self.assertLess(max(s.values()), 0.40, s)
        self.assertGreaterEqual(sum(v > 0.05 for v in s.values()), 5, s)

    def test_a_deep_passing_offense_is_answered(self):
        normal, deep = shares(A.DEPTH_NORMAL), shares({"short": 0.10, "intermediate": 0.30, "deep": 0.60})
        self.assertGreater(deep["cover_4"], normal["cover_4"] + 0.20)            # mesuré : 32 % -> 56 %
        self.assertLess(deep.get("man", 0.0), normal["man"])

    def test_a_short_passing_offense_gets_fewer_soft_coverages(self):
        normal, short = shares(A.DEPTH_NORMAL), shares({"short": 0.70, "intermediate": 0.25, "deep": 0.05})
        self.assertLess(short["cover_4"], normal["cover_4"])
        self.assertGreater(short["cover_2"], normal["cover_2"])


if __name__ == "__main__":
    unittest.main()
