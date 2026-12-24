"""
Objectifs de la saison (Game/goals.py) : ils suivent la force de l'effectif, se jugent en fin de saison et rapportent des points en plus du salaire.
    python -m unittest Tests.test_goals -v
"""
import os
import sys
import unittest
from unittest import mock

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Game import career, career_points as CP, goals as G, oc_career as C  # noqa: E402

TEAMS = ["A", "B", "C", "D"]
INFO = pd.DataFrame({"Team": TEAMS + ["E"], "Division": ["East"] * 4 + ["West"]})


def games(*rows):
    return pd.DataFrame(rows, columns=["Home", "Away", "Home_Score", "Away_Score"])


class Owner(unittest.TestCase):
    def test_a_stronger_roster_is_asked_for_more(self):
        weak, mid, strong = (G.owner_goals(career.expected_wins(p)) for p in (0.1, 0.55, 0.95))
        for i in range(3):
            self.assertLessEqual(weak[i]["target"], mid[i]["target"])
            self.assertLess(weak[i]["target"], strong[i]["target"])
        self.assertIn("last", weak[1]["label"])
        self.assertIn("conference championship", strong[1]["label"])
        self.assertGreater(strong[1]["points"], weak[1]["points"])                 # plus dur, mieux payé

    def test_standing_counts_division_games_and_place(self):
        res = games(("A", "B", 20, 10), ("C", "A", 7, 21), ("A", "E", 3, 30), ("D", "B", 9, 10))
        with mock.patch("Game.core.teams_info", return_value=INFO):
            st = G.standing(2030, "A", res)
        self.assertEqual(st, {"wins": 2, "games": 3, "division": 2, "division_games": 2, "place": 1, "of": 4})

    def test_judgment(self):
        goals = G.owner_goals(career.expected_wins(0.55))                          # playoffs demandés
        st = {"wins": 12, "games": 17, "division": 5, "division_games": 6, "place": 1, "of": 4}
        done = G.check_owner(goals, st, "Eliminated in Wild Card")
        self.assertTrue(all(g["met"] for g in done))
        self.assertEqual(G.earned(done), 3.0)
        bad = G.check_owner(goals, {**st, "wins": 2, "division": 0, "place": 4}, "Did not qualify")
        self.assertEqual([g["met"] for g in bad], [False] * 3)
        last = G.check_owner(G.owner_goals(5.3), {**st, "place": 4}, "Did not qualify")
        self.assertFalse(last[1]["met"])

    def test_season_end_moves_patience_and_can_be_turned_off(self):
        save = {"year": 2030, "team": "A"}
        G.set_season(save, 9.5)
        st = {"wins": 12, "games": 17, "division": 5, "division_games": 6, "place": 1, "of": 4}
        with mock.patch.object(G, "standing", return_value=st):
            judged, bonus = G.on_season_end(save, 2030, "A", "Champion")
        self.assertEqual((len(judged), bonus), (3, sum(G.PATIENCE.values())))
        self.assertEqual(G.on_season_end({**save, "team": "B"}, 2030, "B", "Champion"), ([], 0.0))        # pas ses objectifs
        off = {"year": 2030, "team": "A", "season_goals": False}
        self.assertEqual(G.set_season(off, 9.5), [])
        self.assertNotIn("goals", off)


