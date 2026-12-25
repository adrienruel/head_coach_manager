"""
Semaine de playoffs et messages d'erreur : la conférence de presse et la feuille d'appels marchent quand `game["week"]` est le nom d'une ronde,
et un refus prévu par le jeu s'affiche sans jargon.
    python -m unittest Tests.test_playoff_week -v
"""
import os
import tempfile
import unittest
from unittest import mock

import pandas as pd

import Games.play_season as ps
import Rosters.rosters_functions as rf
from Game import core, day_calendar, gameweek, news_series, saturday

SAVE = {"year": 2030, "team": "Bears", "team_index": 3}


class PlayoffWeek(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(day_calendar, "regular_weeks", lambda save: 18)
        p.start()
        self.addCleanup(p.stop)

    def test_each_round_has_the_week_where_its_results_are_counted(self):
        got = [day_calendar.week_number(SAVE, {"week": w}) for w in (7, "7", "Wild card", "Divisional", "Conference Finals", "Super Bowl")]
        self.assertEqual(got, [7, 7, 19, 20, 21, 23])

    def test_texts_name_the_round(self):
        self.assertEqual(day_calendar.week_text(SAVE, 7), "week 7")
        self.assertEqual(day_calendar.week_text(SAVE, 20), "the divisional round")

    def test_the_press_conference_can_draw_its_questions_in_the_playoffs(self):
        a, b = (saturday._rng(SAVE, {"week": w}).random() for w in ("Divisional", "Super Bowl"))
        self.assertNotEqual(a, b)

    def test_a_quote_before_a_playoff_game_reaches_the_news(self):
        text = news_series.press_template({"when": "the Super Bowl", "week": 23, "question": "Ready?", "team": "Bears", "quote": "Yes."}, None)[1]
        self.assertIn("Press conference, the Super Bowl", text)


class PlayoffBye(unittest.TestCase):
    """La tête de série n° 1 ne joue pas le wild card : « Next » joue ce tour seul, puis son match (et non tous les playoffs d'un coup)."""

    def bye(self, team, round_label="Wild card"):
        seeds = [pd.DataFrame({"Team": ["Bears", "Lions"]}), pd.DataFrame({"Team": ["Bills"]})]
        with mock.patch.object(gameweek, "next_playoff_game", lambda save: {"round": round_label, "none": True}), mock.patch.object(ps, "_seeds", lambda year: seeds):
            return gameweek.playoff_bye({**SAVE, "team": team})

    def test_only_a_qualified_team_before_the_first_round_has_a_bye(self):
        self.assertTrue(self.bye("Bears"))
        self.assertFalse(self.bye("Jets"))                       # pas qualifiée
        self.assertFalse(self.bye("Lions", "Divisional"))        # éliminée au premier tour


class StaleRoster(unittest.TestCase):
    def test_the_roster_file_is_rebuilt_only_when_the_rosters_moved(self):
        cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as d, mock.patch.object(rf, "create_full_table") as build:
            os.chdir(d)
            try:
                os.makedirs("Rosters"), os.makedirs("Players")
                for i, p in enumerate(("Rosters/roster_table.csv", "Players/all_players_ratings.csv", "Rosters/full_roster.csv")):
                    open(p, "w").close()
                    os.utime(p, (1000 + i, 1000 + i))
                rf.refresh_full_table()
                build.assert_not_called()
                os.utime("Rosters/roster_table.csv", (2000, 2000))
                rf.refresh_full_table()
                build.assert_called_once()
            finally:
                os.chdir(cwd)


class ErrorText(unittest.TestCase):
    def text(self, fn):
        try:
            fn()
        except Exception as e:  # noqa: BLE001
            return core.refusal(e), core.error_text(e)

    def test_a_game_rule_is_shown_as_a_plain_sentence(self):
        def rule():
            raise ValueError("Pick a team first.")
        self.assertEqual(self.text(rule), (True, "Pick a team first."))

    def test_a_real_failure_keeps_its_name(self):
        self.assertEqual(self.text(lambda: int("Divisional"))[0], False)
        self.assertTrue(self.text(lambda: {}["year"])[1].startswith("KeyError"))


if __name__ == "__main__":
    unittest.main()
