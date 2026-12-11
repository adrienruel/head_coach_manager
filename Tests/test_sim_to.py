import unittest
from unittest import mock

from Game import sim_to


def S(phase, **k):
    return {"phase": phase, "team": "X", "year": 2030, **k}


class Targets(unittest.TestCase):
    def ids(self, save):
        return [t["id"] for t in sim_to.targets(save)]

    def test_nothing_before_a_game_or_when_fired(self):
        self.assertEqual(sim_to.targets({"phase": "setup"}), [])
        self.assertEqual(sim_to.targets(S("resign", fired=True)), [])

    def test_offseason_has_targets(self):
        ids = self.ids(S("coach_hiring"))
        for i in ("resign", "draft", "preseason", "season", "regular", "playoffs", "next_year"):
            self.assertIn(i, ids)

    def test_draft_phase_does_not_offer_the_draft(self):
        ids = self.ids(S("draft"))
        self.assertNotIn("draft", ids)
        self.assertIn("preseason", ids)

    def test_season_done_only_next_year(self):
        self.assertEqual(self.ids(S("season_done")), ["next_year"])

    def test_unknown_target_refused(self):
        with self.assertRaises(ValueError):
            sim_to.run(S("draft"), "nope", lambda m: None)


class Reached(unittest.TestCase):
    def test_milestones(self):
        self.assertFalse(sim_to.reached(S("resign"), "draft"))
        self.assertTrue(sim_to.reached(S("draft"), "draft"))
        self.assertTrue(sim_to.reached(S("preseason"), "preseason"))
        self.assertFalse(sim_to.reached(S("preseason"), "season"))
        self.assertTrue(sim_to.reached(S("season"), "season"))
        self.assertFalse(sim_to.reached(S("season"), "regular"))
        self.assertTrue(sim_to.reached(S("season", regular_done=True), "regular"))
        self.assertTrue(sim_to.reached(S("season_done"), "playoffs"))

    def test_next_year(self):
        self.assertFalse(sim_to.reached(S("coach_hiring"), "next_year", 2030))
        self.assertTrue(sim_to.reached(S("coach_hiring", year=2031), "next_year", 2030))


class Run(unittest.TestCase):
    def test_loops_until_reached(self):
        saves = [S("free_agency"), S("draft")]
        calls = []
        with mock.patch.object(sim_to, "_advance", side_effect=lambda s, p: calls.append(s["phase"])), \
                mock.patch.object(sim_to, "load_save", side_effect=lambda: saves.pop(0)):
            sim_to.run(S("resign"), "draft", lambda m: None)
        self.assertEqual(calls, ["resign", "free_agency"])


if __name__ == "__main__":
    unittest.main()
