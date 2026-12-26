"""GM des équipes IA : génération, philosophie, négociation et échanges (Teams/gm_model.py, Game/gm.py)."""
import os
import sys
import tempfile
import unittest

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from Game import free_agency as FA, gm, player_trading as PT  # noqa: E402
from Teams import gm_model as G  # noqa: E402


class Model(unittest.TestCase):
    def test_generated_gms_are_diverse(self):
        rng = np.random.default_rng(1)
        df = pd.DataFrame([G.generate_gm(rng, f"g{i}", f"GM{i}") for i in range(300)])
        for col in G.SKILLS + G.PHILOSOPHY:
            self.assertTrue(df[col].between(0, 100).all(), col)
            self.assertGreater(df[col].std(), 10, col)

    def test_philosophy_columns_follow_the_traits(self):
        gm_row = {"future_orientation": 90, "need_focus": 10, "trade_activity": 80, "pick_hoarding": 20, "potential_focus": 50}
        p = G.team_philosophy(gm_row)
        self.assertEqual((p["Future_philosophy"], p["Trading_tendency"], p["Trading_direction"], p["Need_or_value"], p["Actual_or_potential"]),
                         ("Value_Future", "Heavy_Trader", "Trade_Up", "Value", "Neutral"))
        p = G.team_philosophy({**gm_row, "future_orientation": 10, "trade_activity": 10, "pick_hoarding": 90, "need_focus": 90, "potential_focus": 90})
        self.assertEqual((p["Future_philosophy"], p["Trading_tendency"], p["Trading_direction"], p["Need_or_value"], p["Actual_or_potential"]),
                         ("Value_Now", "Light_Trader", "Trade_Down", "Need", "Potential"))

    def test_negotiation_and_trading_scales(self):
        self.assertAlmostEqual(G.price_factor(50), 1.0)
        self.assertLess(G.price_factor(95), 0.95)
        self.assertGreater(G.price_factor(10), 1.05)
        self.assertAlmostEqual(G.trade_scale(50), 1.0)
        self.assertGreater(G.trade_scale(95), 1.4)
        self.assertLess(G.trade_scale(5), 0.6)


class Effects(unittest.TestCase):
    def test_a_sharp_trader_demands_more_to_accept_a_deal(self):
        result = {"delta": 60.0, "given": 100.0}                  # exigence moyenne : 25 + 5 = 30
        self.assertTrue(PT.ai_accepts(result, 50))
        self.assertTrue(PT.ai_accepts(result, 5))
        self.assertTrue(PT.ai_accepts({"delta": 40.0, "given": 100.0}, 50))
        self.assertFalse(PT.ai_accepts({"delta": 40.0, "given": 100.0}, 100))   # exigence x1,5 = 45
        self.assertGreater(PT.required_gain(100, 100), PT.required_gain(100, 0))

    def test_default_skill_keeps_the_previous_behaviour(self):
        self.assertAlmostEqual(PT.required_gain(100.0), PT.AI_MIN_GAIN + PT.AI_MARGIN * 100.0)
        self.assertAlmostEqual(PT.payable_limit(500.0, 1.0), (500.0 - PT.AI_MIN_GAIN) / (1 + PT.AI_MARGIN))

    def test_good_traders_pay_less_for_an_asset_in_their_offers(self):
        self.assertLess(PT.payable_limit(500.0, 1.0, 100), PT.payable_limit(500.0, 1.0, 0))

    def test_a_good_negotiator_signs_a_free_agent_cheaper(self):
        def sign(neg_factor):
            players = [{"player_id": "P", "position": "QB", "age": 27, "market": 10e6, "asking": 8e6, "true_grade": 70.0}]
            teams = {"T": {"cap_room": 100e6, "size": 40, "counts": {"QB": 1}, "thresholds": {"QB": 60.0}, "grades": {"P": 80.0}, "minimum": {"QB": 2},
                           "starters": {"QB": 1}, "reserve": 0.0, "neg_factor": neg_factor}}
            res = FA.resolve_week(players, teams, {}, 1, np.random.default_rng(2))
            return res["signings"][0]["salary"] if res["signings"] else None
        cheap, dear = sign(0.92), sign(1.08)
        self.assertIsNotNone(cheap)
        self.assertLessEqual(cheap, dear)


