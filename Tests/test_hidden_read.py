"""Traits cachés lus par les scouts : la marge suit leur note mentale."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from Game import hidden_read as HR  # noqa: E402


class HiddenRead(unittest.TestCase):
    def test_margin_follows_the_scout_mental_rating(self):
        bad = HR.estimate("Patriots", "p1", 1)
        good = HR.estimate("Patriots", "p1", 6)
        for t in HR.SD:
            self.assertGreater(bad[t]["margin"], good[t]["margin"])

    def test_own_players_are_read_better(self):
        self.assertGreater(HR.estimate("Patriots", "p1", 3)["clutch"]["margin"], HR.estimate("Patriots", "p1", 3, own=True)["clutch"]["margin"])

    def test_reading_is_stable_and_per_team(self):
        self.assertEqual(HR.estimate("Patriots", "p1", 3), HR.estimate("Patriots", "p1", 3))
        reads = {HR.estimate(t, "p1", 1)["clutch"]["value"] for t in ("Patriots", "Jets", "Bills", "Dolphins", "Colts")}
        self.assertGreater(len(reads), 1)

    def test_great_scout_is_close_to_the_truth(self):
        from FootballEngine import knowledge as KN
        errs = [abs(HR.estimate("Patriots", f"p{i}", 6, own=True)["clutch"]["value"] - KN.hidden_traits(f"p{i}")[1]) for i in range(200)]
        self.assertLess(sum(errs) / len(errs), 4.0)


if __name__ == "__main__":
    unittest.main()
