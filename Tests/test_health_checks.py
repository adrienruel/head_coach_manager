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


class NewFeatures(unittest.TestCase):
    """Contrôles des situations, du no huddle, des audibles, de l'usure et des playoffs (journaux de match fabriqués)."""

    @staticmethod
    def _play(down=1, dist=10, yard=30, **call):
        return {"type": "pass", "yards": 5, "first_down": False, "situation": {"down": down, "distance": dist, "yard_line": yard, "quarter": 2, "clock": 600, "offense": "A", "defense": "B"},
                "offense_call": call, "on_field": {"offense": ["p1"], "defense": ["p2"]}}

    def _run(self, files, status=None):
        import json
        old = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "Games", "2030", "GameLogs"))
            for name, events in files.items():
                with open(os.path.join(tmp, "Games", "2030", "GameLogs", f"{name}_events.json"), "w", encoding="utf-8") as f:
                    json.dump(events, f)
            try:
                os.chdir(tmp)
                return H._feature_metrics(2030)
            finally:
                os.chdir(old)

    def test_situation_rates_no_huddle_and_audibles(self):
        plays = [self._play(down=3, dist=12, no_huddle=(i % 4 == 0), audible=("check" if i % 2 else None),
                            audible_info={"offense": {"result": "ok" if i % 2 else "forgot"}}) for i in range(400)]
        for i, e in enumerate(plays):
            e["first_down"] = i % 4 == 0
            e["yards"] = 9 if e["offense_call"]["audible"] else 5
        m = self._run({"1": plays})
        self.assertAlmostEqual(m["sit_third_long_rate"], 0.25)
        self.assertAlmostEqual(m["no_huddle_share"], 25.0)
        self.assertAlmostEqual(m["audible_share"], 50.0)
        self.assertAlmostEqual(m["audible_yards_gap"], 4.0)

    def test_a_player_hurt_in_a_round_is_caught_if_he_plays_the_next(self):
        hurt = {"type": "injury", "players": {"player": {"id": "p9"}}, "situation": {}, "offense_call": {}, "on_field": {}}
        back = self._play()
        back["on_field"] = {"offense": ["p9"], "defense": []}
        m = self._run({"WC_1": [hurt], "DR_1": [back]})
        self.assertEqual(m["playoff_injured_played"], 1)
        self.assertEqual(self._run({"WC_1": [hurt], "DR_1": [self._play()]})["playoff_injured_played"], 0)

    def test_the_situation_reference_alerts_when_the_engine_drifts(self):
        self.assertTrue(any("and long" in a for a in H.extra_alerts(history(sit_third_long_rate=[0.45] * 5))))
        self.assertEqual(H.extra_alerts(history(sit_third_long_rate=[0.28] * 5)), [])

    def test_new_thresholds_alert(self):
        self.assertTrue(any("no huddle" in a for a in H.extra_alerts(history(no_huddle_share=[40.0] * 5))))
        self.assertTrue(any("Wear of the teams" in a for a in H.extra_alerts(history(playoff_wear_gap=[-3.0] * 5))))


class PlayoffFiles(unittest.TestCase):
    def test_every_playoff_game_is_counted_not_one_per_round(self):
        import json
        old = os.getcwd()
        hurt = {"type": "injury", "players": {"player": {"id": "p9"}}, "situation": {}, "offense_call": {}, "on_field": {}}
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "Games", "2030", "GameLogs"))
            for name in ("WC_1", "WC_2", "WC_3", "DR_1", "DR_2", "CCG_AFC", "CCG_NFC", "SB"):
                with open(os.path.join(tmp, "Games", "2030", "GameLogs", f"{name}_events.json"), "w", encoding="utf-8") as f:
                    json.dump([hurt], f)
            try:
                os.chdir(tmp)
                m = H._feature_metrics(2030)
            finally:
                os.chdir(old)
        self.assertAlmostEqual(m["playoff_injuries_per_game"], 1.0)              # 8 matchs, 1 blessure chacun (avant : 4 fichiers lus, 4 matchs comptés au lieu de 8)
