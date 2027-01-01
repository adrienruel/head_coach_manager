"""Le plan de match est un pari sur ce que l'adversaire va faire ; le schéma vaut ce que l'effectif peut jouer."""
import unittest

from FootballEngine import gameplan as GP, schemes as SCH


class PlanIsABet(unittest.TestCase):
    """Un focus est un pari sur ce que l'adversaire va faire : il rapporte quand cela arrive, il coûte sinon, et il vaut zéro contre une équipe moyenne."""
    FAMILIES = ("inside", "outside", "short", "intermediate", "deep")

    def test_every_focus_is_worth_zero_against_an_average_team(self):
        for f, share in GP.SHARE.items():
            side = "off" if f in GP.OFFENSE_FOCUS else "def"
            plan = GP.make_plan((f,), (), 90, 90) if side == "off" else GP.make_plan((), (f,), 90, 90)
            hit, miss = GP.bet(plan, side, f, True, 5.0), GP.bet(plan, side, f, False, 5.0)
            self.assertGreater(hit, 0.0, f)
            self.assertLess(miss, 0.0, f)
            self.assertAlmostEqual(share * hit + (1.0 - share) * miss, 0.0, msg=f)
            self.assertGreater((share + .1) * hit + (0.9 - share) * miss, 0.0, f)          # il le fait plus souvent que les autres : le pari gagne
            self.assertLess((share - .05) * hit + (1.05 - share) * miss, 0.0, f)           # moins souvent : il perd

    def test_a_focus_out_of_the_plan_changes_nothing(self):
        empty = GP.Plan()
        for fam in self.FAMILIES:
            self.assertEqual(GP.defense_read(empty, fam), 0.0)
        self.assertEqual(GP.run_points(empty, None, "inside"), (0.0, 0.0))
        self.assertEqual(GP.pass_points(None, empty, "deep", "man", True), (0.0, 0.0, 0.0))

    def test_the_defense_recognises_what_it_prepared_and_bites_on_the_rest(self):
        plan = GP.make_plan((), ("stop_inside",), 90, 90)
        self.assertGreater(GP.defense_read(plan, "inside"), 0.0)
        for fam in self.FAMILIES[1:]:
            self.assertLess(GP.defense_read(plan, fam), 0.0)
        self.assertEqual(GP.with_read(0.2, 0.1, 0.0), (0.2, 0.1))
        known, baited = GP.with_read(0.2, 0.1, 0.4)
        self.assertGreater(known, 0.2)
        self.assertEqual(baited, 0.1)
        known, baited = GP.with_read(0.2, 0.1, -0.4)                                       # elle perd d'abord ce qu'elle savait, puis elle mord
        self.assertEqual(known, 0.0)
        self.assertGreater(baited, 0.1)
        self.assertLessEqual(GP.with_read(0.0, 0.0, 5.0)[0], GP.READ_TOP)

    def test_what_you_drill_is_better_and_the_rest_a_little_worse(self):
        plan = GP.make_plan(("pass_deep",), (), 90, 90)
        self.assertGreater(GP.pass_points(plan, None, "deep", "zone")[0], 0.0)
        self.assertLess(GP.pass_points(plan, None, "short", "zone")[0], 0.0)
        self.assertLess(GP.run_points(plan, None, "inside")[0], 0.0)

    def test_protection_pays_against_the_blitz_only(self):
        plan = GP.make_plan(("protection",), (), 90, 90)
        a, _, p = GP.pass_points(plan, None, "short", "zone", True)
        self.assertEqual(a, 0.0)
        self.assertLess(p, 0.0)                                                            # blitz : moins de pression
        a, _, p = GP.pass_points(plan, None, "short", "zone", False)
        self.assertLess(a, 0.0)                                                            # pas de blitz : un receveur de moins pour rien
        self.assertEqual(p, 0.0)

    def test_the_value_never_depends_on_the_ratings_of_the_opponent(self):
        import inspect
        for fn in (GP.bet, GP.defense_read, GP.defense_exec, GP.run_points, GP.pass_points):
            self.assertFalse({"team", "opponent"} & set(inspect.signature(fn).parameters), fn.__name__)


class TheStaffReadsTheFilm(unittest.TestCase):
    def test_unusual_habits_call_for_the_matching_focus(self):
        self.assertEqual(GP.unusual({}, "stop_inside"), 0.0)
        self.assertAlmostEqual(GP.unusual({"inside": 32.0}, "stop_inside"), 0.0)
        self.assertGreater(GP.unusual({"inside": 42.0}, "stop_inside"), 1.0)
        self.assertGreater(GP.unusual({"man_pct": 70.0}, "beat_man"), 0.5)
        self.assertLess(GP.unusual({"man_pct": 70.0}, "beat_zone"), -0.5)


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
