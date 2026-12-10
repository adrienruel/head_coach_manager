"""Temps de jeu, croissance en saison, usure selon l'âge et préférence jeunes / vétérans du staff."""
import json
import os
import shutil
import sys
import tempfile
import unittest

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from Game import playing_time as PT  # noqa: E402
from Players import players_progression as PP  # noqa: E402
from FootballEngine import roster as R  # noqa: E402


class Wear(unittest.TestCase):
    def test_wear_grows_with_age(self):
        self.assertEqual(PP.wear_factor(25), 1.0)
        self.assertEqual(PP.wear_factor(28), 1.0)
        self.assertAlmostEqual(PP.wear_factor(30), 1.4)
        self.assertAlmostEqual(PP.wear_factor(33), 2.0)
        self.assertEqual(PP.wear_factor(45), PP.WEAR_AGE_MAX)

    def test_old_players_lose_more_per_idle_week(self):
        np.random.seed(0)
        young = sum(PP.layoff_loss("physical", 10, False, 24) for _ in range(2000))
        old = sum(PP.layoff_loss("physical", 10, False, 33) for _ in range(2000))
        self.assertGreater(old, 1.6 * young)


class PlayTime(unittest.TestCase):
    def test_play_multiplier(self):
        self.assertAlmostEqual(PP.play_multiplier(22, 0.0), PP.PLAY_GROWTH_MIN)
        self.assertAlmostEqual(PP.play_multiplier(22, 1.0), PP.PLAY_GROWTH_MAX)
        self.assertEqual(PP.play_multiplier(30, 1.0), 1.0)
        self.assertEqual(PP.play_multiplier(22, None), 1.0)

    def _growth(self, **kw):
        attrs = pd.DataFrame({"Attribute": ["speed"], "Category": ["technical"]})
        gains = []
        for seed in range(400):
            np.random.seed(seed)
            row = pd.Series({"age": 22, "position": "WR", "speed": 50.0})
            pot = pd.Series({"speed": 100.0})
            gains.append(PP.player_progression(row, pot, attrs, **kw)["speed"] - 50.0)
        return float(np.mean(gains))

    def test_starters_grow_faster_than_bench(self):
        self.assertGreater(self._growth(snap_share=1.0), 1.6 * self._growth(snap_share=0.0))

    def test_in_season_step_is_growth_only(self):
        attrs = pd.DataFrame({"Attribute": ["speed"], "Category": ["physical"]})
        for seed in range(200):
            np.random.seed(seed)
            old = PP.player_progression(pd.Series({"age": 34, "position": "WR", "speed": 80.0}), pd.Series({"speed": 90.0}), attrs, in_season=True, idle_weeks=8)
            self.assertEqual(old["speed"], 80.0)                           # ni déclin ni usure en saison
        self.assertGreaterEqual(self._growth(snap_share=1.0, in_season=True, growth_scale=0.2), 0.0)

    def test_total_growth_is_neutral_across_season_and_offseason(self):
        full = self._growth(snap_share=0.5)
        split = self._growth(snap_share=0.5, growth_scale=1 - PP.IN_SEASON_SHARE) + 2 * self._growth(snap_share=0.5, in_season=True, growth_scale=PP.IN_SEASON_SHARE / 2)
        self.assertAlmostEqual(split, full, delta=0.35 * full)


class Snaps(unittest.TestCase):
    def test_week_snaps_counts_both_sides(self):
        d = tempfile.mkdtemp()
        cwd = os.getcwd()
        try:
            os.chdir(d)
            os.makedirs("Games/2030/GameLogs")
            events = [{"type": "run", "on_field": {"offense": ["a", "b"], "defense": ["c"]}},
                      {"type": "pass", "on_field": {"offense": ["a"], "defense": ["c", "d"]}},
                      {"type": "kick", "on_field": {"offense": ["z"], "defense": []}}]
            json.dump(events, open("Games/2030/GameLogs/7_events.json", "w"))
            self.assertEqual(PT.week_snaps(2030, [7]), {"a": 2, "b": 1, "c": 2, "d": 1})
        finally:
            os.chdir(cwd)
            shutil.rmtree(d, ignore_errors=True)


class Counters(unittest.TestCase):
    def test_record_roundtrip_and_share(self):
        d = tempfile.mkdtemp()
        cwd = os.getcwd()
        try:
            os.chdir(d)
            os.makedirs("Games/2030/GameLogs")
            os.makedirs("Players")
            with open("Games/2030/GameLogs/7_events.json", "w") as f:
                json.dump([{"type": "run", "on_field": {"offense": ["a"], "defense": ["c"]}}] * 400, f)
            PT.record(2030, [7])
            PT.record(2030, [7])                                        # relu après écriture : l'index doit rester player_id
            self.assertAlmostEqual(PT.season_share()["a"], 1.0)
            PT.reset()
            self.assertEqual(PT.season_share(), {})
        finally:
            os.chdir(cwd)
            shutil.rmtree(d, ignore_errors=True)


class Youth(unittest.TestCase):
    def test_youth_bonus_signs(self):
        ages = pd.Series([22, 27, 33])
        young_coach = R.youth_bonus(ages, 100)
        self.assertGreater(young_coach[0], 0)
        self.assertEqual(young_coach[1], 0)
        self.assertLess(young_coach[2], 0)
        vets = R.youth_bonus(ages, 0)
        self.assertLess(vets[0], 0)
        self.assertGreater(vets[2], 0)
        self.assertTrue((R.youth_bonus(ages, 50) == 0).all())

    def test_default_youth_is_stable_and_spread(self):
        vals = [R._default_youth(f"Coach {i}") for i in range(200)]
        self.assertEqual(R._default_youth("X"), R._default_youth("X"))
        self.assertTrue(20 <= min(vals) and max(vals) <= 80 and max(vals) - min(vals) > 40)


if __name__ == "__main__":
    unittest.main()
