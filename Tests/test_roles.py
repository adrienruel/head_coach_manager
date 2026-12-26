"""Rôles précis (OT/G/C, DE/DT, ILB/OLB ; RB et FB ont chacun leur poste) : classification, composition automatique, malus hors rôle, fullback dans le moteur."""
import os
import random
import sys
import unittest

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import playbook, resolve, roster  # noqa: E402
from Players import roles  # noqa: E402


class Classification(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.df = roles.add_roles(pd.read_csv("Players/all_players_ratings.csv"))

    def test_each_position_gets_its_roles_with_sensible_shares(self):
        counts = self.df.groupby(["position", "role"]).size()
        for pos, wanted in roles.ROLES.items():
            got = set(self.df[self.df["position"] == pos]["role"])
            self.assertEqual(got, set(wanted), pos)
        ol = self.df[self.df["position"] == "OL"]["role"].value_counts(normalize=True)
        self.assertTrue(0.12 < ol["C"] < 0.50 and 0.20 < ol["OT"] < 0.50 and 0.30 < ol["G"] < 0.50)      # ligue de départ : 46 % de C ; après quelques saisons, 20 à 30 %
        fb = (self.df["position"] == "FB").sum() / self.df["position"].isin(["RB", "FB"]).sum()
        self.assertTrue(0.05 < fb < 0.30 or fb == 0.0)                  # base d'avant le poste de fullback : aucun FB (Players/add_fullbacks.py)
        self.assertTrue((self.df[~self.df["position"].isin(list(roles.ROLES) + ["RB", "FB"])]["role"] == "").all())
        self.assertTrue((self.df[self.df["position"] == "RB"]["role"] == "RB").all())

    def test_guards_are_not_the_leftovers(self):
        ol = self.df[self.df["position"] == "OL"]
        by_role = ol.groupby("role")["grade"].mean()
        self.assertLess(by_role.max() - by_role["G"], 4.0)          # les guards valent les autres (dans la ligue de départ, ce sont les C de complément qui tirent leur poste vers le bas)
        stars = ol[ol["grade"] >= 80]["role"].value_counts(normalize=True)
        self.assertGreater(stars.get("G", 0), 0.20)

    def test_roles_follow_the_attributes(self):
        ot = self.df[self.df["role"] == "OT"]["pass_block_footwork"].mean()
        guard = self.df[self.df["role"] == "G"]["pass_block_footwork"].mean()
        self.assertGreater(ot, guard)
        dt, de = self.df[self.df["role"] == "DT"], self.df[self.df["role"] == "DE"]
        self.assertGreater(dt["size"].mean(), de["size"].mean())
        self.assertGreater(de["speed"].mean(), dt["speed"].mean())
        fb, rb = self.df[self.df["role"] == "FB"], self.df[self.df["role"] == "RB"]
        if len(fb):
            self.assertGreater(fb["run_block_strength"].mean(), rb["run_block_strength"].mean())

    def test_fullback_is_a_position(self):
        row = self.df[self.df["position"] == "RB"].iloc[[0]].assign(type="Fullback")
        self.assertEqual(roles.classify(row).iloc[0], "RB")                 # un running back de type « Fullback » reste un RB : il faut le passer au poste FB (migration)
        self.assertEqual(roles.classify(row.assign(position="FB")).iloc[0], "FB")
        self.assertTrue(roles.fullback_mask(row).iloc[0])


class AutoOrder(unittest.TestCase):
    def test_each_slot_gets_its_role_when_the_grade_gap_is_small(self):
        mk = lambda n, role, g: {"name": n, "role": role, "grade": g}  # noqa: E731
        ol = [mk("c1", "C", 90), mk("t1", "OT", 88), mk("t2", "OT", 87), mk("g1", "G", 86), mk("g2", "G", 85), mk("c2", "C", 80), mk("x", "G", 60)]
        order = [p["name"] for p in roles.auto_order("OL", ol)]
        self.assertEqual(order[:5], ["t1", "g1", "c1", "g2", "t2"])           # LT LG C RG RT
        self.assertEqual(sorted(order), sorted(p["name"] for p in ol))

    def test_no_end_plays_tackle_and_no_tackle_plays_end_when_the_swap_pays_off(self):
        mk = lambda n, role, g: {"name": n, "role": role, "grade": g}  # noqa: E731
        dl = [mk("dt1", "DT", 80), mk("dt2", "DT", 79), mk("dt3", "DT", 78), mk("de1", "DE", 77), mk("de2", "DE", 76), mk("de3", "DE", 60)]
        order = [p["name"] for p in roles.auto_order("DL", dl)]
        self.assertEqual(sorted(order[:4]), ["de1", "de2", "dt1", "dt2"])        # DT3 à 78 perdrait 3 points en bout de ligne : DE1/DE2 aux bouts
        self.assertEqual({order[0], order[3]}, {"de1", "de2"})
        self.assertEqual({order[1], order[2]}, {"dt1", "dt2"})

    def test_a_much_better_player_is_not_benched_for_a_specialist(self):
        mk = lambda n, role, g: {"name": n, "role": role, "grade": g}  # noqa: E731
        ol = [mk("star", "C", 99), mk("t1", "OT", 50), mk("g1", "G", 49), mk("g2", "G", 48), mk("t2", "OT", 47), mk("c1", "C", 46)]
        self.assertIn("star", [p["name"] for p in roles.auto_order("OL", ol)][:5])

    def test_misfit_only_when_out_of_role(self):
        self.assertEqual(roles.misfit("OL", 0, "OT"), 0.0)
        self.assertEqual(roles.misfit("OL", 2, "C"), 0.0)
        self.assertGreater(roles.misfit("OL", 0, "C"), roles.misfit("OL", 2, "OT"))
        self.assertGreater(roles.misfit("DL", 0, "DT"), 0.0)
        self.assertEqual(roles.misfit("LB", 0, "OLB"), 0.0)


class InTheEngine(unittest.TestCase):
    def test_out_of_role_player_loses_points_in_the_match(self):
        team = roster.load_team("Patriots").fresh()
        off = resolve.build_off_unit(team, playbook.OFF_PERSONNEL["11"])
        placed = [(i, p) for i, p in enumerate(off.ol)]
        for i, p in placed:
            self.assertEqual(p.misfit, roles.misfit("OL", i, p.role))
        p = off.ol[0]
        base = p["speed"]
        p.misfit += 4.0
        self.assertAlmostEqual(base - p["speed"], 4.0)

    def test_two_back_sets_use_a_fullback_and_one_back_sets_do_not(self):
        found_fb = False
        for name in ("Patriots", "Chiefs", "Bills", "Jets", "Ravens", "Browns", "Eagles", "Cowboys", "Packers", "Bears"):
            team = roster.load_team(name).fresh()
            if not team.players.get("FB"):
                continue
            found_fb = True
            one = resolve.build_off_unit(team, playbook.OFF_PERSONNEL["11"])
            two = resolve.build_off_unit(roster.load_team(name).fresh(), playbook.OFF_PERSONNEL["21"])
            self.assertTrue(all(p.position != "FB" for p in one.rbs))
            self.assertEqual(two.rbs[1].role, "FB")
            self.assertEqual(two.fb, two.rbs[1])
            self.assertNotEqual(two.rbs[0].position, "FB")
        self.assertTrue(found_fb or not any(roster.load_team(n).players.get("FB") for n in ("Patriots", "Chiefs")))


if __name__ == "__main__":
    unittest.main()


class LinebackerAndSafetyRoles(unittest.TestCase):
    def test_safeties_have_free_and_strong_and_slots_place_them(self):
        mk = lambda n, role, g: {"name": n, "role": role, "grade": g}  # noqa: E731
        order = [p["name"] for p in roles.auto_order("S", [mk("ss", "SS", 80), mk("fs", "FS", 79), mk("x", "FS", 70)])]
        self.assertEqual(order[:2], ["fs", "ss"])                                   # FS puis SS
        lb = [p["name"] for p in roles.auto_order("LB", [mk("o1", "OLB", 80), mk("i1", "ILB", 79), mk("o2", "OLB", 78), mk("i2", "ILB", 70)])]
        self.assertEqual(lb[1], "i1")                                               # le MLB est un linebacker intérieur
        self.assertEqual(roles.misfit("S", 0, "SS"), roles.MISFIT)
        self.assertEqual(roles.misfit("LB", 1, "ILB"), 0.0)
