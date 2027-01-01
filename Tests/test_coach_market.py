"""Marché des coachs de l'intersaison : règles pures (Coaches/coach_market.py) et déroulé d'une partie (Game/coach_hiring.py)."""
import json
import os
import sys
import tempfile
import unittest
import unittest.mock

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from Coaches import coach_market as CM  # noqa: E402
from Coaches import coach_model as M  # noqa: E402
from Game import coach_hiring  # noqa: E402

YEAR = 2028


def coach(cid, position="QB", motivation="money", **kw):
    base = {"coach_id": cid, "name": f"N {cid}", "age": 45, "position": position, "secondary position": "", "scheme": "West Coast",
            "motivation": motivation, "played_pro": False, "former_player_id": "",
            **{a: 70 for a in M.ATTRS}, **{"pot_" + a: 80 for a in M.ATTRS}, **{p: 50 for p in M.PHILOSOPHY}}
    base.update(kw)
    return base


class Rules(unittest.TestCase):
    def test_salary_grows_with_rating_and_role_and_inflation(self):
        self.assertGreater(M.ask_salary(85, "HC", YEAR), M.ask_salary(60, "HC", YEAR))
        self.assertGreater(M.ask_salary(75, "HC", YEAR), M.ask_salary(75, "OC", YEAR))
        self.assertGreater(M.ask_salary(75, "OC", YEAR), M.ask_salary(75, "QB", YEAR))
        self.assertGreater(M.ask_salary(75, "HC", 2035), M.ask_salary(75, "HC", 2028))

    def test_motivation_decides_what_matters(self):
        rich = M.utility("money", 1.5, 1.0, 1, 0.0, 0.0)
        poor = M.utility("money", 0.7, 1.0, 1, 1.0, 1.0)
        self.assertGreater(rich, poor)
        self.assertGreater(M.utility("winning", 1.0, 1.0, 1, 1.0, 0.5), M.utility("winning", 1.0, 1.0, 1, 0.0, 0.5))
        self.assertGreater(M.utility("fit", 1.0, 1.0, 1, 0.5, 1.0), M.utility("fit", 1.0, 1.0, 1, 0.5, 0.0))
        self.assertGreater(M.utility("security", 1.0, 1.0, 5, 0.5, 0.5), M.utility("security", 1.0, 1.0, 1, 0.5, 0.5))

    def test_best_coaches_are_pickier_and_later_rounds_are_softer(self):
        self.assertGreater(M.reservation(90, 1), M.reservation(55, 1))
        self.assertLess(M.reservation(80, 3), M.reservation(80, 1))


