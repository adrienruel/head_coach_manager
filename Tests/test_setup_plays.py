"""Mettre en place un jeu puis le feinter : la menace de la course dépend de sa réussite, et le counter passe quand la défense a coulé de l'autre côté."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import roster  # noqa: E402
from FootballEngine.events import PlayEvent, Situation  # noqa: E402
from FootballEngine.game import Game  # noqa: E402
from FootballEngine.playbook import RUN_PLAYS  # noqa: E402


def game():
    roster.load_team("Patriots")
    a, b = sorted(roster._LEAGUE["teams"])[:2]
    return Game(roster.load_team(a), roster.load_team(b), seed=3), a, b


def passes(g, off, defn, n):
    for _ in range(n):
        g.tend[defn].record_off(off, "1-long", "pass")


def run(g, off, defn, play, yards):
    g.events.append(PlayEvent(len(g.events) + 1, "run", Situation(1, 900, 1, 10, 50, off, defn, {}), offense_call={"play": play}, yards=yards))
    g.tend[defn].record_off(off, "1-long", "run")


class RunThreat(unittest.TestCase):
    def test_runs_that_gain_make_the_fake_bite_more(self):
        n, a0, b0 = game()
        passes(n, a0, b0, 8)
        for _ in range(8):
            run(n, a0, b0, "inside_left", 4)
        base = n._run_threat(a0, b0)
        g, a, b = game()
        passes(g, a, b, 8)
        for _ in range(8):
            run(g, a, b, "inside_left", 8)
        good = g._run_threat(a, b)
        h, a2, b2 = game()
        passes(h, a2, b2, 8)
        for _ in range(8):
            run(h, a2, b2, "inside_left", 0)
        bad = h._run_threat(a2, b2)
        self.assertGreater(good, base)          # m�me part de courses (8 sur 16), le mur n'est pas le m�me
        self.assertLess(bad, base)
        self.assertGreater(good - bad, 0.3)

    def test_the_same_number_of_runs_is_not_the_same_threat(self):
        g, a, b = game()
        h, _, _ = game()
        for _ in range(6):
            run(g, a, b, "inside_left", 7)
            run(h, a, b, "inside_left", 1)
        self.assertGreater(g._run_threat(a, b), h._run_threat(a, b) + 0.2)


class CounterFlow(unittest.TestCase):
    def test_counter_pays_after_runs_the_other_way(self):
        g, a, b = game()
        counter = RUN_PLAYS["counter_left"]
        self.assertEqual(g._counter_bait(a, counter), 0.0)
        for _ in range(5):
            run(g, a, b, "inside_right", 4)
        flow = g._counter_bait(a, counter)
        self.assertGreater(flow, 0.7)
        self.assertEqual(g._counter_bait(a, RUN_PLAYS["inside_left"]), 0.0)         # une course normale n'en profite pas

    def test_counter_after_same_side_runs_has_no_decoy(self):
        g, a, b = game()
        for _ in range(5):
            run(g, a, b, "inside_left", 4)
        self.assertEqual(g._counter_bait(a, RUN_PLAYS["counter_left"]), 0.0)

    def test_balanced_runs_give_nothing(self):
        g, a, b = game()
        for p in ("inside_left", "inside_right", "inside_left", "inside_right"):
            run(g, a, b, p, 4)
        self.assertAlmostEqual(g._counter_bait(a, RUN_PLAYS["counter_left"]), 0.0)


if __name__ == "__main__":
    unittest.main()
