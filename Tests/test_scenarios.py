"""Scénarios de départ (Game/scenarios.py) : objectifs, blessure du QB, effets sur les notes."""
import os
import sys
import tempfile
import unittest

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from Game import engine, scenarios  # noqa: E402
from Players.players_progression import compute_grades  # noqa: E402


def entry(stage):
    return {"stage": stage}


class Objectives(unittest.TestCase):
    def sc(self, id_):
        return {"scenario": {"id": id_, "seasons_left": scenarios.SCENARIOS[id_]["seasons"], "titles": 0, "playoffs": 0, "done": None}}

    def test_dynasty_needs_three_titles_in_five_seasons(self):
        save = self.sc("three_peat")
        for stage in ("Champion", "Eliminated in Divisional", "Champion", "Did not qualify", "Champion"):
            scenarios.after_season(save, entry(stage))
        self.assertEqual(save["scenario"]["done"], "won")
        self.assertEqual(scenarios.SCENARIOS["three_peat"]["seasons"], 5)
        self.assertEqual(scenarios.SCENARIOS["three_peat"]["label"], "Dynasty")

    def test_dynasty_is_not_lost_after_one_miss(self):
        save = self.sc("three_peat")
        scenarios.after_season(save, entry("Champion"))
        scenarios.after_season(save, entry("Eliminated in Divisional"))
        self.assertIsNone(save["scenario"]["done"])

    def test_dynasty_is_lost_when_three_titles_are_out_of_reach(self):
        save = self.sc("three_peat")
        for stage in ("Did not qualify", "Did not qualify", "Eliminated in Divisional"):
            scenarios.after_season(save, entry(stage))
        self.assertEqual(save["scenario"]["done"], "lost")                   # 0 titre et 2 saisons restantes : 3 titres impossibles

    def test_dynasty_takes_the_teams_with_thirteen_wins_or_more(self):
        wins = {"A": 14, "B": 13, "C": 12, "D": 15}
        strengths = {"A": 3.0, "B": 2.0, "C": 4.0, "D": 1.0}
        out = scenarios.eligible_teams("three_peat", strengths, champion="B", last_wins=wins)
        self.assertEqual(out[0], "B")
        self.assertEqual(sorted(out), ["A", "B", "D"])

    def test_rebuild_takes_the_teams_with_four_wins_or_fewer(self):
        wins = {"A": 2, "B": 4, "C": 5, "D": 12}
        strengths = {"A": 3.0, "B": 2.0, "C": 1.0, "D": 4.0}
        self.assertEqual(sorted(scenarios.eligible_teams("rebuild", strengths, last_wins=wins)), ["A", "B"])
        self.assertEqual(len(scenarios.eligible_teams("rebuild", strengths)), 3)          # sans bilan : les 3 plus faibles

    def test_rebuild_owner_patience_stays_at_the_maximum_for_three_seasons(self):
        save = {"scenario": {"id": "rebuild", "protected": scenarios.PROTECTED_SEASONS["rebuild"]}}
        self.assertEqual([scenarios.protected_patience(save, 30.0) for _ in range(4)], [100.0, 100.0, 100.0, 30.0])
        self.assertEqual(scenarios.protected_patience({"scenario": {"id": "three_peat"}}, 41.0), 41.0)
        self.assertEqual(scenarios.START_PATIENCE["rebuild"], 100.0)

    def test_rebuild_does_not_lower_players(self):
        self.assertNotIn("warning", scenarios.SCENARIOS["rebuild"])

    def test_rebuild_is_won_by_one_playoff_run_and_lost_after_three_seasons(self):
        save = self.sc("rebuild")
        scenarios.after_season(save, entry("Did not qualify"))
        self.assertIsNone(save["scenario"]["done"])
        scenarios.after_season(save, entry("Eliminated in Wild Card"))
        self.assertEqual(save["scenario"]["done"], "won")
        save = self.sc("rebuild")
        for _ in range(3):
            scenarios.after_season(save, entry("Did not qualify"))
        self.assertEqual(save["scenario"]["done"], "lost")

    def test_standard_has_no_objective(self):
        self.assertIsNone(scenarios.progress_view({"scenario": {"id": "standard"}}))
        self.assertEqual(scenarios.owner_expected({"scenario": {"id": "three_peat"}}, 8.0), 13.5)


