"""
Plaquages montrés (trace du moteur 2D) : comment le porteur est pris, yards poussés image par image, et rien de tout cela ne change le match.
    python -m unittest Tests.test_tackles_shown -v
"""
import math
import os
import random
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import playbook as PB, plays2d as P, resolve as R, roster  # noqa: E402


def runs(record, n=250):
    a, b = roster.load_team("Bears").fresh(), roster.load_team("Chiefs").fresh()
    off, dfn = R.build_off_unit(a, PB.OFF_PERSONNEL["11"], "run"), R.build_def_unit(b, PB.DEF_PERSONNEL["nickel"])
    out = []
    for seed in range(n):
        out.append(P.run_2d(off, dfn, PB.RUN_PLAYS[("inside_center", "outside_right")[seed % 2]], PB.COVERAGES["cover_3"], None, 70, 70, random.Random(seed), los=40.0, record=record))
    return out


class ShownTackles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.shown = runs(True)
        cls.contacts = [(r.trace, m) for r in cls.shown for m in r.trace["marks"] if m["type"] == "contact"]

    def test_showing_changes_nothing(self):
        self.assertEqual([r.yards for r in self.shown], [r.yards for r in runs(False)])

    def test_several_kinds(self):
        kinds = [m["how"] for _, m in self.contacts]
        self.assertTrue({"wrap", "hit", "legs"} <= set(kinds) <= {"wrap", "hit", "legs", "side", "back"})
        self.assertLess(max(kinds.count(k) for k in set(kinds)) / len(kinds), 0.75)

    def test_yards_after_contact_are_fought_for(self):
        """Il avance à moins de 7,5 yards par seconde avec quelqu'un sur le dos, et personne ne se téléporte."""
        seen = 0
        for t, m in self.contacts:
            sc, dt = t["scale"], t["dt"]
            k0 = round(m["t"] / dt)
            for i in range(len(t["players"])):
                for a, b in zip(t["frames"][k0:], t["frames"][k0 + 1:]):
                    self.assertLess(math.dist(a[2 * i:2 * i + 2], b[2 * i:2 * i + 2]) / sc / dt, 12.0)
            if m["push"] >= 2:
                seen += 1
                xs = [b[0] / sc for b in t["ball"][k0:]]
                self.assertLess(max(b - a for a, b in zip(xs, xs[1:])) / dt, 7.5)
        self.assertGreater(seen, 20)


if __name__ == "__main__":
    unittest.main()
