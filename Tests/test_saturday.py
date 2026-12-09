import unittest
from unittest import mock

import pandas as pd

from Game import saturday


def _save():
    return {"year": 2097, "team": "Patriots", "team_index": 3, "phase": "season", "week": 4, "finance": {"popularity": 50.0}}


GAME = {"game_id": 9, "week": 5, "home": "Patriots", "away": "Chiefs", "opponent": "Chiefs", "at_home": True}
REVIEW = {"week": 4, "opponent": "Jets", "at_home": True, "for": 17, "against": 24, "result": "L", "game_id": "g4"}


class Base(unittest.TestCase):
    def setUp(self):
        self.save = _save()
        ps = [mock.patch("Game.gameweek.upcoming_game", return_value=GAME), mock.patch("Game.saturday.write_save"), mock.patch("Game.week_days.write_save"),
              mock.patch("Game.gameweek._last_game_review", return_value=REVIEW), mock.patch("Game.modes.runs_week", return_value=True),
              mock.patch("Game.saturday._record_table", return_value={"Patriots": (1, 3, 0), "Chiefs": (4, 0, 0)}),
              mock.patch("Game.saturday._streak", return_value=-3),
              mock.patch("Game.saturday._injured", return_value=[{"player_id": "p1", "name": "Mac Jones", "position": "QB", "weeks": 5, "grade": 80}])]
        for p in ps:
            p.start()
            self.addCleanup(p.stop)


class Press(Base):
    def test_three_distinct_questions_from_the_context(self):
        v = saturday.view(self.save)
        topics = [q["topic"] for q in v["press"]["questions"]]
        self.assertEqual(len(topics), 3)
        self.assertEqual(len(set(topics)), 3)
        self.assertIn("streak_loss", topics)                         # 3 defeats in a row is the biggest story
        self.assertTrue(all(len(q["answers"]) == 3 for q in v["press"]["questions"]))
        self.assertEqual(v["recap"]["record"], "1-3")

    def test_questions_are_stable_and_answers_only_once(self):
        a = saturday.view(self.save)["press"]["questions"]
        b = saturday.view(self.save)["press"]["questions"]
        self.assertEqual([q["text"] for q in a], [q["text"] for q in b])
        saturday.answer(self.save, 0, 1)
        with self.assertRaises(ValueError):
            saturday.answer(self.save, 0, 2)
        with self.assertRaises(ValueError):
            saturday.answer(self.save, 9, 0)
        v = saturday.view(self.save)
        self.assertEqual(v["press"]["questions"][0]["chosen"], 1)
        self.assertEqual(self.save["press_log"][0]["week"], 5)

    def test_bold_answer_is_a_promise_kept_or_broken(self):
        v = saturday.view(self.save)
        q = next(q for q in v["press"]["questions"] if q["topic"] == "streak_loss")
        bold = next(a for a in q["answers"] if a["promise"])
        saturday.answer(self.save, q["index"], bold["id"])
        self.save["week_days"] = {"sat": self.save["week_days"]["sat"]} if "week_days" in self.save else {}
        win = pd.DataFrame([{"Home": "Patriots", "Away": "Chiefs", "Home_Score": 24, "Away_Score": 10}])
        boost = saturday.settle(dict(self.save, finance={"popularity": 50.0}), win)
        loss = pd.DataFrame([{"Home": "Patriots", "Away": "Chiefs", "Home_Score": 3, "Away_Score": 30}])
        s_win, s_loss = dict(self.save, finance={"popularity": 50.0}), dict(self.save, finance={"popularity": 50.0})
        saturday.settle(s_win, win)
        saturday.settle(s_loss, loss)
        self.assertGreater(s_win["finance"]["popularity"], 50.0)
        self.assertLess(s_loss["finance"]["popularity"], 50.0)
        self.assertIsNotNone(boost)


class Meeting(Base):
    def test_speech_depends_on_last_result_and_is_given_once(self):
        warn_after_loss = saturday._speech_effect("warn", {"result": "L"})
        warn_after_win = saturday._speech_effect("warn", {"result": "W"})
        self.assertGreater(warn_after_loss["chem"], 0)
        self.assertLess(warn_after_win["chem"], 0)
        self.assertLess(warn_after_win["morale"], 0)
        saturday.give_speech(self.save, "calm")
        with self.assertRaises(ValueError):
            saturday.give_speech(self.save, "motivate")
        with self.assertRaises(ValueError):
            saturday.give_speech({**_save()}, "unknown")

    def test_settle_returns_boost_and_day_off_lowers_injury_risk(self):
        saturday.give_speech(self.save, "day_off")
        self.assertLess(saturday.rest_factor(self.save), 1.0)
        rows = pd.DataFrame([{"Home": "Patriots", "Away": "Chiefs", "Home_Score": 20, "Away_Score": 17}])
        boost = saturday.settle(self.save, rows)
        self.assertGreater(boost["morale"], 0)
        self.assertLessEqual(boost["morale"], saturday.MAX_BOOST["morale"])

    def test_nothing_to_settle_without_saturday(self):
        rows = pd.DataFrame([{"Home": "Patriots", "Away": "Chiefs", "Home_Score": 20, "Away_Score": 17}])
        s = _save()
        s["week_days"] = {"day": "sun"}
        self.assertIsNone(saturday.settle(s, rows))


if __name__ == "__main__":
    unittest.main()
