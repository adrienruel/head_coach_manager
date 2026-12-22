"""Replay 3D (Game/ui/js/replay3d.js) : données dont il a besoin dans chaque action, fichiers servis en local (jeu hors ligne)."""
import gzip
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import roster, view2d  # noqa: E402
from FootballEngine.game import simulate_game  # noqa: E402


class Payload(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = simulate_game(roster.load_team("Bears"), roster.load_team("Chiefs"), seed=1, engine="2d", keep_traces=True)
        cls.plays = [view2d.play_view(e) for e in r.events if e.trace]

    def test_every_player_has_an_id_and_the_marks_point_to_them(self):
        for p in self.plays:
            ids = {x["i"] for x in p["trace"]["players"]}
            self.assertNotIn(None, ids)
            for m in p["trace"]["marks"]:
                if m.get("player") is not None:
                    self.assertIn(m["player"], ids, (p["text"], m))

    def test_the_tackler_is_on_the_field(self):
        named = [p for p in self.plays if p["tk"]]
        self.assertGreater(len(named), 30)
        self.assertGreater(sum(p["tk"] in {x["i"] for x in p["trace"]["players"]} for p in named) / len(named), 0.95)

    def test_a_pass_really_leaves_the_ground(self):
        air = [max(b[2] for b in p["trace"]["ball"]) for p in self.plays if any(m["type"] == "throw" for m in p["trace"]["marks"])]
        self.assertTrue(air and all(z > 10 for z in air))


class Storage(unittest.TestCase):
    def test_a_stored_replay_comes_back_identical_and_much_smaller(self):
        r = simulate_game(roster.load_team("Bears"), roster.load_team("Chiefs"), seed=2, engine="2d", keep_traces=True)
        data = json.loads(json.dumps(view2d.payload(r)))
        raw, packed = json.dumps(data).encode(), json.dumps(view2d.pack(data)).encode()
        self.assertEqual(view2d.unpack(json.loads(packed)), data)
        self.assertEqual(view2d.unpack(json.loads(raw)), data)                    # ancien format
        self.assertLess(len(gzip.compress(packed)), 0.6 * len(gzip.compress(raw)))


class Files(unittest.TestCase):
    def test_the_library_is_local_and_the_module_is_loaded_before_the_match_screen(self):
        self.assertGreater(os.path.getsize("Game/ui/js/vendor/three.min.js"), 100_000)
        page = open("Game/ui/index.html", encoding="utf-8").read()
        order = [page.index(f"js/{f}.js") for f in ("replay_extras", "replay3d_stage", "replay3d", "match", "gameday")]
        self.assertEqual(order, sorted(order))
        for f in ("replay_extras", "replay3d_stage", "replay3d"):
            self.assertNotIn("http", open(f"Game/ui/js/{f}.js", encoding="utf-8").read())


if __name__ == "__main__":
    unittest.main()
