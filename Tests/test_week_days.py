"""Semaine jour par jour : focus accumulés, play calling sheet, blessures à l'entraînement."""
import os
import random
import sys
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import callsheet, gameplan, roster  # noqa: E402
from FootballEngine.game import simulate_game  # noqa: E402
from Game import player_status as PS  # noqa: E402


class AccumulatedFocus(unittest.TestCase):
    def test_film_on_the_opponent_adds_a_small_capped_bonus_to_the_chosen_focus_only(self):
        _, _, base = gameplan.week_focus(["run_inside"], ["pass_rush"], [])
        _, _, two = gameplan.week_focus(["run_inside"], ["pass_rush"], [], 2)
        _, _, many = gameplan.week_focus(["run_inside"], ["pass_rush"], [], 9)
        self.assertEqual(base, {"run_inside": 1.0, "pass_rush": 1.0})
        self.assertEqual(two, {"run_inside": 1.1, "pass_rush": 1.1})
        self.assertEqual(many, {"run_inside": 1.15, "pass_rush": 1.15})          # plafonné à 3 séances
        self.assertLess(gameplan.FILM_WEIGHT * gameplan.FILM_MAX_SESSIONS, gameplan.DAY_WEIGHT)    # moins qu'un jour d'entraînement
        _, _, capped = gameplan.week_focus(["run_inside"], [], [{"offense": "run_inside"}] * 3, 3)
        self.assertEqual(capped["run_inside"], gameplan.MAX_WEIGHT)            # le plafond général tient
        self.assertEqual(gameplan.week_focus([], [], [], 3)[2], {})            # sans focus choisi, rien à renforcer

    def test_days_add_up_and_cap(self):
        off, dfn, w = gameplan.week_focus(["run_inside"], ["pass_rush"], [{"offense": "run_inside", "defense": "cover_deep"}] * 3)
        self.assertEqual(off, ("run_inside",))
        self.assertEqual(dfn, ("pass_rush", "cover_deep"))
        self.assertEqual(w["run_inside"], gameplan.MAX_WEIGHT)             # 1,0 + 3 x 0,35 plafonné
        self.assertAlmostEqual(w["cover_deep"], gameplan.MAX_WEIGHT)   # 3 jours : 1,0 + 1,05 plafonné
        self.assertAlmostEqual(w["pass_rush"], 1.0)

    def test_one_training_day_gives_x1_35_never_x0_35(self):
        _, _, w = gameplan.week_focus([], [], [{"offense": "pass_deep"}])
        self.assertAlmostEqual(w["pass_deep"], 1.35)
        _, _, w = gameplan.week_focus([], [], [{"offense": "pass_deep"}] * 2)
        self.assertAlmostEqual(w["pass_deep"], 1.6)

    def test_more_than_two_focus_per_side_allowed_with_training(self):
        days = [{"offense": "run_inside"}, {"offense": "pass_deep"}, {"offense": "beat_man"}]
        off, dfn, w = gameplan.week_focus(["protection"], [], days)
        plan = gameplan.make_plan(off, dfn, 90, 90, weights=w)
        self.assertEqual(len(plan.offense), 4)

    def test_weight_scales_the_bonus(self):
        base = gameplan.make_plan(["run_inside"], [], 90, 90)
        trained = gameplan.make_plan(["run_inside"], [], 90, 90, weights={"run_inside": 1.6})
        self.assertAlmostEqual(gameplan.run_points(trained, None, "inside")[0], 1.6 * gameplan.run_points(base, None, "inside")[0])

    def test_unknown_focus_refused(self):
        with self.assertRaises(ValueError):
            gameplan.week_focus([], [], [{"offense": "inconnu"}])


