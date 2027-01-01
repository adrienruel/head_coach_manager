"""La conduite pèse dans les calculs des GM mais jamais dans la note affichée."""
import unittest
from unittest import mock

from Game import conduct, trade_api
from Game.core import load_save


class ConductStaysOutOfTheGrade(unittest.TestCase):
    def test_the_trade_screen_shows_the_grade_without_the_penalty(self):
        save = load_save()
        other = next(t for t in trade_api.TradeContext(save).teams if t != save["team"])

        def screen(penalty):
            with mock.patch.object(conduct.CharacterView, "penalty", lambda self, team, pid: penalty):
                view = trade_api.trade_overview(save, other)
                grades = {p["player_id"]: p["grade"] for p in view["theirs"]}
                return grades, sum(p["their_value"] for p in view["theirs"])

        (clean, value), (flagged, flagged_value) = screen(0.0), screen(15.0)
        self.assertEqual(flagged, clean)
        self.assertNotEqual(flagged_value, value)          # le GM, lui, en tient compte


if __name__ == "__main__":
    unittest.main()
