"""Assignations partagées (FootballEngine/assignments.py) : blocs et protections des OL, tâches des DL."""
import os
import sys
import unittest
from types import SimpleNamespace as N
from unittest import mock

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from FootballEngine import assignments as A  # noqa: E402
from FootballEngine import knowledge as K  # noqa: E402
from FootballEngine.playbook import PASS_CONCEPTS, RUN_PLAYS  # noqa: E402
from Game import playbook_learning as PL  # noqa: E402


def player(pos, mastery=None, exp=3, learning=70):
    return N(position=pos, exp=exp, a={"learning": learning}, mastery=mastery or {})


class Mapping(unittest.TestCase):
    def test_every_play_has_a_block_or_a_protection(self):
        for p in RUN_PLAYS:
            self.assertIn(A.run_block(p), A.RUN_BLOCKS)
            self.assertEqual(len(A.skills_for("OL", p)), 1)
        for c in PASS_CONCEPTS:
            self.assertIn(A.pass_protection(c), A.PASS_PROTECTIONS)
            self.assertEqual(len(A.skills_for("OL", c)), 1)

    def test_assignments_are_shared_between_plays(self):
        self.assertEqual(A.skills_for("OL", "power_left"), A.skills_for("OL", "trap_right"))
        self.assertNotEqual(A.skills_for("OL", "power_left"), A.skills_for("OL", "stretch_left"))
        self.assertEqual(A.skills_for("OL", "verticals"), A.skills_for("OL", "post"))

    def test_other_positions_have_none(self):
        self.assertEqual(A.skills_for("QB", "power_left"), [])
        self.assertEqual(A.skills_for("WR", "slant"), [])
        self.assertEqual(A.skills_for("LB", "front:base"), [])

    def test_line_tasks_follow_the_front_and_the_blitz(self):
        self.assertEqual(A.skills_for("DL", "front:tite"), ["skill:dl:two_gap"])
        self.assertEqual(A.skills_for("DL", "front:wide_9"), ["skill:dl:edge"])
        self.assertEqual(A.skills_for("DL", "blitz:double_a"), ["skill:dl:stunt"])
        self.assertEqual(A.skills_for("DL", "blitz:corner"), [])
        self.assertEqual(A.skills_for("DL", "cov:cover_3"), [])

    def test_every_front_is_mapped(self):
        from FootballEngine.playbook import DEF_FRONTS
        self.assertTrue(set(DEF_FRONTS) <= set(A.DL_FRONT_TASK))


class Mastery(unittest.TestCase):
    def test_a_known_blocking_scheme_carries_over_to_another_play(self):
        ol = player("OL", {"skill:block:gap_power": 95.0})
        qb = player("QB", {"skill:block:gap_power": 95.0})
        self.assertGreater(K.mastery_of(ol, "trap_left"), 80.0)           # jamais travaillé, mais le schéma est connu
        self.assertEqual(K.mastery_of(qb, "trap_left"), K.default_mastery(3, 70))     # un autre poste ne s'en sert pas

    def test_the_play_itself_still_counts(self):
        a = player("OL", {"skill:block:gap_power": 90.0, "power_left": 90.0})
        b = player("OL", {"skill:block:gap_power": 90.0, "power_left": 20.0})
        self.assertGreater(K.mastery_of(a, "power_left"), K.mastery_of(b, "power_left"))
        self.assertLess(K.mastery_of(a, "power_left") - K.mastery_of(b, "power_left"), 0.2 * 70 + 0.1)   # poids du jeu propre : 15 %

    def test_without_data_nothing_changes(self):
        self.assertEqual(K.mastery_of(player("OL"), "power_left"), K.default_mastery(3, 70))

    def test_defensive_line_ignores_the_coverage(self):
        dl = player("DL", {"skill:dl:one_gap": 90.0, "front:base": 90.0, "cov:cover_3": 0.0})
        lb = player("LB", {"front:base": 90.0, "cov:cover_3": 0.0})
        keys = ["front:base", "cov:cover_3"]
        self.assertGreater(K.call_mastery(dl, keys), 85.0)
        self.assertLess(K.call_mastery(lb, keys), 50.0)


class Learning(unittest.TestCase):
    def book(self):
        players = pd.DataFrame({"player_id": ["a", "b"], "team": ["X", "X"], "position": ["OL", "QB"], "learning": [75, 75], "age": [26, 26], "exp": [4, 4]})
        with mock.patch.object(PL, "load", return_value=pd.DataFrame(columns=["player_id", "play", "mastery", "team"])):
            return PL.Book(players)

    def test_learning_a_play_trains_its_assignment(self):
        b = self.book()
        base = b.get("a", "skill:block:gap_power")
        b.learn("a", "power_left", 0.3)
        self.assertGreater(b.get("a", "skill:block:gap_power"), base)
        self.assertGreater(b.effective("a", "trap_left"), K.default_mastery(4, 75))      # profite d'un autre jeu du même schéma
        b.learn("b", "power_left", 0.3)
        self.assertEqual(b.get("b", "skill:block:gap_power"), b.default("b"))             # le QB n'a pas d'assignation

    def test_new_coordinator_keeps_the_shared_skills_he_still_uses(self):
        b = self.book()
        b.m[("a", "skill:block:gap_power")] = 90.0
        b.m[("a", "skill:block:outside_zone")] = 90.0
        PL._reset_for_coordinator(b, "X", "OC", {"power_left"})
        self.assertAlmostEqual(b.m[("a", "skill:block:gap_power")], 90.0 * PL.KEEP_SKILL)
        self.assertEqual(b.m[("a", "skill:block:outside_zone")], 0.0)


if __name__ == "__main__":
    unittest.main()
