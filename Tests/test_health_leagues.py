"""
Plusieurs ligues en parallèle (Game/health_leagues.py) : lignes de commande, partage des coeurs, rapport commun.
    python -m unittest Tests.test_health_leagues -v
"""
import os
import sys
import unittest

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Game import health_leagues as H  # noqa: E402


class Leagues(unittest.TestCase):
    def test_each_league_has_its_own_report_and_never_exports(self):
        lines = H.commands(["8", "--from-preset", "--leagues=3", "--report-dir=night"], 3, "night")
        self.assertEqual(len(lines), 3)
        for i, line in enumerate(lines, 1):
            self.assertEqual(line[2:], ["Game.league_health", "8", "--from-preset", "--no-export", f"--report-dir=night/league_{i}"])

    def test_options_that_write_the_real_files_are_refused(self):
        for bad in ("--cycle", "--inplace", "--export-state-at=5"):
            with self.assertRaises(SystemExit):
                H.commands(["8", bad], 2, "x")

    def test_cores_are_shared(self):
        self.assertEqual([H.workers_per_league(n, 16) for n in (1, 4, 8, 40)], [12, 4, 2, 1])

    def test_alert_labels_ignore_the_numbers(self):
        self.assertEqual(H._label("Completion percentage too low: 59.41 (minimum 60.0)"), H._label("Completion percentage too low: 57.02 (minimum 60.0)"))

    def test_common_report(self):
        rows = pd.DataFrame([{"league": i, "year": 2026 + y, "wins_std": 3.0 + i, "points_per_team": 25.0, "hof_positions": 0} for i in (1, 2) for y in range(2)])
        from unittest import mock
        with mock.patch("Game.league_health.alerts", lambda g, ratings=None: ["Points too low: 3 (minimum 5)"] + (["Winless regular seasons: 1"] if g["wins_std"].iloc[0] > 4.5 else [])):
            text = H.summary(rows)
        self.assertIn("2 leagues, 4 seasons", text)
        line = next(x for x in text.splitlines() if x.startswith("wins_std"))
        self.assertEqual(line.split()[1:4], ["4.50", "4.00", "5.00"])
        self.assertTrue(line.endswith("<--"))
        self.assertNotIn("hof_positions", text)                                # pas encore mesurable après deux saisons
        self.assertIn("2/2  Points too low", text)
        self.assertIn("1/2  Winless", text)


if __name__ == "__main__":
    unittest.main()
