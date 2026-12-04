"""Capital de picks des équipes IA : plafonds de concentration (Draft/trading.py, Game/trade_api.py). Données synthétiques, aucun fichier lu."""
import os
import sys
import unittest

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Draft import trading as T  # noqa: E402
from Game import trade_api  # noqa: E402


class FakeContext:
    def __init__(self, values):
        self.values = values
        self.teams = list(values)

    def picks(self, team):
        return [{"value": self.values[team]}]


class Concentration(unittest.TestCase):
    def test_rich_teams_are_those_above_the_threshold(self):
        ctx = FakeContext({"A": 60.0, "B": 1.0, "C": 1.0, "D": 1.0, "E": 1.0})          # A : 94 % du capital
        self.assertEqual(trade_api._rich_teams(ctx, ctx.teams), ["A"])
        self.assertEqual(trade_api._rich_teams(ctx, ["B", "C"]), [])
        self.assertEqual(trade_api._rich_teams(FakeContext({"A": 1.0, "B": 1.0}), ["A", "B"], threshold=0.6), [])

    def test_hoard_share_counts_current_holdings_plus_incoming(self):
        dc = pd.DataFrame({"Owner": ["A", "A", "B", "C"], "Value": [10.0, 10.0, 20.0, 20.0]})
        self.assertAlmostEqual(T.hoard_share(dc, "A"), 0.333333, places=5)
        self.assertAlmostEqual(T.hoard_share(dc, "A", 10.0), 0.5, places=5)
        self.assertEqual(T.hoard_share(dc.iloc[0:0], "A"), 0.0)


if __name__ == "__main__":
    unittest.main()
