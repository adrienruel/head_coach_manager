"""Embauche et licenciement de votre staff (Game/staff.py)."""
import os
import sys
import tempfile
import unittest

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from Coaches import coach_model as M  # noqa: E402
from Game import staff  # noqa: E402


def coach(cid, position="QB", secondary="", **kw):
    base = {"coach_id": cid, "name": f"N {cid}", "age": 45, "position": position, "secondary position": secondary,
            "scheme": "West Coast", "motivation": "winning", "played_pro": False, **{a: 60 for a in M.ATTRS}, **{"pot_" + a: 70 for a in M.ATTRS}, **{p: 50 for p in M.PHILOSOPHY}}
    base.update(kw)
    return base


class StaffTest(unittest.TestCase):
    def setUp(self):
        self._cwd = os.getcwd()
        self.tmp = tempfile.TemporaryDirectory()
        os.chdir(self.tmp.name)
        os.makedirs("Coaches")
        os.makedirs("Teams")
        pd.DataFrame({"Team": ["A", "B"], "City": ["x", "y"], "Conference": ["AFC", "NFC"], "Division": ["d", "e"]}).to_csv("Teams/team_info.csv", sep=";", index=False)
        pd.DataFrame([coach("H1", "QB"), coach("O1", "QB"), coach("Q1", "QB"), coach("W1", "WR", "QB"), coach("D1", "DL"),
                      coach("OTHER", "QB"), coach("STAR", "QB", **{a: 99 for a in M.ATTRS})]).to_csv("Coaches/coaches.csv", index=False)
        pd.DataFrame([["A", "HC", "H1", 3], ["A", "OC", "O1", 2], ["A", "QB", "Q1", 2], ["B", "QB", "OTHER", 2]],
                     columns=["Team", "Position", "Coach", "contract"]).to_csv("Coaches/team_coaches.csv", index=False)
        self.save = {"team": "A", "year": 2028, "phase": "resign"}

    def tearDown(self):
        os.chdir(self._cwd)
        self.tmp.cleanup()

    def test_view_lists_every_role_and_vacancies(self):
        view = staff.staff_view(self.save)
        roles = {r["role"]: r["coach"] for r in view["roles"]}
        self.assertEqual(len(roles), 14)
        self.assertEqual(roles["HC"]["coach_id"], "H1")
        self.assertIsNone(roles["DC"])

    def test_fire_then_hire_a_free_coach(self):
        staff.fire_coach(self.save, "QB")
        self.assertIsNone({r["role"]: r["coach"] for r in staff.staff_view(self.save)["roles"]}["QB"])
        result = staff.hire_coach(self.save, "QB", "W1", 3)
        self.assertTrue(result["accepted"])
        tc = pd.read_csv("Coaches/team_coaches.csv")
        self.assertEqual(tc[(tc.Team == "A") & (tc.Position == "QB")]["Coach"].iloc[0], "W1")
        self.assertEqual(tc[(tc.Team == "A") & (tc.Position == "QB")]["contract"].iloc[0], 3)

    def test_cannot_hire_into_an_occupied_role_or_a_coach_of_another_team(self):
        with self.assertRaises(ValueError):
            staff.hire_coach(self.save, "QB", "W1", 2)
        staff.fire_coach(self.save, "QB")
        with self.assertRaises(ValueError):
            staff.hire_coach(self.save, "QB", "OTHER", 2)
        with self.assertRaises(ValueError):
            staff.hire_coach(self.save, "QB", "W1", 9)

    def test_firing_an_empty_role_and_closed_windows_are_refused(self):
        with self.assertRaises(ValueError):
            staff.fire_coach(self.save, "DC")
        with self.assertRaises(ValueError):
            staff.fire_coach({**self.save, "phase": "season"}, "QB")
        with self.assertRaises(ValueError):
            staff.hire_coach({**self.save, "phase": "season"}, "DC", "D1", 2)

    def test_stars_refuse_an_unattractive_team(self):
        staff.fire_coach(self.save, "HC")
        result = staff.hire_coach(self.save, "HC", "STAR", 3)
        self.assertFalse(result["accepted"])
        self.assertIn("compétitive", result["reason"])

    def test_staff_coach_can_double_up_with_a_penalty(self):
        cands = {c["coach_id"]: c for c in staff.candidates(self.save, "DC")["players"]}
        self.assertTrue(cands["O1"]["in_staff"])
        self.assertTrue(cands["O1"]["willing"])
        self.assertNotIn("OTHER", cands)                                  # employé ailleurs
        alone = M.fit_rating(coach("X", "DL"), "DC", "DL", "")
        self.assertGreater(alone, cands["O1"]["rating"])                  # un OC (attaque) fait un mauvais DC
        before = staff.candidates(self.save, "HC")["players"]
        doubled = next(c for c in before if c["coach_id"] == "O1")        # O1 : OC, candidat HC en plus (rôle supérieur)
        self.assertEqual(doubled["other_roles"], ["OC"])

    def test_rating_reflects_role_and_specialty(self):
        tactician = coach("T", "QB", play_calling=95, gameplanning=95, player_developpement=30, teaching=40)
        teacher = coach("E", "QB", play_calling=40, gameplanning=40, player_developpement=95, teaching=95)
        self.assertGreater(M.fit_rating(tactician, "OC", "QB", ""), M.fit_rating(teacher, "OC", "QB", ""))
        self.assertGreater(M.fit_rating(teacher, "QB", "QB", ""), M.fit_rating(tactician, "QB", "QB", ""))
        self.assertGreater(M.fit_rating(teacher, "QB", "QB", "WR"), M.fit_rating(teacher, "WR", "QB", "WR"))      # poste principal > secondaire
        self.assertLess(M.fit_rating(teacher, "DL", "QB", ""), M.fit_rating(teacher, "QB", "QB", ""))


if __name__ == "__main__":
    unittest.main()
