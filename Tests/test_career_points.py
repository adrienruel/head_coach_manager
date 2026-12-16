"""Progression par le salaire : points par palier, coût croissant, dépense libre entre les fiches coach et GM."""
import os
import sys
import tempfile
import unittest
from unittest import mock

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from Coaches import coach_model as M  # noqa: E402
from Game import career_points as CP  # noqa: E402
from Game.oc_career import USER_COACH_ID  # noqa: E402


class Points(unittest.TestCase):
    def setUp(self):
        self.old = os.getcwd()
        self.tmp = tempfile.mkdtemp()
        os.chdir(self.tmp)
        os.makedirs("Coaches")
        row = {"coach_id": USER_COACH_ID, **{a: 52 for a in M.ATTRS}, **{"pot_" + a: 60 for a in M.ATTRS}}
        pd.DataFrame([row]).to_csv("Coaches/coaches.csv", index=False)
        pd.DataFrame([{"Team": "A", "Position": "OC", "Coach": USER_COACH_ID, "contract": 3, "salary": 4_000_000.0}]).to_csv("Coaches/team_coaches.csv", index=False)
        self.save = {"team": "A", "year": 2030, "mode": "career", "user_gm": {"negotiation": 55, "trading": 55, "seasons": 0}}
        p = mock.patch("Game.core.write_save", lambda s: None)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(os.chdir, self.old)

    def test_cost_grows_with_level(self):
        costs = [CP.point_cost(v) for v in (52, 59, 60, 67, 68, 76, 84, 90)]
        self.assertEqual(costs, [1, 1, 2, 2, 3, 4, 5, 5])

    def test_each_palier_pays_half_once(self):
        a = CP.award(self.save, "regular")
        self.assertAlmostEqual(a, round(4.0 * CP.POINTS_PER_MILLION * 0.5, 2))
        self.assertEqual(CP.award(self.save, "regular"), 0.0)            # idempotent
        b = CP.award(self.save, "playoffs")
        self.assertAlmostEqual(self.save["career_points"]["banked"], a + b)

    def test_season_cap(self):
        pd.DataFrame([{"Team": "A", "Position": "HC", "Coach": USER_COACH_ID, "contract": 3, "salary": 40_000_000.0}]).to_csv("Coaches/team_coaches.csv", index=False)
        self.assertEqual(CP.season_points(self.save), CP.SEASON_CAP)

    def test_spend_on_both_sheets_with_rising_cost(self):
        self.save["career_points"] = {"banked": 10.0, "paid": [], "log": []}
        # mode carrière sans pouvoir de GM : seule la fiche coach est ouverte
        with mock.patch("Game.modes.controls_gm", return_value=True):
            v = CP.spend(self.save, "coach", "play_calling", 3)           # 52 -> 55 : 3 points
            self.assertEqual(self.save["career_points"]["banked"], 7.0)
            v = CP.spend(self.save, "gm", "negotiation", 2)               # 55 -> 57 : 2 points
            self.assertEqual(self.save["user_gm"]["negotiation"], 57)
            self.assertEqual(v["banked"], 5.0)
        row = pd.read_csv("Coaches/coaches.csv").iloc[0]
        self.assertEqual(int(row["play_calling"]), 55)
        self.assertGreaterEqual(int(row["pot_play_calling"]), 55)

    def test_not_enough_points_and_closed_sheet(self):
        self.save["career_points"] = {"banked": 0.5, "paid": [], "log": []}
        with self.assertRaises(ValueError):
            CP.spend(self.save, "coach", "play_calling", 1)
        with mock.patch("Game.modes.controls_gm", return_value=False):
            with self.assertRaises(ValueError):
                CP.spend(self.save, "gm", "trading", 1)


if __name__ == "__main__":
    unittest.main()
