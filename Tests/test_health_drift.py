"""Dérive avec les années dans le Health check (Game/health_drift.py) : ce qui bouge est signalé, ce qui est stable ou bruité ne l'est pas."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Game import health_checks, health_drift as H, health_leagues, league_health as L  # noqa: E402

YEARS = np.arange(2026, 2051)
WEIGHTS = {"QB": {"accuracy": 0.27, "carrying": 0.01}, "WR": {"catching": 0.17}}


def _noise(seed, sd):
    return np.random.default_rng(seed).normal(0, sd, len(YEARS))


class Compare(unittest.TestCase):
    def test_a_steady_rise_is_an_alert_and_still_moves(self):
        found = H.compare(85 + 0.4 * np.arange(25) + _noise(1, 0.3), 4)
        self.assertTrue(found["alert"] and found["moving"])
        self.assertAlmostEqual(found["change"], 7.6, delta=0.8)

    def test_a_rise_that_stopped_is_settled(self):
        found = H.compare(np.minimum(78 + 1.0 * np.arange(25), 88) + _noise(2, 0.2), 4)
        self.assertTrue(found["alert"])
        self.assertFalse(found["moving"])

    def test_chance_alone_gives_no_alert(self):
        hits = sum(H.compare(23 + _noise(s, 1.2), 2.5)["alert"] for s in range(200))
        self.assertLessEqual(hits, 2)

    def test_short_runs_are_not_judged(self):
        self.assertIsNone(H.compare(np.arange(7), 1))
        self.assertIsNotNone(H.compare(np.arange(8), 1))


class Alerts(unittest.TestCase):
    def ratings(self):
        return pd.DataFrame({"year": YEARS, "QB accuracy": 85 + 0.35 * np.arange(25), "QB carrying": 60 + 0.5 * np.arange(25), "WR catching": 85 + _noise(3, 0.5)})

    def test_only_what_counts_in_the_grade_gives_an_alert(self):
        lines = H.rating_alerts(self.ratings(), WEIGHTS)
        self.assertEqual(len(lines), 1, lines)
        self.assertIn("Drift of QB accuracy", lines[0])
        self.assertIn("still rising", lines[0])

    def test_the_list_stays_short(self):
        wide = pd.DataFrame({"year": YEARS, **{f"QB skill{i}": 60 + 0.5 * np.arange(25) for i in range(30)}})
        lines = H.rating_alerts(wide)
        self.assertEqual(len(lines), H.MAX_RATING_ALERTS + 1)
        self.assertIn("20 more", lines[-1])

    def test_stats_of_the_health_check(self):
        history = pd.DataFrame({"year": YEARS, "completion_pct": 64 + 0.25 * np.arange(25), "points_per_team": 22.5 + _noise(4, 0.8)})
        lines = H.stat_alerts(history)
        self.assertEqual(len(lines), 1, lines)
        self.assertIn("completion rate", lines[0])

    def test_every_watched_stat_exists_in_a_real_report(self):
        source = Path(health_checks.__file__).read_text(encoding="utf-8") + Path(L.__file__).read_text(encoding="utf-8")
        for key in H.STAT_LIMITS:
            stem = "_rate" if key.startswith("sit_") else key.replace("trades_", "")
            self.assertIn(stem, source, key)


class Files(unittest.TestCase):
    def test_table_and_history_are_written(self):
        history = pd.DataFrame({"year": YEARS, "completion_pct": 64 + 0.25 * np.arange(25)})
        ratings = pd.DataFrame({"year": YEARS, "QB accuracy": 85 + 0.35 * np.arange(25), "QB grade": 80.0, "QB age": 27.0})
        with tempfile.TemporaryDirectory() as d:
            H.write(d, history, ratings, WEIGHTS, L._write_atomic, "run")
            text = Path(d, H.TABLE_FILE).read_text(encoding="utf-8")
            self.assertIn("QB accuracy", text)
            self.assertIn("<--", text)
            self.assertEqual(len(H.load(d)), 25)
            self.assertTrue(os.path.exists(os.path.join(d, "history", "ratings_run.csv")))

    def test_a_snapshot_reads_the_starters_only(self):
        players = pd.DataFrame({"position": ["QB"] * 40, "grade": np.arange(40.0), "accuracy": np.arange(40.0), "age": 27})
        row = H.snapshot(2030, players, {"QB": {"accuracy": 1.0}}, {"QB": 1})
        self.assertAlmostEqual(row["QB accuracy"], np.arange(8, 40).mean())

    def test_leagues_files_are_read_together(self):
        with tempfile.TemporaryDirectory() as d:
            for i in (1, 2):
                os.makedirs(os.path.join(d, f"league_{i}"))
                pd.DataFrame({"year": YEARS, "QB accuracy": 85.0}).to_csv(os.path.join(d, f"league_{i}", H.RATINGS_FILE), index=False)
            both = health_leagues.gather(d, 2, H.RATINGS_FILE)
            self.assertEqual(sorted(both["league"].unique()), [1, 2])


if __name__ == "__main__":
    unittest.main()
