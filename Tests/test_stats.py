"""
Tests des statistiques individuelles (Game/stats.py), de la forme mesurée et du moteur de match calibré.
    python -m unittest Tests.test_stats -v
"""
import os
import sys
import unittest

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Game import player_status as PS, stats as ST  # noqa: E402


def row(**kw):
    base = {c: 0 for c in ST.COUNTING}
    base.update({"player_id": "P", "name": "X", "team": "T", "position": "QB"})
    base.update(kw)
    return base


def frame(*rows):
    return pd.DataFrame(list(rows))


class PasserRating(unittest.TestCase):
    def test_known_values(self):
        self.assertAlmostEqual(float(ST.passer_rating(30, 20, 250, 2)), 114.58, places=1)     # exemple de la définition NFL
        self.assertAlmostEqual(float(ST.passer_rating(10, 10, 300, 4)), 158.33, places=1)     # note parfaite
        self.assertAlmostEqual(float(ST.passer_rating(10, 0, 0, 0)), 39.58, places=1)         # 0 réussite, 0 yard : intercepts non comptés

    def test_zero_attempts_does_not_crash(self):
        self.assertTrue(np.isfinite(float(ST.passer_rating(0, 0, 0, 0))))


class Totals(unittest.TestCase):
    def test_totals_sum_across_games(self):
        g = frame(row(player_id="A", game_id=1, pass_att=30, pass_cmp=20, pass_yds=250, pass_td=2),
                  row(player_id="A", game_id=2, pass_att=20, pass_cmp=10, pass_yds=100, pass_td=0),
                  row(player_id="B", game_id=1, position="RB", rush_att=10, rush_yds=50))
        t = ST.season_totals(g).set_index("player_id")
        self.assertEqual((t.loc["A", "pass_att"], t.loc["A", "pass_yds"], t.loc["A", "games"]), (50, 350, 2))
        self.assertAlmostEqual(t.loc["B", "ypc"], 5.0)

    def test_empty_input(self):
        self.assertEqual(len(ST.season_totals(None)), 0)
        self.assertEqual(len(ST.season_totals(pd.DataFrame())), 0)

    def test_leaders_are_sorted_and_respect_minimums_with_a_fallback(self):
        g = frame(row(player_id="A", pass_att=200, pass_cmp=130, pass_yds=1500), row(player_id="B", pass_att=30, pass_cmp=25, pass_yds=2000),
                  row(player_id="C", pass_att=150, pass_cmp=90, pass_yds=1000))
        lead = ST.leaders(ST.season_totals(g))["Passing Yards"]
        self.assertEqual([p["player_id"] for p in lead], ["A", "C"])                          # B n'a pas 100 tentatives
        early = ST.leaders(ST.season_totals(frame(row(player_id="B", pass_att=30, pass_yds=200))))["Passing Yards"]
        self.assertEqual(early[0]["player_id"], "B")                                          # début de saison : repli sans minimum


class Performance(unittest.TestCase):
    def test_a_great_game_scores_high_and_a_bad_one_low(self):
        good = ST.performance(frame(row(pass_att=30, pass_cmp=24, pass_yds=330, pass_td=3)))[0]
        poor = ST.performance(frame(row(pass_att=30, pass_cmp=11, pass_yds=110, pass_td=0)))[0]
        self.assertGreater(good, 65)
        self.assertLess(poor, 40)

    def test_small_samples_are_shrunk_toward_fifty(self):
        small = ST.performance(frame(row(pass_att=5, pass_cmp=5, pass_yds=100, pass_td=1)))[0]
        big = ST.performance(frame(row(pass_att=30, pass_cmp=30, pass_yds=360, pass_td=4)))[0]
        self.assertLess(abs(small - 50), abs(big - 50))

    def test_rushers_receivers_defenders_and_kickers(self):
        p = ST.performance(frame(
            row(position="RB", rush_att=20, rush_yds=140, rush_td=1),
            row(position="RB", rush_att=20, rush_yds=40),
            row(position="WR", targets=10, rec=8, rec_yds=130, rec_td=1),
            row(position="WR", targets=10, rec=3, rec_yds=20),
            row(position="LB", tackles=10, tfl=2),
            row(position="LB", tackles=0),
            row(position="K", fga=3, fgm=3),
            row(position="K", fga=3, fgm=0)))
        self.assertGreater(p[0], 60); self.assertLess(p[1], 45)
        self.assertGreater(p[2], 60); self.assertLess(p[3], 45)
        self.assertGreater(p[4], 60); self.assertLess(p[5], 45)
        self.assertGreater(p[6], 55); self.assertLess(p[7], 45)

    def test_always_bounded(self):
        p = ST.performance(frame(row(pass_att=60, pass_cmp=60, pass_yds=900, pass_td=9), row(position="LB", tackles=40, tfl=20),
                                 row(position="RB", rush_att=40, rush_yds=900, rush_td=9)))
        self.assertTrue(p.between(0, 100).all())

    def test_week_performances_include_quiet_starters(self):
        starters = pd.DataFrame({"player_id": ["Q", "W", "L", "O"], "position": ["QB", "WR", "LB", "OL"]})
        stats = frame(row(player_id="Q", pass_att=30, pass_cmp=22, pass_yds=300, pass_td=2), row(player_id="W", position="WR", targets=8, rec=6, rec_yds=100))
        perf = ST.week_performances(stats, starters)
        self.assertEqual(set(perf), {"Q", "W", "L"})                  # l'OL n'a pas de statistiques : forme synthétique
        self.assertLess(perf["L"], 50)                                # un défenseur sans plaquage a joué un match discret
        self.assertGreater(perf["Q"], 60)


