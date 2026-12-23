"""
Journal des souvenirs (Game/memories.py) et faits de l'habillage 3D (Game/show.py).
    python -m unittest Tests.test_memories -v
"""
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from Game import hall_of_fame, make_base, memories as M, presets, show  # noqa: E402

A, B = "Bears", "Chiefs"
QB, WR, K, CB = ({"id": i, "name": n, "position": p} for i, n, p in (("Q1", "LANE  Logan", "QB"), ("W1", "FRANK  Willie", "WR"), ("K1", "WILLIS  Andrew", "K"), ("C1", "DORSEY  Juan", "CB")))


def ev(i, kind, q, clock, offense, before, after=None, result="", yards=0, down=1, turnover=False, players=None, play=None, td=False, first=False):
    return {"play_id": i, "type": kind, "situation": {"quarter": q, "clock": clock, "down": down, "distance": 4, "yard_line": 60, "offense": offense, "defense": B if offense == A else A,
                                                      "score": dict(zip((A, B), before))}, "result": result, "yards": yards, "turnover": turnover, "touchdown": td, "first_down": first,
            "points": sum(after or before) - sum(before), "score_after": dict(zip((A, B), after or before)), "players": players or {}, "offense_call": {"play": play}, "flags": []}


class InTemp(unittest.TestCase):
    def setUp(self):
        self.here, self.tmp = os.getcwd(), tempfile.mkdtemp()
        os.chdir(self.tmp)
        os.makedirs("Players")
        self.save = {"year": 2027, "phase": "season", "week": 5, "team": A}
        self.env = mock.patch.dict(os.environ, {"MEMORIES": ""})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        os.chdir(self.here)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def memory(self, key, power, pid="P1", week=5):
        return M._memory(self.save, week, "game", key, power, A, B, f"title {key}", "detail", [M._player({"id": pid, "name": "DOE  John", "position": "WR"}, A, "good")])


class Journal(InTemp):
    def test_an_old_save_starts_with_an_empty_memory(self):
        self.assertEqual(M.load(), [])
        self.assertEqual(M.of_person("P1"), [])

    def test_rarity_threshold_week_limit_and_no_duplicate(self):
        found = [self.memory("a", 49), self.memory("b", 50), self.memory("c", 90), self.memory("d", 70), self.memory("e", 60)]
        self.assertEqual([m["intensity"] for m in M.record(self.save, found, M.WEEK_MAX)], [90, 70, 60])
        M.record(self.save, found[2:3])
        self.assertEqual(len(M.load()), 3)
        self.assertEqual(len(self.save["notices"]), 3)

    def test_a_player_keeps_his_five_strongest(self):
        M.record(self.save, [self.memory(str(i), 50 + i) for i in range(8)])
        self.assertEqual([m["intensity"] for m in M.of_person("P1")], [57, 56, 55, 54, 53])

    def test_can_be_disabled(self):
        self.assertFalse(M.enabled({"memories": False}))
        self.assertEqual(M.on_games({**self.save, "memories": False}, 5, pd.DataFrame(), ["1"]), [])

    def test_saved_with_the_league_and_left_out_of_a_new_one(self):
        for path in (M.PATH, M.WATCH):
            self.assertIn(path, presets.STATE_FILES)
            self.assertIn(path, make_base.STATE_AND_RECORDS)
        M.record(self.save, [self.memory("a", 80)])
        hall_of_fame.reset()
        self.assertEqual(M.load(), [])


