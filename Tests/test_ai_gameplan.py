"""Gameplan de l'IA : cohérent avec la philosophie, les forces et faiblesses de l'équipe et l'adversaire ; la qualité dépend des stats des coachs."""
import copy
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import balance, gameplan as GP, roster  # noqa: E402


def team(name="Patriots", oc=None, dc=None, hc=None):
    t = copy.deepcopy(roster.load_team(name))
    if oc:
        for k, v in oc.items():
            setattr(t.oc, k, v)
    if dc:
        for k, v in dc.items():
            setattr(t.dc, k, v)
    if hc:
        for k, v in hc.items():
            setattr(t.hc, k, v)
    return t


def renamed(t, name):
    t = copy.copy(t)
    t.name = name
    return t


def weaken(t, positions, delta):
    return balance.boosted(t, positions, -delta)


def often(t, side, focus, opponent=None, n=80):
    """Part des semaines où ce staff choisit ce focus : sa lecture du film est imparfaite, un seul plan ne prouve rien."""
    return sum(focus in getattr(GP.ai_plan(renamed(t, f"Staff{i}"), opponent=opponent), side) for i in range(n)) / n


class Coherence(unittest.TestCase):
    def test_plans_are_valid_deterministic_and_never_contradict_themselves(self):
        names = sorted({"Patriots", "Chiefs", "Eagles", "Cowboys", "49ers"})
        for a in names:
            for b in names:
                if a == b:
                    continue
                ta, tb = roster.load_team(a), roster.load_team(b)
                plan = GP.ai_plan(ta, opponent=tb)
                GP.validate(plan.offense, plan.defense)
                self.assertEqual(len(plan.offense), 2)
                self.assertEqual(len(plan.defense), 2)
                for pair in GP.EXCLUSIVE:
                    self.assertFalse(pair <= set(plan.offense) or pair <= set(plan.defense), (a, b, plan))
                again = GP.ai_plan(ta, opponent=tb)
                self.assertEqual((plan.offense, plan.defense), (again.offense, again.defense))

    def test_philosophy_still_drives_the_plan(self):
        run_heavy = team(oc={"run_pass": 15, "pass_depth": 35}, dc={"blitz": 20, "man_zone": 20})
        air_raid = team(oc={"run_pass": 90, "pass_depth": 85})
        blitzer = team(dc={"blitz": 90, "man_zone": 85})
        neutral = {k: 0.0 for k in GP.UNIT_LEAGUE}                   # effectif dans la moyenne : seule la philosophie parle (les forces de l'effectif ont leur propre test)
        old = GP.unit_profile
        GP.unit_profile = lambda t: dict(neutral)
        try:
            for who, other, side, focus in ((run_heavy, air_raid, "offense", "run_inside"), (air_raid, run_heavy, "offense", "pass_deep"), (blitzer, run_heavy, "defense", "pass_rush"),
                                            (blitzer, run_heavy, "defense", "press_man"), (run_heavy, blitzer, "defense", "zone_discipline")):
                self.assertGreater(often(who, side, focus), often(other, side, focus) + 0.15, focus)
        finally:
            GP.unit_profile = old


class StrengthsAndWeaknesses(unittest.TestCase):
    def test_unit_profile_reflects_the_roster(self):
        t = roster.load_team("Patriots")
        base = GP.unit_profile(t)
        worse = GP.unit_profile(weaken(t, ["OL"], 15))
        self.assertLess(worse["pass_block"], base["pass_block"] - 0.5)
        self.assertLess(worse["run_block"], base["run_block"] - 0.5)
        self.assertAlmostEqual(worse["qb"], base["qb"], places=6)

    def test_a_weak_offensive_line_calls_for_protection_and_a_strong_one_for_the_run(self):
        neutral = {"run_pass": 50, "pass_depth": 50}
        weak = weaken(team(oc=neutral), ["OL"], 25)
        strong = balance.boosted(team(oc=neutral), ["OL"], 15)
        self.assertIn("protection", GP.ai_plan(weak).offense)
        self.assertNotIn("protection", GP.ai_plan(strong).offense)
        self.assertIn("run_inside", GP.ai_plan(strong).offense)

    def test_a_great_secondary_calls_for_man_coverage_and_a_poor_one_for_zone_discipline(self):
        neutral = {"man_zone": 50, "blitz": 50}
        great = balance.boosted(team(dc=neutral), ["CB", "S"], 12)
        poor = weaken(team(dc=neutral), ["CB", "S"], 12)
        self.assertGreater(often(great, "defense", "press_man"), often(poor, "defense", "press_man") + 0.15)

    def test_a_dominant_front_calls_for_the_pass_rush(self):
        neutral = {"blitz": 50}
        front = balance.boosted(team(dc=neutral), ["DL"], 15)
        self.assertIn("pass_rush", GP.ai_plan(front).defense)


