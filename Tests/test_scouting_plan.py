"""Scouting des équipes IA : les besoins d'abord, mais pas en boucle sur les mêmes postes ni les mêmes joueurs."""
import os
import sys
import unittest

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from Draft import user_scouting as US  # noqa: E402

POS = ["QB", "RB", "WR", "TE", "OL", "DL", "LB", "CB", "S", "K", "P"]


def board():
    rows = []
    for i, p in enumerate(POS):
        for k in range(20):
            rows.append(("n", p, 0, 0, 80.0 - k - (0 if p not in ("K", "P") else 25), "T", f"{p}{k}"))
    return pd.DataFrame(rows, columns=["Player", "Position", "Grade", "Potential Grade", "Final Grade", "Team", "player_id"])


def simulate(weeks, needs):
    pos_reps, ply_reps, b = {}, {}, board()
    seen_pos, seen_players = [], set()
    for w in range(weeks):
        positions, players = US.plan_week("T", 15, needs, b, pos_reps, ply_reps, 8, 3, str(w))
        for p in positions:
            pos_reps[p] = pos_reps.get(p, 0) + 1
        for pid in players:
            ply_reps[pid] = ply_reps.get(pid, 0) + 1
        seen_pos += positions
        seen_players |= set(players)
    return pos_reps, ply_reps, seen_pos, seen_players


class Plan(unittest.TestCase):
    NEEDS = {"QB": "Heavy Need", "OL": "Need", "CB": "Need"}

    def test_needs_come_first_but_other_positions_get_their_turn(self):
        pos_reps, _, seen, _ = simulate(10, self.NEEDS)
        self.assertGreaterEqual(len(set(seen)), 5)                       # plus de 2 postes en boucle
        need_reps = sum(pos_reps.get(p, 0) for p in self.NEEDS) / 3
        other_reps = sum(n for p, n in pos_reps.items() if p not in self.NEEDS) / max(1, len([p for p in pos_reps if p not in self.NEEDS]))
        self.assertGreater(need_reps, other_reps)                        # les besoins restent la priorité
        self.assertEqual(simulate(1, self.NEEDS)[2][0], "QB")

    def test_the_same_players_are_not_scouted_every_week(self):
        _, ply_reps, _, seen = simulate(10, self.NEEDS)
        self.assertGreater(len(seen), 15)
        self.assertLess(max(ply_reps.values()), 8)

    def test_budget_is_respected_and_deterministic(self):
        b = board()
        a = US.plan_week("T", 15, self.NEEDS, b, {}, {}, 8, 3, "1")
        self.assertLessEqual(8 * len(a[0]) + 3 * len(a[1]), 15)
        self.assertEqual(a, US.plan_week("T", 15, self.NEEDS, b, {}, {}, 8, 3, "1"))
        self.assertEqual(US.plan_week("T", 2, self.NEEDS, b, {}, {}, 8, 3, "1"), ([], []))


if __name__ == "__main__":
    unittest.main()
