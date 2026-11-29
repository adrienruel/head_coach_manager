"""
Tests des fenêtres d'échanges (Game/trade_windows.py).
    python -m unittest Tests.test_trade_windows -v
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Game import trade_windows as TW  # noqa: E402


class Windows(unittest.TestCase):
    def test_every_offseason_step_has_a_trading_window(self):
        for phase in ("resign", "free_agency", "draft", "preseason"):
            self.assertTrue(TW.window(phase)["open"], phase)

    def test_closed_outside_the_game_flow(self):
        for phase in ("setup", "season_done"):
            self.assertFalse(TW.window(phase)["open"], phase)

    def test_each_week_before_the_deadline_opens_a_window(self):
        for week in range(0, TW.TRADE_DEADLINE_WEEK):
            w = TW.window("season", week)
            self.assertTrue(w["open"], week)
            self.assertIn(str(week + 1), w["label"])        # "avant la semaine N+1"

    def test_closes_after_the_deadline(self):
        for week in range(TW.TRADE_DEADLINE_WEEK, 18):
            self.assertFalse(TW.window("season", week)["open"], week)


class BulkSimulation(unittest.TestCase):
    last_window = TW.TRADE_DEADLINE_WEEK - 1

    def test_one_week_never_stops_early(self):
        for done in range(0, 17):
            self.assertEqual(TW.sim_target(done, 1, 17), (done + 1, False))

    def test_multi_week_sim_stops_before_the_last_window(self):
        self.assertEqual(TW.sim_target(0, 12, 17), (self.last_window, True))
        self.assertEqual(TW.sim_target(5, 4, 17), (self.last_window, True))
        self.assertEqual(TW.sim_target(0, "regular", 17), (self.last_window, True))

    def test_multi_week_sim_that_stays_before_the_deadline_is_untouched(self):
        self.assertEqual(TW.sim_target(0, 4, 17), (4, False))
        self.assertEqual(TW.sim_target(2, 5, 17), (7, False))
        self.assertEqual(TW.sim_target(0, self.last_window, 17), (self.last_window, False))

    def test_after_the_last_window_sim_goes_to_the_end(self):
        self.assertEqual(TW.sim_target(self.last_window, "regular", 17), (17, False))
        self.assertEqual(TW.sim_target(TW.TRADE_DEADLINE_WEEK, 4, 17), (13, False))
        self.assertEqual(TW.sim_target(15, 4, 17), (17, False))      # plafonné à la fin de la saison

    def test_a_user_always_gets_every_window_by_repeating_the_bulk_command(self):
        """Quoi qu'on fasse, impossible de sauter la fenêtre précédant la semaine de deadline."""
        for requested in (2, 3, 4, "regular"):
            done, seen = 0, set()
            while done < 17:
                seen.add(done)
                done, _ = TW.sim_target(done, requested, 17)
            self.assertIn(self.last_window, seen, requested)


if __name__ == "__main__":
    unittest.main()
