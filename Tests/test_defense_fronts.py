"""Fronts défensifs : une couverture ou un blitz sort de plusieurs alignements, légaux avec le package, sans casser les deux moteurs."""
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from FootballEngine import ai, geometry as G, plays2d, playbook as PB, resolve as R, roster, schemes as SCH
from FootballEngine.ai import State, Tendencies
from FootballEngine.roster import Coach


def defense_calls(scheme, n=3000, seed=2):
    rng = random.Random(seed)
    d = ai.DefenseAI(Coach(scheme=scheme), Coach(), rng)
    tend = Tendencies()
    out = []
    for _ in range(n):
        s = State(rng.choice((1, 2, 3)), rng.choice((1, 3, 6, 10)), rng.randint(10, 95), rng.choice((1, 2, 3, 4)), rng.randint(60, 800), rng.randint(-10, 10))
        out.append(d.call(s, rng.choice(("11", "12", "21", "10")), tend, "X", Coach()))
    return out


class FrontRegistry(unittest.TestCase):
    def test_every_front_fits_at_least_one_package_and_has_geometry_or_is_base(self):
        for fid, f in PB.DEF_FRONTS.items():
            self.assertTrue(f.personnel and all(p in PB.DEF_PERSONNEL for p in f.personnel), fid)
            self.assertTrue(fid == "base" or fid in G.FRONT_GEOM, fid)

    def test_every_coverage_has_several_fronts_legal_for_some_package(self):
        for cov in PB.COVERAGES:
            table = SCH.coverage_fronts(cov)
            self.assertGreaterEqual(len(table), 6, cov)
            for f in table:
                self.assertIn(f, PB.DEF_FRONTS)
                self.assertTrue(any(PB.front_allowed(f, p) for p in PB.DEF_PERSONNEL), (cov, f))

    def test_invalid_front_is_rejected(self):
        with self.assertRaises(ValueError):
            ai.validate_def_call(ai.DefCall("3-4", "cover_3", front="bear"))          # le bear est un front 4-3
        with self.assertRaises(ValueError):
            ai.validate_def_call(ai.DefCall("4-3", "cover_3", front="nope"))
        ai.validate_def_call(ai.DefCall("4-3", "cover_3", front="bear"))
        ai.validate_def_call(ai.DefCall("4-3", "cover_3"))

    def test_tradeoff_run_fronts_give_up_the_rush_and_rush_fronts_give_up_the_run(self):
        f = PB.DEF_FRONTS
        self.assertGreater(f["bear"].run, f["wide_9"].run)
        self.assertGreater(f["wide_9"].rush, f["bear"].rush)


class AIVariety(unittest.TestCase):
    def test_ai_only_picks_fronts_legal_for_the_package_and_varies_them(self):
        for scheme in SCH.DEFENSE_SCHEMES:
            cs = defense_calls(scheme)
            self.assertTrue(all(c.front and PB.front_allowed(c.front, c.personnel) for c in cs), scheme)
            fronts = {c.front for c in cs}
            self.assertGreaterEqual(len(fronts), 6, scheme)
            for cov in PB.COVERAGES:
                forms = [c.front for c in cs if c.coverage == cov]
                if len(forms) >= 200:
                    self.assertGreaterEqual(len(set(forms)), 5, (scheme, cov))
                    self.assertLess(max(forms.count(x) for x in set(forms)) / len(forms), 0.55, (scheme, cov))

    def test_schemes_keep_their_identity(self):
        def share(scheme, front):
            cs = defense_calls(scheme)
            return sum(c.front == front for c in cs) / len(cs)
        self.assertGreater(share("46 Pressure", "stack_46"), share("Tampa 2", "stack_46") + 0.04)
        self.assertGreater(share("Tampa 2", "wide_9"), share("46 Pressure", "wide_9") + 0.05)
        self.assertGreater(share("3-4 Base", "okie") + share("3-4 Base", "odd_stack"), 0.2)

    def test_blitz_changes_the_front_mix(self):
        cs = defense_calls("4-3 Under", n=6000)
        def share(blitz, front):
            sel = [c for c in cs if (c.blitz == blitz)]
            return sum(c.front == front for c in sel) / max(1, len(sel))
        self.assertGreater(share("db", "quarter_fill"), share("none", "quarter_fill"))


class Geometry(unittest.TestCase):
    def setUp(self):
        self.a, self.b = roster.load_team("Patriots").fresh(), roster.load_team("Chiefs").fresh()

    def test_front_moves_the_defensive_line_and_stays_on_the_field(self):
        off = R.build_off_unit(self.a, PB.OFF_PERSONNEL["11"], "pass")
        offsets = {}
        for pers in ("4-3", "3-4", "nickel", "dime"):
            for fid, f in PB.DEF_FRONTS.items():
                if pers not in f.personnel:
                    continue
                dfn = R.build_def_unit(self.b, PB.DEF_PERSONNEL[pers])
                dfn.front = None if fid == "base" else fid
                slots, jobs = G.defense_alignment(dfn, "cover_3", [], G.offense_alignment(off, "shotgun", 25.0, G.MID), 25.0, G.MID)
                self.assertEqual(len(slots), 11)
                for sl in slots:
                    self.assertTrue(0.0 < sl.y < G.FIELD_W and sl.x >= 25.0, (pers, fid, sl.label, sl.x, sl.y))
                offsets[(pers, fid)] = tuple(round(sl.y, 1) for sl in slots if sl.group == "DL")
        self.assertNotEqual(offsets[("4-3", "base")], offsets[("4-3", "wide_9")])
        self.assertGreater(max(offsets[("4-3", "wide_9")]) - min(offsets[("4-3", "wide_9")]), max(offsets[("4-3", "bear")]) - min(offsets[("4-3", "bear")]))


class BothEngines(unittest.TestCase):
    def test_every_front_runs_in_abstract_and_2d_engines(self):
        a, b = roster.load_team("Patriots").fresh(), roster.load_team("Chiefs").fresh()
        n = 0
        for pers, dp in PB.DEF_PERSONNEL.items():
            for fid, f in PB.DEF_FRONTS.items():
                if pers not in f.personnel:
                    continue
                off = R.build_off_unit(a, PB.OFF_PERSONNEL["11"], "pass")
                dfn = R.build_def_unit(b, dp)
                dfn.front = None if fid == "base" else fid
                rng = random.Random(n)
                n += 1
                plays2d.run_2d(off, dfn, PB.RUN_PLAYS["inside_left"], PB.COVERAGES["cover_3"], (None, None), 70, 70, rng, formation="shotgun", blitz=PB.BLITZES["lb"])
                plays2d.pass_2d(off, dfn, PB.PASS_CONCEPTS["stick"], PB.COVERAGES["cover_2"], PB.BLITZES["none"], None, (None, None), 70, 70, rng, 60, formation="shotgun")
                R.resolve_run(off, dfn, PB.RUN_PLAYS["inside_left"], PB.COVERAGES["cover_3"], (None, None), 70, 70, rng)
        self.assertGreater(n, 20)


if __name__ == "__main__":
    unittest.main()
