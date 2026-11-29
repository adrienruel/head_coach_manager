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
        return pd.DataFrame([metrics(2030 + i, champion=c, **kwargs) for i, c in enumerate(["A", "B", "C", "D", "E", "F"])])

    def test_a_healthy_league_has_no_alert(self):
        self.assertEqual(LH.alerts(self.history()), [])

    def test_dynasty_is_detected(self):
        h = pd.DataFrame([metrics(2030 + i, champion="T01") for i in range(6)])
        self.assertTrue(any("Dynastie" in a for a in LH.alerts(h)))

    def test_cap_and_age_and_picks_problems(self):
        h = self.history(payroll_ratio=1.25, age_mean=31.0, owner_weights=np.r_[np.ones(31), 60.0])
        text = " | ".join(LH.alerts(h))
        self.assertIn("Masse salariale", text)
        self.assertIn("Âge moyen", text)
        self.assertIn("capital de picks", text)
        self.assertIn("Équipes au-dessus du plafond", text)

    def test_parity_problems(self):
        flat = self.history(wins=np.full(32, 8.5))
        spread = self.history(wins=np.r_[np.full(16, 15.0), np.full(16, 1.0)])
        self.assertTrue(any("Écart-type" in a and "bas" in a for a in LH.alerts(flat)))
        self.assertTrue(any("Écart-type" in a and "haut" in a for a in LH.alerts(spread)))

    def test_grade_drift_is_detected(self):
        h = self.history()
        h["starter_grade"] = np.linspace(80, 85, len(h))                 # +5 points en 6 saisons
        self.assertTrue(any("Dérive" in a for a in LH.alerts(h)))
        h["starter_grade"] = 80.0
        self.assertFalse(any("Dérive" in a for a in LH.alerts(h)))

    def test_empty_history(self):
        self.assertEqual(LH.alerts(pd.DataFrame()), [])


class Report(unittest.TestCase):
    def test_report_files_are_written(self):
        h = pd.DataFrame([metrics(2030 + i, champion=f"C{i}") for i in range(5)])
        with tempfile.TemporaryDirectory() as d:
            LH.write_report(h, d)
            self.assertTrue(os.path.exists(os.path.join(d, "league_health.csv")))
            text = open(os.path.join(d, "league_health.txt"), encoding="utf-8").read()
            self.assertIn("Saisons simulées : 5", text)
            self.assertEqual(len(pd.read_csv(os.path.join(d, "league_health.csv"))), 5)


if __name__ == "__main__":
    unittest.main()
