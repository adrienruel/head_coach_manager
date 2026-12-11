"""Retraite : courbe d'âge par poste (âge moyen de dernière saison NFL), saisons sans équipe, blessures accumulées."""
import os
import sys
import unittest

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Players import players_progression as PP  # noqa: E402

R = PP.retirement_probability


class Retirement(unittest.TestCase):
    def test_nobody_young_retires_and_probability_grows_with_age(self):
        self.assertEqual(R(25, "WR"), 0.0)
        ps = [R(a, "LB") for a in range(27, 40)]
        self.assertTrue(all(b >= a for a, b in zip(ps, ps[1:])))
        self.assertGreater(R(36, "LB"), 0.7)

    def test_positions_follow_the_real_end_of_career_ages(self):
        self.assertLess(R(31, "QB"), R(31, "LB"))                 # un QB part plus tard
        self.assertLess(R(31, "OL"), R(31, "WR"))
        self.assertGreater(R(30, "RB"), R(30, "LB"))              # un RB plus tôt
        self.assertLess(R(33, "K"), R(33, "QB"))                  # les K / P durent le plus longtemps

    def test_a_player_without_a_team_gives_up_sooner(self):
        self.assertEqual(R(25, "WR", years_unsigned=0), 0.0)
        self.assertGreater(R(25, "WR", years_unsigned=1), 0.05)
        self.assertGreater(R(25, "WR", years_unsigned=2), R(25, "WR", years_unsigned=1))
        self.assertGreater(R(31, "WR", years_unsigned=1), R(25, "WR", years_unsigned=1))

    def test_accumulated_injuries_push_toward_retirement(self):
        self.assertEqual(R(26, "RB", injury_risk=0.2), 0.0)
        self.assertGreater(R(26, "RB", injury_risk=0.8), 0.15)
        self.assertGreater(R(30, "RB", injury_risk=0.8), R(30, "RB", injury_risk=0.1))

    def test_league_age_share_matches_the_nfl(self):
        """Population simulée sur 12 ans : ~10 % de 30 ans ou plus (NFL 2024), un joueur moyen part vers 27-28 ans."""
        rng = np.random.default_rng(1)
        ages = list(rng.choice(np.arange(22, 27), 1700, p=[.2, .25, .25, .15, .15]))
        for _ in range(12):
            ages = [a + 1 for a in ages if rng.random() >= R(a + 1, "LB", 70, 70)]
            ages += [22] * (1700 - len(ages))
        self.assertLess(np.mean(np.array(ages) >= 30), 0.16)


if __name__ == "__main__":
    unittest.main()