class Resolution(unittest.TestCase):
    def setUp(self):
        self.coaches = {c["coach_id"]: c for c in (coach("S1", "QB", "money", teaching=95), coach("S2", "QB", "winning"))}

    def resolve(self, offers, appeals=None, budget=40e6, payrolls=None):
        staffs = {"A": {}, "B": {}}
        return CM.resolve_round(offers, self.coaches, staffs, payrolls or {"A": 0.0, "B": 0.0}, budget, appeals or {"A": 0.5, "B": 0.5}, 1, YEAR), staffs

    def test_a_money_coach_takes_the_highest_paying_offer(self):
        ask = M.ask_salary(M.fit_rating(self.coaches["S1"], "QB", "QB", ""), "QB", YEAR)
        offers = [{"team": "A", "role": "QB", "coach_id": "S1", "salary": ask * 1.0, "years": 3},
                  {"team": "B", "role": "QB", "coach_id": "S1", "salary": ask * 1.4, "years": 3}]
        (hires, report), staffs = self.resolve(offers)
        self.assertEqual([h["team"] for h in hires], ["B"])
        self.assertEqual(staffs["B"]["QB"], "S1")
        self.assertEqual(report[("A", "QB", "S1")][0], "refus")

    def test_a_winning_coach_prefers_the_better_team_over_money(self):
        ask = M.ask_salary(M.fit_rating(self.coaches["S2"], "QB", "QB", ""), "QB", YEAR)
        offers = [{"team": "A", "role": "QB", "coach_id": "S2", "salary": ask * 1.0, "years": 3},
                  {"team": "B", "role": "QB", "coach_id": "S2", "salary": ask * 1.4, "years": 3}]
        (hires, _), _ = self.resolve(offers, appeals={"A": 0.95, "B": 0.05})
        self.assertEqual([h["team"] for h in hires], ["A"])

    def test_lowball_offers_are_refused_with_a_reason(self):
        ask = M.ask_salary(M.fit_rating(self.coaches["S1"], "QB", "QB", ""), "QB", YEAR)
        (hires, report), _ = self.resolve([{"team": "A", "role": "QB", "coach_id": "S1", "salary": ask * 0.6, "years": 1}])
        self.assertEqual(hires, [])
        self.assertIn("salary", report[("A", "QB", "S1")][1])

    def test_budget_is_enforced_and_a_filled_role_cancels_other_offers(self):
        (hires, report), _ = self.resolve([{"team": "A", "role": "QB", "coach_id": "S1", "salary": 5e6, "years": 3}], budget=3e6)
        self.assertEqual(hires, [])
        self.assertIn("budget", report[("A", "QB", "S1")][1])
        ask = M.ask_salary(80, "QB", YEAR)
        offers = [{"team": "A", "role": "QB", "coach_id": "S1", "salary": ask * 1.5, "years": 4},
                  {"team": "A", "role": "QB", "coach_id": "S2", "salary": ask * 1.5, "years": 4}]
        (hires, _), staffs = self.resolve(offers)
        self.assertEqual(len([h for h in hires if h["team"] == "A"]), 1)                    # un seul coach QB par équipe


class AiStaffs(unittest.TestCase):
    def pool(self):
        rng = np.random.default_rng(5)
        rows = []
        for i in range(160):
            side = "OFF" if i % 2 == 0 else "DEF"
            rows.append(M.generate_coach(side, rng, f"c{i}", f"ID{i}"))
        return rows

    def test_offers_for_a_coordinator_favour_philosophy_close_to_the_head_coach(self):
        pool = self.pool()
        by_id = {c["coach_id"]: c for c in pool}
        hc = dict(pool[0], coach_id="HC1", position="QB", **{"run_pass": 85, "tempo": 80, "pass_depth": 60, "aggressiveness": 50})
        by_id["HC1"] = hc
        offs = CM.ai_offers("T", ["OC"], [c for c in pool if c["coach_id"] != "HC1"], {"HC": "HC1"}, by_id, 5e6, M.staff_budget(YEAR), 0.5, YEAR, 2,
                            np.random.default_rng(1))
        picked = [M.alignment(by_id[o["coach_id"]], hc, "OC") for o in offs if not o.get("cumul")]
        everyone = [M.alignment(c, hc, "OC") for c in pool if c["position"] in M.OFFENSE_POSITIONS]
        self.assertTrue(picked)
        self.assertGreater(np.mean(picked), np.mean(everyone) + 0.05)

    def test_offers_respect_the_budget_and_the_position(self):
        pool = self.pool()
        by_id = {c["coach_id"]: c for c in pool}
        offs = CM.ai_offers("T", ["DL"], pool, {}, by_id, 0.0, 12e6, 0.5, YEAR, 3, np.random.default_rng(2))
        self.assertTrue(offs)
        self.assertLessEqual(max(o["salary"] for o in offs), 12e6)
        self.assertTrue(all(M.fit_multiplier("DL", by_id[o["coach_id"]]["position"], by_id[o["coach_id"]]["secondary position"]) >= 0.9 for o in offs))

    def test_a_good_play_calling_head_coach_can_double_as_coordinator(self):
        pool = self.pool()
        by_id = {c["coach_id"]: c for c in pool}
        hc = dict(pool[0], coach_id="HC1", position="QB", play_calling=95, gameplanning=95)
        by_id["HC1"] = hc
        offs = CM.ai_offers("T", ["OC"], [], {"HC": "HC1"}, by_id, 5e6, M.staff_budget(YEAR), 0.5, YEAR, 4, np.random.default_rng(3))
        self.assertEqual([o.get("cumul") for o in offs], [True])


