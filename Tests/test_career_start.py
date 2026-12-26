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


class FirstChoice(unittest.TestCase):
    """Le club où l'on est placé au départ fait partie des offres : l'accepter règle le contrat sans déplacer personne."""

    def test_accepting_the_placement_club_only_sets_the_contract(self):
        import tempfile

        import pandas as pd
        from Game import coach_hiring, core
        old = os.getcwd()
        with tempfile.TemporaryDirectory() as d:
            os.chdir(d)
            os.makedirs("Coaches")
            pd.DataFrame([{"Team": "Colts", "Position": "OC", "Coach": oc_career.USER_COACH_ID, "contract": 3, "salary": 1.0},
                          {"Team": "Bears", "Position": "OC", "Coach": "C2", "contract": 2, "salary": 2.0}]).to_csv(coach_hiring.TEAM_COACHES, index=False)
            offer = {"id": "x", "kind": "OC", "team": "Colts", "role": "OC", "label": "OC, Colts", "years": 5, "salary": 3.5}
            save = {"team": "Colts", "year": 2026, "career_mode": {"level": "oc1", "offers": [offer], "start_choice": True, "history": []}}
            real, core.write_save = core.write_save, lambda s: None
            try:
                oc_career.apply_offer(save, "x")
            finally:
                core.write_save = real
                os.chdir(old)
            tc = pd.read_csv(os.path.join(d, "Coaches", "team_coaches.csv")) if os.path.exists(os.path.join(d, "Coaches", "team_coaches.csv")) else None
        self.assertEqual(save["team"], "Colts")
        self.assertNotIn("start_choice", save["career_mode"])
        self.assertEqual(save["career_mode"]["offers"], [])
        me = tc[tc["Coach"] == oc_career.USER_COACH_ID].iloc[0]
        self.assertEqual((me["Team"], int(me["contract"]), float(me["salary"])), ("Colts", 5, 3.5))
        self.assertEqual(len(tc), 2)                                       # personne n'a été déplacé ni remplacé


class Purview(unittest.TestCase):
    """Un coordinateur dirige son côté du ballon : camp, focus d'entraînement et création de jeux ; pas l'autre côté."""

    def save(self, level):
        return {"team": "Colts", "year": 2026, "career_mode": {"level": level, "side": "offense" if level.startswith("oc") else "defense"}}

    def test_an_offensive_coordinator(self):
        s = self.save("oc1")
        self.assertTrue(oc_career.route_allowed(s, "/api/training_camp_run")[0])
        self.assertTrue(oc_career.route_allowed(s, "/api/training_focus")[0])
        self.assertTrue(oc_career.route_allowed(s, "/api/designer_save")[0])
        self.assertFalse(oc_career.route_allowed(s, "/api/defense_camp_run")[0])
        self.assertFalse(oc_career.route_allowed(s, "/api/front_save")[0])

    def test_a_defensive_coordinator(self):
        s = self.save("dc1")
        self.assertTrue(oc_career.route_allowed(s, "/api/defense_camp_run")[0])
        self.assertTrue(oc_career.route_allowed(s, "/api/training_focus")[0])
        self.assertTrue(oc_career.route_allowed(s, "/api/coverage_save")[0])
        self.assertFalse(oc_career.route_allowed(s, "/api/training_camp_run")[0])
        self.assertFalse(oc_career.route_allowed(s, "/api/designer_save")[0])


class Naming(unittest.TestCase):
    def test_the_full_mode_is_called_god_mode(self):
        self.assertEqual(modes.MODES["gm_coach"]["label"], "God Mode")
        self.assertEqual(modes.DEFAULT, "gm_coach")                 # l'identifiant des sauvegardes ne change pas


if __name__ == "__main__":
    unittest.main()
