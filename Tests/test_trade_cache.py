"""Contexte d'échange : les picks d'une équipe sont mis en cache et leur valeur totale se calcule en une passe, sans changer les résultats."""
import os
import sys
import unittest

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Draft import trading  # noqa: E402
from Game import trade_api  # noqa: E402


def context(on_clock=None):
    teams = ["A", "B", "C"]
    rows = []
    for year in (2030, 2031):
        for rnd in (1, 2, 3):
            for i, t in enumerate(teams):
                rows.append({"Year": year, "Round": rnd, "Pick": (rnd - 1) * 3 + i + 1, "Team": t, "Owner": teams[(i + rnd) % 3], "Value": 100.0 / rnd + i + 0.5})
    ctx = object.__new__(trade_api.TradeContext)
    ctx.capital, ctx.save, ctx.on_clock, ctx.trading, ctx.teams = pd.DataFrame(rows), {"year": 2030, "team": "A"}, on_clock, trading, teams
    ctx._picks_cache, ctx._capital_keys = {}, None
    return ctx


class PickCache(unittest.TestCase):
    def test_total_value_matches_the_sum_of_each_team_picks(self):
        for clock in (None, 4):
            ctx = context(clock)
            owned = ctx.owned_pick_values()
            for t in ctx.teams:
                self.assertEqual(owned.get(t, 0.0), sum(p["value"] for p in ctx.picks(t)), (clock, t))

    def test_your_pick_on_the_clock_cannot_be_given_but_the_other_team_can(self):
        ctx = context(on_clock=4)
        mine = {p["key"] for p in ctx.picks("A")}
        self.assertTrue(all(not p["on_clock"] for p in ctx.picks("A")))
        self.assertTrue(any(p["on_clock"] for t in ("B", "C") for p in ctx.picks(t)))
        self.assertIsInstance(mine, set)

    def test_cached_picks_are_independent_copies(self):
        ctx = context()
        first = ctx.picks("B")
        first[0]["value"] = -1
        self.assertNotEqual(ctx.picks("B")[0]["value"], -1)
        self.assertEqual(ctx.picks("B"), ctx.picks("B"))

    def test_pick_values_use_the_cached_keys(self):
        ctx = context()
        keys = [p["key"] for p in ctx.picks("B")][:2]
        direct = float(ctx.capital[trading.pick_keys(ctx.capital).isin(keys)]["Value"].sum())
        self.assertEqual(ctx.pick_values(keys), direct)
        self.assertIsNotNone(ctx._capital_keys)


if __name__ == "__main__":
    unittest.main()
