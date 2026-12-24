"""
Surenchères de la free agency (Game/bidding_war.py) : quand l'agent rappelle, réponses des rivales, surenchère ferme, offre sous le prix.
Aucun fichier de partie n'est touché.
    python -m unittest Tests.test_bidding_war -v
"""
import os
import sys
import unittest
from unittest import mock

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Game import bidding_war as BW  # noqa: E402
from Game import free_agency as FA  # noqa: E402
from Game import guarantees as GU  # noqa: E402
from Game import offseason as OFF  # noqa: E402

P = {"player_id": "X", "position": "QB", "age": 27, "market": 10e6, "asking": 10e6, "true_grade": 80.0}


def rival(team, top):
    return {"team": team, "real": float(top), "max": float(top), "credit": 1.0, "years": 3, "guarantee": 0.27, "tiebreak": 0.5}


def case(mine, *rivals, seed=0):
    return BW.open_case(dict(P), {"max": mine, "years": 3, "guarantee": 0.27}, 1.0, list(rivals), 1, np.random.default_rng(seed))


def team(room=90e6):
    return {"cap_room": room, "size": 45, "counts": {"QB": 1}, "reserve": 0.0}


class Calls(unittest.TestCase):
    def setUp(self):
        FA.MIN_SALARY = 1_000_000

    def test_no_call_when_you_lead(self):
        self.assertEqual(case(14e6, rival("Jets", 12e6))["status"], "lead")
        self.assertEqual(case(10e6)["status"], "lead")

    def test_call_when_outbid_without_leaking_the_limit(self):
        c = case(11e6, rival("Jets", 20e6), rival("Bears", 13e6))
        self.assertEqual((c["status"], c["kind"], c["standing"]["team"], c["left"]), ("open", "outbid", "Jets", BW.RAISES))
        self.assertLess(c["standing"]["value"], 11e6 * 1.06)                       # l'offre affichée ne dit rien de sa limite
        self.assertGreater(c["standing"]["value"], 11e6)

    def test_low_offer_wins_a_counter_or_the_deal(self):
        c = case(8e6)
        self.assertEqual((c["status"], c["kind"]), ("open", "counter"))
        self.assertTrue(8e6 < c["counter"] < 10e6)
        BW.raise_offer(c, c["counter"], np.random.default_rng(0))
        self.assertEqual((c["status"], c["agreed"]), ("lead", True))
        close = case(9.9e6)
        self.assertEqual((close["status"], close["agreed"]), ("lead", True))       # assez proche : il prend

    def test_raise_over_the_limit_wins_and_three_small_ones_lose(self):
        c = case(11e6, rival("Jets", 13e6))
        self.assertEqual(BW.raise_offer(c, 13.1e6, np.random.default_rng(0))["status"], "lead")
        c = case(11e6, rival("Jets", 30e6))
        for i in range(BW.RAISES):
            self.assertEqual(c["status"], "open")
            BW.raise_offer(c, BW.needed(c), np.random.default_rng(i))
        self.assertEqual(c["status"], "lost")
        self.assertIn("Jets", c["log"][-1])

    def test_a_big_jump_scares_a_rival_a_small_one_does_not(self):
        value = 11.5e6
        c = case(10e6, rival("Jets", value * 1.04))
        c["standing"]["value"] = 10.2e6
        BW.raise_offer(c, value, np.random.default_rng(0))                       # +12,7 % : sa limite baisse de 3,4 %
        self.assertEqual(c["status"], "open")
        c = case(10e6, rival("Jets", 12e6 * 1.05))
        c["standing"]["value"] = 10.2e6
        BW.raise_offer(c, 12e6, np.random.default_rng(0))                        # +17,6 % : elle baisse de 5,8 %
        self.assertEqual(c["status"], "lead")

    def test_interface_terms_give_the_same_credit(self):
        for age in (24, 30, 33):
            t = BW.credit_terms(age, 0.3, 1.04)
            for g in (0.0, 0.27, 0.6):
                for y in range(1, 6):
                    self.assertAlmostEqual((t["base"] + t["slope"] * g) * t["years"][y - 1], GU.credit(g, y, age, 0.3) * 1.04, places=9)