class Effects(unittest.TestCase):
    def setUp(self):
        self._cwd = os.getcwd()
        self.tmp = tempfile.TemporaryDirectory()
        os.chdir(self.tmp.name)
        os.makedirs("Players")
        os.makedirs("Rosters")
        os.makedirs("Game")
        pd.DataFrame({"player_id": ["Q1", "Q2", "W1"], "name": ["Qa", "Qb", "Wa"], "position": ["QB", "QB", "WR"],
                      "grade": [80.0, 70.0, 75.0]}).to_csv("Players/all_players_ratings.csv", index=False)
        pd.DataFrame({"team": [0, 0, 0], "player": ["Q1", "Q2", "W1"], "contract": [2, 2, 2]}).to_csv("Rosters/roster_table.csv", index=False)

    def tearDown(self):
        os.chdir(self._cwd)
        self.tmp.cleanup()

    def test_qb_out_injures_the_best_quarterback_after_week_3_only_once(self):
        save = {"scenario": {"id": "qb_out"}, "team_index": 0}
        scenarios._qb_out_hook(save, 2)
        self.assertNotIn("event", save["scenario"])
        scenarios._qb_out_hook(save, 3)
        status = pd.read_csv("Players/player_status.csv").set_index("player_id")
        self.assertGreaterEqual(status.loc["Q1", "injured_weeks"], 17)
        self.assertNotIn("Q2", status.index[status["injured_weeks"] > 0])
        self.assertIn("Qa", save["scenario"]["event"])

    def test_shift_players_moves_only_the_chosen_players_attributes(self):
        df = pd.DataFrame({"player_id": ["A", "B"], "position": ["QB", "QB"], "awareness": [80.0, 80.0], "speed": [10.0, 80.0]})
        wbp = {"QB": pd.Series({"awareness": 1.0, "speed": 1.0})}
        out = scenarios.shift_players(df, {"A"}, -9, ["awareness", "speed"], compute_grades, wbp)
        self.assertEqual(out.loc[0, "awareness"], 71)
        self.assertEqual(out.loc[0, "speed"], 10)          # attribut non applicable : inchangé
        self.assertEqual(out.loc[1, "awareness"], 80)



class TeamChoice(unittest.TestCase):
    strengths = {"A": 70.0, "B": 80.0, "C": 60.0}

    def test_each_scenario_imposes_its_team(self):
        self.assertEqual(scenarios.pick_team("rebuild", self.strengths), "C")
        self.assertEqual(scenarios.pick_team("qb_out", self.strengths), "B")
        self.assertEqual(scenarios.pick_team("three_peat", self.strengths, champion="A"), "A")
        self.assertEqual(scenarios.pick_team("three_peat", self.strengths), "B")

    def test_listing_hides_free_play_and_names_the_preset(self):
        ids = [x["id"] for x in scenarios.listing()]
        self.assertNotIn("standard", ids)
        self.assertEqual(scenarios.preset_name("qb_out"), "scenario_qb_out")


