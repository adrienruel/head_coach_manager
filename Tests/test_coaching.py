"""Effets des staffs (Game/coaching.py)."""
import os
import sys
import unittest

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from Game import coaching  # noqa: E402

COACHES = pd.DataFrame({
    "coach_id": ["H1", "O1", "D1", "F1", "F2"], "name": ["h", "o", "d", "f1", "f2"],
    "discipline": [95, 70, 70, 90, 40], "team_chemistry": [95, 70, 70, 90, 40], "play_calling": [70, 90, 40, 70, 70],
    "scheme": ["Custom", "Vertical Passing", "Cover 3", "Custom", "Custom"]})
TC = pd.DataFrame({"Team": ["A"] * 3, "Position": ["HC", "OC", "DC"], "Coach": ["H1", "O1", "D1"], "contract": [2, 2, 2]})


class Coaching(unittest.TestCase):
    def setUp(self):
        self.prof = coaching.staff_profiles(TC, COACHES)["A"]

    def test_good_head_coach_shortens_injuries(self):
        self.assertLess(self.prof["recovery"], 1.0)
        self.assertLessEqual(coaching.injury_duration(self.prof, 6), 5)
        self.assertEqual(coaching.injury_duration(self.prof, 1), 1)

    def test_coordinator_play_calling_changes_form(self):
        self.assertGreater(coaching.form_bonus(self.prof, "TE", 0.0), 0)       # bon OC
        self.assertLess(coaching.form_bonus(self.prof, "LB", 0.0), 0)          # DC faible

    def test_scheme_rewards_good_players_at_favoured_positions(self):
        self.assertGreater(coaching.form_bonus(self.prof, "WR", 1.0), coaching.form_bonus(self.prof, "RB", 1.0))
        self.assertLess(coaching.form_bonus(self.prof, "WR", -1.0), coaching.form_bonus(self.prof, "RB", -1.0))

    def test_only_terrible_teams_fire_their_coach_at_mid_season(self):
        wins, losses = {"A": 1, "B": 7}, {"A": 8, "B": 1}
        self.assertEqual(coaching.replacement_candidates(wins, losses, 9), ["A"])
        self.assertEqual(coaching.replacement_candidates(wins, losses, 5), [])

    def test_replacement_uses_a_free_coach(self):
        tc, old, new = coaching.replace_head_coach(TC, COACHES, "A", np.random.default_rng(0))
        self.assertEqual(old, "H1")
        self.assertIn(new, {"F1", "F2"})
        self.assertEqual(tc[(tc.Team == "A") & (tc.Position == "HC")]["Coach"].iloc[0], new)



class WeekPlan(unittest.TestCase):
    def test_focus_and_plan_change_form_for_the_matching_side(self):
        base = coaching.staff_profiles(TC, COACHES)["A"]
        plan = coaching.with_week_plan(base, {"practice": "offense", "plan": "pass"})
        self.assertGreater(coaching.form_bonus(plan, "WR", 1.0), coaching.form_bonus(base, "WR", 1.0))
        self.assertLess(coaching.form_bonus(plan, "LB", 0.0), coaching.form_bonus(base, "LB", 0.0))
        self.assertEqual(coaching.form_bonus(plan, "RB", 0.2) - coaching.form_bonus(base, "RB", 0.2), 2.0)   # RB hors plan aérien

    def test_recovery_practice_shortens_injuries(self):
        base = coaching.staff_profiles(TC, COACHES)["A"]
        rest = coaching.with_week_plan(base, {"practice": "recovery", "plan": "balanced"})
        self.assertLess(coaching.injury_duration(rest, 8), coaching.injury_duration(base, 8))

    def test_no_plan_changes_nothing(self):
        self.assertIsNone(coaching.with_week_plan(None, None))

if __name__ == "__main__":
    unittest.main()
