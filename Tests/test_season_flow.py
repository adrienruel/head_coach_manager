"""
Test d'enchaînement de la saison : « tout simuler » doit aller jusqu'aux playoffs malgré l'arrêt avant la deadline des échanges.
    python -m unittest Tests.test_season_flow -v
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Game import season, trade_windows  # noqa: E402


class PlaySeasonFlow(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self._orig = (season.start_season, season.sim_weeks, season.sim_playoffs)

        def fake_weeks(save, weeks, progress):
            target, stopped = trade_windows.sim_target(save.get("week", 0), weeks, 17)
            save["week"] = target
            save["regular_done"] = target >= 17
            self.calls.append(("weeks", target, stopped))

        season.start_season = lambda save, progress: save.update(phase="season", week=0, regular_done=False)
        season.sim_weeks = fake_weeks
        season.sim_playoffs = lambda save, progress: self.calls.append(("playoffs",))

    def tearDown(self):
        season.start_season, season.sim_weeks, season.sim_playoffs = self._orig

    def test_full_simulation_continues_past_the_trade_deadline_stop(self):
        save = {"phase": "preseason"}
        season.play_season(save, lambda m: None)
        self.assertEqual(self.calls[0], ("weeks", trade_windows.TRADE_DEADLINE_WEEK - 1, True))      # s'arrête avant la deadline
        self.assertEqual(self.calls[1], ("weeks", 17, False))                                         # puis va au bout
        self.assertEqual(self.calls[-1], ("playoffs",))
        self.assertTrue(save["regular_done"])

    def test_from_a_season_in_progress(self):
        save = {"phase": "season", "week": 12, "regular_done": False}
        season.play_season(save, lambda m: None)
        self.assertEqual(self.calls, [("weeks", 17, False), ("playoffs",)])


if __name__ == "__main__":
    unittest.main()
