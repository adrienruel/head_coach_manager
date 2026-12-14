"""
Tests de l'économie (Game/economy.py) : plafond, barèmes par poste et rookies calés sur la NFL, inflation, forme et santé.
    python -m unittest Tests.test_economy -v
"""
import os
import sys
import unittest

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Game import economy as E  # noqa: E402

COMPOSITION = {"QB": 3, "RB": 4, "WR": 6, "TE": 3, "OL": 11, "DL": 8, "LB": 6, "CB": 5, "S": 4, "K": 1, "P": 1}


def league(seed=0):
    rng = np.random.default_rng(seed)
    rows = []
    for team in range(32):
        for pos, n in COMPOSITION.items():
            for k in range(n):
                rows.append({"player_id": f"P{len(rows):05d}", "team": team, "position": pos,
                             "grade": float(rng.normal(80, 4)), "age": int(rng.integers(22, 34))})
    return pd.DataFrame(rows)


class Cap(unittest.TestCase):
    def test_2025_cap_matches_the_nfl(self):
        self.assertEqual(E.salary_cap(2025), 279_200_000)

    def test_natural_inflation(self):
        for year in (2026, 2030, 2040):
            self.assertAlmostEqual(E.salary_cap(year) / E.salary_cap(year - 1), 1 + E.CAP_GROWTH, places=4)
        self.assertAlmostEqual(E.inflation(2035), 1.07 ** 10, places=6)
        self.assertGreater(E.salary_cap(2028), 330e6)                       # ~342 M$ d'ici 2028

    def test_historical_growth_is_in_line_with_the_nfl(self):
        """123 M$ (2013) -> 279,2 M$ (2025) = ~7 %/an : la croissance du jeu est dans cet ordre de grandeur."""
        historical = (279.2 / 123.0) ** (1 / 12) - 1
        self.assertAlmostEqual(E.CAP_GROWTH, historical, delta=0.01)

    def test_minimum_salary_follows_inflation(self):
        self.assertEqual(E.min_salary(2025), 1_000_000)
        self.assertGreater(E.min_salary(2035), 1_900_000)


class SalaryScale(unittest.TestCase):
    def test_curve_decreases_with_rank_at_every_position(self):
        for pos in E.SALARY_CURVE:
            values = [E.curve_value(pos, q, 2025) for q in np.linspace(0, 1.4, 30)]
            self.assertTrue(all(a >= b - 1 for a, b in zip(values, values[1:])), pos)

    def test_top_of_market_close_to_nfl_2025(self):
        top = {pos: E.curve_value(pos, 0.0, 2025) / 1e6 for pos in E.SALARY_CURVE}
        # marché NFL corrigé de moitié par l'importance du poste dans le moteur (Game/economy.ENGINE_BLEND) : le QB monte, le DL et le WR baissent
        self.assertTrue(55 <= top["QB"] <= 72, top["QB"])                    # ~60 M$ chez les meilleurs QB en NFL
        self.assertTrue(30 <= top["DL"] <= 48, top["DL"])
        self.assertTrue(24 <= top["WR"] <= 42, top["WR"])
        self.assertTrue(5 <= top["K"] <= 7.5, top["K"])
        self.assertLess(top["P"], 5)
        self.assertGreater(top["QB"], top["WR"])
        self.assertGreater(top["WR"], top["TE"])                              # le QB le mieux payé, le K et le P les moins payés

    def test_median_starters_earn_far_less_than_stars(self):
        for pos in ("QB", "WR", "OL", "DL", "CB"):
            self.assertLess(E.curve_value(pos, 0.5, 2025), 0.8 * E.curve_value(pos, 0.0, 2025), pos)

    def test_everything_scales_with_inflation(self):
        ratio = E.curve_value("QB", 0.3, 2030) / E.curve_value("QB", 0.3, 2025)
        self.assertAlmostEqual(ratio, E.inflation(2030), places=3)
        self.assertAlmostEqual(E.rookie_salary(1, 2030) / E.rookie_salary(1, 2025), E.inflation(2030), places=3)

    def test_average_payroll_is_close_to_the_cap_and_budget_shares_look_like_the_nfl(self):
        df = league()
        mv = E.market_values(df, set(df["player_id"]), 2025)
        df["v"] = df["player_id"].map(mv)
        payroll = df.groupby("team")["v"].sum().mean()
        self.assertTrue(0.85 * E.CAP_2025 <= payroll <= 1.10 * E.CAP_2025, payroll / E.CAP_2025)
        share = df.groupby("position")["v"].sum() / df["v"].sum()
        self.assertTrue(0.08 <= share["QB"] <= 0.16, share["QB"])
        self.assertTrue(0.14 <= share["OL"] <= 0.24, share["OL"])
        self.assertLess(share["K"] + share["P"], 0.04)

    def test_better_players_and_younger_players_cost_more(self):
        df = league()
        mv = E.market_values(df, set(df["player_id"]), 2025)
        qb = df[df["position"] == "QB"].assign(v=lambda d: d["player_id"].map(mv)).sort_values("grade")
        self.assertGreaterEqual(qb["v"].iloc[-10:].mean(), qb["v"].iloc[:10].mean())
        young, old = df.iloc[[0]].copy(), df.iloc[[0]].copy()
        old["player_id"], old["age"] = "OLD", 35
        both = pd.concat([young.assign(age=26), old])
        v = E.market_values(both, set(df["player_id"]), 2025)
        self.assertGreater(v.iloc[0], v.loc["OLD"])


