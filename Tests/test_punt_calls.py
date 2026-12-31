"""
Appels de punt, focus d'un jeu et deuxième retourneur.
    python -m unittest Tests.test_punt_calls -v
"""
import math
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from FootballEngine import punt_calls as PC, returns2d as RT, roster  # noqa: E402
from FootballEngine.game import Game, simulate_game  # noqa: E402
from Game.live_match import LiveMatch  # noqa: E402

A, B = "Bears", "Chiefs"


class Calls(unittest.TestCase):
    def test_block_chance_follows_both_calls(self):
        base = PC.block_chance("balanced", "balanced")
        self.assertGreater(PC.block_chance("max_cover", "block"), PC.block_chance("balanced", "block"))
        self.assertLess(PC.block_chance("max_protect", "block"), PC.block_chance("balanced", "block"))
        self.assertGreater(PC.block_chance("balanced", "block"), 3 * base)
        self.assertLess(PC.block_chance("balanced", "max_return"), base)

    def test_return_yards_follow_both_calls(self):
        a, b = roster.load_team(A).fresh(), roster.load_team(B).fresh()
        for t in (a, b):                                                          # les équipes telles que dans les effectifs : rien de ce qu'une partie en cours leur a appris
            t.st_ready, t.chem_pts = 75.0, 0.0
            for p in {id(p): p for group in t.players.values() for p in group}.values():
                p.mastery, p.morale_pts, p.boost = {}, 0.0, 0.0

        def net(punt, ret):
            rows = [RT.punt_return(x, y, y.best("P"), 70.0, 46, random.Random(i), 0.0, False, (punt, ret)) for i in range(600) for x, y in ((a, b), (b, a))]
            back = [r.yards for r in rows if not r.fair_catch]                    # yards par retour : l'appel change aussi le nombre d'arrêts de volée
            return sum(back) / len(back)
        balanced = net("balanced", "balanced")
        self.assertGreater(net("balanced", "max_return"), balanced)
        self.assertLess(net("balanced", "block"), balanced)
        self.assertLess(net("max_cover", "balanced"), balanced)

    def test_the_user_calls_his_side_and_the_event_says_so(self):
        asked = []

        class Me:
            def punt_call(self, side, advice, game):
                asked.append(side)
                return "max_protect" if side == "punt" else "block"
        for seed in range(3):
            g = Game(roster.load_team(A), roster.load_team(B), seed=seed, controllers={A: Me()}, engine="abstract")
            for e in g.play().events:
                if e.type == "punt":
                    self.assertIn("punt_max_protect" if e.situation.offense == A else "pr_block", e.flags)
        self.assertEqual(set(asked), {"punt", "return"})

    def test_live_validation(self):
        self.assertEqual(LiveMatch._validate("punt_call", {"choice": "max_return"}), {"choice": "max_return"})
        with self.assertRaises(ValueError):
            LiveMatch._validate("punt_call", {"choice": "fake"})


class Focus(unittest.TestCase):
    def test_doubles_come_with_the_call_and_keep_the_rest_of_the_plan(self):
        g = Game(roster.load_team(A), roster.load_team(B), seed=1, engine="abstract")
        rushers, receivers = g.double_targets(A)
        g.set_doubles(A, receivers=[receivers[0].id])
        g.set_doubles(A, rushers=[rushers[0].id])
        self.assertEqual((g.plans[A].double_receivers, g.plans[A].double_rushers), ((receivers[0].id,), (rushers[0].id,)))
        call = {"personnel": "nickel", "coverage": "cover_3", "tags": ["pass", "deep"], "press": True}
        self.assertEqual(LiveMatch._validate("defense", {"call": call, "doubles": ["X"]})["doubles"], ["X"])
        self.assertNotIn("doubles", LiveMatch._validate("defense", {"call": call}))
        with self.assertRaises(ValueError):
            LiveMatch._validate("defense", {"call": call, "doubles": ["X", "Y", "Z"]})


class SecondReturner(unittest.TestCase):
    def test_he_finds_someone_to_block_most_of_the_time(self):
        a, b = roster.load_team(A), roster.load_team(B)
        hits = n = 0
        for i in range(80):
            t = RT.kickoff_return(a, b, b.best("K"), random.Random(i)).trace
            catch = next(m["t"] for m in t["marks"] if m["type"] == "catch")
            me = next(k for k, p in enumerate(t["players"]) if p["label"] == "R2")
            them = [k for k, p in enumerate(t["players"]) if p["team"] == "D"]
            at = lambda f, k: (f[2 * k] / t["scale"], f[2 * k + 1] / t["scale"])      # noqa: E731
            n += 1
            hits += any(math.dist(at(f, me), at(f, d)) < 1.2 for f in t["frames"][round(catch / t["dt"]):] for d in them)
        self.assertGreater(hits / n, 0.5)


class Match(unittest.TestCase):
    def test_a_2d_game_with_punts_runs_to_the_end(self):
        r = simulate_game(roster.load_team(A), roster.load_team(B), seed=4, engine="2d")
        self.assertTrue(any(e.type == "punt" for e in r.events))


if __name__ == "__main__":
    unittest.main()