class FullMarket(unittest.TestCase):
    """Déroulé sur un mini-championnat de 6 équipes dans un dossier temporaire."""

    def setUp(self):
        self._cwd = os.getcwd()
        self.tmp = tempfile.TemporaryDirectory()
        os.chdir(self.tmp.name)
        os.makedirs("Coaches")
        os.makedirs("Teams")
        self.teams = ["A", "B", "C", "D", "E", "F"]
        pd.DataFrame({"Team": self.teams, "City": ["x"] * 6, "Conference": ["AFC"] * 6, "Division": ["d"] * 6}).to_csv("Teams/team_info.csv", sep=";", index=False)
        rng = np.random.default_rng(9)
        rows = [M.generate_coach("OFF", rng, f"o{i}", f"O{i}") for i in range(90)] + [M.generate_coach("DEF", rng, f"d{i}", f"D{i}") for i in range(90)] \
            + [M.generate_coach("ST", rng, f"s{i}", f"S{i}") for i in range(20)]
        pd.DataFrame(rows).to_csv("Coaches/coaches.csv", index=False)
        from Coaches import scout_model
        pd.DataFrame([scout_model.generate_scout(rng, f"sc{i}", f"SCT{i}") for i in range(20)]).to_csv("Coaches/scouts.csv", index=False)
        pd.DataFrame([M.generate_physio(rng, f"ph{i}", f"PHY{i}") for i in range(20)]).to_csv("Coaches/physios.csv", index=False)
        pd.DataFrame(columns=["Team", "Position", "Coach", "contract", "salary"]).to_csv("Coaches/team_coaches.csv", index=False)
        self.save = {"team": "A", "year": YEAR, "phase": "coach_hiring"}

    def tearDown(self):
        os.chdir(self._cwd)
        self.tmp.cleanup()

    def staff(self, team):
        tc = pd.read_csv("Coaches/team_coaches.csv")
        return dict(zip(tc[tc.Team == team].Position, tc[tc.Team == team].Coach))

    def test_ai_market_builds_complete_affordable_staffs_without_duplicates(self):
        coach_hiring.run_ai_market(YEAR)
        tc = pd.read_csv("Coaches/team_coaches.csv")
        self.assertEqual(sorted(tc.groupby("Team").size().unique()), [14])
        self.assertTrue(all((tc[tc.Team == t].Position == "SCOUT").sum() == 1 for t in self.teams))
        budget = M.staff_budget(YEAR)
        self.assertLess((tc.groupby("Team")["salary"].sum() / budget).max(), 1.15)
        self.assertEqual(int(tc.duplicated(["Team", "Position"]).sum()), 0)

    def test_a_season_does_not_start_with_vacant_jobs(self):
        from Game import season
        coach_hiring.run_ai_market(YEAR)
        full = pd.read_csv("Coaches/team_coaches.csv")
        with unittest.mock.patch.object(coach_hiring, "refresh_scouting"):
            season._fill_staff(self.save)
            self.assertNotIn("notices", self.save)                                             # staff complet : rien ne bouge
            full[~((full.Team == "A") & full.Position.isin(["HC", "QB"]))].to_csv("Coaches/team_coaches.csv", index=False)
            season._fill_staff(self.save)
        self.assertTrue({"HC", "QB"} <= set(self.staff("A")))
        self.assertIn("Head coach", self.save["notices"][0]["text"])

    def test_user_offers_play_out_round_by_round_and_finish_fills_vacancies(self):
        coach_hiring.start_market(self.save)
        with self.assertRaises(ValueError):                                                       # l'étape des licenciements passe d'abord
            coach_hiring.advance_round(self.save)
        coach_hiring.end_firing(self.save)
        state = coach_hiring.state(self.save)
        self.assertFalse(state["firing"])
        self.assertEqual(state["round_roles"], ["HC"])
        cands = coach_hiring.candidates(self.save, "HC")["players"]
        best = cands[0]
        with self.assertRaises(ValueError):
            coach_hiring.place_bid(self.save, "OC", cands[0]["coach_id"], 2e6, 3)               # pas le bon tour
        coach_hiring.place_bid(self.save, "HC", best["coach_id"], best["ask"] * 1.6, 5)
        coach_hiring.place_bid(self.save, "HC", cands[1]["coach_id"], cands[1]["ask"] * 1.6, 5)
        result = coach_hiring.advance_round(self.save)
        self.assertEqual(result["round"], 1)
        self.assertIn(self.staff("A").get("HC"), {best["coach_id"], cands[1]["coach_id"], None})
        self.assertEqual(coach_hiring.state(self.save)["round"], 2)
        coach_hiring.finish_market(self.save)
        self.assertTrue(os.path.exists("Teams/team_scouts.csv"))
        self.assertEqual(self.save["phase"], "resign")
        self.assertEqual(len(self.staff("A")), 14)                                               # postes vacants pourvus
        self.assertTrue(all(len(self.staff(t)) == 14 for t in self.teams))

    def test_bids_are_capped_per_role_and_by_budget(self):
        coach_hiring.start_market(self.save)
        coach_hiring.end_firing(self.save)
        cands = coach_hiring.candidates(self.save, "HC")["players"]
        for c in cands[:3]:
            coach_hiring.place_bid(self.save, "HC", c["coach_id"], 3e6, 3)
        with self.assertRaises(ValueError):
            coach_hiring.place_bid(self.save, "HC", cands[3]["coach_id"], 3e6, 3)
        self.assertFalse(coach_hiring.place_bid(self.save, "HC", cands[0]["coach_id"], 9e9, 3)["accepted"])


