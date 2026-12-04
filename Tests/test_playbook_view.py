"""Schémas du playbook (Game/playbook_view.py) : chaque jeu offensif a un schéma complet, sans données de partie.
    python -m unittest Tests.test_playbook_view -v
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from FootballEngine.playbook import PASS_CONCEPTS, RUN_PLAYS  # noqa: E402
from Game import playbook_view as pv  # noqa: E402


class PlaybookDiagrams(unittest.TestCase):
    def test_every_play_has_eleven_players_and_a_category(self):
        cats = {c for c, _ in pv.CATEGORIES}
        for pid in list(RUN_PLAYS) + list(PASS_CONCEPTS):
            d = pv.diagram(pid)
            self.assertEqual(len(d["players"]), 11, pid)
            self.assertIn(pv.category(pid), cats, pid)
            self.assertTrue(d["routes"], pid)

    def test_passes_have_routes_that_go_downfield(self):
        for pid in PASS_CONCEPTS:
            deepest = max(p[1] for r in pv.diagram(pid)["routes"] if r["kind"] == "route" for p in r["pts"])
            self.assertGreater(deepest, 3, pid)

    def test_run_direction_follows_the_play(self):
        mid = pv.G.MID
        left = pv.diagram("inside_left")["routes"][0]["pts"][-1][0]
        right = pv.diagram("inside_right")["routes"][0]["pts"][-1][0]
        self.assertLess(left, mid)       # gauche = à gauche de l'écran
        self.assertGreater(right, mid)


if __name__ == "__main__":
    unittest.main()
