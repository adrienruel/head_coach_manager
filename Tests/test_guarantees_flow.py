"""Salaire garanti, flux complets : écritures de contrats, coupe, re-signature, offre en free agency, enchères IA (blessures, philosophie du GM)."""
import os
import sys
import tempfile
import unittest
from unittest import mock

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Game import core, engine, free_agency as FA, guarantees as G, offseason as OFF  # noqa: E402

YEAR = 2030
MIN = 1_000_000.0


class Base(unittest.TestCase):
    def setUp(self):
        self._cwd = os.getcwd()
        self.tmp = tempfile.TemporaryDirectory()
        os.chdir(self.tmp.name)
        os.makedirs("Rosters")
        os.makedirs("Players")
        pd.DataFrame({"team": [0, 0, 0], "player": ["A", "B", "C"], "contract": [1, 4, 4]}).to_csv("Rosters/roster_table.csv", index=False)
        pd.DataFrame({"Team": [0, 0, 0], "Player": ["A", "B", "C"], "Offer": [8_000_000, 10_000_000, 2_000_000]}).to_csv("Rosters/contracts.csv", index=False)
        pd.DataFrame({"player_id": ["A", "B", "C", "F"], "name": list("ABCF"), "position": ["QB"] * 4, "age": [27, 27, 27, 27],
                      "durability": [80, 80, 80, 80], "exp": [4] * 4, "grade": [70] * 4}).to_csv("Players/all_players_ratings.csv", index=False)
        self.save = {"team_index": 0, "team": "T", "year": YEAR, "phase": "free_agency", "resigned": []}

    def tearDown(self):
        os.chdir(self._cwd)
        self.tmp.cleanup()


class Writes(Base):
    def test_commit_with_guarantee_sets_it_and_without_drops_stale(self):
        engine._commit(0, "B", 10_000_000, 4, 0.6)
        self.assertEqual(G.stored()["B"], 0.6)
        engine._commit(0, "B", 10_000_000, 4)
        self.assertNotIn("B", G.stored())

    def test_release_uses_stored_guarantee_and_clears_it(self):
        G.set_many({"B": 0.6})
        dead = core.release_contract(0, "B", YEAR)
        self.assertEqual(dead, G.dead_cap(10e6, 4, 0.6, YEAR))
        self.assertNotIn("B", G.stored())
        G.set_many({"C": 0.0})
        self.assertEqual(core.release_contract(0, "C", YEAR), 0)

    def test_light_guarantee_means_cheaper_release(self):
        G.set_many({"B": 0.05})
        light = core.release_contract(0, "B", YEAR)
        self.assertLess(light, G.dead_cap(10e6, 4, 0.4, YEAR))


