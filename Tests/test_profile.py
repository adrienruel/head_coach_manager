"""Création du personnage : un seul pool de points, fiches coach / GM selon le mode, head coach installé, suivi après un licenciement."""
import os
import shutil
import sys
import tempfile
import unittest

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from Game import oc_career, profile  # noqa: E402

CHAR = {"name": "Jean TEST", "age": 40, "side": "offense", "scheme": "West Coast", "boosts": {"play_calling": 10}, "gm_boosts": {"negotiation": 10}}


class Build(unittest.TestCase):
    def test_gm_only_has_a_gm_sheet_and_no_coach(self):
        b = profile.build("gm", CHAR)
        self.assertIsNone(b["coach"])
        self.assertEqual(b["gm"]["negotiation"], 62)
        self.assertEqual(b["gm"]["trading"], 52)

    def test_coach_only_has_no_gm_sheet(self):
        b = profile.build("coach", CHAR)
        self.assertIsNone(b["gm"])
        self.assertEqual(b["coach"]["play_calling"], 60)

    def test_dual_mode_shares_one_pool(self):
        b = profile.build("gm_coach", {**CHAR, "boosts": {"play_calling": 20, "teaching": 15}, "gm_boosts": {"negotiation": 15}})
        self.assertEqual((b["coach"]["play_calling"], b["gm"]["negotiation"]), (70, 67))
        with self.assertRaises(ValueError):                               # 51 > 50
            profile.build("gm_coach", {**CHAR, "boosts": {"play_calling": 20, "teaching": 16}, "gm_boosts": {"negotiation": 15}})
        with self.assertRaises(ValueError):                               # un seul rôle : 40 maximum
            profile.build("coach", {**CHAR, "boosts": {"play_calling": 20, "teaching": 20, "discipline": 1}})

    def test_a_gm_cannot_start_with_both_skills_at_the_top(self):
        with self.assertRaises(ValueError):
            profile.build("gm", {**CHAR, "gm_boosts": {"negotiation": 18, "trading": 18}})

    def test_gm_boosts_are_ignored_outside_gm_modes_and_validated(self):
        self.assertIsNone(profile.build("coach", CHAR)["gm"])
        with self.assertRaises(ValueError):
            profile.build("gm", {**CHAR, "gm_boosts": {"scouting": 5}})

    def test_legacy_calls_without_character(self):
        self.assertEqual(profile.build("gm_coach", None)["coach"], None)
        with self.assertRaises(ValueError):
            profile.build("career", None)
        with self.assertRaises(ValueError):
            profile.build("gm", {**CHAR, "name": " "})


class HeadCoach(unittest.TestCase):
    def setUp(self):
        self.old = os.getcwd()
        self.tmp = tempfile.mkdtemp()
        shutil.copytree(os.path.join(ROOT, "Coaches"), os.path.join(self.tmp, "Coaches"), ignore=shutil.ignore_patterns("__pycache__"))
        os.chdir(self.tmp)
        self.addCleanup(os.chdir, self.old)

    def test_install_replaces_the_hc_and_follows_to_the_new_team(self):
        tc = pd.read_csv("Coaches/team_coaches.csv")
        teams = sorted(tc[tc["Position"] == "HC"]["Team"])[:2]
        save = {"team": teams[0], "year": 2030, "mode": "coach"}
        b = profile.build("coach", CHAR)
        profile.install(save, b, "coach")
        tc = pd.read_csv("Coaches/team_coaches.csv")
        self.assertEqual(tc[tc["Coach"] == oc_career.USER_COACH_ID].iloc[0][["Team", "Position"]].tolist(), [teams[0], "HC"])
        self.assertTrue(profile.move_head_coach(save, teams[1]))
        tc = pd.read_csv("Coaches/team_coaches.csv")
        mine = tc[tc["Coach"] == oc_career.USER_COACH_ID]
        self.assertEqual(mine.iloc[0][["Team", "Position"]].tolist(), [teams[1], "HC"])
        self.assertEqual(len(tc[(tc["Team"] == teams[0]) & (tc["Position"] == "HC")]), 1)       # l'ancien club a de nouveau un head coach


if __name__ == "__main__":
    unittest.main()
