"""
All-Pro et Pro Bowl à la production (Game/production.py) et travail de l'ombre crédité par les deux moteurs (FootballEngine/credit.py).
    python -m unittest Tests.test_production -v
"""
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from FootballEngine import credit as C, roster  # noqa: E402
from FootballEngine.game import STAT_FIELDS, simulate_game  # noqa: E402
from Game import hall_of_fame as H, pro_bowl as PB, production as P, stats as ST  # noqa: E402


def line(pid, pos, team="Bears", **kw):
    return {"game_id": 1, "player_id": pid, "name": pid, "team": team, "position": pos, **{c: 0 for c in ST.COUNTING}, **kw}


class Honors(unittest.TestCase):
    def setUp(self):
        old, tmp = os.getcwd(), tempfile.mkdtemp()
        os.chdir(tmp)
        self.addCleanup(lambda: (os.chdir(old), shutil.rmtree(tmp, ignore_errors=True)))
        os.makedirs("Players")
        os.makedirs("Games/2030")
        pd.DataFrame([line("good", "QB", pass_att=550, pass_yds=4600, pass_td=38, int_thrown=8), line("famous", "QB", pass_att=550, pass_yds=3500, pass_td=18, int_thrown=17),
                      line("wall", "OL", pass_blocks=600, press_allowed=12, run_blocks=400, run_wins=385), line("sieve", "OL", pass_blocks=600, press_allowed=45, sacks_allowed=12, run_blocks=400, run_wins=320),
                      ]).to_csv("Games/2030/player_stats.csv", index=False)

    SQUAD = pd.DataFrame([{"player_id": p, "position": pos, "grade": g, "team_name": "Bears", "Team": "Bears", "Conference": "NFC", "starter": True, "name": p}
                          for p, pos, g in (("good", "QB", 74), ("famous", "QB", 95), ("rested", "QB", 99), ("wall", "OL", 70), ("sieve", "OL", 92), ("p1", "P", 60), ("p2", "P", 80))])

    def test_the_field_decides_not_the_rating(self):
        H.record_season(2030, self.SQUAD, {}, "Bears", "Lions")
        rank = H._history().set_index("player_id")["rank"]
        self.assertEqual([rank["good"], rank["famous"], rank["rested"]], [1, 2, 3])             # le mieux noté n'a pas joué : dernier
        self.assertEqual([rank["wall"], rank["sieve"]], [1, 2])
        self.assertEqual([rank["p2"], rank["p1"]], [1, 2])                                      # personne n'a de statistiques à ce poste : la note départage
        with mock.patch.object(H, "conferences", lambda: {"Bears": "NFC"}):
            self.assertEqual(H.honor_years("good")[0], [2030])
            self.assertEqual(H.honor_years("rested")[0], [])

    def test_the_pro_bowl_game_picks_the_same_men(self):
        with mock.patch.object(PB, "_unavailable", return_value={}), mock.patch.object(PB, "finalists", return_value=set()), mock.patch.dict(H.PRO_BOWL_SLOTS, {"QB": 1, "OL": 1}):
            got = [r["player_id"] for r in PB.selection({"year": 2030}, self.SQUAD)["NFC"]["players"]]
        self.assertIn("good", got)
        self.assertIn("wall", got)
        self.assertNotIn("famous", got)
        self.assertNotIn("sieve", got)

    def test_interceptions_cost_the_mvp(self):
        t = ST.season_totals(pd.DataFrame([line("a", "QB", pass_yds=4000, pass_td=30, int_thrown=25), line("b", "QB", pass_yds=3900, pass_td=30, int_thrown=5)]))
        self.assertEqual(ST.awards(t)["MVP"]["player_id"], "b")


class Credit(unittest.TestCase):
    def setUp(self):
        old = os.getcwd()
        os.chdir(ROOT)
        self.addCleanup(os.chdir, old)

    def test_both_engines_count_the_same_work(self):
        self.assertTrue(set(C.FIELDS) <= set(STAT_FIELDS) and set(C.FIELDS) <= set(ST.COUNTING))
        seen = {}
        for engine in ("abstract", "2d"):
            rows = []
            for k in range(16):
                r = simulate_game(roster.load_team("Colts"), roster.load_team("Jets"), seed=k, engine=engine, keep_traces=False)
                rows += list(r.stats.values())
            d = pd.DataFrame(rows)
            ol = d[d["position"] == "OL"]
            for good, whole in (("run_wins", "run_blocks"), ("press_allowed", "pass_blocks"), ("sacks_allowed", "press_allowed"), ("cov_cmp", "cov_targets")):
                self.assertTrue((d[good] <= d[whole]).all(), (engine, good))
            self.assertLessEqual(d["sacks_allowed"].sum(), d["sacks"].sum())
            self.assertEqual(d["cov_yds"].sum() <= d["rec_yds"].sum(), True)
            seen[engine] = (ol["press_allowed"].sum() / ol["pass_blocks"].sum(), ol["run_wins"].sum() / ol["run_blocks"].sum())
        self.assertAlmostEqual(seen["abstract"][0], seen["2d"][0], delta=0.03)
        self.assertAlmostEqual(seen["abstract"][1], seen["2d"][1], delta=0.08)


if __name__ == "__main__":
    unittest.main()
