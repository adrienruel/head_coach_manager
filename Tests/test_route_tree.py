import os
import random
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import assignments as AS, custom_concept as CC, custom_play as CP, geometry as G, plays2d, resolve as R, roster, route_tree as RT  # noqa: E402
from FootballEngine.playbook import COVERAGES, DEF_PERSONNEL, OFF_PERSONNEL, PASS_CONCEPTS, blitz_of  # noqa: E402


def concept(route, who="n1"):
    return {"name": "T", "roles": [{"who": who, "route": route, "need": "any"}]}


class Catalogue(unittest.TestCase):
    def test_every_route_has_a_family_and_its_own_note(self):
        listed = [r for f in RT.FAMILIES.values() for r in f]
        self.assertEqual(sorted(listed), sorted(r for r in CC.routes() if r != "block"))
        self.assertEqual(len(listed), len(set(listed)))
        self.assertEqual(AS.nearest_route("whip_and_go+speed"), "whip_and_go")

    def test_options(self):
        self.assertTrue(CC.allowed("out+speed+outside+run"))
        self.assertTrue(CC.allowed("path:5,0;10,4+hard"))
        for bad in ("out+speed+hard", "out+nope", "block+chip", "nope+speed"):
            self.assertFalse(CC.allowed(bad), bad)
        self.assertTrue(G.route_shape("out+sit")[1])
        self.assertFalse(G.route_shape("curl+run")[1])
        inside = G.route_points("go+inside", 30.0, 10.0, -1)[0]
        self.assertGreater(inside[-1][1], G.route_points("go", 30.0, 10.0, -1)[0][-1][1])
        self.assertTrue(G.absolute_path("path:5,0;10,4+chip", -1).endswith("+chip"))

    def test_wide_receivers_cannot_block_then_release(self):
        spots = CP.from_formation("shotgun", "11")
        self.assertFalse(CC.eligibility(CC.clean(concept("flat+delay")), spots, "11", "shotgun").eligible)
        self.assertTrue(CC.eligibility(CC.clean(concept("flat+delay", "back")), spots, "11", "shotgun").eligible)


class OnTheField(unittest.TestCase):
    def test_every_route_and_option_runs(self):
        off = R.build_off_unit(roster.load_team("Patriots").fresh(), OFF_PERSONNEL["11"])
        dfn = R.build_def_unit(roster.load_team("Bills").fresh(), DEF_PERSONNEL["nickel"])
        names = [r for f in RT.FAMILIES.values() for r in f] + [f"{r}+{m}" for r in ("out", "flat") for m in RT.CATEGORY]
        for i, name in enumerate(names):
            routes = {lab: name for lab in ("X", "Z", "SL", "Y", "RB")}
            for cov in ("cover_1", "cover_3"):
                plays2d.pass_2d(off, dfn, PASS_CONCEPTS["short"], COVERAGES[cov], blitz_of("none"), None, (None, None), 60, 60,
                                random.Random(i), 70, formation="shotgun", routes=routes, record=False)


if __name__ == "__main__":
    unittest.main()
