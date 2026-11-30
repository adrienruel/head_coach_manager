"""
Tests de la forme, des blessures et des prolongations (Game/player_status.py).
    python -m unittest Tests.test_player_status -v
"""
import os
import sys
import unittest

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Game import player_status as PS  # noqa: E402


def make_players(n=64, seed=0):
    rng = np.random.default_rng(seed)
    pos = ["QB", "WR", "OL", "DL", "CB", "K", "RB", "LB"]
    rows = [{"player_id": f"P{i:03d}", "position": pos[i % len(pos)], "grade": float(rng.normal(80, 4)),
             "durability": float(rng.integers(60, 99)), "team": f"T{i % 4}", "starter": i % 3 != 0} for i in range(n)]
    return pd.DataFrame(rows)


def fresh_status(players):
    return PS.ensure(PS.empty_status(), players.assign(production=np.nan), players["player_id"])


class Production(unittest.TestCase):
    def test_new_players_start_neutral_or_inherit_college_production(self):
        ratings = pd.DataFrame({"player_id": ["A", "B"], "production": [90.0, np.nan]})
        st = PS.ensure(PS.empty_status(), ratings, ["A", "B", "C"]).set_index("player_id")
        self.assertAlmostEqual(st.loc["A", "production"], 62.0)                # 50 + 0,3 x 40
        self.assertEqual(st.loc["B", "production"], 50.0)
        self.assertEqual(st.loc["C", "production"], 50.0)

    def test_strong_team_performance_raises_production_and_weak_lowers_it(self):
        players = make_players(200, 1)
        players = players[players["position"] == "WR"].copy()
        players["starter"] = True
        rng = np.random.default_rng(2)
        st = fresh_status(players)
        good = {t: (2.0, 0.0) for t in players["team"].unique()}
        bad = {t: (-2.0, 0.0) for t in players["team"].unique()}
        st_good, st_bad = st, st
        for _ in range(6):
            st_good, _ = PS.week_update(st_good, players, good, rng)
            st_bad, _ = PS.week_update(st_bad, players, bad, rng)
        healthy = lambda s: s[s["injured_weeks"] == 0]["production"].mean()
        self.assertGreater(healthy(st_good), healthy(st_bad) + 5)

    def test_better_players_produce_more(self):
        players = make_players(400, 3)
        players = players[players["position"] == "OL"].copy()
        players["starter"] = True
        players["position"] = "OL"
        rng = np.random.default_rng(4)
        st = fresh_status(players)
        ctx = {t: (0.0, 0.0) for t in players["team"].unique()}
        for _ in range(8):
            st, _ = PS.week_update(st, players, ctx, rng)
        merged = st.merge(players[["player_id", "grade"]], on="player_id")
        self.assertGreater(merged["production"].corr(merged["grade"]), 0.3)

    def test_production_is_bounded_and_centered(self):
        players = make_players(300, 5)
        rng = np.random.default_rng(6)
        st = fresh_status(players)
        ctx = {t: (0.0, 0.0) for t in players["team"].unique()}
        for _ in range(17):
            st, _ = PS.week_update(st, players, ctx, rng)
        self.assertTrue(st["production"].between(0, 100).all())
        self.assertAlmostEqual(st["production"].mean(), 50, delta=4)

    def test_bench_players_are_less_readable_than_starters(self):
        players = make_players(400, 7)
        players = players[players["position"] == "WR"].copy()
        rng = np.random.default_rng(8)
        st = fresh_status(players)
        ctx = {t: (0.0, 0.0) for t in players["team"].unique()}
        for _ in range(10):
            st, _ = PS.week_update(st, players, ctx, rng)
        merged = st.merge(players[["player_id", "starter"]], on="player_id")
        self.assertLess(merged[~merged["starter"]]["production"].std(), merged[merged["starter"]]["production"].std())

    def test_new_season_regresses_to_the_mean_and_heals(self):
        st = pd.DataFrame({"player_id": ["A"], "production": [90.0], "games": [17], "injured_weeks": [5], "injury_total": [8],
                           "refuses_extension": [True], "ask_prev": [5e6]})
        out = PS.new_season(st).iloc[0]
        self.assertAlmostEqual(out["production"], 70.0)
        self.assertEqual((out["injured_weeks"], out["games"], bool(out["refuses_extension"])), (0, 0, False))


