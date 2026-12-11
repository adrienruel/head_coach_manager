"""Loyauté (prix de re-signature) et prime des vétérans (prix du marché), sans toucher à la masse salariale de la ligue."""
import os
import sys
import unittest

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from FootballEngine import knowledge as KN  # noqa: E402
from Game import economy as E  # noqa: E402


class Loyalty(unittest.TestCase):
    def test_a_trait_is_stable_and_bounded(self):
        vals = [KN.loyalty(f"P{i}") for i in range(500)]
        self.assertEqual(KN.loyalty("P7"), KN.loyalty("P7"))
        self.assertTrue(all(5.0 <= v <= 99.0 for v in vals))
        self.assertAlmostEqual(float(np.mean(vals)), 50.0, delta=3.0)

    def test_the_more_loyal_the_cheaper(self):
        f = E.loyalty_factor([5, 25, 50, 75, 99])
        self.assertTrue(all(f[i] > f[i + 1] for i in range(4)))
        self.assertAlmostEqual(float(E.loyalty_factor(50)), 1.0)
        self.assertLess(float(E.loyalty_factor(99)), 0.9)

    def test_the_average_price_does_not_move(self):
        f = E.loyalty_factor([KN.loyalty(f"P{i}") for i in range(2000)])
        self.assertAlmostEqual(float(np.mean(f)), 1.0, delta=0.01)


def league(n=600, seed=3):
    rng = np.random.default_rng(seed)
    pos = ["QB", "RB", "WR", "TE", "OL", "DL", "LB", "CB", "S"] * (n // 9)
    return pd.DataFrame({"player_id": [f"P{i}" for i in range(len(pos))], "position": pos,
                         "grade": rng.normal(75, 6, len(pos)), "age": rng.integers(22, 36, len(pos))})


class Veterans(unittest.TestCase):
    def test_the_premium_rises_then_falls_at_the_end_of_a_career(self):
        v = {a: float(E.vet_factor(a)) for a in (22, 25, 27, 29, 32, 35, 38)}
        self.assertEqual(v[22], 1.0)
        self.assertLess(v[25], v[27])
        self.assertLess(v[27], v[29])
        self.assertEqual(v[29], v[32])
        self.assertLess(v[35], v[32])
        self.assertGreaterEqual(v[38], 0.6 * (1 + E.VET_PREMIUM))

    def test_a_veteran_asks_more_than_a_young_player_of_the_same_grade(self):
        df = league()
        df.loc[:, "grade"] = 76.0
        df["age"] = np.where(np.arange(len(df)) % 2 == 0, 23, 30)
        mk = E.market_values(df, set(df["player_id"]), 2030)
        self.assertGreater(mk[df.loc[df["age"] == 30, "player_id"]].mean(), mk[df.loc[df["age"] == 23, "player_id"]].mean())

    def test_the_league_payroll_stays_put(self):
        df = league()
        ref = set(df["player_id"])
        new = E.market_values(df, ref, 2030)
        premium, fall = E.VET_PREMIUM, E.VET_FALL
        try:
            E.VET_PREMIUM = 0.0
            E.VET_FALL = 0.0
            flat = E.market_values(df, ref, 2030)
        finally:
            E.VET_PREMIUM, E.VET_FALL = premium, fall
        self.assertAlmostEqual(float(new.sum() / flat.sum()), 1.0, delta=0.03)


if __name__ == "__main__":
    unittest.main()
