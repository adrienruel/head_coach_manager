"""Fins de mi-temps, punts bloqués ramenés, ballons perdus après une réception ou sur un retour, fautes qui viennent de l'action jouée."""
import os
import random
import sys
import unittest
from types import SimpleNamespace as NS
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import ai, fouls2d as F, render_text, resolve as R, roster  # noqa: E402
from FootballEngine.events import caught, giveaways  # noqa: E402
from FootballEngine.game import Game  # noqa: E402
from Game import boxscore  # noqa: E402

A, B = "Bears", "Chiefs"


def game(seed=1, engine="abstract", traces=False):
    return Game(roster.load_team(A), roster.load_team(B), seed=seed, engine=engine, keep_traces=traces)


class KickBeforeFourth(unittest.TestCase):
    def state(self, **k):
        return ai.State(**{"down": 1, "distance": 10, "yard_line": 75, "quarter": 2, "clock": 6, "diff": 0, **k})

    def test_no_time_left_for_another_play(self):
        self.assertTrue(ai.kick_before_fourth(self.state(), 2, 0.9, 42))
        self.assertTrue(ai.kick_before_fourth(self.state(clock=14), 0, 0.9, 42))
        self.assertFalse(ai.kick_before_fourth(self.state(clock=14), 1, 0.9, 42))          # un temps mort en poche : on tente d'abord de se rapprocher

    def test_only_when_three_points_matter(self):
        self.assertTrue(ai.kick_before_fourth(self.state(quarter=4, diff=-3), 1, 0.9, 42))
        self.assertFalse(ai.kick_before_fourth(self.state(quarter=4, diff=-7), 1, 0.9, 42))
        self.assertFalse(ai.kick_before_fourth(self.state(quarter=1), 1, 0.9, 42))
        self.assertFalse(ai.kick_before_fourth(self.state(yard_line=40), 1, 0.05, 77))

    def test_halves_do_not_end_in_range_without_a_kick(self):
        wasted = kicks = 0
        for seed in range(60):
            events = game(seed).play().events
            for e, nxt in zip(events, events[1:]):
                s = e.situation
                kicks += e.type == "field_goal" and s.down < 4
                if s.quarter == 2 and nxt.situation.quarter == 3 and e.type in ("run", "pass", "sack") and s.down < 4 and not e.turnover and not e.touchdown and s.yard_line >= 72:
                    wasted += 1
        self.assertGreater(kicks, 8)
        self.assertLess(wasted, kicks / 2)


class BlockedPunts(unittest.TestCase):
    def blocked(self, yard, picked):
        g = game()
        g.offense, g.yard, g.down, g.dist, g.clock = A, yard, 4, 8, 500
        g._block_recovery = lambda receiving: picked
        import FootballEngine.punt_calls as PC
        keep, PC.block_chance = PC.block_chance, lambda *a: 1.0
        try:
            g._punt(g.teams[A], ("balanced", "balanced"))
        finally:
            PC.block_chance = keep
        return g

    def test_taken_in_for_a_touchdown(self):
        g = self.blocked(30, {"x": 24, "back": 24, "td": True, "safety": False, "by": roster.load_team(B).players["LB"][3]})
        punt = next(e for e in g.events if e.type == "punt")
        self.assertTrue(punt.touchdown)
        self.assertEqual(g.score[A], 0)
        self.assertGreaterEqual(g.score[B], 6)
        self.assertEqual(g._kicking_team, B)
        self.assertEqual(boxscore.scoring_summary([e.to_dict() for e in g.events], A, B)[0]["team"], B)

    def test_returned_short_of_the_goal_line(self):
        g = self.blocked(30, {"x": 24, "back": 5, "td": False, "safety": False, "by": roster.load_team(B).players["LB"][3]})
        self.assertEqual((g.offense, g.yard, g.down), (B, 81, 1))
        self.assertEqual(g.score[B], 0)

    def test_in_the_end_zone_the_punting_team_can_fall_on_it(self):
        g = self.blocked(4, {"x": 0, "back": 0, "td": False, "safety": True, "by": None})
        self.assertEqual(g.score[B], 2)
        self.assertEqual(g._kicking_team, A)

    def test_some_are_returned_all_the_way(self):
        g = game()
        g.yard = 31
        n = [g._block_recovery(B)["td"] for _ in range(2000)]
        self.assertAlmostEqual(sum(n) / len(n), 0.22, delta=0.04)


class GoalLines(unittest.TestCase):
    """Près des en-buts et de la fin des quarts : le ballon ne sort pas du terrain et le temps est compté juste."""

    @classmethod
    def setUpClass(cls):
        cls.results = [game(s).play() for s in range(60)] + [game(s, "2d").play() for s in range(6)]

    def test_a_runner_tackled_in_his_own_end_zone_is_a_safety(self):
        real = R.resolve_run

        def stuffed(*a, **k):
            res = real(*a, **k)
            res.yards, res.fumble_lost = -4, False
            return res
        seen = 0
        for seed in range(12):
            g = game(seed)
            g.offense, g.yard, g.down, g.dist, g.clock, g._kickoff_pending = A, 2, 1, 10, 500, False
            with mock.patch.object(R, "resolve_run", stuffed):
                g._play()
            for e in (e for e in g.events if e.type == "run" and e.result != "scramble" and e.situation.yard_line == 2):
                self.assertEqual((e.result, e.points, e.yards, g.score[B]), ("safety", 2, -2, 2))
                self.assertIn("SAFETY", render_text.describe(e))
                self.assertEqual(g.stats[e.players["carrier"]["id"]]["rush_yds"], -2)
                seen += 1
        self.assertGreater(seen, 2)

    def test_the_ball_stays_on_the_field_and_goal_to_go_is_never_longer_than_the_field(self):
        for r in self.results:
            for e in r.events:
                s = e.situation
                self.assertTrue(1 <= s.yard_line <= 99, (e.type, e.result, s))
                if e.type in ("run", "pass", "sack"):
                    self.assertLessEqual(s.distance, 100 - s.yard_line)

    def test_a_quarter_lasts_fifteen_minutes(self):
        for r in self.results:
            for q in (1, 2, 3, 4):
                self.assertEqual(sum(e.seconds for e in r.events if e.situation.quarter == q), 900)


