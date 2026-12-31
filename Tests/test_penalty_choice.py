"""Accepter ou refuser une pénalité : l'IA compare les deux suites, votre choix passe avant le sien, dans les deux moteurs."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from FootballEngine import ai, render_text, roster
from FootballEngine.game import simulate_game


class Worth(unittest.TestCase):
    def test_a_better_spot_is_worth_more(self):
        self.assertGreater(ai.down_value(1, 10, 60), ai.down_value(1, 10, 30))
        self.assertGreater(ai.down_value(2, 5, 50), ai.down_value(3, 5, 50))
        self.assertGreater(ai.down_value(3, 2, 50), ai.down_value(3, 12, 50))

    def test_the_defense_declines_after_a_stop_and_accepts_after_a_gain(self):
        stop = ai.penalty_worth({"down": 4, "distance": 8, "yard": 40}) - ai.penalty_worth({"down": 3, "distance": 18, "yard": 30})
        gain = ai.penalty_worth({"down": 1, "distance": 10, "yard": 55}) - ai.penalty_worth({"down": 1, "distance": 20, "yard": 30})
        self.assertLess(stop, 0.0)
        self.assertGreater(gain, 0.0)
        self.assertLess(ai.penalty_worth({"lost": True, "yard": 40}), ai.penalty_worth({"down": 1, "distance": 20, "yard": 30}))


class InGames(unittest.TestCase):
    def play(self, engine, seeds, answer=None):
        asked, out = [], []

        class Coach:
            def penalty(self, info, game):
                asked.append(info)
                return answer
        for seed in seeds:
            h, a = roster.load_team("Bears"), roster.load_team("Lions")
            out += simulate_game(h, a, seed=seed, engine=engine, keep_traces=False, controllers={"Bears": Coach(), "Lions": Coach()}).events
        return asked, out

    def test_your_answer_decides(self):
        for engine, seeds in (("abstract", range(14)), ("2d", range(6))):
            asked, events = self.play(engine, seeds, False)
            self.assertTrue(asked, engine)
            declined = [e for e in events if (e.offense_call or {}).get("declined")]
            self.assertGreaterEqual(len(declined), len(asked), engine)
            self.assertIn("declined", render_text.describe(declined[0]))

    def test_the_question_shows_both_outcomes(self):
        asked, _ = self.play("abstract", range(14))
        self.assertTrue(asked)
        for info in asked:
            self.assertIn("suggested", info)
            for key in ("accept", "decline"):
                self.assertTrue(info[key].get("lost") or info[key].get("touchdown") or 1 <= info[key]["down"] <= 4)


if __name__ == "__main__":
    unittest.main()
