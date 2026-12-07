import unittest

import numpy as np
import pandas as pd

from Draft import draft_preparation as dp


class HiddenPotential(unittest.TestCase):
    def setUp(self):
        n = 400
        self.ratings = pd.DataFrame({"player_id": [f"P{i}" for i in range(n)], "position": "WR", "speed": 70.0, "catching": 70.0, "grade": 70.0})
        self.pot = pd.DataFrame({"player_id": self.ratings["player_id"], "position": "WR", "speed": 80.0, "catching": 80.0})

    def test_spreads_potential_and_never_goes_below_current(self):
        from unittest import mock
        with mock.patch("Players.players_progression.compute_grades", lambda df, w: df[["speed", "catching"]].mean(axis=1)), \
                mock.patch("Players.players_progression._weights_by_position", lambda w: None), \
                mock.patch("pandas.read_csv", return_value=pd.DataFrame()):
            out = dp.apply_hidden_potential(self.ratings, self.pot.assign(potential_grade=80.0), sd=6.0, rng=np.random.default_rng(1))
        self.assertGreater(out["speed"].std(), 3.0)
        self.assertTrue((out["speed"] >= 70.0).all())
        self.assertTrue((out["potential_grade"] >= 70.0).all())
        self.assertGreater(out["speed"].max(), 85.0)               # une pépite peut avoir un potentiel bien au-dessus de ce que tout le monde voit


if __name__ == "__main__":
    unittest.main()