class CallSheet(unittest.TestCase):
    def test_validation(self):
        ok = callsheet.validate_sheet({"1st": [{"personnel": "11", "kind": "run", "play": "inside_left"}]})
        self.assertEqual(ok["1st"][0]["play"], "inside_left")
        with self.assertRaises(ValueError):
            callsheet.validate_sheet({"inconnue": []})
        with self.assertRaises(ValueError):
            callsheet.validate_sheet({"1st": [{"personnel": "11", "kind": "run", "play": "zzz"}]})
        with self.assertRaises(ValueError):
            callsheet.validate_sheet({"1st": [{"personnel": "11", "kind": "run", "play": "inside_left"}] * (callsheet.MAX["1st"] + 1)})

    def test_most_precise_situation_wins(self):
        sheet = {"red_zone": [{"personnel": "11", "kind": "pass", "play": "slant"}], "3rd_long": [{"personnel": "11", "kind": "pass", "play": "deep"}]}
        rng = random.Random(1)
        self.assertEqual(callsheet.pick(sheet, 3, 9, 85, rng).play, "slant")       # zone de rouge avant down & distance
        self.assertEqual(callsheet.pick(sheet, 3, 9, 40, rng).play, "deep")
        self.assertIsNone(callsheet.pick(sheet, 1, 10, 40, rng))                   # feuille muette : l'IA décide

    def test_engine_follows_the_sheet(self):
        sheet = callsheet.validate_sheet({"1st": [{"personnel": "11", "kind": "run", "play": "inside_center"}]})
        res = simulate_game(roster.load_team("Patriots"), roster.load_team("Chiefs"), seed=5, controllers={"Patriots": callsheet.SheetController(sheet)})
        firsts = [e for e in res.events if e.type in ("run", "pass", "sack") and e.situation.offense == "Patriots" and e.situation.down == 1
                  and not (e.situation.quarter == 4 and e.situation.clock <= 150)]                 # mené en fin de match, le coordinateur passe outre la feuille
        self.assertGreater(len(firsts), 10)
        self.assertGreater(sum(e.offense_call.get("play") == "inside_center" for e in (x for x in firsts)) / len(firsts), 0.9)


    def test_your_own_plays_can_be_on_the_sheet(self):
        from unittest import mock
        from FootballEngine import custom_play as CP
        cp = CP.CustomPlay("slant", "11", "shotgun", CP.from_formation("shotgun", "11"), "left")
        saved = {"custom_plays": [{"name": "My slant", **CP.to_dict(cp)}]}
        from Game import play_designer
        drawn = play_designer.diagram(saved["custom_plays"][0])
        self.assertEqual(len(drawn["players"]), 11)
        self.assertTrue(drawn["routes"])
        sheet = callsheet.validate_sheet({"1st": [{"custom": "My slant"}, {"custom": "Deleted"}], "2nd_long": [{"custom": "Deleted"}]})
        with mock.patch("FootballEngine.team_settings.get", side_effect=lambda team: saved if team == "Patriots" else {}):
            for seed in range(6):                                                          # un jeu supprimé du playbook n'est jamais tiré
                call = callsheet.pick(sheet, 1, 10, 40, random.Random(seed), "Patriots")
                self.assertEqual((call.play, call.custom.personnel), ("slant", "11"))
            self.assertIsNone(callsheet.pick(sheet, 2, 9, 40, random.Random(1), "Patriots"))
            res = simulate_game(roster.load_team("Patriots"), roster.load_team("Chiefs"), seed=5, controllers={"Patriots": callsheet.SheetController(sheet, "Patriots")})
        firsts = [e for e in res.events if e.type in ("run", "pass", "sack") and e.situation.offense == "Patriots" and e.situation.down == 1
                  and not (e.situation.quarter == 4 and e.situation.clock <= 150)]
        self.assertGreater(sum(e.offense_call.get("play") == "slant" for e in firsts) / len(firsts), 0.8)


