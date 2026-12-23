"""
Punts près de l'en-but : le punter vise, le retourneur laisse filer, la couverture arrête le ballon.
    python -m unittest Tests.test_punts -v
"""
import os
import random
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import punts as PU, roster, scenes2d as SC  # noqa: E402
from FootballEngine.game import simulate_game  # noqa: E402


def outcome(acc, n=4000, room=58.0):
    """Part de punts morts dans les 10 derniers yards, et de touchbacks, pour un punter de cette précision."""
    p, rng, inside, tb = {"kick_accuracy": acc}, random.Random(3), 0, 0
    for _ in range(n):
        k = PU.kick(p, room, 46.0, rng)
        land = room - k.gross
        if land <= 0:
            tb += 1
        elif k.out:
            inside += land <= 10
        elif PU.lets_go(None, land, rng):
            how, spot = PU.bounce(p, None, land, rng)
            tb += how == "touchback"
            inside += how == "downed" and spot <= 10
        else:
            inside += land <= 10
    return inside / n, tb / n


class Punts(unittest.TestCase):
    def test_accuracy_pins_the_opponent(self):
        good, bad = outcome(93), outcome(58)
        self.assertGreater(good[0], bad[0] + 0.12)
        self.assertLess(good[1], bad[1] - 0.06)

    def test_full_leg_when_far_away(self):
        rng = random.Random(1)
        ks = [PU.kick({"kick_accuracy": 80}, 80.0, 46.0, rng) for _ in range(500)]
        self.assertFalse(any(k.pin or k.out for k in ks))
        self.assertAlmostEqual(sum(k.gross for k in ks) / 500, 46, delta=1.5)

    def test_returner_only_lets_short_ones_go(self):
        rng = random.Random(2)
        rate = lambda land: sum(PU.lets_go({"awareness": 75}, land, rng) for _ in range(800)) / 800      # noqa: E731
        self.assertGreater(rate(3), 0.9)
        self.assertTrue(0.5 < rate(9) < 0.8)
        self.assertEqual(rate(20), 0)

    def test_games_have_every_ending_in_both_engines(self):
        for engine, games in (("2d", 14), ("abstract", 30)):
            punts, inside = [], 0
            for seed in range(games):
                r = simulate_game(roster.load_team("Bears").fresh(), roster.load_team("Chiefs").fresh(), seed=seed, engine=engine, keep_traces=False)
                punts += [e for e in r.events if e.type == "punt"]
                inside += sum(line.get("punt_in20", 0) for line in r.stats.values())
            seen = {e.result for e in punts}
            self.assertTrue({"downed", "touchback", "fair_catch", "return"} <= seen, (engine, seen))
            self.assertTrue(0.2 < inside / len(punts) < 0.6, (engine, inside / len(punts)))
            self.assertLess(sum(e.result == "touchback" for e in punts) / len(punts), 0.16, engine)

    def test_scenes_end_where_the_ball_is(self):
        a, b = roster.load_team("Bears").fresh(), roster.load_team("Chiefs").fresh()
        for how, spot, y in (("downed", 3, None), ("touchback", 20, None), ("out_of_bounds", 6, -1.5)):
            for seed in range(6):
                t = SC.dead_punt(a, b, b.best("P"), 55.0, 49.0, how, spot, (seed,), land_y=y, let=how != "out_of_bounds")
                marks = {m["type"]: m for m in t["marks"]}
                x, w = t["ball"][-1][0] / t["scale"], t["ball"][-1][1] / t["scale"]
                self.assertIn("bounce", marks)
                self.assertIn(how, marks)
                if how == "downed":
                    self.assertAlmostEqual(x, spot, delta=0.3)
                    self.assertGreater(min(h[1] for h in marks["bounce"]["hops"]), 0)
                elif how == "touchback":
                    self.assertLess(x, 0)
                else:
                    self.assertLess(w, 0)


if __name__ == "__main__":
    unittest.main()
