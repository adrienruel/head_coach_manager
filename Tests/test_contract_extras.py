"""Restructuration et option de 5e année (Game/contract_extras.py)."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from Game import contract_extras as CE  # noqa: E402


class Restructure(unittest.TestCase):
    def test_total_money_is_kept_and_cap_hit_drops(self):
        salary, years = CE.restructure_terms(20_000_000, 3)
        self.assertEqual(years, 4)
        self.assertLess(salary, 20_000_000)
        self.assertAlmostEqual(salary * years, 20_000_000 * 3, delta=4_000)

    def test_only_two_to_four_years_left(self):
        self.assertIsNone(CE.restructure_terms(10_000_000, 1))
        self.assertIsNone(CE.restructure_terms(10_000_000, 5))
        self.assertIsNotNone(CE.restructure_terms(10_000_000, 4))


class FifthYearOption(unittest.TestCase):
    def test_needs_first_round_expiring_and_three_seasons(self):
        first = {"A": 2025}
        self.assertTrue(CE.option_available(first, "A", 2028, 1))
        self.assertFalse(CE.option_available(first, "A", 2027, 1))      # trop tôt
        self.assertFalse(CE.option_available(first, "A", 2028, 2))      # contrat pas fini
        self.assertFalse(CE.option_available(first, "B", 2028, 1))      # pas un 1er tour

    def test_option_is_cheaper_than_the_market_price(self):
        self.assertLess(CE.option_price(10_000_000), 10_000_000)


if __name__ == "__main__":
    unittest.main()
