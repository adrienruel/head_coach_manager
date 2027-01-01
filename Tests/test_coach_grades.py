"""Lettres des coachs : par rapport à ceux qui font le même métier dans la ligue (Game/coach_grades.py)."""
import collections
import os
import unittest

import pandas as pd

from Coaches import coach_model as M
from Game import coach_grades as G

ORDER = ["D", "C-", "C", "C+", "B-", "B", "B+", "A-", "A", "A+"]


def league(n=32):
    coaches, staff = [], []
    for role, base in (("HC", 80), ("OC", 85), ("DC", 85), ("QB", 65)):
        for i in range(n):
            cid = f"{role}{i}"
            coaches.append({"coach_id": cid, "position": role, "secondary position": None, **{a: base - 15 + 30 * i / (n - 1) for a in M.ATTRS}})
            staff.append({"Team": f"T{i}", "Position": role, "Coach": cid})
    return pd.DataFrame(coaches), pd.DataFrame(staff)


class Letters(unittest.TestCase):
    def test_the_same_value_reads_differently_by_job(self):
        c = G.Curve(*league())
        self.assertIn(c.letter("OC", "play_calling", 85), ("B-", "B"))                      # le coordinateur moyen n'a plus un A
        self.assertEqual(c.letter("QB", "play_calling", 85), "A+")

    def test_few_a_grades_and_never_a_step_back(self):
        c = G.Curve(*league())
        got = [c.letter("OC", "play_calling", 70 + i) for i in range(31)]
        self.assertEqual(got, sorted(got, key=ORDER.index))
        self.assertLess(sum(g.startswith("A") for g in got) / len(got), 0.27)
        self.assertEqual((got[0], got[-1]), ("D", "A+"))

    def test_a_league_without_staff_keeps_a_fixed_scale(self):
        c = G.Curve(*[d.iloc[:0] for d in league()])
        self.assertEqual([c.letter("HC", "rating", v) for v in (95, 72, 20, None)], ["A+", "B", "D", "D"])

    def test_the_real_league_is_spread(self):
        if not os.path.exists("Coaches/team_coaches.csv"):
            self.skipTest("no coaches")
        coaches, tc = pd.read_csv("Coaches/coaches.csv"), pd.read_csv("Coaches/team_coaches.csv")
        c, by = G.Curve(coaches, tc), coaches.drop_duplicates("coach_id").set_index("coach_id")
        n = collections.Counter(c.letter(r.Position, a, by.loc[r.Coach][a])[0] for r in tc.itertuples() if r.Coach in by.index for a in G.COACH_ATTRS)
        total = sum(n.values())
        self.assertTrue(0.12 < n["A"] / total < 0.28 and n["C"] / total > 0.25, n)


if __name__ == "__main__":
    unittest.main()
