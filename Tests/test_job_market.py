"""Marché de l'emploi : contrat qui se décompte, offres avec durée / salaire, démission, sans poste, retour."""
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from Game import job_market as JM, modes, profile  # noqa: E402
from Game.oc_career import USER_COACH_ID  # noqa: E402

CHAR = {"name": "Jean TEST", "age": 40, "side": "offense", "scheme": "West Coast", "boosts": {"play_calling": 10}, "gm_boosts": {"negotiation": 10}}


class Market(unittest.TestCase):
    def setUp(self):
        self.old = os.getcwd()
        self.tmp = tempfile.mkdtemp()
        for d in ("Coaches", "Teams"):
            shutil.copytree(os.path.join(ROOT, d), os.path.join(self.tmp, d), ignore=shutil.ignore_patterns("__pycache__"))
        os.chdir(self.tmp)
        p = mock.patch("Game.core.write_save", lambda s: None)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(os.chdir, self.old)
        teams = sorted(pd.read_csv("Coaches/team_coaches.csv").query("Position == 'HC'")["Team"])
        self.teams = teams
        self.save = {"team": teams[0], "team_index": 0, "year": 2030, "phase": "season_done", "mode": "gm_coach"}
        profile.install(self.save, profile.build("gm_coach", CHAR), "gm_coach")
        self.wins = {t: 8 for t in teams}
        self.rng = np.random.default_rng(1)

    def test_without_a_job_you_are_not_asked_to_coach_the_preseason_game(self):
        from Game import preseason
        with mock.patch.object(preseason, "upcoming_game", lambda save: {"home": self.teams[0], "away": self.teams[1]}), \
                mock.patch.object(preseason, "live_played", lambda save: False):
            self.assertTrue(preseason._live_info(self.save, 1)["can"])
            self.save["unemployed"] = True
            info = preseason._live_info(self.save, 1)
        self.assertFalse(info["can"] or info["watch"])

    def test_start_contract_is_three_years_and_pays_the_sheets(self):
        c = self.save["user_contract"]
        self.assertEqual((c["role"], c["years_left"]), ("HCGM", 3))
        self.assertGreater(self.save["user_gm"]["salary"], 0)

    def test_shorter_contracts_pay_more_per_year(self):
        o = JM.options(10_000_000)
        self.assertEqual([x["years"] for x in o], [1, 2, 3, 4, 5])
        self.assertGreater(o[0]["salary"], o[2]["salary"])
        self.assertGreater(o[2]["salary"], o[4]["salary"])

    def test_contract_counts_down_then_expiry_offers_an_extension_and_other_clubs(self):
        for _ in range(2):
            self.assertEqual(JM.after_season(self.save, self.wins, self.rng, self.teams[1:5]), [])
        offers = JM.after_season(self.save, self.wins, self.rng, self.teams[1:5])
        self.assertEqual(self.save["user_contract"]["years_left"], 0)
        self.assertEqual(offers[0]["team"], self.teams[0])                  # prolongation du club actuel
        self.assertGreaterEqual(len(offers), 2)
        self.assertTrue(all(len(o["options"]) == 5 for o in offers))

    def test_declining_everything_leaves_you_unemployed_and_without_powers(self):
        JM.become_unemployed(self.save, "Fired")
        self.assertFalse(modes.controls_gm(self.save))
        self.assertFalse(modes.controls_coach(self.save))
        with self.assertRaises(ValueError):
            modes.check_route(self.save, "/api/fa_sign")
        tc = pd.read_csv("Coaches/team_coaches.csv")
        self.assertFalse((tc["Coach"] == USER_COACH_ID).any())
        self.assertEqual(len(tc[(tc["Team"] == self.teams[0]) & (tc["Position"] == "HC")]), 1)       # l'IA a recruté un head coach

    def test_new_offers_next_year_and_accepting_one(self):
        JM.become_unemployed(self.save, "Fired")
        offers = JM.after_season(self.save, self.wins, self.rng, self.teams[1:5])
        self.assertTrue(offers)
        o = offers[0]
        v = JM.accept(self.save, o["id"], 2, self.rng)
        self.assertFalse(v["unemployed"])
        self.assertEqual(self.save["team"], o["team"])
        self.assertEqual(self.save["user_contract"]["years_left"], 2)
        self.assertEqual(self.save["user_contract"]["salary"], next(x["salary"] for x in o["options"] if x["years"] == 2))
        self.assertTrue(modes.controls_gm(self.save))
        tc = pd.read_csv("Coaches/team_coaches.csv")
        self.assertEqual(tc[tc["Coach"] == USER_COACH_ID].iloc[0]["Team"], o["team"])

    def test_resign_only_at_the_end_of_the_season(self):
        self.save["phase"] = "season"
        with self.assertRaises(ValueError):
            JM.quit_job(self.save)
        self.save["phase"] = "season_done"
        self.assertTrue(JM.quit_job(self.save)["unemployed"])
        with self.assertRaises(ValueError):
            JM.quit_job(self.save)

    def test_offers_expire_when_the_season_starts(self):
        JM.become_unemployed(self.save, "Fired")
        offers = JM.after_season(self.save, self.wins, self.rng, self.teams[1:5])
        self.save["phase"] = "season"
        with self.assertRaises(ValueError):
            JM.accept(self.save, offers[0]["id"], 3)


if __name__ == "__main__":
    unittest.main()
