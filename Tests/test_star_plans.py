"""Réponse de l'attaque à un rusher dominant (double team / protection maximale) et de la défense à un receveur sur-sollicité."""
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from FootballEngine import resolve as R  # noqa: E402


class StarRusherPlan(unittest.TestCase):
    def plans(self, edge, quality=70.0, n=400):
        rng = random.Random(3)
        return [R.star_rusher_plan(edge, quality, rng) for _ in range(n)]

    def test_nothing_against_an_ordinary_rusher(self):
        self.assertEqual(set(self.plans(R.Tuning.STAR_HELP_EDGE - 1)), {None})

    def test_help_then_max_protection_as_the_rusher_gets_more_dominant(self):
        self.assertEqual(set(self.plans(R.Tuning.STAR_HELP_EDGE + 1)) - {None}, {"help"})
        self.assertEqual(set(self.plans(R.Tuning.STAR_MAX_EDGE + 1)) - {None}, {"max"})

    def test_a_better_coordinator_spots_him_more_often(self):
        n = lambda q: sum(p is not None for p in self.plans(R.Tuning.STAR_MAX_EDGE + 5, q))      # noqa: E731
        self.assertGreater(n(90.0), n(50.0))


class TargetWorkload(unittest.TestCase):
    def test_overused_receiver_loses_openness_faster(self):
        self.assertGreaterEqual(R.TARGET_FATIGUE, 3.0)
        self.assertLessEqual(R.TARGET_COMFORT, 7)


if __name__ == "__main__":
    unittest.main()
