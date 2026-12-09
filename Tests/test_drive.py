"""Drive = vitesse de progression ; lu en interview (grosse erreur) ; attributs mentaux qui restent flous malgré le scouting."""
import os
import sys
import unittest

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from Players import development as dev  # noqa: E402
from Players.players_progression import player_progression  # noqa: E402
from Teams import scouting  # noqa: E402


class DriveSpeed(unittest.TestCase):
    def test_multiplier_follows_drive(self):
        self.assertAlmostEqual(dev.growth_multiplier(0.0, 2.0), dev.GROWTH_MAX_MULT)
        self.assertAlmostEqual(dev.growth_multiplier(0.0, -2.0), dev.GROWTH_MIN_MULT)
        self.assertGreater(dev.growth_multiplier(0.5, 1.0), dev.growth_multiplier(0.5, -1.0))

    def test_high_drive_progresses_faster_on_average(self):
        attrs = pd.DataFrame({"Attribute": ["speed", "awareness", "accuracy"], "Category": ["physical", "mental", "technical"]})
        pot = pd.Series({"speed": 99, "awareness": 99, "accuracy": 99})
        np.random.seed(5)

        def gain(drive_term, n=1500):
            total = 0.0
            for _ in range(n):
                row = pd.Series({"age": 21, "speed": 60, "awareness": 60, "accuracy": 60})
                out = player_progression(row, pot, attrs, dev=0.0, drive_term=drive_term)
                total += sum(out[a] - 60 for a in ("speed", "awareness", "accuracy"))
            return total / n

        self.assertGreater(gain(2.0), 1.25 * gain(-2.0))

    def test_drive_barely_moves_the_ceiling(self):
        self.assertLess(dev.DRIVE_W, dev.COACH_W)
        scores = dev.development_scores(pd.DataFrame({"player_id": ["A", "B"], "drive": [90, 30]}), pd.Series([np.nan, np.nan], index=["A", "B"]))
        self.assertLess(abs(scores.loc[0, "dev"] - scores.loc[1, "dev"]), 1.2 + 2 * dev.LUCK_W * 5)       # même coach : écart limité hors chance


class DriveInterview(unittest.TestCase):
    def setUp(self):
        self.pros = pd.DataFrame({"player_id": [f"P{i}" for i in range(800)], "position": "QB", "drive": np.random.default_rng(1).integers(30, 95, 800)})
        self.scouts = pd.Series({"QB_mental": 5})

    def err(self, factor):
        seen = scouting.perceived_drive("Patriots", self.pros, self.scouts, np.full(len(self.pros), factor))
        return float(np.std(seen - self.pros["drive"].values))

    def test_error_is_large_shrinks_with_scouting_but_never_vanishes(self):
        e1, e_half, e_low = self.err(1.0), self.err(0.5), self.err(0.1)
        self.assertGreater(e1, 6.0)
        self.assertLess(e_half, e1)
        self.assertAlmostEqual(e_low, e_half, places=6)                    # plancher : 0,1 revient à 0,5
        self.assertGreater(e_low, 3.0)

    def test_better_scouts_read_the_interview_better_and_the_read_is_stable(self):
        good = scouting.perceived_drive("Patriots", self.pros, pd.Series({"QB_mental": 6}))
        bad = scouting.perceived_drive("Patriots", self.pros, pd.Series({"QB_mental": 1}))
        true = self.pros["drive"].values
        self.assertLess(np.std(good - true), np.std(bad - true))
        again = scouting.perceived_drive("Patriots", self.pros, pd.Series({"QB_mental": 6}))
        self.assertTrue(np.array_equal(good, again))                          # même équipe, même joueur : même lecture


class MentalStaysBlurry(unittest.TestCase):
    def test_awareness_error_has_a_floor_unlike_physical(self):
        n = 3000
        ids = [f"X{i}" for i in range(n)]
        cats = pd.DataFrame({"Attribute": ["speed", "awareness"], "Category": ["physical", "mental"]})
        pos_df = pd.DataFrame({"player_id": ids, "speed": 70.0, "awareness": 70.0})
        pot = pd.DataFrame({"speed": 70.0, "awareness": 70.0}, index=ids)
        scouts = pd.Series({"QB_physical": 5, "QB_mental": 5, "potential": 5})
        z = scouting.team_normals("T", ids, len(cats))

        def error(att, factor):
            grade, _ = scouting.perceived_values("QB", pos_df, pot, pd.Series({att: 1.0}), scouts, cats, z, sd_factor=np.full(n, factor))
            return float(np.std(grade - 70.0))

        self.assertLess(error("speed", 0.3), 0.5 * error("speed", 1.0))        # le physique s'affine beaucoup
        self.assertGreater(error("awareness", 0.3), 0.8 * error("awareness", scouting.MENTAL_MIN_FACTOR))
        self.assertAlmostEqual(error("awareness", 0.3) / error("awareness", 1.0), scouting.MENTAL_MIN_FACTOR, delta=0.08)


if __name__ == "__main__":
    unittest.main()
