import unittest

import pandas as pd

from Game import position_change as C
from Players import roles


class Conversion(unittest.TestCase):
    def setUp(self):
        self.ratings = pd.read_csv(C.RATINGS)
        self.potentials = pd.read_csv(C.POTENTIALS)
        ol = self.ratings[self.ratings["position"] == "OL"]
        self.tackle = ol[roles.classify(ol) == "OT"].sort_values("grade", ascending=False).iloc[0]["player_id"]

    def row(self, pid):
        return self.ratings[self.ratings["player_id"] == pid].iloc[0]

    def test_the_new_role_replaces_the_old_one_and_costs_learning(self):
        before = self.row(self.tackle)["learning"]
        C.convert(self.tackle, "OL", "G", 2030, self.ratings, self.potentials, write=False)
        new = self.ratings[self.ratings["player_id"] == self.tackle]
        self.assertEqual(roles.classify(new).iloc[0], "G")
        self.assertLess(new.iloc[0]["learning"], before)

    def test_only_once_per_offseason(self):
        C.convert(self.tackle, "OL", "G", 2030, self.ratings, self.potentials, write=False)
        with self.assertRaises(ValueError):
            C.convert(self.tackle, "OL", "C", 2030, self.ratings, self.potentials, write=False)

    def test_far_positions_are_refused(self):
        with self.assertRaises(ValueError):
            C.convert(self.tackle, "QB", "", 2030, self.ratings, self.potentials, write=False)


if __name__ == "__main__":
    unittest.main()
