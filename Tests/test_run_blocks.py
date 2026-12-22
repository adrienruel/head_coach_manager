import os
import random
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import assignments as AS, custom_concept as CC, custom_play as CP, plays2d, resolve as R, roster, run_blocks as BLK  # noqa: E402
from FootballEngine.playbook import COVERAGES, DEF_PERSONNEL, OFF_PERSONNEL, blitz_of  # noqa: E402


def concept(line=None, roles=()):
    return CC.clean({"kind": "run", "name": "R", "hole": "c", "scheme": "gap_power", "line": line or {},
                     "roles": [{"who": w, "job": j, "need": "any"} for w, j in roles]})


def build(d, side="left"):
    cp = CP.CustomPlay(CC.base_play(d), "11", "shotgun", CP.from_formation("shotgun", "11"), side, concept=d)
    return CP.build(cp)


class Assignments(unittest.TestCase):
    def test_line_follows_the_play_side(self):
        for side, near, far in (("left", "L", "R"), ("right", "R", "L")):
            b = build(concept({"pst": "down", "bsg": "pull_kick"}), side)
            self.assertTrue(b.legal, b.errors)
            self.assertEqual(b.concept.jobs[near + "T"], "down")
            self.assertEqual(b.concept.pullers, (far + "G",))

    def test_who_may_do_what(self):
        with self.assertRaises(ValueError):
            concept({"c": "crack"})
        self.assertFalse(build(concept(roles=[("n1", "pull_kick")])).legal)
        self.assertTrue(build(concept(roles=[("n1", "crack"), ("te", "kickout")]), "right").legal)

    def test_each_assignment_is_a_technique(self):
        key = CC.concept_id(concept({"c": "combo", "psg": "combo"}, [("te", "arc")]))
        self.assertIn("skill:block:combo", AS.skills_for("OL", key))
        self.assertIn("skill:block:arc", AS.skills_for("TE", key))
        self.assertIn("skill:block:combo", AS.all_skills("OL"))


class OnTheField(unittest.TestCase):
    def test_every_assignment_runs(self):
        off = R.build_off_unit(roster.load_team("Patriots").fresh(), OFF_PERSONNEL["11"])
        dfn = R.build_def_unit(roster.load_team("Bills").fresh(), DEF_PERSONNEL["nickel"])
        for job, (_label, groups, _help) in BLK.TASKS.items():
            d = concept({s: job for s in BLK.LINE_SPOTS} if "OL" in groups else None,
                        [(who, job) for who, g in (("te", "TE"), ("back", "RB"), ("n1", "WR")) if g in groups and who != "back"])
            b = next((x for x in (build(d, s) for s in ("left", "right")) if x.legal), build(d))
            self.assertTrue(b.legal, (job, b.errors))
            for i in range(20):
                res = plays2d.run_2d(off, dfn, b.concept, COVERAGES["cover_3"], (None, None), 70, 70, random.Random(i), formation="shotgun",
                                     blitz=blitz_of("none"), record=False, spots=b.spots)
                self.assertTrue(-20 <= res.yards <= 100, job)


if __name__ == "__main__":
    unittest.main()
