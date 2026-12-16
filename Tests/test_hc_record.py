"""Licenciement des head coachs IA : stagnation sans playoffs, pression win now, crédit playoffs, usure."""
import os
import sys
import unittest

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from Coaches import hc_record as H  # noqa: E402


def rows(*seasons):
    """seasons : (victoires, playoffs, victoires en playoffs), de la plus récente à la plus ancienne."""
    return pd.DataFrame([{"Team": "A", "Coach": "C", "Year": 2030 - i, "Wins": w, "Playoffs": p, "PlayoffWins": pw} for i, (w, p, pw) in enumerate(seasons)])


class Firing(unittest.TestCase):
    def test_ten_wins_but_no_playoff_win_over_four_seasons(self):
        r = rows((10, 1, 0), (10, 1, 0), (10, 1, 0), (10, 1, 0))
        self.assertGreater(H.firing_prob(0.02, r, False), 0.25)

    def test_same_wins_with_playoff_success_is_safe(self):
        r = rows((10, 1, 2), (10, 1, 0), (10, 1, 0), (10, 1, 0))
        self.assertLess(H.firing_prob(0.02, r, False), 0.05)

    def test_win_now_pressure(self):
        r = rows((10, 1, 0), (11, 1, 1))
        self.assertGreater(H.firing_prob(0.02, r, True), H.firing_prob(0.02, r, False) + 0.05)
        missed = rows((9, 0, 0))
        self.assertGreater(H.firing_prob(0.05, missed, True), 0.15)

    def test_conference_final_protects(self):
        r = rows((12, 1, 2), (12, 1, 0))
        self.assertLess(H.firing_prob(0.1, r, True), 0.1)

    def test_long_tenure_wears(self):
        r = rows(*[(12, 1, 1)] * 14)
        self.assertGreater(H.firing_prob(0.01, r, False), 0.1)

    def test_no_history_keeps_base(self):
        self.assertEqual(H.firing_prob(0.3, rows(), False), 0.3)

    def test_playoff_wins_from_files(self):
        import tempfile
        d = tempfile.mkdtemp()
        pd.DataFrame({"Home": ["A"], "Away": ["B"], "Home_Score": [20], "Away_Score": [10]}).to_csv(os.path.join(d, "wildcard_round_results.csv"), index=False)
        pd.DataFrame({"Home": ["A"], "Away": ["C"], "Home_Score": [7], "Away_Score": [10]}).to_csv(os.path.join(d, "divisional_round_results.csv"), index=False)
        w, reached = H.playoff_wins(d)
        self.assertEqual(w, {"A": 1, "C": 1})
        self.assertEqual(reached["A"], 2)
        self.assertEqual(reached["B"], 1)


if __name__ == "__main__":
    unittest.main()
