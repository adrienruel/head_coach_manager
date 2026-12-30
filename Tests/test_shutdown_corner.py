"""Le corner qu'on évite : un coordinateur commence sa progression ailleurs, un bon QB respecte la réputation, un mauvais lance quand même (resolve.shutdown_corner)."""
import os
import random
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import plays2d as P, playbook as PB, resolve as R, roster  # noqa: E402


def targeted(engine, rating, n=260, oc=90):
    """Part des passes où le meilleur corner est le défenseur visé."""
    hit = total = 0
    teams = sorted(roster.load_team("Patriots") and roster._LEAGUE["teams"])
    for i in range(n):
        a, b = random.Random(i).sample(teams, 2)
        off, dfn = R.build_off_unit(roster.load_team(a).fresh(), PB.OFF_PERSONNEL["11"], "pass"), R.build_def_unit(roster.load_team(b).fresh(), PB.DEF_PERSONNEL["nickel"])
        for c in dfn.cb:
            c.a = {**c.a, **{k: 78.0 for k in ("man_coverage", "zone_coverage", "speed", "awareness")}}
        star = dfn.cb[0]
        star.a = {**star.a, **{k: rating for k in ("man_coverage", "zone_coverage", "speed", "awareness")}}
        concept, cov = PB.PASS_CONCEPTS[("slant", "dig", "out", "post")[i % 4]], PB.COVERAGES[("cover_1", "cover_3")[i % 2]]
        args = (off, dfn, concept, cov, PB.BLITZES["none"], None, (None, None), oc, 60, random.Random(i), 60)
        r = R.resolve_pass(*args) if engine == "abstract" else P.pass_2d(*args, formation="shotgun", record=False)
        if r.kind in ("complete", "incomplete", "interception"):
            total += 1
            hit += r.defender is star
    return hit / total


class Shutdown(unittest.TestCase):
    def test_reputation_starts_with_the_very_good_ones(self):
        dfn = R.build_def_unit(roster.load_team("Bears").fresh(), PB.DEF_PERSONNEL["nickel"])
        for c in dfn.cb:
            c.a = {**c.a, **{k: 75.0 for k in ("man_coverage", "zone_coverage", "speed", "awareness")}}
        self.assertEqual(R.shutdown_corner(dfn)[1], 0.0)

    def test_his_reputation_keeps_the_ball_away_in_both_engines(self):
        for engine, n in (("abstract", 400), ("2d", 900)):
            avoided = targeted(engine, 97.0, n)
            with mock.patch.object(R, "FEAR_FROM", 200.0):                      # le même corner, sans réputation
                ignored = targeted(engine, 97.0, n)
            self.assertLess(avoided, 0.75 * ignored, engine)

    def test_a_smart_coach_and_a_smart_quarterback_respect_him(self):
        share = lambda q: sum(R.coach_avoids(1.0, q, random.Random(i)) for i in range(2000)) / 2000      # noqa: E731
        self.assertGreater(share(90), share(50) + 0.3)
        self.assertGreater(R.respect(1.0, 90.0), 0.9)
        self.assertEqual(R.respect(1.0, 55.0), 0.0)


if __name__ == "__main__":
    unittest.main()
