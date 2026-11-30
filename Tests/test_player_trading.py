"""
Tests de la valeur des joueurs en échange (Game/player_trading.py) : besoin positionnel, remplaçant, âge, contrat.
    python -m unittest Tests.test_player_trading -v
"""
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Game import player_trading as PT, team_mode as TM  # noqa: E402

REPL = {p: 65.0 for p in PT.STARTERS}


def player(pid, pos, grade, age=26, years=3, salary=3e6, ask=None):
    return {"player_id": pid, "position": pos, "grade": float(grade), "age": age, "years": years,
            "salary": salary, "ask": salary if ask is None else ask}


def qb_team(starter, backup):
    return [player("S", "QB", starter), player("B", "QB", backup)]


class ReplacementMatters(unittest.TestCase):
    def test_close_backup_makes_the_starter_cheap_to_trade(self):
        """L'exemple de départ : QB 89 avec un remplaçant à 87 coûte bien moins à céder qu'avec un remplaçant à 75."""
        close, far = qb_team(89, 87), qb_team(89, 75)
        cost_close = PT.trade_delta(close, [], [close[0]], REPL)["given"]
        cost_far = PT.trade_delta(far, [], [far[0]], REPL)["given"]
        self.assertGreater(cost_far, 2 * cost_close)

    def test_losing_a_player_never_helps_and_adding_never_hurts(self):
        rng = np.random.default_rng(0)
        for _ in range(200):
            roster = [player(f"P{i}", "WR", rng.uniform(60, 95)) for i in range(rng.integers(2, 8))]
            extra = player("X", "WR", rng.uniform(60, 95))
            self.assertGreaterEqual(PT.trade_delta(roster, [extra], [], REPL)["delta"], -1e-9)
            self.assertLessEqual(PT.trade_delta(roster, [], [roster[0]], REPL)["delta"], 1e-9)

    def test_a_player_below_the_depth_chart_is_worth_nothing(self):
        roster = [player(f"W{i}", "WR", g) for i, g in enumerate([90, 88, 86, 84])]
        scrub = player("X", "WR", 70)
        self.assertAlmostEqual(PT.trade_delta(roster, [scrub], [], REPL)["delta"], 0.0)

    def test_a_player_is_worth_more_to_the_team_that_needs_him(self):
        star = player("Q", "QB", 89)
        needy, stacked = qb_team(70, 68), qb_team(92, 90)
        need_gain = PT.trade_delta(needy, [star], [], REPL)["delta"]
        stacked_gain = PT.trade_delta(stacked, [star], [], REPL)["delta"]
        self.assertGreater(need_gain, 10 * max(stacked_gain, 1.0))

    def test_two_incoming_qbs_only_the_best_counts_as_starter(self):
        roster = qb_team(80, 70)
        a, b = player("A", "QB", 90), player("B2", "QB", 89)
        one = PT.trade_delta(roster, [a], [], REPL)["delta"]
        both = PT.trade_delta(roster, [a, b], [], REPL)["delta"]
        self.assertLess(both - one, 0.5 * one)        # le deuxième QB n'est qu'un bon remplaçant

    def test_position_importance(self):
        qb_roster, k_roster = qb_team(80, 70), [player("K1", "K", 80), player("K2", "K", 70)]
        qb_gain = PT.trade_delta(qb_roster, [player("N", "QB", 90)], [], REPL)["delta"]
        k_gain = PT.trade_delta(k_roster, [player("N", "K", 90)], [], REPL)["delta"]
        self.assertGreater(qb_gain, 3 * k_gain)


class AgeAndContract(unittest.TestCase):
    def test_older_players_are_worth_less(self):
        roster = qb_team(75, 70)
        young = PT.trade_delta(roster, [player("Y", "QB", 88, age=25)], [], REPL)["delta"]
        old = PT.trade_delta(roster, [player("O", "QB", 88, age=33)], [], REPL)["delta"]
        self.assertGreater(young, old)

    def test_longer_contract_is_worth_more(self):
        roster = qb_team(75, 70)
        short = PT.trade_delta(roster, [player("S1", "QB", 88, years=1)], [], REPL)["delta"]
        long_ = PT.trade_delta(roster, [player("L1", "QB", 88, years=4)], [], REPL)["delta"]
        self.assertGreater(long_, short)

    def test_overpaid_players_are_worth_less_than_bargains(self):
        roster = qb_team(75, 70)
        bargain = PT.trade_delta(roster, [player("B1", "QB", 88, salary=5e6, ask=15e6)], [], REPL)["delta"]
        overpaid = PT.trade_delta(roster, [player("O1", "QB", 88, salary=25e6, ask=15e6)], [], REPL)["delta"]
        self.assertGreater(bargain, overpaid)


