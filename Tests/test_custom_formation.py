"""Formations créées par le joueur : légalité, éligibilité, numérotation.
    python -m unittest Tests.test_custom_formation -v
"""
import os
import sys
import unittest
from types import SimpleNamespace

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import custom_formation as CF, geometry as G, playbook as PB  # noqa: E402
from FootballEngine.custom_formation import Spot  # noqa: E402


def doubles():
    return [Spot("X", "WR", -0.4, 15.0), Spot("SL", "WR", -1.2, 8.5), Spot("Y", "TE", -1.0, -6.4),
            Spot("Z", "WR", -1.2, -15.0), Spot("RB", "RB", -5.2, -1.8)]


def moved(label, dx, dy):
    return [Spot(s.label, s.group, dx, dy) if s.label == label else s for s in doubles()]


class Legality(unittest.TestCase):
    def assertRefused(self, spots, text, personnel="11"):
        errors = CF.validate(spots, personnel, "shotgun").errors
        self.assertTrue(any(text in e for e in errors), errors)

    def test_legal_formation(self):
        r = CF.validate(doubles(), "11", "shotgun")
        self.assertEqual(r.errors, [])
        self.assertEqual(r.covered, [])
        self.assertEqual(r.numbers, {"left": ["X", "SL"], "right": ["Z", "Y"]})
        self.assertEqual(r.backs, ["RB"])

    def test_refusals(self):
        self.assertRefused(moved("X", 8.0, 15.0), "offside")
        self.assertRefused(moved("X", -1.1, 15.0), "neither")
        self.assertRefused(moved("X", -0.4, 200.0), "out of bounds")
        self.assertRefused(moved("SL", -1.2, -15.0), "overlaps")
        self.assertRefused(moved("Y", -0.8, -2.0), "inside the tackles")
        self.assertRefused(moved("X", -1.6, 15.0), "no eligible end on the left")
        self.assertRefused(moved("X", float("nan"), 15.0), "not a number")
        self.assertRefused(doubles() + [Spot("W", "WR", -1.2, 3.0)], "5 players")
        self.assertRefused(doubles(), "needs", personnel="12")

    def test_covered_receiver_is_legal_but_not_eligible(self):
        r = CF.validate(moved("SL", -0.4, 8.5), "11", "shotgun")
        self.assertTrue(r.legal, r.errors)
        self.assertEqual(r.covered, ["SL"])
        self.assertNotIn("SL", r.eligible)
        self.assertEqual(r.numbers["left"], ["X"])


class BuiltInFormations(unittest.TestCase):
    """Les formations écrites à la main doivent passer le même contrôle que celles du joueur."""

    def test_all_pass(self):
        mk = lambda n: [SimpleNamespace() for _ in range(n)]  # noqa: E731
        problems = []
        for key, f in PB.FORMATIONS.items():
            for code, p in PB.OFF_PERSONNEL.items():
                if code not in PB.STANDARD_PERSONNEL or not any(PB.formation_allowed(key, code, k) for k in ("run", "pass")):
                    continue
                unit = SimpleNamespace(ol=mk(5), qb=SimpleNamespace(), rbs=mk(p.rb), tes=mk(p.te), wrs=mk(p.wr))
                slots = G.offense_alignment(unit, key, 30.0, G.MID)
                spots = [Spot(s.label, s.group, round(s.x - 30.0, 2), round(s.y - G.MID, 2)) for s in slots if s.group not in ("OL", "QB")]
                errors = CF.validate(spots, code, f["snap"]).errors
                if errors:
                    problems.append(f"{key} {code}: {'; '.join(errors)}")
        self.assertEqual(problems, [], "\n" + "\n".join(problems))


if __name__ == "__main__":
    unittest.main()