class EligibleTeams(unittest.TestCase):
    strengths = {t: float(i) for i, t in enumerate("ABCDEFGHIJ")}

    def test_qb_out_needs_a_star_qb_and_a_weak_backup(self):
        # 12 équipes : les 8 meilleurs QB sont A-H (85 à 92) ; le remplaçant médian vaut 65
        qbs = {t: (92 - i, b) for i, (t, b) in enumerate(zip("ABCDEFGHIJKL", [60, 75, 65, 80, 70, 72, 68, 90, 50, 50, 50, 50]))}
        out = scenarios.eligible_teams("qb_out", {t: 1.0 for t in qbs}, qbs)
        self.assertEqual(sorted(out), ["A", "C"])                 # star (top 8) ET remplaçant au plus médian
        self.assertEqual(scenarios.eligible_teams("qb_out", {}, {}), [])

    def test_qb_out_finds_teams_in_a_realistic_league(self):
        import numpy as np
        rng = np.random.default_rng(0)
        qbs = {f"T{i}": (float(rng.normal(81.5, 4.0)), float(rng.normal(75.0, 3.5))) for i in range(32)}       # répartition mesurée dans le preset de base
        self.assertGreaterEqual(len(scenarios.eligible_teams("qb_out", {t: 1.0 for t in qbs}, qbs)), 3)

    def test_playoff_race_takes_teams_around_fifty_percent(self):
        records = {"A": (4, 4), "B": (7, 1), "C": (3, 5), "D": (1, 7), "E": (5, 3)}
        out = scenarios.eligible_teams("playoff_race", {t: 1.0 for t in records}, records=records)
        self.assertEqual(sorted(out), ["A", "C", "E"])

    def test_rebuild_cap_hell_young_qb_and_three_peat(self):
        s = self.strengths
        self.assertTrue(set(scenarios.eligible_teams("rebuild", s)) <= {"A", "B", "C"})
        self.assertTrue(set(scenarios.eligible_teams("cap_hell", s)) <= set("CDEFGHI"))
        self.assertEqual(scenarios.eligible_teams("young_qb", s), list("ABCDE"))
        self.assertEqual(scenarios.eligible_teams("three_peat", s, champion="D")[0], "D")

    def test_scenarios_that_rewrite_the_team_carry_a_warning(self):
        items = {x["id"]: x for x in scenarios.listing()}
        for k in ("qb_out", "cap_hell", "young_qb"):                  # « Rebuild » et « Dynasty » ne modifient plus les joueurs : pas d'avertissement
            self.assertTrue(items[k]["warning"].startswith("Warning:"), k)
        self.assertIsNone(items["playoff_race"]["warning"])               # rien n'est modifié dans l'effectif

    def test_stage_and_listing(self):
        self.assertEqual(scenarios.stage_of("qb_out"), 3)
        self.assertEqual(scenarios.stage_of("rebuild"), 0)
        self.assertEqual(scenarios.stage_preset(8), "scenario_stage_w8")
        item = next(x for x in scenarios.listing() if x["id"] == "playoff_race")
        self.assertEqual(item["stage_preset"], "scenario_stage_w8")


