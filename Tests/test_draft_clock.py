"""
Tests du chrono de draft (Draft/clock.py) et des propositions de l'IA à l'utilisateur (Draft/trading.find_proposal).
    python -m unittest Tests.test_draft_clock -v
"""
import os
import sys
import unittest

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from Draft import clock, trading as T  # noqa: E402
from Tests.test_trading import (START_YEAR, TEAMS, initial_capital, make_philosophy, set_draft_year)  # noqa: E402


class ClockSchedule(unittest.TestCase):
    def test_nfl_clock_lengths(self):
        self.assertEqual([clock.clock_limit(r) for r in range(1, 8)], [10, 7, 5, 4, 4, 4, 4])

    def test_ai_events_respect_windows_and_order(self):
        rng = np.random.default_rng(0)
        for rnd in range(1, 8):
            for _ in range(300):
                ev = clock.schedule(rng, rnd, user_on_clock=False)
                lo, hi = clock.TRADE_WINDOW
                self.assertTrue(lo <= ev["trade"] <= min(hi, 0.8 * ev["limit"]) + 1e-9, (rnd, ev))
                self.assertGreater(ev["pick"], ev["trade"])            # on ne sélectionne qu'après la fenêtre d'échange
                self.assertLessEqual(ev["pick"], ev["limit"] + 1e-9)
                if "proposal" in ev:
                    self.assertLess(ev["proposal"], ev["trade"])       # la proposition arrive avant que l'IA conclue

    def test_user_on_clock_has_offer_and_deadline(self):
        rng = np.random.default_rng(1)
        for rnd in (1, 2, 5):
            ev = clock.schedule(rng, rnd, user_on_clock=True)
            self.assertTrue(2.0 <= ev["offer"] <= min(5.0, 0.8 * ev["limit"]) + 1e-9)
            self.assertEqual(ev["deadline"], ev["limit"])
            self.assertNotIn("pick", ev)

    def test_trade_moment_is_really_random(self):
        rng = np.random.default_rng(2)
        times = [clock.schedule(rng, 1, False)["trade"] for _ in range(500)]
        self.assertGreater(np.std(times), 0.6)
        self.assertLess(min(times), 2.5)
        self.assertGreater(max(times), 4.5)

    def test_proposal_probability(self):
        rng = np.random.default_rng(3)
        share = np.mean(["proposal" in clock.schedule(rng, 1, False) for _ in range(2000)])
        self.assertAlmostEqual(share, clock.PROPOSAL_PROBABILITY, delta=0.05)

    def test_next_event_ordering_and_fired(self):
        ev = {"limit": 10, "proposal": 1.0, "trade": 3.0, "pick": 6.0}
        self.assertEqual(clock.next_event(ev, [], 0.0), ("proposal", 1.0))
        self.assertEqual(clock.next_event(ev, ["proposal"], 1.0), ("trade", 3.0))
        self.assertEqual(clock.next_event(ev, ["proposal", "trade"], 3.5), ("pick", 6.0))
        self.assertIsNone(clock.next_event(ev, ["proposal", "trade", "pick"], 6.0))