class FormAndHealth(unittest.TestCase):
    def setUp(self):
        self.df = league()
        self.ref = set(self.df["player_id"])
        self.pid = self.df[self.df["position"] == "QB"].sort_values("grade").iloc[-3]["player_id"]

    def price(self, production=None, injured=None):
        s = (lambda x: None if x is None else pd.Series({self.pid: x}))
        return E.market_values(self.df, self.ref, 2025, s(production), s(injured))[self.pid]

    def test_good_form_raises_the_price_and_bad_form_lowers_it(self):
        base = self.price(50)
        self.assertGreater(self.price(75), base)
        self.assertLess(self.price(25), base)
        self.assertAlmostEqual(self.price(None), base, delta=1000)

    def test_form_effect_is_bounded(self):
        base = self.price(50)
        self.assertLessEqual(self.price(100), base * 1.26)
        self.assertGreaterEqual(self.price(0), base * 0.79)

    def test_injury_lowers_the_price_proportionally_to_the_absence(self):
        base = self.price(50, 0)
        self.assertLess(self.price(50, 3), base)
        self.assertLess(self.price(50, 10), self.price(50, 3))
        self.assertGreaterEqual(self.price(50, 17), base * 0.69)                  # plancher : -30 %


class DeadCapAndTag(unittest.TestCase):
    def test_dead_cap_rules(self):
        self.assertEqual(E.dead_cap(10e6, 3, 2025), 7_500_000)                 # 25 % x 3 ans
        self.assertEqual(E.dead_cap(10e6, 1, 2025), 2_500_000)
        self.assertEqual(E.dead_cap(10e6, 6, 2025), 7_500_000)                 # plafonné à 3 ans
        self.assertEqual(E.dead_cap(1.2e6, 3, 2025), 0)                        # petit contrat : rien
        self.assertEqual(E.dead_cap(10e6, 0, 2025), 0)

    def test_dead_cap_threshold_follows_inflation(self):
        self.assertEqual(E.dead_cap(1.8e6, 2, 2035), 0)                        # 1,5 x le minimum de 2035 (~2,9 M$)
        self.assertGreater(E.dead_cap(3.5e6, 2, 2035), 0)

    def test_franchise_tag_price(self):
        top = [40e6, 38e6, 35e6, 30e6, 28e6, 10e6, 5e6]
        self.assertEqual(E.franchise_tag_price(top, 20e6), int(round(np.mean(top[:5]), -3)))     # la moyenne du top 5
        self.assertEqual(E.franchise_tag_price(top, 50e6), 60_000_000)                           # au moins 120 % de son prix
        self.assertGreater(E.franchise_tag_price([], 5e6), 0)


class RookieScale(unittest.TestCase):
    def test_scale_matches_the_nfl(self):
        self.assertAlmostEqual(E.rookie_salary(1, 2025) / 1e6, 12.2, delta=0.1)
        self.assertAlmostEqual(E.rookie_salary(32, 2025) / 1e6, 3.6, delta=0.2)
        self.assertAlmostEqual(E.rookie_salary(224, 2025) / 1e6, 1.0, delta=0.05)

    def test_decreasing_with_the_pick_number(self):
        values = [E.rookie_salary(p, 2025) for p in range(1, 225)]
        self.assertTrue(all(a >= b for a, b in zip(values, values[1:])))

    def test_four_year_contract(self):
        self.assertEqual(E.ROOKIE_YEARS, 4)


if __name__ == "__main__":
    unittest.main()
