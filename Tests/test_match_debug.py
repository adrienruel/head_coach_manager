"""
Retours de jeu du 26/12 (todo_debug.md) : coup d'envoi au choix, remplaçants dans les matchs pliés, temps morts du head coach, QB rattrapé derrière la ligne.
    python -m unittest Tests.test_match_debug -v
"""
import random
import unittest
from unittest import mock

from FootballEngine import ai, kickoff_calls as KO, render_text, roster
from FootballEngine.game import Game, simulate_game
from Game.live_match import LiveController, LiveMatch

A, B = "Bears", "Chiefs"


def game(seed=1, **kw):
    kw.setdefault("engine", "abstract")
    return Game(roster.load_team(A), roster.load_team(B), seed=seed, **kw)


class Kickoffs(unittest.TestCase):
    def test_the_ai_mix_keeps_the_touchback_rate(self):
        for base in (0.05, 0.21, 0.40, 0.55):
            rng, n = random.Random(3), 40000
            got = sum(rng.random() < KO.touchback_chance(KO.ai_call(base, rng), base) for _ in range(n)) / n
            self.assertAlmostEqual(got, base, delta=0.01)

    def test_full_power_is_a_touchback_and_a_placement_kick_is_returned(self):
        class Me:
            def __init__(self, kick):
                self.kick = kick

            def kickoff_call(self, advice, g):
                return self.kick
        rate = {}
        for kick in KO.CALLS:
            kicks = [e for s in range(12) for e in game(s, controllers={A: Me(kick)}).play().events if e.type == "kickoff" and f"kick_{kick}" in e.flags and e.situation.offense == A]
            kicks = kicks or [e for s in range(12) for e in game(s, controllers={A: Me(kick), B: Me(kick)}).play().events if e.type == "kickoff" and "onside" not in e.flags]
            rate[kick] = sum(e.result == "touchback" for e in kicks) / len(kicks)
        self.assertGreater(rate["full"], 0.5)
        self.assertLess(rate["placement"], 0.12)

    def test_live_choice(self):
        self.assertEqual(LiveMatch._validate("kickoff", {"choice": "full"}), {"choice": "full"})
        self.assertEqual(LiveMatch._validate("onside", {"choice": "placement"}), {"choice": False, "kick": "placement"})
        self.assertEqual(LiveMatch._validate("onside", {"choice": True}), {"choice": True})
        with self.assertRaises(ValueError):
            LiveMatch._validate("kickoff", {"choice": "squib"})


class Backups(unittest.TestCase):
    def test_when_the_starters_sit(self):
        self.assertEqual(ai.garbage_tier(2, 100, 40), 0)
        self.assertEqual(ai.garbage_tier(4, 900, 14), 0)
        self.assertEqual(ai.garbage_tier(4, 400, 24), 1)
        self.assertEqual(ai.garbage_tier(4, 400, -24), 0)                    # l'équipe menée garde ses titulaires plus longtemps
        self.assertEqual(ai.garbage_tier(4, 200, -24), 1)
        self.assertEqual(ai.garbage_tier(4, 300, 38), 2)
        self.assertEqual(ai.garbage_tier(4, 400, 17, now=1), 1)              # un touchdown d'écart en moins ne suffit pas à tout changer
        self.assertEqual(ai.garbage_tier(4, 400, 10, now=1), 0)              # le match se resserre : les titulaires reviennent

    def test_backups_enter_a_blowout_and_the_order_comes_back(self):
        g = game()
        before = {t: {p: [x.id for x in lst] for p, lst in s.players.items()} for t, s in g.teams.items()}
        g.quarter, g.clock, g.score = 4, 400, {A: 45, B: 3}
        g.who_plays()
        self.assertEqual(g.tiers[A], 2)
        self.assertNotEqual(g.teams[A].players["QB"][0].id, before[A]["QB"][0])
        self.assertEqual([p.id for p in g.teams[A].players["K"]], before[A]["K"])
        g.score = {A: 45, B: 40}
        g.who_plays()
        self.assertEqual({t: {p: [x.id for x in lst] for p, lst in s.players.items()} for t, s in g.teams.items()}, before)

    def test_the_coach_can_pick_the_unit_and_reorder_it(self):
        g = game()
        wr = [p.id for p in g.teams[A].players["WR"]]
        g.tier_choice[A] = 1
        g.who_plays()
        shown = list(g.teams[A].players["WR"])
        k = g._tier_shift("WR", len(wr), 1)
        self.assertEqual([p.id for p in shown], wr[k:] + wr[:k])
        g.set_order(A, "WR", [shown[1], shown[0]] + shown[2:])
        g.tier_choice[A] = 0
        g.who_plays()
        self.assertEqual([p.id for p in g.teams[A].players["WR"]], wr[:k] + [wr[k + 1], wr[k]] + wr[k + 2:])

    def test_the_play_by_play_says_it(self):
        ev = next(e for e in simulate_game(roster.load_team(A), roster.load_team(B), seed=2).events if e.type == "run")
        ev.flags = ["unit1_" + A]
        self.assertIn(f"The {A} send in the second team.", render_text.describe(ev))