class AiAcceptance(unittest.TestCase):
    def test_even_swap_is_refused(self):
        a, b = player("A", "RB", 85), player("B", "RB", 85)
        roster = [a, player("R2", "RB", 80), player("R3", "RB", 70)]
        self.assertFalse(PT.ai_accepts(PT.trade_delta(roster, [b], [a], REPL)))

    def test_ai_gives_its_surplus_player_for_a_fair_price(self):
        """Un remplaçant presque aussi bon : l'IA le cède contre peu ; sans remplaçant, elle refuse le même prix."""
        pick_value = 900.0
        for backup, expect in ((87, True), (60, False)):
            roster = qb_team(89, backup)
            res = PT.trade_delta(roster, [], [roster[0]], REPL, pick_in=pick_value)
            self.assertEqual(PT.ai_accepts(res), expect, f"remplaçant {backup}")

    def test_accepted_trades_always_leave_the_ai_ahead(self):
        rng = np.random.default_rng(5)
        accepted = 0
        for _ in range(500):
            roster = [player(f"P{i}", "DL", rng.uniform(60, 95), age=int(rng.integers(22, 34)), years=int(rng.integers(1, 5)),
                             salary=rng.uniform(1e6, 15e6), ask=rng.uniform(1e6, 15e6)) for i in range(6)]
            give = [roster[int(rng.integers(0, 6))]]
            get = [player("X", "DL", rng.uniform(60, 95), salary=rng.uniform(1e6, 15e6), ask=rng.uniform(1e6, 15e6))]
            res = PT.trade_delta(roster, get, give, REPL, pick_in=float(rng.uniform(0, 600)))
            if PT.ai_accepts(res):
                accepted += 1
                self.assertGreaterEqual(res["delta"], PT.AI_MIN_GAIN)
                self.assertGreaterEqual(res["received"], res["given"])
        self.assertGreater(accepted, 20)      # le test n'est pas vide


class ExpiringContracts(unittest.TestCase):
    """Dernière année de contrat et refus de prolonger : l'équipe est plus encline à échanger son joueur."""

    def roster(self, refuses, years=1):
        star = player("S", "QB", 89, years=years)
        star["refuses"] = refuses
        return [star, player("B", "QB", 80)]

    def test_a_player_who_refuses_to_extend_costs_less_to_trade(self):
        stay = self.roster(False)
        leave = self.roster(True)
        cost_stay = PT.trade_delta(stay, [], [stay[0]], REPL)["given"]
        cost_leave = PT.trade_delta(leave, [], [leave[0]], REPL)["given"]
        self.assertAlmostEqual(cost_leave, PT.REFUSAL_LOSS_FACTOR * cost_stay, places=6)

    def test_the_team_accepts_a_lower_offer_for_a_player_who_will_walk(self):
        """Le même pick suffit pour le joueur qui refuse de prolonger, pas pour celui qui reste."""
        found = False
        for pick_value in range(100, 2000, 25):
            stay, leave = self.roster(False), self.roster(True)
            a = PT.ai_accepts(PT.trade_delta(stay, [], [stay[0]], REPL, pick_in=float(pick_value)))
            b = PT.ai_accepts(PT.trade_delta(leave, [], [leave[0]], REPL, pick_in=float(pick_value)))
            self.assertTrue(b or not a)                       # jamais l'inverse
            found = found or (b and not a)
        self.assertTrue(found)

    def test_refusal_only_matters_for_the_outgoing_player(self):
        roster = [player("X", "WR", 80), player("Y", "WR", 75), player("Z", "WR", 70), player("W", "WR", 65)]
        newcomer = player("N", "WR", 90)
        newcomer["refuses"] = True
        plain = player("N", "WR", 90)
        self.assertAlmostEqual(PT.trade_delta(roster, [newcomer], [], REPL)["delta"], PT.trade_delta(roster, [plain], [], REPL)["delta"])

    def test_the_flag_is_ignored_when_there_is_nothing_to_lose(self):
        bench = [player("S", "QB", 89), player("B", "QB", 89)]
        bench[1]["refuses"] = True
        self.assertAlmostEqual(PT.trade_delta(bench, [], [bench[1]], REPL)["given"],
                               PT.REFUSAL_LOSS_FACTOR * PT.trade_delta([dict(p, refuses=False) for p in bench], [], [dict(bench[1], refuses=False)], REPL)["given"])


