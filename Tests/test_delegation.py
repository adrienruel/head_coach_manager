"""Tableau de délégation : responsabilités déléguables, effets sur les décisions en direct, le plan et les routes."""
import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from Game import delegation, modes, oc_career  # noqa: E402


class Delegation(unittest.TestCase):
    def setUp(self):
        p = mock.patch("Game.core.write_save", lambda s: None)
        p.start()
        self.addCleanup(p.stop)

    def test_coach_can_delegate_offense_calls(self):
        s = {"mode": "coach", "phase": "regular"}
        self.assertTrue(modes.runs_offense(s) and modes.can_plan(s, "offense"))
        delegation.set_delegation(s, "offense_live", True)
        self.assertFalse(modes.runs_offense(s))
        self.assertEqual(oc_career.delegated_decisions(s), {"offense", "presnap"})
        self.assertTrue(modes.can_plan(s, "defense"))
        delegation.set_delegation(s, "offense_plan", True)
        self.assertFalse(modes.can_plan(s, "offense"))
        delegation.set_delegation(s, "offense_live", False)
        self.assertTrue(modes.runs_offense(s))

    def test_gm_mode_holds_no_coach_responsibility(self):
        s = {"mode": "gm"}
        with self.assertRaises(ValueError):
            delegation.set_delegation(s, "offense_live", True)
        s["delegation"] = {"offense_live": True}
        self.assertEqual(oc_career.delegated_decisions(s), set())

    def test_scouting_needs_assistant_and_blocks_route(self):
        s = {"mode": "gm", "phase": "regular", "team": "A"}
        with self.assertRaises(ValueError):
            delegation.set_delegation(s, "scouting", True)
        s["assistant_gm"] = {"name": "X"}
        delegation.set_delegation(s, "scouting", True)
        with self.assertRaises(ValueError):
            modes.check_route(s, "/api/prospect_scout", {})
        delegation.set_delegation(s, "scouting", False)
        modes.check_route(s, "/api/prospect_scout", {})

    def test_special_teams_route_blocked(self):
        s = {"mode": "gm_coach", "phase": "regular"}
        delegation.set_delegation(s, "special_teams", True)
        with self.assertRaises(ValueError):
            modes.check_route(s, "/api/st_practice", {})

    def test_view_lists_all(self):
        s = {"mode": "coach"}
        rows = {r["key"]: r for r in delegation.view(s)["rows"]}
        self.assertTrue(rows["offense_live"]["available"])
        self.assertFalse(rows["scouting"]["held"])


if __name__ == "__main__":
    unittest.main()
