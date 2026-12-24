"""
Coachs emblématiques (Coaches/coach_legends.py).
    python -m unittest Tests.test_coach_legends -v
"""
import os
import shutil
import sys
import tempfile
import unittest
import unittest.mock

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from Coaches import coach_legends as L, coach_model as M, create_coaches as CC  # noqa: E402
from Game import presets, special_skills as SK  # noqa: E402


class InTemp(unittest.TestCase):
    def setUp(self):
        self.here, self.tmp = os.getcwd(), tempfile.mkdtemp()
        os.chdir(self.tmp)
        os.makedirs("Coaches")
        shutil.copytree(os.path.join(ROOT, "utils"), "utils")
        CC._NAMES.clear()

    def tearDown(self):
        os.chdir(self.here)
        shutil.rmtree(self.tmp, ignore_errors=True)


class Cards(unittest.TestCase):
    def test_ten_clean_cards(self):
        self.assertEqual(L.problems(), [])
        self.assertEqual(len(L.cards()), 10)

    def test_they_are_better_than_most_but_not_perfect(self):
        for k, c in L.cards().iterrows():
            self.assertGreaterEqual(M.role_rating(c, "HC"), 74, k)
            self.assertLessEqual(min(c[a] for a in M.ATTRS), 72, k)

    def test_files(self):
        self.assertIn(L.SEEN_PATH, presets.STATE_FILES)
        self.assertIn("coach_legends.csv", presets.FIXED_FILES)


class Arrival(InTemp):
    def career(self, years, seed=0):
        rng = np.random.default_rng(seed)
        for y in range(2026, 2026 + years):
            rows = [CC.create_coach(s) for s in ("OFF", "DEF") for _ in range(4)]
            got = L.arrive(rows, y, rng)
            self.assertEqual(len(rows), 8)
            if got:
                L.register(got[1], y, f"C{y}")
        return L.seen()

    def test_one_at_a_time_and_only_once(self):
        s = self.career(30)
        self.assertEqual(len(s), 10)
        self.assertEqual(s["coach_key"].nunique(), 10)
        self.assertEqual(s["year"].nunique(), 10)

    def test_never_a_long_wait(self):
        y = self.career(14, seed=5)["year"].tolist()
        self.assertLessEqual(max(b - a for a, b in zip(y, y[1:])), L.LONG_WAIT + 1)

    def test_the_class_keeps_its_size(self):
        with unittest.mock.patch.object(L, "CHANCE", 1.0):
            CC.generate_coaches(5, 5, 2, initial=True, legend_year=2027)
        co = pd.read_csv("Coaches/coaches.csv")
        self.assertEqual(len(co), 12)
        pid = L.seen()["coach_id"].iloc[0]
        row = co[co["coach_id"] == pid].iloc[0]
        self.assertEqual(row["name"], L.full_name(L.card_of(pid)))
        self.assertFalse(co.drop(columns=["secondary position", "former_player_id"]).isna().any().any())

    def test_a_retired_player_keeps_his_place(self):
        rows = [{"position": "QB", "former_player_id": "PLY1"}]
        with unittest.mock.patch.object(L, "draw", return_value="kai-nakoa-reyes"):
            self.assertIsNone(L.arrive(rows, 2027, np.random.default_rng(1)))

    def test_public_story_hides_the_flaw(self):
        L.register("rocco-bellandi", 2027, "C1")
        p = L.public("C1")
        self.assertEqual((p["nickname"], p["link"]["name"], p["link"]["coach_id"]), ("Sirens", "Thaddeus Whitlow", None))
        self.assertFalse({"flaw", "signature", "temperament"} & set(p))
        self.assertIsNone(L.public("C2"))
        self.assertEqual((L.skill("C1"), L.skill("C2")), ("leader", None))

    def test_ordinary_coaches_have_a_stable_temperament(self):
        t = [L.temperament(f"X{i}") for i in range(300)]
        self.assertEqual(t[0], L.temperament("X0"))
        self.assertTrue(30 < np.mean(t) < 50)

    def test_the_card_gives_the_skill_of_an_ai_coach(self):
        L.register("rocco-bellandi", 2027, "C1")
        pd.DataFrame([{"Team": "Bears", "Position": "HC", "Coach": "C1"}]).to_csv("Coaches/team_coaches.csv", index=False)
        pd.DataFrame([{"coach_id": "C1", "name": "BELLANDI  Rocco"}]).to_csv("Coaches/coaches.csv", index=False)
        self.assertEqual(SK._ai_teams()["Bears"], {"leader"})


if __name__ == "__main__":
    unittest.main()