class Poaching(FullMarket):
    """Débauchages : un coach de poste devient coordinateur ailleurs ; les offres reçues par VOTRE staff vous laissent la décision."""

    def build_staffs(self):
        coach_hiring.run_ai_market(YEAR, user_team="A")                       # tout le monde sauf A a un staff complet
        coach_hiring.fill_vacancies(YEAR, ["A"], np.random.default_rng(1))    # A aussi

    def test_promotion_moves_a_position_coach_to_a_vacant_coordinator_job(self):
        self.build_staffs()
        tc = pd.read_csv("Coaches/team_coaches.csv")
        tc = tc[~((tc.Team == "B") & (tc.Position == "OC"))]
        tc.to_csv("Coaches/team_coaches.csv", index=False)
        from unittest import mock
        with mock.patch.object(coach_hiring, "PROMOTION_MIN_RATING", 0.0), mock.patch.object(coach_hiring, "PROMOTION_MARGIN", -100.0),                 mock.patch.object(coach_hiring, "PROMOTION_CHANCE", 1.1):
            offers, moves = coach_hiring.poaching(YEAR, user_team="A", rng=np.random.default_rng(3))
        after = pd.read_csv("Coaches/team_coaches.csv")
        self.assertFalse(after.duplicated(["Team", "Position"]).any())
        gone = [m for m in moves if m["to_team"] == "B" and m["to_role"] == "OC"]
        self.assertTrue(gone or any(o["team"] == "B" for o in offers))         # le poste vacant a été pourvu (par un autre staff) ou proposé à votre coach
        for m in moves:
            self.assertIn(m["from_role"], coach_hiring.PROMOTION_FEED[m["to_role"]])

    def test_the_coordinator_of_a_great_unit_gets_the_head_coach_job(self):
        self.build_staffs()
        tc = pd.read_csv("Coaches/team_coaches.csv")
        tc = tc[~((tc.Team == "B") & (tc.Position == "HC"))]
        tc.to_csv("Coaches/team_coaches.csv", index=False)
        from unittest import mock
        for star in [t for t in tc.Team.unique() if t not in ("A", "B")][:2]:                 # le même poste vacant, seule l'unité en vue change
            tc.to_csv("Coaches/team_coaches.csv", index=False)
            oc = tc[(tc.Team == star) & (tc.Position == "OC")]
            if oc.empty or oc.iloc[0].Coach in set(tc[tc.Position == "HC"].Coach):          # pas de coordinateur, ou un head coach qui cumule : personne ne le débauche
                continue
            with mock.patch.object(coach_hiring, "unit_ranks", return_value={(star, "OC"): (1.0, 1)}), mock.patch.object(coach_hiring, "HOT_MIN_RATING", -1000.0),                     mock.patch.object(coach_hiring, "HOT_CHANCE", 1.1), mock.patch.object(coach_hiring, "HOT_POINTS", 2000.0):
                _, moves = coach_hiring.poaching(YEAR, user_team="A", rng=np.random.default_rng(3))
            move = next(m for m in moves if (m["from_team"], m["from_role"]) == (star, "OC"))          # B, ou une autre équipe du mini-championnat restée sans head coach
            self.assertEqual(move["to_role"], "HC")
            self.assertIn("#1 offense", move["why"])

    def test_user_answers_an_offer(self):
        self.build_staffs()
        tc = pd.read_csv("Coaches/team_coaches.csv")
        tc = tc[~((tc.Team == "B") & (tc.Position == "OC"))]
        tc = tc[(tc.Team == "A") | ~tc.Position.isin(coach_hiring.PROMOTION_FEED["OC"])]       # seuls les coachs de poste de A sont éligibles
        tc.to_csv("Coaches/team_coaches.csv", index=False)
        from unittest import mock
        self.save["coach_market"] = {"round": 1, "rounds": 4, "bids": {}, "log": [], "over": False, "firing": True, "poach": []}
        with mock.patch.object(coach_hiring, "PROMOTION_MIN_RATING", 0.0), mock.patch.object(coach_hiring, "PROMOTION_MARGIN", -100.0),                 mock.patch.object(coach_hiring, "PROMOTION_CHANCE", 1.1):
            for seed in range(30):
                offers, _ = coach_hiring.poaching(YEAR, user_team="A", rng=np.random.default_rng(seed))
                if offers:
                    break
        if not offers:
            self.skipTest("no A-eligible coach in this mini-championship")
        self.save["coach_market"]["poach"] = offers
        with self.assertRaises(ValueError):
            coach_hiring.end_firing(self.save)                                  # il faut répondre d'abord
        o = offers[0]
        fired = pd.read_csv("Coaches/team_coaches.csv")
        fired[fired.Coach != o["coach_id"]].to_csv("Coaches/team_coaches.csv", index=False)      # renvoyé au lieu de répondre : l'offre tombe, on n'est pas bloqué
        market = json.loads(json.dumps(self.save))
        market["coach_market"]["poach"] = [dict(o)]
        coach_hiring.end_firing(market)
        self.assertFalse(market["coach_market"]["firing"])
        fired.to_csv("Coaches/team_coaches.csv", index=False)
        coach_hiring.answer_poach(self.save, o["coach_id"], False)
        self.assertFalse(((pd.read_csv("Coaches/team_coaches.csv").Team == "A") & (pd.read_csv("Coaches/team_coaches.csv").Coach == o["coach_id"])).any())

    def test_a_head_coach_calling_plays_is_not_hired_twice(self):
        self.build_staffs()
        tc = pd.read_csv("Coaches/team_coaches.csv")
        boss = tc[(tc.Team == "A") & (tc.Position == "HC")]["Coach"].iloc[0]
        tc.loc[(tc.Team == "A") & tc.Position.isin(["OC", "DC"]), "Coach"] = boss                # il cumule
        tc = tc[(tc.Team == "A") | ~tc.Position.isin(["OC", "DC"])]                              # seuls ses postes de coordinateur sont éligibles
        tc = tc[~((tc.Team == "B") & (tc.Position == "HC"))]
        tc.to_csv("Coaches/team_coaches.csv", index=False)
        from unittest import mock
        with mock.patch.object(coach_hiring, "PROMOTION_MIN_RATING", 0.0), mock.patch.object(coach_hiring, "PROMOTION_MARGIN", -100.0), \
                mock.patch.object(coach_hiring, "PROMOTION_CHANCE", 1.1):
            for seed in range(10):
                coach_hiring.poaching(YEAR, rng=np.random.default_rng(seed))
        after = pd.read_csv("Coaches/team_coaches.csv")
        self.assertEqual(set(after[after.Coach == boss]["Team"]), {"A"})

    def test_a_coach_with_two_teams_keeps_one(self):
        self.build_staffs()
        tc = pd.read_csv("Coaches/team_coaches.csv")
        self.assertFalse(coach_hiring.one_team_each(YEAR))                                       # rien à réparer
        boss = tc[(tc.Team == "A") & (tc.Position == "HC")]["Coach"].iloc[0]
        tc.loc[tc.Position == "HC", "Coach"] = boss
        tc.loc[(tc.Team == "A") & (tc.Position == "OC"), "Coach"] = boss                         # le cumul dans la même équipe reste
        tc.to_csv("Coaches/team_coaches.csv", index=False)
        self.assertTrue(coach_hiring.one_team_each(YEAR, "season", "A"))
        after = pd.read_csv("Coaches/team_coaches.csv")
        self.assertEqual(after[after.Coach == boss][["Team", "Position"]].values.tolist(), [["A", "HC"], ["A", "OC"]])
        self.assertEqual(sorted(after[after.Position == "HC"]["Team"]), sorted(tc[tc.Position == "HC"]["Team"]))
        self.assertEqual(len(after), len(tc))