class Negotiation(Base):
    def patched(self):
        ratings = pd.read_csv("Players/all_players_ratings.csv")
        mk = pd.Series({"A": 8_000_000.0, "B": 10_000_000.0, "C": 2_000_000.0, "F": 8_000_000.0})
        stack = [mock.patch.object(OFF, "market", lambda s, r: mk), mock.patch.object(OFF, "team_cap", lambda s, t: 500e6),
                 mock.patch.object(OFF, "write_save", lambda s: None), mock.patch.object(OFF.gm, "user_negotiation_factor", lambda s, *_: 1.0),
                 mock.patch.object(OFF, "resign_asks", lambda s, r, ids=None: (mk, mk))]
        for p in stack:
            p.start()
            self.addCleanup(p.stop)
        return ratings

    def test_more_guarantee_makes_a_lower_salary_acceptable(self):
        self.patched()
        offer = 8_000_000 * 0.9                                                # 90 % de ce qu'il demande
        low = OFF.offer_resign(self.save, "A", offer, 3, guarantee=0.0)
        self.assertFalse(low["accepted"])
        high = OFF.offer_resign(self.save, "A", offer, 3, guarantee=0.8)
        self.assertTrue(high["accepted"])
        self.assertEqual(G.stored()["A"], 0.8)

    def test_fragile_player_values_guarantee_more(self):
        ratings = self.patched()
        ratings.loc[ratings["player_id"] == "A", "durability"] = 35
        ratings.to_csv("Players/all_players_ratings.csv", index=False)
        _, credit_fragile = OFF._offer_guarantee(self.save, ratings, "A", 0.8, 3)
        _, credit_solid = OFF._offer_guarantee(self.save, ratings, "B", 0.8, 3)
        self.assertGreater(credit_fragile, credit_solid)

    def test_suggested_guarantee_is_lower_for_fragile_player(self):
        ratings = self.patched()
        ratings.loc[ratings["player_id"] == "A", "durability"] = 35
        mk = pd.Series({"A": 8e6, "B": 8e6})
        sug = OFF.suggested_guarantees(self.save, ratings, ["A", "B"], mk)
        self.assertLess(sug["A"], sug["B"] - 0.05)

    def test_fa_bid_stores_guarantee_and_longer_deal_helps(self):
        self.patched()
        fa = {"over": False, "week": 1, "bids": {}, "asking": {"F": 8_000_000.0}}
        with mock.patch.object(OFF, "_fa", lambda s: fa):
            below = OFF.place_fa_bid(self.save, "F", 7_600_000, 3, guarantee=0.0)
            self.assertTrue(below["low"])                                      # un peu sous son prix : notée, son agent rappellera (Game/bidding_war.py)
            self.assertFalse(OFF.place_fa_bid(self.save, "F", 5_000_000, 3, guarantee=0.0)["accepted"])
            ok = OFF.place_fa_bid(self.save, "F", 7_600_000, 4, guarantee=0.7)
            self.assertTrue(ok["accepted"])
            self.assertFalse(ok["low"])
        self.assertEqual(fa["bids"]["F"]["guarantee"], 0.7)


def team_state(gm=None):
    return {"cap_room": 100e6, "size": 45, "counts": {"QB": 1}, "thresholds": {"QB": 60.0}, "grades": {"X": 90.0, "Y": 90.0}, "minimum": {"QB": 2},
            "starters": {"QB": 1}, "reserve": 0.0, "gm": gm}


class AIAuctions(unittest.TestCase):
    def setUp(self):
        FA.MIN_SALARY = MIN

    def sign(self, player, gm=None, seed=0):
        res = FA.resolve_week([player], {"AI": team_state(gm)}, {}, 1, np.random.default_rng(seed))
        return res["signings"][0] if res["signings"] else None

    def player(self, pid="X", age=27, risk=0.0):
        return {"player_id": pid, "position": "QB", "age": age, "market": 12e6, "asking": 9e6, "true_grade": 90.0, "inj_risk": risk}

    def test_injury_prone_free_agent_gets_fewer_guarantees(self):
        solid, fragile = [], []
        for seed in range(12):
            a, b = self.sign(self.player(risk=0.0), seed=seed), self.sign(self.player(risk=0.7), seed=seed)
            if a and b:
                solid.append(a["guarantee"])
                fragile.append(b["guarantee"])
        self.assertTrue(solid)
        self.assertGreater(np.mean(solid), np.mean(fragile) + 0.2)

    def test_win_now_gm_gives_veterans_longer_deals_than_rebuilding_gm(self):
        old = self.player(age=32)
        years = lambda gm: [x["years"] for x in (self.sign(old, gm, s) for s in range(40)) if x]      # noqa: E731
        win_now, future = np.mean(years({"future_orientation": 5, "negotiation": 50})), np.mean(years({"future_orientation": 95, "negotiation": 50}))
        self.assertGreater(win_now, future + 1.0)

    def test_signing_price_falls_with_a_richer_guarantee_for_the_same_player_value(self):
        """Le crédit du joueur est le même pour tous : une équipe qui garantit plus paie un salaire annuel plus bas."""
        p = self.player()
        self.assertLess(G.credit(0.1, 3, 27) * 12e6, G.credit(0.6, 3, 27) * 12e6)
        signed = [x for x in (self.sign(p, seed=s) for s in range(20)) if x]
        self.assertTrue(signed)
        for s in signed:
            self.assertGreaterEqual(s["salary"] * s["credit"], p["asking"] - 5000)       # le joueur reçoit au moins sa prétention, garantie et durée comprises
            if s["credit"] > 1.0:
                self.assertLess(s["salary"], s["salary"] * s["credit"])


if __name__ == "__main__":
    unittest.main()
