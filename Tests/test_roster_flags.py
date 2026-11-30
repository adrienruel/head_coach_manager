"""
Tests de la liste des blessés (IR) et de l'équipe d'entraînement (Game/roster_flags.py et actions de l'effectif).
    python -m unittest Tests.test_roster_flags -v
"""
import os
import sys
import tempfile
import unittest

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Game import core, roster_flags as RF, views  # noqa: E402


class Rules(unittest.TestCase):
    def test_ir_needs_a_long_injury(self):
        self.assertFalse(RF.validate("IR", 2, 5, None, 0)[0])
        self.assertTrue(RF.validate("IR", RF.IR_MIN_WEEKS, 5, None, 0)[0])
        self.assertTrue(RF.validate("IR", 17, 5, None, 0)[0])

    def test_practice_squad_is_for_young_players_with_a_free_slot(self):
        self.assertTrue(RF.validate("PS", 0, 1, None, 0)[0])
        self.assertTrue(RF.validate("PS", 0, RF.PS_MAX_EXP, None, 15)[0])
        self.assertFalse(RF.validate("PS", 0, RF.PS_MAX_EXP + 1, None, 0)[0])
        ok, why = RF.validate("PS", 0, 1, None, RF.PS_SLOTS)
        self.assertFalse(ok)
        self.assertIn("pleine", why)

    def test_cannot_repeat_a_status_or_use_an_unknown_one(self):
        self.assertFalse(RF.validate("IR", 10, 3, "IR", 0)[0])
        self.assertFalse(RF.validate("XX", 10, 3, None, 0)[0])

    def test_healed_players_leave_ir_and_active_count_ignores_flagged_players(self):
        flags = {"A": "IR", "B": "IR", "C": "PS"}
        self.assertEqual(RF.healed_on_ir(flags, {"A": 0, "B": 3, "C": 0}), ["A"])
        self.assertEqual(RF.active_count(["A", "B", "C", "D", "E"], flags), 2)


class Actions(unittest.TestCase):
    def setUp(self):
        self._cwd = os.getcwd()
        self.tmp = tempfile.TemporaryDirectory()
        os.chdir(self.tmp.name)
        os.makedirs("Rosters"); os.makedirs("Players")
        ids = [f"P{i}" for i in range(20)]
        pd.DataFrame({"team": 0, "player": ids, "contract": 2}).to_csv("Rosters/roster_table.csv", index=False)
        pd.DataFrame({"player_id": ids, "name": ids, "position": "WR", "age": 24, "exp": [0, 1, 2, 3, 4] * 4, "grade": 70.0}).to_csv("Players/all_players_ratings.csv", index=False)
        pd.DataFrame({"player_id": ids, "production": 50.0, "games": 0, "injured_weeks": [0, 6] * 10, "injury_total": 0,
                      "refuses_extension": False, "ask_prev": None}).to_csv("Players/player_status.csv", index=False)
        self.save = {"team": "A", "team_index": 0}

    def tearDown(self):
        os.chdir(self._cwd)
        self.tmp.cleanup()

    def test_ir_and_back(self):
        views.set_roster_flag(self.save, "P1", "IR")                      # blessé 6 semaines
        self.assertEqual(core.load_flags(), {"P1": "IR"})
        views.set_roster_flag(self.save, "P1", None)
        self.assertEqual(core.load_flags(), {})

    def test_healthy_player_cannot_go_on_ir(self):
        with self.assertRaises(ValueError):
            views.set_roster_flag(self.save, "P0", "IR")

    def test_practice_squad_limit_and_experience(self):
        young = [f"P{i}" for i in range(20) if int(i % 5) <= 2]            # exp 0, 1, 2
        for pid in young[:RF.PS_SLOTS]:
            views.set_roster_flag(self.save, pid, "PS")
        with self.assertRaises(ValueError):
            views.set_roster_flag(self.save, "P3", "PS")                  # 3 saisons d'expérience
        self.assertEqual(sum(1 for f in core.load_flags().values() if f == "PS"), len(young[:RF.PS_SLOTS]))

    def test_unknown_player(self):
        with self.assertRaises(ValueError):
            views.set_roster_flag(self.save, "NOPE", "PS")



class AiUse(unittest.TestCase):
    def test_ai_puts_its_best_long_term_injured_on_ir_up_to_the_limit(self):
        rows = [{"player_id": f"P{i}", "team": "A", "injured_weeks": 6, "grade": 60 + i} for i in range(7)]
        rows.append({"player_id": "short", "team": "A", "injured_weeks": 2, "grade": 99})
        chosen = RF.ai_ir_candidates(rows, {"P0": "IR"})
        self.assertEqual(len(chosen), RF.AI_IR_MAX)
        self.assertNotIn("short", chosen)
        self.assertNotIn("P0", chosen)
        self.assertEqual(chosen[0], "P6")

    def test_ai_keeps_its_best_young_cut_players_on_the_practice_squad(self):
        cut = [{"player_id": f"Y{i}", "exp": 1, "grade": 50 + i} for i in range(9)] + [{"player_id": "old", "exp": 8, "grade": 99}]
        kept = RF.ai_practice_squad(cut)
        self.assertEqual(len(kept), RF.AI_PS_MAX)
        self.assertNotIn("old", kept)
        self.assertEqual(kept[0], "Y8")


