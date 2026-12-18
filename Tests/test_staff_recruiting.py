"""Le recrutement du staff est au joueur en mode GM, Coach et GM + Coach ; il peut le déléguer ; la Carrière ne change pas."""
import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from Game import delegation, modes  # noqa: E402

ROUTES = ["/api/coach_bid", "/api/coach_round", "/api/coach_finish", "/api/staff_fire", "/api/staff_hire"]


class StaffRecruiting(unittest.TestCase):
    def setUp(self):
        p = mock.patch("Game.core.write_save", lambda s: None)
        p.start()
        self.addCleanup(p.stop)

    def test_three_modes_recruit_their_staff(self):
        for mode in ("gm", "coach", "gm_coach"):
            s = {"mode": mode, "phase": "coach_hiring", "team": "A"}
            self.assertTrue(modes.recruits_staff(s), mode)
            for route in ROUTES:
                modes.check_route(s, route)                  # aucune exception
        self.assertFalse(modes.recruits_staff({"mode": "gm", "unemployed": True}))

    def test_career_still_leaves_it_to_the_gm(self):
        s = {"mode": "career", "phase": "coach_hiring", "team": "A"}
        self.assertFalse(modes.recruits_staff(s))
        with self.assertRaises(ValueError):
            modes.check_route(s, "/api/coach_bid")

    def test_delegation_blocks_hiring_but_not_finish(self):
        for mode in ("gm", "coach", "gm_coach"):
            s = {"mode": mode, "phase": "coach_hiring", "team": "A"}
            delegation.set_delegation(s, "staff_recruiting", True)
            self.assertTrue(delegation.is_delegated(s, "staff_recruiting"))
            for route in ("/api/coach_bid", "/api/coach_round", "/api/staff_fire", "/api/staff_hire"):
                with self.assertRaises(ValueError):
                    modes.check_route(s, route)
            modes.check_route(s, "/api/coach_finish")
            delegation.set_delegation(s, "staff_recruiting", False)
            modes.check_route(s, "/api/coach_bid")

    def test_other_gm_routes_stay_closed_in_coach_mode(self):
        s = {"mode": "coach", "phase": "resign", "team": "A"}
        with self.assertRaises(ValueError):
            modes.check_route(s, "/api/resign_offer")

    def test_career_cannot_delegate(self):
        with self.assertRaises(ValueError):
            delegation.set_delegation({"mode": "career", "team": "A"}, "staff_recruiting", True)


if __name__ == "__main__":
    unittest.main()
