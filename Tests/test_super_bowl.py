"""
MVP du Super Bowl (Game/super_bowl.py) : toujours un joueur du vainqueur, enregistré avec les trophées de la saison.
    python -m unittest Tests.test_super_bowl -v
"""
import os
import shutil
import tempfile
import unittest
from unittest import mock

import pandas as pd

from Game import hall_of_fame as H, super_bowl as SB

STATS = {"q": {"team": "Bears", "name": "FIELDS  Max", "position": "QB", "pass_yds": 280, "pass_td": 3, "int_thrown": 0},
         "w": {"team": "Bears", "name": "MOORE  Al", "position": "WR", "rec_yds": 90, "rec_td": 1},
         "l": {"team": "Lions", "name": "GOFF  Jim", "position": "QB", "pass_yds": 450, "pass_td": 5}}


class SuperBowlMvp(unittest.TestCase):
    def setUp(self):
        old, tmp = os.getcwd(), tempfile.mkdtemp()
        os.chdir(tmp)
        self.addCleanup(lambda: (os.chdir(old), shutil.rmtree(tmp, ignore_errors=True)))
        os.makedirs("Players")
        os.makedirs("Games/2030/GameLogs")

    def test_the_best_player_of_the_winner(self):
        m = SB.mvp(STATS, {"Lions": 35, "Bears": 38})
        self.assertEqual((m["player_id"], m["team"], m["position"], m["name"]), ("q", "Bears", "QB", "FIELDS  Max"))
        self.assertIn("3 TD passes", m["line"])
        self.assertIsNone(SB.mvp(STATS, {"Lions": 20, "Bears": 20}))
        self.assertIsNone(SB.mvp({}, {"Lions": 20, "Bears": 21}))

    def test_a_defender_can_win_it(self):
        stats = {**STATS, "q": {**STATS["q"], "pass_yds": 140, "pass_td": 0, "int_thrown": 2}, "w": {**STATS["w"], "rec_td": 0},
                 "d": {"team": "Bears", "name": "MACK  Bo", "position": "LB", "tackles": 7, "sacks": 2, "forced_fum": 1}}
        self.assertEqual(SB.mvp(stats, {"Lions": 9, "Bears": 13})["player_id"], "d")

    def test_same_player_from_the_files(self):
        self.assertIsNone(SB.from_files(2030))
        pd.DataFrame([{"Home": "Lions", "Away": "Bears", "Home_Score": 35, "Away_Score": 38}]).to_csv("Games/2030/super_bowl_result.csv", index=False)
        pd.DataFrame([{"game_id": "SB", "player_id": p, **v} for p, v in STATS.items()]).to_csv("Games/2030/GameLogs/SB_player_stats.csv", index=False)
        self.assertEqual(SB.from_files(2030), SB.mvp(STATS, {"Lions": 35, "Bears": 38}))

    def test_kept_in_the_history_and_counted_for_the_hall_of_fame(self):
        best = SB.mvp(STATS, {"Lions": 35, "Bears": 38})
        H.record_season(2029, None, {}, "Lions", "Bears")
        H.record_season(2030, None, {SB.TITLE: best}, "Bears", "Lions")
        new, old = H.super_bowls()
        self.assertEqual((new["year"], new["champion"], new["runner_up"], new["mvp"]["player_id"]), (2030, "Bears", "Lions", "q"))
        self.assertIsNone(old["mvp"])                                         # saison d'avant ce trophée
        self.assertIn(SB.TITLE, H.POINTS)
        career = pd.DataFrame([{"player_id": p, "name": p, "position": "QB", "seasons": 5, "score": 100, "team": "Bears"} for p in ("q", "z")])
        sc = H.score_players(career).set_index("player_id")["total"]
        self.assertAlmostEqual(sc["q"] - sc["z"], H.POINTS[SB.TITLE], places=1)

    def test_honor_tags_on_the_player_sheet(self):
        """Une étiquette par honneur, avec ses années ; toute l'équipe championne a sa bague, remplaçants compris."""
        squad = pd.DataFrame([{"player_id": p, "name": p, "team_name": t, "position": "QB", "grade": g, "starter": s}
                              for p, t, g, s in (("q", "Bears", 90, True), ("bench", "Bears", 40, False), ("l", "Lions", 85, True))])
        with mock.patch.object(H, "conferences", lambda: {"Bears": "NFC", "Lions": "NFC"}):
            for year in (2030, 2031):
                H.record_season(year, squad, {"MVP": {"player_id": "q"}, SB.TITLE: {"player_id": "q"}, "Offensive Rookie of the Year": {"player_id": "l"}} if year == 2030 else {}, "Bears", "Lions")
            got = {p: {t["label"]: t["years"] for t in H.tags(p)} for p in ("q", "bench", "l", "nobody")}
        self.assertEqual(got["q"], {"MVP": [2030], "SB MVP": [2030], "SB Champ": [2030, 2031], "All-Pro": [2030, 2031]})
        self.assertEqual(got["bench"]["SB Champ"], [2030, 2031])
        self.assertEqual(got["l"], {"OROY": [2030], "Pro Bowl": [2030, 2031]})
        self.assertEqual(got["nobody"], {})

    def test_rings_won_before_the_squads_were_kept(self):
        pd.DataFrame([[2029, "Bears", "Lions"]], columns=["year", "champion", "runner_up"]).to_csv(H.CHAMPIONS, index=False)
        pd.DataFrame([["q", 2029, "Bears", "QB", 90, 1, True], ["b", 2029, "Bears", "QB", 60, 9, False]], columns=["player_id", "year", "team", "position", "grade", "rank", "starter"]).to_csv(H.GRADES, index=False)
        self.assertEqual((H.ring_years("q"), H.ring_years("b")), ([2029], []))


if __name__ == "__main__":
    unittest.main()