class Opponent(unittest.TestCase):
    def test_the_plan_attacks_the_weak_spot_of_the_opponent(self):
        me = team(oc={"run_pass": 55, "pass_depth": 50, "gameplanning": 90, "play_calling": 90}, hc={"gameplanning": 90})
        soft_deep = weaken(roster.load_team("Chiefs"), ["CB", "S"], 22)
        soft_front = weaken(roster.load_team("Chiefs"), ["DL", "LB"], 22)
        self.assertIn("pass_deep", GP.ai_plan(me, opponent=soft_deep).offense)
        self.assertIn("run_inside", GP.ai_plan(me, opponent=soft_front).offense)

    def test_the_defence_prepares_for_what_the_opponent_does_best(self):
        me = team(dc={"gameplanning": 90}, hc={"gameplanning": 90})
        air = balance.boosted(roster.load_team("Chiefs"), ["QB", "WR"], 15)
        ground = balance.boosted(roster.load_team("Chiefs"), ["RB", "OL"], 15)
        vs_air, vs_ground = GP.ai_plan(me, opponent=air).defense, GP.ai_plan(me, opponent=ground).defense
        self.assertTrue(set(vs_air) & {"cover_deep", "cover_short", "cover_intermediate", "pass_rush"}, vs_air)
        self.assertIn("stop_inside", vs_ground)

    def test_scouting_habits_are_used(self):
        me = team(oc={"gameplanning": 95, "play_calling": 90}, dc={"gameplanning": 95}, hc={"gameplanning": 90})
        report = {"games": 8, "defense": {"man_pct": 70, "blitz_pct": 45, "ypc_allowed": 5.0, "pressure_pct": 38},
                  "offense": {"plays": 500, "pass_pct": 70, "run_gaps": [{"name": "outside", "share": 60}], "pass_depth": [{"name": "deep", "share": 35}],
                              "sack_pct": 9.0, "ypc": 3.8}}
        plan = GP.ai_plan(me, report, opponent=roster.load_team("Chiefs"))
        self.assertTrue({"beat_man", "protection"} & set(plan.offense), plan.offense)
        self.assertTrue({"cover_deep", "pass_rush", "cover_short"} & set(plan.defense), plan.defense)


class CoachQuality(unittest.TestCase):
    def frequency(self, oc_q, scenario, side, focus, n=120):
        hits = 0
        for i in range(n):
            me = renamed(team(oc={"gameplanning": oc_q, "play_calling": oc_q, "run_pass": 55, "pass_depth": 50}, dc={"gameplanning": oc_q}, hc={"gameplanning": oc_q}), f"Staff{i}")
            plan = GP.ai_plan(me, opponent=scenario)
            hits += focus in (plan.offense if side == "offense" else plan.defense)
        return hits / n

    def test_better_coordinators_find_the_right_focus_more_often(self):
        soft_deep = weaken(roster.load_team("Chiefs"), ["CB", "S"], 22)
        low = self.frequency(35, soft_deep, "offense", "pass_deep")
        high = self.frequency(95, soft_deep, "offense", "pass_deep")
        self.assertGreater(high, low + 0.2, (low, high))
        self.assertGreater(high, 0.8)

    def test_weak_staffs_ignore_the_opponent_more(self):
        soft_deep = weaken(roster.load_team("Chiefs"), ["CB", "S"], 22)
        stout = balance.boosted(roster.load_team("Chiefs"), ["CB", "S"], 12)
        def gap(q):
            return self.frequency(q, soft_deep, "offense", "pass_deep") - self.frequency(q, stout, "offense", "pass_deep")
        self.assertGreater(gap(95), gap(35) + 0.15)

    def test_decision_quality_uses_the_coach_stats(self):
        self.assertGreater(GP.decision_quality(team(oc={"gameplanning": 95, "play_calling": 95}, hc={"gameplanning": 95}), "offense"),
                           GP.decision_quality(team(oc={"gameplanning": 40, "play_calling": 40}, hc={"gameplanning": 40}), "offense") + 0.5)
        self.assertGreater(GP.decision_quality(team(dc={"gameplanning": 90}), "defense"), GP.decision_quality(team(dc={"gameplanning": 45}), "defense"))


