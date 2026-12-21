"""Étape 6 du jour par jour : une semaine jouée jour par jour vaut le pas hebdomadaire (tolérance), Next = rattrapage de la semaine, Skip applique le plan du staff ;
et la récupération après un match (saison ou pré-saison) : sans repos, usure, risque de blessure et perte d'endurance."""
import datetime as dt
import os
import sys
import unittest
from unittest import mock

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import knowledge, roster  # noqa: E402
from Game import day_calendar as DC, day_plan as DP, playbook_learning as PL, training  # noqa: E402
from Tests.test_day_training import Env, StubBook, TEAM  # noqa: E402

WEEKLY_PLAYS = ["slant", "curl", "post", "dig", "inside_left", "outside_left"]       # 6 jeux : la cadence de référence du pas hebdomadaire (dilution 1)


def weekly_mass(save):
    """Ce que le pas hebdomadaire actuel (`playbook_learning._train`) fait apprendre à un quarterback de votre équipe en une semaine."""
    book = StubBook()
    players = pd.DataFrame({"player_id": ["qb"], "team": [TEAM]})
    with mock.patch.object(PL, "user_week_plays", lambda s: list(WEEKLY_PLAYS)), mock.patch.object(PL.modes, "runs_offense", lambda s: True), \
            mock.patch.object(training, "time_factor", lambda s, t=None: 1.0):
        PL._train(save, players, book, {}, {})
    return sum(v for (pid, key), v in book.gains.items() if pid == "qb")


OPEN_DAYS_OF_A_STANDARD_WEEK = 5          # lundi, mercredi, jeudi, vendredi, samedi (mardi de congé, dimanche match)


def daily_mass(save, week):
    """Ce que la période de la semaine `week` jouée jour par jour (plans du staff) fait apprendre au même joueur, ramené à une semaine type de 5 jours d'entraînement
    (une semaine courte, après un match du jeudi, en compte moins ; une semaine de bye, plus)."""
    DC.settle(save, DC.week_target(save, week), DC.week_start(save, week))
    open_days = len([e for e in save["day_log"] if e["source"] != "nfl"])
    book = StubBook()
    PL.apply_day_activities(save, book, save["day_training"]["pending"])
    mass = sum(v for (pid, key), v in book.gains.items() if pid == "qb" and not key.startswith("sit:"))
    return mass / open_days * OPEN_DAYS_OF_A_STANDARD_WEEK


class WeekEquivalence(Env):
    def test_a_staff_week_day_by_day_learns_about_what_the_weekly_step_taught(self):
        ratio = daily_mass(self.save, 3) / weekly_mass(self.save)
        self.assertGreater(ratio, 0.90, ratio)
        self.assertLess(ratio, 1.15, ratio)

    def test_the_training_split_is_the_reference_one(self):
        std = DP.standard_week()
        self.assertEqual(DP.playbook_share(std), 1.0)
        self.assertEqual(DP.personal_share(std), 1.0)
        shares = DP.practice_shares(std)
        self.assertEqual((shares["st"], shares["nh"], shares["sit"]), (training.DEFAULT_ST, training.DEFAULT_NH, training.DEFAULT_SIT))

    def test_every_week_of_the_staff_plan_has_the_same_mass_per_training_day(self):
        masses = [daily_mass(make_fresh(self), w) for w in (2, 3, 4, 5, 7, 8)]
        self.assertLess(max(masses) / min(masses), 1.20, masses)

    def test_a_staff_week_changes_neither_wear_nor_injury_risk(self):
        DC.settle(self.save, DC.week_target(self.save, 3), DC.week_start(self.save, 3))
        w = DC.week_wear(self.save, 3)
        self.assertAlmostEqual(w["load"], 0.0)
        self.assertAlmostEqual(w["intensity"], 1.0)
        self.assertAlmostEqual(w["recovery_units"], 0.0)


def make_fresh(case):
    from Tests.test_day_training import make_save
    save = make_save()
    return save


