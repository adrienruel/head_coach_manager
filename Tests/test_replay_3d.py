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

    def test_the_ball_carrier_never_jumps(self):
        """Yards après contact et sortie en touche : montrés pas à pas, plus de glissade de plusieurs yards en une image."""
        for p in self.plays:
            if p["type"] not in ("run", "pass", "scramble"):
                continue
            t = p["trace"]
            f, b, step = t["frames"], t["ball"], t["scale"] * t["dt"]
            i = min(range(len(t["players"])), key=lambda i: (f[-1][2 * i] - b[-1][0]) ** 2 + (f[-1][2 * i + 1] - b[-1][1]) ** 2)
            top = max(((r[2 * i] - q[2 * i]) ** 2 + (r[2 * i + 1] - q[2 * i + 1]) ** 2) ** 0.5 / step for q, r in zip(f, f[1:]))
            self.assertLess(top, 25, (p["text"], top))

    def test_every_kick_has_a_kicker_even_without_one_on_the_roster(self):
        """Une équipe sans kicker (Chiefs dans les effectifs fournis) : un remplaçant botte à l'écran, jamais un ballon qui part tout seul."""
        kicks = [p for p in self.plays if p["type"] in ("kickoff", "punt", "field_goal", "extra_point")]
        self.assertGreater(len(kicks), 10)
        for p in kicks:
            marks = [m for m in p["trace"]["marks"] if m["type"] == "kick"]
            self.assertEqual(len(marks), 1, p["text"])
            self.assertIn(marks[0]["player"], {x["i"] for x in p["trace"]["players"]}, p["text"])
            self.assertTrue(all(len(f) == 2 * len(p["trace"]["players"]) for f in p["trace"]["frames"]), p["text"])

    def test_the_figure_of_a_player_wears_his_number_and_his_colors(self):
        kits = view2d.with_numbers(view2d.kit_colors("Bears", "Chiefs"))
        pid, number = next(iter(kits["Bears"]["num"].items()))
        fig = view2d.figure("Bears", pid, "QB")
        self.assertEqual((fig["number"], fig["kit"]["fill"], fig["group"]), (number, kits["Bears"]["fill"], "Q"))
        self.assertIsNotNone(view2d.figure("Bears", "NOT_ON_THE_SHEET", "WR")["number"])
        self.assertIsNone(view2d.figure("No such team", pid, "QB"))

    def test_a_pass_really_leaves_the_ground(self):
        air = [max(b[2] for b in p["trace"]["ball"]) for p in self.plays if any(m["type"] == "throw" for m in p["trace"]["marks"])]
        self.assertTrue(air and all(z > 10 for z in air))


class InterceptionReturns(unittest.TestCase):
    def test_the_return_is_shown_up_to_the_spot_where_the_next_play_starts(self):
        seen = off = 0
        for seed in range(8):
            r = simulate_game(roster.load_team("Bears"), roster.load_team("Chiefs"), seed=seed, engine="2d", keep_traces=True)
            for a, b in zip(r.events, r.events[1:]):
                if a.result != "interception" or a.touchdown or b.situation.quarter != a.situation.quarter or b.situation.yard_line == 20:
                    continue
                t = a.trace
                m = next(x for x in t["marks"] if x["type"] == "interception")
                i = [p["id"] for p in t["players"]].index(m["player"])
                off += abs(100 - t["frames"][-1][2 * i] / t["scale"] - b.situation.yard_line) > 1.1
                seen += 1
        self.assertLessEqual(off, 1)                                            # mesuré : 1 retour sur 43 finit à 4 yards de l'endroit montré
        self.assertGreater(seen, 3)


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
        order = [page.index(f"js/{f}.js") for f in ("replay_extras", "replay3d_stage", "replay3d", "match", "commentary", "gameday")]
        self.assertEqual(order, sorted(order))
        for f in ("replay_extras", "replay3d_stage", "replay3d", "commentary"):
            self.assertNotIn("http", open(f"Game/ui/js/{f}.js", encoding="utf-8").read())


if __name__ == "__main__":
    unittest.main()
