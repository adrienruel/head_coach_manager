import os
import unittest

from FootballEngine import roster


class HiddenBonus(unittest.TestCase):
    """Coachs + cohésion + moral : le bonus caché d'un joueur est plafonné."""

    def sheet(self, chem_pts, morale_pts):
        p = roster.Player("P1", "A B", "WR", "X", {"speed": 80.0}, 80.0)
        p.morale_pts = morale_pts
        return roster.TeamSheet("T", {"WR": [p]}, chem_pts=chem_pts).fresh().players["WR"][0]

    def test_bonus_is_capped_both_ways(self):
        self.assertAlmostEqual(self.sheet(3.0, 1.0).boost, roster.HIDDEN_BONUS_CAP)
        self.assertAlmostEqual(self.sheet(-3.0, -1.0).boost, -roster.HIDDEN_BONUS_CAP)

    def test_small_bonus_is_unchanged(self):
        base = self.sheet(0.0, 0.0).boost
        self.assertAlmostEqual(self.sheet(0.0, 0.2).boost, base + 0.2)


if __name__ == "__main__":
    unittest.main()
