"""
Tests des écritures de contrats (re-signature, agent libre, draft) : aucune ligne existante ne doit disparaître.
    python -m unittest Tests.test_contracts -v
"""
import os
import sys
import tempfile
import unittest

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Game import core, engine  # noqa: E402


class Contracts(unittest.TestCase):
    def setUp(self):
        self._cwd = os.getcwd()
        self.tmp = tempfile.TemporaryDirectory()
        os.chdir(self.tmp.name)
        os.makedirs("Rosters")
        ids = [f"P{i}" for i in range(10)]
        pd.DataFrame({"team": [0] * 10, "player": ids, "contract": [1, 1, 2, 3, 4, 5, 1, 2, 3, 4]}).to_csv("Rosters/roster_table.csv", index=False)
        pd.DataFrame({"Team": [0] * 10, "Player": ids, "Offer": [1_000_000 * (i + 1) for i in range(10)]}).to_csv("Rosters/contracts.csv", index=False)

    def tearDown(self):
        os.chdir(self._cwd)
        self.tmp.cleanup()

    def tables(self):
        return pd.read_csv("Rosters/roster_table.csv"), pd.read_csv("Rosters/contracts.csv")

    def test_commit_replaces_only_the_signed_player(self):
        """Régression : re-signer un joueur écrasait le dernier joueur de l'effectif (index non contigu)."""
        before_rt, before_ct = self.tables()
        engine._commit(0, "P0", 9_000_000, 4)
        rt, ct = self.tables()
        self.assertEqual(len(rt), len(before_rt))
        self.assertEqual(sorted(rt["player"]), sorted(before_rt["player"]))
        self.assertEqual(int(rt[rt["player"] == "P0"]["contract"].iloc[0]), 4)
        self.assertEqual(int(ct[ct["Player"] == "P0"]["Offer"].iloc[0]), 9_000_000)
        others_before = before_ct[before_ct["Player"] != "P0"].set_index("Player")["Offer"]
        others_after = ct[ct["Player"] != "P0"].set_index("Player")["Offer"]
        pd.testing.assert_series_equal(others_before.sort_index(), others_after.sort_index())

    def test_resigning_everyone_keeps_the_roster_and_updates_the_payroll(self):
        rt, ct = self.tables()
        expiring = list(rt[rt["contract"] <= 1]["player"])
        old_total = ct["Offer"].sum()
        for pid in expiring:
            engine._commit(0, pid, 5_000_000, 3)
        rt2, ct2 = self.tables()
        self.assertEqual(len(rt2), 10)
        self.assertEqual(len(ct2), 10)
        self.assertFalse(rt2["player"].duplicated().any())
        self.assertFalse(ct2["Player"].duplicated().any())
        expected = old_total - ct[ct["Player"].isin(expiring)]["Offer"].sum() + 5_000_000 * len(expiring)
        self.assertEqual(ct2["Offer"].sum(), expected)              # le salary cap bouge bien
        self.assertEqual(int((rt2["contract"] <= 1).sum()), 0)

    def test_signing_a_new_player_adds_one_row(self):
        engine._commit(0, "NEW", 2_000_000, 2)
        rt, ct = self.tables()
        self.assertEqual((len(rt), len(ct)), (11, 11))

    def test_release_leaves_dead_cap_on_the_payroll(self):
        """Couper un joueur retire son salaire mais laisse sa part garantie par année restante (3 ans max) dans la masse salariale (taux par défaut : 27 % ici)."""
        rt, ct = self.tables()
        pid = "P4"                                                       # contrat de 4 ans, salaire 5 M$
        dead = core.release_contract(0, pid, 2025)
        self.assertEqual(dead, int(round(5e6 * 0.27 * 3, -3)))
        rt2, ct2 = self.tables()
        self.assertNotIn(pid, set(rt2["player"]))
        self.assertIn(core.DEAD_PREFIX + pid, set(ct2["Player"]))
        payroll = core.payroll_by_team(rt2, ct2)[0]
        self.assertEqual(payroll, ct["Offer"].sum() - 5e6 + dead)           # moins le salaire, plus la masse morte

    def test_small_contracts_leave_nothing(self):
        rt, ct = self.tables()
        before = ct["Offer"].sum()
        core.release_contract(0, "P0", 2025)                             # 1 M$ : minimum
        rt2, ct2 = self.tables()
        self.assertEqual(ct2["Offer"].sum(), before - 1e6)
        self.assertFalse(ct2["Player"].astype(str).str.startswith(core.DEAD_PREFIX).any())

    def test_release_of_an_unknown_player_fails(self):
        with self.assertRaises(ValueError):
            core.release_contract(0, "NOPE", 2025)

    def test_append_row_never_overwrites(self):
        df = pd.DataFrame({"a": [1, 2, 3]}).iloc[[0, 2]]                  # index 0 et 2 : len() == 2 existe déjà
        out = engine._append_row(df, [99])
        self.assertEqual(out["a"].tolist(), [1, 3, 99])



