"""Banc de test d'un jeu (moteur 2D).
    python -m unittest Tests.test_play_lab -v
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import geometry as G, play_lab as L  # noqa: E402


class Lab(unittest.TestCase):
    def test_every_supported_play_has_a_look(self):
        for play in L.supported():
            L._look(play)

    def test_same_draws_give_same_values(self):
        for play in ("slant", "inside_center"):
            self.assertEqual(L.sample(play, ("cover_3", "none"), 8), L.sample(play, ("cover_3", "none"), 8))

    def test_variant_changes_outcomes_then_restores(self):
        before = dict(G.CONCEPT_ROUTES["slant"])
        base = L.sample("slant", ("cover_3", "none"), 40)
        with L.variant("slant", {"Z": "go", "SL": "corner", "Y": "seam"}):
            self.assertNotEqual(L.sample("slant", ("cover_3", "none"), 40), base)
        self.assertEqual(G.CONCEPT_ROUTES["slant"], before)

    def test_verdict(self):
        self.assertEqual(L.verdict("pass", 8.0, 3.5), "too_strong")
        self.assertEqual(L.verdict("run", 2.0, 0.5), "bad")
        self.assertEqual(L.verdict("run", 6.0, 0.5), "ok")

    def test_variant_refuses_unknown_route(self):
        with self.assertRaises(ValueError):
            with L.variant("slant", {"Z": "teleport"}):
                pass


if __name__ == "__main__":
    unittest.main()
