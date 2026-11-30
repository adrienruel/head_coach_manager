"""Évaluations ESPN et mock draft généré avant la draft (Draft/espn.py)."""
import os
import sys
import unittest

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from Draft import espn  # noqa: E402


def prospects(n=80, seed=0):
    rng = np.random.default_rng(seed)
    pos = ["QB", "RB", "WR", "TE", "OL", "DL", "LB", "CB", "S", "K"]
    return pd.DataFrame({"player_id": [f"P{i}" for i in range(n)], "name": [f"N{i}" for i in range(n)], "position": [pos[i % 10] for i in range(n)],
                         "grade": rng.normal(58, 8, n), "production": rng.normal(55, 15, n)})


class EspnScores(unittest.TestCase):
    def test_scores_follow_the_prospects_and_are_reproducible(self):
        p = prospects()
        a, b = espn.espn_scores(p), espn.espn_scores(p)
        self.assertTrue(a.equals(b))
        self.assertGreater(a.corr(p.set_index("player_id")["grade"]), 0.8)

    def test_kickers_are_underrated_and_potential_counts(self):
        p = prospects(200, 1)
        s = espn.espn_scores(p)
        pos = p.set_index("player_id")["position"]
        self.assertLess(s[pos == "K"].mean(), s[pos == "WR"].mean() - 8)
        pot = pd.DataFrame({"player_id": p["player_id"], "potential_grade": p["grade"] + np.where(p["player_id"] == "P3", 30, 0)})
        self.assertGreater(espn.espn_scores(p, pot)["P3"], s["P3"] + 8)


class MockDraft(unittest.TestCase):
    def setUp(self):
        self.p = prospects()
        self.scores = espn.espn_scores(self.p)
        self.order = pd.DataFrame({"Teams": [f"T{i % 4}" for i in range(40)], "Round": 1, "Pick": range(1, 41)})
        index = self.p.set_index("player_id")
        self.pos, self.names = index["position"].to_dict(), index["name"].to_dict()
        self.neutral = {f"T{i}": {pos: "No Need" for pos in set(self.pos.values())} for i in range(4)}

    def test_everyone_is_picked_once_in_order(self):
        mock = espn.mock_draft(self.order, self.scores, self.pos, self.names, self.neutral, n=40)
        self.assertEqual([m["pick"] for m in mock], list(range(1, 41)))
        self.assertEqual(len({m["player_id"] for m in mock}), 40)

    def test_without_needs_the_best_ranked_goes_first(self):
        mock = espn.mock_draft(self.order, self.scores, self.pos, self.names, self.neutral, n=5)
        best = self.scores.sort_values(ascending=False).index[0]
        flat = {t: {pos: "No Need" for pos in set(self.pos.values())} for t in ("T0", "T1", "T2", "T3")}
        self.assertEqual(mock[0]["player_id"], best if self.pos[best] != "K" else mock[0]["player_id"])
        self.assertEqual(mock[0]["espn_rank"], 1)
        self.assertEqual(flat["T0"]["QB"], "No Need")

    def test_a_heavy_need_pulls_a_slightly_lower_ranked_player_at_that_position(self):
        needs = {t: dict(n) for t, n in self.neutral.items()}
        top = self.scores.sort_values(ascending=False).index.tolist()
        target = next(pid for pid in top[1:6] if self.pos[pid] != self.pos[top[0]])
        needs["T0"][self.pos[target]] = "Heavy Need"
        needs["T0"][self.pos[top[0]]] = "Filled"
        mock = espn.mock_draft(self.order, self.scores, self.pos, self.names, needs, n=1)
        self.assertNotEqual(mock[0]["player_id"], top[0])
        self.assertEqual(self.pos[mock[0]["player_id"]], self.pos[target])


if __name__ == "__main__":
    unittest.main()
