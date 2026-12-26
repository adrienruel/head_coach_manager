"""
Contrôle des fichiers de la ligue (Tests/league_audit.py) et fiches des joueurs sans statistiques ou partis de la ligue.
    python -m unittest Tests.test_league_audit -v
"""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Tests import league_audit  # noqa: E402
from Game import season, views  # noqa: E402


class League(unittest.TestCase):
    def setUp(self):
        self.cwd, self.tmp = os.getcwd(), tempfile.TemporaryDirectory()
        os.chdir(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(os.chdir, self.cwd)
        for d in ("Game", "Rosters", "Players", "Coaches", "Games"):
            os.makedirs(d)
        with open("Game/save.json", "w", encoding="utf-8") as f:
            json.dump({"year": 2030, "phase": "resign", "team": "A"}, f)
        ids = [f"PLY{i}" for i in range(4)]
        pd.DataFrame({"player_id": ids, "name": [f"N{i}" for i in range(4)], "position": "QB", "age": 25, "grade": 70.0}).to_csv("Players/all_players_ratings.csv", index=False)
        pd.DataFrame({"team": [0, 0, 1], "player": ids[:3], "contract": 2}).to_csv("Rosters/roster_table.csv", index=False)
        pd.DataFrame({"Team": [0, 0, 1, 1], "Player": ids[:3] + ["DEAD_PLY9"], "Offer": 1000000}).to_csv("Rosters/contracts.csv", index=False)

    def test_a_sound_league_has_nothing_to_report(self):
        self.assertEqual(league_audit.audit("."), [])

    def test_it_sees_a_player_on_two_rosters_and_a_missing_contract(self):
        pd.DataFrame({"team": [0, 1, 1], "player": ["PLY0", "PLY0", "PLY2"], "contract": 2}).to_csv("Rosters/roster_table.csv", index=False)
        text = " ".join(league_audit.audit("."))
        self.assertIn("two rosters", text)
        self.assertIn("without a contract", text)
        self.assertIn("without a player", text)

    def test_a_player_who_left_opens_his_career(self):
        pd.DataFrame({"player_id": ["PLY77"], "name": ["OLD Sam"], "position": ["CB"]}).to_csv("Players/retired_players.csv", index=False)
        self.assertEqual(views.player_detail({"phase": "season", "team": "A"}, "PLY77"), {"retired": True, "id": "PLY77"})
        with mock.patch("Game.hall_of_fame.induction_year", return_value=None), mock.patch("Game.hall_of_fame.honor_years", return_value=([], [])):
            sheet = season.player_career_sheet({}, "PLY77")
            self.assertEqual((sheet["name"], sheet["years"], sheet["retired"]), ("OLD Sam", [], True))
            with self.assertRaises(ValueError):
                season.player_career_sheet({}, "PLY_NOBODY")


if __name__ == "__main__":
    unittest.main()
