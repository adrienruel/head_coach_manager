"""
Tests du propriétaire et de la carrière (Game/career.py).
    python -m unittest Tests.test_career -v
"""
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Game import career as C  # noqa: E402


class Objective(unittest.TestCase):
    def test_stronger_teams_are_expected_to_win_more(self):
        values = [C.expected_wins(p) for p in np.linspace(0, 1, 11)]
        self.assertTrue(all(a <= b for a, b in zip(values, values[1:])))
        self.assertTrue(4 <= values[0] <= 6)
        self.assertTrue(12.5 <= values[-1] <= 14)


class Patience(unittest.TestCase):
    def test_beating_expectations_raises_patience_and_missing_them_lowers_it(self):
        good = C.update_patience(60, 12, 8, "Éliminé au Wild Card")
        bad = C.update_patience(60, 3, 8, "Non qualifié")
        self.assertGreater(good, 60)
        self.assertLess(bad, 60)

    def test_a_title_is_worth_a_lot_even_with_average_wins(self):
        self.assertGreater(C.update_patience(50, 9, 9, "Champion") - 50, 20)

    def test_playoff_stage_bonus_is_monotonic(self):
        deltas = [C.season_delta(10, 10, stage) for stage in C.PLAYOFF_STAGES]
        self.assertEqual(deltas, sorted(deltas))

    def test_patience_is_bounded(self):
        self.assertLessEqual(C.update_patience(99, 16, 5, "Champion"), 100)
        self.assertGreaterEqual(C.update_patience(1, 0, 13, "Non qualifié"), 0)

    def test_a_terrible_season_from_a_normal_start_gets_you_fired_but_one_bad_year_does_not(self):
        self.assertFalse(C.is_fired(C.update_patience(70, 5, 8, "Non qualifié")))
        p = C.START_PATIENCE
        for _ in range(3):                                                    # trois saisons catastrophiques de suite
            p = C.update_patience(p, 2, 9, "Non qualifié")
        self.assertTrue(C.is_fired(p))

    def test_patience_drifts_back_toward_neutral(self):
        self.assertLess(C.update_patience(95, 8, 8, "Non qualifié"), 95)
        self.assertGreater(C.update_patience(10, 8, 8, "Non qualifié"), 10)

    def test_verdict_labels(self):
        self.assertEqual(C.verdict(90), "Confiance totale")
        self.assertEqual(C.verdict(60), "Confiance")
        self.assertEqual(C.verdict(40), "Sous surveillance")
        self.assertEqual(C.verdict(25), "Sur la sellette")
        self.assertEqual(C.verdict(10), "Licencié")


class Stages(unittest.TestCase):
    def test_stages(self):
        self.assertEqual(C.playoff_stage(False, 0), "Non qualifié")
        self.assertEqual(C.playoff_stage(True, 0), "Éliminé au Wild Card")
        self.assertEqual(C.playoff_stage(True, 1), "Éliminé en Divisional")
        self.assertEqual(C.playoff_stage(True, 2), "Éliminé en finale de conférence")
        self.assertEqual(C.playoff_stage(True, 3, lost_final=True), "Finaliste du Super Bowl")
        self.assertEqual(C.playoff_stage(True, 3, champion=True), "Champion")


class JobsAndHistory(unittest.TestCase):
    def test_job_offers_come_from_weak_teams_and_exclude_the_current_one(self):
        wins = {f"T{i}": i for i in range(32)}
        offers = C.job_offers(wins, "T0", np.random.default_rng(0))
        self.assertEqual(len(offers), 3)
        self.assertNotIn("T0", offers)
        self.assertTrue(all(int(t[1:]) <= 12 for t in offers))

    def test_career_summary(self):
        hist = [{"year": 2028, "team": "A", "wins": 10, "losses": 7, "stage": "Éliminé au Wild Card"},
                {"year": 2029, "team": "A", "wins": 13, "losses": 4, "stage": "Champion"}]
        s = C.career_summary(hist)
        self.assertEqual((s["seasons"], s["titles"], s["wins"], s["losses"]), (2, 1, 23, 11))
        self.assertEqual(s["best"]["year"], 2029)
        self.assertEqual(C.career_summary([])["seasons"], 0)



class FinancesAndPopularity(unittest.TestCase):
    def test_popularity_follows_results_and_regresses_to_the_mean(self):
        good = C.update_popularity(50, 13, "Éliminé en Divisional")
        bad = C.update_popularity(50, 3, "Non qualifié")
        self.assertGreater(good, 55)
        self.assertLess(bad, 45)
        self.assertLess(C.update_popularity(95, 8, "Non qualifié"), 95)

    def test_profit_depends_on_revenue_popularity_and_spending(self):
        cap = 300e6
        rich = C.season_finances(cap, 80, "Champion", 0.9 * cap, 30e6)
        poor = C.season_finances(cap, 20, "Non qualifié", 1.0 * cap, 30e6)
        self.assertGreater(rich["profit"], poor["profit"])
        self.assertAlmostEqual(rich["revenue"] - rich["expenses"], rich["profit"])
        self.assertGreater(C.finance_delta(0.05 * cap, cap), 0)
        self.assertLess(C.finance_delta(-0.2 * cap, cap), 0)
        self.assertEqual(C.finance_delta(10 * cap, cap), 6.0)

    def test_popularity_nudges_patience_and_budget(self):
        self.assertGreater(C.popularity_delta(90), 0)
        self.assertLess(C.popularity_delta(10), 0)
        self.assertGreater(C.staff_budget_multiplier(100), C.staff_budget_multiplier(0))


class OwnerByModeAndScenario(unittest.TestCase):
    ARGS = dict(before=60.0, wins=10, expected=9.0, stage="Éliminé au Wild Card", profit=0.0, cap=300e6, popularity=50.0)

    def run_mode(self, mode, **over):
        args = {**self.ARGS, **over}
        return C.season_patience(args["before"], args["wins"], args["expected"], args["stage"], mode, args["profit"], args["cap"], args["popularity"], args.get("result"))

    def test_gm_cares_about_profit_and_coach_does_not(self):
        loss = -0.08 * 300e6
        gm, _ = self.run_mode("gm", profit=loss)
        coach, _ = self.run_mode("coach", profit=loss)
        both, _ = self.run_mode("gm_coach", profit=loss)
        self.assertLess(gm, both)
        self.assertGreater(coach, both)
        self.assertEqual(self.run_mode("coach", profit=loss)[1]["finance"], 0.0)

    def test_coach_is_judged_harder_on_wins_than_a_gm(self):
        good_coach, _ = self.run_mode("coach", wins=14, stage="Champion")
        good_gm, _ = self.run_mode("gm", wins=14, stage="Champion")
        bad_coach, _ = self.run_mode("coach", wins=3, stage="Non qualifié")
        bad_gm, _ = self.run_mode("gm", wins=3, stage="Non qualifié")
        self.assertGreater(good_coach, good_gm)
        self.assertLess(bad_coach, bad_gm)

    def test_scenario_outcome_moves_the_patience_once(self):
        base, _ = self.run_mode("gm_coach")
        won, d = self.run_mode("gm_coach", result="won")
        lost, _ = self.run_mode("gm_coach", result="lost")
        self.assertGreater(won, base)
        self.assertLess(lost, base)
        self.assertEqual(d["scenario"], C.SCENARIO_WON_BONUS)

    def test_every_mode_has_an_objective_text(self):
        for mode in ("gm", "coach", "gm_coach"):
            self.assertTrue(C.MODE_OBJECTIVES[mode])

if __name__ == "__main__":
    unittest.main()