class SkipIsTheStaffPlan(Env):
    def setUp(self):
        super().setUp()
        DC.set_plan  # noqa: B018 - le module est importé
        DC._set_day(self.save, DC.week_start(self.save, 3))

    def test_skip_to_the_next_game_plays_every_day_with_the_recommendation_of_the_staff(self):
        DC.skip_to(self.save, "next_game")
        log = [e for e in self.save["day_log"] if e["date"] >= DC.week_start(self.save, 3).isoformat()]
        self.assertTrue(log)
        games, byes = DC.build_games(self.save), DC.bye_weeks(self.save)
        for e in log:
            self.assertEqual(e["source"], "staff", e)
            rec = DC.recommended(self.save, dt.date.fromisoformat(e["date"]), games, byes, 30.0)
            self.assertEqual((e["am"], e["pm"], e["eve"]), (rec["am"], rec["pm"], rec["eve"]), e)

    def test_a_day_you_planned_keeps_your_plan_and_the_others_the_staff(self):
        start = DC.week_start(self.save, 3)
        day = start + dt.timedelta(days=3)
        games, byes = DC.build_games(self.save), DC.bye_weeks(self.save)
        self.assertEqual(DC.kind_of(self.save, day, games, byes), DP.KIND_OPEN)
        DC.set_plan(self.save, day.isoformat(), "package:pass_deep", "rest", "video:opponent")
        DC.skip_to(self.save, "next_game")
        by_date = {e["date"]: e for e in self.save["day_log"]}
        self.assertEqual(by_date[day.isoformat()]["source"], "player")
        self.assertEqual(by_date[day.isoformat()]["am"], "package:pass_deep")
        self.assertTrue(all(e["source"] == "staff" for d, e in by_date.items() if d != day.isoformat()))

    def test_next_day_by_day_equals_a_single_skip_and_the_weekly_catch_up(self):
        a, b, c = [dict(self.save) for _ in range(3)]
        for s in (a, b, c):
            s.pop("day_training", None)
            s["day_log"], s["day_plans"] = [], {}
            DC._set_day(s, DC.week_start(s, 3))
        target = DC.week_target(self.save, 3)
        while DC.current_day(a) < target:
            DC._advance_one(a, DC.build_games(a), DC.bye_weeks(a), force=True)
        DC.settle(b, target, DC.week_start(b, 3))
        while DC.current_day(c) < target:
            DC._advance_one(c, DC.build_games(c), DC.bye_weeks(c), force=True)
        key = lambda s: (s["day_training"]["pending"], s["day_training"]["std_acts"])        # noqa: E731
        self.assertEqual(key(a), key(b))
        self.assertEqual(key(a), key(c))
        self.assertTrue(all(e["source"] in ("staff", "nfl") for e in a["day_log"]))


