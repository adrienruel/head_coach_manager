"""Scénarios de départ (Game/scenarios.py) : objectifs, blessure du QB, effets sur les notes."""
import os
import sys
import tempfile
import unittest

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from Game import engine, scenarios  # noqa: E402
from Players.players_progression import compute_grades  # noqa: E402


def entry(stage):
    return {"stage": stage}


class Objectives(unittest.TestCase):
    def sc(self, id_):
        return {"scenario": {"id": id_, "seasons_left": scenarios.SCENARIOS[id_]["seasons"], "titles": 0, "playoffs": 0, "done": None}}

    def test_three_peat_needs_three_titles_in_a_row(self):
        save = self.sc("three_peat")
        for _ in range(3):
            scenarios.after_season(save, entry("Champion"))
        self.assertEqual(save["scenario"]["done"], "won")

    def test_three_peat_is_lost_on_the_first_miss(self):
        save = self.sc("three_peat")
        scenarios.after_season(save, entry("Champion"))
        scenarios.after_season(save, entry("Éliminé en Divisional"))
        self.assertEqual(save["scenario"]["done"], "lost")

    def test_rebuild_is_won_by_one_playoff_run_and_lost_after_three_seasons(self):
        save = self.sc("rebuild")
        scenarios.after_season(save, entry("Non qualifié"))
        self.assertIsNone(save["scenario"]["done"])
        scenarios.after_season(save, entry("Éliminé au Wild Card"))
        self.assertEqual(save["scenario"]["done"], "won")
        save = self.sc("rebuild")
        for _ in range(3):
            scenarios.after_season(save, entry("Non qualifié"))
        self.assertEqual(save["scenario"]["done"], "lost")

    def test_standard_has_no_objective(self):
        self.assertIsNone(scenarios.progress_view({"scenario": {"id": "standard"}}))
        self.assertEqual(scenarios.owner_expected({"scenario": {"id": "three_peat"}}, 8.0), 13.5)


class Effects(unittest.TestCase):
    def setUp(self):
        self._cwd = os.getcwd()
        self.tmp = tempfile.TemporaryDirectory()
        os.chdir(self.tmp.name)
        os.makedirs("Players")
        os.makedirs("Rosters")
        os.makedirs("Game")
        pd.DataFrame({"player_id": ["Q1", "Q2", "W1"], "name": ["Qa", "Qb", "Wa"], "position": ["QB", "QB", "WR"],
                      "grade": [80.0, 70.0, 75.0]}).to_csv("Players/all_players_ratings.csv", index=False)
        pd.DataFrame({"team": [0, 0, 0], "player": ["Q1", "Q2", "W1"], "contract": [2, 2, 2]}).to_csv("Rosters/roster_table.csv", index=False)

    def tearDown(self):
        os.chdir(self._cwd)
        self.tmp.cleanup()

    def test_qb_out_injures_the_best_quarterback_after_week_3_only_once(self):
        save = {"scenario": {"id": "qb_out"}, "team_index": 0}
        scenarios._qb_out_hook(save, 2)
        self.assertNotIn("event", save["scenario"])
        scenarios._qb_out_hook(save, 3)
        status = pd.read_csv("Players/player_status.csv").set_index("player_id")
        self.assertGreaterEqual(status.loc["Q1", "injured_weeks"], 17)
        self.assertNotIn("Q2", status.index[status["injured_weeks"] > 0])
        self.assertIn("Qa", save["scenario"]["event"])

    def test_shift_players_moves_only_the_chosen_players_attributes(self):
        df = pd.DataFrame({"player_id": ["A", "B"], "position": ["QB", "QB"], "awareness": [80.0, 80.0], "speed": [10.0, 80.0]})
        wbp = {"QB": pd.Series({"awareness": 1.0, "speed": 1.0})}
        out = scenarios.shift_players(df, {"A"}, -9, ["awareness", "speed"], compute_grades, wbp)
        self.assertEqual(out.loc[0, "awareness"], 71)
        self.assertEqual(out.loc[0, "speed"], 10)          # attribut non applicable : inchangé
        self.assertEqual(out.loc[1, "awareness"], 80)



class TeamChoice(unittest.TestCase):
    strengths = {"A": 70.0, "B": 80.0, "C": 60.0}

    def test_each_scenario_imposes_its_team(self):
        self.assertEqual(scenarios.pick_team("rebuild", self.strengths), "C")
        self.assertEqual(scenarios.pick_team("qb_out", self.strengths), "B")
        self.assertEqual(scenarios.pick_team("three_peat", self.strengths, champion="A"), "A")
        self.assertEqual(scenarios.pick_team("three_peat", self.strengths), "B")

    def test_listing_hides_free_play_and_names_the_preset(self):
        ids = [x["id"] for x in scenarios.listing()]
        self.assertNotIn("standard", ids)
        self.assertEqual(scenarios.preset_name("qb_out"), "scenario_qb_out")

if __name__ == "__main__":
    unittest.main()
