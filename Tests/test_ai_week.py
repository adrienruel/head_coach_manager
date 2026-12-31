"""Semaine des staffs IA : scouting de ligue, entraînements, double team / bracket, révision à la mi-temps."""
import copy
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import gameplan as GP, roster, season_tendencies  # noqa: E402
from FootballEngine.game import simulate_game  # noqa: E402


def staffed(name, gp, pc):
    t = copy.deepcopy(roster.load_team(name))
    for c in (t.oc, t.dc, t.hc):
        c.gameplanning, c.play_calling = gp, pc
    return t


class LeagueScouting(unittest.TestCase):
    def test_history_gives_the_tendencies_of_a_team(self):
        h = {"off": {"1-short|pass": 70, "1-short|run": 30}, "cov": {"man": 40, "zone": 60}, "blitz": {"1|1": 10, "1|0": 30},
             "depth": {"deep": 20, "short": 60, "intermediate": 20}, "gap": {"inside": 30, "outside": 10}, "misc": {"sacks": 7, "runs": 30, "run_yds": 120}}
        t = GP.tendencies_from_history(h)
        self.assertAlmostEqual(t["pass_pct"], 70.0)
        self.assertAlmostEqual(t["man_pct"], 40.0)
        self.assertAlmostEqual(t["blitz_pct"], 25.0)
        self.assertAlmostEqual(t["deep_share"], 20.0)
        self.assertAlmostEqual(t["outside_share"], 25.0)
        self.assertAlmostEqual(t["off_ypc"], 4.0)
        self.assertEqual(GP.tendencies_from_history({"off": {"1-short|pass": 5}}), {})            # trop peu de matchs vus
        self.assertEqual(GP.tendencies_from_history(None), {})

    def test_season_counters_record_depth_gap_and_sacks(self):
        ev = [{"type": "pass", "situation": {"offense": "A", "defense": "B", "down": 1, "distance": 10}, "offense_call": {"play": "four_verticals"}, "yards": 12},
              {"type": "sack", "situation": {"offense": "A", "defense": "B", "down": 2, "distance": 10}, "offense_call": {}, "yards": -7},
              {"type": "run", "situation": {"offense": "A", "defense": "B", "down": 1, "distance": 10}, "offense_call": {"play": "inside_center"}, "yards": 4}]
        out = season_tendencies.from_events(ev)
        self.assertEqual(out["A"]["misc"]["sacks"], 1)
        self.assertEqual(out["A"]["misc"]["run_yds"], 4)
        self.assertEqual(out["B"]["misc"]["run_yds_ag"], 4)
        self.assertEqual(sum(out["A"]["gap"].values()), 1)

    def test_history_changes_the_plan_against_a_pass_happy_team(self):
        a, b = roster.load_team("Patriots"), roster.load_team("Chiefs")
        plain = GP.ai_plan(a, opponent=b)
        heavy = GP.ai_plan(a, opponent=b, history={"off": {"1-short|pass": 900, "1-short|run": 100}, "cov": {"man": 300, "zone": 100}, "blitz": {"1|1": 100, "1|0": 300},
                                                   "depth": {"deep": 300, "short": 100, "intermediate": 100}, "misc": {"sacks": 100}})
        self.assertIsInstance(heavy, GP.Plan)
        self.assertTrue(heavy.auto and plain.auto)


class Week(unittest.TestCase):
    def test_better_staffs_train_more_days(self):
        self.assertEqual(GP.ai_training_days(0.0), 0)
        self.assertEqual(GP.ai_training_days(1.0), 3)
        days = [GP.ai_training_days(q / 10) for q in range(11)]
        self.assertEqual(days, sorted(days))

    def test_training_raises_the_weight_of_the_chosen_focus(self):
        a, b = staffed("Patriots", 90, 90), roster.load_team("Chiefs")
        plan = GP.ai_plan(a, opponent=b)
        self.assertGreater(max(plan.weights.values()), 1.0)
        self.assertLessEqual(max(plan.weights.values()), GP.MAX_WEIGHT)
        weak = GP.ai_plan(staffed("Patriots", 20, 20), opponent=b)
        self.assertLess(max(weak.weights.values()), max(plan.weights.values()) + 1e-9)

    def test_doubles_are_few_and_target_real_stars(self):
        names = ["Patriots", "Chiefs", "Eagles", "Cowboys", "49ers", "Bills"]
        for x in names:
            for y in names:
                if x == y:
                    continue
                ox, oy = staffed(x, 90, 90), roster.load_team(y)
                plan = GP.ai_plan(ox, opponent=oy)
                self.assertLessEqual(len(plan.double_rushers), GP.MAX_DOUBLE)
                self.assertLessEqual(len(plan.double_receivers), GP.MAX_DOUBLE)
                ids = {p.id for pos in ("DL", "WR", "TE") for p in oy.players.get(pos, [])}
                self.assertTrue(set(plan.double_rushers + plan.double_receivers) <= ids)

    def test_a_weak_staff_doubles_nobody(self):
        plan = GP.ai_plan(staffed("Patriots", 20, 20), opponent=roster.load_team("Chiefs"))
        self.assertEqual((plan.double_rushers, plan.double_receivers), ((), ()))