class NewScenarios(unittest.TestCase):
    def test_cap_hell_inflates_mid_roster_contracts_up_to_the_cap(self):
        players = [{"player_id": f"P{i}", "grade": 90 - i, "salary": 3e6, "ask": 3e6} for i in range(40)]
        payroll = 3e6 * 40
        plan = scenarios.plan_bad_contracts(players, payroll, 200e6)
        self.assertEqual(len(plan), scenarios.BAD_CONTRACTS)
        self.assertNotIn("P0", plan)                                        # pas les stars
        self.assertGreater(sum(v[0] for v in plan.values()), scenarios.BAD_CONTRACTS * 6e6)
        self.assertTrue(all(3 <= years <= 4 for _, years in plan.values()))
        new_payroll = payroll - 3e6 * len(plan) + sum(v[0] for v in plan.values())
        self.assertGreaterEqual(new_payroll, 0.97 * 200e6)

    def test_teams_for_cap_hell_and_young_qb(self):
        s = {t: float(i) for i, t in enumerate("ABCDEFGH")}
        self.assertEqual(scenarios.pick_team("cap_hell", s), "E")            # milieu de tableau
        self.assertEqual(scenarios.pick_team("young_qb", s), "C")            # plutôt faible
        self.assertEqual(scenarios.pick_team("playoff_race", s), "E")        # une bonne équipe sans être favorite

    def test_young_qb_is_lost_if_the_qb_leaves(self):
        save = {"scenario": {"id": "young_qb", "seasons_left": 3, "titles": 0, "playoffs": 0, "done": None, "qb_id": "Q1"}, "team_index": 0, "cap": 100e6}
        orig = scenarios._still_on_team
        scenarios._still_on_team = lambda s, pid: False
        try:
            scenarios.after_season(save, entry("Eliminated in Wild Card"))
        finally:
            scenarios._still_on_team = orig
        self.assertEqual(save["scenario"]["done"], "lost")
    def test_young_qb_is_healthy_and_very_driven(self):
        import os
        import tempfile
        import numpy as np
        import pandas as pd
        from Game import core
        old = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            os.chdir(tmp)
            try:
                for d in ("Players", "Rosters"):
                    os.makedirs(d)
                pd.DataFrame({"player_id": ["Q1", "Q2"], "position": ["QB", "QB"], "grade": [80.0, 60.0], "age": [29, 25], "exp": [7, 3],
                              "speed": [70.0, 60.0], "durability": [55.0, 70.0], "drive": [40.0, 60.0]}).to_csv("Players/all_players_ratings.csv", index=False)
                pd.DataFrame({"player_id": ["Q1", "Q2"], "position": ["QB", "QB"], "speed": [75.0, 65.0], "potential_grade": [80.0, 62.0]}).to_csv("Players/all_players_potentials.csv", index=False)
                pd.DataFrame({"team": [0, 0], "player": ["Q1", "Q2"], "contract": [2, 2]}).to_csv("Rosters/roster_table.csv", index=False)
                pd.DataFrame({"Team": [0, 0], "Player": ["Q1", "Q2"], "Offer": [30e6, 2e6]}).to_csv("Rosters/contracts.csv", index=False)
                core.write_status(pd.DataFrame({"player_id": ["Q1", "Q2"], "injured_weeks": [6, 0], "injury_total": [14, 0], "wear": [40.0, 0.0],
                                                "bd_knees": [12.0, 0.0], "bd_legs": [5.0, 0.0]}))
                ratings = pd.read_csv("Players/all_players_ratings.csv")
                wbp = {"QB": pd.Series({"speed": 1.0})}
                ratings, pid = scenarios._young_qb({"team_index": 0, "year": 2026}, ratings, ["speed"], wbp)
                self.assertEqual(pid, "Q1")
                me = ratings[ratings["player_id"] == "Q1"].iloc[0]
                self.assertEqual((me["age"], me["drive"]), (22, scenarios.YOUNG_QB_DRIVE))
                self.assertGreaterEqual(me["durability"], scenarios.YOUNG_QB_DURABILITY)
                st = core.load_status().set_index("player_id").loc["Q1"]
                self.assertEqual((st["injured_weeks"], st["injury_total"], st["wear"], st["bd_knees"], st["bd_legs"]), (0, 0, 0, 0, 0))
                self.assertEqual(core.load_status().set_index("player_id").loc["Q2", "injured_weeks"], 0)
            finally:
                os.chdir(old)

class PlayoffRace(unittest.TestCase):
    def test_runs_one_season_from_week_8_and_is_won_by_a_playoff_berth(self):
        info = scenarios.SCENARIOS["playoff_race"]
        self.assertEqual((info["start_week"], info["seasons"]), (8, 1))
        save = {"scenario": {"id": "playoff_race", "seasons_left": 1, "titles": 0, "playoffs": 0, "done": None}}
        scenarios.after_season(save, entry("Eliminated in Wild Card"))
        self.assertEqual(save["scenario"]["done"], "won")
        save = {"scenario": {"id": "playoff_race", "seasons_left": 1, "titles": 0, "playoffs": 0, "done": None}}
        scenarios.after_season(save, entry("Did not qualify"))
        self.assertEqual(save["scenario"]["done"], "lost")


if __name__ == "__main__":
    unittest.main()
