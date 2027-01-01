"""
Écrans du moteur 2D : le QB lance vers l'avant, le receveur est derrière la ligne, un convoi devant lui.
    python -m unittest Tests.test_screens -v
"""
import os
import random
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import playbook as PB, plays2d as P, resolve as R, roster  # noqa: E402

LOS = 40.0


class Screens(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        a, b = roster.load_team("Bears").fresh(), roster.load_team("Chiefs").fresh()
        off, dfn = R.build_off_unit(a, PB.OFF_PERSONNEL["11"], "pass"), R.build_def_unit(b, PB.DEF_PERSONNEL["nickel"])
        cls.seen = {}
        for play in ("screen", "slip_screen", "middle_screen", "tunnel_screen", "bubble_screen"):
            for form in ("shotgun", "under_center", "pistol"):
                for seed in range(25):
                    r = P.pass_2d(off, dfn, PB.PASS_CONCEPTS[play], PB.COVERAGES["cover_3"], PB.BLITZES["none"], None, (None, None), 70, 70, random.Random(seed), 60, formation=form)
                    m = {x["type"]: x for x in r.trace["marks"]}
                    if "throw" in m and "catch" in m:
                        cls.seen.setdefault((play, form), []).append(cls.read(r.trace, m))

    @staticmethod
    def read(t, m):
        sc = t["scale"]
        q = next(i for i, p in enumerate(t["players"]) if p["group"] == "QB")
        i, j = round(m["throw"]["t"] / t["dt"]), round(m["catch"]["t"] / t["dt"])
        at = lambda k, f: (t["frames"][f][2 * k] / sc, t["frames"][f][2 * k + 1] / sc)      # noqa: E731
        ball = t["ball"][j][0] / sc, t["ball"][j][1] / sc
        convoy = sum(1 for k, p in enumerate(t["players"]) if p["group"] == "OL" and at(k, j)[0] > ball[0] + 0.5 and abs(at(k, j)[1] - ball[1]) < 9)
        return ball[0] - at(q, i)[0], ball[0] - LOS, convoy

    def test_never_thrown_behind_the_quarterback(self):
        for key, plays in self.seen.items():
            self.assertGreater(len(plays), 10, key)
            self.assertGreater(min(p[0] for p in plays), -0.5, key)          # sur 400 tirages, 3 % arrivent à moins d'un yard devant lui : jamais derrière
            self.assertLess(sum(p[0] <= 0.9 for p in plays) / len(plays), 0.1, key)

    def test_caught_around_the_line_of_scrimmage(self):
        for key, plays in self.seen.items():
            self.assertTrue(-3.5 < sum(p[1] for p in plays) / len(plays) < 1.5, key)

    def test_linemen_lead_the_way_for_the_back(self):
        for play in ("slip_screen", "middle_screen"):
            for form in ("shotgun", "pistol"):
                plays = self.seen[play, form]
                self.assertGreater(sum(p[2] for p in plays) / len(plays), 1.1, (play, form))


if __name__ == "__main__":
    unittest.main()
