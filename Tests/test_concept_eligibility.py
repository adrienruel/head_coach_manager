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

    def test_every_concept_has_a_rule_or_is_listed_as_later(self):
        later = {"screens", "play_action", "rollout", "trick_pass", "basic_pass"}       # blocage / backfield à modéliser
        self.assertEqual(set(C.CONCEPTS) - later, set(CE.RULES))

    def test_one_receiver_on_a_side(self):
        r = CE.eligibility(i_form(), "21", "under_center")
        self.assertEqual([o.side for o in r["smash"].options], ["right"])
        self.assertFalse(r["verticals"].eligible)
        self.assertTrue(r["verticals"].reason)
        self.assertFalse(r["mesh"].eligible)                                   # à gauche, seul X, trop écarté

    def test_runs(self):
        r = CE.eligibility(i_form(), "21", "under_center")
        self.assertEqual([o.core for o in r["inside_zone"].options], [{"RB": "carry", "FB": "lead"}] * 2)
        self.assertEqual(r["power"].options[1].core, {"RB": "carry", "Y": "block", "FB": "lead"})
        self.assertTrue(r["option"].eligible)                                  # sous le centre, mais deux backs
        self.assertFalse(r["qb_run"].eligible)
        single = CE.eligibility(doubles(), "11", "shotgun")
        self.assertEqual([o.side for o in single["power"].options], ["right"])   # le TE est à droite
        self.assertEqual([o.side for o in single["counter"].options], ["left"])  # il vient du côté opposé

    def test_empty_backfield(self):
        empty = doubles()[:4] + [Spot("RB", "RB", -1.2, -10.5)]
        r = CE.eligibility(empty, "11", "shotgun")
        for cid in ("inside_zone", "outside_zone", "power", "counter", "draw", "option", "backs", "texas"):
            self.assertFalse(r[cid].eligible, cid)
        self.assertTrue(r["qb_run"].eligible)

    def test_core_and_free_cover_the_five_players(self):
        for concept in CE.eligibility(doubles(), "11", "shotgun").values():
            for o in concept.options:
                self.assertEqual(sorted([*o.core, *o.free]), sorted(s.label for s in doubles()))
                self.assertTrue(set(o.core.values()) <= set(G.ROUTES) | set(CE.ASSIGNMENTS))

    def test_illegal_formation_allows_nothing(self):
        r = CE.eligibility(doubles()[:4], "11", "shotgun")
        self.assertFalse(any(c.eligible for c in r.values()))


if __name__ == "__main__":
    unittest.main()
