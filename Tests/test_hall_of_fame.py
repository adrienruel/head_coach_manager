"""Hall of Fame : mémoire de la ligue, score par poste, élection annuelle (éligibilité, classe, bulletin, premier vote)."""
import os
import shutil
import sys
import tempfile
import unittest

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from Game import hall_of_fame as H  # noqa: E402


def career(rows):
    """rows : (player_id, name, position, seasons, score de comptage)."""
    return pd.DataFrame([{"player_id": p, "name": n, "position": pos, "seasons": s, "score": sc, "team": "T"} for p, n, pos, s, sc in rows])


def grades(player, years, rank, team="T", position="OL", starter=True):
    return [[player, y, team, position, 80.0, rank, starter] for y in years]


class HOF(unittest.TestCase):
    def setUp(self):
        self.old = os.getcwd()
        self.tmp = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.tmp, "Players"))
        os.chdir(self.tmp)
        self.addCleanup(lambda: (os.chdir(self.old), shutil.rmtree(self.tmp, ignore_errors=True)))
        from unittest import mock
        patcher = mock.patch.object(H, "conferences", lambda: {"T": "AFC", "A": "AFC", "B": "NFC", "C": "AFC", "D": "NFC", "Champs": "AFC"})
        patcher.start()
        self.addCleanup(patcher.stop)

    def history(self, rows):
        pd.DataFrame(rows, columns=["player_id", "year", "team", "position", "grade", "rank", "starter"]).to_csv(H.GRADES, index=False)

    def test_lineman_without_statistics_can_qualify(self):
        """Un OL sans aucune statistique de comptage entre grâce à ses saisons All-Pro et à sa longévité."""
        self.history(grades("OL1", range(2030, 2042), rank=2) + grades("OL2", range(2030, 2042), rank=40))
        sc = H.score_players(career([("OL1", "Great Tackle", "OL", 12, 0), ("OL2", "Average Guard", "OL", 12, 0)]))
        top, other = sc.set_index("player_id").loc["OL1"], sc.set_index("player_id").loc["OL2"]
        self.assertEqual(top["allpro"], 12)
        self.assertGreater(top["total"], H.MIN_SCORE)
        self.assertLess(other["total"], H.MIN_SCORE)

    def test_lines_are_judged_on_honors_and_level(self):
        """OL / DL : les honneurs pèsent plus (x1,3) et le niveau compte ; un OL de haut niveau régulier mais sans All-Pro vaut moins qu'un All-Pro."""
        self.history(grades("OLa", range(2030, 2040), rank=1) + grades("OLb", range(2030, 2040), rank=12) + grades("WRa", range(2030, 2040), rank=1, position="WR"))
        sc = H.score_players(career([("OLa", "A", "OL", 10, 0), ("OLb", "B", "OL", 10, 0), ("WRa", "C", "WR", 10, 0)])).set_index("player_id")
        self.assertGreater(sc.loc["OLa", "total"], sc.loc["WRa", "total"])                 # même profil All-Pro : l'OL gagne le bonus ligne et le niveau
        self.assertGreater(sc.loc["OLa", "level"], sc.loc["OLb", "level"] - 0.01)
        self.assertGreater(sc.loc["OLa", "level"], 0)
        self.assertEqual(sc.loc["OLa", "production"], 0.0)

    def test_production_is_scaled_by_position(self):
        sc = H.score_players(career([("Q", "QB star", "QB", 15, 750), ("W", "WR star", "WR", 15, 270)])).set_index("player_id")
        self.assertAlmostEqual(sc.loc["Q", "production"], sc.loc["W", "production"], places=1)

    def test_honors_and_rings_count(self):
        self.history(grades("W", [2030, 2031], rank=1, team="Champs", position="WR"))
        pd.DataFrame([[2030, "MVP", "W", "W", "Champs", "WR", 50]], columns=["year", "title", "player_id", "name", "team", "position", "score"]).to_csv(H.HONORS, index=False)
        pd.DataFrame([[2030, "Champs", "Other"]], columns=["year", "champion", "runner_up"]).to_csv(H.CHAMPIONS, index=False)
        row = H.score_players(career([("W", "WR", "WR", 2, 50)])).iloc[0]
        self.assertEqual(row["rings"], 1)
        self.assertEqual(row["titles"], {"MVP": 1})
        self.assertIn("MVP", H.summary(row))

    def test_record_season_is_idempotent_and_ranks_by_position(self):
        players = pd.DataFrame({"player_id": ["A", "B", "C"], "team_name": ["T1", "T2", "T3"], "position": ["QB", "QB", "QB"], "grade": [90.0, 80.0, 70.0],
                                "starter": [True, True, False]})
        awards = {"MVP": {"player_id": "A", "name": "A", "team": "T1", "position": "QB", "score": 10.0}, "Rookie of the Year": None}
        H.record_season(2030, players, awards, "T1", "T2")
        H.record_season(2030, players, awards, "T1", "T2")
        g = H._history()
        self.assertEqual(len(g[g["year"] == 2030]), 3)                            # C est dans la zone Pro Bowl : conservé
        self.assertEqual(int(g[g["player_id"] == "A"]["rank"].iloc[0]), 1)
        self.assertEqual(len(pd.read_csv(H.HONORS)), 1)
        self.assertEqual(len(pd.read_csv(H.CHAMPIONS)), 1)

    def candidates_for(self, year, rows, retired):
        from unittest import mock
        table = pd.DataFrame([{"player_id": p, "year": y, "name": n, "team": "T", "position": pos} for p, n, pos, y in rows])
        with mock.patch("Game.career_stats.season_table", return_value=table):
            from Game import records
            return H.candidates(year, career=career([(p, n, pos, 12, 0) for p, n, pos, _ in rows]), retired=set(retired))

    def test_wait_period_and_ballot_limit(self):
        self.history(grades("G", range(2020, 2033), rank=1))
        rows = [("G", "Great", "OL", 2032)]
        self.assertTrue(self.candidates_for(2036, rows, ["G"]).empty)                 # retiré depuis 4 saisons seulement
        self.assertEqual(len(self.candidates_for(2037, rows, ["G"])), 1)             # 5 saisons : éligible
        self.assertTrue(self.candidates_for(2037, rows, []).empty)                    # toujours en activité
        pd.DataFrame({"player_id": ["G"], "ballots": [H.BALLOT_YEARS]}).to_csv(H.BALLOT, index=False)
        self.assertTrue(self.candidates_for(2037, rows, ["G"]).empty)                 # sorti du bulletin

    def test_election_class_size_first_ballot_and_no_double_vote(self):
        rows = []
        cand = pd.DataFrame([{"player_id": f"P{i}", "name": f"N{i}", "position": "QB", "seasons": 14, "total": 60.0 + i, "allpro": 3, "probowl": 1, "rings": 0,
                              "titles": {}, "ballots": 0} for i in range(7)] +
                            [{"player_id": "S", "name": "Superstar", "position": "WR", "seasons": 15, "total": 120.0, "allpro": 9, "probowl": 2, "rings": 3,
                              "titles": {"MVP": 2}, "ballots": 0},
                             {"player_id": "W", "name": "Weak", "position": "WR", "seasons": 8, "total": 30.0, "allpro": 0, "probowl": 1, "rings": 0, "titles": {}, "ballots": 0}])
        new = H.elect(2040, cand)
        names = {m["player_id"] for m in new}
        self.assertEqual(len(new), H.CLASS_MAX)                                    # la classe est limitée
        self.assertIn("S", names)
        self.assertNotIn("W", names)                                                # sous le seuil
        self.assertTrue(next(m for m in new if m["player_id"] == "S")["first_ballot"])
        again = H.elect(2040, cand)                                                 # une seule élection par année
        self.assertEqual(len(H.members()), H.CLASS_MAX)
        self.assertEqual({m["player_id"] for m in again}, names)
        votes = H.ballot().set_index("player_id")["ballots"]
        self.assertEqual(int(votes["P0"]), 1)                                       # recalé : un vote de plus
        self.assertNotIn("W", votes.index)
        self.assertEqual(H.induction_year("S"), 2040)
        self.assertIsNone(H.induction_year("P0"))

    def test_all_pro_and_pro_bowl_teams(self):
        """All-Pro : 1re équipe de la ligue ; Pro Bowl : classement par conférence (3 QB, 4 WR, 8 OL...), pas 3,5 fois les places de la ligue."""
        qbs = [["Q1", 2030, "A", "QB", 90.0, 1, True], ["Q2", 2030, "B", "QB", 85.0, 2, True], ["Q3", 2030, "C", "QB", 80.0, 3, True], ["Q4", 2030, "D", "QB", 75.0, 4, True],
               ["Q5", 2030, "A", "QB", 70.0, 5, True], ["Q6", 2030, "C", "QB", 65.0, 6, True], ["Q7", 2030, "A", "QB", 60.0, 7, True]]
        wrs = [[f"W{i}", 2030, "A" if i % 2 else "B", "WR", 90.0 - i, i, True] for i in range(1, 11)]
        self.history(qbs + wrs + [["Q1", 2031, "A", "QB", 91.0, 1, True]])
        ids = [r[0] for r in qbs + wrs]
        pd.DataFrame({"player_id": ids, "name": [f"n{p}" for p in ids]}).to_csv("Players/all_players_ratings.csv", index=False)
        t = H.teams_of_year(2030)
        ap = {g["position"]: [p["player_id"] for p in g["players"]] for g in t["all_pro"]}
        pb = {g["position"]: [p["player_id"] for p in g["players"]] for g in t["pro_bowl"]}
        self.assertEqual(ap["QB"], ["Q1"])
        self.assertEqual(ap["WR"], ["W1", "W2", "W3"])                                   # 3 WR dans l'équipe All-Pro
        self.assertEqual(sorted(pb["QB"]), ["Q1", "Q2", "Q3", "Q4", "Q5"])                   # 3 par conférence : AFC (Q1, Q3, Q5 ; Q6 et Q7 restent dehors) et NFC (Q2, Q4)
        self.assertNotIn("Q6", pb["QB"])
        afc = [p for g in t["pro_bowl"] if g["position"] == "WR" for p in g["players"] if p["conference"] == "AFC"]
        self.assertEqual(len(afc), 4)                                                        # 4 receveurs par conférence
        self.assertEqual(len(pb["WR"]), 8)
        self.assertEqual(H.honor_years("Q1"), ([2030, 2031], []))
        self.assertEqual(H.honor_years("Q2")[1], [2030])
        self.assertEqual(H.season_teams(2030)["years"], [2030, 2031])
        self.assertEqual(H.season_teams()["year"], 2031)

    def test_view_lists_classes_and_position_counts(self):
        cand = pd.DataFrame([{"player_id": "S", "name": "Superstar", "position": "WR", "seasons": 15, "total": 120.0, "allpro": 9, "probowl": 2, "rings": 3,
                              "titles": {}, "ballots": 0}])
        H.elect(2040, cand)
        v = H.view(2041)
        self.assertEqual(v["total"], 1)
        self.assertEqual(v["classes"][0]["year"], 2040)
        self.assertEqual(v["by_position"], {"WR": 1})


if __name__ == "__main__":
    unittest.main()
