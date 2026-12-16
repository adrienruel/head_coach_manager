"""Patience des propriétaires IA : même formule que la vôtre, attente de playoffs, probabilité de renvoi, remise à zéro."""
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from Game import ai_owner as A, career  # noqa: E402


class AIOwner(unittest.TestCase):
    def setUp(self):
        self.old = os.getcwd()
        self.tmp = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.tmp, "Teams"))
        os.chdir(self.tmp)
        self.addCleanup(lambda: (os.chdir(self.old), shutil.rmtree(self.tmp, ignore_errors=True)))

    def run_year(self, year, wins, stage, pct=0.8, phil=None):
        return A.update_season(year, "User", strength={"A": pct, "B": 0.3}, stages={"A": stage, "B": career.PLAYOFF_STAGES[0]}, wins={"A": wins, "B": 5, "User": 9},
                               philosophy={"A": phil} if phil else {})

    def test_user_team_ignored_and_idempotent(self):
        df = self.run_year(2030, 12, "Eliminated in Divisional")
        self.assertEqual(set(df["Team"]), {"A", "B"})
        again = self.run_year(2030, 3, "Did not qualify")
        self.assertEqual(float(again.set_index("Team").loc["A", "hc"]), float(df.set_index("Team").loc["A", "hc"]))

    def test_no_playoff_win_hurts_even_with_good_record(self):
        good = self.run_year(2030, 12, "Eliminated in Divisional").set_index("Team").loc["A", "hc"]
        os.remove(A.PATH)
        stuck = self.run_year(2030, 12, "Did not qualify").set_index("Team").loc["A", "hc"]
        self.assertGreater(good, stuck + 10)

    def test_four_seasons_without_playoff_win_become_fireable(self):
        for y in range(2030, 2034):
            self.run_year(y, 10, "Eliminated in Wild Card", pct=0.85, phil="Value_Now")
        self.assertGreater(A.probability("A", "hc"), 0.2)

    def test_fire_probability_monotone_and_gm_more_patient(self):
        self.assertLess(A.fire_probability(80, "hc"), A.fire_probability(40, "hc"))
        self.assertLess(A.fire_probability(45, "gm"), A.fire_probability(45, "hc"))
        self.assertAlmostEqual(A.fire_probability(10, "hc"), A.FIRE_MAX)

    def test_reset_after_firing(self):
        for y in range(2030, 2033):
            self.run_year(y, 3, "Did not qualify")
        A.reset(["A"], "hc")
        row = A.load().set_index("Team").loc["A"]
        self.assertEqual(row["hc"], A.NEW_HIRE_PATIENCE)
        self.assertEqual(row["hc_years"], 0)
        self.assertNotEqual(row["gm"], A.NEW_HIRE_PATIENCE)

    def test_missing_team_gives_none(self):
        self.assertIsNone(A.probability("Z", "hc"))


if __name__ == "__main__":
    unittest.main()
