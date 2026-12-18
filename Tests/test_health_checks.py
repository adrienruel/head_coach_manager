import os
import tempfile
import unittest

import pandas as pd

from Game import health_checks as H


def history(**columns):
    return pd.DataFrame(columns)


class Strength(unittest.TestCase):
    def _metrics(self, wins):
        old = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "Games", "2030"))
            pd.DataFrame({"Team": [f"T{i}" for i in range(len(wins))], "Wins": wins, "Losses": [17 - w for w in wins], "Ties": 0, "PF": 400, "PA": 400}) \
                .to_csv(os.path.join(tmp, "Games", "2030", "season_standings.csv"), index=False)
            try:
                os.chdir(tmp)
                return H._domination_metrics(2030)
            finally:
                os.chdir(old)

    def test_the_spread_of_true_strength_removes_the_luck(self):
        luck_only = self._metrics([8, 9] * 16)                          # écart de victoires du hasard seul (4,25 de variance) : aucune différence de force
        self.assertAlmostEqual(luck_only["true_strength_std"], 0.0)
        spread = self._metrics([2, 5, 6, 8, 9, 11, 12, 15] * 4)
        self.assertGreater(spread["true_strength_std"], 0.1)

    def test_a_wider_league_has_a_wider_strength(self):
        narrow, wide = self._metrics([6, 7, 8, 9, 10, 11] * 5 + [8, 9]), self._metrics([2, 4, 7, 10, 13, 15] * 5 + [8, 9])
        self.assertGreater(wide["true_strength_std"], narrow["true_strength_std"])

    def test_the_new_thresholds_alert(self):
        self.assertTrue(any("Spread of team sack totals" in a for a in H.extra_alerts(history(team_sacks_std=[18.0] * 5))))
        self.assertTrue(any("Spread of true team strength" in a for a in H.extra_alerts(history(true_strength_std=[0.19] * 5))))
        self.assertEqual(H.extra_alerts(history(team_sacks_std=[9.0] * 5, true_strength_std=[0.14] * 5)), [])


class Alerts(unittest.TestCase):
    def test_a_three_peat_is_a_dynasty(self):
        out = H.extra_alerts(history(champion=["A", "B", "B", "B", "C"]))
        self.assertIn("Dynasty: B won 3 titles in a row", out)
        self.assertEqual(H.extra_alerts(history(champion=["A", "B", "B", "C"])), [])

    def test_thresholds_use_the_mean_of_the_last_seasons(self):
        self.assertEqual(H.extra_alerts(history(home_win_pct=[0.40, 0.56, 0.56, 0.56, 0.56, 0.56])), [])
        self.assertTrue(any("Home team win rate too low" in a for a in H.extra_alerts(history(home_win_pct=[0.49] * 5))))

    def test_perfect_seasons_and_data_problems_are_reported(self):
        out = H.extra_alerts(history(dom_perfect=[0, 1, 0], bad_teams_without_guards=[0, 0, 4]))
        self.assertIn("Undefeated regular seasons: 1 over 3 seasons", out)
        self.assertIn("Data: Teams with fewer than 2 guards: 4", out)


if __name__ == "__main__":
    unittest.main()