class RecoveryAfterAGame(Env):
    def period(self, week, plan):
        """Joue la période de la semaine `week` : `plan` = {jour (0 = lendemain du match) : (am, pm, eve)} pour les jours libres, le staff pour les autres."""
        start = DC.week_start(self.save, week)
        games, byes = DC.build_games(self.save), DC.bye_weeks(self.save)
        for offset, acts in plan.items():
            day = start + dt.timedelta(days=offset)
            if DC.kind_of(self.save, day, games, byes) == DP.KIND_OPEN:
                DC.set_plan(self.save, day.isoformat(), *acts)
        DC.settle(self.save, DC.week_target(self.save, week), start)
        return DC.week_wear(self.save, week)

    def test_the_staff_gives_the_group_a_full_rest_the_day_after_a_game(self):
        plan = DP.recommend(DP.KIND_OPEN, 6, 1, 30.0)
        self.assertEqual((plan["am"], plan["pm"], plan["eve"]), ("rest", "rest", "rest"))

    def test_training_hard_right_after_a_game_costs_wear_and_raises_the_injury_risk(self):
        hard = self.period(3, {0: ("package:run_inside", "package:run_inside", "workout"), 1: ("package:run_inside", "package:run_inside", "workout")})
        self.assertGreater(hard["recovery_units"], 0)
        self.assertGreater(hard["load"], 0)
        self.assertGreater(hard["intensity"], 1.0)

    def test_the_more_you_skip_the_rest_the_more_it_costs(self):
        light = self.period(3, {0: ("rest", "package:pass_short", "rest")})
        self.save.pop("day_training", None)
        self.save["day_plans"], self.save["day_log"] = {}, []
        DC._set_day(self.save, DC.week_start(self.save, 3))
        heavy = self.period(3, {0: ("package:run_inside", "package:run_inside", "workout")})
        self.assertGreater(heavy["load"], light["load"])
        self.assertGreater(heavy["intensity"], light["intensity"])

    def test_resting_more_than_the_staff_helps_but_less_than_skipping_hurts(self):
        self.assertEqual(DP.recovery_units(["rest"] * 3, ["rest"] * 3), 0.0)
        gain = DP.recovery_units(["rest"] * 3, ["situation:red_zone", "package:run_inside", "workout"])
        loss = DP.recovery_units(["situation:red_zone", "package:run_inside", "workout"], ["rest"] * 3)
        self.assertLess(gain, 0)
        self.assertGreater(loss, 0)
        self.assertLess(abs(gain), loss)

    def test_the_window_covers_the_two_days_after_a_game_only(self):
        self.period(3, {})
        st = self.save["day_training"]
        self.assertTrue(st["rec_acts"])
        self.assertLessEqual(len(st["rec_acts"]), 3 * DP.POST_GAME_DAYS)
        self.assertEqual(len(st["rec_acts"]), len(st["rec_std"]))

    def test_the_view_marks_the_recovery_days(self):
        start = DC.week_start(self.save, 3)
        DC._set_day(self.save, start)
        days = DC.view(self.save, days=7)["days"]
        flags = {d["date"]: d["recovery_window"] for d in days}
        self.assertTrue(flags[start.isoformat()])
        self.assertFalse(flags[(start + dt.timedelta(days=5)).isoformat()])

    def test_the_cycle_close_forgets_the_window(self):
        self.period(3, {})
        DC.close_cycle(self.save)
        self.assertEqual(self.save["day_training"]["rec_acts"], [])

    def test_a_preseason_game_has_its_recovery_window_too(self):
        save = dict(self.save, phase="preseason")
        pre = DC.preseason_target(save, 1)
        day = pre                                               # lendemain du match 1 : le staff repose le groupe
        games, byes = DC.build_games(save), DC.bye_weeks(save)
        self.assertEqual(DC.kind_of(save, day, games, byes), DP.KIND_OPEN)
        rec = DC.recommended(save, day, games, byes, 30.0)
        self.assertEqual((rec["am"], rec["pm"], rec["eve"]), ("rest", "rest", "rest"))
        DC.set_plan(save, day.isoformat(), "package:run_inside", "package:run_inside", "workout", games, byes)
        DC._set_day(save, day)
        DC.settle(save, DC.preseason_target(save, 2))
        w = DC.preseason_wear(save, 2)
        self.assertIsNotNone(w)
        self.assertGreater(w["recovery_units"], 0)


class Endurance(unittest.TestCase):
    def test_a_normal_workload_keeps_the_endurance_and_a_worn_player_loses_some(self):
        self.assertEqual(knowledge.endurance_loss(0.0), 0.0)
        self.assertEqual(knowledge.endurance_loss(knowledge.ENDURANCE_FROM), 0.0)
        self.assertGreater(knowledge.endurance_loss(80.0), 0.0)
        self.assertAlmostEqual(knowledge.endurance_loss(100.0), knowledge.ENDURANCE_MAX)
        self.assertGreater(knowledge.endurance_loss(90.0), knowledge.endurance_loss(70.0))

    def test_a_worn_player_starts_the_game_with_less_energy(self):
        sheet = roster.load_team("Patriots")
        starter = sheet.at("RB", 1)[0]
        starter.wear = 90.0
        try:
            fresh = sheet.fresh()
            self.assertLess(fresh.at("RB", 1)[0].energy, 100.0)
            starter.wear = 0.0
            self.assertEqual(sheet.fresh().at("RB", 1)[0].energy, 100.0)
        finally:
            starter.wear = 0.0


