"""Un jeu dessiné ou importé suit le côté fort : places, tracés et sens de la course se retournent ensemble, chacun garde son rôle."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import custom_play as CP, geometry as G, motions as MO, roster, resolve as R  # noqa: E402
from FootballEngine.playbook import OFF_PERSONNEL  # noqa: E402

SPOTS = [["RB", "RB", -6.5, 0], ["Y", "TE", -0.4, -5.2], ["X", "WR", -0.4, 18], ["Z", "WR", -1.2, -18], ["SL", "WR", -1.2, 9]]


def play(play_id, side):
    return CP.from_dict({"play": play_id, "personnel": "11", "snap": "under_center", "side": side, "spots": SPOTS})


class CustomPlayStrength(unittest.TestCase):
    def test_a_strong_run_stays_strong(self):
        cp = play("stretch_right", "right")                      # Y à droite : course côté fort
        for strength, expected, sign in (("right", "stretch_right", -1), ("left", "stretch_left", 1), (None, "stretch_right", -1)):
            built = CP.oriented(cp, strength)
            self.assertEqual(CP.run_id(cp, built), expected, strength)
            self.assertGreater(built.spots["Y"][1] * sign, 0, strength)

    def test_routes_stay_with_their_player(self):
        cp = play("smash", "right")
        drawn, flipped = CP.oriented(cp, "right"), CP.oriented(cp, "left")
        self.assertEqual(drawn.routes, flipped.routes)
        for lab, (dx, dy) in drawn.spots.items():
            self.assertEqual(flipped.spots[lab], (dx, -dy), lab)

    def test_the_alignment_never_swaps_a_drawn_formation(self):
        roster.load_team("Patriots")
        off = R.build_off_unit(roster.load_team(sorted(roster._LEAGUE["teams"])[0]).fresh(), OFF_PERSONNEL["11"], "pass")
        spots = CP.oriented(play("smash", "right"), None).spots
        for flip in (False, True):                               # la position du ballon ne retourne plus un jeu dessiné
            slots = G.offense_alignment(off, "under_center", 40.0, G.MID, spots, flip=flip)
            for s in slots:
                if s.label in spots:
                    self.assertAlmostEqual(s.y - G.MID, spots[s.label][1], places=6, msg=s.label)

    def test_a_shift_and_a_drawn_motion_turn_with_the_play(self):
        drawn = MO.drawn("SL", [(0, 0), (-3.5, 6), (-3.5, -9)])
        cp = CP.from_dict({"play": "smash", "personnel": "11", "snap": "under_center", "side": "right", "spots": SPOTS, "anchor": "snap",
                           "shift": {"SL": [-1.2, 11.0]}, "motion": drawn})
        one, other = CP.oriented(cp, "right"), CP.oriented(cp, "left")
        self.assertEqual(one.errors, [])
        self.assertFalse(one.mirrored)
        self.assertTrue(other.mirrored)
        for name in ("spots", "start", "at"):
            a, b = getattr(one, name), getattr(other, name)
            self.assertTrue(a, name)
            self.assertEqual({k: (x, 0.0 - y) for k, (x, y) in a.items()}, b, name)
        self.assertEqual([y for _, y in MO.parse_drawn(one.motion)[1]], [0.0 - y for _, y in MO.parse_drawn(other.motion)[1]])
        self.assertEqual(MO.book_id(one.motion), MO.book_id(other.motion))             # la défense y voit la même motion


if __name__ == "__main__":
    unittest.main()