class CoordinatorCallsFromTheSheet(unittest.TestCase):
    """Le coordinateur choisit dans la feuille selon la situation, au lieu de tirer au sort."""

    @classmethod
    def setUpClass(cls):
        from FootballEngine import suggest
        from FootballEngine.game import Game
        cls.game = Game(roster.load_team("Patriots"), roster.load_team("Chiefs"), seed=5)
        cls.sheet, cls.defense = suggest.sheet(cls.game, "Patriots"), suggest.sheet(cls.game, "Patriots", "defense")

    def state(self, **kw):
        import dataclasses
        return dataclasses.replace(self.game.state(), **{**dict(quarter=1, clock=900, diff=0, down=1, distance=10, yard_line=40), **kw})

    def pass_share(self, **kw):
        from FootballEngine import sheet_caller
        calls = [callsheet.to_call(e) for e in self.sheet["1st"]]
        w = sheet_caller.offense_weights(self.game, "Patriots", self.state(**kw), calls)
        return sum(x for x, c in zip(w, calls) if c.kind == "pass") / sum(w)

    def test_staff_sheet_is_deep_where_it_is_used_most(self):
        for side, sheet in (("offense", self.sheet), ("defense", self.defense)):
            self.assertEqual({k: len(v) for k, v in sheet.items()}, callsheet.DEFAULT[side])
        self.assertGreaterEqual(len({e["play"] for e in self.sheet["1st"]}), 15)
        self.assertTrue(all(callsheet.DEFAULT[side][k] <= callsheet.MAX[k] for side in callsheet.DEFAULT for k in callsheet.MAX))

    def test_score_and_clock_decide(self):
        behind, normal, ahead = self.pass_share(quarter=4, clock=80, diff=-7), self.pass_share(), self.pass_share(quarter=4, clock=200, diff=7)
        self.assertGreater(behind, normal + 0.15)
        self.assertLess(ahead, normal - 0.1)

    def test_a_box_that_does_not_fit_leaves_the_call_to_the_coordinator(self):
        runs = {"3rd_long": [{"personnel": "11", "kind": "run", "play": "inside_left"}]}
        s = self.state(quarter=4, clock=60, diff=-7, down=3, distance=12)
        self.assertIsNone(callsheet.coordinator_pick(runs, s, self.game, "Patriots"))
        self.assertFalse(callsheet.ranked_box(runs, s, self.game, "Patriots")["fits"])
        self.assertIsNotNone(callsheet.coordinator_pick(runs, self.state(down=3, distance=12), self.game, "Patriots"))

    def test_ranking_is_only_a_view(self):
        before = self.game.rng.getstate()
        s = self.state()
        box = callsheet.ranked_box(self.sheet, s, self.game, "Patriots")
        self.assertEqual(sorted(map(str, box["entries"])), sorted(map(str, self.sheet["1st"])))
        callsheet.ranked_box(self.defense, s, self.game, "Patriots", "22")
        self.assertEqual(self.game.rng.getstate(), before)


NICKEL = {"personnel": "nickel", "coverage": "cover_4", "blitz": "lb", "front": "over"}


