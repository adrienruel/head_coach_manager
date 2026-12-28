"""Feuille de match : score par quart, résumé des points, statistiques d'équipe et de joueurs, tableau des scores, entrées sûres."""
import json
import os
import shutil
import sys
import tempfile
import unittest

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Game import boxscore as B  # noqa: E402


def ev(t, quarter, offense, defense, down=1, yard=25, **kw):
    base = {"play_id": 0, "type": t, "situation": {"quarter": quarter, "clock": 600, "down": down, "distance": 10, "yard_line": yard, "offense": offense, "defense": defense, "score": {}},
            "result": "", "yards": 0, "first_down": False, "touchdown": False, "turnover": False, "points": 0, "seconds": 30, "flags": [], "players": {}, "score_after": {}}
    base.update(kw)
    return base


EVENTS = [
    ev("run", 1, "H", "A", yards=7, first_down=True, result="rush"),
    ev("pass", 1, "H", "A", down=2, yards=30, result="complete", first_down=True, touchdown=True, points=6, score_after={"H": 6, "A": 0},
       players={"qb": {"id": "q", "name": "KENDRICK  Marlon", "position": "QB"}, "target": {"id": "w", "name": "ROBERTS  Hunter", "position": "WR"}}),
    ev("extra_point", 1, "H", "A", points=1, result="good", score_after={"H": 7, "A": 0}),
    ev("field_goal", 2, "A", "H", yards=41, points=3, result="good", score_after={"H": 7, "A": 3}, players={"kicker": {"id": "k", "name": "DAMICO  Spencer", "position": "K"}}),
    ev("pass", 4, "A", "H", down=3, yards=0, result="incomplete"),
    ev("sack", 4, "A", "H", down=3, yards=-7),
    ev("pass", 4, "A", "H", down=4, yards=12, result="complete", first_down=True, touchdown=True, points=6, score_after={"H": 7, "A": 9},
       players={"qb": {"id": "q2", "name": "SMITH  John", "position": "QB"}, "target": {"id": "w2", "name": "JONES  Tom", "position": "WR"}}),
]
STATS = pd.DataFrame([{"game_id": 1, "player_id": "q", "team": "H", "name": "KENDRICK  Marlon", "position": "QB", "pass_att": 20, "pass_cmp": 14, "pass_yds": 190, "pass_td": 2, "int_thrown": 1,
                       "rush_att": 0, "rush_yds": 0, "rush_td": 0, "targets": 0, "rec": 0, "rec_yds": 0, "rec_td": 0, "tackles": 0, "tfl": 0, "sacks": 0, "ints": 0, "fga": 0, "fgm": 0,
                       "punts": 0, "punt_yds": 0, "kr_att": 0, "kr_yds": 0, "kr_td": 0, "pr_att": 0, "pr_yds": 0, "pr_td": 0},
                      {"game_id": 1, "player_id": "d", "team": "A", "name": "DELTA  Max", "position": "LB", "pass_att": 0, "pass_cmp": 0, "pass_yds": 0, "pass_td": 0, "int_thrown": 0,
                       "rush_att": 0, "rush_yds": 0, "rush_td": 0, "targets": 0, "rec": 0, "rec_yds": 0, "rec_td": 0, "tackles": 9, "tfl": 2, "sacks": 1, "ints": 0, "fga": 0, "fgm": 0,
                       "punts": 0, "punt_yds": 0, "kr_att": 0, "kr_yds": 0, "kr_td": 0, "pr_att": 0, "pr_yds": 0, "pr_td": 0}])


