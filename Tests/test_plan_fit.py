"""Le plan de match vaut ce que l'adversaire concède ; le schéma vaut ce que l'effectif peut jouer."""
import os
import unittest

from FootballEngine import gameplan as GP, roster, schemes as SCH


class MatchupFit(unittest.TestCase):
    def test_a_focus_is_worth_what_the_opponent_concedes(self):
        plan = GP.make_plan(("run_inside",), (), 90.0, 90.0)
        weak, average, strong = {"run_inside": 2.0}, {"run_inside": GP.FIT_CENTER}, {"run_inside": 0.3}
        base = GP.run_points(plan, None, "inside")[0]
        self.assertGreater(GP.run_points(plan, None, "inside", weak)[0], base)                 # viser une faiblesse rapporte plus que la valeur de base
        self.assertAlmostEqual(GP.run_points(plan, None, "inside", average)[0], 0.0)           # face à un adversaire moyen : rien, il faut viser
        self.assertLess(GP.run_points(plan, None, "inside", strong)[0], 0.0)                   # viser sa force coûte des points
        self.assertEqual(base, GP.run_points(plan, None, "inside", {})[0])                     # sans lecture : valeur de base

    def test_defense_and_pass_focus_scale_too(self):
        off, dfn = GP.make_plan(("pass_deep",), (), 90.0, 90.0), GP.make_plan((), ("cover_deep", "pass_rush"), 90.0, 90.0)
        a1, _, _ = GP.pass_points(off, None, "deep", "zone", {"pass_deep": 0.5})
        a2, _, _ = GP.pass_points(off, None, "deep", "zone", {"pass_deep": 2.0})
        self.assertLess(a1, 0.0)
        self.assertGreater(a2, 0.0)
        self.assertAlmostEqual(a2 / a1, GP.focus_factor({"x": 2.0}, "x") / GP.focus_factor({"x": 0.5}, "x"), places=5)
        _, d, p = GP.pass_points(None, dfn, "deep", "zone", None, {"cover_deep": 2.0, "pass_rush": 0.5})
        _, d0, p0 = GP.pass_points(None, dfn, "deep", "zone")
        self.assertAlmostEqual(d, GP.focus_factor({"x": 2.0}, "x") * d0)
        self.assertAlmostEqual(p, GP.focus_factor({"x": 0.5}, "x") * p0)

    def test_the_league_average_focus_is_worth_nothing(self):
        self.assertAlmostEqual(GP.focus_factor({"f": GP.FIT_CENTER}, "f"), 0.0)
        self.assertEqual(GP.focus_factor({}, "f"), 1.0)
        self.assertEqual(GP.focus_factor(None, "f"), 1.0)
        self.assertGreater(GP.focus_factor({"f": GP.FIT_MAX}, "f"), 1.0)

    def test_the_identity_of_the_opposing_defense_changes_what_a_read_is_worth(self):
        if not os.path.exists(os.path.join("Rosters", "full_roster.csv")):
            self.skipTest("no rosters")
        me = roster.load_team("Lions").fresh()
        fits = {}
        for label, mz, bl in (("man", 95, 90), ("zone", 5, 10)):
            opp = roster.load_team("Chiefs").fresh()
            opp.dc.man_zone, opp.dc.blitz = mz, bl
            fits[label] = GP.matchup_fit(me, opp)
        self.assertGreater(fits["man"]["beat_man"], fits["zone"]["beat_man"])      # lire une défense individuelle vaut plus contre elle
        self.assertGreaterEqual(fits["zone"]["beat_zone"], fits["man"]["beat_zone"])      # (le plancher de l'adéquation peut les égaler)
        self.assertGreaterEqual(fits["man"]["protection"], fits["zone"]["protection"])  # et la protection contre une défense qui blitze

    def test_fit_changes_with_the_opponent_and_stays_in_bounds(self):
        if not os.path.exists(os.path.join("Rosters", "full_roster.csv")):
            self.skipTest("no rosters")
        me = roster.load_team("Lions").fresh()
        fits = [GP.matchup_fit(me, roster.load_team(t).fresh()) for t in ("Chiefs", "Jets", "Saints", "Giants")]
        for f in fits:
            self.assertEqual(set(f), set(GP.OFFENSE_FOCUS) | set(GP.DEFENSE_FOCUS))
            self.assertTrue(all(GP.FIT_MIN <= v <= GP.FIT_MAX for v in f.values()))
        spread = [max(f.values()) - min(f.values()) for f in fits]
        self.assertGreater(min(spread), 0.5)                                    # un adversaire a toujours des faiblesses et des points forts
        self.assertNotEqual(fits[0], fits[1])
        self.assertEqual(GP.matchup_fit(me, None), {})


class SchemeFit(unittest.TestCase):
    def test_a_run_scheme_needs_blockers_and_a_back(self):
        good = {"run_block": 2.0, "rb": 2.0, "te": 1.0}
        bad = {"run_block": -2.0, "rb": -2.0, "te": -1.0}
        self.assertGreater(SCH.scheme_fit("Power Run", good), 1.0)
        self.assertLess(SCH.scheme_fit("Power Run", bad), -1.0)
        self.assertLessEqual(abs(SCH.scheme_fit("Power Run", {k: 9.0 for k in good})), SCH.SCHEME_FIT_POINTS * SCH.SCHEME_FIT_CAP + 1e-9)

    def test_the_same_roster_suits_some_schemes_more_than_others(self):
        passer = {"qb_arm": 2.0, "speed": 2.0, "pass_block": 1.0, "route": 1.0, "run_block": -1.0, "rb": -1.0}
        self.assertGreater(SCH.scheme_fit("Air Coryell", passer), SCH.scheme_fit("Power Run", passer))

    def test_versatile_schemes_ask_little_and_give_little(self):
        extreme = {k: 2.0 for k in SCH.UNIT_CENTER}
        self.assertLess(abs(SCH.scheme_fit("Multiple (Hybrid)", extreme)), abs(SCH.scheme_fit("Press Man", extreme)))

    def test_no_scheme_no_points_and_the_league_is_centred(self):
        self.assertEqual(SCH.scheme_fit(None, {"rb": 2.0}), 0.0)
        self.assertEqual(SCH.scheme_fit("Power Run", {}), 0.0 * 1 + SCH.scheme_fit("Power Run", dict(SCH.UNIT_CENTER)))
        self.assertAlmostEqual(SCH.scheme_fit("Power Run", dict(SCH.UNIT_CENTER)), 0.0)
        for name, spec in SCH.SCHEME_NEEDS.items():
            self.assertAlmostEqual(sum(spec["needs"].values()), 1.0, places=6, msg=name)
        self.assertEqual(set(SCH.SCHEME_NEEDS), set(SCH.OFFENSE_SCHEMES) | set(SCH.DEFENSE_SCHEMES))


if __name__ == "__main__":
    unittest.main()