class DefenseSheet(unittest.TestCase):
    def test_validation_and_stale_creations(self):
        out = callsheet.validate_def_sheet({"1st": [NICKEL, {**NICKEL, "front": "custom:Gone:12345678"}]}, "Patriots")
        self.assertEqual(len(out["1st"]), 1)                                              # un front supprimé du playbook quitte la feuille
        with self.assertRaises(ValueError):
            callsheet.validate_def_sheet({"1st": [{**NICKEL, "coverage": "zzz"}]})

    def test_same_call_with_the_right_players(self):
        self.assertEqual(callsheet.match_personnel(NICKEL, "11"), NICKEL)
        heavy = callsheet.match_personnel(NICKEL, "22")
        self.assertEqual((heavy["personnel"], heavy["coverage"], heavy["blitz"], heavy["adjusted"]), ("4-3", "cover_4", "lb", "nickel"))
        self.assertEqual(callsheet.match_personnel({**NICKEL, "personnel": "3-4", "front": None}, "10")["personnel"], "nickel")
        self.assertIsNone(callsheet.match_personnel({**NICKEL, "coverage": "custom:Mine:12345678"}, "22"))
        sheet = {"1st": [NICKEL, {"personnel": "3-4", "coverage": "cover_2"}]}
        for seed in range(6):                                                             # l'appel écrit pour ce personnel passe avant celui qu'il faut adapter
            self.assertEqual(callsheet.pick_def(sheet, 1, 10, 40, "12", random.Random(seed)).coverage, "cover_2")
        self.assertIsNone(callsheet.pick_def(sheet, 3, 9, 40, "11", random.Random(1)))

    def test_engine_follows_the_defensive_sheet(self):
        sheet = callsheet.validate_def_sheet({"1st": [NICKEL]})
        res = simulate_game(roster.load_team("Patriots"), roster.load_team("Chiefs"), seed=5, controllers={"Patriots": callsheet.SheetController({}, "Patriots", sheet)})
        firsts = [e for e in res.events if e.type in ("run", "pass", "sack") and e.situation.defense == "Patriots" and e.situation.down == 1 and e.situation.yard_line < 80]
        self.assertGreater(len(firsts), 8)
        self.assertGreater(sum(e.defense_call["coverage"] == "cover_4" for e in firsts) / len(firsts), 0.9)
        for e in firsts:
            if e.offense_call["personnel"] in ("12", "13", "21", "22") and "no_huddle" not in e.offense_call:
                self.assertIn(e.defense_call["personnel"], ("4-3", "3-4"))

    def test_practice_gives_a_share_of_its_reps_to_the_sheet(self):
        from Game import playbook_learning as PL
        learn = {"slant": 0.02, "curl": 0.02}
        self.assertEqual(PL.with_sheet(learn, []), learn)
        for n in (1, 5, 30):
            out = PL.with_sheet(learn, [f"p{i}" for i in range(n)])
            self.assertAlmostEqual(sum(out.values()), 0.04)                               # rien de gratuit : le total des répétitions ne bouge pas
            self.assertAlmostEqual(out["p0"], 0.04 * PL.SHEET_SHARE / n)
        self.assertEqual(set(callsheet.def_keys({"1st": [NICKEL]}, "Patriots")), {"front:over", "cov:cover_4", "blitz:lb"})


class TrainingInjuries(unittest.TestCase):
    def test_rate_scales_with_intensity_and_is_lower_than_certain(self):
        rng = np.random.default_rng(3)
        n = 20000
        base = sum(PS.training_injury_weeks(75, True, rng) > 0 for _ in range(n)) / n
        heavy = sum(PS.training_injury_weeks(75, True, rng, intensity=1.45) > 0 for _ in range(n)) / n
        self.assertGreater(base, 0.0005)
        self.assertLess(base, 0.01)
        self.assertGreater(heavy, base)

    def test_forced_training_injury_is_reported_with_its_cause(self):
        import pandas as pd
        status = pd.DataFrame({"player_id": ["A"], "production": 50.0, "games": 0, "injured_weeks": 0, "injury_total": 0, "refuses_extension": False, "ask_prev": np.nan})
        players = pd.DataFrame({"player_id": ["A"], "position": "RB", "grade": 70.0, "durability": 20.0, "team": "T", "starter": True})
        out, hurt = PS.week_update(status, players, {"T": (0.0, 0.0)}, np.random.default_rng(1), game_injuries=set(), training_rate=10.0)
        self.assertEqual(hurt[0]["cause"], "training")
        self.assertGreater(int(out.set_index("player_id").loc["A", "injured_weeks"]), 0)
        out2, hurt2 = PS.week_update(status, players, {"T": (0.0, 0.0)}, np.random.default_rng(1), game_injuries=set(), training_rate=0.0)
        self.assertEqual(hurt2, [])