if __name__ == "__main__":
    unittest.main()


class CoverageBeaters(unittest.TestCase):
    """Un coordinateur défensif qui s'appuie sur une couverture (cover 3...) : le OC appelle des « beaters » de cette couverture."""

    def tags(self, dc_scheme, observed=None, n=6000, man_zone=50):
        import random
        from FootballEngine import ai
        from FootballEngine.roster import Coach
        rng = random.Random(3)
        oc = Coach(play_calling=90, gameplanning=90, run_pass=70)
        off = ai.OffenseAI(oc, Coach(), rng)
        tend = ai.Tendencies()
        for cov, k in (observed or {}).items():
            for _ in range(k):
                tend.record_def("X", "man" if cov in ("cover_1", "man", "two_man") else "zone", cov, False, 1)
        dc = Coach(scheme=dc_scheme, man_zone=man_zone)
        out = []
        for _ in range(n):
            s = ai.State(rng.choice((1, 2, 3)), rng.choice((3, 6, 10)), rng.randint(20, 80), rng.choice((1, 2, 3, 4)), rng.randint(60, 800), 0)
            c = off.call(s, tend, "X", dc, {"left": 0.0, "right": 0.0, "center": 0.0})
            if c.kind == "pass":
                out.append(c.play)
        return out

    def share(self, plays, *covers):
        """Part des passes appelées dont l'étiquette dit qu'elles battent une de ces couvertures."""
        from FootballEngine import concepts
        return sum(bool(set(concepts.beats(p)) & set(covers)) for p in plays) / len(plays)

    def test_the_ai_calls_what_beats_the_coverage_it_expects(self):
        seattle, tampa = self.tags("Cover 3 (Seattle)"), self.tags("Tampa 2")
        self.assertGreater(self.share(seattle, "cover_3"), self.share(tampa, "cover_3") + 0.03)
        self.assertGreater(self.share(tampa, "cover_2"), self.share(seattle, "cover_2") + 0.03)

    def test_observed_habits_override_the_scheme(self):
        base = self.tags("Cover 3 (Seattle)")
        habit = self.tags("Cover 3 (Seattle)", {"cover_4": 40})
        self.assertGreater(self.share(habit, "cover_4"), self.share(base, "cover_4") + 0.03)

    def test_a_press_man_defence_draws_man_beaters(self):
        man, zone = self.tags("Press Man", man_zone=85), self.tags("Cover 3 (Seattle)")
        self.assertGreater(self.share(man, "cover_1", "man"), self.share(zone, "cover_1", "man") + 0.03)

    def test_expected_coverage_blends_scheme_and_observation(self):
        from FootballEngine import ai
        from FootballEngine.roster import Coach
        dc = Coach(scheme="Cover 3 (Seattle)")
        none = ai.expected_coverage(ai.Tendencies(), "X", dc)
        self.assertGreater(none["cover_3"], 0.5)
        t = ai.Tendencies()
        for _ in range(60):
            t.record_def("X", "man", "cover_1", False, 1)
        seen = ai.expected_coverage(t, "X", dc, 1.0)
        self.assertGreater(seen["cover_1"], 0.6)
        self.assertAlmostEqual(sum(seen.values()), 1.0, places=6)
