"""Gérer l'avance en 2e mi-temps : moins de passes et l'horloge usée plus tôt quand on mène, selon l'écart, le temps et le coach (FootballEngine/ai.py)."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from FootballEngine import ai  # noqa: E402


def passes(quarter, clock, diff, aggressiveness=50.0, run_pass=50.0):
    return ai.situation_pass_prob(ai.State(1, 10, 40, quarter, clock, diff, aggressiveness), run_pass)


class Lead(unittest.TestCase):
    def test_the_bigger_the_lead_and_the_later_the_fewer_passes(self):
        even = passes(4, 800, 0)
        self.assertLess(passes(4, 800, 14), even - 0.05)
        self.assertLess(passes(4, 800, 24), passes(4, 800, 14))
        self.assertLess(passes(4, 500, 14), passes(3, 600, 14))

    def test_a_touchdown_lead_early_in_the_third_changes_almost_nothing(self):
        self.assertGreater(passes(3, 880, 7), passes(3, 880, 0) - 0.02)

    def test_a_careful_coach_sits_on_it_sooner(self):
        self.assertLess(passes(4, 800, 14, 10.0), passes(4, 800, 14, 90.0) - 0.04)
        self.assertGreater(ai.milk_window(21, 10.0), ai.milk_window(21, 90.0))

    def test_the_five_minute_offense_starts_earlier_with_a_big_lead(self):
        self.assertEqual(ai.milk_window(7), ai.MILK_Q4)
        self.assertEqual(ai.clock_mode(4, 600, 17), "milk")
        self.assertIsNone(ai.clock_mode(4, 600, 7))
        self.assertEqual(ai.clock_mode(3, 200, 31), "milk")
        self.assertIsNone(ai.clock_mode(3, 800, 14))


if __name__ == "__main__":
    unittest.main()
