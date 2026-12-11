"""
Tests des mesures et alertes de santé de la ligue (Game/league_health.py).
    python -m unittest Tests.test_league_health -v
"""
import os
import sys
import tempfile
import unittest

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Game import league_health as LH  # noqa: E402

POS = list(LH.STARTERS)


def league(seed=0, age_mean=26.5):
    rng = np.random.default_rng(seed)
    rows = []
    for t in range(32):
        for p in POS:
            for k in range(LH.STARTERS[p] + 2):
                rows.append({"player_id": f"{t}-{p}-{k}", "team": t, "position": p, "grade": rng.normal(80, 4), "age": int(np.clip(rng.normal(age_mean, 3), 21, 38))})
    return pd.DataFrame(rows)


def metrics(year=2030, wins=None, owner_weights=None, payroll_ratio=0.97, age_mean=26.5, champion="T00"):
    rng = np.random.default_rng(year)
    wins = wins if wins is not None else np.clip(rng.normal(8.5, 3, 32).round(), 0, 17)
    standings = pd.DataFrame({"Team": [f"T{i:02d}" for i in range(32)], "Wins": wins})
    cap = 300e6
    contracts = pd.DataFrame({"Team": list(range(32)) * 50, "Offer": [cap * payroll_ratio / 50] * 1600})
    owners = [f"T{i:02d}" for i in range(32)]
    w = owner_weights if owner_weights is not None else np.ones(32)
    capital = pd.DataFrame({"Owner": owners, "Value": np.asarray(w, dtype=float) * 1000})
    return LH.season_metrics(year, standings, champion, league(year, age_mean), contracts, capital, cap, 22.0, 4300.0)


class Measures(unittest.TestCase):
    def test_gini(self):
        self.assertAlmostEqual(LH.gini([1, 1, 1, 1]), 0.0)
        self.assertGreater(LH.gini([0, 0, 0, 100]), 0.7)
        self.assertEqual(LH.gini([]), 0.0)

    def test_metrics_of_a_normal_season(self):
        m = metrics()
        self.assertTrue(2.0 < m["wins_std"] < 4.0)
        self.assertAlmostEqual(m["payroll_ratio"], 0.97, places=2)
        self.assertEqual(m["teams_over_cap"], 0)
        self.assertAlmostEqual(m["pick_share_max"], 1 / 32, places=3)
        self.assertTrue(25 < m["starter_age"] < 29)

    def test_pick_hoarding_is_measured(self):
        w = np.ones(32)
        w[3] = 40
        m = metrics(owner_weights=w)
        self.assertGreater(m["pick_share_max"], 0.5)
        self.assertGreater(m["pick_gini"], 0.5)


class Alerts(unittest.TestCase):
    def history(self, **kwargs):
        kwargs.setdefault("owner_weights", np.linspace(0.6, 1.6, 32))          # capital de picks réaliste : de 2 % à 5 % selon l'équipe (pas une égalité parfaite)
        df = pd.DataFrame([metrics(2030 + i, champion=c, **kwargs) for i, c in enumerate(["A", "B", "C", "D", "E", "F"])])
        df["picks_min"] = 16                                                   # la fixture ne compte qu'un pick par équipe : on impose le minimum NFL actuel (16 sur 3 saisons)
        return df

    def test_a_healthy_league_has_no_alert(self):
        self.assertEqual(LH.alerts(self.history()), [])

    def test_a_team_below_14_picks_over_three_seasons_is_detected(self):
        h = self.history()
        h.loc[3, "picks_min"] = 12
        self.assertIn("Fewest picks held by a team", " | ".join(LH.alerts(h)))

    def test_a_dead_pick_market_and_a_pick_dynasty_are_detected(self):
        dead = " | ".join(LH.alerts(self.history(owner_weights=np.ones(32))))               # égalité parfaite : personne n'échange
        self.assertIn("too low", dead)
        rich = " | ".join(LH.alerts(self.history(owner_weights=np.r_[np.ones(31), 12.0])))  # une équipe à 28 % du capital
        self.assertIn("Max pick capital too high", rich)

    def test_dynasty_is_detected(self):
        h = pd.DataFrame([metrics(2030 + i, champion="T01") for i in range(6)])
        self.assertTrue(any("Dynasty" in a for a in LH.alerts(h)))

    def test_cap_and_age_and_picks_problems(self):
        h = self.history(payroll_ratio=1.25, age_mean=31.0, owner_weights=np.r_[np.ones(31), 60.0])
        text = " | ".join(LH.alerts(h))
        self.assertIn("Payroll", text)
        self.assertIn("Average Starter Age", text)
        self.assertIn("pick capital", text)
        self.assertIn("Teams over the cap", text)

    def test_parity_problems(self):
        flat = self.history(wins=np.full(32, 8.5))
        spread = self.history(wins=np.r_[np.full(16, 15.0), np.full(16, 1.0)])
        self.assertTrue(any("Standard deviation" in a and "too low" in a for a in LH.alerts(flat)))
        self.assertTrue(any("Standard deviation" in a and "too high" in a for a in LH.alerts(spread)))

    def test_grade_drift_is_detected(self):
        h = self.history()
        h["starter_grade"] = np.linspace(80, 85, len(h))                 # +5 points en 6 saisons
        self.assertTrue(any("grade drift" in a for a in LH.alerts(h)))
        h["starter_grade"] = 80.0
        self.assertFalse(any("grade drift" in a for a in LH.alerts(h)))

    def test_empty_history(self):
        self.assertEqual(LH.alerts(pd.DataFrame()), [])


