"""Motions tirées d'un vrai playbook (Hip, Zip, Hop, Harry, Hotel, House, Haze) : où chacun arrive, qui part, ce qui est refusé, et le côté fort."""
import os
import random
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import custom_play as CP, geometry as G, motions as M, playbook as PB, plays2d, resolve as R, roster  # noqa: E402

BASE = {"RB": (-6.5, 0), "Y": (-0.4, -5.2), "X": (-0.4, 18), "Z": (-1.2, -18), "SL": (-1.2, 9)}            # tight end à droite
I_FORM = {"RB": (-6.5, 0), "FB": (-4, 0), "Y": (-0.4, -5.2), "X": (-0.4, 18), "Z": (-1.2, -18)}
NEW = ("hip", "zip", "hop", "harry", "hotel", "house", "haze")
_TEAMS = {}


def units(personnel, kind="pass", defense="nickel"):
    if not _TEAMS:
        _TEAMS.update(a=roster.load_team("Patriots").fresh(), b=roster.load_team("Chiefs").fresh())
    return R.build_off_unit(_TEAMS["a"], PB.OFF_PERSONNEL[personnel], kind), R.build_def_unit(_TEAMS["b"], PB.DEF_PERSONNEL[defense])


def ends(motion, spots, personnel="11"):
    """(description, places à la fin en yards depuis le ballon) après la motion."""
    off, dfn = units(personnel)
    for p in off.wrs + off.tes + off.rbs:
        p.mastery = {M.mastery_key(motion): 100.0, M.TIMING_SKILL: 100.0}
    lk = plays2d.presnap_look(off, dfn, "under_center", "cover_3", PB.BLITZES["none"], False, 30.0, G.MID, motion, "", 60.0, spots=spots)
    last, sc = lk["frames"][-1], lk["scale"]
    return lk["motion"], {p["label"]: (last[2 * i] / sc - 30.0, last[2 * i + 1] / sc - G.MID) for i, p in enumerate(lk["players"]) if p["team"] == "O"}


class PlaybookMotions(unittest.TestCase):
    def check(self, motion, spots, personnel, mover, x, y):
        info, at = ends(motion, spots, personnel)
        self.assertTrue(info["applied"], (motion, info))
        self.assertEqual(info["mover"], mover, motion)
        self.assertAlmostEqual(at[mover][0], x, delta=1.0, msg=motion)
        self.assertAlmostEqual(at[mover][1], y, delta=1.5, msg=motion)
        return at

    def test_where_each_motion_ends(self):
        self.check("hip", BASE, "11", "SL", -1.4, 5.6)
        self.check("zip", BASE, "11", "Z", -1.4, -6.6)
        self.check("hop", BASE, "11", "SL", -1.4, -11.6)
        self.check("harry", I_FORM, "21", "FB", -1.4, -11.6)
        self.check("hotel", I_FORM, "21", "FB", -1.4, 11.1)

    def test_house_and_haze_build_an_i(self):
        for motion, mover in (("house", "SL"), ("haze", "Z")):
            at = self.check(motion, BASE, "11", mover, -7.0, 0.0)
            self.assertAlmostEqual(at["RB"][0], -3.5, delta=0.6)

    def test_a_flipped_formation_flips_the_motion(self):
        for motion, spots, personnel in (("harry", I_FORM, "21"), ("hotel", I_FORM, "21"), ("zip", BASE, "11"), ("hop", BASE, "11")):
            info, at = ends(motion, spots, personnel)
            _, other = ends(motion, {k: (dx, -dy) for k, (dx, dy) in spots.items()}, personnel)
            self.assertAlmostEqual(at[info["mover"]][1], -other[info["mover"]][1], delta=1.0, msg=motion)

    def test_the_ball_carrier_never_leaves_on_a_run(self):
        self.assertFalse(M.compatible("harry", None, "11", "run", "under_center")[0])
        self.assertTrue(M.compatible("harry", None, "11", "pass", "under_center")[0])
        self.assertTrue(M.compatible("harry", None, "21", "run", "under_center")[0])
        info, _ = ends("harry", {**I_FORM, "FB": (-1.4, 8)}, "21")                  # le second back est déjà dehors : personne ne part à sa place
        self.assertFalse(info["applied"])

    def test_house_needs_one_back_and_the_quarterback_under_center(self):
        self.assertFalse(M.compatible("house", "i_form", "21", "pass")[0])
        self.assertFalse(M.compatible("house", "shotgun", "11", "pass")[0])
        self.assertFalse(M.compatible("house", None, "11", "pass", "pistol")[0])
        self.assertTrue(M.compatible("house", "under_center", "11", "run")[0])

    def test_a_player_already_there_does_not_move(self):
        info, _ = ends("hip", {**BASE, "SL": (-1.4, 5.8)})
        self.assertFalse(info["applied"])
        self.assertIn("already", info["reason"])

    def test_every_motion_plays_on_a_run_and_a_pass(self):
        for motion in NEW:
            spots, personnel = (I_FORM, "21") if motion in ("harry", "hotel") else (BASE, "11")
            off, dfn = units(personnel)
            res = plays2d.pass_2d(off, dfn, PB.PASS_CONCEPTS["slant"], PB.COVERAGES["man"], PB.BLITZES["none"], None, (None, None), 70, 70, random.Random(3), 70,
                                  formation="under_center", motion=motion, motion_key="3|1", spots=spots)
            self.assertTrue(res.motion["applied"], motion)
            off, dfn = units(personnel, "run")
            res = plays2d.run_2d(off, dfn, PB.RUN_PLAYS["stretch_right"], PB.COVERAGES["cover_3"], (None, None), 70, 70, random.Random(3), formation="under_center",
                                 blitz=PB.BLITZES["none"], los=30, motion=motion, motion_key="3|2", spots=spots)
            self.assertTrue(res.motion["applied"], motion)

    def test_a_drawn_play_can_carry_them(self):
        groups = CP.labels("11")
        d = {"play": "smash", "personnel": "11", "snap": "under_center", "side": "right", "spots": [[k, groups[k], *BASE[k]] for k in groups]}
        for motion in ("hip", "zip", "hop", "harry", "hotel", "house", "haze"):
            built = CP.build(CP.from_dict({**d, "motion": motion}))
            self.assertTrue(built.legal, (motion, built.errors))

    def test_the_editor_shows_where_they_end(self):
        """L'éditeur place le concept sur l'alignement au snap : il doit arriver au même endroit que le terrain."""
        from Game import play_designer as PD
        groups = CP.labels("11")
        d = {"play": "deep", "personnel": "11", "snap": "under_center", "side": "both", "anchor": "snap", "spots": [[k, groups[k], *BASE[k]] for k in groups]}
        for motion in NEW:
            shown = PD.preview({"team": "Patriots"}, {"design": {**d, "motion": motion}})
            self.assertEqual(shown["errors"], [], motion)
            info, at = ends(motion, BASE)
            for lab in filter(None, (info["mover"], info["partner"])):
                self.assertAlmostEqual(shown["at"][lab][0], at[lab][0], delta=1.0, msg=(motion, lab))
                self.assertAlmostEqual(shown["at"][lab][1], at[lab][1], delta=1.5, msg=(motion, lab))
            self.assertAlmostEqual(shown["paths"][0]["pts"][-1][1], shown["at"][shown["paths"][0]["label"]][1], places=2)


if __name__ == "__main__":
    unittest.main()
