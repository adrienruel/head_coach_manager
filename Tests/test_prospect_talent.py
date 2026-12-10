import unittest

import numpy as np
import pandas as pd

from Draft import generate_all_prospects as G


class TalentFactor(unittest.TestCase):
    def frame(self, n=4000):
        rng = np.random.default_rng(0)
        return pd.DataFrame({"speed": rng.integers(50, 90, n), "awareness": rng.integers(50, 90, n), "size": rng.integers(50, 90, n),
                             "durability": rng.integers(50, 90, n), "catching": [10] * n})

    def test_attributes_move_together_and_the_class_mean_is_unchanged(self):
        df = self.frame()
        out = G.apply_talent(df, list(df.columns), sd=4.0, rng=np.random.default_rng(1))
        d_speed, d_aware = out["speed"] - df["speed"], out["awareness"] - df["awareness"]
        self.assertGreater(np.corrcoef(d_speed, d_aware)[0, 1], 0.95)              # même facteur de talent pour tous les attributs de jeu
        self.assertLess(abs(float((out["speed"] - df["speed"]).mean())), 0.5)

    def test_size_health_and_unused_attributes_are_untouched(self):
        df = self.frame()
        out = G.apply_talent(df, list(df.columns), sd=4.0, rng=np.random.default_rng(1))
        for col in ("size", "durability", "catching"):
            self.assertTrue((out[col] == df[col]).all(), col)

    def test_overall_spread_widens(self):
        df = self.frame()
        out = G.apply_talent(df, list(df.columns), sd=4.0, rng=np.random.default_rng(1))
        both = lambda f: (f["speed"] + f["awareness"]) / 2  # noqa: E731
        self.assertGreater(both(out).std(), both(df).std())


class ClassSelection(unittest.TestCase):
    def _pool(self, rng):
        from Draft.generate_prospects import pool
        rows = []
        for pos, quota in pool.BASE_COUNTS.items():
            for k in range(pool.n(quota)):
                rows.append({"name": f"{pos}{k}", "position": pos, "grade": float(rng.normal(75.0, 4.0))})
        return pd.DataFrame(rows)

    def test_each_position_keeps_exactly_its_quota(self):
        from Draft.generate_all_prospects import select_class
        from Draft.generate_prospects import pool
        out = select_class(self._pool(np.random.default_rng(1)), np.random.default_rng(2))
        self.assertEqual(out["position"].value_counts().to_dict(), pool.BASE_COUNTS)

    def test_selection_cuts_the_weak_tail_without_a_hard_limit(self):
        from Draft.generate_all_prospects import select_class
        raw = self._pool(np.random.default_rng(3))
        out = select_class(raw, np.random.default_rng(4))
        self.assertGreater(out["grade"].median(), raw["grade"].median() + 2.0)        # the class is better than the whole pool
        self.assertGreater(out["grade"].quantile(0.05), raw["grade"].quantile(0.05) + 3.0)      # and its weak tail is much shorter
        self.assertLess(out["grade"].min(), raw["grade"].quantile(0.5))                # but no cliff: a weak prospect can still slip through


if __name__ == "__main__":
    unittest.main()


class GrowthFactor(unittest.TestCase):
    def test_growth_is_independent_of_the_current_level_and_has_mean_near_one(self):
        from Draft import generate_prospects_potential as GP
        n = 5000
        rng = np.random.default_rng(3)
        df = pd.DataFrame({"grade": rng.normal(60, 10, n), "drive": rng.integers(40, 90, n), "learning": rng.integers(40, 90, n), "age": rng.integers(20, 24, n)})
        g = GP.growth_factors(df, np.random.default_rng(4))
        self.assertAlmostEqual(float(g.mean()), 1.0, delta=0.08)
        self.assertLess(abs(np.corrcoef(g, df["grade"])[0, 1]), 0.05)
        self.assertTrue(((g >= GP.GROWTH_MIN) & (g <= GP.GROWTH_MAX)).all())
        self.assertGreater(float(g.std()), 0.3)                       # vraie dispersion : des pépites et des flops existent

    def test_drive_and_youth_raise_growth(self):
        from Draft import generate_prospects_potential as GP
        hi = pd.DataFrame({"drive": [90] * 4000, "learning": [80] * 4000, "age": [20] * 4000})
        lo = pd.DataFrame({"drive": [30] * 4000, "learning": [40] * 4000, "age": [24] * 4000})
        self.assertGreater(GP.growth_factors(hi, np.random.default_rng(1)).mean(), GP.growth_factors(lo, np.random.default_rng(1)).mean() + 0.3)


class DeflateCurrent(unittest.TestCase):
    def test_top_prospects_start_lower_but_keep_their_order(self):
        from Draft import generate_prospects_potential as GP
        from Players.players_progression import compute_grades, _weights_by_position
        r = pd.read_csv("Draft/all_prospects_ratings.csv")
        att = pd.read_csv("Players/attribute_cat.csv", sep=";")
        w = _weights_by_position(pd.read_csv("Players/Players_weights.csv", sep=";"))
        before, after = compute_grades(r, w), compute_grades(GP.deflate_current(r, att, w), w)
        top = before >= before.quantile(0.95)
        self.assertGreater(float((before[top] - after[top]).mean()), 1.5)         # les meilleurs perdent plusieurs points
        self.assertLess(float((before[before < 60] - after[before < 60]).abs().max()), 0.5)   # les autres ne bougent pas
        self.assertGreater(float(np.corrcoef(before, after)[0, 1]), 0.98)


class RookieOutcomes(unittest.TestCase):
    def test_gems_and_busts_are_measured_on_the_three_year_cohort(self):
        from Game import league_health as H
        rng = np.random.default_rng(0)
        n = 300
        df = pd.DataFrame({"position": ["WR"] * n, "grade": rng.normal(70, 8, n), "age": [25] * n, "entry_age": [22] * n, "exp": [0] * n,
                           "entry_grade": rng.normal(60, 8, n)})
        out = H.rookie_outcomes(df)
        self.assertEqual(out["cohort_size"], n)
        self.assertTrue(0 <= out["gem_rate"] <= 1 and 0 <= out["bust_rate"] <= 1)
        self.assertIsNone(H.rookie_outcomes(df.iloc[:5])["gem_rate"])
