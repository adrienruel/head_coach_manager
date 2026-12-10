"""Échelle de notes étalée (Players/spread.py) et signatures de free agency résolues en fin de semaine."""
import os
import sys
import unittest

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from Game import offseason  # noqa: E402
from Players import spread  # noqa: E402
from Players.players_progression import compute_grades  # noqa: E402

ATTRS = ["awareness", "speed", "strength"]
WBP = {"QB": pd.Series({"awareness": 1.0, "speed": 1.0, "strength": 1.0})}


def league(n=400, seed=1):
    rng = np.random.default_rng(seed)
    quality = rng.normal(82, 3.2, n)
    df = pd.DataFrame({a: np.clip(quality + rng.normal(0, 1.5, n), 40, 97).round() for a in ATTRS})
    df["position"] = "QB"
    df["player_id"] = [f"P{i}" for i in range(n)]
    df["grade"] = compute_grades(df, WBP)
    return df


class Spread(unittest.TestCase):
    def test_stretch_widens_the_distribution_and_keeps_the_order(self):
        df = league()
        out, _ = spread.stretch(df, ATTRS, WBP, compute_grades, spread.to_new)
        self.assertGreater(out["grade"].std(), 1.8 * df["grade"].std())
        self.assertTrue(spread.is_wide(out["grade"]) and not spread.is_wide(df["grade"]))
        self.assertGreater(df["grade"].corr(out["grade"], method="spearman"), 0.97)

    def test_potentials_get_the_same_shift(self):
        df = league(100)
        pot = df.copy()
        pot[ATTRS] = np.minimum(pot[ATTRS] + 5, 99)
        pot["potential_grade"] = compute_grades(pot, WBP)
        out, new_pot = spread.stretch(df, ATTRS, WBP, compute_grades, spread.to_new, pot)
        self.assertTrue((new_pot["potential_grade"].values >= out["grade"].values - 1e-9).all())

    def test_engine_scale_is_restored(self):
        df = league()
        out, _ = spread.stretch(df, ATTRS, WBP, compute_grades, spread.to_new)
        legacy = spread.engine_frame(out.assign(**{}))
        self.assertAlmostEqual(float(legacy["grade"].std()), float(df["grade"].std()), delta=0.6)
        self.assertAlmostEqual(float(legacy["grade"].mean()), float(df["grade"].mean()), delta=0.8)

    def test_old_scale_data_is_left_alone_by_the_engine(self):
        df = league()
        self.assertTrue(spread.engine_frame(df)["grade"].equals(df["grade"]))


class RookieFloor(unittest.TestCase):
    def test_rookie_scale_has_a_soft_floor_at_60_and_keeps_the_top_and_the_order(self):
        legacy = np.linspace(55.0, 95.0, 400)                      # all legacy grades, from very weak to elite
        new, rookie = spread.to_new(legacy), spread.to_rookie(legacy)
        self.assertGreaterEqual(float(rookie.min()), spread.ROOKIE_FLOOR)           # nobody below the floor, however weak
        self.assertTrue(np.all(np.diff(rookie) > 0))                                # strictly ordered: no pile of ties
        top = new >= spread.ROOKIE_KNEE
        self.assertTrue(np.allclose(rookie[top], new[top]))                         # above the knee: identical to the normal scale
        self.assertLess(float(rookie[new < 40].max()), 60.3)                        # the very weak all land just above 60


class FreeAgencyWeek(unittest.TestCase):
    def test_no_instant_signing_during_the_auction(self):
        save = {"phase": "free_agency", "fa": {"over": False, "bids": {}, "asking": {}, "auction": [], "week": 1, "weeks": 8}}
        with self.assertRaises(ValueError):
            offseason.sign_free_agent(save, "PLY000001", 1_000_000, 2)


if __name__ == "__main__":
    unittest.main()