class DefenseAndSituations(Env):
    def test_defense_packages_train_your_defenders_only_and_not_the_offense(self):
        book = StubBook()
        PL.apply_day_activities(self.save, book, ["package:def_coverage"])
        self.assertTrue(any(k[0] == "lb" and k[1].startswith("cov:") for k in book.gains))
        self.assertFalse(any(k[0] == "qb" for k in book.gains))
        self.assertFalse(any(k[0] == "other" for k in book.gains))

    def test_an_offense_package_does_not_train_the_defense(self):
        book = StubBook()
        PL.apply_day_activities(self.save, book, ["package:pass_short"])
        self.assertFalse(any(k[0] == "lb" for k in book.gains))

    def test_defense_packages_are_valid_choices(self):
        for fam in DP.DEFENSE_FAMILIES:
            DP.parse(f"package:{fam}")
        ids = {o["id"] for o in DC.options()["field"]}
        self.assertTrue({f"package:{f}" for f in DP.DEFENSE_FAMILIES} <= ids)

    def test_every_game_situation_can_be_practiced_and_filmed(self):
        from FootballEngine import situations as SIT
        for s in SIT.SITUATIONS:
            self.assertIn(s, DP.SITUATIONS)
            eff = DP.effect(f"situation:{s}")
            self.assertIn(s, eff["sit"])
            DP.parse(f"video:{s}")
        for s in ("goal_line", "third_long", "five_minute"):
            self.assertIn(f"situation:{s}", {o["id"] for o in DC.options()["field"]})

    def test_one_situation_session_keeps_the_weekly_mass_per_situation(self):
        two = sum(DP.effect("situation:red_zone")["sit"].values()) * DP.STD_SIT_SLOTS
        self.assertAlmostEqual(two, PL.SIT_WEEK_RATE * len(DP.GAME_SITUATIONS))


BASE_DEFENSE = ["front:base", "front:nickel", "cov:cover_3", "cov:cover_2", "cov:man", "blitz:zone_blitz"]