class HeadCoach(unittest.TestCase):
    def test_asked_rank_follows_the_paper_rank_toward_the_middle(self):
        asked = [G.asked_rank(r) for r in range(1, 33)]
        self.assertEqual(asked, sorted(asked))
        self.assertTrue(3 <= asked[0] <= 9 and 20 <= asked[-1] <= 28)

    def test_goals_are_built_on_the_best_and_the_worst_group(self):
        ranks = {"offense": 5, "defense": 20, "pass": 2, "run": 9, "line": 28, "front": 3, "cover": 30, "takeaways": 18}
        off, dfn = G.coordinator_goals(ranks, "offense"), G.coordinator_goals(ranks, "defense")
        self.assertEqual([g["id"] for g in off], ["points_for", "pass", "line"])
        self.assertEqual([g["id"] for g in dfn], ["points_against", "front", "cover"])
        self.assertFalse({g["id"] for g in off + dfn} & {g["id"] for g in G.owner_goals(9)})             # jamais le même identifiant que ceux du propriétaire

    def test_paper_ranks_use_the_starters_only(self):
        rows = [(t, p, g, True) for t, g in (("A", 90), ("B", 70)) for p in ("QB", "WR", "TE", "RB", "OL", "DL", "LB", "CB", "S")] + [("B", "QB", 99, False)]
        pl = pd.DataFrame(rows, columns=["team_name", "position", "grade", "starter"])
        self.assertEqual((G.paper_ranks(pl, "A")["pass"], G.paper_ranks(pl, "B")["pass"]), (1, 2))

    def test_check_uses_the_real_ranks(self):
        goals = G.coordinator_goals({"offense": 10, "pass": 4, "run": 12, "line": 25}, "offense")
        done = C.check_objectives(goals, 22.0, 9, 8, "offense", {"points_for": 9, "pass": 20, "line": 15})
        self.assertEqual([g["met"] for g in done], [True, False, True])
        self.assertEqual(C.check_objectives(done, 0.0, 32, 0)[0]["met"], True)                             # déjà jugé : on n'y revient pas

    def test_team_stats_rank_both_sides(self):
        res = games(("A", "B", 30, 10))
        ps = pd.DataFrame([{"game_id": 0, "team": t, "pass_yds": p, "rush_yds": r, "sacks": s, "int_thrown": i, "fumbles_lost": 0} for t, p, r, s, i in (("A", 300, 100, 4, 0), ("B", 150, 60, 1, 2))])
        table = G.team_stats(2030, ps, res)
        self.assertEqual(table.loc["A", ["sacks_allowed", "takeaways", "pass_allowed", "rush_allowed"]].tolist(), [1, 2, 150, 60])
        self.assertEqual(set(G.rank_values(2030, "A", table).values()), {1})


class Points(unittest.TestCase):
    def test_met_goals_pay_once_on_top_of_the_salary(self):
        save = {"year": 2030, "team": "A", "career_points": {"banked": 14.0, "paid": ["2030:regular"], "log": []}}
        done = [{"met": True, "points": 1.0}, {"met": True, "points": 2.0}, {"met": False, "points": 1.0}]
        with mock.patch.object(CP, "sheets", return_value={"gm": {"negotiation": 55}}):
            self.assertEqual(CP.award_goals(save, done), 3.0)
            self.assertEqual(CP.award_goals(save, done), 0.0)
            self.assertEqual(save["career_points"]["banked"], 17.0)
            self.assertIn("2 of your 3", save["notices"][-1]["text"])
            self.assertEqual(CP.ready(save), 17)
            save["career_points"]["banked"] = 0.5
            self.assertEqual(CP.ready(save), 0)


class PlayoffRun(unittest.TestCase):
    def test_a_top_seed_is_not_out_in_the_first_round(self):
        import tempfile
        from Game import season
        old = os.getcwd()
        with tempfile.TemporaryDirectory() as d:
            os.chdir(d)
            try:
                os.makedirs("Games/2030")
                pd.DataFrame({"Team": TEAMS}).to_csv("Games/2030/playoffs_seeding.csv", index=False)
                games(("B", "C", 20, 10)).to_csv("Games/2030/wildcard_round_results.csv", index=False)
                games(("A", "B", 10, 20)).to_csv("Games/2030/divisional_round_results.csv", index=False)
                self.assertEqual(season._team_playoff_stage(2030, "A"), "Eliminated in Divisional")
                self.assertEqual(season._team_playoff_stage(2030, "C"), "Eliminated in Wild Card")
            finally:
                os.chdir(old)


if __name__ == "__main__":
    unittest.main()
