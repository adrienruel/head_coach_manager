"""Calendrier NFL (Games/generate_schedule.py) : 17 matchs et un repos par équipe sur 18 semaines."""
import os
import random
import sys
import unittest

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from Games import generate_schedule as gs  # noqa: E402


class Schedule(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.teams = pd.read_csv(os.path.join(ROOT, "Teams", "team_info.csv"), sep=";")

    def games(self, year):
        games = gs.build_matchups(self.teams, year)
        weeks = gs.assign_weeks(games, self.teams, random.Random(year))
        return pd.DataFrame([(weeks[i], h, a, k) for i, (h, a, k) in enumerate(games)], columns=["Week", "Home", "Away", "Type"])

    def test_every_team_plays_17_games_with_one_bye(self):
        for year in (2028, 2029, 2030):
            s = self.games(year)
            self.assertEqual(len(s), 272)
            played = pd.concat([s[["Week", "Home"]].rename(columns={"Home": "T"}), s[["Week", "Away"]].rename(columns={"Away": "T"})])
            per = played.groupby("T")["Week"].agg(["count", "nunique"])
            self.assertTrue((per["count"] == 17).all() and (per["nunique"] == 17).all())      # jamais deux matchs la même semaine
            self.assertEqual(set(played["Week"]), set(range(1, 19)))
            home = s["Home"].value_counts()
            self.assertTrue(home.between(8, 9).all())

    def test_composition_of_the_17_games(self):
        s = self.games(2028)
        for team in self.teams["Team"]:
            mine = s[(s["Home"] == team) | (s["Away"] == team)]["Type"].value_counts().to_dict()
            self.assertEqual(mine, {"Division": 6, "Intra Conference": 4, "Extra Conference": 5, "Same Rank": 2})

    def test_last_week_is_division_only(self):
        s = self.games(2029)
        self.assertTrue((s[s["Week"] == 18]["Type"] == "Division").all())
        self.assertEqual(len(s[s["Week"] == 18]), 16)


if __name__ == "__main__":
    unittest.main()