class DefenseWeek(Env):
    """La défense de votre équipe suit le calendrier : les séances d'attaque se font en équipe complète (la défense travaille sa base en même temps) ; plus de pas hebdomadaire pour elle."""
    def setUp(self):
        super().setUp()
        p = mock.patch.object(PL, "load_base_defense", lambda: {TEAM: list(BASE_DEFENSE), "Chiefs": list(BASE_DEFENSE)})
        p.start()
        self.addCleanup(p.stop)

    def weekly(self):
        book = StubBook()
        dplayers = pd.DataFrame({"player_id": ["lb"], "team": [TEAM]})
        with mock.patch.object(training, "time_factor", lambda s, t=None: 1.0):
            PL._train_defense(self.save, dplayers, book, {})
        return sum(v for (pid, key), v in book.gains.items() if pid == "lb")

    def test_a_staff_week_teaches_the_defense_about_what_the_weekly_step_did(self):
        DC.settle(self.save, DC.week_target(self.save, 5), DC.week_start(self.save, 5))        # semaine à 5 jours d'entraînement
        book = StubBook()
        PL.apply_day_activities(self.save, book, self.save["day_training"]["pending"])
        daily = sum(v for (pid, key), v in book.gains.items() if pid == "lb" and not key.startswith("sit:"))
        ratio = daily / self.weekly()
        self.assertGreater(ratio, 0.85, ratio)
        self.assertLess(ratio, 1.15, ratio)

    def test_an_offense_session_trains_the_offense_and_the_defense_at_once(self):
        book = StubBook()
        PL.apply_day_activities(self.save, book, ["package:pass_short"])
        self.assertTrue(any(k[0] == "qb" for k in book.gains))
        self.assertTrue(any(k[0] == "lb" and k[1] in BASE_DEFENSE for k in book.gains))
        self.assertFalse(any(k[0] == "other" for k in book.gains))

    def test_rest_film_and_situation_sessions_do_not_work_the_base_defense(self):
        book = StubBook()
        PL.apply_day_activities(self.save, book, ["rest", "video:opponent", "situation:red_zone"])
        self.assertFalse(any(k[0] == "lb" and k[1] in BASE_DEFENSE for k in book.gains))

    def test_a_defense_session_trains_the_defenders_harder_than_the_passive_work(self):
        passive, focus = StubBook(), StubBook()
        PL.apply_day_activities(self.save, passive, ["package:pass_short"])
        PL.apply_day_activities(self.save, focus, ["package:def_coverage"])
        total = lambda b: sum(v for (p, k), v in b.gains.items() if p == "lb" and not k.startswith("sit:"))      # noqa: E731
        self.assertGreater(total(focus), total(passive) * 1.5)

    def test_the_game_film_adds_the_most_called_elements_of_the_last_game(self):
        from collections import Counter
        book = StubBook()
        dplayers = pd.DataFrame({"player_id": ["lb"], "team": [TEAM]})
        calls = {TEAM: Counter({"cov:cover_4": 30, "blitz:cb_blitz": 20, "front:base": 50, "cov:cover_3": 10, "front:okie": 5, "cov:man": 2, "cov:cover_1": 1})}
        PL._review_defense(self.save, dplayers, book, calls, TEAM)
        learned = {k for (pid, k) in book.gains if pid == "lb"}
        self.assertIn("cov:cover_4", learned)
        self.assertNotIn("front:base", learned)                         # déjà dans la base : travaillée pendant les séances
        self.assertEqual(len(learned), 2)                                # parmi les 4 plus appelés (front:base, cover_4, blitz:cb_blitz, cover_3), seuls cover_4 et cb_blitz sont hors base

    def test_no_film_work_without_defensive_calls(self):
        book = StubBook()
        PL._review_defense(self.save, pd.DataFrame({"player_id": ["lb"], "team": [TEAM]}), book, {}, TEAM)
        self.assertEqual(dict(book.gains), {})

    def test_the_weekly_step_skips_your_defense_while_the_calendar_drives(self):
        calls = {}
        with mock.patch.object(PL, "_train_defense", lambda *a, **k: calls.setdefault("skip", k.get("skip_team"))), \
                mock.patch.object(PL, "offense_players", lambda: pd.DataFrame({"player_id": ["qb"], "team": [TEAM]})), \
                mock.patch.object(PL, "defense_players", lambda: pd.DataFrame({"player_id": ["lb"], "team": [TEAM]})), \
                mock.patch.object(PL, "Book", lambda frame: StubBook()), mock.patch.object(PL, "_change_of_staff", lambda b: None), \
                mock.patch.object(PL, "load_base", lambda: {}), mock.patch.object(PL, "_called", lambda y, g: ({}, {})), \
                mock.patch.object(PL, "_train", lambda *a, **k: None), mock.patch.object(PL, "_learn_snaps", lambda *a, **k: None), \
                mock.patch.object(PL, "_train_special_teams", lambda *a, **k: None), mock.patch.object(PL, "_train_situations", lambda *a, **k: None), \
                mock.patch.object(PL, "_train_motions", lambda *a, **k: None), mock.patch.object(PL, "_train_nohuddle", lambda *a, **k: None):
            PL.week_update(self.save, 2, [])
        self.assertEqual(calls["skip"], TEAM)


