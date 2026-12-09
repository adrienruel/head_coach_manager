import os
import tempfile
import unittest

import numpy as np
import pandas as pd

from Game import injury_loss as IL


class LastingLoss(unittest.TestCase):
    def test_minor_injuries_leave_nothing_and_complications_always_leave_a_mark(self):
        rng = np.random.default_rng(0)
        self.assertEqual(sum(IL.loss_points(2, False, 25, rng) for _ in range(200)), 0)
        self.assertTrue(all(IL.loss_points(3, True, 25, rng) >= 1 + IL.COMPLICATION_BONUS for _ in range(200)))

    def test_longer_injuries_cost_more_and_age_adds(self):
        rng = np.random.default_rng(1)
        mean = lambda w, age: np.mean([IL.loss_points(w, False, age, rng) for _ in range(3000)])
        self.assertGreater(mean(17, 25), mean(8, 25))
        self.assertGreater(mean(17, 33), mean(17, 25))

    def test_knee_injury_lowers_speed_and_agility_in_the_file_and_the_grade(self):
        src = pd.read_csv("Players/all_players_ratings.csv")
        wr = src[src["position"] == "WR"].iloc[:1].copy()
        wr["player_id"] = "TEST1"
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "r.csv")
            wr.to_csv(path, index=False)
            inj = [{"player_id": "TEST1", "weeks": 18, "part": "knees", "complication": True}]
            self.assertEqual(IL.apply(inj, np.random.default_rng(2), path), 1)
            after = pd.read_csv(path).iloc[0]
        lost = inj[0]["lost"]
        self.assertTrue(set(lost) <= {"speed", "agility"} and sum(lost.values()) >= 5)
        for a, k in lost.items():
            self.assertEqual(int(after[a]), int(wr.iloc[0][a]) - k)

    def test_no_file_write_without_a_serious_injury(self):
        self.assertEqual(IL.apply([{"player_id": "X", "weeks": 2, "part": "knees", "complication": False}], np.random.default_rng(0), "/nonexistent.csv"), 0)


if __name__ == "__main__":
    unittest.main()
