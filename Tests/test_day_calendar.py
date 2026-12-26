"""Calendrier jour par jour : jours de match, bye, plans par date, Next et Skip to (Game/day_calendar.py)."""
import datetime as dt
import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from Game import day_calendar as DC, day_plan as DP, season_calendar as CAL  # noqa: E402

TEAM = "Patriots"
# 18 semaines, bye en semaine 6 ; une rencontre de la ligue par semaine suffit pour tirer les jours de match
TEAM_GAMES = [{"week": w, "opponent": "Chiefs", "at_home": w % 2 == 0, "game_id": w} for w in range(1, 19) if w != 6]
LEAGUE = {w: [(TEAM, "Chiefs"), ("A", "B"), ("C", "D"), ("E", "F")] for w in range(1, 19)}


def make_save(**extra):
    save = {"year": 2026, "team": TEAM, "team_index": 0, "mode": "gm_coach", "phase": "preseason", "week": 0, "preseason": {"step": 0, "camp_week": 0}}
    save.update(extra)
    return save


class Env(unittest.TestCase):
    def setUp(self):
        self.save = make_save()
        self.writes = []
        patches = [mock.patch.object(DC, "write_save", lambda s: self.writes.append(1)),
                   mock.patch.object(DC, "_avg_wear", lambda s: 30.0),
                   mock.patch.object(DC, "_team_schedule", lambda s: TEAM_GAMES),
                   mock.patch.object(DC, "_all_games_by_week", lambda s: LEAGUE),
                   mock.patch.object(DC, "regular_weeks", lambda s: 18)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def games(self):
        return DC.build_games(self.save)


class CalendarDays(Env):
    def test_every_regular_season_game_has_a_date_in_its_week_and_the_bye_has_none(self):
        games = self.games()
        regular = {g["week"]: d for d, g in games.items() if g["type"] == DC.GAME_REGULAR}
        self.assertEqual(sorted(regular), [w for w in range(1, 19) if w != 6])
        for wk, d in regular.items():
            thursday = DC.week_thursday(self.save, wk)
            self.assertIn((d - thursday).days, (0, 3, 4), (wk, d))          # jeudi, dimanche ou lundi
        self.assertEqual(DC.bye_weeks(self.save), [6])

    def test_three_preseason_games_precede_week_one(self):
        pre = sorted(d for d, g in self.games().items() if g["type"] == DC.GAME_PRESEASON)
        w1 = CAL.week1(2026, 0)
        self.assertEqual(pre, [w1 + dt.timedelta(days=o) for o in CAL.PRESEASON_OFFSETS])

    def test_day_kinds_follow_the_nfl_calendar(self):
        games = self.games()
        byes = DC.bye_weeks(self.save)
        game_day = next(d for d, g in games.items() if g["week"] == 2)
        self.assertEqual(DC.kind_of(self.save, game_day, games, byes), DP.KIND_GAME)
        if game_day.weekday() == 6:                                       # le mardi après un match du dimanche : congé
            self.assertEqual(DC.kind_of(self.save, game_day + dt.timedelta(days=2), games, byes), DP.KIND_OFF)
        self.assertEqual(DC.kind_of(self.save, DC.cutdown_day(self.save), games, byes), DP.KIND_CUTDOWN)
        bye_day = DC.week_thursday(self.save, 6) + dt.timedelta(days=1)
        self.assertEqual(DC.kind_of(self.save, bye_day, games, byes), DC.KIND_BYE)

    def test_the_start_shift_moves_the_whole_calendar(self):
        base = DC.week_thursday(self.save, 1)
        self.save["season_start_shift"] = -1
        self.assertEqual(DC.week_thursday(self.save, 1), base - dt.timedelta(weeks=1))

    def test_phases(self):
        w1 = CAL.week1(2026, 0)
        self.assertEqual(DC.phase_of(self.save, CAL.camp_open(2026)), DC.PHASE_CAMP)
        self.assertEqual(DC.phase_of(self.save, w1 - dt.timedelta(days=10)), DC.PHASE_PRESEASON)
        self.assertEqual(DC.phase_of(self.save, w1), DC.PHASE_SEASON)

    def test_the_current_day_comes_from_the_progress_of_the_game(self):
        self.assertEqual(DC.current_day(self.save), CAL.camp_open(2026))
        self.save["preseason"]["camp_week"] = 2
        self.assertEqual(DC.current_day(self.save), CAL.camp_start(2026, 0, 2))
        self.save.update(phase="season", week=0)
        self.assertEqual(DC.current_day(self.save), CAL.week1(2026, 0))
        self.save["week"] = 3
        self.assertEqual(DC.current_day(self.save), DC.week_thursday(self.save, 3) + dt.timedelta(days=4))


class Plans(Env):
    def test_without_a_choice_the_staff_recommendation_applies(self):
        games = self.games()
        day = DC.current_day(self.save)
        plan = DC.plan_for(self.save, day, games, DC.bye_weeks(self.save))
        self.assertEqual(plan["source"], "staff")
        self.assertTrue(plan["am"] and plan["pm"] and plan["eve"])
        DP.validate_day(DP.KIND_OPEN, plan["am"], plan["pm"], plan["eve"])

    def test_a_player_choice_is_stored_by_date_and_wins_over_the_staff(self):
        day = DC.current_day(self.save)
        out = DC.set_plan(self.save, day.isoformat(), "rest", "plays:slant,curl", "video:opponent")
        self.assertEqual((out["am"], out["eve"]), ("rest", "video:opponent"))
        plan = DC.plan_for(self.save, day, self.games(), [6])
        self.assertEqual((plan["source"], plan["am"], plan["pm"], plan["eve"]), ("player", "rest", "plays:slant,curl", "video:opponent"))
        self.assertIn(day.isoformat(), self.save["day_plans"])
        DC.clear_plan(self.save, day.isoformat())
        self.assertEqual(DC.plan_for(self.save, day, self.games(), [6])["source"], "staff")

    def test_invalid_choices_are_refused(self):
        day = DC.current_day(self.save).isoformat()
        for am, pm, eve in (("dance", "rest", "rest"), ("plays:a,b,c,d,e,f", "rest", "rest"), ("situation:nope", "rest", "rest"),
                            ("workout", "rest", "rest"), ("rest", "video:opponent", "rest"), ("rest", "rest", "situation:red_zone")):
            with self.assertRaises(ValueError, msg=(am, pm, eve)):
                DC.set_plan(self.save, day, am, pm, eve)
        with self.assertRaises(ValueError):
            DC.set_plan(self.save, "not a date", "rest", "rest", "rest")

    def test_no_workout_the_day_before_a_game_and_nfl_days_are_fixed(self):
        games = self.games()
        game_day = min(d for d, g in games.items() if g["type"] == DC.GAME_PRESEASON)
        with self.assertRaises(ValueError):
            DC.set_plan(self.save, (game_day - dt.timedelta(days=1)).isoformat(), "rest", "rest", "workout")
        with self.assertRaises(ValueError):
            DC.set_plan(self.save, game_day.isoformat(), "rest", "rest", "rest")                       # jour de match : fixe
        with self.assertRaises(ValueError):
            DC.set_plan(self.save, DC.cutdown_day(self.save).isoformat(), "rest", "rest", "rest")      # cutdown : fixe

    def test_a_day_already_played_cannot_be_planned(self):
        self.save["preseason"]["camp_week"] = 1
        with self.assertRaises(ValueError):
            DC.set_plan(self.save, CAL.camp_open(2026).isoformat(), "rest", "rest", "rest")

    def test_the_ai_coach_plans_for_you_in_gm_mode(self):
        self.save["mode"] = "gm"
        with self.assertRaises(ValueError):
            DC.set_plan(self.save, DC.current_day(self.save).isoformat(), "rest", "rest", "rest")

    def test_a_bye_week_recommends_recovery_when_tired(self):
        games, byes = self.games(), [6]
        day = DC.week_thursday(self.save, 6) + dt.timedelta(days=1)
        self.assertEqual(DC.recommended(self.save, day, games, byes, avg_wear=60.0)["eve"], "rest")
        self.assertEqual(DC.recommended(self.save, day, games, byes, avg_wear=20.0)["eve"], "workout")

    def test_the_staff_never_schedules_a_workout_before_a_game(self):
        games, byes = self.games(), [6]
        for d, g in games.items():
            eve = d - dt.timedelta(days=1)
            rec = DC.recommended(self.save, eve, games, byes, avg_wear=10.0)
            if rec:
                self.assertNotIn("workout", rec.values(), eve)


class Navigation(Env):
    def test_next_plays_the_day_logs_it_and_moves_to_the_next_day(self):
        day = DC.current_day(self.save)
        DC.set_plan(self.save, day.isoformat(), "rest", "package:pass_short", "video:opponent")
        out = DC.next_day(self.save)
        self.assertEqual(out["played"]["date"], day.isoformat())
        self.assertEqual(out["played"]["source"], "player")
        self.assertEqual(DC.current_day(self.save), day + dt.timedelta(days=1))
        self.assertEqual(self.save["day_log"][-1]["am"], "rest")
        self.assertNotIn(day.isoformat(), self.save["day_plans"])                    # le plan joué est consommé

    def test_skip_to_the_end_of_camp_uses_the_staff_for_every_day(self):
        self.save["preseason"].update(camp_week=CAL.camp_weeks(2026), step=1)                 # le camp de la ligue est joué
        self.save["calendar_day"] = {"year": 2026, "date": CAL.camp_open(2026).isoformat()}
        out = DC.skip_to(self.save, "end_camp")
        first_pre = CAL.week1(2026, 0) + dt.timedelta(days=CAL.PRESEASON_OFFSETS[0])
        self.assertEqual(DC.current_day(self.save), first_pre)
        self.assertEqual(out["days"], (first_pre - CAL.camp_open(2026)).days)
        self.assertTrue(all(e["source"] == "staff" for e in out["played"]))
        self.assertIsNone(out["stopped_at_game"])

    def test_the_calendar_and_the_camp_move_week_by_week_together(self):
        """Semaines du camp (écran de la pré-saison) et jours du calendrier : mêmes dates, et le calendrier n'avance pas plus vite que le camp."""
        for year in range(2025, 2036):
            for shift in (-2, 0, 2):
                self.save.update(year=year, season_start_shift=shift)
                self.save.pop("calendar_day", None)
                weeks = [w for w in CAL.plan(year, shift) if w["kind"] == "camp"]
                self.assertEqual(weeks[0]["start"], CAL.camp_open(year).isoformat())
                for i, w in enumerate(weeks):
                    self.save["preseason"] = {"step": 0, "camp_week": i}
                    day = dt.date.fromisoformat(w["start"])
                    self.assertEqual((DC.current_day(self.save), DC.camp_target(self.save, i)), (day, day + dt.timedelta(days=w["days"])))
                    self.assertEqual({DC.camp_week_of(self.save, day + dt.timedelta(days=d)) for d in range(w["days"])}, {i + 1})
                self.assertEqual(DC.camp_target(self.save, len(weeks) - 1), CAL.week1(year, shift) + dt.timedelta(days=CAL.PRESEASON_OFFSETS[0]))
        self.save.update(year=2026, season_start_shift=0, preseason={"step": 0, "camp_week": 0})
        out = DC.skip_to(self.save, "week1")
        self.assertEqual((out["stopped_at_game"], DC.current_day(self.save)), ("Training camp — week 1", CAL.camp_start(2026, 0, 1)))
        self.assertEqual(DC.view(self.save, days=7)["camp_stop"], "Training camp — week 1")
        with self.assertRaises(ValueError):
            DC.next_day(self.save)
        self.save["preseason"]["camp_week"] = 1                                          # la semaine est jouée : le calendrier repart
        self.assertIsNone(DC.camp_stop(self.save, DC.current_day(self.save)))
        self.assertEqual(DC.next_day(self.save)["played"]["date"], CAL.camp_start(2026, 0, 1).isoformat())

    def test_skip_to_stops_before_a_game_that_has_not_been_played(self):
        self.save["preseason"].update(camp_week=CAL.camp_weeks(2026), step=1)
        out = DC.skip_to(self.save, "week1")
        first_pre = CAL.week1(2026, 0) + dt.timedelta(days=CAL.PRESEASON_OFFSETS[0])
        self.assertEqual(DC.current_day(self.save), first_pre)
        self.assertEqual(out["stopped_at_game"], "Preseason game 1")
        with self.assertRaises(ValueError):
            DC.next_day(self.save)                                                       # même Next : le match se joue d'abord

    def test_next_passes_a_game_day_once_the_game_is_played(self):
        self.save.update(phase="season", week=1)
        day = next(d for d, g in DC.build_games(self.save).items() if g["week"] == 2)
        self.save["calendar_day"] = {"year": 2026, "date": day.isoformat()}
        with self.assertRaises(ValueError):
            DC.next_day(self.save)                                                       # le match de la semaine 2 n'est pas joué
        self.save["week"] = 2
        out = DC.next_day(self.save)
        self.assertEqual(out["played"]["kind"], DP.KIND_GAME)
        self.assertEqual(DC.current_day(self.save), day + dt.timedelta(days=1))

    def test_skip_to_next_game_stops_on_the_eve_and_runs_through_the_bye_week(self):
        self.save.update(phase="season", week=5)
        self.save["calendar_day"] = {"year": 2026, "date": (DC.week_thursday(self.save, 5) + dt.timedelta(days=5)).isoformat()}
        out = DC.skip_to(self.save, "next_game")
        nxt = next(d for d, g in DC.build_games(self.save).items() if g["week"] == 7)
        self.assertEqual(DC.current_day(self.save), nxt)
        kinds = {e["kind"] for e in out["played"]}
        self.assertIn(DC.KIND_BYE, kinds)

    def test_skip_refuses_a_date_in_the_past_or_outside_the_calendar(self):
        with self.assertRaises(ValueError):
            DC.skip_to(self.save, CAL.camp_open(2026).isoformat())
        with self.assertRaises(ValueError):
            DC.skip_to(self.save, "2030-01-01")
        with self.assertRaises(ValueError):
            DC.skip_to(self.save, "garbage")

    def test_the_view_lists_the_next_days_with_their_nature(self):
        v = DC.view(self.save, days=7)
        self.assertEqual(v["date"], CAL.camp_open(2026).isoformat())
        self.assertEqual(len(v["days"]), 7)
        self.assertEqual(v["days"][0]["status"], "today")
        self.assertEqual(v["bye_weeks"], [6])
        self.assertTrue(v["applies_effects"])
        self.assertTrue(all(d["am"] and d["pm"] for d in v["days"] if d["kind"] in (DP.KIND_OPEN, DC.KIND_BYE)))


class UiOptions(Env):
    def test_the_view_lists_every_choice_the_ui_can_offer(self):
        v = DC.view(self.save, days=3)
        self.assertTrue(v["available"])
        field = {o["id"] for o in v["options"]["field"]}
        evening = {o["id"] for o in v["options"]["evening"]}
        self.assertIn("rest", field)
        self.assertTrue({"situation:" + k for k in DP.SITUATIONS} <= field)
        self.assertTrue(any(i.startswith("package:") for i in field))
        self.assertTrue({"workout", "video:opponent", "rest"} <= evening)
        self.assertFalse(any(i.startswith("package:") for i in evening))

    def test_every_offered_choice_is_accepted_by_the_validator(self):
        v = DC.view(self.save, days=1)
        for o in v["options"]["field"]:
            DP.validate_day(DP.KIND_OPEN, o["id"], "rest", "rest", days_to_game=5)
        for o in v["options"]["evening"]:
            DP.validate_day(DP.KIND_OPEN, "rest", "rest", o["id"], days_to_game=5)

    def test_every_option_has_a_readable_label_without_underscores(self):
        v = DC.view(self.save, days=1)
        for o in v["options"]["field"] + v["options"]["evening"]:
            self.assertTrue(o["label"])
            self.assertNotIn("_", o["label"])


class StaffSessions(unittest.TestCase):
    """Les séances de jeux du staff portent sur l'attaque que l'équipe joue, pas sur des familles génériques."""
    BASE = ["slant", "curl", "post", "dig", "inside_left", "outside_left", "mesh", "flat", "corner", "power"]

    def session(self, act, plays=None):
        with mock.patch.object(DC, "_week_plays", lambda save: list(self.BASE if plays is None else plays)):
            return DC._real_session({}, act)

    def test_a_play_session_works_five_plays_of_the_real_offense(self):
        self.assertEqual(self.session("package:run_inside"), "plays:" + ",".join(self.BASE[:5]))

    def test_the_week_goes_through_the_whole_offense(self):
        seen = set()
        for family in ("run_inside", "pass_intermediate", "run_outside", "pass_short"):
            seen |= set(self.session("package:" + family)[len("plays:"):].split(","))
        self.assertEqual(seen, set(self.BASE))

    def test_other_sessions_and_a_missing_offense_change_nothing(self):
        for act in ("rest", "workout", "situation:red_zone", "package:def_coverage"):
            self.assertEqual(self.session(act), act)
        self.assertEqual(self.session("package:run_inside", []), "package:run_inside")


if __name__ == "__main__":
    unittest.main()


class DaysAndFallback(unittest.TestCase):
    def test_days_are_clamped(self):
        self.assertEqual(DC.clamp_days("abc"), 14)
        self.assertEqual(DC.clamp_days(None), 14)
        self.assertEqual(DC.clamp_days("1000000000"), 60)
        self.assertEqual(DC.clamp_days(-4), 1)
        self.assertEqual(DC.clamp_days("21"), 21)

    def test_a_preseason_save_without_a_day_does_not_skip_the_game_to_play(self):
        import datetime as dt
        from Game import season_calendar as CAL
        for step, expected in ((1, 0), (2, 0), (3, 1)):             # step = étapes jouées : 1 = camps finis (le match 1 reste à jouer), k + 1 = le match k est joué
            save = {"year": 2030, "phase": "preseason", "preseason": {"step": step}, "team": "Patriots"}
            day = DC.current_day(save)
            w1 = CAL.week1(2030, DC._shift(save))
            game = w1 + dt.timedelta(days=CAL.PRESEASON_OFFSETS[expected])
            self.assertEqual(day, game if step == 1 else game + dt.timedelta(days=1), step)
