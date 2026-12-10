import random
import unittest

from FootballEngine import ai, playbook as PB, roster


def sample(scheme, state, n=1500, seed=5):
    coach = roster.Coach(scheme=scheme, play_calling=70)
    o = ai.OffenseAI(coach, roster.Coach(), random.Random(seed))
    return [o.call(state, ai.Tendencies(), "X", roster.Coach(), {}) for _ in range(n)]


def share(calls, kind, ids):
    sub = [c for c in calls if c.kind == kind]
    return sum(c.play in ids for c in sub) / max(1, len(sub))


class Situational(unittest.TestCase):
    def test_multiplier_is_neutral_midfield_on_early_downs(self):
        s = ai.State(2, 8, 50, 1, 800, 0)
        for pid in list(PB.PASS_CONCEPTS)[:10]:
            self.assertEqual(ai.situation_mult("pass", pid, s), 1.0, pid)

    def test_goal_line_passes_are_short_and_end_zone_oriented(self):
        calls = sample("Air Raid / Spread", ai.State(2, 5, 97, 2, 800, 0))
        passes = [c for c in calls if c.kind == "pass"]
        self.assertTrue(passes)
        deep = sum(PB.PASS_CONCEPTS[c.play].depth == "deep" for c in passes) / len(passes)
        self.assertLess(deep, 0.12)
        self.assertGreater(share(calls, "pass", ("fade", "fade_stop", "slant", "mesh", "snag", "stick", "stick_nod", "pa_cross")),
                           share(sample("Air Raid / Spread", ai.State(2, 5, 50, 2, 800, 0)), "pass", ("fade", "fade_stop", "slant", "mesh", "snag", "stick", "stick_nod", "pa_cross")))

    def test_goal_line_runs_go_inside(self):
        goal = sample("Power Run", ai.State(2, 2, 98, 2, 800, 0))
        mid = sample("Power Run", ai.State(2, 2, 50, 2, 800, 0))
        inside = lambda cs: sum(PB.RUN_PLAYS[c.play].gap == "inside" for c in cs if c.kind == "run") / max(1, sum(c.kind == "run" for c in cs))
        self.assertGreater(inside(goal), inside(mid))

    def test_backed_up_offense_avoids_risky_plays(self):
        risky = ("verticals", "pa_shot", "dagger", "screen", "tunnel_screen", "middle_screen", "slip_screen", "bubble_screen", "swing")
        self.assertLess(share(sample("Air Raid / Spread", ai.State(1, 10, 5, 2, 800, 0)), "pass", risky),
                        share(sample("Air Raid / Spread", ai.State(1, 10, 45, 2, 800, 0)), "pass", risky))

    def test_shot_plays_come_on_favourable_downs_in_the_middle_of_the_field(self):
        shots = ("pa_shot", "pa_leak", "pa_post", "double_move")
        self.assertGreater(share(sample("Air Raid / Spread", ai.State(1, 10, 45, 2, 800, 0), n=3000), "pass", shots),
                           share(sample("Air Raid / Spread", ai.State(3, 10, 45, 2, 800, 0), n=3000), "pass", shots))

    def test_two_minute_drill_prefers_sideline_routes_over_screens(self):
        late = sample("Air Raid / Spread", ai.State(2, 8, 40, 4, 90, -4), n=3000)
        early = sample("Air Raid / Spread", ai.State(2, 8, 40, 2, 800, 0), n=3000)
        side = ("out", "deep_out", "comeback", "fade_stop")
        self.assertGreater(share(late, "pass", side), share(early, "pass", side))
        self.assertLess(share(late, "pass", ("screen", "tunnel_screen", "middle_screen", "slip_screen")),
                        share(early, "pass", ("screen", "tunnel_screen", "middle_screen", "slip_screen")))

    def test_leading_late_teams_run_inside_to_burn_clock(self):
        inside = lambda cs: sum(PB.RUN_PLAYS[c.play].gap == "inside" for c in cs if c.kind == "run") / max(1, sum(c.kind == "run" for c in cs))
        self.assertGreater(inside(sample("West Coast", ai.State(1, 10, 40, 4, 300, 10))),
                           inside(sample("West Coast", ai.State(1, 10, 40, 4, 800 if False else 900, 0))))


if __name__ == "__main__":
    unittest.main()


class WeeklyPlanSteersCalls(unittest.TestCase):
    """Le plan de match de la semaine oriente les appels du coordinateur ; l'Erhardt-Perkins s'y plie bien plus que le Power Run."""

    @staticmethod
    def _deep_share(scheme, focus, n=3000):
        from FootballEngine import gameplan as GP
        coach = roster.Coach(scheme=scheme, play_calling=70)
        o = ai.OffenseAI(coach, roster.Coach(), random.Random(5))
        o.plan = GP.make_plan(focus, (), 80.0, 60.0) if focus else None
        calls = [o.call(ai.State(2, 8, 45, 2, 800, 0), ai.Tendencies(), "X", roster.Coach(), {}) for _ in range(n)]
        passes = [c for c in calls if c.kind == "pass"]
        return sum(PB.PASS_CONCEPTS[c.play].depth == "deep" for c in passes) / max(1, len(passes))

    def test_focus_changes_the_calls_and_the_ep_adapts_most(self):
        gain = {sch: self._deep_share(sch, ("pass_deep",)) - self._deep_share(sch, None) for sch in ("Erhardt-Perkins", "Power Run")}
        self.assertGreater(gain["Erhardt-Perkins"], 0.02)
        self.assertGreater(gain["Erhardt-Perkins"], gain["Power Run"])