class CoordinatorMode(Env):
    """Mode Carrière : le head coach décide des créneaux (repos, équipes spéciales, fitness, vidéo) ; le coordinateur règle le focus de son unité quand elle s'entraîne."""
    def setUp(self):
        super().setUp()
        self.role = "oc"
        patch = mock.patch.object(DC, "role_of", lambda s: self.role)
        patch.start()
        self.addCleanup(patch.stop)
        self.start = DC.week_start(self.save, 3)
        DC._set_day(self.save, self.start)
        self.games, self.byes = DC.build_games(self.save), DC.bye_weeks(self.save)

    def day_with(self, predicate):
        for i in range(0, 9):
            day = self.start + dt.timedelta(days=i)
            if DC.kind_of(self.save, day, self.games, self.byes) == DP.KIND_OPEN:
                rec = DC.recommended(self.save, day, self.games, self.byes, 30.0)
                if predicate(rec):
                    return day, rec
        self.fail("no such day")

    def test_the_slots_the_head_coach_gives_to_rest_or_special_teams_are_locked(self):
        day, rec = self.day_with(lambda r: r["am"] == "rest")
        DC.set_plan(self.save, day.isoformat(), "package:def_front" if self.role == "dc" else "package:pass_deep", "package:pass_deep", "workout")
        plan = self.save["day_plans"][day.isoformat()]
        self.assertEqual(plan["am"], "rest")                      # le head coach repose le groupe : pas le choix
        self.assertEqual(plan["eve"], rec["eve"])                 # le soir (fitness, vidéo, repos) est aussi le sien

    def test_when_the_unit_practices_the_coordinator_chooses_the_focus(self):
        day, rec = self.day_with(lambda r: r["pm"].startswith("package:"))
        DC.set_plan(self.save, day.isoformat(), rec["am"], "package:pass_deep", rec["eve"])
        self.assertEqual(self.save["day_plans"][day.isoformat()]["pm"], "package:pass_deep")
        view = [d for d in DC.view(self.save, days=9)["days"] if d["date"] == day.isoformat()][0]
        self.assertFalse(view["locked"]["pm"])
        self.assertTrue(view["locked"]["eve"])

    def test_special_teams_slots_are_locked(self):
        day, rec = self.day_with(lambda r: "situation:special_teams" in (r["am"], r["pm"]))
        view = [d for d in DC.view(self.save, days=9)["days"] if d["date"] == day.isoformat()][0]
        slot = "am" if rec["am"] == "situation:special_teams" else "pm"
        self.assertTrue(view["locked"][slot])

    def test_an_offensive_coordinator_cannot_choose_a_defensive_focus_and_the_reverse(self):
        day, rec = self.day_with(lambda r: r["pm"].startswith("package:"))
        with self.assertRaises(ValueError):
            DC.set_plan(self.save, day.isoformat(), rec["am"], "package:def_coverage", rec["eve"])
        self.role = "dc"
        with self.assertRaises(ValueError):
            DC.set_plan(self.save, day.isoformat(), rec["am"], "package:pass_deep", rec["eve"])
        DC.set_plan(self.save, day.isoformat(), rec["am"], "package:def_coverage", rec["eve"])

    def test_the_options_only_offer_the_focus_of_your_unit(self):
        off = {o["id"] for o in DC.options("oc")["field"]}
        dfn = {o["id"] for o in DC.options("dc")["field"]}
        self.assertIn("package:pass_deep", off)
        self.assertNotIn("package:def_coverage", off)
        self.assertIn("package:def_coverage", dfn)
        self.assertNotIn("package:pass_deep", dfn)
        for opts in (off, dfn):
            self.assertNotIn("rest", opts)
            self.assertNotIn("situation:special_teams", opts)
        self.assertIn("situation:no_huddle", off)
        self.assertNotIn("situation:no_huddle", dfn)
        self.assertEqual(DC.options("oc")["evening"], [])

    def test_a_defensive_coordinator_keeps_the_offense_practicing_what_the_head_coach_planned(self):
        self.role = "dc"
        day, rec = self.day_with(lambda r: r["pm"].startswith("package:"))
        DC.set_plan(self.save, day.isoformat(), rec["am"], "package:def_coverage", rec["eve"])
        DC._set_day(self.save, day)
        DC._advance_one(self.save, self.games, self.byes, force=True)
        st = self.save["day_training"]
        self.assertIn("package:def_coverage", st["pending"])
        self.assertIn(rec["pm"], st["pending_learn"])               # l'attaque travaille la séance du head coach, sans compter dans l'usure
        book = StubBook()
        PL.apply_day_activities(self.save, book, st["pending"] + st["pending_learn"])
        self.assertTrue(any(k[0] == "qb" for k in book.gains))
        self.assertTrue(any(k[0] == "lb" for k in book.gains))

    def test_the_head_coach_keeps_every_slot(self):
        self.role = "coach"
        day, rec = self.day_with(lambda r: r["am"] == "rest")
        DC.set_plan(self.save, day.isoformat(), "package:pass_deep", "package:def_coverage", "workout")
        self.assertEqual(self.save["day_plans"][day.isoformat()]["am"], "package:pass_deep")

    def test_no_role_no_plan(self):
        self.role = None
        with self.assertRaises(ValueError):
            DC.set_plan(self.save, (self.start + dt.timedelta(days=3)).isoformat(), "rest", "rest", "rest")
        self.assertFalse(DC.view(self.save, days=3)["can_plan"])


if __name__ == "__main__":
    unittest.main()
