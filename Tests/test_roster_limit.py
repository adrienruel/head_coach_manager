"""La limite des 53 ne compte ni l'IR ni l'équipe d'entraînement (échanges en saison)."""
import os
import unittest
from unittest import mock

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
from Game import trade_api  # noqa: E402


class SeasonTradeRosterSize(unittest.TestCase):
    def setUp(self):
        minimum = pd.read_csv("Rosters/roster_minimum.csv", sep=";")
        positions = [p for p, n in zip(minimum["position"], minimum["minimum"]) for _ in range(int(n))]
        positions += ["WR"] * (52 - len(positions)) + ["WR"] * 10           # 52 actifs + 10 à l'équipe d'entraînement
        self.ctx = mock.Mock()
        self.ctx.players = pd.DataFrame({"player_id": range(len(positions)), "position": positions, "team": 0}).set_index("player_id", drop=False)
        self.ctx.players.loc[len(positions)] = [len(positions), "WR", 1]     # le joueur reçu
        self.incoming = [len(positions)]
        self.flags = {i: "PS" for i in range(52, 62)}

    def test_practice_squad_does_not_fill_the_roster(self):
        with mock.patch.object(trade_api, "load_flags", return_value=self.flags):
            self.assertEqual(trade_api._season_roster_issues(self.ctx, 0, [], self.incoming), [])

    def test_a_54th_active_player_is_still_refused(self):
        with mock.patch.object(trade_api, "load_flags", return_value={}):
            self.assertTrue(trade_api._season_roster_issues(self.ctx, 0, [], self.incoming))

    def test_player_for_player_is_never_blocked_by_a_full_roster(self):
        with mock.patch.object(trade_api, "load_flags", return_value={}):          # 62 joueurs actifs : déjà au-delà de 53
            self.assertEqual(trade_api._season_roster_issues(self.ctx, 0, [61], self.incoming), [])


if __name__ == "__main__":
    unittest.main()
