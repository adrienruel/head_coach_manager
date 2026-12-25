"""
Semaine de playoffs et messages d'erreur : la conférence de presse et la feuille d'appels marchent quand `game["week"]` est le nom d'une ronde,
et un refus prévu par le jeu s'affiche sans jargon.
    python -m unittest Tests.test_playoff_week -v
"""
import unittest
from unittest import mock

from Game import core, day_calendar, news_series, saturday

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
