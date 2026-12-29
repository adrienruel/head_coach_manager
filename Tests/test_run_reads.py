"""Lectures de la défense sur la course : l'ailier discipliné garde la contain, le tackle malin sent le trap, et le scouting le dit au joueur."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import plays2d, resolve as R, roster, scouting  # noqa: E402


class Reads(unittest.TestCase):
    def test_a_disciplined_edge_holds_contain_more(self):
        rates = [R.crash_chance(a) for a in (55, 70, 85, 99)]
        self.assertEqual(rates, sorted(rates, reverse=True))
        self.assertGreater(rates[0] - rates[-1], 0.3)

    def test_a_smart_lineman_smells_the_trap_more(self):
        self.assertGreater(plays2d.smells_trap(90), plays2d.smells_trap(60) + 0.2)

    def test_the_scouting_report_says_who_reads_well(self):
        sheet = roster.load_team("Chiefs")
        keys = scouting.discipline_keys(sheet)
        self.assertTrue(keys and all(isinstance(k, str) for k in keys))


if __name__ == "__main__":
    unittest.main()