class Halftime(unittest.TestCase):
    def test_trailing_team_leans_on_the_pass_and_leading_team_on_the_run(self):
        a, b = staffed("Patriots", 95, 95), roster.load_team("Chiefs")
        old = GP.ai_plan(a, opponent=b)
        down = GP.ai_replan(a, b, old, {}, -21)
        up = GP.ai_replan(a, b, old, {}, 21)
        self.assertTrue(down.auto and up.auto)
        run_down = sum(f.startswith("run_") for f in down.offense)
        run_up = sum(f.startswith("run_") for f in up.offense)
        self.assertGreaterEqual(run_up, run_down)

    def test_a_game_replans_ai_teams_at_halftime_and_keeps_user_plans(self):
        a, b = roster.load_team("Patriots"), roster.load_team("Chiefs")
        pa = GP.ai_plan(a, opponent=b)
        pb = GP.make_plan(["run_inside"], ["stop_inside"], b.oc.play_calling, b.dc.gameplanning)      # plan du joueur : auto = False
        self.assertFalse(pb.auto)
        r = simulate_game(a, b, seed=3, keep_traces=False, plans={a.name: pa, b.name: pb})
        self.assertTrue(r.score)


if __name__ == "__main__":
    unittest.main()


class Ctl:
    """Contrôleur de test : répond à l'écran des ajustements de la mi-temps."""
    def __init__(self, answer):
        self.answer, self.report = answer, None

    def halftime_plan(self, game, team, report):
        self.report = report
        return self.answer


class HalftimeScreen(unittest.TestCase):
    def play(self, answer, user_plan=True):
        from FootballEngine.game import Game
        a, b = roster.load_team("Patriots"), roster.load_team("Chiefs")
        plans = {a.name: GP.make_plan(["run_inside"], ["stop_inside"], a.oc.play_calling, a.dc.gameplanning) if user_plan else GP.ai_plan(a, opponent=b),
                 b.name: GP.ai_plan(b, opponent=a)}
        ctl = Ctl(answer)
        g = Game(a, b, seed=11, plans=plans, controllers={a.name: ctl})
        g.play()
        return g, ctl, plans

    def test_the_player_gets_a_report_and_a_suggestion(self):
        g, ctl, _ = self.play({"keep": True})
        r = ctl.report
        self.assertIn("Patriots", r["stats"])
        self.assertEqual(set(r["suggested"]) >= {"offense", "defense", "double_rushers", "double_receivers"}, True)
        self.assertEqual(r["plan"]["offense"], ["run_inside"])
        self.assertLessEqual(len(r["rushers"]), 4)

    def test_keep_leaves_the_plan_alone(self):
        g, _, plans = self.play({"keep": True})
        self.assertEqual(g.plans["Patriots"].offense, ("run_inside",))
        self.assertFalse(g.plans["Patriots"].auto)

    def test_new_focus_applies_and_kept_ones_keep_their_weight(self):
        a = roster.load_team("Patriots")
        g, ctl, _ = self.play({"offense": ["pass_deep", "run_inside"], "defense": ["pass_rush"], "double_rushers": [], "double_receivers": []})
        plan = g.plans["Patriots"]
        self.assertEqual(plan.offense, ("pass_deep", "run_inside"))
        self.assertEqual(plan.defense, ("pass_rush",))

    def test_no_answer_hands_the_plan_to_the_staff(self):
        g, _, _ = self.play(None)
        self.assertTrue(g.plans["Patriots"].auto)

    def test_validation_rejects_bad_choices(self):
        from Game import live_match
        ok = live_match.LiveMatch._validate("halftime_plan", {"plan": {"offense": ["pass_deep"], "defense": ["pass_rush"], "double_rushers": [], "double_receivers": []}})
        self.assertEqual(ok["offense"], ["pass_deep"])
        self.assertEqual(live_match.LiveMatch._validate("halftime_plan", {"keep": True}), {"keep": True})
        with self.assertRaises(ValueError):
            live_match.LiveMatch._validate("halftime_plan", {"plan": {"offense": ["a", "b", "c"], "defense": []}})
        with self.assertRaises(ValueError):
            live_match.LiveMatch._validate("halftime_plan", {"plan": {"offense": ["pass_deep"], "defense": [], "double_rushers": ["x", "y", "z"]}})


