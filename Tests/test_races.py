"""
La course aux playoffs et la course aux trophées (Game/races.py).
    python -m unittest Tests.test_races -v
"""
import os
import sys
import unittest
from unittest import mock

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
import Games.play_season as ps  # noqa: E402
from Game import races as R  # noqa: E402

INFO = ps._team_info()
TEAMS = list(INFO.index)


def season(weeks=18):
    """Une saison entière, chacun contre tous à son tour : le mieux classé de la liste gagne toujours."""
    ring, rows = TEAMS[:], []
    for w in range(weeks):
        rows += [{"Week": w + 1, "Home": ring[i], "Away": ring[31 - i]} for i in range(16)]
        ring = [ring[0], ring[-1], *ring[1:-1]]
    s = pd.DataFrame(rows)
    s["GameId"] = [str(i) for i in range(len(s))]
    s["Home_Score"] = [27 if TEAMS.index(h) < TEAMS.index(a) else 10 for h, a in zip(s["Home"], s["Away"])]
    s["Away_Score"] = 37 - s["Home_Score"]
    return s


class Playoffs(unittest.TestCase):
    def setUp(self):
        self.s = season()
        for name, value in (("_sched", self.s), ("_results", None)):
            fn = (lambda y: self.s) if value is not None else (lambda y, w: self.s[self.s["Week"] <= w][["Home", "Away", "Home_Score", "Away_Score"]])
            p = mock.patch.object(R, name, fn)
            p.start()
            self.addCleanup(p.stop)

    def test_the_picture_follows_the_official_seeding(self):
        p = R.picture({"year": 2999, "team": "Bears"}, 12)
        rec = ps._records(R._results(2999, 12), INFO)
        for c in p["confs"]:
            self.assertEqual([t["team"] for t in c["seeds"]], ps.conference_order(rec, INFO)[c["conf"]][:7])
            self.assertEqual(len({t["division"] for t in c["seeds"][:4]}), 4)      # quatre vainqueurs de division devant
            self.assertTrue(all(0 <= t["chance"] <= 100 for t in c["seeds"] + c["hunt"]))
        self.assertEqual(len(p["games"]), 6)
        self.assertFalse(p["final"])
        self.assertTrue(any(t["mine"] for c in p["confs"] for t in c["seeds"] + c["hunt"]))      # votre équipe est toujours sur le tableau

    def test_the_last_week_is_final(self):
        p = R.picture({"year": 2999, "team": "Bears"}, 18)
        self.assertTrue(p["final"])
        self.assertTrue(all(t["chance"] is None for c in p["confs"] for t in c["seeds"]))

    def test_chances_add_up_and_respect_what_is_settled(self):
        """Une équipe annoncée qualifiée ou éliminée l'est dans toutes les fins de saison tirées au sort."""
        settled = 0
        for week in (12, 14, 16, 17):
            rec = ps._records(R._results(2999, week), INFO)
            left = [(r.Home, r.Away) for r in self.s[self.s["Week"] > week].itertuples()]
            o, sure = R.odds(rec, INFO, left, week), R.locked(rec, INFO, left)
            self.assertAlmostEqual(sum(v[0] for v in o.values()), 14.0, places=6)
            self.assertAlmostEqual(sum(v[1] for v in o.values()), 8.0, places=6)
            for t, state in sure.items():
                self.assertEqual(o[t][0], 0.0 if state == "out" else 1.0, (week, t, state))
                if state == "division":
                    self.assertEqual(o[t][1], 1.0)
            settled += len(sure)
        self.assertGreaterEqual(settled, 3)

    def test_games_behind(self):
        r = lambda w, l: {"W": w, "L": l, "T": 0}      # noqa: E731
        self.assertEqual(R._behind(r(8, 4), r(7, 5)), 1.0)
        self.assertEqual(R._behind(r(8, 4), r(8, 4)), 0.0)


class Coach(unittest.TestCase):
    def test_the_surprise_beats_the_favorite(self):
        rec = {"Bears": {"W": 11, "L": 3, "T": 0}, "Chiefs": {"W": 12, "L": 2, "T": 0}, "Lions": {"W": 3, "L": 11, "T": 0}}
        names = pd.DataFrame({"Team": ["Bears", "Chiefs", "Lions"]})
        files = {"Coaches/team_coaches.csv": pd.DataFrame({"Team": ["Bears", "Chiefs", "Lions"], "Position": "HC", "Coach": ["A", "B", "C"]}), "Coaches/coaches.csv": pd.DataFrame({"coach_id": ["A", "B", "C"], "name": ["DOE  Sam", "ROE  Bill", "POE  Ed"]})}
        with mock.patch.object(ps, "_records", return_value=rec), mock.patch.object(R, "_results", return_value=None), mock.patch("Game.season.roster_strength", return_value=pd.Series({0: 0.2, 1: 1.0, 2: 0.5})), \
                mock.patch("Game.prime_time._table", return_value={"Bears": (4.0, 17), "Chiefs": (14.0, 17)}), mock.patch("Game.core.teams_info", return_value=names), mock.patch.object(R.pd, "read_csv", lambda p, **k: files[p]), \
                mock.patch.object(ps, "_team_info", return_value=None):
            top = R.coach_race({"year": 2999}, 15)
        self.assertEqual([c["name"] for c in top], ["Sam Doe", "Bill Roe"])               # une équipe qui perd n'a pas de candidat
        self.assertIn("after 4 wins", top[0]["line"])


if __name__ == "__main__":
    unittest.main()
