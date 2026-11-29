"""
Tests de la page de progression : comparaison des évaluations d'avant et d'après la progression.
    python -m unittest Tests.test_progression_report -v
"""
import os
import sys
import unittest

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Game import progression_report as PR  # noqa: E402


def frame(rows):
    return pd.DataFrame(rows, columns=["Team", "player_id", "Grade", "Potential Grade"])


RATINGS = pd.DataFrame({"player_id": ["A", "B", "C"], "name": ["Aa", "Bb", "Cc"], "position": ["QB", "WR", "OL"], "age": [24, 29, 33]})


class Compare(unittest.TestCase):
    def test_deltas_and_ordering(self):
        before = frame([("T", "A", 70, 80), ("T", "B", 80, 82), ("T", "C", 85, 85)])
        after = frame([("T", "A", 76, 84), ("T", "B", 79, 80), ("T", "C", 78, 78)])
        out = PR.compare(before, after, RATINGS)
        self.assertEqual(out["player_id"].tolist(), ["C", "A", "B"])                 # trié par variation absolue
        row = out.set_index("player_id")
        self.assertAlmostEqual(row.loc["A", "delta_grade"], 6)
        self.assertAlmostEqual(row.loc["C", "delta_grade"], -7)
        self.assertAlmostEqual(row.loc["B", "delta_potential"], -2)
        self.assertEqual(row.loc["B", "name"], "Bb")

    def test_players_missing_from_the_new_evaluation_are_skipped(self):
        before = frame([("T", "A", 70, 80), ("T", "B", 80, 82)])
        after = frame([("T", "A", 72, 80)])
        self.assertEqual(PR.compare(before, after, RATINGS)["player_id"].tolist(), ["A"])

    def test_teams_do_not_mix(self):
        before = frame([("T", "A", 70, 80), ("U", "A", 60, 70)])
        after = frame([("T", "A", 75, 80), ("U", "A", 55, 70)])
        out = PR.compare(before, after, RATINGS).set_index("Team")
        self.assertAlmostEqual(out.loc["T", "delta_grade"], 5)
        self.assertAlmostEqual(out.loc["U", "delta_grade"], -5)

    def test_empty_before(self):
        self.assertEqual(len(PR.compare(None, frame([]), RATINGS)), 0)
        self.assertEqual(len(PR.compare(frame([]), frame([]), RATINGS)), 0)


if __name__ == "__main__":
    unittest.main()
