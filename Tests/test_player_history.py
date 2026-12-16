"""Historique saison par saison de la fiche joueur : colonnes utiles, comparaison avec le poste, note de fin de saison, distinctions, totaux."""
import os
import sys
import unittest

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Game import career_stats, stats as game_stats  # noqa: E402


def table():
    rows = []
    for year, yds, perf in ((2028, 3800, 58.0), (2029, 3100, 49.0)):
        rows.append({"player_id": "q1", "name": "A", "team": "Bears", "position": "QB", "year": year, "games": 16, "perf": perf, "pass_yds": yds, "pass_td": 25, "pass_att": 500, "pass_cmp": 320})
    for pid, perf in (("q2", 52.0), ("q3", 50.0)):
        rows.append({"player_id": pid, "name": pid, "team": "Lions", "position": "QB", "year": 2029, "games": 16, "perf": perf, "pass_yds": 3500, "pass_td": 20, "pass_att": 480, "pass_cmp": 300})
    df = pd.DataFrame(rows)
    for c in game_stats.COUNTING:
        if c not in df.columns:
            df[c] = 0
    return df


class History(unittest.TestCase):
    def test_rows_are_ordered_and_compared_with_the_position(self):
        h = career_stats.player_history(table(), "q1", pd.DataFrame({"player_id": ["q1"], "year": [2028], "grade": [81.0]}), {2028: ["Pro Bowl"]})
        self.assertEqual([r["year"] for r in h["rows"]], [2028, 2029])
        self.assertEqual(h["rows"][0]["grade"], 81.0)
        self.assertEqual(h["rows"][0]["honors"], ["Pro Bowl"])
        self.assertIsNone(h["rows"][1]["grade"])
        self.assertEqual(h["rows"][1]["peer_perf"], 50.3)       # moyenne des titulaires QB 2029 (q1, q2, q3)
        self.assertEqual(h["totals"]["pass_yds"], 6900)
        self.assertIn("pass_yds", h["columns"])
        self.assertNotIn("rush_yds", h["columns"])                 # colonnes toujours à zéro retirées

    def test_unknown_player_has_no_history(self):
        self.assertIsNone(career_stats.player_history(table(), "zz"))


if __name__ == "__main__":
    unittest.main()