class CapCarryOver(unittest.TestCase):
    NAMES = ["A", "B", "C"]

    def test_unused_cap_is_carried_but_overspending_is_not(self):
        out = core.carry_over(100e6, {0: 90e6, 1: 100e6, 2: 120e6}, {}, self.NAMES, user_team="A")
        self.assertEqual(out["A"], 10e6)
        self.assertEqual(out["B"], 0.0)
        self.assertEqual(out["C"], 0.0)

    def test_carry_is_limited_to_a_tenth_of_the_cap_for_you_and_half_that_for_the_ai(self):
        out = core.carry_over(100e6, {0: 10e6, 1: 10e6}, {}, self.NAMES, user_team="A")
        self.assertEqual(out["A"], 10e6)
        self.assertEqual(out["B"], 5e6)

    def test_previous_carry_counts_in_the_team_cap_and_team_caps_add_it(self):
        out = core.carry_over(100e6, {0: 105e6}, {"A": 10e6}, self.NAMES)          # 110 M$ de plafond, 105 M$ dépensés
        self.assertEqual(out["A"], 5e6)
        save = {"cap": 100e6, "cap_carry": {"A": 7e6}}
        orig = core.teams_info
        core.teams_info = lambda: pd.DataFrame({"Team": self.NAMES})
        try:
            self.assertEqual(core.team_cap(save, "A"), 107e6)
            self.assertEqual(core.team_cap(save, 1), 100e6)
        finally:
            core.teams_info = orig

class RepriceUsesTheRealCap(unittest.TestCase):
    """Régression : un ancien preset enregistre un plafond périmé ; le repassage des contrats à l'échelle NFL l'utilisait et écrasait
    tous les salaires (équipes à 70 % du plafond, énormément de marge)."""

    def test_stale_saved_cap_does_not_crush_contracts(self):
        import tempfile
        from Game import economy, lifecycle
        cwd = os.getcwd()
        tmp = tempfile.TemporaryDirectory()
        os.chdir(tmp.name)
        try:
            os.makedirs("Players")
            os.makedirs("Rosters")
            positions = ["QB", "RB", "WR", "WR", "WR", "TE", "OL", "OL", "OL", "OL", "OL", "DL", "DL", "DL", "DL", "LB", "LB", "LB", "CB", "CB", "CB", "S", "S", "K", "P"]
            rows = [{"player_id": f"T{t}P{i}", "position": pos, "grade": 60.0 + (i * 7 + t * 3) % 35, "age": 26} for t in range(4) for i, pos in enumerate(positions)]
            pd.DataFrame(rows).to_csv("Players/all_players_ratings.csv", index=False)
            pd.DataFrame({"team": [int(r["player_id"][1]) for r in rows], "player": [r["player_id"] for r in rows], "contract": 3}).to_csv("Rosters/roster_table.csv", index=False)
            pd.DataFrame({"Team": [int(r["player_id"][1]) for r in rows], "Player": [r["player_id"] for r in rows], "Offer": 1_000_000}).to_csv("Rosters/contracts.csv", index=False)
            save = {"year": 2028, "cap": 1_000_000, "market_ref": [r["player_id"] for r in rows]}      # plafond périmé : 1 M$
            lifecycle.reprice_contracts(save)
            paid = pd.read_csv("Rosters/contracts.csv").groupby("Team")["Offer"].sum()
            self.assertGreater(float(paid.min()), 20 * save["cap"])
            self.assertLessEqual(float(paid.max()), 0.97 * economy.salary_cap(2028) + 50_000)
        finally:
            os.chdir(cwd)
            tmp.cleanup()


if __name__ == "__main__":
    unittest.main()
