"""Plafond salarial : les contrats de joueurs disparus ne pèsent plus, et une équipe IA n'accumule pas tous les picks. Dossier temporaire."""
import os
import sys
import tempfile
import unittest
from types import SimpleNamespace

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from Game import core, trade_api  # noqa: E402


class InTemp(unittest.TestCase):
    def setUp(self):
        self._cwd = os.getcwd()
        self.tmp = tempfile.TemporaryDirectory()
        os.chdir(self.tmp.name)
        os.makedirs("Rosters")
        os.makedirs("Players")

    def tearDown(self):
        os.chdir(self._cwd)
        self.tmp.cleanup()


class OrphanContracts(InTemp):
    def test_contracts_without_a_player_are_purged_but_dead_cap_stays(self):
        pd.DataFrame({"team": [0, 0, 1], "player": ["A", "B", "C"], "contract": [1, 2, 3]}).to_csv("Rosters/roster_table.csv", index=False)
        pd.DataFrame({"Team": [0, 0, 0, 1, 1], "Player": ["A", "RETRAITE", "DEAD_X", "C", "B"], "Offer": [5, 9, 3, 4, 8]}).to_csv("Rosters/contracts.csv", index=False)
        self.assertEqual(core.purge_orphan_contracts(), 2)                    # RETRAITE (plus de joueur) et B (rattaché à une autre équipe)
        left = pd.read_csv("Rosters/contracts.csv")
        self.assertEqual(sorted(left["Player"]), ["A", "C", "DEAD_X"])
        self.assertEqual(core.purge_orphan_contracts(), 0)                    # idempotent

    def test_retirement_removes_the_contract(self):
        from Players import players_progression as pp
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")         # le script de retraite imprime des emojis
        n = 60
        ratings = pd.DataFrame({"player_id": [f"P{i}" for i in range(n)], "name": [f"N{i}" for i in range(n)], "age": [41 if i % 2 else 25 for i in range(n)], "grade": 50.0, "exp": 15,
                                "position": "QB", "drive": 60, "years_unsigned": 0})
        ratings.to_csv("Players/all_players_ratings.csv", index=False)
        ratings[["player_id", "position"]].to_csv("Players/all_players_potentials.csv", index=False)
        pd.DataFrame({"team": 0, "player": ratings["player_id"], "contract": 2}).to_csv("Rosters/roster_table.csv", index=False)
        pd.DataFrame({"Team": 0, "Player": ratings["player_id"], "Offer": 1_000_000}).to_csv("Rosters/contracts.csv", index=False)
        np.random.seed(0)
        pp.retire_players()
        kept = set(pd.read_csv("Players/all_players_ratings.csv")["player_id"])
        self.assertTrue(30 <= len(kept) < n)                                      # des joueurs de 41 ans prennent leur retraite
        self.assertEqual(set(pd.read_csv("Rosters/contracts.csv")["Player"]), set(pd.read_csv("Rosters/roster_table.csv")["player"]))
        self.assertEqual(set(pd.read_csv("Rosters/contracts.csv")["Player"]), kept)


class PickHoarding(unittest.TestCase):
    def ctx(self, shares):
        teams = [f"T{i}" for i in range(len(shares))]
        return SimpleNamespace(teams=teams, picks=lambda t: [{"value": shares[teams.index(t)]}])

    def test_rich_team_refuses_more_picks_poor_team_accepts(self):
        ctx = self.ctx([30.0] + [5.0] * 31)                                    # T0 détient déjà ~16 % du capital
        self.assertTrue(trade_api._would_hoard(ctx, "T0", 10.0))
        self.assertFalse(trade_api._would_hoard(ctx, "T1", 5.0))               # ~5,8 % : accepté
        self.assertTrue(trade_api._would_hoard(ctx, "T1", 40.0))               # un gros lot la ferait dépasser
        self.assertFalse(trade_api._would_hoard(self.ctx([]), "T0", 1.0))


if __name__ == "__main__":
    unittest.main()
