"""Concepts permis par une formation.
    python -m unittest Tests.test_concept_eligibility -v
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import concept_eligibility as CE, concepts as C, geometry as G  # noqa: E402
from FootballEngine.custom_formation import Spot  # noqa: E402
from FootballEngine.playbook import PASS_CONCEPTS  # noqa: E402


def doubles():
    return [Spot("X", "WR", -0.4, 15.0), Spot("SL", "WR", -1.2, 8.5), Spot("Y", "TE", -1.0, -6.4),
            Spot("Z", "WR", -1.2, -15.0), Spot("RB", "RB", -5.2, -1.8)]


def i_form():      # deux backs, un seul receveur d'un côté
    return [Spot("X", "WR", -0.4, 15.0), Spot("Y", "TE", -1.0, -6.4), Spot("Z", "WR", -1.2, -15.0),
            Spot("RB", "RB", -7.0, 0.0), Spot("FB", "RB", -4.5, 0.0)]


class Concepts(unittest.TestCase):
    def test_doubles(self):
        r = CE.eligibility(doubles(), "11", "shotgun")
        self.assertEqual(r["mesh"].options[0].core, {"SL": "drag", "Y": "drag"})
        self.assertEqual([o.side for o in r["smash"].options], ["left", "right"])
        self.assertEqual(r["smash"].options[0].core, {"X": "hitch", "SL": "corner"})
        self.assertEqual([(o.side, o.core) for o in r["stick"].options], [("right", {"Y": "stick", "RB": "flat"})])
        self.assertEqual(r["verticals"].options[0].core, {"X": "go", "Z": "go", "Y": "seam", "SL": "seam"})

    def test_every_pass_concept_has_a_rule_or_is_listed_as_later(self):
        later = {"screens", "play_action", "rollout", "trick_pass", "basic_pass"}       # blocage / backfield à modéliser
        passes = {c.id for c in C.CONCEPTS.values() if any(p in PASS_CONCEPTS for p in c.plays)}
        self.assertEqual(passes - later, set(CE.RULES))

    def test_one_receiver_on_a_side(self):
        r = CE.eligibility(i_form(), "21", "under_center")
        self.assertEqual([o.side for o in r["smash"].options], ["right"])
        self.assertFalse(r["verticals"].eligible)
        self.assertTrue(r["verticals"].reason)
        self.assertFalse(r["mesh"].eligible)                                   # à gauche, seul X, trop écarté

    def test_core_and_free_cover_the_five_players(self):
        for concept in CE.eligibility(doubles(), "11", "shotgun").values():
            for o in concept.options:
                self.assertEqual(sorted([*o.core, *o.free]), sorted(s.label for s in doubles()))
                self.assertTrue(set(o.core.values()) <= set(G.ROUTES))

    def test_illegal_formation_allows_nothing(self):
        r = CE.eligibility(doubles()[:4], "11", "shotgun")
        self.assertFalse(any(c.eligible for c in r.values()))


if __name__ == "__main__":
    unittest.main()
