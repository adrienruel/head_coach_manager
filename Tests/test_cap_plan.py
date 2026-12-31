"""Plan de cap sur deux ans (Game/cap_plan.py) : une équipe en reconstruction économise, puis dépense son report."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from Game import cap_plan as CP


class CapPlan(unittest.TestCase):
    def test_a_rebuilding_team_saves_then_spends(self):
        first = CP.decide(0.2, 0.01, 80)
        self.assertEqual(first["phase"], "saving")
        self.assertGreater(first["save"], CP.decide(0.2, 0.01, 20)["save"])            # un GM qui regarde loin met plus de côté
        self.assertEqual(CP.decide(0.2, first["save"], 80)["phase"], "spending")          # l'année d'après, même encore mauvaise, elle se sert
        self.assertIsNone(CP.decide(0.8, 0.01, 80))
        self.assertIsNone(CP.decide(0.5, 0.0, 80))

    def test_only_the_savers_stop_before_their_cap(self):
        save = {"year": 2030, "cap": 100.0, "cap_plan": {"year": 2030, "teams": {"A": {"phase": "saving", "save": .1}, "B": {"phase": "spending", "save": 0.0}}}}
        self.assertEqual(CP.limits(save, {"A": 103.0, "B": 112.0, "C": 100.0}), {"A": 93.0, "B": 112.0, "C": 100.0})
        self.assertGreater(CP.push(save, "B"), 0)
        self.assertEqual((CP.push(save, "A"), CP.push(save, "C")), (0.0, 0.0))
        self.assertIn("next year", CP.note(save, "A"))
        self.assertEqual(CP.limits({**save, "year": 2031}, {"A": 103.0}), {"A": 103.0})          # le plan d'une autre année ne compte plus


if __name__ == "__main__":
    unittest.main()
