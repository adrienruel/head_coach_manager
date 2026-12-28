"""Jeux refusés à l'import d'un vrai playbook : bootleg des deux côtés, read option sous le centre, reverse, raisons lisibles."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import custom_concept as CC, custom_play as CP  # noqa: E402

SPOTS = [["RB", "RB", -6.5, 0], ["Y", "TE", -0.4, -5.2], ["X", "WR", -0.4, 18], ["Z", "WR", -1.2, -18], ["SL", "WR", -1.2, 9]]


def build(play="deep", side="right", concept=None):
    d = {"play": play, "personnel": "11", "snap": "under_center", "side": side, "spots": SPOTS}
    if concept:
        d.update(concept=concept, play=CC.base_play(concept))
    return CP.build(CP.from_dict(d))


def boot(**kw):
    return CC.clean({"name": "Boot", "rollout": True, "play_action": True, "roles": [{"who": "n1", "route": "out"}], **kw})


class Refusals(unittest.TestCase):
    def test_the_quarterback_boots_toward_the_concept(self):
        for side, sign in (("right", -1), ("left", 1)):
            built = build(side=side, concept=boot())
            self.assertTrue(built.legal, built.errors)
            self.assertEqual(built.boot_side, sign)

    def test_the_design_can_restrict_the_rollout_side(self):
        self.assertTrue(build(side="left", concept=boot(boot="left")).legal)
        self.assertFalse(build(side="right", concept=boot(boot="left")).legal)

    def test_read_option_under_center_with_one_back(self):
        for side in ("left", "right"):
            self.assertTrue(build(f"read_option_{side}", side).legal)
        self.assertFalse(build("speed_option_right", "right").legal)

    def test_a_reverse_is_carried_by_a_receiver(self):
        self.assertTrue(build("reverse", "right").legal)

    def test_a_lead_run_says_what_is_missing(self):
        self.assertIn("second back", build("iso_right", "right").errors[0])


if __name__ == "__main__":
    unittest.main()
