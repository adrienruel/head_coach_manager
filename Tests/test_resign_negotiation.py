"""Patience du joueur en négociation de re-signature : jauge, loyauté, refus final."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Game import resign_negotiation as RN  # noqa: E402
from Tests.test_guarantees_flow import Base  # noqa: E402
from Game import offseason as OFF  # noqa: E402
import pandas as pd  # noqa: E402


class Gauge(unittest.TestCase):
    def test_lowball_costs_much_more_than_a_close_offer(self):
        self.assertGreater(RN.gain(0.5, 50), 3 * RN.gain(0.05, 50))
        self.assertGreater(RN.gain(0.05, 50), 0)                          # même une offre proche coûte un peu

    def test_loyalty_makes_him_more_patient(self):
        self.assertLess(RN.gain(0.3, 95), RN.gain(0.3, 50))
        self.assertLess(RN.gain(0.3, 50), RN.gain(0.3, 5))

    def test_refusals_accumulate_until_he_walks(self):
        save = {"year": 2030}
        steps = 0
        while not RN.walked(save, "A"):
            RN.refuse(save, "A", 0.3, 50)
            steps += 1
            self.assertLess(steps, 20)
        self.assertGreaterEqual(RN.get(save, "A")["irritation"], 100.0)
        self.assertLessEqual(steps, 5)                                     # 4 offres 30 % trop basses suffisent (25 chacune)
        self.assertEqual(RN.view(save, "A")["mood"], "About to walk")

    def test_state_resets_each_season(self):
        save = {"year": 2030}
        RN.refuse(save, "A", 0.5, 50)
        self.assertGreater(RN.get(save, "A")["irritation"], 0)
        save["year"] = 2031
        self.assertEqual(RN.get(save, "A")["irritation"], 0)


class InOffer(Base):
    def setUp(self):
        super().setUp()
        mk = pd.Series({"A": 8_000_000.0, "B": 10_000_000.0, "C": 2_000_000.0, "F": 8_000_000.0})
        self.patches = [mock.patch.object(OFF, "market", lambda s, r: mk), mock.patch.object(OFF, "team_cap", lambda s, t: 500e6),
                        mock.patch.object(OFF, "write_save", lambda s: None), mock.patch.object(OFF.gm, "user_negotiation_factor", lambda s, *_: 1.0),
                        mock.patch.object(OFF, "resign_asks", lambda s, r, ids=None: (mk, mk)),
                        mock.patch("FootballEngine.knowledge.loyalty", lambda pid: 50.0)]
        for p in self.patches:
            p.start()
            self.addCleanup(p.stop)

    def test_lowballing_makes_him_walk_and_a_good_offer_is_then_refused(self):
        res = [OFF.offer_resign(self.save, "A", 4_000_000, 3, 0.27) for _ in range(3)]
        self.assertTrue(all(not r["accepted"] for r in res))
        self.assertGreater(res[1]["irritation"], res[0]["irritation"])
        self.assertTrue(res[-1]["walked"])
        good = OFF.offer_resign(self.save, "A", 12_000_000, 3, 0.5)           # même une très bonne offre arrive trop tard
        self.assertFalse(good["accepted"])
        self.assertTrue(good["walked"])
        self.assertNotIn("A", self.save["resigned"])

    def test_fair_offer_costs_nothing_and_signs(self):
        r = OFF.offer_resign(self.save, "A", 8_500_000, 3, 0.4)
        self.assertTrue(r["accepted"])
        self.assertEqual(RN.get(self.save, "A")["irritation"], 0.0)

    def test_candidate_list_shows_the_gauge(self):
        OFF.offer_resign(self.save, "A", 5_000_000, 3, 0.27)
        self.assertGreater(RN.view(self.save, "A")["irritation"], 0)
        self.assertEqual(RN.view(self.save, "B")["irritation"], 0)


class InExtension(Base):
    def setUp(self):
        super().setUp()
        from Game import season as SE
        self.SE = SE
        mk = pd.Series({"A": 8_000_000.0, "B": 10_000_000.0, "C": 2_000_000.0, "F": 8_000_000.0})
        status = pd.DataFrame({"player_id": ["A", "B", "C"], "refuses_extension": [False, False, False]})
        self.patches = [mock.patch.object(SE, "extensions_open", lambda s: True), mock.patch.object(SE, "market", lambda s, r: mk),
                        mock.patch.object(SE, "team_cap", lambda s, t: 500e6), mock.patch.object(SE, "write_save", lambda s: None),
                        mock.patch.object(SE, "write_status", lambda s: None), mock.patch.object(SE, "load_status", lambda: status),
                        mock.patch.object(SE.PS, "ensure", lambda st, r, ids: status),
                        mock.patch.object(OFF, "market", lambda s, r: mk), mock.patch.object(OFF.gm, "user_negotiation_factor", lambda s, *_: 1.0),
                        mock.patch("FootballEngine.knowledge.loyalty", lambda pid: 50.0)]
        for p in self.patches:
            p.start()
            self.addCleanup(p.stop)

    def test_lowball_extension_irritates_then_closes_the_talks(self):
        first = self.SE.extend_player(self.save, "B", 5_000_000, 3, 0.27)
        self.assertFalse(first["accepted"])
        self.assertGreater(first["irritation"], 0)
        last = first
        for _ in range(4):
            last = self.SE.extend_player(self.save, "B", 5_000_000, 3, 0.27)
        self.assertTrue(last["walked"])
        after = self.SE.extend_player(self.save, "B", 15_000_000, 3, 0.5)
        self.assertFalse(after["accepted"])
        self.assertIn("no more talks", after["reason"])

    def test_extension_patience_is_separate_from_the_resign_gauge(self):
        self.SE.extend_player(self.save, "B", 5_000_000, 3, 0.27)
        self.assertEqual(RN.get(self.save, "B")["irritation"], 0.0)
        self.assertGreater(RN.get(self.save, "ext:B")["irritation"], 0)

    def test_fair_extension_signs(self):
        r = self.SE.extend_player(self.save, "B", 10_500_000, 3, 0.4)
        self.assertTrue(r["accepted"])


if __name__ == "__main__":
    unittest.main()
