"""Les tableaux de draft doivent porter sur la classe de prospects actuelle : sinon l'écran Prospects reste vide."""
import os
import tempfile
import unittest

import pandas as pd

from Game import lifecycle


class DraftboardConsistency(unittest.TestCase):
    def setUp(self):
        self.cwd = os.getcwd()
        self.tmp = tempfile.mkdtemp()
        os.chdir(self.tmp)
        os.makedirs("Draft")
        os.makedirs("Teams")
        pd.DataFrame({"x": [1]}).to_csv("Teams/team_needs.csv")
        import Draft.draftboard as draftboard
        self.draftboard, self.orig = draftboard, draftboard.main
        self.calls = []
        draftboard.main = lambda: self.calls.append(1)

    def tearDown(self):
        self.draftboard.main = self.orig
        os.chdir(self.cwd)

    def write(self, prospects, board):
        pd.DataFrame({"player_id": prospects}).to_csv("Draft/all_prospects_ratings.csv", index=False)
        if board is not None:
            pd.DataFrame({"Team": "A", "player_id": board}).to_csv("Draft/draftboards.csv")

    def test_a_board_of_another_class_is_rebuilt(self):
        self.write(["P1", "P2"], ["OLD1", "OLD2"])
        self.assertTrue(lifecycle.ensure_draftboards())
        self.assertEqual(len(self.calls), 1)

    def test_a_missing_board_is_built(self):
        self.write(["P1", "P2"], None)
        self.assertTrue(lifecycle.ensure_draftboards())

    def test_a_matching_board_is_left_alone(self):
        self.write(["P1", "P2"], ["P2", "P1"])
        self.assertFalse(lifecycle.ensure_draftboards())
        self.assertEqual(self.calls, [])

    def test_without_a_class_nothing_happens(self):
        self.assertFalse(lifecycle.ensure_draftboards())


if __name__ == "__main__":
    unittest.main()
