"""Toute défense a un run fit : chaque front donne un trou à sa ligne et à sa boîte, et le 3-4 joue la ligne en two-gap avec des linebackers libres."""
import os
import random
import sys
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from FootballEngine import geometry as G, plays2d as P2, playbook as PB, resolve as R, roster, run_fit as RF  # noqa: E402


class DefaultRunFits(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.a, cls.b = roster.load_team("Patriots").fresh(), roster.load_team("Chiefs").fresh()

    def fits(self, defense, formation="i_form", personnel="21"):
        off = G.offense_alignment(R.build_off_unit(self.a, PB.OFF_PERSONNEL[personnel], "run"), formation, 30.0, G.MID, strength="left")
        dfn = R.build_def_unit(self.b, PB.DEF_PERSONNEL[defense])
        slots, _ = G.defense_alignment(dfn, "cover_3", list(dfn.dl), off, 30.0, G.MID)
        spots = [[s.label, s.group, s.x - 30.0, s.y - G.MID] for s in slots]
        return RF.default_fits(spots, two_gap=RF.two_gap_front(None, spots)), spots

    def test_every_defense_holds_every_inside_gap(self):
        for defense in PB.DEF_PERSONNEL:
            fits, spots = self.fits(defense)
            held = {g for row in fits.values() for g in row["gaps"]}
            line = [s[0] for s in spots if s[1] == "DL"]
            self.assertTrue(all(lab in fits for lab in line), (defense, fits))
            inside = {f"{g}_{side}" for g in "abc" for side in RF.SIDES}
            self.assertGreaterEqual(len(held & inside), min(6, sum(1 for s in spots if s[1] in ("DL", "LB") or s[1] == "S" and s[2] <= 8)), (defense, fits))

    def test_three_four_is_two_gap_with_free_inside_backers(self):
        fits, _ = self.fits("3-4")
        self.assertEqual(sorted(fits["NT"]["gaps"]), ["a_strong", "a_weak"])
        self.assertEqual(fits["LE"]["tech"], "control")
        self.assertEqual({len(fits[x]["gaps"]) for x in ("LE", "NT", "RE")}, {2})
        self.assertNotIn("RILB", fits)
        self.assertNotIn("LILB", fits)
        self.assertEqual({fits["ROLB"]["tech"], fits["LOLB"]["tech"]}, {"force"})


class ForcePlayer(unittest.TestCase):
    """Chaque bord a son force player, quelle que soit la défense ; qui c'est dépend de la couverture."""

    @classmethod
    def setUpClass(cls):
        cls.a, cls.b = roster.load_team("Patriots").fresh(), roster.load_team("Chiefs").fresh()

    def fits(self, defense, coverage, formation="under_center", personnel="11"):
        seen, assign = {}, P2._assign_fits

        def spy(w, *args):
            assign(w, *args)
            seen.update({d.label: (d.info["fit"][0], [round(y - w.ball_y, 2) for y in d.info["fit"][1]]) for d in w.dfn if d.info.get("fit")})
        off, dfn = R.build_off_unit(self.a, PB.OFF_PERSONNEL[personnel], "run"), R.build_def_unit(self.b, PB.DEF_PERSONNEL[defense])
        with mock.patch.object(P2, "_assign_fits", spy):
            P2.run_2d(off, dfn, PB.RUN_PLAYS["inside_right"], PB.COVERAGES[coverage], (None, None), 70, 70, random.Random(1), formation=formation,
                      blitz=PB.BLITZES["none"], los=30)
        return seen

    def test_every_gap_and_both_edges_are_held(self):
        for defense in PB.DEF_PERSONNEL:
            for coverage in ("cover_1", "cover_2", "cover_3", "cover_4"):
                for formation, personnel in (("under_center", "11"), ("i_form", "21"), ("shotgun", "11"), ("ace", "12")):
                    held = {y for _, ys in self.fits(defense, coverage, formation, personnel).values() for y in ys}
                    self.assertEqual(held, {s * y for y in RF.GAP_Y.values() for s in (1, -1)}, (defense, coverage, formation))

    def test_the_corner_forces_in_cover_2_and_the_safety_in_cover_4(self):
        self.assertEqual(self.fits("4-3", "cover_2")["CB1"][0], "support")
        fits = self.fits("4-3", "cover_4")
        self.assertEqual(fits["FS"][0], "support")
        self.assertNotIn("CB1", fits)


class ReachBlock(unittest.TestCase):
    """Le reach block dépend du footwork, et il est plus dur que le même bloc de face."""

    def duel(self, footwork, y0=2.0, wide=1.0):
        class Man:
            def __init__(self, **kw):
                self.kw = kw

            def mix(self, **w):
                return sum(self.kw.get(k, 80.0) * v for k, v in w.items())
        body = lambda group, x, y, p: SimpleNamespace(group=group, x0=x, y0=y, p=p)      # noqa: E731
        w = SimpleNamespace(wide_run=wide, los=30.0, ball_y=0.0)
        return w, body("OL", 29.0, y0, Man(run_block_footwork=footwork)), body("DL", 31.0, 5.6, Man())

    def test_footwork_decides(self):
        good, bad = P2._reach_edge(*self.duel(95.0)), P2._reach_edge(*self.duel(65.0))
        self.assertGreater(good - bad, 30.0)

    def test_harder_than_the_same_block_head_on(self):
        w, o, d = self.duel(80.0)
        self.assertLess(P2._reach_edge(w, o, d), P2._block_value_run(o, False) - P2._shed_value(d, False) - 10.0)

    def test_only_from_the_inside_on_a_wide_run(self):
        self.assertTrue(P2._is_reach(*self.duel(80.0)))
        self.assertFalse(P2._is_reach(*self.duel(80.0, y0=6.4)))
        self.assertFalse(P2._is_reach(*self.duel(80.0, wide=0.0)))


class RunFront(unittest.TestCase):
    """L'iso se bloque en gap, et quelqu'un s'aligne face à un tight end écarté."""

    @classmethod
    def setUpClass(cls):
        cls.a, cls.b = roster.load_team("Patriots").fresh(), roster.load_team("Chiefs").fresh()

    def test_iso_tackle_has_the_end(self):
        off, dfn = R.build_off_unit(self.a, PB.OFF_PERSONNEL["21"], "run"), R.build_def_unit(self.b, PB.DEF_PERSONNEL["4-3"])
        jobs, fits = {}, P2._assign_fits

        def spy(w, *args):
            jobs.update({o.label: o.info["target"].label for o in w.off if o.info.get("target") is not None and o.group == "OL"})
            return fits(w, *args)
        with mock.patch.object(P2, "_assign_fits", spy):
            P2.run_2d(off, dfn, PB.RUN_PLAYS["iso_right"], PB.COVERAGES["cover_3"], (None, None), 70, 70, random.Random(3), formation="i_form",
                      blitz=PB.BLITZES["none"], los=30, strength="right")
        self.assertEqual(jobs["RT"], "LE", jobs)

    def test_someone_lines_up_over_a_split_tight_end(self):
        off = G.offense_alignment(R.build_off_unit(self.a, PB.OFF_PERSONNEL["12"], "run"), "i_form", 30.0, G.MID, strength="right")
        off = [replace(s, y=G.MID - 14.0, side=-1) if s.label == "Y" else s for s in off]
        h = next(s for s in off if s.label == "Y")
        for defense in ("4-3", "3-4", "nickel"):
            dfn = R.build_def_unit(self.b, PB.DEF_PERSONNEL[defense])
            for coverage in ("cover_1", "cover_2", "cover_3", "cover_4"):
                d, _ = G.defense_alignment(dfn, coverage, list(dfn.dl), off, 30.0, G.MID)
                self.assertTrue([s for s in d if abs(s.y - h.y) <= 1.5 and s.x <= 37.0], (defense, coverage))


if __name__ == "__main__":
    unittest.main()