class StaffFirings(unittest.TestCase):
    def test_ai_fires_coordinators_of_bad_units_never_the_users_staff(self):
        from Coaches import create_coaches
        cwd = os.getcwd()
        tmp = tempfile.TemporaryDirectory()
        os.chdir(tmp.name)
        try:
            os.makedirs("Coaches")
            os.makedirs(f"Games/{YEAR - 1}")
            games = [("A", "B", 3, 40), ("C", "D", 40, 3), ("A", "D", 3, 40), ("C", "B", 40, 3)] * 5
            pd.DataFrame(games, columns=["Home", "Away", "Home_Score", "Away_Score"]).to_csv(f"Games/{YEAR - 1}/season_results.csv", index=False)
            rows = [[t, r, f"{t}{r}", 2, 1e6] for t in "ABCD" for r in ("HC", "OC", "DC", "QB")]
            pd.DataFrame(rows, columns=["Team", "Position", "Coach", "contract", "salary"]).to_csv("Coaches/team_coaches.csv", index=False)
            rng = type("R", (), {"random": lambda self: 0.1})()                 # tout tirage < 25 % : les candidats sont licenciés
            fired = create_coaches.staff_firings(YEAR, user_team="A", rng=rng)
            names = {(f["Team"], f["Position"]) for f in fired}
            self.assertFalse(any(t == "A" for t, _ in names))
            self.assertFalse(any(p == "HC" for _, p in names))
            self.assertIn(("B", "OC"), names)                                     # B : attaque la plus faible (points marqués)
            kept = pd.read_csv("Coaches/team_coaches.csv")
            self.assertFalse(((kept.Team == "B") & (kept.Position == "OC")).any())
        finally:
            os.chdir(cwd)
            tmp.cleanup()


if __name__ == "__main__":
    unittest.main()
