"""Composition automatique : une équipe en reconstruction (ou un réglage du joueur) préfère ses jeunes, à notes proches ; le réglage à la main reste prioritaire."""
import os
import sys
import tempfile
import unittest

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import roster  # noqa: E402
from Tests import synthetic_league  # noqa: E402


def frame(young_grade=79.0, old_grade=80.0):
    rows = []
    for pos, n in synthetic_league.COUNTS.items():
        for i in range(n):
            row = {att: 72.0 for att in roster.ATTRIBUTES}
            old = pos == "QB" and i == 0
            young = pos == "QB" and i == 1
            row.update(player_id=f"T-{pos}{i}", name=f"T {pos}{i}", position=pos, grade=(old_grade if old else young_grade if young else 72.0 - i), age=33 if old else 24 if young else 27)
            rows.append(row)
    return pd.DataFrame(rows)


class LineupYouth(unittest.TestCase):
    def test_the_better_veteran_starts_by_default(self):
        team = roster.build_team("T", frame())
        self.assertEqual(team.best("QB").id, "T-QB0")

    def test_a_rebuilding_team_starts_the_young_player_of_a_close_grade(self):
        team = roster.build_team("T", frame(), youth=roster.REBUILD_YOUTH)
        self.assertEqual(team.best("QB").id, "T-QB1")

    def test_but_not_when_the_veteran_is_clearly_better(self):
        team = roster.build_team("T", frame(young_grade=70.0), youth=roster.REBUILD_YOUTH)
        self.assertEqual(team.best("QB").id, "T-QB0")

    def test_a_lineup_set_by_hand_is_never_overridden(self):
        depth = pd.DataFrame({"team": ["T", "T"], "position": ["QB", "QB"], "rank": [0, 1], "player_id": ["T-QB0", "T-QB1"]})
        team = roster.build_team("T", frame(), depth, youth=roster.REBUILD_YOUTH)
        self.assertEqual(team.best("QB").id, "T-QB0")

    def test_preferences_are_read_from_the_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "youth.csv")
            pd.DataFrame({"Team": ["Jets", "Bills"], "youth": [85, 20]}).to_csv(path, index=False)
            self.assertEqual(roster.team_youth(path), {"Jets": 85.0, "Bills": 20.0})
            self.assertEqual(roster.team_youth(os.path.join(folder, "missing.csv")), {})


if __name__ == "__main__":
    unittest.main()