class PayableLimit(unittest.TestCase):
    """Offre maximale en picks qu'une équipe peut faire pour un joueur tout en acceptant elle-même l'échange."""

    def test_limit_is_the_exact_acceptance_boundary(self):
        roster = [player("A", "WR", 70), player("B", "WR", 68), player("C", "WR", 66)]
        newcomer = player("N", "WR", 90, age=24, years=4)
        for mode in ("balanced", "win_now", "rebuild"):
            v0 = PT.trade_delta(roster, [newcomer], [], REPL, mode=mode)["delta"]
            limit = PT.payable_limit(v0, TM.pick_multiplier(mode))
            self.assertGreater(limit, 0)
            inside = PT.trade_delta(roster, [newcomer], [], REPL, pick_out=limit * 0.999, mode=mode)
            outside = PT.trade_delta(roster, [newcomer], [], REPL, pick_out=limit * 1.02, mode=mode)
            self.assertTrue(PT.ai_accepts(inside), mode)
            self.assertFalse(PT.ai_accepts(outside), mode)

    def test_no_limit_for_a_worthless_asset(self):
        self.assertEqual(PT.payable_limit(10.0), 0.0)
        self.assertEqual(PT.payable_limit(-50.0), 0.0)


class ReplacementLevel(unittest.TestCase):
    def test_uses_top_three_free_agents(self):
        out = PT.replacement_levels({"QB": [70, 68, 66, 40], "K": []})
        self.assertAlmostEqual(out["QB"], 68.0)
        self.assertEqual(out["K"], PT.DEFAULT_REPLACEMENT)



class LeagueBlock(unittest.TestCase):
    MIN = 1_000_000

    def player(self, **kw):
        base = {"position": "WR", "age": 26, "years": 3, "salary": 5_000_000, "ask": 5_000_000, "refuses": False,
                "injured_weeks": 0, "locked": False}
        return {**base, **kw}

    def test_refusal_to_extend_makes_a_player_available(self):
        self.assertIn("refuses", PT.block_reasons(self.player(refuses=True, years=1), 0, "balanced", 0.8, self.MIN))

    def test_first_backup_with_value_is_surplus_but_a_starter_is_not(self):
        self.assertIn("surplus", PT.block_reasons(self.player(), 3, "balanced", 0.8, self.MIN))      # 4e WR (3 titulaires)
        self.assertEqual(PT.block_reasons(self.player(), 0, "balanced", 0.8, self.MIN), [])
        self.assertEqual(PT.block_reasons(self.player(), 6, "balanced", 0.8, self.MIN), [])          # fond de banc

    def test_rebuilding_team_sells_veterans_win_now_sells_young_backups(self):
        self.assertIn("rebuild", PT.block_reasons(self.player(age=31), 0, "rebuild", 0.8, self.MIN))
        self.assertNotIn("rebuild", PT.block_reasons(self.player(age=31), 0, "win_now", 0.8, self.MIN))
        self.assertIn("win_now_young", PT.block_reasons(self.player(age=23), 4, "win_now", 0.8, self.MIN))

    def test_cap_pressure_targets_overpaid_players_and_long_injuries_count(self):
        overpaid = self.player(salary=9_000_000, ask=5_000_000)
        self.assertIn("cap", PT.block_reasons(overpaid, 0, "balanced", 0.99, self.MIN))
        self.assertNotIn("cap", PT.block_reasons(overpaid, 0, "balanced", 0.80, self.MIN))
        self.assertIn("injured", PT.block_reasons(self.player(injured_weeks=8), 0, "balanced", 0.8, self.MIN))

    def test_locked_players_are_never_available(self):
        self.assertEqual(PT.block_reasons(self.player(refuses=True, locked=True), 0, "rebuild", 1.0, self.MIN), [])

if __name__ == "__main__":
    unittest.main()
