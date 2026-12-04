"""Draft Prospects (Game/prospect_view.py) : lettres des prospects jamais scoutés, bruit stable, répartition des lettres.
    python -m unittest Tests.test_prospect_view -v
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Game import prospect_view as pv  # noqa: E402


class Letters(unittest.TestCase):
    def test_letters_follow_the_share_of_the_class(self):
        self.assertEqual(pv.letter_for(0.0), "A+")
        self.assertEqual(pv.letter_for(0.10), "A-")
        self.assertEqual(pv.letter_for(0.30), "B")
        self.assertEqual(pv.letter_for(0.99), "D")

    def test_noise_is_stable_per_team_player_and_label(self):
        z = pv._z("Patriots", 2027, "P1", "g")
        self.assertEqual(z, pv._z("Patriots", 2027, "P1", "g"))
        self.assertNotEqual(z, pv._z("Patriots", 2027, "P1", "p"))
        self.assertNotEqual(z, pv._z("Eagles", 2027, "P1", "g"))


if __name__ == "__main__":
    unittest.main()