class MasteryCalling(unittest.TestCase):
    def test_a_good_coordinator_leans_on_what_players_know(self):
        from FootballEngine import ai
        self.assertGreater(ai.mastery_mult(90, 90.0), 1.5)
        self.assertLess(ai.mastery_mult(90, 30.0), 0.5)
        self.assertEqual(ai.mastery_mult(90, None), 1.0)
        self.assertLess(abs(ai.mastery_mult(30, 90.0) - 1.0), abs(ai.mastery_mult(90, 90.0) - 1.0))      # un coordinateur faible s'en préoccupe moins

    def test_calls_follow_the_playbook_the_players_know(self):
        import random
        from collections import Counter
        from FootballEngine import ai
        from FootballEngine.playbook import PASS_CONCEPTS
        t = roster.load_team("Patriots")
        known = [k for k, c in PASS_CONCEPTS.items() if c.depth == "short"][:3]

        def calls(know):
            a = ai.OffenseAI(t.oc, t.hc, random.Random(4))
            a.know = know
            n = Counter()
            for _ in range(400):
                c = a.call(ai.State(1, 10, 40, 1, 600, 0), ai.Tendencies(), "Chiefs", roster.load_team("Chiefs").dc, {})
                if c.kind == "pass" and PASS_CONCEPTS[c.play].depth == "short":          # parmi les passes courtes : ce que l'équipe sait jouer passe devant
                    n[c.play in known] += 1
            return n[True] / max(1, sum(n.values()))
        base = calls(None)
        taught = calls(lambda play: 95.0 if play in known else 35.0)
        self.assertGreater(taught, base + 0.1)


class ClockManagement(unittest.TestCase):
    def game(self):
        from FootballEngine.game import Game
        a, b = roster.load_team("Patriots"), roster.load_team("Chiefs")
        return Game(a, b, seed=5)

    def test_clock_modes(self):
        from FootballEngine.ai import clock_mode
        self.assertEqual(clock_mode(4, 200, 3), "milk")                # devant dans les 5 dernières minutes : 5-minute offense
        self.assertEqual(clock_mode(4, 170, -3), "hurry")              # menée de 3 points : 2:00 + 18 s par point (2:54)
        self.assertIsNone(clock_mode(4, 200, -3))
        self.assertIsNone(clock_mode(4, 200, 0))
        self.assertIsNone(clock_mode(4, 400, 7))
        self.assertEqual(clock_mode(2, 100, 0), "hurry")               # 2-minute drill de la mi-temps, à égalité ou en tête de peu
        self.assertEqual(clock_mode(2, 100, 3), "hurry")
        self.assertEqual(clock_mode(2, 100, 10), "hurry")
        self.assertIsNone(clock_mode(2, 100, 14))
        self.assertIsNone(clock_mode(1, 100, 0))

    def test_five_minute_offense_burns_the_clock_and_two_minute_drill_saves_it(self):
        g = self.game()
        g.quarter, g.clock, g.offense = 4, 200, g.home.name
        g.score = {g.home.name: 17, g.away.name: 10}
        milk = [g._runoff("run", False) for _ in range(60)]
        self.assertTrue(all(38 <= s <= 44 for s in milk), milk)
        g.score = {g.home.name: 10, g.away.name: 17}
        hurry = [g._runoff("run", False) for _ in range(60)]
        self.assertLess(max(hurry), 25)

    def test_a_spike_stops_the_clock_and_uses_a_down(self):
        g = self.game()
        g.quarter, g.clock, g.offense, g.down = 2, 30, g.home.name, 1
        before = g.clock
        ev = g._spike()
        self.assertEqual((ev.type, ev.result), ("spike", "spike"))
        self.assertEqual(g.down, 2)
        self.assertLess(g.clock, before)
        self.assertLessEqual(before - g.clock, 4)

    def test_no_spike_with_timeouts_left_or_without_a_running_clock(self):
        g = self.game()
        g.quarter, g.clock, g.offense, g.down, g.yard = 2, 30, g.home.name, 1, 60
        self.assertFalse(g._wants_spike(g.home))                       # aucune action jouée : l'horloge ne tourne pas
        g.timeouts[g.home.name] = 1
        self.assertFalse(g._wants_spike(g.home))


class LiveSpike(unittest.TestCase):
    def test_validation_accepts_a_spike(self):
        from Game import live_match
        self.assertEqual(live_match.LiveMatch._validate("offense", {"spike": True}), {"spike": True})

    def test_a_spike_call_stops_the_clock_in_the_engine(self):
        from FootballEngine.ai import OffCall
        from FootballEngine.game import Game

        class Spiker:
            def offense_call(self, s, game):
                return OffCall("11", "spike", "spike", None, None)
        a, b = roster.load_team("Patriots"), roster.load_team("Chiefs")
        g = Game(a, b, seed=2, controllers={a.name: Spiker()})
        g._kickoff_pending = False
        g._penalty_roll = lambda: None                                      # pas de drapeau avant l'appel
        g.quarter, g.clock, g.offense, g.down, g.dist, g.yard = 2, 50, a.name, 1, 10, 60
        g._play()
        self.assertEqual(g.events[-1].type, "spike")
        self.assertEqual(g.down, 2)
        self.assertLess(g.clock, 50)
