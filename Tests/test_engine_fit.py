import unittest

import pandas as pd

from Teams import engine_fit, gm_model
from Teams.scouting import team_weights


def _philo(position):
    return pd.DataFrame({position: ["Balanced"]})


class EngineWeights(unittest.TestCase):
    def test_the_weights_of_each_position_sum_to_one(self):
        weights = engine_fit.engine_weights()
        self.assertTrue(weights)
        for pos, w in weights.items():
            self.assertAlmostEqual(sum(w.values()), 1.0, places=2, msg=pos)
            self.assertTrue(all(v > 0 for v in w.values()))

    def test_the_engine_rewards_the_run_block_of_linemen_more_than_the_grade_does(self):
        w = pd.read_csv("Players/Players_weights.csv", sep=";")
        cols = list(w.columns)
        grade = team_weights("OL", _philo("OL"), w, cols)
        engine = team_weights("OL", _philo("OL"), w, cols, fit=1.0)
        self.assertGreater(engine["run_block_strength"], grade["run_block_strength"])
        self.assertAlmostEqual(engine.sum(), 1.0)

    def test_without_fit_the_weights_do_not_change(self):
        w = pd.read_csv("Players/Players_weights.csv", sep=";")
        cols = list(w.columns)
        pd.testing.assert_series_equal(team_weights("DL", _philo("DL"), w, cols), team_weights("DL", _philo("DL"), w, cols, fit=0.0))

    def test_a_position_without_engine_weights_keeps_the_grade_weights(self):
        w = pd.read_csv("Players/Players_weights.csv", sep=";")
        cols = list(w.columns)
        pd.testing.assert_series_equal(team_weights("K", _philo("K"), w, cols), team_weights("K", _philo("K"), w, cols, fit=0.8))


class GmEye(unittest.TestCase):
    def test_a_better_eye_follows_the_engine_more_and_misreads_it_less(self):
        shares = [gm_model.fit_share({"evaluation": e}) for e in (10, 25, 40, 55, 70, 80, 95)]
        errors = [gm_model.eye_error({"evaluation": e}) for e in (10, 25, 40, 55, 70, 80, 95)]
        self.assertAlmostEqual(shares[0], gm_model.FIT_MIN)
        self.assertEqual(shares, sorted(shares))
        self.assertAlmostEqual(shares[-1], gm_model.FIT_MAX)
        self.assertEqual(errors, sorted(errors, reverse=True))
        self.assertAlmostEqual(errors[0], gm_model.ERR_MAX)
        self.assertAlmostEqual(errors[-1], gm_model.ERR_MIN)

    def test_every_gm_misreads_the_engine_in_his_own_stable_way(self):
        engine = engine_fit.engine_weights()["OL"]
        weak_a, weak_b = engine_fit.Eye(0.3, 0.7, "GM-A"), engine_fit.Eye(0.3, 0.7, "GM-B")
        a1, a2, b = engine_fit.perceived_engine("OL", weak_a), engine_fit.perceived_engine("OL", weak_a), engine_fit.perceived_engine("OL", weak_b)
        self.assertEqual(a1, a2)
        self.assertNotEqual(a1, b)
        self.assertAlmostEqual(sum(a1.values()), 1.0)
        gap = lambda p: sum(abs(p[k] - engine[k]) for k in engine)      # noqa: E731
        sharp = engine_fit.perceived_engine("OL", engine_fit.Eye(0.75, 0.1, "GM-A"))
        self.assertLess(gap(sharp), gap(a1))
        self.assertEqual(engine_fit.perceived_engine("OL", engine_fit.Eye(0.5, 0.0, "GM-A")), engine)

    def test_a_gm_object_survives_a_process_pool(self):
        import pickle
        eye = pickle.loads(pickle.dumps(engine_fit.Eye(0.4, 0.5, "GM-Z")))
        self.assertAlmostEqual(float(eye), 0.4)
        self.assertEqual((eye.sigma, eye.key), (0.5, "GM-Z"))

    def test_a_gm_without_the_column_gets_a_stable_value(self):
        a = gm_model.evaluation({"gm_id": "GM-ABC12"})
        self.assertEqual(a, gm_model.evaluation({"gm_id": "GM-ABC12"}))
        self.assertTrue(10 <= a <= 95)
        self.assertEqual(gm_model.evaluation({"gm_id": "GM-X", "evaluation": float("nan")}), gm_model.evaluation({"gm_id": "GM-X"}))

    def test_new_gms_have_an_eye_spread_around_the_average(self):
        import numpy as np
        rng = np.random.default_rng(3)
        eyes = [gm_model.generate_gm(rng, "n", f"GM-{i}")["evaluation"] for i in range(400)]
        self.assertTrue(45 < sum(eyes) / len(eyes) < 65)
        self.assertTrue(min(eyes) < 30 and max(eyes) > 80)

    def test_a_good_gm_values_a_player_who_wins_games_above_a_player_who_only_grades_well(self):
        w = pd.read_csv("Players/Players_weights.csv", sep=";")
        cols = list(w.columns)
        plain, keen = team_weights("OL", _philo("OL"), w, cols, 0.0), team_weights("OL", _philo("OL"), w, cols, 0.8)
        grader = pd.Series({"pass_block_footwork": 95, "pass_block_strenght": 95, "run_block_footwork": 70, "run_block_strength": 70, "size": 95})
        winner = pd.Series({"pass_block_footwork": 70, "pass_block_strenght": 70, "run_block_footwork": 95, "run_block_strength": 95, "size": 70})
        value = lambda weights, p: sum(weights.get(a, 0.0) * v for a, v in p.items())      # noqa: E731
        self.assertGreater(value(keen, winner) - value(keen, grader), value(plain, winner) - value(plain, grader))


if __name__ == "__main__":
    unittest.main()


class UserTeam(unittest.TestCase):
    def test_the_team_you_run_as_gm_gets_no_eye_of_an_ai_gm(self):
        import os
        import tempfile
        gms = pd.DataFrame({"gm_id": ["GM-A", "GM-B"], "Team": ["Bills", "Jets"], "evaluation": [90, 90]})
        old = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "Teams"))
            gms.to_csv(os.path.join(tmp, "Teams", "gms.csv"), index=False)
            try:
                os.chdir(tmp)
                fits = engine_fit.team_fits()
                self.assertGreater(fits["Bills"], 0.5)
                self.assertNotIn("Bills", engine_fit.team_fits(exempt="Bills"))
                self.assertIn("Jets", engine_fit.team_fits(exempt="Bills"))
            finally:
                os.chdir(old)

    def test_user_team_follows_the_mode(self):
        from unittest import mock
        from Game import core
        with mock.patch.object(core, "load_save", return_value={"team": "Bills", "mode": "gm"}):
            self.assertEqual(engine_fit.user_team(), "Bills")
        with mock.patch.object(core, "load_save", return_value={"team": "Bills", "mode": "coach"}):
            self.assertIsNone(engine_fit.user_team())
        with mock.patch.object(core, "load_save", return_value={"team": None}):
            self.assertIsNone(engine_fit.user_team())