class Report(unittest.TestCase):
    def test_report_files_are_written(self):
        h = pd.DataFrame([metrics(2030 + i, champion=f"C{i}") for i in range(5)])
        with tempfile.TemporaryDirectory() as d:
            LH.write_report(h, d)
            self.assertTrue(os.path.exists(os.path.join(d, "league_health.csv")))
            text = open(os.path.join(d, "league_health.txt"), encoding="utf-8").read()
            self.assertIn("Simulated seasons: 5", text)
            self.assertEqual(len(pd.read_csv(os.path.join(d, "league_health.csv"))), 5)


if __name__ == "__main__":
    unittest.main()


class PlayerStats(unittest.TestCase):
    def games(self, wr_yds_per_game=80, n_games=17):
        rows = []
        for team in ("A", "B"):
            rows.append({"player_id": f"QB{team}", "team": team, "targets": 0, "rec": 0, "rec_yds": 0, "pass_yds": 250, "pass_td": 2, "rush_yds": 5, "rush_td": 0,
                         "sacks": 0, "ints": 0, "tackles": 0})
        for g in range(n_games):
            rows.append({"player_id": "WRA", "team": "A", "targets": 9, "rec": 6, "rec_yds": wr_yds_per_game, "pass_yds": 0, "pass_td": 0, "rush_yds": 0,
                         "rush_td": 0, "sacks": 0, "ints": 0, "tackles": 0})
            rows.append({"player_id": "WRB", "team": "B", "targets": 5, "rec": 3, "rec_yds": 40, "pass_yds": 0, "pass_td": 0, "rush_yds": 0,
                         "rush_td": 0, "sacks": 0, "ints": 0, "tackles": 0})
        return pd.DataFrame(rows)

    def test_records_and_shares(self):
        m = LH.player_stat_metrics(self.games())
        self.assertEqual(m["stat_max_rec_yds"], 80 * 17)
        self.assertEqual(m["stat_max_rec"], 6 * 17)
        self.assertEqual(m["stat_n_rec_1500"], 0)
        self.assertAlmostEqual(m["stat_max_target_share"], 1.0)               # un seul receveur par équipe dans ce jeu de données
        self.assertEqual(LH.player_stat_metrics(None), {})

    def test_absurd_receiving_yards_raise_an_alert(self):
        ok = LH.season_metrics(2030, pd.DataFrame({"Team": ["A"], "Wins": [10]}), "A", pd.DataFrame({"player_id": ["x"], "team": [0], "position": ["WR"], "grade": [70.0],
                               "age": [25]}), pd.DataFrame({"Team": [0], "Offer": [1]}), pd.DataFrame({"Owner": ["A"], "Value": [1.0]}), 1.0, 22.0, 5000.0,
                               self.games(wr_yds_per_game=95))
        crazy = dict(ok, stat_max_rec_yds=3000.0, year=2031)
        history = pd.DataFrame([ok, crazy])
        text = " ".join(LH.alerts(history))
        self.assertIn("Best receiver's receiving yards too high", text)
        self.assertNotIn("Best receiver's receiving yards", " ".join(LH.alerts(history.iloc[:1])))
