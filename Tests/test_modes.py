"""Modes de jeu GM / Coach / GM + Coach (Game/modes.py) et leurs effets."""
import os
import sys
import tempfile
import unittest

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from Game import modes, season  # noqa: E402


class Modes(unittest.TestCase):
    def test_default_is_the_full_mode_and_unknown_values_fall_back(self):
        self.assertEqual(modes.mode_of({}), "gm_coach")
        self.assertEqual(modes.mode_of({"mode": "nonsense"}), "gm_coach")
        self.assertTrue(modes.controls_gm({}) and modes.controls_coach({}))

    def test_each_mode_holds_the_right_roles(self):
        self.assertEqual((modes.controls_gm({"mode": "gm"}), modes.controls_coach({"mode": "gm"})), (True, False))
        self.assertEqual((modes.controls_gm({"mode": "coach"}), modes.controls_coach({"mode": "coach"})), (False, True))
        self.assertEqual((modes.controls_gm({"mode": "gm_coach"}), modes.controls_coach({"mode": "gm_coach"})), (True, True))

    def test_listing_describes_the_three_modes(self):
        self.assertEqual([m["id"] for m in modes.listing()], ["gm", "coach", "gm_coach"])
        self.assertTrue(all(m["detail"] for m in modes.listing()))


class GmModeDepthChart(unittest.TestCase):
    def test_gm_mode_drops_your_custom_depth_chart_but_keeps_the_others(self):
        cwd = os.getcwd()
        tmp = tempfile.TemporaryDirectory()
        os.chdir(tmp.name)
        try:
            os.makedirs("Rosters")
            pd.DataFrame({"team": ["Eagles", "Eagles", "Giants"], "position": ["QB", "WR", "QB"], "rank": [1, 1, 1], "player_id": ["a", "b", "c"]}).to_csv(
                "Rosters/depth_chart.csv", index=False)
            season._reset_user_depth({"team": "Eagles"})
            left = pd.read_csv("Rosters/depth_chart.csv")
            self.assertEqual(list(left["team"]), ["Giants"])
        finally:
            os.chdir(cwd)
            tmp.cleanup()


if __name__ == "__main__":
    unittest.main()
