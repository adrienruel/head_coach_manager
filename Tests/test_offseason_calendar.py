import unittest
from unittest import mock

from Game import offseason_calendar as C


def save(phase, week=1, stage=0, over=False):
    return {"phase": phase, "year": 2030, "fa": {"week": week, "over": over}, "predraft": {"year": 2030, "stage": stage}}


def current(s):
    return C.STEPS[C.current_index(s)][0]


class Calendar(unittest.TestCase):
    def test_order_interleaves_scouting_between_free_agency_weeks(self):
        ids = [s[0] for s in C.STEPS]
        self.assertEqual(ids[:8], ["resign", "senior_bowl", "shrine_bowl", "fa_1", "fa_2", "combine", "interviews", "fa_3"])
        self.assertLess(ids.index("fa_2"), ids.index("combine"))
        self.assertLess(ids.index("combine"), ids.index("fa_3"))
        self.assertLess(ids.index("fa_3"), ids.index("pro_days"))
        self.assertEqual(ids[-1], "draft")
        self.assertEqual(sum(1 for s in C.STEPS if s[2] == "fa_week"), C.FA_WEEKS)

    def test_current_step_follows_the_game_state(self):
        self.assertEqual(current(save("resign")), "resign")
        self.assertEqual(current(save("free_agency", week=1, stage=0)), "senior_bowl")
        self.assertEqual(current(save("free_agency", week=1, stage=2)), "fa_1")
        self.assertEqual(current(save("free_agency", week=3, stage=2)), "combine")
        self.assertEqual(current(save("free_agency", week=3, stage=4)), "fa_3")
        self.assertEqual(current(save("free_agency", week=4, stage=4)), "pro_days")
        self.assertEqual(current(save("free_agency", week=9, stage=6, over=True)), "draft")
        self.assertEqual(current(save("draft")), "draft")
        self.assertIsNone(C.current_index(save("season")))

    def test_view_marks_done_current_and_later(self):
        v = C.view(save("free_agency", week=3, stage=2))
        status = {s["id"]: s["status"] for s in v["steps"]}
        self.assertEqual((status["fa_2"], status["combine"], status["fa_3"]), ("done", "current", "later"))
        self.assertFalse(C.view(save("season"))["active"])

    def test_actions_outside_the_current_step_are_refused(self):
        with self.assertRaises(ValueError):
            C.assert_current(save("free_agency", week=3, stage=2), "fa_week")      # c'est le Combine
        C.assert_current(save("free_agency", week=3, stage=2), "predraft")
        with self.assertRaises(ValueError):
            C.assert_current(save("resign"), "predraft")

    def test_finish_all_plays_everything_up_to_the_draft(self):
        s = save("free_agency")
        played = []

        def fake_predraft(sv):
            sv["predraft"]["stage"] += 1

        def fake_fa(sv):
            sv["fa"]["week"] += 1
            sv["fa"]["over"] = sv["fa"]["week"] > C.FA_WEEKS

        with mock.patch.object(C.predraft, "next_stage", fake_predraft), mock.patch("Game.offseason.advance_fa_week", fake_fa):
            played = C.finish_all(s)
        self.assertEqual(len(played), len(C.STEPS) - 2)                 # tout sauf re-signatures et draft
        self.assertEqual(current(s), "draft")


if __name__ == "__main__":
    unittest.main()