class Injuries(unittest.TestCase):
    def rate(self, position, durability, starter, n=40000):
        rng = np.random.default_rng(0)
        weeks = [PS.injury_weeks(position, durability, starter, rng) for _ in range(n)]
        return np.mean([w > 0 for w in weeks]), weeks

    def test_rates_depend_on_position_durability_and_role(self):
        rb, _ = self.rate("RB", 75, True)
        qb, _ = self.rate("QB", 75, True)
        k, _ = self.rate("K", 75, True)
        self.assertGreater(rb, qb)
        self.assertGreater(qb, 3 * k)
        self.assertGreater(self.rate("RB", 60, True)[0], self.rate("RB", 95, True)[0])
        self.assertGreater(rb, 2 * self.rate("RB", 75, False)[0])

    def test_a_starter_gets_hurt_a_few_times_per_career_season(self):
        rate, _ = self.rate("DL", 75, True)
        self.assertTrue(0.03 <= rate <= 0.08, rate)                        # ~ 50 % de chances d'une blessure sur 17 semaines
        self.assertTrue(0.35 <= 1 - (1 - rate) ** 17 <= 0.75)

    def test_durations_are_mostly_short_with_some_season_ending(self):
        _, weeks = self.rate("RB", 70, True, 120000)
        hurt = [w for w in weeks if w > 0]
        self.assertGreater(np.mean([w <= 3 for w in hurt]), 0.6)
        self.assertTrue(0.04 < np.mean([w == PS.SEASON_ENDING_WEEKS for w in hurt]) < 0.14)

    def test_injured_players_miss_games_and_heal_week_by_week(self):
        players = make_players(8, 9)
        st = fresh_status(players)
        st.loc[0, ["injured_weeks", "injury_total"]] = [2, 2]
        pid = st.loc[0, "player_id"]
        ctx = {t: (0.0, 0.0) for t in players["team"].unique()}
        rng = np.random.default_rng(10)
        before = st.loc[0, "production"]
        for expected in (1, 0):
            st, _ = PS.week_update(st, players, ctx, rng)
            row = st[st["player_id"] == pid].iloc[0]
            self.assertEqual(row["injured_weeks"], expected)
            self.assertEqual(row["games"], 0)                                # n'a pas joué
            self.assertEqual(row["production"], before)


class Extensions(unittest.TestCase):
    def test_refusals_only_concern_last_year_players_and_depend_on_context(self):
        status = PS.ensure(PS.empty_status(), pd.DataFrame({"player_id": [f"P{i}" for i in range(3000)]}), [f"P{i}" for i in range(3000)])
        base = {"player_id": [f"P{i}" for i in range(3000)], "years": [1] * 3000, "grade_rank_fraction": [0.5] * 3000, "team_win_pct": [0.5] * 3000}
        rng = np.random.default_rng(11)
        out = PS.draw_refusals(status, pd.DataFrame(base), rng)
        rate = out["refuses_extension"].mean()
        self.assertTrue(0.25 <= rate <= 0.45, rate)
        stars = PS.draw_refusals(status, pd.DataFrame({**base, "grade_rank_fraction": [0.0] * 3000, "team_win_pct": [0.2] * 3000}), rng)
        depth = PS.draw_refusals(status, pd.DataFrame({**base, "grade_rank_fraction": [1.0] * 3000, "team_win_pct": [0.8] * 3000}), rng)
        self.assertGreater(stars["refuses_extension"].mean(), depth["refuses_extension"].mean() + 0.1)
        long_contracts = PS.draw_refusals(status, pd.DataFrame({**base, "years": [3] * 3000}), rng)
        self.assertFalse(long_contracts["refuses_extension"].any())

    def test_decision_rules(self):
        self.assertEqual(PS.extension_decision(10e6, 9.9e6, False)[0], True)
        self.assertEqual(PS.extension_decision(10e6, 9.0e6, False)[0], False)
        self.assertEqual(PS.extension_decision(10e6, 10.5e6, True)[0], False)             # il refuse de prolonger
        self.assertEqual(PS.extension_decision(10e6, 13.0e6, True)[0], True)              # ...sauf à 130 % de son prix

    def test_ai_extends_only_eligible_players(self):
        players = pd.DataFrame({"player_id": [f"P{i}" for i in range(2000)], "years": [1] * 1000 + [3] * 1000,
                                "starter": [True] * 2000, "age": [27] * 2000})
        status = PS.ensure(PS.empty_status(), pd.DataFrame({"player_id": players["player_id"]}), players["player_id"])
        status.loc[:299, "refuses_extension"] = True                                     # 300 refusent
        status.loc[300:399, "injured_weeks"] = 3                                         # 100 blessés
        chosen = set(PS.ai_extension_candidates(players, status, np.random.default_rng(12), 0.2))
        ids = lambda a, b: {f"P{i}" for i in range(a, b)}
        self.assertFalse(chosen & ids(0, 400))                 # ni refus ni blessés
        self.assertFalse(chosen & ids(1000, 2000))             # ni contrats longs
        self.assertTrue(len(chosen) > 50)

    def test_extension_length_depends_on_age(self):
        rng = np.random.default_rng(13)
        young = np.mean([PS.extension_years(24, rng) for _ in range(500)])
        old = np.mean([PS.extension_years(33, rng) for _ in range(500)])
        self.assertGreater(young, old + 1.5)


if __name__ == "__main__":
    unittest.main()
