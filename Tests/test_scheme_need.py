import copy
import unittest

import pandas as pd

from FootballEngine import gameplan as GP, roster
from Teams import scheme_need


class SchemeNeed(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.team = pd.read_csv("Teams/team_info.csv", sep=";")["Team"].iloc[0]
        cls.sheet = roster.load_team(cls.team)

    def test_a_scheme_gap_raises_the_positions_the_scheme_needs(self):
        weak = copy.copy(self.sheet)
        weak.players = {k: list(v) for k, v in self.sheet.players.items()}
        weak.players["OL"] = weak.players["OL"][:5][::-1]                # titulaires remplacés par les plus faibles du groupe
        weak.oc = copy.copy(self.sheet.oc)
        weak.oc.scheme = "Power Run"
        base = scheme_need.team_shift(weak)
        strong = copy.copy(weak)
        strong.players = dict(weak.players)
        strong.players["OL"] = list(self.sheet.players["OL"])
        self.assertIn("OL", base)
        self.assertGreaterEqual(base["OL"], scheme_need.team_shift(strong).get("OL", 0.0) - 1e-9)

    def test_the_shift_stays_small_next_to_a_positional_need(self):
        shifts = scheme_need.shifts([self.team])[self.team]
        self.assertTrue(shifts)
        self.assertTrue(all(abs(v) <= 2.5 for v in shifts.values()))

    def test_unknown_scheme_adds_nothing(self):
        sheet = copy.copy(self.sheet)
        sheet.oc, sheet.dc = copy.copy(self.sheet.oc), copy.copy(self.sheet.dc)
        sheet.oc.scheme = sheet.dc.scheme = "Inconnu"
        self.assertEqual(scheme_need.team_shift(sheet), {})

    def test_loading_failure_falls_back_to_no_shift(self):
        self.assertEqual(scheme_need.shifts(["Equipe inexistante"]), {})


if __name__ == "__main__":
    unittest.main()