class EndOfWeek(unittest.TestCase):
    def setUp(self):
        FA.MIN_SALARY = 1_000_000

    def resolve(self, c, bid, teams, asking=None):
        p = dict(P, rivals=c["rivals"], standing=c["standing"], war_bids=len(c["rivals"]) + 1)
        if asking:
            p["asking"] = asking
        return FA.resolve_week([p], teams, {"X": bid} if bid else {}, 1, np.random.default_rng(0), "HUMAN")

    def test_a_winning_raise_is_paid_in_full(self):
        c = case(11e6, rival("Jets", 13e6))
        BW.raise_offer(c, 15e6, np.random.default_rng(0))
        s = self.resolve(c, {"max": 15e6, "years": 3, "guarantee": 0.27, "firm": True}, {"Jets": team()})["signings"][0]
        self.assertEqual((s["team"], s["salary"]), ("HUMAN", 15e6))

    def test_an_honest_first_offer_still_pays_the_second_price(self):
        c = case(15e6, rival("Jets", 13e6))
        s = self.resolve(c, {"max": 15e6, "years": 3, "guarantee": 0.27}, {"Jets": team()})["signings"][0]
        self.assertEqual(s["team"], "HUMAN")
        self.assertLess(s["salary"] * s["credit"], 13.5e6)

    def test_walking_away_leaves_him_to_the_team_you_saw(self):
        c = case(11e6, rival("Jets", 20e6))
        shown = c["standing"]["value"]
        res = self.resolve(BW.walk_away(c), None, {"Jets": team()})
        self.assertEqual(res["signings"][0]["team"], "Jets")
        self.assertGreaterEqual(res["signings"][0]["salary"], shown - 1000)

    def test_a_rival_without_cap_room_is_out(self):
        c = case(11e6, rival("Jets", 20e6))
        res = self.resolve(c, {"max": 11e6, "years": 3, "guarantee": 0.27}, {"Jets": team(5e6)})
        self.assertEqual(res["signings"][0]["team"], "HUMAN")

    def test_ai_week_is_the_same_without_user_bids(self):
        """Sans offre de votre part, la semaine se joue comme avant."""
        t = {"cap_room": 90e6, "size": 40, "counts": {"QB": 0}, "thresholds": {"QB": 70.0}, "grades": {"X": 95.0}, "minimum": {"QB": 2}, "starters": {"QB": 1}, "reserve": 0.0}
        res = FA.resolve_week([dict(P)], {"AI": t}, {}, 1, np.random.default_rng(1), "HUMAN")
        self.assertEqual(res["signings"][0]["team"], "AI")


class Answers(unittest.TestCase):
    def setUp(self):
        FA.MIN_SALARY = 1_000_000
        c = case(11e6, rival("Jets", 14e6))
        c.update(age=27, inj_risk=0.0, bids=2, terms=BW.credit_terms(27, 0.0, 1.0))
        self.save = {"year": 2030, "team": "Bears", "team_index": 0, "phase": "free_agency",
                     "fa": {"week": 1, "over": False, "asking": {"X": 10e6}, "bids": {"X": {"max": 11e6, "years": 3, "guarantee": 0.27}}, "war": {"week": 1, "cases": {"X": c}}}}
        for name, fn in (("write_save", lambda s: None), ("_offer_blocked", lambda *a: self.blocked)):
            patch = mock.patch.object(OFF, name, fn)
            patch.start()
            self.addCleanup(patch.stop)
        self.blocked = None
        read = mock.patch.object(OFF.pd, "read_csv", lambda *a, **k: None)
        read.start()
        self.addCleanup(read.stop)

    def test_raise_must_beat_the_offer_and_fit_the_cap(self):
        self.assertFalse(OFF.answer_fa_call(self.save, "X", "raise", 11.05e6, 3, 0.27)["accepted"])
        self.blocked = "No room."
        self.assertEqual(OFF.answer_fa_call(self.save, "X", "raise", 15e6, 3, 0.27)["reason"], "No room.")
        self.assertEqual(self.save["fa"]["war"]["cases"]["X"]["left"], BW.RAISES)           # une réponse refusée ne coûte rien
        self.blocked = None
        self.assertEqual(OFF.answer_fa_call(self.save, "X", "raise", 15e6, 3, 0.27)["status"], "lead")
        self.assertTrue(self.save["fa"]["bids"]["X"]["firm"])

    def test_walk_frees_the_money_and_the_other_offers_are_frozen(self):
        with self.assertRaises(ValueError):
            OFF.cancel_fa_bid(self.save, "X")
        OFF.answer_fa_call(self.save, "X", "walk")
        self.assertEqual(self.save["fa"]["bids"], {})
        with self.assertRaises(ValueError):
            OFF.answer_fa_call(self.save, "X", "walk")


if __name__ == "__main__":
    unittest.main()