class AntiSpam(unittest.TestCase):
    """L'IA propose des échanges à des moments aléatoires, sans vous harceler."""

    def test_at_most_two_offers_per_pick_and_they_are_spaced(self):
        rng = np.random.default_rng(10)
        seconds = 0
        for _ in range(2000):
            ev = clock.schedule(rng, 1, user_on_clock=True)
            offers = sorted(v for k, v in ev.items() if k.startswith("offer"))
            self.assertLessEqual(len(offers), clock.MAX_OFFERS_PER_PICK)
            if len(offers) == 2:
                seconds += 1
                self.assertGreaterEqual(offers[1] - offers[0], clock.SECOND_OFFER_GAP[0] - 1e-9)
                self.assertLess(offers[1], ev["limit"] - 0.4)
        self.assertGreater(seconds, 200)                                  # la 2e offre existe...
        self.assertLess(seconds, 1000)                                    # ...mais reste minoritaire

    def test_declines_make_offers_rarer(self):
        rng = np.random.default_rng(11)
        def share(declines):
            return np.mean(["offer" in clock.schedule(rng, 1, True, declines) for _ in range(3000)])
        self.assertAlmostEqual(share(0), 1.0)
        self.assertLess(share(2), 0.45)
        self.assertLess(share(4), share(2))
        self.assertAlmostEqual(clock.fatigue(0), 1.0)
        self.assertAlmostEqual(clock.fatigue(3), clock.FATIGUE_PER_DECLINE ** 3)

    def test_proposals_on_other_teams_picks_follow_the_same_fatigue(self):
        rng = np.random.default_rng(12)
        calm = np.mean(["proposal" in clock.schedule(rng, 1, False, 0) for _ in range(3000)])
        tired = np.mean(["proposal" in clock.schedule(rng, 1, False, 3) for _ in range(3000)])
        self.assertLess(tired, calm / 3)

    def test_prompt_rules(self):
        p = {"count": 0, "declines": 0, "last_pick_idx": -999}
        self.assertTrue(clock.prompt_allowed(p, 10, "offer", pending=False))
        self.assertFalse(clock.prompt_allowed(p, 10, "offer", pending=True))             # une seule offre en attente
        p["last_pick_idx"] = 9
        self.assertFalse(clock.prompt_allowed(p, 10, "proposal", pending=False))         # trop proche de la dernière
        self.assertTrue(clock.prompt_allowed(p, 9 + clock.MIN_PICKS_BETWEEN_PROPOSALS, "proposal", pending=False))
        self.assertTrue(clock.prompt_allowed(p, 10, "offer", pending=False))             # une offre pour VOTRE pick reste possible
        p["count"] = clock.MAX_PROMPTS_PER_DRAFT
        self.assertFalse(clock.prompt_allowed(p, 200, "offer", pending=False))           # plafond sur toute la draft

    def test_long_draft_cannot_exceed_the_cap(self):
        """224 picks : même si tout se déclenche, le nombre total de sollicitations reste borné."""
        rng = np.random.default_rng(13)
        prompts = {"count": 0, "declines": 0, "last_pick_idx": -999}
        for i in range(224):
            user_turn = i % 7 == 0
            ev = clock.schedule(rng, 1 + i // 32, user_turn, prompts["declines"])
            kinds = [k for k in ev if k.startswith("offer")] + (["proposal"] if "proposal" in ev else [])
            for k in kinds:
                kind = "proposal" if k == "proposal" else "offer"
                if clock.prompt_allowed(prompts, i, kind, pending=False):
                    prompts.update(count=prompts["count"] + 1, last_pick_idx=i, declines=prompts["declines"] + 1)
        self.assertLessEqual(prompts["count"], clock.MAX_PROMPTS_PER_DRAFT)


class ProposalToHuman(unittest.TestCase):
    """Une équipe IA propose son pick à l'utilisateur contre un lot de ses picks."""

    def setUp(self):
        self.rng = np.random.default_rng(4)
        self.dc, self.order = set_draft_year(initial_capital(), START_YEAR, self.rng)
        self.phil = make_philosophy(4)
        self.human = "T00"

    def _proposals(self, n=120):
        found = []
        for i in range(n):
            sel, rnd, owner = int(self.order.loc[i, "Pick"]), int(self.order.loc[i, "Round"]), self.order.loc[i, "Teams"]
            if owner == self.human:
                continue
            gaps = {t: float(self.rng.exponential(1.5)) for t in TEAMS}
            p = T.find_proposal(sel, rnd, owner, self.human, self.dc, self.phil, gaps, year=START_YEAR)
            if p:
                found.append((sel, owner, p))
        return found

    def test_proposals_exist_and_are_valid(self):
        found = self._proposals()
        self.assertGreater(len(found), 5)
        for sel, owner, p in found:
            self.assertEqual(p["buyer"], self.human)
            self.assertTrue(T.MIN_BUNDLE <= len(p["picks"]) <= T.MAX_BUNDLE)
            self.assertGreaterEqual(p["bundle_value"], p["asking"] - 1e-9)           # le vendeur IA est servi
            self.assertLessEqual(p["bundle_value"], max(p["willingness"], p["asking"] * 1.03) + 1e-9)
            keys = T.pick_keys(self.dc)
            owned = self.dc[keys.isin(p["picks"])]
            self.assertTrue((owned["Owner"] == self.human).all())                    # le lot ne contient que VOS picks

    def test_proposal_is_the_fairest_bundle_not_the_most_expensive(self):
        """L'offre à l'utilisateur est le lot le moins cher qui satisfait le vendeur (pas une arnaque)."""
        for sel, owner, p in self._proposals():
            self.assertLess(p["bundle_value"], p["asking"] * 1.35)

    def test_accepting_moves_the_pick_to_the_human_and_the_bundle_to_the_ai(self):
        sel, owner, p = self._proposals()[0]
        order2, dc2 = T.apply_trade(self.order, self.dc, sel, owner, p, START_YEAR)
        self.assertEqual(order2.loc[order2["Pick"] == sel, "Teams"].iloc[0], self.human)
        keys = T.pick_keys(dc2)
        self.assertTrue((dc2[keys.isin(p["picks"])]["Owner"] == owner).all())
        self.assertAlmostEqual(dc2["Value"].sum(), self.dc["Value"].sum())

    def test_no_proposal_at_trade_limit_or_without_enough_picks(self):
        sel, owner, p = self._proposals()[0]
        gaps = {t: 1.0 for t in TEAMS}
        full = {self.human: T.MAX_TRADES_PER_TEAM}
        self.assertIsNone(T.find_proposal(sel, 1, owner, self.human, self.dc, self.phil, gaps, full, START_YEAR))
        poor = self.dc.copy()
        poor.loc[poor["Owner"] == self.human, "Owner"] = "T01"                        # l'utilisateur n'a plus aucun pick
        self.assertIsNone(T.find_proposal(sel, 1, owner, self.human, poor, self.phil, gaps, None, START_YEAR))


if __name__ == "__main__":
    unittest.main()