class HeadCoachTimeouts(unittest.TestCase):
    def controller(self, delegated, auto=False):
        c = LiveController.__new__(LiveController)
        c.live = mock.Mock(delegated=delegated, auto=auto, skip_to=None, user=A, real=False)
        c.live.ask = lambda kind, info: None if kind in delegated or auto else {"choice": False}
        return c

    def test_a_coordinator_leaves_them_to_his_head_coach(self):
        g = game()
        g.quarter, g.clock = 4, 100
        self.assertIsNone(self.controller({"timeout"}).timeout(g.state(), g))
        self.assertIsNone(self.controller(set(), auto=True).timeout(g.state(), g))      # « finir le match » : le staff aussi
        self.assertIs(self.controller(set()).timeout(g.state(), g), False)                # head coach : votre réponse

    def test_he_takes_some_in_both_clocks(self):
        for real in (False, True):
            n = 0
            for seed in range(14):
                c = self.controller({"timeout"})
                c.live.real = real
                for name in ("offense_call", "defense_call", "presnap", "hold", "halftime", "halftime_plan", "fourth_down", "punt_call", "onside", "kickoff_call", "snap_elapsed"):
                    setattr(c, name, lambda *a, **k: None)
                c.take_recall = c.headset_off = lambda: False
                g = game(seed, controllers={A: c}, real_clock=real)
                n += sum(e.type == "timeout" and e.result == A for e in g.play().events)
            self.assertGreater(n, 3, f"real={real}")

    def test_he_breaks_a_runaway_drive(self):
        g = game()
        g.offense, g.quarter, g.clock, g.yard = B, 1, 500, 78
        ev = lambda **k: mock.Mock(type="run", yards=15, first_down=True, turnover=False, situation=mock.Mock(offense=B), **k)      # noqa: E731
        g.events = [ev() for _ in range(5)]
        g.rng = mock.Mock(random=lambda: 0.0)
        self.assertTrue(ai.staff_timeout(g, A))
        g.timeouts[A] = 2
        self.assertFalse(ai.staff_timeout(g, A))


class Scrambles(unittest.TestCase):
    def test_caught_behind_the_line_is_a_sack(self):
        for engine, n in (("2d", 14), ("abstract", 60)):
            sacks = 0
            for seed in range(n):
                for e in simulate_game(roster.load_team(A), roster.load_team(B), seed=seed, engine=engine, keep_traces=False).events:
                    if e.result == "scramble":
                        self.assertGreaterEqual(e.yards, 0)
                    elif e.type == "sack" and "scramble" in e.flags:
                        sacks += 1
                        self.assertLess(e.yards, 0)
                        self.assertTrue(e.players["defender"])
            self.assertGreater(sacks, 0, engine)


class InsideTheField(unittest.TestCase):
    def test_routes_and_coverage_stay_on_the_field_near_the_goal_line(self):
        from FootballEngine import geometry as G, plays2d as P
        from FootballEngine.playbook import BLITZES, COVERAGES, PASS_CONCEPTS
        off_t, def_t = roster.load_team(A), roster.load_team(B)
        from FootballEngine import resolve as R
        from FootballEngine.playbook import DEF_PERSONNEL, OFF_PERSONNEL
        for name in ("verticals", "post", "corner", "wheel", "pa_leak", "smash"):
            for to_goal in (4, 12, 50):
                for seed in range(6):
                    off, dfn = R.build_off_unit(off_t, OFF_PERSONNEL["11"]), R.build_def_unit(def_t, DEF_PERSONNEL["nickel"])
                    t = P.pass_2d(off, dfn, PASS_CONCEPTS[name], COVERAGES["cover_3"], BLITZES["none"], None, (None, None), 70, 70, random.Random(seed), to_goal, ball_y=G.MID + 3).trace
                    thrown = next((m["t"] for m in t["marks"] if m["type"] in ("throw", "sack", "scramble", "throwaway")), 0)
                    for f in t["frames"][:int(thrown / t["dt"])]:
                        for i, p in enumerate(t["players"]):
                            x, y = f[2 * i] / t["scale"], f[2 * i + 1] / t["scale"]
                            self.assertTrue(x < 111.0 and -1.0 < y < G.FIELD_W + 1.0, (name, to_goal, seed, p["group"], x, y))


class FlagsOnTime(unittest.TestCase):
    def test_a_foul_shown_during_the_play_is_not_played_a_second_time(self):
        seen = 0
        for seed in range(10):
            events = simulate_game(roster.load_team(A), roster.load_team(B), seed=seed, engine="2d").events
            for before, e in zip(events, events[1:]):
                if "tacked_on" not in e.flags:
                    continue
                seen += 1
                self.assertIsNone(e.trace)
                marks = before.trace["marks"]
                flag, hit = next(m for m in marks if m["type"] == "flag"), next((m for m in marks if m["type"] == "contact"), None)
                foul = next(m for m in marks if m["type"] == "foul")
                if hit and foul["foul"] in ("facemask", "tripping"):
                    self.assertLess(flag["t"] - hit["t"], 0.35)                    # le mouchoir part au plaquage, pas une fois l'action finie
        self.assertGreater(seen, 3)


if __name__ == "__main__":
    unittest.main()
