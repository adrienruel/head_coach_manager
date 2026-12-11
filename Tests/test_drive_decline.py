"""Hygiène de travail : le drive freine (ou accélère) le déclin lié à l'âge, surtout le physique."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from Players import players_progression as PP  # noqa: E402


class DriveDecline(unittest.TestCase):
    def test_factor_is_neutral_at_average_drive_and_bounded(self):
        for cat in ("physical", "technical", "mental"):
            self.assertEqual(PP.drive_decline_factor(cat, 0.0), 1.0)
            self.assertLess(PP.drive_decline_factor(cat, 1.5), 1.0)
            self.assertGreater(PP.drive_decline_factor(cat, -1.5), 1.0)
            self.assertEqual(PP.drive_decline_factor(cat, 99.0), PP.DRIVE_DECLINE_BOUNDS[0])
            self.assertEqual(PP.drive_decline_factor(cat, -99.0), PP.DRIVE_DECLINE_BOUNDS[1])
        self.assertEqual(PP.drive_decline_factor("physical", float("nan")), 1.0)
        self.assertLess(PP.drive_decline_factor("physical", 2.0), PP.drive_decline_factor("technical", 2.0))
        self.assertLess(PP.drive_decline_factor("technical", 2.0), PP.drive_decline_factor("mental", 2.0))

    def test_a_disciplined_veteran_loses_less_than_a_careless_one(self):
        attributes = pd.DataFrame({"Attribute": ["speed", "accuracy", "awareness"], "Category": ["physical", "technical", "mental"]})
        base = pd.Series({"name": "x", "position": "WR", "age": 32, "speed": 80.0, "accuracy": 80.0, "awareness": 80.0})
        pot = pd.Series({"speed": 90.0, "accuracy": 90.0, "awareness": 90.0})

        def total_loss(drive_term, n=600):
            np.random.seed(3)
            lost = 0.0
            for _ in range(n):
                row = PP.player_progression(base.copy(), pot, attributes, drive_term=drive_term)
                lost += 240.0 - float(row[["speed", "accuracy", "awareness"]].sum())
            return lost / n
        self.assertLess(total_loss(2.0), total_loss(-2.0))


if __name__ == "__main__":
    unittest.main()
