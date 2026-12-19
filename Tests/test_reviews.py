"""Bilans de draft et de saison : valeur d'une classe, affaires et paris, classements d'équipe, parcours en playoffs."""
import os
import sys
import tempfile
import unittest

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Game import reviews  # noqa: E402


def draft(save_team="A"):
    picks, ranks = [], {}
    teams = ["A", "B", "C", "D"]
    for i in range(1, 41):
        team = teams[(i - 1) % 4]
        pid = f"P{i}"
        picks.append({"pick": i, "round": (i - 1) // 10 + 1, "team": team, "player_id": pid, "name": f"N{i}", "position": "QB"})
        ranks[pid] = i
    ranks["P37"] = 1                      # A prend au 37e pick un joueur classé 1er par les médias : une affaire
    ranks["P2"] = 40                      # B prend au 2e pick un joueur classé 40e : un pari
    return {"team": save_team, "year": 2030}, picks, ranks


class Draft(unittest.TestCase):
    def test_a_player_ranked_much_higher_than_his_slot_is_a_steal_and_the_opposite_a_reach(self):
        self.assertEqual(reviews.pick_verdict(30, 1)[0], "Steal")
        self.assertEqual(reviews.pick_verdict(2, 40)[0], "Reach")
        self.assertEqual(reviews.pick_verdict(10, 10)[0], "Fair")
        self.assertEqual(reviews.pick_verdict(10, None)[0], "Fair")

    def test_the_class_table_ranks_teams_by_surplus(self):
        save, picks, ranks = draft()
        snap = reviews.snapshot_draft(save, picks, {}, ranks)
        table = reviews.class_table(snap["picks"])
        self.assertEqual(table[0]["team"], "A")
        self.assertEqual([t["rank"] for t in table], [1, 2, 3, 4])
        self.assertEqual(table[-1]["team"], "B")

    def test_review_lists_your_picks_the_best_steal_and_the_biggest_reach(self):
        save, picks, ranks = draft("A")
        save["draft_review"] = reviews.snapshot_draft(save, picks, {"P1": 21}, ranks)
        out = reviews.draft_review(save, evaluate=lambda ids: {i: {"grade": 70.0} for i in ids})
        self.assertTrue(out["available"])
        self.assertEqual([p["pick"] for p in out["picks"]], list(range(1, 41, 4)))
        self.assertEqual(out["picks"][-1]["verdict"], "Steal")
        self.assertEqual(out["picks"][0]["grade"], 70.0)
        self.assertEqual(out["picks"][0]["age"], 21)
        self.assertEqual(out["class"]["rank"], 1)
        self.assertEqual(out["steals"][0]["name"], "N37")
        self.assertEqual(out["reaches"][0]["name"], "N2")
        self.assertEqual(out["best"]["name"], "N37")

    def test_without_a_snapshot_there_is_no_review(self):
        self.assertFalse(reviews.draft_review({"team": "A"})["available"])


TEAMS = [{"team": f"T{i}", "pf": 300 + i * 5, "pa": 400 - i * 5, "pass_yds": 3000 + i * 50, "rush_yds": 2000 - i * 20, "yds_allowed": 5000 - i * 30,
          "sacks": 20 + i, "takeaways": 15, "giveaways": 10 + i} for i in range(32)]


class Season(unittest.TestCase):
    def test_ranks_follow_the_direction_of_each_statistic(self):
        r = reviews.ranks(TEAMS, "T31")
        self.assertEqual(r["pf"]["rank"], 1)               # le plus de points marqués
        self.assertEqual(r["pa"]["rank"], 1)               # le moins de points encaissés
        self.assertEqual(r["rush_yds"]["rank"], 32)
        self.assertEqual(r["giveaways"]["rank"], 32)       # le plus de pertes de balle : dernier
        self.assertEqual(r["takeaways"]["rank"], 1)        # égalité : on ne passe pas devant les autres

    def test_strengths_and_weaknesses_come_with_where_to_look(self):
        strong, weak = reviews.strengths_weaknesses(reviews.ranks(TEAMS, "T31"))
        self.assertTrue(all(s["rank"] <= 8 for s in strong))
        self.assertTrue(all(w["rank"] >= 25 and w["look"] for w in weak))
        self.assertTrue(any("run" in w["look"] or "ball" in w["look"] for w in weak))

    def test_playoff_result_follows_the_bracket(self):
        with tempfile.TemporaryDirectory() as d:
            pd.DataFrame({"Team": ["A", "B", "C"]}).to_csv(f"{d}/playoffs_seeding.csv", index=False)
            pd.DataFrame([{"Home": "A", "Away": "D", "Home_Score": 10, "Away_Score": 20}]).to_csv(f"{d}/wildcard_round_results.csv", index=False)
            pd.DataFrame([{"Home": "B", "Away": "C", "Home_Score": 10, "Away_Score": 20}]).to_csv(f"{d}/divisional_round_results.csv", index=False)
            pd.DataFrame([{"Home": "C", "Away": "X", "Home_Score": 30, "Away_Score": 20}]).to_csv(f"{d}/super_bowl_result.csv", index=False)
            self.assertEqual(reviews.playoff_result(d, "Z"), "Missed the playoffs")
            self.assertEqual(reviews.playoff_result(d, "A"), "Lost in the wild card round")
            self.assertEqual(reviews.playoff_result(d, "B"), "Lost in the divisional round")
            self.assertEqual(reviews.playoff_result(d, "C"), "Champion")

    def test_the_season_review_reads_the_season_files(self):
        old = os.getcwd()
        with tempfile.TemporaryDirectory() as d:
            os.chdir(d)
            try:
                os.makedirs("Games/2030"), os.makedirs("Games/2029")
                pd.DataFrame([{"Team": "T31", "Wins": 12, "Losses": 5, "Ties": 0, "PF": 400, "PA": 300}]).to_csv("Games/2030/season_standings.csv", index=False)
                pd.DataFrame([{"Team": "T31", "Wins": 8, "Losses": 9, "Ties": 0, "PF": 1, "PA": 1}]).to_csv("Games/2029/season_standings.csv", index=False)
                pd.DataFrame({"Team": ["T31"]}).to_csv("Games/2030/playoffs_seeding.csv", index=False)
                pd.DataFrame([{"Home": "T31", "Away": "X", "Home_Score": 24, "Away_Score": 10}]).to_csv("Games/2030/super_bowl_result.csv", index=False)
                stats = {"teams": TEAMS, "players": {"Passes": {"rows": [{"player_id": "q", "name": "QB One", "team": "T31", "position": "QB", "pass_yds": 4200}]}}}
                out = reviews.season_review({"year": 2030, "team": "T31", "owner_expected": 9}, league_stats=stats)
            finally:
                os.chdir(old)
        self.assertEqual(out["finish"], "Champion")
        self.assertEqual(out["previous_wins"], 8)
        self.assertIn("ahead of expectations", out["verdict"])
        self.assertEqual(out["best"]["Passing yards"]["name"], "QB One")
        self.assertTrue(out["strengths"])

    def test_no_review_before_the_season_is_over(self):
        old = os.getcwd()
        with tempfile.TemporaryDirectory() as d:
            os.chdir(d)
            try:
                self.assertFalse(reviews.season_review({"year": 2030, "team": "A"}, league_stats={})["available"])
            finally:
                os.chdir(old)


if __name__ == "__main__":
    unittest.main()
