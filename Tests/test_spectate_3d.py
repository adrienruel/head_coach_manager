"""Mode GM : le match se regarde en 3D (Game day) sans le diriger ; le staff IA appelle les jeux des deux équipes."""
import glob
import os
import time
import unittest

from Game.live_match import LiveMatch

TEAM = "Patriots"


class Spectate3D(unittest.TestCase):
    def setUp(self):
        self.m = LiveMatch({"team": TEAM, "year": 2026, "week": 1, "mode": "gm", "live_engine": "2d"},
                           {"home": TEAM, "away": "Jets", "week": 1, "game_id": f"SP{time.time_ns()}"}, real=True)
        self.wait()

    def tearDown(self):
        self.m.decide({"action": "auto_rest"})
        self.m.thread.join(timeout=60)
        for f in glob.glob(f"Games/2026/GameLogs/{self.m.game_id}*"):
            os.remove(f)

    def wait(self):
        with self.m.cond:
            self.m.cond.wait_for(lambda: self.m.pending or self.m.finished, timeout=60)

    def test_you_only_watch_in_3d(self):
        self.assertTrue(self.m.spectate and self.m.real)
        state = self.m.state()
        self.assertTrue(state["spectate"] and state["real"])
        seen = set()
        for _ in range(400):
            if self.m.finished:
                break
            seen.add(self.m.pending["kind"])
            self.m.decide({"action": "next"})
        self.assertEqual(seen, {"watch"})                       # jamais une décision d'appel demandée
        self.assertGreater(len(self.m.game.events), 40)         # des actions ont bien été jouées

    def test_you_cannot_call_a_play(self):
        with self.assertRaises(Exception):
            self.m.decide({"action": "call", "call": {"personnel": "11", "kind": "run", "play": "inside_center"}})

    def test_skip_to_end_finishes_the_game(self):
        self.m.decide({"action": "skip_to", "to": "end"})
        self.m.thread.join(timeout=120)
        self.assertTrue(self.m.finished)


if __name__ == "__main__":
    unittest.main()
