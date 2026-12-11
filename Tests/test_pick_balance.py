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


class Scarcity(unittest.TestCase):
    @staticmethod
    def capital(counts):
        rows = []
        for team, n in counts.items():
            rows += [{"Team": team, "Owner": team, "Value": 10.0}] * n
        return pd.DataFrame(rows)

    def test_no_malus_for_a_team_with_enough_picks(self):
        dc = self.capital({"A": 21, "B": 21, "C": 21})
        self.assertEqual(T.scarcity_multiplier(dc, "A"), 1.0)
        self.assertEqual(T.scarcity_multiplier(dc, "A", giving=1), 1.0)         # 20 sur une moyenne de 21 : encore confortable (seuil à 95 %)

    def test_malus_grows_as_the_team_runs_out_of_picks_and_is_capped(self):
        dc = self.capital({"A": 17, "B": 25, "C": 25})                            # moyenne 22,3 ; A à 76 %
        self.assertEqual(T.scarcity_multiplier(dc, "A"), 1.0)                     # rien cédé (ou échange à nombre égal) : pas de malus
        m = T.scarcity_multiplier(dc, "A", giving=1)
        self.assertGreater(m, 1.0)
        self.assertGreater(T.scarcity_multiplier(dc, "A", giving=2), m)
        self.assertLessEqual(T.scarcity_multiplier(dc, "A", giving=2), T.PICK_SCARCITY_CAP)

    def test_a_team_never_goes_below_14_picks_over_three_seasons(self):
        dc = self.capital({"A": 15, "B": 24, "C": 24, "D": 21})                   # moyenne 21
        self.assertLess(T.scarcity_multiplier(dc, "A", giving=1), T.PICK_FORBIDDEN)      # 14 picks : permis (mais cher)
        self.assertEqual(T.scarcity_multiplier(dc, "A", giving=2), T.PICK_FORBIDDEN)     # 13 picks : interdit
        self.assertEqual(T._scarcity(14, 1, 21.0), T.PICK_FORBIDDEN)
        self.assertLess(T._scarcity(15, 1, 21.0), T.PICK_FORBIDDEN)


class Glut(unittest.TestCase):
    def test_hoarder_is_less_keen_on_more_picks(self):
        dc = Scarcity.capital({"A": 30, "B": 10, "C": 10})                        # moyenne 16,7 ; A à 1,8x
        self.assertEqual(T.glut_multiplier(dc, "B", receiving=2), 1.0)
        self.assertGreater(T.glut_multiplier(dc, "A", receiving=3), 1.0)
        self.assertLessEqual(T.glut_multiplier(dc, "A", receiving=40), T.PICK_HOARD_CAP)

    def test_malus_grows_exponentially(self):
        dc = Scarcity.capital({"A": 40, "B": 10, "C": 10})
        a, b = T.glut_multiplier(dc, "B", receiving=14), T.glut_multiplier(dc, "B", receiving=20)
        self.assertGreater(b / a, a)                                              # le malus accélère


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


class Retention(unittest.TestCase):
    def test_no_malus_above_70_percent_kept_then_exponential(self):
        def cap(kept):
            rows = [{"Team": "A", "Owner": "A"}] * kept + [{"Team": "A", "Owner": "B"}] * (10 - kept) + [{"Team": "B", "Owner": "B"}] * 10
            return pd.DataFrame(rows)
        self.assertEqual(T.retention_multiplier(cap(10), "A"), 1.0)
        self.assertEqual(T.retention_multiplier(cap(7), "A"), 1.0)
        m6, m5, m3 = (T.retention_multiplier(cap(k), "A") for k in (6, 5, 3))
        self.assertTrue(1.0 < m6 < m5 < m3)
        self.assertLessEqual(T.retention_multiplier(cap(0), "A"), T.RETAIN_CAP)
        self.assertGreater(T.retention_multiplier(cap(7), "A", giving_own=1), 1.0)


class TierBands(unittest.TestCase):
    def test_multipliers_only_outside_the_band(self):
        lo, hi = T.TIER_BANDS[1]
        self.assertEqual(T.tier_multipliers(lo, 1), (1.0, 1.0))
        self.assertEqual(T.tier_multipliers(hi, 1), (1.0, 1.0))
        self.assertGreater(T.tier_multipliers(lo - 1, 1)[0], 1.5)               # ne garder qu'un 1er tour : permis, mais cher
        self.assertLess(T.tier_multipliers(lo - 1, 1)[0], 3.0)
        self.assertGreaterEqual(T.tier_multipliers(0, 1)[0], T.TIER_FORBIDDEN)  # zéro : interdit
        self.assertGreater(T.tier_multipliers(hi + 1, 1)[1], 5.0)               # un 5e 1er tour ne l'intéresse presque plus

    def test_tier_count(self):
        dc = pd.DataFrame({"Team": ["A", "A", "B"], "Owner": ["A", "B", "B"], "Round": [1, 1, 1], "Year": [2027, 2028, 2027]})
        self.assertEqual(T.tier_count(dc, "B", 1), 2)
        self.assertEqual(T.tier_count(dc, "A", 2), 0)
