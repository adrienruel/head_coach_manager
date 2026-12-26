"""Départ du mode Carrière sur offres (Game/oc_career.start_offers) et nom du mode « God Mode »."""
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Game import modes, oc_career  # noqa: E402


class StartOffers(unittest.TestCase):
    def setUp(self):
        if not os.path.exists("Coaches/team_coaches.csv"):
            self.skipTest("no league files")

    def test_the_offers_come_from_teams_with_that_coordinator(self):
        import pandas as pd
        tc = pd.read_csv("Coaches/team_coaches.csv")
        for side, role in (("offense", "OC"), ("defense", "DC")):
            offers = oc_career.start_offers(2026, side, np.random.default_rng(3))
            self.assertGreaterEqual(len(offers), oc_career.START_OFFERS)
            teams = [o["team"] for o in offers]
            self.assertEqual(len(set(teams)), len(teams))
            self.assertTrue(set(teams) <= set(tc[tc["Position"] == role]["Team"]))
            self.assertTrue(all(o["role"] == role and o["reason"] and o["id"] for o in offers))

    def test_the_worst_unit_comes_first(self):
        offers = oc_career.start_offers(2026, "offense", np.random.default_rng(0))
        wins = [o["last_wins"] for o in offers if o["last_wins"] is not None]
        if len(wins) >= 2:
            self.assertLessEqual(wins[0], max(wins))


class Naming(unittest.TestCase):
    def test_the_full_mode_is_called_god_mode(self):
        self.assertEqual(modes.MODES["gm_coach"]["label"], "God Mode")
        self.assertEqual(modes.DEFAULT, "gm_coach")                 # l'identifiant des sauvegardes ne change pas


if __name__ == "__main__":
    unittest.main()
