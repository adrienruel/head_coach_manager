"""Séries de moments forts (mi-saison, vestiaire, bilan, trophées, Hall of Fame) : faits, gabarits sans IA, déclencheurs de fin de saison."""
import os
import shutil
import sys
import tempfile
import unittest

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Game import news, news_events as E, news_series as NS  # noqa: E402


class Registered(unittest.TestCase):
    def test_every_new_series_is_complete(self):
        for kind in ("midseason", "locker_room", "season_wrap", "awards_night", "hof_class"):
            spec = NS.SERIES[kind]
            for key in ("label", "facts", "prompt", "template", "min_words"):
                self.assertIn(key, spec, kind)
            self.assertIn(kind, NS.PERSONAS)
            self.assertGreater(len(NS.persona(kind, 0)["style"]), 10)

    def test_briefs_are_long_and_forbid_invention(self):
        for brief in (E.MIDSEASON_BRIEF, E.LOCKER_BRIEF, E.WRAP_BRIEF, E.AWARDS_BRIEF, E.HOF_BRIEF):
            self.assertGreater(len(brief.split()), 80)
        self.assertIn("invent", E.LOCKER_BRIEF)


class Templates(unittest.TestCase):
    def test_awards_template_names_every_winner(self):
        facts = {"year": 2030, "winners": [{"award": "MVP", "name": "Joe Alpha", "position": "QB", "team": "Bears", "season_line": "4000 passing yards"},
                                           {"award": "Rookie of the Year", "name": "Sam Bravo", "position": "RB", "team": "Lions", "season_line": None}],
                 "your_all_pros": [{"name": "Ted Charlie", "position": "WR"}]}
        title, body = E.awards_template(facts, None)
        for name in ("Joe Alpha", "Sam Bravo", "Ted Charlie", "4000 passing yards"):
            self.assertIn(name, body)

    def test_hof_template_lists_class_and_next_in_line(self):
        facts = {"year": 2035, "inductees": [{"name": "Joe Alpha", "position": "QB", "résumé": "4x All-Pro, 2 Super Bowl rings, 15 seasons", "first_ballot": True}],
                 "waiting_for_next_year": [{"name": "Max Delta", "position": "LB"}]}
        title, body = E.hof_template(facts, None)
        self.assertIn("first ballot", body)
        self.assertIn("Max Delta", body)

    def test_midseason_and_locker_templates(self):
        facts = {"week": 9, "year": 2030, "best_teams": [{"team": "A", "record": "8-1"}, {"team": "B", "record": "7-2"}, {"team": "C", "record": "7-2"}],
                 "your_team": {"team": "Bears", "record": "5-4", "point_diff": 12}, "surprises": [{"team": "D", "record": "6-3", "wins_last_season": 2}]}
        self.assertIn("surprise", E.midseason_template(facts, None)[1])
        lf = {"team": "Bears", "record": "3-6", "team_mood": "sour", "unhappy_starters": [{"name": "Joe Alpha", "position": "QB"}], "incidents": []}
        self.assertIn("sour", E.locker_template(lf, None)[1])


class SeasonWrap(unittest.TestCase):
    def test_champion_road_and_your_exit(self):
        old = os.getcwd()
        tmp = tempfile.mkdtemp()
        try:
            os.chdir(tmp)
            os.makedirs("Games/2030")
            cols = ["Home", "Away", "Home_Score", "Away_Score"]
            pd.DataFrame([["A", "B", 30, 10], ["C", "D", 20, 24]], columns=cols).to_csv("Games/2030/wildcard_round_results.csv", index=False)
            pd.DataFrame([["A", "D", 31, 17]], columns=cols).to_csv("Games/2030/super_bowl_result.csv", index=False)
            pd.DataFrame({"Team": list("ABCD"), "Wins": [13, 9, 8, 10], "Losses": [4, 8, 9, 7], "Ties": 0}).to_csv("Games/2030/season_standings.csv", index=False)
            f = E.wrap_facts({"team": "D", "year": 2030})
            self.assertEqual(f["champion"], "A")
            self.assertEqual(f["super_bowl_score"], "31-17")
            self.assertEqual(f["your_team"]["playoff_road"][-1]["result"], "L")
            self.assertIn("lost the Super Bowl", E.wrap_template(f, None)[1])
            self.assertFalse(E.wrap_facts({"team": "Z", "year": 2031}))
        finally:
            os.chdir(old)
            shutil.rmtree(tmp, ignore_errors=True)


class Triggers(unittest.TestCase):
    def test_season_end_queues_awards_and_only_queues_hof_with_a_class(self):
        calls = []
        orig = news.enqueue
        news.enqueue = lambda save, kind, key, ctx=None, week=None: calls.append(kind) or True
        try:
            news.on_season_end({"team": "A", "year": 2030}, {"MVP": {}}, [])
            self.assertEqual(calls, ["season_wrap", "awards_night"])
            calls.clear()
            news.on_season_end({"team": "A", "year": 2030}, {"MVP": {}}, [{"name": "X"}])
            self.assertEqual(calls[-1], "hof_class")
        finally:
            news.enqueue = orig

    def test_midseason_and_locker_room_weeks(self):
        calls = []
        orig = news.enqueue
        news.enqueue = lambda save, kind, key, ctx=None, week=None: calls.append((kind, week)) or True
        try:
            for w in (5, 9, 11, 16):
                news.on_week({"team": "A", "phase": "season", "year": 2030}, w)
            kinds = {k for k, _ in calls}
            self.assertTrue({"midseason", "locker_room"} <= kinds)
            self.assertEqual([w for k, w in calls if k == "midseason"], [9])
        finally:
            news.enqueue = orig


if __name__ == "__main__":
    unittest.main()
