import os
import tempfile
import unittest

import pandas as pd

from Draft import clock
from Game import initial_league as IL


class SnakeOrder(unittest.TestCase):
    teams = [f"T{i}" for i in range(8)]

    def test_53_rounds_snake_with_consecutive_picks(self):
        order = IL.snake_order(self.teams, 2026)
        self.assertEqual(len(order), 53 * 8)
        self.assertEqual(list(order["Pick"]), list(range(1, 53 * 8 + 1)))
        r1 = list(order[order["Round"] == 1]["Teams"])
        r2 = list(order[order["Round"] == 2]["Teams"])
        self.assertEqual(r2, r1[::-1])                          # serpentin
        self.assertEqual(sorted(r1), sorted(self.teams))
        self.assertEqual(list(IL.snake_order(self.teams, 2026)["Teams"]), list(order["Teams"]))      # déterministe

    def test_capital_gives_every_team_its_own_picks(self):
        order = IL.snake_order(self.teams, 2026, rounds=3)
        old = pd.DataFrame({"Team": ["T0", "T1"], "Round": [1, 1], "Year": [2027, 2027], "Owner": ["T1", "T0"], "Pick": [1000, 1000], "Value": [1.0, 1.0]})
        cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "Draft"))
            pd.DataFrame({"Pick": range(1, 200), "Value": [10.0] * 199}).to_csv(os.path.join(d, "Draft", "picks_value.csv"), index=False)
            os.chdir(d)
            try:
                cap = IL.build_capital(order, old, 2026, self.teams)
            finally:
                os.chdir(cwd)
        cur = cap[cap["Year"] == 2026]
        self.assertEqual(len(cur), 3 * 8)
        self.assertTrue((cur["Owner"] == cur["Team"]).all())
        fut = cap[cap["Year"] == 2027]
        self.assertTrue((fut["Owner"] == fut["Team"]).all())      # picks futurs remis à plat


class ShortClock(unittest.TestCase):
    def test_initial_draft_uses_a_short_clock(self):
        import numpy as np
        ev = clock.schedule(np.random.default_rng(1), 30, True, limit=1.5)
        self.assertEqual(ev["limit"], 1.5)
        self.assertEqual(clock.schedule(np.random.default_rng(1), 1, True)["limit"], 10.0)


if __name__ == "__main__":
    unittest.main()
