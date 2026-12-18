import os
import shutil
import tempfile
import unittest

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class CollegeStaff(unittest.TestCase):
    def setUp(self):
        self.old = os.getcwd()
        self.tmp = tempfile.mkdtemp()
        shutil.copytree(os.path.join(ROOT, "Coaches"), os.path.join(self.tmp, "Coaches"), ignore=shutil.ignore_patterns("__pycache__", "college_staff.csv"))
        os.makedirs(os.path.join(self.tmp, "Draft"))
        shutil.copy(os.path.join(ROOT, "Draft", "colleges.csv"), os.path.join(self.tmp, "Draft", "colleges.csv"))
        os.makedirs(os.path.join(self.tmp, "Teams"))
        shutil.copy(os.path.join(ROOT, "Teams", "team_info.csv"), os.path.join(self.tmp, "Teams", "team_info.csv"))
        os.chdir(self.tmp)
        from Game import coach_hiring
        self.hiring = coach_hiring
        self.year = 2030

    def tearDown(self):
        os.chdir(self.old)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_universities_take_coaches_but_never_head_coaches(self):
        before = pd.read_csv("Coaches/team_coaches.csv")
        offers = self.hiring.university_poaching(self.year, None, np.random.default_rng(1))
        after = pd.read_csv("Coaches/team_coaches.csv")
        self.assertEqual(offers, [])
        gone = set(before["Coach"]) - set(after["Coach"])
        self.assertTrue(5 <= len(gone) <= 90, len(gone))
        positions = before[before["Coach"].isin(gone)]["Position"]
        self.assertFalse(positions.isin(["HC", "SCOUT", "PHYSIO"]).any())
        from Game import college_staff
        self.assertTrue(gone <= college_staff.ids())

    def test_your_coaches_receive_an_offer_instead_of_leaving(self):
        before = pd.read_csv("Coaches/team_coaches.csv")
        team = before["Team"].iloc[0]
        offers = []
        for seed in range(12):
            offers += self.hiring.university_poaching(self.year + seed, team, np.random.default_rng(seed))
        after = pd.read_csv("Coaches/team_coaches.csv")
        mine_before = set(before[before["Team"] == team]["Coach"])
        self.assertTrue(offers)
        self.assertTrue(all(o["college"] and o["from_role"] != "HC" for o in offers))
        for o in offers:
            self.assertIn(o["coach_id"], mine_before | set(after[after["Team"] == team]["Coach"]))      # sa décision n'est pas encore prise

    def test_a_coach_at_a_university_is_not_free_for_the_ai(self):
        from Game import college_staff
        free = pd.read_csv("Coaches/coaches.csv")
        tc = pd.read_csv("Coaches/team_coaches.csv")
        free = free[~free["coach_id"].isin(set(tc["Coach"]))]
        ids = free["coach_id"].head(300).tolist()
        college_staff.add([[cid, "Alabama", self.year - 1] for cid in ids])
        tc = tc[tc["Position"] != "WR"]
        tc.to_csv("Coaches/team_coaches.csv", index=False)
        hires = self.hiring.fill_vacancies(self.year, tc["Team"].unique().tolist(), np.random.default_rng(2), roles=["WR"])
        self.assertTrue(hires)
        self.assertFalse({h["coach_id"] for h in hires} & set(ids))

    def test_hiring_a_university_coach_frees_him_from_the_university(self):
        from Game import college_staff
        free = pd.read_csv("Coaches/coaches.csv")
        cid = free[~free["coach_id"].isin(set(pd.read_csv("Coaches/team_coaches.csv")["Coach"]))]["coach_id"].iloc[0]
        college_staff.add([[cid, "Georgia", self.year - 1]])
        self.assertIn(cid, college_staff.ids())
        tc = pd.read_csv("Coaches/team_coaches.csv")
        self.hiring._apply(tc, [{"team": "Bills", "role": "WR", "coach_id": cid, "years": 2, "salary": 1e6}])
        self.assertNotIn(cid, college_staff.ids())

    def test_coaches_come_back_from_the_university_but_not_the_season_they_left(self):
        from Game import college_staff
        coaches, tc = self.hiring.load_all(self.year)
        free = coaches[~coaches["coach_id"].isin(set(tc["Coach"]))]["coach_id"].head(60).tolist()
        college_staff.add([[cid, "Alabama", self.year] for cid in free])                 # partis cette saison
        college_staff.offseason(self.year, coaches, tc, None, np.random.default_rng(3))
        self.assertTrue(set(free) <= college_staff.ids())
        gone = 0
        for k in range(1, 6):
            college_staff.offseason(self.year + k, coaches, tc, None, np.random.default_rng(10 + k))
        gone = len(set(free) - college_staff.ids())
        self.assertGreater(gone, 20)
        self.assertLess(gone, 60)

    def test_you_can_poach_him_in_the_market_at_a_premium(self):
        from Game import college_staff
        coaches, tc = self.hiring.load_all(self.year)
        free = coaches[~coaches["coach_id"].isin(set(tc["Coach"]))]
        cid = free["coach_id"].iloc[0]
        college_staff.add([[cid, "Georgia", self.year - 1]])
        save = {"year": self.year, "team": "Bills", "coach_market": {"round": 1, "rounds": 4, "bids": {}, "log": [], "over": False, "firing": False, "poach": []}}
        rows = self.hiring.candidates(save, "WR", limit=3000)["players"]
        row = next(r for r in rows if r["coach_id"] == cid)
        self.assertEqual(row["university"], "Georgia")
        plain = next((r for r in rows if r["coach_id"] != cid and not r["university"]), None)
        self.assertIsNotNone(plain)
        college_staff.add([[cid, "Georgia", self.year]])                                   # parti cette saison : introuvable
        rows = self.hiring.candidates(save, "WR", limit=3000)["players"]
        self.assertFalse(any(r["coach_id"] == cid for r in rows))


if __name__ == "__main__":
    unittest.main()