class Files(unittest.TestCase):
    def setUp(self):
        self._cwd = os.getcwd()
        self.tmp = tempfile.TemporaryDirectory()
        os.chdir(self.tmp.name)
        os.makedirs("Teams")
        os.makedirs("utils")
        pd.DataFrame({"Team": ["A", "B", "C"], "City": ["x"] * 3, "Conference": ["AFC"] * 3, "Division": ["d"] * 3}).to_csv("Teams/team_info.csv", sep=";", index=False)
        pd.DataFrame(["SMITH", "JONES"]).to_csv("utils/surnames.csv", header=False, index=False)
        pd.DataFrame(["Al", "Bo"]).to_csv("utils/firstnames.csv", header=False, index=False)
        pd.DataFrame({"Team": ["A", "B", "C"], "Future_philosophy": "Neutral", "Trading_tendency": "Neutral", "Trading_direction": "Neutral",
                      "Need_or_value": "Neutral", "Actual_or_potential": "Neutral"}).to_csv("Teams/draft_philosophy.csv")
        gm._NAMES.clear()

    def tearDown(self):
        os.chdir(self._cwd)
        self.tmp.cleanup()

    def test_creation_gives_each_team_a_gm_and_rewrites_the_philosophy(self):
        self.assertTrue(gm.ensure_gms())
        self.assertFalse(gm.ensure_gms())                                  # idempotent
        df = gm.load()
        self.assertEqual(sorted(df[df["Team"].fillna("") != ""]["Team"]), ["A", "B", "C"])
        self.assertEqual(int((df["Team"].fillna("") == "").sum()), gm.FREE_POOL)
        ph = pd.read_csv("Teams/draft_philosophy.csv", index_col=0).set_index("Team")
        for team, g in gm.by_team().items():
            self.assertEqual(ph.loc[team, "Future_philosophy"], G.team_philosophy(g)["Future_philosophy"])

    def test_offseason_replaces_a_fired_gm_but_never_the_users_and_keeps_one_gm_per_team(self):
        gm.ensure_gms()
        os.makedirs("Games/2027")
        pd.DataFrame({"Team": ["A", "B", "C"], "Wins": [0, 0, 0], "Losses": [16, 16, 16], "Ties": [0, 0, 0]}).to_csv("Games/2027/season_standings.csv", index=False)
        gms = gm.load()
        gms["age"], gms["years"] = 45, 3                                 # ni retraite ni fin de contrat : seul le renvoi est testé ici (sinon le test échouait une fois sur six)
        gms.to_csv(gm.GMS_PATH, index=False)
        before = gm.by_team()
        original = G.firing_probability
        G.firing_probability = lambda wins, games=16: 1.0                 # tous les GM sont renvoyés (sauf le vôtre)
        try:
            changes = gm.offseason(2028, user_team="A")
        finally:
            G.firing_probability = original
        after = gm.by_team()
        self.assertEqual(after["A"]["gm_id"], before["A"]["gm_id"])        # votre équipe n'est pas concernée
        self.assertEqual(sorted(c["team"] for c in changes), ["B", "C"])
        df = gm.load()
        self.assertTrue((df[df["Team"].fillna("") != ""].groupby("Team").size() == 1).all())
        self.assertEqual(len(gm.by_team()), 3)


class Progression(unittest.TestCase):
    def test_new_gms_have_potentials_and_skills_move_toward_them(self):
        rng = np.random.default_rng(5)
        gm_row = G.generate_gm(rng, "X", "G1")
        gm_row["age"] = 40
        for a in G.PROGRESS_ATTRS:
            self.assertGreaterEqual(gm_row["pot_" + a], gm_row[a])
        moved = False
        for _ in range(10):
            before = {a: gm_row[a] for a in G.PROGRESS_ATTRS}
            gm_row["age"] += 1
            gm_row = G.progress(gm_row, rng)
            moved |= any(gm_row[a] != before[a] for a in G.PROGRESS_ATTRS)
            for a in G.PROGRESS_ATTRS:
                self.assertLessEqual(gm_row[a], max(gm_row["pot_" + a], before[a]))
        self.assertTrue(moved)

    def test_old_gms_decline(self):
        rng = np.random.default_rng(6)
        rows = [G.add_potentials({k: v for k, v in G.generate_gm(rng, "X", f"G{i}").items() if not k.startswith("pot_")} | {"age": 66}, rng) for i in range(80)]
        start = np.mean([r["evaluation"] for r in rows])
        for _ in range(5):
            rows = [G.progress({**r, "age": r["age"] + 1}, rng) for r in rows]
        self.assertLess(np.mean([r["evaluation"] for r in rows]), start - 2)

    def test_league_average_does_not_drift(self):
        rng = np.random.default_rng(7)
        df = pd.DataFrame([G.generate_gm(rng, "X", f"G{i}") for i in range(80)])
        for _ in range(15):
            df["age"] += 1
            df = G.progress_frame(df, rng)
        for a, target in G.GM_TARGET_MEAN.items():
            self.assertAlmostEqual(df[a].mean(), target, delta=3.0)

    def test_an_old_save_without_potentials_is_upgraded(self):
        rng = np.random.default_rng(8)
        old = pd.DataFrame([{"gm_id": "A", "name": "n", "age": 50, "negotiation": 60, "trading": 55}])
        out = G.progress_frame(old, rng)
        self.assertTrue(all(("pot_" + a) in out.columns and out["pot_" + a].notna().all() for a in G.PROGRESS_ATTRS))


if __name__ == "__main__":
    unittest.main()
