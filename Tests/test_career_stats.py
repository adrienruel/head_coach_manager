"""Historique compact des statistiques (Game/career_stats.py) : archivage, saisons archivées consultables, courbes, historique d'équipe."""
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import pandas as pd  # noqa: E402

from Game import career_stats, stats as game_stats, stats_view  # noqa: E402


def per_game(year, scale=1.0):
    rows = []
    for week in range(1, 11):
        for pid, name, team, pos, extra in (("Q1", "Quinn", "Bears", "QB", {"pass_att": 30, "pass_cmp": 20, "pass_yds": int(240 * scale), "pass_td": 2}),
                                            ("Q2", "Quade", "Jets", "QB", {"pass_att": 30, "pass_cmp": 18, "pass_yds": 200, "pass_td": 1}),
                                            ("R1", "Rory", "Bears", "RB", {"rush_att": 18, "rush_yds": int(80 * scale), "rush_td": 1}),
                                            ("L1", "Lou", "Jets", "LB", {"tackles": 7, "sacks": 1})):
            r = {"player_id": pid, "name": name, "team": team, "position": pos, "game_id": f"{year}-{week}", "week": week}
            r.update({c: 0 for c in game_stats.COUNTING})
            r.update(extra)
            rows.append(r)
    return pd.DataFrame(rows)


class CareerStats(unittest.TestCase):
    def setUp(self):
        self.old = os.getcwd()
        self.tmp = tempfile.mkdtemp()
        os.chdir(self.tmp)
        os.makedirs("Players")
        for y, scale in ((2030, 1.0), (2031, 1.2)):
            os.makedirs(f"Games/{y}")
            per_game(y, scale).to_csv(game_stats.season_path(y), index=False)

    def tearDown(self):
        os.chdir(self.old)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_archive_keeps_one_line_per_player_and_season(self):
        self.assertEqual(career_stats.archive(), [2030, 2031])
        df = career_stats.load_archive()
        self.assertEqual(len(df), 8)
        q = df[(df["player_id"] == "Q1") & (df["year"] == 2030)].iloc[0]
        self.assertEqual((int(q["games"]), int(q["pass_yds"])), (10, 2400))
        self.assertTrue(40 <= q["perf"] <= 100)
        career_stats.archive([2031])                                  # réécrire une saison ne la duplique pas
        self.assertEqual(len(career_stats.load_archive()), 8)

    def test_history_survives_the_removal_of_detailed_seasons(self):
        career_stats.archive()
        shutil.rmtree("Games/2030")                                     # un preset ne garde que 2 saisons détaillées
        t = career_stats.season_table()
        self.assertEqual(sorted(t["year"].unique()), [2030, 2031])
        self.assertIn(2030, stats_view.available_years())
        old = stats_view.league_stats(2030)
        self.assertTrue(old["archived"])
        self.assertEqual(old["players"]["Passes"]["rows"][0]["player_id"], "Q1")

    def test_current_season_is_read_live_before_archiving(self):
        t = career_stats.season_table()
        self.assertEqual(int(t[(t["player_id"] == "R1") & (t["year"] == 2031)]["rush_yds"].iloc[0]), 960)

    def test_curves_team_history_and_leaders(self):
        t = career_stats.season_table()
        c = career_stats.player_curves(t, "Q1")
        self.assertEqual([p["year"] for p in c["points"]], [2030, 2031])
        self.assertEqual(c["main"], "pass_yds")
        self.assertEqual(c["points"][0]["peer_pass_yds"], 2200.0)       # moyenne des QB titulaires de la saison
        h = career_stats.team_history(t, "Bears")
        self.assertEqual(h[0]["year"], 2031)
        self.assertEqual(h[0]["leaders"]["Course"]["player_id"], "R1")
        lead = career_stats.leaders_by_season(t, "pass_yds")
        self.assertEqual(lead[0]["rows"][0]["player_id"], "Q1")
        with self.assertRaises(ValueError):
            career_stats.leaders_by_season(t, "nope")

    def test_old_replays_are_purged(self):
        from FootballEngine import adapter
        for y in (2030, 2031):
            os.makedirs(f"Games/{y}/GameLogs", exist_ok=True)
            open(adapter.replay_path(y, "g1"), "wb").close()
            open(f"Games/{y}/GameLogs/g1.csv", "w").close()
        self.assertEqual(adapter.purge_replays(2031), 1)
        self.assertFalse(os.path.exists(adapter.replay_path(2030, "g1")))
        self.assertTrue(os.path.exists(adapter.replay_path(2031, "g1")))
        self.assertTrue(os.path.exists("Games/2030/GameLogs/g1.csv"))

    def test_presets_drop_the_history_of_another_game(self):
        from Game import presets
        self.assertIn(career_stats.PATH, presets.STATE_FILES)


if __name__ == "__main__":
    unittest.main()