class Pieces(unittest.TestCase):
    def test_line_score_by_quarter(self):
        q = B.line_score(EVENTS, "H", "A")
        self.assertEqual(q["H"], [7, 0, 0, 0, 0])
        self.assertEqual(q["A"], [0, 3, 0, 6, 0])

    def test_scoring_summary_is_short_and_folds_the_extra_point(self):
        s = B.scoring_summary(EVENTS, "H", "A")
        self.assertEqual([x["team"] for x in s], ["H", "A", "A"])
        self.assertEqual(s[0]["text"], "H. Roberts 30-yd pass from M. Kendrick (kick good)")
        self.assertIn("41-yd field goal", s[1]["text"])
        self.assertEqual((s[0]["home"], s[0]["away"]), (7, 0))
        self.assertEqual((s[0]["pre"]["home"], s[0]["pre"]["text"]), (6, "H. Roberts 30-yd pass from M. Kendrick"))        # avant le point après touchdown

    def test_a_live_game_carries_its_scoring_summary(self):
        from FootballEngine import roster
        from FootballEngine.game import Game
        roster.load_team("Patriots")
        g = Game(roster.load_team("Bears"), roster.load_team("Packers"), seed=5)
        g.play()
        rows = B.scoring_summary([e.to_dict() for e in g.events if e.points], "Bears", "Packers")
        self.assertEqual((rows[-1]["home"], rows[-1]["away"]), (g.score["Bears"], g.score["Packers"]))
        self.assertEqual([r["id"] for r in rows], sorted(r["id"] for r in rows))

    def test_team_stats_in_nfl_format(self):
        a = B.team_stats(EVENTS, "A", "H")
        self.assertEqual(a["third_down"], "0/2")
        self.assertEqual(a["fourth_down"], "1/1")
        self.assertEqual(a["sacks"], "1-7")
        self.assertEqual(a["total_yards"], 5)                       # 12 passing - 7 sack
        self.assertEqual(a["time_of_possession"], "1:30")
        h = B.team_stats(EVENTS, "H", "A")
        self.assertEqual(h["first_downs"], 2)
        self.assertEqual(h["rushing"], "1 att, 7 yds")

    def test_names_are_shortened_nfl_style(self):
        self.assertEqual(B.short_name("KENDRICK  Marlon"), "M. Kendrick")
        self.assertEqual(B.short_name("DE LA CRUZ  Juan"), "J. De La Cruz")

    def test_player_tables(self):
        t = B.player_tables(STATS, "H")
        self.assertEqual(t["passing"][0]["cmp_att"], "14/20")
        self.assertGreater(t["passing"][0]["rating"], 0)
        self.assertEqual(B.player_tables(STATS, "A")["defense"][0]["sck"], 1)


class Files(unittest.TestCase):
    def setUp(self):
        self.old, self.tmp = os.getcwd(), tempfile.mkdtemp()
        os.chdir(self.tmp)
        os.makedirs("Games/2030/GameLogs")
        json.dump(EVENTS, open("Games/2030/GameLogs/1_events.json", "w"))
        STATS.to_csv("Games/2030/GameLogs/1_player_stats.csv", index=False)
        pd.DataFrame([{"Week": 1, "GameId": 1, "Home": "H", "Away": "A"}, {"Week": 1, "GameId": 2, "Home": "X", "Away": "Y"}]).to_csv("Games/2030/schedule.csv", index=False)
        pd.DataFrame([{"Home": "H", "Away": "A", "Home_Score": 7, "Away_Score": 9}, {"Home": "X", "Away": "Y", "Home_Score": 20, "Away_Score": 10}]).to_csv("Games/2030/season_results.csv", index=False)

    def tearDown(self):
        os.chdir(self.old)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_build_full_box_score(self):
        b = B.build(2030, 1)
        self.assertEqual((b["home"], b["away"], b["final"]), ("H", "A", {"H": 7, "A": 9}))
        self.assertIn("passing", b["players"]["H"])
        self.assertEqual(len(b["team_rows"]), len(B.STAT_ROWS))

    def test_unknown_game_and_forged_paths_return_nothing(self):
        self.assertIsNone(B.build(2030, 99))
        self.assertIsNone(B.build("../..", "1"))
        self.assertIsNone(B.build(2030, "1/../../x"))

    def test_scoreboard_marks_your_game_and_available_boxes(self):
        s = B.scoreboard({"year": 2030, "team": "A"}, None)
        self.assertEqual(s["week"], 1)
        self.assertTrue(s["games"][0]["mine"] and s["games"][0]["has_box"])
        self.assertFalse(s["games"][1]["has_box"])


if __name__ == "__main__":
    unittest.main()
