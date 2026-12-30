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

    def test_every_offensive_position_has_techniques(self):
        self.assertEqual(A.skills_for("QB", "power_left"), ["skill:qb:handoff"])
        self.assertIn("skill:route:slant", A.skills_for("WR", "slant"))
        self.assertEqual(A.skills_for("RB", "stretch_left"), ["skill:run:outside_zone"])
        for pos in ("QB", "RB", "WR", "TE", "OL"):
            for play in list(RUN_PLAYS) + list(PASS_CONCEPTS):
                self.assertTrue(A.skills_for(pos, play), (pos, play))
                self.assertTrue(set(A.skills_for(pos, play)) <= set(A.all_skills(pos)), (pos, play))

    def test_a_drawn_route_uses_the_closest_technique(self):
        self.assertEqual(A.nearest_route("path:2,0;12,11"), "slant")

    def test_kickers_have_none(self):
        self.assertEqual(A.skills_for("K", "front:base"), [])
        self.assertEqual(A.skills_for("LB", "slant"), [])

    def test_back_seven_techniques_follow_the_call(self):
        self.assertEqual(A.skills_for("LB", "front:base"), ["skill:lb:run_fit"])
        self.assertEqual(A.skills_for("CB", "cov:cover_1"), ["skill:cb:man"])
        self.assertEqual(A.skills_for("CB", "cov:cover_3"), ["skill:cb:zone"])
        self.assertEqual(A.skills_for("S", "cov:cover_2"), ["skill:s:deep"])
        self.assertEqual(A.skills_for("S", "blitz:safety"), ["skill:s:blitz"])
        self.assertEqual(A.skills_for("CB", "front:base"), [])
        for pos in ("LB", "CB", "S"):
            self.assertLess(len(A.all_skills(pos)), 5)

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
        self.assertGreater(K.mastery_of(ol, "trap_left"), K.FAMILIARITY[0][1] * 75.0)   # jamais travaillé, mais le schéma est connu (le jeu inconnu reste raboté)
        self.assertLess(K.mastery_of(qb, "trap_left"), 40.0)              # la technique d'un autre poste ne lui sert pas

    def test_the_play_itself_still_counts(self):
        a = player("OL", {"skill:block:gap_power": 90.0, "power_left": 90.0})
        b = player("OL", {"skill:block:gap_power": 90.0, "power_left": 20.0})
        self.assertGreater(K.mastery_of(a, "power_left"), K.mastery_of(b, "power_left"))
        self.assertLess(K.mastery_of(a, "power_left") - K.mastery_of(b, "power_left"), 0.5 * 70)   # le jeu lui-même compte, la technique garde la plus grosse part

    def test_a_play_starts_at_zero_and_techniques_carry_it(self):
        self.assertEqual(K.own_mastery(player("WR"), "slant"), 0.0)
        self.assertAlmostEqual(K.mastery_of(player("OL"), "power_left"), K.FAMILIARITY[0][1] * A.WEIGHTS["OL"] * K.technique_default(3, 70))   # jeu inconnu : les techniques ne servent qu'en partie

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
        self.assertGreater(b.effective("a", "trap_left"), K.FAMILIARITY[0][1] * A.WEIGHTS["OL"] * K.technique_default(4, 75))   # profite d'un autre jeu du même schéma
        b.learn("b", "power_left", 0.3)
        self.assertNotIn(("b", "skill:block:gap_power"), b.m)                             # le QB n'apprend pas un bloc

    def test_new_offensive_coordinator_does_not_erase_techniques(self):
        b = self.book()
        b.m[("a", "skill:block:gap_power")] = 90.0
        b.m[("a", "skill:block:outside_zone")] = 90.0
        PL._reset_for_coordinator(b, "X", "OC", {"power_left"})
        self.assertEqual(b.m[("a", "skill:block:gap_power")], 90.0)
        self.assertEqual(b.m[("a", "skill:block:outside_zone")], 90.0)


class Staff(unittest.TestCase):
    def table(self, oc, ol, dc=40.0, dl=40.0):
        from FootballEngine import roster
        c = lambda v: roster.Coach(teaching=v)  # noqa: E731
        return {"X": {"OC": c(oc), "OL": c(ol), "DC": c(dc), "DL": c(dl), "QB": c(99.0)}}

    def test_a_play_depends_on_the_coordinator_only(self):
        with mock.patch("FootballEngine.roster.coach_table", return_value=self.table(40.0, 99.0)):
            low = PL._teaching("X")
        with mock.patch("FootballEngine.roster.coach_table", return_value=self.table(40.0, 10.0)):
            self.assertEqual(PL._teaching("X"), low)                 # le coach des OL ne change rien au jeu
        with mock.patch("FootballEngine.roster.coach_table", return_value=self.table(90.0, 10.0)):
            self.assertGreater(PL._teaching("X"), low)

    def test_an_assignment_depends_on_the_coordinator_and_the_position_coach(self):
        with mock.patch("FootballEngine.roster.coach_table", return_value=self.table(40.0, 40.0)):
            base = PL._skill_teaching("X", "OL")
        with mock.patch("FootballEngine.roster.coach_table", return_value=self.table(90.0, 40.0)):
            self.assertGreater(PL._skill_teaching("X", "OL"), base)
        with mock.patch("FootballEngine.roster.coach_table", return_value=self.table(40.0, 90.0)):
            better_coach = PL._skill_teaching("X", "OL")
            self.assertGreater(better_coach, base)
            self.assertEqual(PL._skill_teaching("X", "DL"), PL._skill_teaching("X", "DL"))
            self.assertLess(PL._skill_teaching("X", "DL"), better_coach)     # le coach des DL est resté moyen

    def test_a_good_position_coach_speeds_up_the_assignment_not_the_play(self):
        def run(ol):
            with mock.patch("FootballEngine.roster.coach_table", return_value=self.table(60.0, ol)):
                players = pd.DataFrame({"player_id": ["a"], "team": ["X"], "position": ["OL"], "learning": [75], "age": [26], "exp": [4]})
                with mock.patch.object(PL, "load", return_value=pd.DataFrame(columns=["player_id", "play", "mastery", "team"])):
                    b = PL.Book(players)
                PL._camp_gain(b, ["a"], ["power_left"], PL._teaching("X"), team="X")
                return b.get("a", "power_left"), b.get("a", "skill:block:gap_power")
        weak, strong = run(10.0), run(95.0)
        self.assertAlmostEqual(weak[0], strong[0])
        self.assertGreater(strong[1], weak[1])


if __name__ == "__main__":
    unittest.main()