class WaiversAndPoaching(unittest.TestCase):
    def test_good_players_are_claimed_off_waivers_ordinary_ones_rarely(self):
        self.assertGreater(RF.claim_probability(0.05), 0.7)
        self.assertEqual(RF.claim_probability(0.9), 0.0)
        self.assertLessEqual(RF.claim_probability(0.0), RF.CLAIM_MAX_PROBABILITY)
        self.assertGreater(RF.claim_probability(0.2), RF.claim_probability(0.6))

    def test_only_good_practice_squad_players_get_poached_and_not_every_week(self):
        class Always:
            def random(self):
                return 0.0
        class Never:
            def random(self):
                return 0.99
        rows = [{"player_id": "good", "grade_fraction": 0.1}, {"player_id": "ok", "grade_fraction": 0.4}, {"player_id": "bad", "grade_fraction": 0.9}]
        self.assertEqual(RF.poach_candidates(rows, Always()), ["good"])
        self.assertEqual(RF.poach_candidates(rows, Never()), [])
        self.assertEqual(RF.poach_candidates([rows[2]], Always()), [])


class FlagLifecycle(unittest.TestCase):
    def test_new_year_clears_the_ir_and_ages_players_out_of_the_practice_squad(self):
        flags = {"hurt": "IR", "young": "PS", "old": "PS"}
        kept, released = RF.reset_for_new_year(flags, {"hurt": 4, "young": 2, "old": 3})
        self.assertEqual(kept, {"young": "PS"})
        self.assertEqual(sorted(released), ["hurt", "old"])


class FlagsFollowTheTeam(unittest.TestCase):
    """Un statut IR / équipe d'entraînement est lié à l'équipe où il a été posé."""

    def setUp(self):
        self._cwd = os.getcwd()
        self.tmp = tempfile.TemporaryDirectory()
        os.chdir(self.tmp.name)
        os.makedirs("Rosters")
        pd.DataFrame({"team": [0, 0, 1], "player": ["A", "B", "C"], "contract": [2, 2, 2]}).to_csv("Rosters/roster_table.csv", index=False)

    def tearDown(self):
        os.chdir(self._cwd)
        self.tmp.cleanup()

    def test_flag_is_dropped_when_the_player_changes_team_or_leaves(self):
        core.write_flags({"A": "PS", "C": "IR"})
        self.assertEqual(core.load_flags(), {"A": "PS", "C": "IR"})
        rt = pd.read_csv("Rosters/roster_table.csv")
        rt.loc[rt["player"] == "A", "team"] = 1                              # échangé
        rt = rt[rt["player"] != "C"]                                         # coupé / retraité
        rt.to_csv("Rosters/roster_table.csv", index=False)
        self.assertEqual(core.load_flags(), {})

    def test_a_player_who_returns_to_the_same_team_keeps_his_status(self):
        core.write_flags({"B": "PS"})
        self.assertEqual(core.load_flags(), {"B": "PS"})

    def test_roster_issues_counts_only_your_own_ir_and_ps(self):
        """Régression : l'interface affichait « entraînement 144/16 » parce que le décompte portait sur toute la ligue."""
        from Game import season
        os.makedirs("Players")
        os.makedirs("Teams")
        pd.DataFrame({"player_id": ["A", "B", "C"], "position": ["QB", "QB", "QB"]}).to_csv("Players/all_players_ratings.csv", index=False)
        pd.DataFrame({"position": core.POSITIONS, "minimum": 0, "maximum_active": 9, "for_ratings": 1}).to_csv("Rosters/roster_minimum.csv", sep=";", index=False)
        pd.DataFrame({"Team": ["X", "Y"], "City": ["a", "b"], "Conference": ["AFC", "NFC"], "Division": ["d", "e"]}).to_csv("Teams/team_info.csv", sep=";", index=False)
        pd.DataFrame({"Team": [0, 0, 1], "Player": ["A", "B", "C"], "Offer": 1_000_000}).to_csv("Rosters/contracts.csv", index=False)
        core.write_flags({"A": "PS", "C": "PS"})
        out = season.roster_issues({"team_index": 0, "team": "X", "year": 2028, "cap": 100_000_000})
        self.assertEqual(out["ps"], 1)
        self.assertEqual(out["size"], 1)                                      # B seul compte dans les 53

if __name__ == "__main__":
    unittest.main()