class LooseBalls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        keep = R.Tuning.CATCH_FUMBLE_RATE, R.Tuning.RETURN_FUMBLE_RATE
        R.Tuning.CATCH_FUMBLE_RATE, R.Tuning.RETURN_FUMBLE_RATE = 0.08, 0.15        # bien plus que la réalité, pour en voir assez
        try:
            cls.results = [game(s, e).play() for e, n in (("abstract", 10), ("2d", 5)) for s in range(n)]
        finally:
            R.Tuning.CATCH_FUMBLE_RATE, R.Tuning.RETURN_FUMBLE_RATE = keep

    def test_a_catch_can_be_fumbled_and_still_counts_as_a_catch(self):
        for r in self.results:
            lost = [e for e in r.events if e.type == "pass" and e.result == "fumble"]
            for e in lost:
                self.assertTrue(caught(e) and e.turnover)
                self.assertTrue(e.players["target"] and e.players["recoverer"])
                self.assertNotEqual(e.next_situation.offense, e.situation.offense)
            cmp_ = sum(caught(e) for e in r.events)
            self.assertEqual(cmp_, sum(s["pass_cmp"] for s in r.stats.values()))
            self.assertEqual(cmp_, sum(s["rec"] for s in r.stats.values()))
        self.assertGreater(sum(e.type == "pass" and e.result == "fumble" for r in self.results for e in r.events), 10)

    def test_a_fumbled_return_gives_the_ball_to_the_kicking_team(self):
        seen = 0
        for r in self.results:
            for e in r.events:
                if "return_fumble" not in e.flags:
                    continue
                seen += 1
                lost_by = e.matchups["fumble"]["lost_by"]
                if not e.touchdown:
                    self.assertNotEqual(e.next_situation.offense, lost_by)
                self.assertFalse(e.turnover)
        self.assertGreater(seen, 5)

    def test_giveaways_match_the_player_statistics(self):
        for r in self.results:
            events = [e.to_dict() for e in r.events]
            for t in (A, B):
                mine = sum(s["int_thrown"] + s["fumbles_lost"] for s in r.stats.values() if s["team"] == t)
                self.assertEqual(giveaways(events, t), mine)
                self.assertEqual(boxscore.team_stats(events, t, B if t == A else A)["turnovers"], mine)


class LiveFouls(unittest.TestCase):
    def share(self, wanted, n=20000, **res):
        rng = random.Random(3)
        r = NS(**{"kind": "complete", "yards": 6, "flags": [], "matchups": {}, "fumble_lost": False, "dpi": False, "air_yards": 3, **res})
        return sum((F.live(r, "pass", rng, 0.05, 0.05, 60) or ("", 0))[0] == wanted for _ in range(n)) / n

    def test_a_beaten_blocker_holds_more_often(self):
        duel = lambda edge: {"duels": [{"offense": "A", "defense": "B", "edge": edge}]}      # noqa: E731
        self.assertGreater(self.share("holding", matchups=duel(20)), 1.8 * self.share("holding", matchups=duel(-10)))

    def test_the_passer_is_hit_late_when_the_rush_gets_there(self):
        self.assertGreater(self.share("roughing", flags=["pressure"]), 2 * self.share("roughing"))

    def test_a_play_called_back_does_not_count(self):
        for seed in range(12):
            r = game(seed).play()
            for e in (e for e in r.events if e.type == "penalty" and e.result == "offense_penalty" and "wiped" in e.matchups):
                self.assertFalse(e.touchdown or e.points or e.turnover)
                self.assertEqual(e.next_situation.down, e.situation.down)
                self.assertLess(e.next_situation.yard_line, max(2, e.situation.yard_line))          # sur sa propre ligne d'un yard, on ne recule plus
            gained = sum(e.yards for e in r.events if caught(e))
            self.assertEqual(gained, sum(s["pass_yds"] for s in r.stats.values()))

    def test_yards_are_added_to_a_play_that_counts(self):
        tacked = 0
        for seed in range(12):
            events = game(seed).play().events
            for before, e in zip(events, events[1:]):
                if "tacked_on" in e.flags:
                    tacked += 1
                    self.assertGreater(before.yards, 0)
                    self.assertEqual(e.next_situation.down, 1)
                    self.assertGreaterEqual(e.next_situation.yard_line, before.situation.yard_line + before.yards)
        self.assertGreater(tacked, 5)

    def test_the_number_of_penalties_stays_realistic(self):
        teams = sorted(roster.load_team(A) and roster._LEAGUE["teams"])                                   # toute la ligue : le nombre dépend de la discipline des deux coachs
        play = lambda i: Game(roster.load_team(teams[i % 32]), roster.load_team(teams[(i + 1 + i // 32) % 32]), seed=i, engine="abstract", keep_traces=False).play()      # noqa: E731
        n = sum(e.type == "penalty" for i in range(96) for e in play(i).events) / 192
        self.assertAlmostEqual(n, 6.3, delta=0.7)


if __name__ == "__main__":
    unittest.main()
