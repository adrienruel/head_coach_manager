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


class Camps(unittest.TestCase):
    def ids(self, save):
        return [t["id"] for t in sim_to.targets(save)]

    def test_camps_are_targets_from_the_offseason_and_the_preseason(self):
        for phase in ("coach_hiring", "draft", "preseason"):
            ids = self.ids(S(phase))
            self.assertIn("minicamp", ids)
            self.assertLess(ids.index("minicamp"), ids.index("camp"))
            self.assertLess(ids.index("camp"), ids.index("season"))
        from Game import season
        with mock.patch.object(season, "until_options", return_value=[]):
            self.assertNotIn("camp", self.ids(S("season")))

    def test_done_camps_are_no_longer_offered(self):
        done = S("preseason", rookie_minicamp=2030, training_camp={"year": 2030, "done": True})
        ids = self.ids(done)
        self.assertNotIn("minicamp", ids)
        self.assertNotIn("camp", ids)

    def test_reached(self):
        self.assertFalse(sim_to.reached(S("preseason"), "minicamp"))
        self.assertTrue(sim_to.reached(S("preseason", rookie_minicamp=2030), "minicamp"))
        self.assertFalse(sim_to.reached(S("preseason", rookie_minicamp=2030), "camp"))
        self.assertFalse(sim_to.reached(S("preseason", training_camp={"year": 2030, "done": True}), "camp"))          # l'étape du camp n'est pas encore passée
        self.assertTrue(sim_to.reached(S("preseason", training_camp={"year": 2030, "done": True}, preseason={"year": 2030, "step": 1}), "camp"))
        self.assertTrue(sim_to.reached(S("season"), "camp"))

    def test_preseason_stops_at_the_camp_instead_of_starting_the_season(self):
        from Game import preseason, season, udfa
        with mock.patch.object(udfa, "is_open", return_value=False), mock.patch.object(preseason, "advance") as adv, \
                mock.patch.object(season, "start_season") as start:
            sim_to._advance(S("preseason"), lambda m: None, "camp")
            sim_to._advance(S("preseason"), lambda m: None, "minicamp")
            self.assertEqual(adv.call_count, 2)
            start.assert_not_called()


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
        with mock.patch.object(sim_to, "_advance", side_effect=lambda s, p, t=None: calls.append(s["phase"])), \
                mock.patch.object(sim_to, "load_save", side_effect=lambda: saves.pop(0)):
            sim_to.run(S("resign"), "draft", lambda m: None)
        self.assertEqual(calls, ["resign", "free_agency"])


if __name__ == "__main__":
    unittest.main()