class WeekFlow(unittest.TestCase):
    YEAR = 2098

    def setUp(self):
        import shutil
        from unittest import mock
        shutil.rmtree(f"Games/{self.YEAR}", ignore_errors=True)
        os.makedirs(f"Games/{self.YEAR}", exist_ok=True)
        game = {"game_id": 7, "week": 4, "home": "Patriots", "away": "Chiefs", "opponent": "Chiefs", "at_home": True}
        self.patches = [mock.patch("Game.gameweek.upcoming_game", return_value=game), mock.patch("Game.week_days.write_save"),
                        mock.patch("Game.modes.controls_coach", return_value=True)]
        for p in self.patches:
            p.start()
        self.save = {"year": self.YEAR, "team": "Patriots", "phase": "season", "week": 3}

    def tearDown(self):
        import shutil
        for p in self.patches:
            p.stop()
        shutil.rmtree(f"Games/{self.YEAR}", ignore_errors=True)

    def test_week_goes_day_by_day_and_focus_accumulate(self):
        from FootballEngine import adapter
        from Game import week_days
        v = week_days.view(self.save)
        self.assertEqual([d["id"] for d in v["days"]], ["mon", "wed", "thu", "fri", "sat", "sun"])
        self.assertEqual(v["day"], "mon")
        week_days.on_focus_set(self.save, v["game"], ["run_inside"], ["pass_rush"])          # lundi : coaches meeting
        week_days.advance(self.save)
        week_days.set_training(self.save, "wed", "run_inside", "cover_deep")
        week_days.advance(self.save)
        v = week_days.set_training(self.save, "thu", "run_inside", None)
        self.assertEqual(v["day"], "thu")
        acc = {x["id"]: x["weight"] for x in v["accumulated"]["offense"]}
        self.assertAlmostEqual(acc["run_inside"], gameplan.MAX_WEIGHT)               # 1,0 + 2 x 0,35 = 1,7 plafonné
        self.assertAlmostEqual(v["injury_risk"], 1.0 + 2 * week_days.TRAINING_RISK_PER_DAY)
        with self.assertRaises(ValueError):
            week_days.set_training(self.save, "wed", "pass_deep", None)                          # on est jeudi : mercredi est passé
        saved = adapter.load_user_plans(self.YEAR, 7)["Patriots"]
        self.assertIn("cover_deep", saved["defense"])
        self.assertAlmostEqual(saved["weights"]["run_inside"], acc["run_inside"])
        week_days.skip_to_game(self.save)
        self.assertEqual(week_days.view(self.save)["day"], "sun")

    def test_sheet_roundtrip(self):
        from FootballEngine import adapter
        from Game import week_days
        out = week_days.set_sheet(self.save, {"3rd_long": [{"personnel": "11", "kind": "pass", "play": "slant", "tag": "man_beater"}]})
        self.assertEqual(out["sheet"]["3rd_long"][0]["play"], "slant")
        self.assertEqual(adapter.load_call_sheet(self.YEAR + 1, "Patriots")["3rd_long"][0]["tag"], "man_beater")        # reportée à la saison suivante
        with self.assertRaises(ValueError):
            week_days.set_sheet(self.save, {"3rd_long": [{"personnel": "11", "kind": "pass", "play": "nope"}]})

    def test_sheet_rewritten_every_week_when_asked(self):
        from unittest import mock
        from Game import week_days
        mine = {"1st": [{"personnel": "11", "kind": "run", "play": "inside_left"}]}
        week_days.set_sheet(self.save, mine)
        self.assertEqual(list(week_days.sheet_view(self.save)["sheet"]), ["1st"])            # case non cochée : rien ne bouge
        out = week_days.set_sheet_auto(self.save, True)
        self.assertEqual({k: len(v) for k, v in out["sheet"].items()}, callsheet.DEFAULT["offense"])
        week_days.set_sheet(self.save, mine)                                                  # retouchée : reste telle quelle cette semaine
        self.save["gameplan"] = {"offense": "changed"}
        self.assertEqual(list(week_days.sheet_view(self.save)["sheet"]), ["1st"])
        game = {"game_id": 8, "week": 5, "home": "Patriots", "away": "Chiefs", "opponent": "Chiefs", "at_home": True}
        with mock.patch("Game.gameweek.upcoming_game", return_value=game):                    # semaine suivante : réécrite
            self.assertEqual(set(week_days.sheet_view(self.save)["sheet"]), set(callsheet.SITUATIONS))

    def test_coordinator_completes_the_sheet_and_keeps_your_plays(self):
        from Game import week_days
        mine = {"1st": [{"personnel": "11", "kind": "run", "play": "inside_left"}]}
        week_days.set_sheet(self.save, mine)
        out = week_days.fill_sheet(self.save)["sheet"]
        self.assertEqual(out["1st"][0]["play"], "inside_left")                             # vos jeux ne bougent pas
        self.assertEqual({k: len(v) for k, v in out.items()}, callsheet.DEFAULT["offense"])
        self.assertEqual(len({e["play"] for e in out["1st"]}), len(out["1st"]))
        self.assertEqual(set(out), set(callsheet.SITUATIONS))
        self.assertEqual(week_days.fill_sheet(self.save)["sheet"], out)                    # plus rien à remplir

    def test_both_sheets_live_side_by_side(self):
        from Game import playbook_learning as PL
        from Game import week_days
        week_days.set_sheet(self.save, {"1st": [{"personnel": "11", "kind": "run", "play": "inside_left"}]})
        out = week_days.set_sheet(self.save, {"3rd_long": [NICKEL]}, "defense")
        self.assertEqual((list(out["sheet"]), list(out["defense"])), (["1st"], ["3rd_long"]))
        self.assertEqual((PL.sheet_plays(self.save), PL.sheet_defense(self.save)), (["inside_left"], ["front:over", "cov:cover_4", "blitz:lb"]))
        out = week_days.fill_sheet(self.save, side="defense")
        self.assertEqual((set(out["defense"]), list(out["sheet"])), (set(callsheet.SITUATIONS), ["1st"]))
        self.assertEqual(out["defense"]["3rd_long"][0]["coverage"], "cover_4")