class Awards(unittest.TestCase):
    def test_mvp_comes_from_a_winning_team_and_rookie_is_a_rookie(self):
        t = ST.season_totals(frame(
            row(player_id="A", name="A", team="Win", pass_att=500, pass_cmp=350, pass_yds=4500, pass_td=35),
            row(player_id="B", name="B", team="Lose", pass_att=500, pass_cmp=350, pass_yds=4600, pass_td=35),
            row(player_id="R", name="R", team="Lose", position="WR", targets=100, rec=70, rec_yds=1000, rec_td=6),
            row(player_id="D", name="D", team="Win", position="LB", tackles=140, tfl=15)))
        a = ST.awards(t, {"Win": 14, "Lose": 3}, rookies={"R"})
        self.assertEqual(a["MVP"]["player_id"], "A")
        self.assertEqual(a["Offensive Rookie of the Year"]["player_id"], "R")
        self.assertIsNone(a["Defensive Rookie of the Year"])
        self.assertIsNone(a["Coach of the Year"])
        self.assertEqual(a["Best defensive player"]["player_id"], "D")

    def test_offensive_player_is_judged_against_his_position(self):
        qbs = [row(player_id=f"Q{i}", name=f"Q{i}", team="T", pass_att=500, pass_cmp=350, pass_yds=4500 - 20 * i, pass_td=35) for i in range(10)]
        backs = [row(player_id=f"R{i}", name=f"R{i}", team="T", position="RB", rush_att=300, rush_yds=1900 if i == 0 else 1100, rush_td=14 if i == 0 else 8) for i in range(10)]
        a = ST.awards(ST.season_totals(frame(*qbs, *backs)))
        self.assertEqual((a["MVP"]["position"], a["Best offensive player"]["player_id"]), ("QB", "R0"))

    def test_sacks_and_interceptions_count_for_the_defender(self):
        a = ST.awards(ST.season_totals(frame(row(player_id="T", name="T", team="X", position="LB", tackles=110), row(player_id="S", name="S", team="X", position="DL", tackles=60, tfl=18, sacks=16))))
        self.assertEqual(a["Best defensive player"]["player_id"], "S")

    def test_empty_season(self):
        self.assertEqual(ST.awards(ST.season_totals(None)), {})


class MeasuredForm(unittest.TestCase):
    def setUp(self):
        self.players = pd.DataFrame({"player_id": ["A", "B"], "position": ["WR", "WR"], "grade": [80.0, 80.0], "durability": [90, 90],
                                     "team": ["T", "T"], "starter": [True, True]})
        self.status = PS.ensure(PS.empty_status(), pd.DataFrame({"player_id": ["A", "B"]}), ["A", "B"])

    def test_measured_performance_moves_the_form(self):
        rng = np.random.default_rng(0)
        out, _ = PS.week_update(self.status, self.players, {"T": (0.0, 0.0)}, rng, measured={"A": 95.0, "B": 5.0})
        st = out.set_index("player_id")["production"]
        self.assertGreater(st["A"], 50 + 5)
        self.assertLess(st["B"], 50 - 5)

    def test_without_measure_the_synthetic_form_still_applies(self):
        out, _ = PS.week_update(self.status, self.players, {"T": (0.0, 0.0)}, np.random.default_rng(1))
        self.assertTrue(out["games"].eq(1).all() or out["injured_weeks"].gt(0).any())


if __name__ == "__main__":
    unittest.main()
