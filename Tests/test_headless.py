"""
Saison simulée (Health check) : mêmes étapes qu'une vraie partie, training camps compris, avant le premier match.
    python -m unittest Tests.test_headless -v
"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Game import headless  # noqa: E402


class Season(unittest.TestCase):
    def test_every_team_goes_to_camp_before_the_first_game(self):
        done = []

        def weeks(save, *_):
            done.append("games")
            save["regular_done"] = True
        with mock.patch.object(headless.core, "load_save", lambda: {}), mock.patch.object(headless.core, "write_save", lambda s: None), \
                mock.patch.object(headless.season, "_prepare_season", lambda *a: done.append("rosters")), mock.patch.object(headless.season, "_init_season_status", lambda s: None), \
                mock.patch.object(headless.playbook_learning, "ai_camps", lambda s: done.append(("camps", s["year"]))), \
                mock.patch.object(headless.season, "sim_weeks", weeks), mock.patch.object(headless.season, "sim_playoffs", lambda *a: done.append("playoffs")):
            headless.play_season(2031, lambda *a: None)
        self.assertEqual(done, ["rosters", ("camps", 2031), "games", "playoffs"])


if __name__ == "__main__":
    unittest.main()
