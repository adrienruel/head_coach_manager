"""Qui une équipe IA signe : risque de blessure, risque de comportement, rapport qualité / prix (Game/signing.py)."""
import copy
import os
import sys
import unittest

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Game import free_agency as FA  # noqa: E402
from Game import signing as SG  # noqa: E402
from Tests.test_free_agency import make_market  # noqa: E402


class Risks(unittest.TestCase):
    def test_injury_risk_grows_with_fragility_history_and_age(self):
        solid = SG.injury_risk(90, 25)
        self.assertLess(solid, 0.05)
        self.assertGreater(SG.injury_risk(50, 25), solid + 0.1)                          # durabilité faible
        self.assertGreater(SG.injury_risk(90, 25, fragility=2.5), solid + 0.2)          # zones du corps abîmées
        self.assertGreater(SG.injury_risk(90, 25, injury_total=40), solid + 0.1)        # historique
        self.assertGreater(SG.injury_risk(90, 36), solid)                                # âge
        self.assertLessEqual(SG.injury_risk(10, 40, 3.0, 20, 80, 100), 1.0)

    def test_injury_risks_over_a_league(self):
        df = pd.DataFrame({"player_id": ["a", "b"], "age": [25, 25], "durability": [95, 40]})
        status = pd.DataFrame({"player_id": ["b"], "injured_weeks": [10], "injury_total": [30], "wear": [60.0]})
        r = SG.injury_risks(df, status, {})
        self.assertGreater(r["b"], r["a"] + 0.2)

    def test_behavior_risk_is_scaled_to_the_refusal_threshold(self):
        self.assertEqual(SG.behavior_risk(0), 0.0)
        self.assertAlmostEqual(SG.behavior_risk(3.0), 0.5)
        self.assertGreater(SG.behavior_risk(6.0), 0.99)

    def test_value_for_money(self):
        self.assertAlmostEqual(SG.value_for_money(10e6, 10e6), 1.0)
        self.assertLess(SG.value_for_money(10e6, 13e6), 1.0)                             # demande plus que sa valeur
        self.assertGreater(SG.value_for_money(10e6, 8e6), 1.0)                           # demande moins
        self.assertEqual(SG.value_for_money(10e6, 100e6), SG.VFM_BOUNDS[0])

    def test_bid_factor_and_resign_adjustment(self):
        self.assertAlmostEqual(SG.bid_factor(0, 0, 5e6, 5e6), 1.0)
        self.assertLess(SG.bid_factor(0.8, 0, 5e6, 5e6), SG.bid_factor(0.1, 0, 5e6, 5e6))
        self.assertLess(SG.bid_factor(0, 0.8, 5e6, 5e6), 1.0)
        self.assertLess(SG.resign_adjustment(0.9, 5e6, 5e6), SG.resign_adjustment(0.0, 5e6, 5e6))
        self.assertGreater(SG.resign_adjustment(0.0, 5e6, 4e6), 0.0)                      # un prix sous le marché (joueur loyal) remonte son classement


class FreeAgency(unittest.TestCase):
    def signed(self, players, teams, seed=5):
        rng = np.random.default_rng(seed)
        res = FA.resolve_week(copy.deepcopy(players), copy.deepcopy(teams), {}, 1, rng, None)
        return {s["player_id"] for s in res["signings"]}

    def test_teams_shy_away_from_injury_prone_and_troubled_players(self):
        players, teams, _ = make_market(seed=2)
        targets = [p["player_id"] for p in players[:60]]
        base = self.signed(players, teams)
        risky = [dict(p, inj_risk=1.0 if p["player_id"] in targets else 0.0) for p in players]
        self.assertLess(len(self.signed(risky, teams) & set(targets)), len(base & set(targets)))
        troubled = copy.deepcopy(teams)
        for st in troubled.values():
            st["behavior"] = {pid: 1.0 for pid in targets}
        self.assertLess(len(self.signed(players, troubled) & set(targets)), len(base & set(targets)))

    def test_an_overpriced_player_finds_fewer_takers(self):
        players, teams, _ = make_market(seed=4)
        targets = {p["player_id"] for p in players[:60]}
        base = self.signed(players, teams)
        dear = [dict(p, asking=p["asking"] * 1.4) if p["player_id"] in targets else p for p in players]
        self.assertLess(len(self.signed(dear, teams) & targets), len(base & targets))


if __name__ == "__main__":
    unittest.main()


class PlayerResignDecision(unittest.TestCase):
    """Re-signature par une équipe IA : le joueur décide aussi (loyauté, attentes croissantes, production)."""

    def test_a_loyal_player_stays_more_often_than_a_disloyal_one(self):
        self.assertLess(SG.resign_leave_probability(90, 10e6, 10e6, 50), SG.resign_leave_probability(10, 10e6, 10e6, 50))

    def test_an_underpaid_player_is_tempted_by_the_market(self):
        self.assertGreater(SG.resign_leave_probability(50, 15e6, 10e6, 50), SG.resign_leave_probability(50, 10e6, 10e6, 50))
        self.assertLess(SG.resign_leave_probability(50, 7e6, 10e6, 50), SG.resign_leave_probability(50, 10e6, 10e6, 50))

    def test_a_player_in_form_leaves_more_often(self):
        self.assertGreater(SG.resign_leave_probability(50, 10e6, 10e6, 90), SG.resign_leave_probability(50, 10e6, 10e6, 30))

    def test_an_unhappy_player_leaves_more_often(self):
        self.assertGreater(SG.resign_leave_probability(50, 10e6, 10e6, 50, morale=20), SG.resign_leave_probability(50, 10e6, 10e6, 50, morale=60))
        self.assertLess(SG.resign_leave_probability(50, 10e6, 10e6, 50, morale=95), SG.resign_leave_probability(50, 10e6, 10e6, 50, morale=60))
        self.assertEqual(SG.resign_leave_probability(50, 10e6, 10e6, 50, morale=None), SG.resign_leave_probability(50, 10e6, 10e6, 50, morale=60))

    def test_the_probability_is_bounded_and_handles_missing_data(self):
        for loy in (5, 99):
            for gap in (0.1, 5.0):
                self.assertTrue(0.03 <= SG.resign_leave_probability(loy, 10e6 * gap, 10e6, 100) <= 0.85)
        self.assertTrue(0.03 <= SG.resign_leave_probability(50, 10e6, 0, float("nan")) <= 0.85)

    def test_the_team_ranks_a_player_in_form_higher(self):
        self.assertGreater(SG.resign_performance_points(90), 0.0)
        self.assertLess(SG.resign_performance_points(20), 0.0)
        self.assertEqual(SG.resign_performance_points(None), 0.0)
        self.assertEqual(SG.resign_performance_points(50.0), 0.0)
