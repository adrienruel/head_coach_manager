"""Contexte des articles de saison : acteurs du match, angles détectés par le code, consignes longues du bilan hebdomadaire."""
import os
import shutil
import sys
import tempfile
import unittest

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Game import news, news_context as NC, news_series as NS  # noqa: E402

COLS = ["game_id", "player_id", "team", "name", "position", "pass_att", "pass_cmp", "pass_yds", "pass_td", "int_thrown", "rush_att", "rush_yds", "rush_td", "rec", "rec_yds",
        "rec_td", "sacks", "ints", "tackles", "tfl"]


class Performers(unittest.TestCase):
    def test_lines_are_readable_and_cover_both_teams(self):
        old = os.getcwd()
        tmp = tempfile.mkdtemp()
        try:
            os.chdir(tmp)
            os.makedirs("Games/2030/GameLogs")
            rows = [[1, "a", "Bears", "ALPHA  Joe", "QB", 30, 20, 280, 2, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
                    [1, "b", "Bears", "BRAVO  Sam", "RB", 0, 0, 0, 0, 0, 18, 95, 1, 2, 10, 0, 0, 0, 0, 0],
                    [1, "d", "Lions", "DELTA  Max", "LB", 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 2, 1, 9, 2]]
            pd.DataFrame(rows, columns=COLS).to_csv("Games/2030/GameLogs/1_player_stats.csv", index=False)
            out = NC.performers(2030, 1, "Bears", "Lions")
            self.assertEqual(out["Bears"][0]["line"], "20/30, 280 yds, 2 TD, 1 INT")
            self.assertIn("2 sacks", out["Lions"][0]["line"])
            self.assertEqual(NC.performers(2030, 99, "Bears", "Lions"), {})
        finally:
            os.chdir(old)
            shutil.rmtree(tmp, ignore_errors=True)


class Angles(unittest.TestCase):
    review = {"for": 31, "against": 10, "opponent": "Lions", "result": "W",
              "detail": {"teams": {"Bears": {"turnovers": 0, "sacks_taken": 1, "rush_yards": 160}, "Lions": {"turnovers": 3, "sacks_taken": 2, "rush_yards": 50}}}}

    def test_detected_angles_are_facts(self):
        recent = [{"result": "L", "opponent": "Jets"}, {"result": "W", "opponent": "Lions"}]
        out = {a["angle"] for a in NC.angles(self.review, recent, 0, [{"name": "Smith", "position": "QB", "weeks": 3}],
                                             {"Bears": (5, 3, 0), "Lions": (7, 1, 0)}, "Bears", {"team": "Packers", "record": "4-4"})}
        self.assertTrue({"bounce_back", "blowout", "turnovers_won", "ground_game", "statement_win", "injury", "next_test"} <= out)

    def test_quiet_game_has_no_invented_angle(self):
        rv = {"for": 20, "against": 14, "opponent": "Lions", "result": "W", "detail": None}
        self.assertEqual(NC.angles(rv, [{"result": "W", "opponent": "A"}, {"result": "W", "opponent": "B"}], 2, [], {"Bears": (3, 3, 0), "Lions": (3, 3, 0)}, "Bears", None), [])


class Prompts(unittest.TestCase):
    def test_recap_brief_is_long_and_asks_for_continuity(self):
        p = NS.week_recap_prompt({"week": 5, "team": "Bears", "_cite": []}, None)
        self.assertGreater(len(p.split()), 200)
        for word in ("earlier_coverage", "angles", "standouts", "word for word"):
            self.assertIn(word, p)

    def test_system_prompt_asks_for_craft_but_not_for_short_pieces(self):
        persona = NS.JOURNALISTS[0]
        self.assertIn("CRAFT", news.system_prompt(persona))
        self.assertNotIn("CRAFT", news.system_prompt(persona, short=True))

    def test_template_uses_the_strongest_angles(self):
        facts = {"team": "Bears", "opponent": "Lions", "week": 5, "points_for": 31, "points_against": 10, "result": "win", "record": "4-1", "league_rank": 2, "streak": None,
                 "injured_starters": [], "angles": [{"angle": "blowout", "why": "decided by 21 points"}], "standouts": {"Bears": [{"name": "Joe Alpha", "line": "20/30, 280 yds"}]}}
        title, body = NS.week_recap_template(facts, NS.JOURNALISTS[0])
        self.assertIn("Decided by 21 points", body)
        self.assertIn("Joe Alpha", body)


if __name__ == "__main__":
    unittest.main()
