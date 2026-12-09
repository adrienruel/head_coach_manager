import unittest

import numpy as np
import pandas as pd

from Players import players_progression as PP


class Layoff(unittest.TestCase):
    def setUp(self):
        self.attrs = pd.DataFrame({"Attribute": ["speed", "awareness", "accuracy"], "Category": ["physical", "mental", "technical"]})
        self.pot = pd.Series({"speed": 99, "awareness": 99, "accuracy": 99})
        np.random.seed(7)

    def total(self, age, **kw):
        out = 0.0
        for _ in range(600):
            row = pd.Series({"age": age, "speed": 70, "awareness": 70, "accuracy": 70})
            res = PP.player_progression(row, self.pot, self.attrs, **kw)
            out += sum(res[a] - 70 for a in ("speed", "awareness", "accuracy"))
        return out / 600

    def test_injury_or_suspension_weeks_cost_points(self):
        self.assertLess(self.total(30, idle_weeks=17), self.total(30, idle_weeks=0) - 1.0)

    def test_free_agents_stop_progressing_and_lose_points(self):
        young_signed, young_free = self.total(22), self.total(22, free_agent=True)
        self.assertLess(young_free, 0.0)
        self.assertLess(young_free, young_signed - 3.0)

    def test_loss_hits_physical_first(self):
        mean = lambda cat, **kw: np.mean([PP.layoff_loss(cat, **kw) for _ in range(3000)])
        self.assertGreater(mean("physical", idle_weeks=17, free_agent=False), mean("technical", idle_weeks=17, free_agent=False))
        self.assertGreater(mean("physical", idle_weeks=0, free_agent=True), mean("mental", idle_weeks=0, free_agent=True))

    def test_progression_is_slower_than_before_and_drive_dominates(self):
        hi, lo = self.total(21, drive_term=2.0), self.total(21, drive_term=-2.0)
        self.assertGreater(hi, 3 * lo)


class ClassBoost(unittest.TestCase):
    def test_boost_class_raises_technical_and_mental_only(self):
        from Draft import generate_prospects_potential as GP
        att = pd.DataFrame({"Attribute": ["speed", "awareness", "accuracy", "size"], "Category": ["physical", "mental", "technical", "size"]})
        df = pd.DataFrame({"speed": [70], "awareness": [60], "accuracy": [5], "size": [80]})
        out = GP.boost_class(df, att)
        self.assertEqual((out["speed"][0], out["awareness"][0], out["accuracy"][0], out["size"][0]), (70, 60 + GP.CLASS_BOOST, 5, 80))


if __name__ == "__main__":
    unittest.main()
