"""Salaire garanti : taux par défaut, masse salariale morte, offres des GM, crédit du joueur, valeur d'un contrat dans un échange."""
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from Game import guarantees as G, player_trading as PT  # noqa: E402

MIN = 1_000_000.0
WIN_NOW = {"future_orientation": 10, "negotiation": 50}
FUTURE = {"future_orientation": 90, "negotiation": 50}


class Guarantees(unittest.TestCase):
    def setUp(self):
        self.old = os.getcwd()
        self.tmp = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.tmp, "Rosters"))
        os.chdir(self.tmp)
        self.addCleanup(lambda: (os.chdir(self.old), shutil.rmtree(self.tmp, ignore_errors=True)))

    def test_store_roundtrip_and_drop(self):
        G.set_many({"A": 0.5, "B": 0.1})
        self.assertEqual(G.stored(), {"A": 0.5, "B": 0.1})
        G.set_many({"A": 0.7})
        self.assertEqual(G.stored()["A"], 0.7)
        G.drop("A")
        self.assertNotIn("A", G.stored())
        G.drop_many(["B"])
        self.assertEqual(G.stored(), {})

    def test_dead_cap_follows_guarantee_and_is_capped(self):
        self.assertEqual(G.dead_cap(10e6, 4, 0.0, 2025), 0)
        low = G.dead_cap(10e6, 3, 0.1, 2025)
        high = G.dead_cap(10e6, 3, 0.6, 2025)
        self.assertLess(low, high)
        self.assertLessEqual(G.dead_cap(10e6, 5, 0.9, 2025), 12_500_000)
        self.assertEqual(G.dead_cap(1.2e6, 3, 0.9, 2025), 0)                     # contrat minimum : rien

    def test_injury_prone_player_gets_few_guarantees(self):
        solid = G.offer_pct(27, 12e6, MIN, 0.0)
        fragile = G.offer_pct(27, 12e6, MIN, 0.7)
        self.assertGreater(solid, fragile + 0.2)

    def test_gm_philosophy_shapes_veteran_deals(self):
        self.assertGreater(G.offer_pct(31, 9e6, MIN, 0.0, WIN_NOW), G.offer_pct(31, 9e6, MIN, 0.0, FUTURE))
        self.assertGreaterEqual(G.offer_years(3, 31, 9e6, MIN, WIN_NOW), G.offer_years(3, 31, 9e6, MIN, FUTURE) + 2)

    def test_player_credit_rewards_guarantee_and_length(self):
        self.assertGreater(G.credit(0.6, 3, 27), G.credit(0.1, 3, 27))
        self.assertGreater(G.credit(0.27, 4, 27), G.credit(0.27, 2, 27))
        self.assertGreater(G.credit(0.6, 3, 27, 0.8) - 1, G.credit(0.6, 3, 27, 0.0) - 1)       # un fragile tient plus à la garantie
        self.assertAlmostEqual(G.credit(G.REF_PCT, 3.5, 27), 1.0, places=6)

    def test_contract_quality_in_trade_value(self):
        base = PT.surplus_units(10e6, 10e6, 3)
        guaranteed_old = PT.surplus_units(10e6, 10e6, 3, 0.6, 0.5, 32)
        guaranteed_young = PT.surplus_units(10e6, 10e6, 3, 0.6, 0.0, 24)
        light = PT.surplus_units(10e6, 10e6, 3, 0.05, 0.5, 32)
        self.assertEqual(base, 0.0)
        self.assertLess(guaranteed_young, 0)
        self.assertLess(guaranteed_old, guaranteed_young)
        self.assertLess(guaranteed_old, light)

    def test_trade_delta_prefers_the_lightly_guaranteed_contract(self):
        """Même joueur, même salaire : l'équipe qui reçoit le contrat très garanti d'un vétéran fragile y gagne moins."""
        def player(guarantee):
            return {"player_id": "X", "position": "QB", "grade": 80.0, "age": 32, "years": 3, "salary": 20e6, "ask": 20e6, "guarantee": guarantee, "risk": 0.6}
        roster = [{"player_id": "Y", "position": "QB", "grade": 70.0, "age": 27, "years": 3, "salary": 5e6, "ask": 5e6}]
        heavy = PT.trade_delta(roster, [player(0.7)], [], {"QB": 60.0})["delta"]
        light = PT.trade_delta(roster, [player(0.05)], [], {"QB": 60.0})["delta"]
        self.assertGreater(light, heavy + 20)
        giving = lambda g: PT.trade_delta([player(g)] + roster, [], [player(g)], {"QB": 60.0})["delta"]      # noqa: E731
        self.assertGreater(giving(0.7), giving(0.05))                                                           # se débarrasser d'un contrat lourd soulage

    def test_default_pct_scales_with_salary_and_age(self):
        self.assertEqual(G.default_pct(1.2e6, 25, 2025), 0.0)
        self.assertGreater(G.default_pct(30e6, 27, 2025), G.default_pct(5e6, 27, 2025))
        self.assertLess(G.default_pct(30e6, 33, 2025), G.default_pct(30e6, 27, 2025))


if __name__ == "__main__":
    unittest.main()