if __name__ == "__main__":
    unittest.main()


class TeamBuilding(unittest.TestCase):
    """Team building : le focus du lundi survit, et la séance du vendredi est vraiment remplacée."""

    def setUp(self):
        from FootballEngine import adapter
        from Game import gameweek, modes, week_days
        self.WD = week_days
        self.saved = (modes.controls_coach, modes.runs_week, gameweek.upcoming_game, adapter.save_user_plan, week_days.write_save, week_days._film)
        modes.controls_coach = modes.runs_week = lambda s: True
        gameweek.upcoming_game = lambda s: {"game_id": "G1", "opponent": "Jets"}
        self.plans = []
        adapter.save_user_plan = lambda year, gid, team, off, dfn, *a, **k: self.plans.append((off, dfn))
        week_days.write_save = lambda s: None
        week_days._film = lambda s, g: 0
        self.save = {"year": 2026, "team": "Patriots", "phase": "season", "gameplan": {"game_id": "G1", "offense": ["run_inside"], "defense": ["pass_rush"], "weights": {}}}

    def tearDown(self):
        from FootballEngine import adapter
        from Game import gameweek, modes, week_days
        modes.controls_coach, modes.runs_week, gameweek.upcoming_game, adapter.save_user_plan, week_days.write_save, week_days._film = self.saved

    def test_ticking_it_on_monday_keeps_the_coaches_meeting_focus(self):
        self.WD.set_team_building(self.save, True)
        self.assertEqual(self.save["gameplan"]["offense"], ["run_inside"])
        self.assertEqual(self.plans[-1], (("run_inside",), ("pass_rush",)))
        self.WD.advance(self.save)
        self.assertEqual(self.save["week_days"]["monday"], {"offense": ["run_inside"], "defense": ["pass_rush"]})

    def test_the_last_practice_is_replaced_and_costs_no_injury_risk(self):
        last = gameplan.TRAINING_DAYS[-1]
        self.WD.set_training(self.save, last, "run_inside", None)
        self.assertGreater(self.WD.training_intensity(self.save), 1.0)
        self.WD.set_team_building(self.save, True)
        self.assertEqual(self.WD.training_intensity(self.save), 1.0)
        day = next(d for d in self.WD.view(self.save)["days"] if d["id"] == last)
        self.assertTrue(day["team_building"])
        self.assertIsNone(day["choice"])
        with self.assertRaises(ValueError):
            self.WD.set_training(self.save, last, "run_inside", None)
        self.WD.set_team_building(self.save, False)
        self.WD.set_training(self.save, last, "run_inside", None)

    def test_too_late_after_the_last_practice(self):
        self.WD._state(self.save, {"game_id": "G1"})["day"] = "sat"
        with self.assertRaises(ValueError):
            self.WD.set_team_building(self.save, True)
