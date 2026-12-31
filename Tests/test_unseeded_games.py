"""Un match de ligue n'a pas de graine : ses tirages à part (aide au plaquage, motion) doivent quand même changer d'une action à l'autre."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from FootballEngine import roster
from FootballEngine.game import Game, simulate_game


class Unseeded(unittest.TestCase):
    def test_every_play_has_its_own_key(self):
        a, b = (Game(roster.load_team("Bears"), roster.load_team("Lions")) for _ in range(2))
        self.assertTrue(a._motion_key())
        self.assertEqual(a._motion_key(), a._motion_key())
        self.assertNotEqual(a._motion_key(), b._motion_key())

    def test_assisted_tackles_are_shared(self):
        r = simulate_game(roster.load_team("Bears"), roster.load_team("Lions"), keep_traces=False)
        for s in r.stats.values():
            if s["tackles"] >= 6:
                self.assertLess(s["assist_tackles"], s["tackles"], s["name"])
        self.assertGreater(sum(s["assist_tackles"] > 0 for s in r.stats.values()), 10)


if __name__ == "__main__":
    unittest.main()
