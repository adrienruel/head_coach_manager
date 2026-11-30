"""Scouts : un par équipe, notes d'évaluation par poste et pour le potentiel, effet sur la précision des évaluations."""
import os
import sys
import unittest

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from Coaches import coach_model as M  # noqa: E402
from Coaches import scout_model as S  # noqa: E402
from Teams import scouting  # noqa: E402


def scout(general=60, potential=60):
    return {**{"eval_" + p: general for p in S.POSITIONS}, "eval_potential": potential, "age": 40}


class ScoutModel(unittest.TestCase):
    def test_generated_scouts_have_an_evaluation_for_every_position_and_potential(self):
        rng = np.random.default_rng(1)
        df = pd.DataFrame([S.generate_scout(rng, f"s{i}", f"SCT{i}") for i in range(300)])
        for col in S.ALL_EVAL:
            self.assertTrue(df[col].between(0, 100).all(), col)
        self.assertTrue((df["position"] == "SCOUT").all())
        self.assertGreater(df["eval_QB"].std(), 8)                                   # des écarts de niveau entre scouts
        self.assertGreater(df[S.EVAL_COLUMNS].std(axis=1).mean(), 5)                 # et des spécialistes de certains postes

    def test_evaluation_maps_to_a_scouting_level(self):
        self.assertAlmostEqual(S.level(0), 1.0)
        self.assertAlmostEqual(S.level(100), 6.0)
        row = S.team_levels(scout(80, 40))
        self.assertAlmostEqual(row["QB_mental"], 5.0)
        self.assertAlmostEqual(row["potential"], 3.0)
        self.assertEqual(S.team_levels(None)["WR_physical"], S.DEFAULT_LEVEL)

    def test_only_scouts_can_be_scouts(self):
        self.assertEqual(M.fit_multiplier("SCOUT", "QB", ""), -1.0)
        self.assertEqual(M.fit_multiplier("QB", "SCOUT", ""), -1.0)
        self.assertEqual(M.fit_multiplier("SCOUT", "SCOUT", ""), 1.0)
        self.assertAlmostEqual(M.fit_rating(scout(70, 70), "SCOUT", "SCOUT", ""), 70.0)

    def test_scouts_improve_with_experience_then_decline(self):
        rng = np.random.default_rng(0)
        young, old = dict(scout(50, 50), age=35), dict(scout(80, 80), age=66)
        for _ in range(8):
            young = S.progress(young, rng)
            old = S.progress(old, rng)
        self.assertGreater(young["eval_potential"], 50)
        self.assertLess(old["eval_QB"], 80)


class ScoutingPrecision(unittest.TestCase):
    """Un bon scout évalue mieux le niveau actuel (par poste) ET le potentiel (note séparée)."""

    def run_eval(self, scouts, n=400):
        attrs = pd.DataFrame({"Attribute": ["awareness", "speed"], "Category": ["mental", "physical"]})
        df = pd.DataFrame({"player_id": [f"P{i}" for i in range(n)], "awareness": 60.0, "speed": 60.0})
        pot = df.set_index("player_id").copy()
        pot[["awareness", "speed"]] = 80.0
        z = scouting.team_normals("T", df["player_id"], 2)
        weights = pd.Series({"awareness": 0.5, "speed": 0.5})
        np.random.seed(0)
        return scouting.perceived_values("QB", df, pot, weights, scouts, attrs, z)

    def test_a_better_position_scout_has_smaller_errors_on_the_current_grade(self):
        weak = self.run_eval({"QB_mental": 1, "QB_physical": 1, "potential": 4})[0]
        strong = self.run_eval({"QB_mental": 6, "QB_physical": 6, "potential": 4})[0]
        self.assertGreater(weak.std(), 2 * strong.std())

    def test_potential_evaluation_is_a_separate_skill(self):
        weak = self.run_eval({"QB_mental": 4, "QB_physical": 4, "potential": 1})[1]
        strong = self.run_eval({"QB_mental": 4, "QB_physical": 4, "potential": 6})[1]
        self.assertGreater(weak.std(), 2 * strong.std())


if __name__ == "__main__":
    unittest.main()
