"""
Tests de la composition (depth chart) : le moteur de match aligne les joueurs choisis par l'entraîneur, sinon les meilleurs.
    python -m unittest Tests.test_depth_chart -v
"""
import os
import sys
import tempfile
import unittest

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import MatchEngine.match_engine as ME  # noqa: E402
from Game import views  # noqa: E402

POSITIONS = {"QB": 3, "RB": 3, "WR": 5, "TE": 3, "OL": 8, "DL": 6, "LB": 5, "CB": 5, "S": 4, "K": 1, "P": 1}


def roster(team="A"):
    rows = []
    for pos, n in POSITIONS.items():
        for k in range(n):
            rows.append({"Team": team, "name": f"{team}-{pos}{k}", "player_id": f"{team}-{pos}{k}", "position": pos, "grade": 90.0 - 5 * k})
    return pd.DataFrame(rows)


class InTemp(unittest.TestCase):
    def setUp(self):
        self._cwd = os.getcwd()
        self.tmp = tempfile.TemporaryDirectory()
        os.chdir(self.tmp.name)
        os.makedirs("Rosters")
        pd.concat([roster("A"), roster("B")]).to_csv("Rosters/full_roster.csv", index=False)
        ME.DataLoader.clear_cache()

    def tearDown(self):
        ME.DataLoader.clear_cache()
        os.chdir(self._cwd)
        self.tmp.cleanup()

    def write_depth(self, rows):
        pd.DataFrame(rows, columns=["team", "position", "rank", "player_id"]).to_csv("Rosters/depth_chart.csv", index=False)
        ME.DataLoader.clear_cache()

    def names(self, team="A", offense=True, personnel=11):
        return TeamGrader().get_on_field_rows(team, offense, personnel)["name"].tolist()


TeamGrader = ME.TeamGrader


class OnField(InTemp):
    def test_best_players_play_by_default(self):
        names = self.names()
        self.assertIn("A-QB0", names)
        self.assertEqual(sum(n.startswith("A-WR") for n in names), 3)
        self.assertEqual({"A-WR0", "A-WR1", "A-WR2"}, {n for n in names if "WR" in n})

    def test_chosen_starter_replaces_the_best_player(self):
        self.write_depth([("A", "QB", 0, "A-QB2"), ("A", "QB", 1, "A-QB0")])
        names = self.names()
        self.assertIn("A-QB2", names)
        self.assertNotIn("A-QB0", names)

    def test_partial_order_completes_with_best_players(self):
        self.write_depth([("A", "WR", 0, "A-WR4")])
        wr = {n for n in self.names() if "WR" in n}
        self.assertEqual(wr, {"A-WR4", "A-WR0", "A-WR1"})                 # le choisi, puis les meilleurs

    def test_order_is_respected_for_several_slots(self):
        self.write_depth([("A", "OL", i, f"A-OL{7 - i}") for i in range(8)])
        ol = [n for n in self.names() if "OL" in n]
        self.assertEqual(set(ol), {f"A-OL{k}" for k in (7, 6, 5, 4, 3)})

    def test_unknown_or_missing_players_are_ignored(self):
        """Blessé/coupé/échangé : il n'est plus dans le fichier d'effectif, le suivant joue."""
        self.write_depth([("A", "QB", 0, "A-QB-GONE"), ("A", "QB", 1, "A-QB1")])
        self.assertIn("A-QB1", self.names())

    def test_other_teams_are_unaffected(self):
        self.write_depth([("A", "QB", 0, "A-QB2")])
        self.assertIn("B-QB0", self.names("B"))

    def test_defense_follows_the_chosen_order_too(self):
        self.write_depth([("A", "CB", 0, "A-CB4"), ("A", "CB", 1, "A-CB3"), ("A", "CB", 2, "A-CB2")])
        cb = {n for n in self.names(offense=False) if "CB" in n}
        self.assertEqual(cb, {"A-CB4", "A-CB3", "A-CB2"})


class DepthApi(unittest.TestCase):
    def setUp(self):
        self._cwd = os.getcwd()
        self.tmp = tempfile.TemporaryDirectory()
        os.chdir(self.tmp.name)
        os.makedirs("Rosters")
        os.makedirs("Players")
        r = roster("A")
        pd.DataFrame({"team": 0, "player": r["player_id"], "contract": 2}).to_csv("Rosters/roster_table.csv", index=False)
        r.assign(age=25, exp=3, type="x")[["player_id", "name", "position", "age", "grade", "exp", "type"]].to_csv("Players/all_players_ratings.csv", index=False)
        self.save = {"team": "A", "team_index": 0}

    def tearDown(self):
        os.chdir(self._cwd)
        self.tmp.cleanup()

    def test_set_and_reset(self):
        views.set_depth(self.save, "QB", ["A-QB2", "A-QB0"])
        d = pd.read_csv("Rosters/depth_chart.csv")
        self.assertEqual(d[d["position"] == "QB"].sort_values("rank")["player_id"].tolist(), ["A-QB2", "A-QB0"])
        views.set_depth(self.save, "WR", ["A-WR3"])
        views.reset_depth(self.save, "QB")
        d = pd.read_csv("Rosters/depth_chart.csv")
        self.assertEqual(set(d["position"]), {"WR"})

    def test_rejects_players_from_another_team_or_position(self):
        with self.assertRaises(ValueError):
            views.set_depth(self.save, "QB", ["A-WR0"])
        with self.assertRaises(ValueError):
            views.set_depth(self.save, "QB", ["B-QB0"])
        with self.assertRaises(ValueError):
            views.set_depth(self.save, "XX", [])
        with self.assertRaises(ValueError):
            views.set_depth(self.save, "QB", ["A-QB0", "A-QB0"])


if __name__ == "__main__":
    unittest.main()
