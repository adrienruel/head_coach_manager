"""Records de la ligue et Hall of Fame (Game/records.py)."""
import os
import sys
import unittest

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from Game import records  # noqa: E402
from Game.stats import COUNTING  # noqa: E402


def game(pid, name, pos, **stats):
    row = {"player_id": pid, "name": name, "team": "A", "position": pos, **{c: 0 for c in COUNTING}}
    row.update(stats)
    return row


class Records(unittest.TestCase):
    def setUp(self):
        y1 = pd.DataFrame([game("Q1", "Star", "QB", pass_yds=5000, pass_td=45), game("Q2", "Other", "QB", pass_yds=3000, pass_td=20)])
        y2 = pd.DataFrame([game("Q1", "Star", "QB", pass_yds=4800, pass_td=40), game("R1", "Back", "RB", rush_yds=1500, rush_td=12)])
        self.table = records.season_table({2028: y1, 2029: y2})

    def test_best_single_seasons(self):
        recs = records.season_records(self.table, n=2)
        self.assertEqual(recs["Yards à la passe"][0]["value"], 5000)
        self.assertEqual(recs["Yards à la passe"][0]["year"], 2028)
        self.assertEqual(recs["Yards à la course"][0]["name"], "Back")
        self.assertNotIn("Interceptions", recs.get("Interceptions", [{}])[0] if recs.get("Interceptions") else {})

    def test_career_adds_seasons_and_hall_of_fame_needs_retirement(self):
        career = records.career_table(self.table)
        star = career[career["player_id"] == "Q1"].iloc[0]
        self.assertEqual(star["seasons"], 2)
        self.assertEqual(star["pass_yds"], 9800)
        low = records.hall_of_fame(career, ["Q1"], threshold=100)
        self.assertEqual([x["player_id"] for x in low], ["Q1"])
        self.assertEqual(records.hall_of_fame(career, [], threshold=100), [])           # pas retraité
        self.assertEqual(records.hall_of_fame(career, ["Q2"], threshold=1000), [])      # carrière trop courte

    def test_player_career_sheet_lists_seasons_and_totals(self):
        sheet = records.player_career(self.table, "Q1")
        self.assertEqual(sheet["seasons"], 2)
        self.assertEqual([y["year"] for y in sheet["years"]], [2028, 2029])
        self.assertEqual(sheet["totals"]["pass_yds"], 9800)
        self.assertIn("pass_yds", sheet["columns"])
        self.assertNotIn("rush_yds", sheet["columns"])                    # statistiques jamais enregistrées : colonnes masquées
        self.assertIsNone(records.player_career(self.table, "UNKNOWN"))


if __name__ == "__main__":
    unittest.main()
