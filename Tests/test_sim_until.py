import unittest
from unittest import mock

import pandas as pd

from Game import season as S


def _sched(team="X", bye=6):
    rows = []
    for w in range(1, 19):
        if w == bye:
            rows.append({"Week": w, "GameId": w * 10, "Home": "A", "Away": "B"})        # other teams play, X rests
        else:
            rows.append({"Week": w, "GameId": w * 10, "Home": team, "Away": "B"})
            rows.append({"Week": w, "GameId": w * 10 + 1, "Home": "A", "Away": "C"})
    return pd.DataFrame(rows)


def _save(week=0, regular_done=False):
    return {"year": 2026, "phase": "season", "team": "X", "week": week, "regular_done": regular_done}


class SimUntil(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(S, "_schedule", lambda year: _sched()); p.start(); self.addCleanup(p.stop)

    def ids(self, save):
        return [o["id"] for o in S.until_options(save)]

    def test_options_cover_deadline_bye_weeks_and_end_of_season(self):
        ids = self.ids(_save(0))
        self.assertEqual(ids[:2], ["deadline", "bye"])
        self.assertIn("week:12", ids)
        self.assertNotIn("week:1", ids)                       # +1 week already exists
        self.assertEqual(ids[-1], "regular")

    def test_options_after_the_deadline_or_the_bye_drop_those_targets(self):
        ids = self.ids(_save(8))
        self.assertNotIn("deadline", ids)
        self.assertNotIn("bye", ids)

    def test_no_bye_option_when_the_bye_is_next_week(self):
        self.assertNotIn("bye", self.ids(_save(5)))

    def test_playoff_options_stop_before_a_later_round(self):
        with mock.patch("Games.play_season.next_playoff_round", return_value=("wildcard", "Wild card", [])):
            ids = self.ids(_save(18, True))
        self.assertEqual(ids, ["round:divisional", "round:conference", "round:super_bowl"])
        with mock.patch("Games.play_season.next_playoff_round", return_value=("conference", "Conference Finals", [])):
            self.assertEqual(self.ids(_save(18, True)), ["round:super_bowl"])

    def test_targets_translate_into_a_number_of_weeks(self):
        calls = []
        with mock.patch.object(S, "sim_weeks", lambda save, weeks, progress: calls.append(weeks)):
            for save, until in ((_save(0), "deadline"), (_save(2), "deadline"), (_save(0), "bye"), (_save(0), "week:12"), (_save(3), "regular")):
                S.sim_until(save, until, print)
        self.assertEqual(calls, [8, 6, 5, 12, "regular"])         # bye in week 6: play weeks 1 to 5

    def test_unavailable_target_is_refused(self):
        with mock.patch.object(S, "sim_weeks", lambda *a: None):
            with self.assertRaises(ValueError):
                S.sim_until(_save(9), "deadline", print)
            with self.assertRaises(ValueError):
                S.sim_until(dict(_save(0), phase="draft"), "regular", print)

    def test_playoffs_run_rounds_until_the_target(self):
        order = ["wildcard", "divisional", "conference", "super_bowl"]
        state = {"i": 0}
        def nxt(year):
            return (order[state["i"]], order[state["i"]], []) if state["i"] < 4 else None
        def one_round(save, progress, one_round=False):
            state["i"] += 1
        with mock.patch("Games.play_season.next_playoff_round", nxt), mock.patch.object(S, "sim_playoffs", one_round), mock.patch.object(S, "load_save", lambda: _save(18, True)):
            S.sim_until(_save(18, True), "round:conference", print)
        self.assertEqual(state["i"], 2)                           # wild card and divisional played, stops before the conference finals


if __name__ == "__main__":
    unittest.main()