class Games(InTemp):
    def play(self, events, a, b, gid="SB"):
        return M.playoff_game(self.save, 23, gid, A, B, {A: a, B: b}, events, {})

    def test_last_second_field_goal(self):
        m = self.play([ev(1, "field_goal", 4, 3, A, (20, 21), (23, 21), "good", 44, 4, players={"kicker": K})], 23, 21)
        self.assertGreaterEqual(m["intensity"], 90)
        self.assertIn("a 44-yard field goal with 0:03 left", m["detail"])
        self.assertEqual([(p["id"], p["side"]) for p in m["people"]], [("K1", "good")])

    def test_interception_ends_it(self):
        m = self.play([ev(1, "pass", 4, 40, B, (24, 20), result="interception", turnover=True, players={"qb": QB, "defender": CB})], 24, 20, "DR_1")
        self.assertEqual({p["id"]: p["side"] for p in m["people"]}, {"C1": "good", "Q1": "bad"})

    def test_an_ordinary_playoff_game_is_forgotten(self):
        early = [ev(1, "pass", 2, 300, A, (0, 0), (7, 0), "complete", 9, players={"qb": QB, "target": WR}, td=True)]
        self.assertIsNone(self.play(early, 7, 0))                                  # serré, mais rien de décisif à la fin
        self.assertIsNone(self.play([ev(1, "field_goal", 4, 3, A, (20, 0), (23, 0), "good", 30)], 23, 0))      # large

    def test_trick_play_needs_fourth_down_a_key_game_and_a_close_finish(self):
        base = dict(kind="run", q=4, clock=200, offense=A, before=(17, 20), yards=6, down=4, players={"carrier": WR}, play="reverse", first=True)
        run = lambda **kw: M.trick_plays(self.save, 15, "9", A, B, {A: 24, B: 20}, [ev(1, **{**base, **kw})], {}, False)      # noqa: E731
        self.assertEqual(len(run()), 1)
        self.assertGreaterEqual(run()[0]["intensity"], M.THRESHOLD)
        for no in (dict(down=3), dict(play="slant"), dict(q=2), dict(before=(0, 20))):
            self.assertEqual(run(**no), [])
        self.assertTrue(M.key_game(self.save, 3, "9", A, B, "Division", False))
        self.assertFalse(M.key_game(self.save, 3, "9", A, B, "Conference", False))
        self.assertFalse(M.key_game({**self.save, "dead_teams": [B]}, 16, "9", A, B, "Conference", False))

    def test_monster_game_must_also_be_the_best_of_the_season(self):
        stats = pd.DataFrame([{"player_id": "W1", "team": A, "name": "FRANK  Willie", "position": "WR", "rec_yds": 260, "rec_td": 2}])
        one = lambda high: M.monster_games(self.save, 5, "9", A, B, {A: 30, B: 20}, stats, high)      # noqa: E731
        self.assertEqual(one({})[0]["headline"], "Willie Frank: 260 receiving yards in one game")
        self.assertEqual(one({"rec_yds": 270}), [])


class Hindsight(InTemp):
    def judge(self, rows, starter=False, allpro=()):
        g = pd.DataFrame([{"player_id": "X", "year": 2027, "team": A, "position": "WR", "grade": 80, "rank": 1, "starter": starter}])
        return M._judge_draft(self.save, rows, g[g["starter"]] if not starter else g, g.set_index("player_id"), set(allpro), {})

    def draft(self, year, pick, rnd, pid="X"):
        return {"kind": "draft", "year": year, "key": pid, "team": A, "data": {"pick": pick, "round": rnd, "name": "DOE  John", "position": "WR", "origin": ""}}

    def test_steal_and_flop(self):
        self.assertEqual(self.judge([self.draft(2026, 190, 6)], True, {"X"})[0]["kind"], "steal")
        self.assertEqual(self.judge([self.draft(2026, 12, 1)], True, {"X"}), [])
        self.assertEqual(self.judge([self.draft(2025, 3, 1)])[0]["kind"], "flop")
        self.assertEqual(self.judge([self.draft(2026, 3, 1)]), [])                   # trop tôt pour juger
        self.assertEqual(self.judge([self.draft(2025, 3, 1)], True), [])


class Broadcast(unittest.TestCase):
    def test_season_line(self):
        r = {k: 0 for k in ("pass_att", "pass_yds", "pass_td", "int_thrown", "rush_att", "rush_yds", "rush_td", "rec", "rec_yds", "rec_td", "tackles", "sacks", "ints", "fga", "fgm", "punts", "punt_yds")}
        self.assertEqual(show.season_line({**r, "position": "WR", "rec": 1, "rec_yds": 1204, "rec_td": 9}), "1 catch, 1,204 yards, 9 TD")
        self.assertEqual(show.season_line({**r, "position": "LB", "tackles": 88, "sacks": 1}), "88 tackles, 1 sack")
        self.assertEqual(show.season_line({**r, "position": "QB"}), "")

    def test_never_blocks_the_game(self):
        self.assertEqual(show.view({}, None), {})


if __name__ == "__main__":
    unittest.main()
