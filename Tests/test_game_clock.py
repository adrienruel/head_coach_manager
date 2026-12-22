"""Horloge réelle (FootballEngine/gameclock.py) : play clock, horloge de jeu qui tourne ou non, temps mort, retard de jeu, volume d'actions inchangé."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import gameclock as GC, roster  # noqa: E402
from FootballEngine.ai import OffCall  # noqa: E402
from FootballEngine.game import Game, simulate_game  # noqa: E402

PAIRS = (("Bears", "Chiefs"), ("Patriots", "Bills"), ("Eagles", "Cowboys"), ("Packers", "Lions"))


class Coach:
    """Utilisateur : snappe toujours après `wait` secondes ; une fois sur `delay` appels il laisse tomber la play clock."""

    def __init__(self, wait=20.0, delay=0):
        self.wait, self.delay, self.calls = wait, delay, 0

    def offense_call(self, s, game):
        self.calls += 1
        return OffCall("11", "delay", "delay", None, None) if self.delay and self.calls % self.delay == 0 else None

    def snap_elapsed(self):
        return self.wait


def game(i, coach=None):
    a, b = PAIRS[i % len(PAIRS)]
    return Game(roster.load_team(a), roster.load_team(b), seed=i, controllers={a: coach} if coach else None, engine="2d", keep_traces=True, real_clock=True)


def scrimmage(r):
    return [e for e in r.events if e.type in ("run", "pass", "sack")]


class RealClock(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.games = [game(i).play() for i in range(12)]

    def test_the_clock_only_goes_down_and_every_event_carries_it(self):
        for r in self.games:
            prev = None
            for e in r.events:
                t = e.timing
                self.assertTrue(900 >= t["b"] >= t["snap"] >= t["end"] >= 0, (e.type, t))
                self.assertLessEqual(t["used"], t["pc"])
                if prev and prev.situation.quarter == e.situation.quarter:
                    self.assertLessEqual(t["b"], prev.timing["end"], (prev.type, e.type))
                prev = e

    def test_the_play_clock_is_forty_or_twenty_five(self):
        pcs = {e.timing["pc"] for r in self.games for e in scrimmage(r)}
        self.assertEqual(pcs, {GC.PLAY_CLOCK, GC.ADMIN_CLOCK})
        for r in self.games:
            for a, b in zip(r.events, r.events[1:]):
                if b.type in ("run", "pass", "sack") and a.type in ("kickoff", "punt", "timeout", "penalty") or (a.turnover and b.type in ("run", "pass")):
                    self.assertEqual(b.timing["pc"], GC.ADMIN_CLOCK, (a.type, b.type))

    def test_the_game_clock_is_stopped_after_an_incomplete_pass(self):
        n = 0
        for r in self.games:
            for a, b in zip(r.events, r.events[1:]):
                if a.type == "pass" and a.result == "incomplete" and b.type in ("run", "pass", "sack") and a.situation.quarter == b.situation.quarter:
                    self.assertEqual((b.timing["run"], b.timing["snap"]), (False, a.timing["end"]))
                    n += 1
        self.assertGreater(n, 40)

    def test_the_clock_stops_at_two_minutes(self):
        for r in self.games:
            for e in r.events:
                if e.timing["warn"]:
                    self.assertEqual(e.timing["snap"], 120)

    def test_the_number_of_plays_stays_the_one_of_the_normal_engine(self):
        normal = [simulate_game(roster.load_team(PAIRS[i % 4][0]), roster.load_team(PAIRS[i % 4][1]), seed=i, engine="2d") for i in range(12)]
        a, b = sum(len(scrimmage(r)) for r in self.games) / 12, sum(len(scrimmage(r)) for r in normal) / 12
        self.assertLess(abs(a - b), 14, (a, b))


class Coached(unittest.TestCase):
    def test_a_slow_offense_burns_more_clock(self):
        mine = lambda c, i: [e for e in scrimmage(game(i, c).play()) if e.situation.offense == PAIRS[i][0]]        # noqa: E731
        slow = sum(len(scrimmage(game(i, Coach(39.0)).play())) for i in range(4))
        fast = sum(len(scrimmage(game(i, Coach(10.0)).play())) for i in range(4))
        self.assertGreater(fast, slow + 20)
        self.assertTrue(all(e.timing["used"] <= 39.0 for e in mine(Coach(39.0), 0)))

    def test_delay_of_game_costs_five_yards_and_keeps_the_down(self):
        r = game(1, Coach(20.0, delay=9)).play()
        flags = [(e, r.events[i + 1]) for i, e in enumerate(r.events[:-1]) if "delay_of_game" in e.flags]
        self.assertTrue(flags)
        for e, nxt in flags:
            self.assertEqual(e.timing["used"], e.timing["pc"])
            if nxt.type in ("run", "pass", "sack") and e.situation.yard_line > 10:
                self.assertEqual((nxt.situation.down, nxt.situation.yard_line), (e.situation.down, e.situation.yard_line - 5))

    def test_a_timeout_stops_the_clock(self):
        g = game(2)
        g.clock, g.pre = 300, {"pc": 40, "run": True, "owed": 30.0, "snap_in": None, "hold": 0.0}
        g._real_timeout(g.offense, 6.0)
        self.assertEqual((g.clock, g.pre["run"], g.pre["pc"], g.timeouts[g.offense]), (294, False, 25, 2))


if __name__ == "__main__":
    unittest.main()
