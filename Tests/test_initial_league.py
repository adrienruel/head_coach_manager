import os
import tempfile
import unittest

import pandas as pd

from Draft import clock
from Draft.session import DraftSession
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


class SalaryCap(unittest.TestCase):
    def test_every_team_can_start_the_season_after_the_draft(self):
        from Game import economy
        floor = economy.min_salary(2026)
        cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as d:
            os.chdir(d)
            try:
                os.makedirs("Rosters")
                rows = [(0, f"A{i}", 10_000_000) for i in range(40)] + [(0, "A_min", floor)] + [(1, f"B{i}", 3_000_000) for i in range(40)]
                pd.DataFrame(rows, columns=["Team", "Player", "Offer"]).to_csv("Rosters/contracts.csv", index=False)
                save = {"year": 2026, "cap": 300_000_000}
                IL.fit_under_cap(save)
                ct = pd.read_csv("Rosters/contracts.csv")
            finally:
                os.chdir(cwd)
        total = ct.groupby("Team")["Offer"].sum()
        self.assertAlmostEqual(total[0], IL.CAP_SHARE * 300_000_000, delta=100_000)
        self.assertEqual(total[1], 120_000_000)                                   # déjà sous le plafond : rien ne change
        self.assertEqual(int(ct[ct["Player"] == "A_min"]["Offer"].iloc[0]), floor)
        self.assertTrue(save["initial_capped"])


class FullRosters(unittest.TestCase):
    """À la draft initiale, le staff bâtit 53 joueurs de zéro : les minimums par poste d'abord quand il ne reste plus assez de tours, et on ne vide pas un poste rare."""

    def session(self, picks, order, pool):
        s = DraftSession.__new__(DraftSession)
        s.initial, s.teams, s.picks = True, ["A", "B"], picks
        s.order = pd.DataFrame({"Teams": order})
        s._prospects_by_id = pd.DataFrame(pool, columns=["player_id", "position"]).set_index("player_id")
        s._limits = pd.DataFrame({"minimum": {"QB": 1, "LB": 2}, "maximum_active": {"QB": 2, "LB": 4}})
        s._have, s._counted = {"A": {}, "B": {}}, 0
        taken = {p["player_id"] for p in picks}
        free = [(i, pos) for i, pos in pool if i not in taken]
        s.board = pd.DataFrame([{"Team": t, "player_id": i, "Position": pos, "Final Grade": 90 - n} for t in "AB" for n, (i, pos) in enumerate(free)])
        return s

    POOL = [("q1", "QB"), ("q2", "QB"), ("q3", "QB"), ("q4", "QB"), ("l1", "LB"), ("l2", "LB"), ("l3", "LB"), ("l4", "LB")]

    def test_minimums_come_first_when_the_rounds_run_out(self):
        picks = [{"team": "A", "position": "QB", "player_id": "q1"}, {"team": "B", "position": "LB", "player_id": "l1"}]
        s = self.session(picks, ["A", "B", "B", "A", "A", "B"], self.POOL)
        self.assertEqual(s.staff_pick("A"), "l2")                # q2 est mieux classé, mais il reste deux tours pour deux linebackers
        self.assertEqual(s.staff_pick("B"), "q2")

    def test_a_scarce_position_is_left_to_the_others(self):
        picks = [{"team": "A", "position": p, "player_id": i} for i, p in (("l1", "LB"), ("l2", "LB"))]
        s = self.session(picks, ["A"] * 6 + ["B"] * 6, self.POOL)
        self.assertEqual(s._open_positions("A"), ["QB"])          # il reste deux linebackers, et l'autre équipe n'en a aucun


class ShortClock(unittest.TestCase):
    def test_initial_draft_uses_a_short_clock(self):
        import numpy as np
        ev = clock.schedule(np.random.default_rng(1), 30, True, limit=1.5)
        self.assertEqual(ev["limit"], 1.5)
        self.assertEqual(clock.schedule(np.random.default_rng(1), 1, True)["limit"], 10.0)


if __name__ == "__main__":
    unittest.main()
