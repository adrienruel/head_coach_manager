"""Saison universitaire légère : calendrier, bilans, statistiques des prospects. Tout se passe dans un dossier temporaire."""
import os
import shutil
import sys
import tempfile
import time
import unittest

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from Draft import college_season as cs  # noqa: E402


def synthetic_prospects(n=420, seed=3):
    """Classe de prospects fabriquée pour le test (ne dépend d'aucun fichier de partie)."""
    rng = np.random.default_rng(seed)
    colleges = pd.read_csv("Draft/colleges.csv")["college"].tolist()
    positions = ["QB"] * 25 + ["RB"] * 40 + ["WR"] * 55 + ["TE"] * 30 + ["OL"] * 75 + ["DL"] * 65 + ["LB"] * 45 + ["CB"] * 40 + ["S"] * 30 + ["K"] * 8 + ["P"] * 7
    df = pd.DataFrame({"player_id": [f"PLY{i:06d}" for i in range(n)], "name": [f"NOM{i}  First Name" for i in range(n)], "position": positions[:n],
                       "college": rng.choice(colleges, n), "production": np.clip(rng.normal(50, 18, n), 0, 100).round(1), "age": rng.integers(20, 25, n)})
    return df


class InTemp(unittest.TestCase):
    def setUp(self):
        self._cwd = os.getcwd()
        self.tmp = tempfile.TemporaryDirectory()
        os.makedirs(os.path.join(self.tmp.name, "Draft"))
        os.chdir(self.tmp.name)
        from Draft import colleges
        colleges.generate_colleges(seed=1)                           # programmes universitaires : fichier recréé dans le dossier temporaire
        synthetic_prospects().to_csv("Draft/all_prospects_ratings.csv", index=False)
        cs.reset_season(2030)

    def tearDown(self):
        os.chdir(self._cwd)
        self.tmp.cleanup()


class Season(InTemp):
    def test_weeks_advance_and_stop_after_the_bowls(self):
        self.assertEqual(cs.class_info(), {"draft_year": 2030, "week": 0})
        self.assertEqual(cs.advance_week(), 1)
        cs.advance_to(99)
        self.assertEqual(cs.class_info()["week"], cs.LAST_WEEK)
        self.assertIsNone(cs.advance_week())
        games = pd.read_csv(cs.GAMES_PATH)
        self.assertEqual(sorted(games["week"].unique()), list(range(1, cs.LAST_WEEK + 1)))
        self.assertTrue((games.groupby("week").size() == 32).all())

    def test_standings_add_up(self):
        cs.advance_to(6)
        st = cs.standings()
        self.assertEqual(int(st["wins"].sum()), int(st["losses"].sum()))
        self.assertEqual(int((st["wins"] + st["losses"]).sum()), 2 * 32 * 6)
        self.assertEqual(st.iloc[0]["rank"], 1)
        self.assertEqual(len(cs.ranking(25)), 25)

    def test_best_programs_win_more_often(self):
        cs.advance_to(cs.LAST_WEEK)
        st = cs.standings().set_index("college")
        top = ["Alabama", "Georgia", "Ohio State", "Michigan", "Texas", "LSU"]
        bottom = ["Troy", "Marshall", "Air Force", "Western Kentucky", "Toledo", "Fresno State"]
        self.assertGreater(st.loc[top, "wins"].mean(), st.loc[bottom, "wins"].mean())

    def test_stats_follow_production_and_the_season_is_deterministic(self):
        cs.advance_to(cs.LAST_WEEK)
        stats = pd.read_csv(cs.STATS_PATH).set_index("player_id")
        pros = pd.read_csv("Draft/all_prospects_ratings.csv").drop_duplicates("player_id").set_index("player_id")
        qb = pros[pros["position"] == "QB"].join(stats)
        self.assertGreater(qb["pass_yds"].corr(qb["production"]), 0.3)
        self.assertTrue(qb["games"].between(8, 13).all())
        rb = pros[pros["position"] == "RB"].join(stats)
        self.assertGreater(rb["rush_yds"].mean(), 150)
        first = stats["pass_yds"].sum()
        cs.reset_season(2030)
        cs.advance_to(cs.LAST_WEEK)
        self.assertEqual(pd.read_csv(cs.STATS_PATH)["pass_yds"].sum(), first)

    def test_leaders_and_results(self):
        cs.advance_to(5)
        top = cs.leaders("QB", 5)
        self.assertEqual(len(top), 5)
        self.assertEqual([r["score"] for r in top], sorted((r["score"] for r in top), reverse=True))
        self.assertIn("pass_yds", top[0]["line"])
        self.assertTrue(cs.results())
        self.assertEqual(cs.leaders("OL", 3)[0]["line"], {})

    def test_it_is_light(self):
        t = time.time()
        cs.advance_to(cs.LAST_WEEK)
        self.assertLess(time.time() - t, 5.0)


if __name__ == "__main__":
    unittest.main()
