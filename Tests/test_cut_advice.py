"""Conseils de coupe : une case vide (joueur sans suivi de blessure) ne fait pas tomber l'écran. python -m unittest Tests.test_cut_advice"""
import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from Game import cut_advice  # noqa: E402


class EmptyCells(unittest.TestCase):
    def test_players_without_an_injury_record(self):
        row = lambda i, **k: {"player_id": f"p{i}", "name": f"P{i}", "position": "WR", "age": 25, "grade": 80.0 - i, "final": None, "potential": 80.0, "salary": 1e6,      # noqa: E731
                              "dead_if_cut": 0.0, "flag": None, "injured_weeks": 0, **k}
        rows = [row(i) for i in range(8)] + [row(8, injured_weeks=None, age=None), row(9, injured_weeks=7)]
        with mock.patch.object(cut_advice.views, "roster_view", lambda save: rows), mock.patch.object(cut_advice, "limit_for", lambda save: 8):
            out = cut_advice.advice({"team": "Bears"})
        self.assertEqual((out["size"], out["over"]), (10, 2))
        self.assertTrue(any("still injured for 7 weeks" in r for s in out["suggestions"] for r in s["reasons"]))


if __name__ == "__main__":
    unittest.main()
