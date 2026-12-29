"""Étape 2 du jour par jour : les demi-journées remplacent l'entraînement hebdomadaire de VOTRE équipe (pas de double comptage), les équipes IA gardent le pas hebdomadaire."""
import datetime as dt
import os
import sys
import unittest
from collections import defaultdict
from unittest import mock

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import situations as SIT  # noqa: E402
from Game import day_calendar as DC, day_plan as DP, playbook_learning as PL, season_calendar as CAL  # noqa: E402

TEAM = "Patriots"
TEAM_GAMES = [{"week": w, "opponent": "Chiefs", "at_home": w % 2 == 0, "game_id": w} for w in range(1, 19) if w != 6]
LEAGUE = {w: [(TEAM, "Chiefs"), ("A", "B"), ("C", "D"), ("E", "F")] for w in range(1, 19)}


class StubBook:
    """Playbook minimal : 2 joueurs de votre équipe (un attaquant, un défenseur) et 1 joueur d'une autre équipe ; enregistre chaque apprentissage."""
    def __init__(self):
        self._team = {"qb": TEAM, "lb": TEAM, "other": "Chiefs"}
        self._offense = {"qb", "other"}
        self._pos = {"qb": "QB", "lb": "LB", "other": "QB"}
        self.players = pd.DataFrame(index=["qb", "lb", "other"])
        self.gains = defaultdict(float)
        self.saved = False
        self.worked = {}

    def forget(self):
        pass

    def factor(self, pid):
        return 1.0

    def skill_mult(self, team, pid, coordinator_teaching):
        return PL._skill_mult(team, self._pos.get(pid, ""), coordinator_teaching)

    def learn(self, pid, key, rate, skill_mult=1.0):
        self.gains[(pid, key)] += rate * skill_mult

    def save(self):
        self.saved = True


def make_save(**extra):
    save = {"year": 2026, "team": TEAM, "team_index": 0, "mode": "gm_coach", "phase": "season", "week": 1}
    save.update(extra)
    return save


class Env(unittest.TestCase):
    def setUp(self):
        self.save = make_save()
        patches = [mock.patch.object(DC, "write_save", lambda s: None), mock.patch.object(DC, "_avg_wear", lambda s: 30.0),
                   mock.patch.object(DC, "_team_schedule", lambda s: TEAM_GAMES), mock.patch.object(DC, "_all_games_by_week", lambda s: LEAGUE),
                   mock.patch.object(DC, "regular_weeks", lambda s: 18),
                   mock.patch.object(PL, "_teaching", lambda t: 1.0), mock.patch.object(PL, "_teaching_def", lambda t: 1.0),
                   mock.patch.object(PL, "scheme_complexity", lambda t: 1.0), mock.patch.object(PL, "_skill_mult", lambda *a: 1.0)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)


class Application(Env):
    def test_a_play_session_trains_your_offense_only(self):
        book = StubBook()
        PL.apply_day_activities(self.save, book, ["plays:slant,curl"])
        self.assertGreater(book.gains[("qb", "slant")], 0)
        self.assertEqual(book.gains[("qb", "slant")], book.gains[("qb", "curl")])
        self.assertNotIn(("lb", "slant"), book.gains)                    # un défenseur n'apprend pas un jeu offensif
        self.assertNotIn(("other", "slant"), book.gains)                 # les autres équipes gardent le pas hebdomadaire

    def test_fewer_plays_means_faster_learning_for_each(self):
        one, five = StubBook(), StubBook()
        PL.apply_day_activities(self.save, one, ["plays:slant"])
        PL.apply_day_activities(self.save, five, ["plays:slant,curl,drive,mesh,flood"])
        self.assertGreater(one.gains[("qb", "slant")], five.gains[("qb", "slant")])

    def test_a_situation_session_trains_every_unit_of_your_team(self):
        book = StubBook()
        PL.apply_day_activities(self.save, book, ["situation:red_zone"])
        key = SIT.key("red_zone")
        self.assertGreater(book.gains[("qb", key)], 0)
        self.assertGreater(book.gains[("lb", key)], 0)
        self.assertNotIn(("other", key), book.gains)

    def test_rest_workout_and_video_do_not_train_the_playbook(self):
        book = StubBook()
        PL.apply_day_activities(self.save, book, ["rest", "workout", "video:opponent"])
        self.assertFalse(book.gains)

    def test_the_teaching_of_the_coordinator_and_the_scheme_complexity_scale_the_gain(self):
        base = StubBook()
        PL.apply_day_activities(self.save, base, ["plays:slant"])
        with mock.patch.object(PL, "_teaching", lambda t: 1.2), mock.patch.object(PL, "scheme_complexity", lambda t: 1.5):
            scaled = StubBook()
            PL.apply_day_activities(self.save, scaled, ["plays:slant"])
        self.assertAlmostEqual(scaled.gains[("qb", "slant")] / base.gains[("qb", "slant")], 1.2 / 1.5)


class DayDriven(Env):
    def test_next_applies_the_day_right_away_and_keeps_it_for_the_personal_training(self):
        self.save.update(phase="preseason", week=0, preseason={"step": 0, "camp_week": 0})
        seen = []
        with mock.patch.object(PL, "flush_day_training", lambda s, acts, learn_only=(): (seen.extend(acts), s["day_training"].update(pending=[], acts_week=list(s["day_training"].get("acts_week") or []) + list(acts)))):
            DC.set_plan(self.save, DC.current_day(self.save).isoformat(), "rest", "plays:slant,curl", "workout")
            DC.next_day(self.save)
        self.assertEqual(seen, ["rest", "plays:slant,curl", "workout"])
        self.assertEqual(self.save["day_training"]["acts_week"], ["rest", "plays:slant,curl", "workout"])
        self.assertEqual(self.save["day_training"]["pending"], [])
        self.assertTrue(DC.driving(self.save))

    def test_the_simulated_week_catches_up_the_unplayed_days_with_the_staff_plan(self):
        until = DC.week_target(self.save, 2)
        n = DC.settle(self.save, until, DC.week_start(self.save, 2))
        self.assertGreaterEqual(n, 5)                                    # lundi après le match de la semaine 1 jusqu'au match de la semaine 2
        game2 = next(d for d, g in DC.build_games(self.save).items() if g["week"] == 2)
        self.assertEqual(DC.current_day(self.save), game2 + dt.timedelta(days=1))
        self.assertTrue(DC.driving(self.save))
        acts = self.save["day_training"]["pending"]
        self.assertTrue(acts and all(DP.parse(a) for a in acts))
        self.assertIn("workout", acts)

    def test_days_already_played_by_the_user_are_not_trained_twice(self):
        until = DC.week_target(self.save, 2)
        first = DC.week_start(self.save, 2)
        DC.settle(self.save, first + dt.timedelta(days=2), first)        # le joueur a déjà passé deux jours avec Next
        done = len(self.save["day_training"]["pending"])
        self.save["day_training"]["pending"] = []
        n = DC.settle(self.save, until, first)
        self.assertEqual(n + 2, (until - first).days)
        self.assertEqual(len(self.save["day_training"]["pending"]) + done, 3 * ((until - first).days - self.count_nfl_days(first, until)))

    def count_nfl_days(self, first, until):
        games, byes = DC.build_games(self.save), DC.bye_weeks(self.save)
        return sum(1 for i in range((until - first).days) if DC.kind_of(self.save, first + dt.timedelta(days=i), games, byes) in (DP.KIND_GAME, DP.KIND_OFF, DP.KIND_CUTDOWN))

    def test_no_calendar_no_change(self):
        with mock.patch.object(DC, "regular_weeks", lambda s: 0):
            self.assertEqual(DC.settle(self.save, dt.date(2026, 9, 20)), 0)
        self.assertFalse(DC.driving(self.save))

    def test_playoff_weeks_keep_the_weekly_step(self):
        self.assertIsNone(DC.week_target(self.save, 19))

    def test_closing_the_cycle_gives_the_weekly_step_back(self):
        DC.settle(self.save, DC.week_target(self.save, 2), DC.week_start(self.save, 2))
        DC.close_cycle(self.save)
        self.assertFalse(DC.driving(self.save))
        self.assertEqual(self.save["day_training"]["pending"], [])


class EveningAndPracticeShares(Env):
    """Étape 3 : le soir (vidéo, fitness, repos) et les séances ST / no huddle / situation règlent les parts de temps de votre équipe."""
    def test_a_standard_week_gives_the_default_shares(self):
        from Game import training
        DC.settle(self.save, DC.week_target(self.save, 2), DC.week_start(self.save, 2))
        self.assertTrue(DC.driving(self.save))
        shares = DC.week_shares(self.save)
        self.assertEqual((training.st_share(self.save), training.nh_share(self.save), training.sit_share(self.save)),
                         (training.DEFAULT_ST, training.DEFAULT_NH, training.DEFAULT_SIT))
        self.assertEqual(shares, {"st": 10.0, "nh": 10.0, "sit": 10.0})

    def test_more_special_teams_sessions_raise_your_share_up_to_the_cap_and_none_means_zero(self):
        from Game import training
        st = self.save.setdefault("day_training", {})
        st.update(driving=True, acts_week=["situation:special_teams"] * 3, pending=[])
        self.assertEqual(training.st_share(self.save), 20)                    # plafonné à 20 %
        self.assertEqual(training.nh_share(self.save), 0)                     # pas de séance no huddle : plus de temps pris
        st["acts_week"] = ["situation:special_teams", "situation:red_zone", "situation:third_down", "situation:no_huddle"]
        self.assertEqual((training.st_share(self.save), training.nh_share(self.save), training.sit_share(self.save)), (10, 10, 10))

    def test_the_other_teams_keep_the_default_share_and_the_defense_keeps_its_playbook_time(self):
        from Game import training
        self.save.setdefault("day_training", {}).update(driving=True, acts_week=[], pending=[])
        self.assertEqual(training.st_share(self.save, "Chiefs"), training.ai_st_share("Chiefs"))        # l'IA garde son propre réglage (staff de la ligue), pas celui de vos jours
        self.assertEqual(training.time_factor(self.save), 1.0)                # le réglage, pas le calendrier : la défense n'est pas pilotée par les jours

    def test_the_shares_survive_the_close_of_the_cycle_for_the_readiness_step_and_then_expire(self):
        from Game import training
        st = self.save.setdefault("day_training", {})
        st.update(driving=True, acts_week=["situation:no_huddle", "situation:no_huddle"], pending=[])
        DC.close_cycle(self.save)                                              # week_development ferme le cycle avant st_week / sit_week
        self.assertFalse(DC.driving(self.save))
        self.assertEqual(training.nh_share(self.save), 20)
        self.assertEqual(training.st_share(self.save), 0)
        games, byes = DC.build_games(self.save), DC.bye_weeks(self.save)
        DC._advance_one(self.save, games, byes, force=True)                      # un nouveau cycle commence
        self.assertIsNone(self.save["day_training"]["closed_shares"])

    def test_without_a_calendar_the_settings_rule(self):
        from Game import training
        self.save["st_practice"], self.save["nh_practice"], self.save["sit_practice"] = 20, 0, 10
        self.assertEqual((training.st_share(self.save), training.nh_share(self.save), training.sit_share(self.save)), (20, 0, 10))

    def test_video_on_the_opponent_is_counted_for_the_next_game_and_resets_for_a_new_opponent(self):
        day = DC.week_start(self.save, 2)
        games = DC.build_games(self.save)
        DC.settle(self.save, day)                                              # la saison commence ici : le jour courant est celui du début de semaine
        DC.set_plan(self.save, DC.current_day(self.save).isoformat(), "rest", "rest", "video:opponent")
        DC.next_day(self.save, games)
        self.assertEqual(self.save["film"]["opponent"], "Chiefs")
        self.assertGreaterEqual(self.save["film"]["sessions"], 1)
        n = self.save["film"]["sessions"]
        self.save["film"]["opponent"] = "Bills"                                # l'adversaire a changé : on repart de zéro
        DC.set_plan(self.save, DC.current_day(self.save).isoformat(), "rest", "rest", "video:opponent")
        DC.next_day(self.save, games)
        self.assertEqual((self.save["film"]["opponent"], self.save["film"]["sessions"]), ("Chiefs", 1), n)
        self.assertEqual(DC.view(self.save, games)["film"]["opponent"], "Chiefs")

    def test_a_video_on_a_situation_is_not_counted_as_film(self):
        DC.settle(self.save, DC.week_start(self.save, 2) + dt.timedelta(days=1), DC.week_start(self.save, 2))
        DC.set_plan(self.save, DC.current_day(self.save).isoformat(), "rest", "rest", "video:red_zone")
        before = (self.save.get("film") or {}).get("sessions", 0)
        DC.next_day(self.save)
        self.assertEqual((self.save.get("film") or {}).get("sessions", 0), before)

    def test_a_plan_saved_before_the_evening_slot_keeps_working(self):
        day = DC.week_start(self.save, 2)
        DC.settle(self.save, day + dt.timedelta(days=1), day)
        today = DC.current_day(self.save)
        self.save["day_plans"] = {today.isoformat(): {"am": "rest", "pm": "package:pass_short"}}           # un save de l'étape 2 : deux créneaux
        plan = DC.plan_for(self.save, today, DC.build_games(self.save), DC.bye_weeks(self.save))
        self.assertEqual((plan["source"], plan["am"], plan["pm"]), ("player", "rest", "package:pass_short"))
        self.assertEqual(plan["eve"], plan["recommended"]["eve"])               # le soir revient au staff

    def test_the_evening_workout_feeds_the_personal_training_and_the_video_does_not(self):
        self.assertEqual(DP.personal_share(["workout", "video:opponent", "rest"]), 0.5)
        self.assertEqual(DP.personal_share(["workout", "workout"]), 1.0)


class WearFromTheCalendar(Env):
    """Étape 4 : l'usure et le risque d'entraînement de votre équipe viennent de l'écart entre vos créneaux et le plan du staff sur les mêmes jours."""
    def test_the_staff_plan_is_neutral_for_any_period_length_and_the_player_plan_moves_it(self):
        neutral = DC.week_wear(self.save, 2)
        self.assertAlmostEqual(neutral["load"], 0.0)
        self.assertAlmostEqual(neutral["rests"], 0.0)
        self.assertAlmostEqual(neutral["intensity"], 1.0)
        save = make_save_for_wear()
        start = DC.week_start(save, 2)
        DC.settle(save, start + dt.timedelta(days=1), start)
        end = DC.week_target(save, 2)
        day = DC.current_day(save)
        while day < end:
            try:
                DC.set_plan(save, day.isoformat(), "rest", "rest", "rest")
            except ValueError:
                pass
            day += dt.timedelta(days=1)
        easy = DC.week_wear(save, 2)
        self.assertLess(easy["load"], 0.0)
        self.assertGreater(easy["rests"], 0)
        self.assertLess(easy["intensity"], 1.0)

    def test_no_calendar_no_wear_change(self):
        with mock.patch.object(DC, "regular_weeks", lambda s: 0):
            self.assertIsNone(DC.week_wear(self.save, 2))
        self.assertIsNone(DC.week_wear(self.save, 19))                         # playoffs : le pas hebdomadaire

    def test_only_your_staff_profile_carries_the_day_wear(self):
        staff = DC.staff_with_wear(self.save, {"Chiefs": {"recovery": 1.1}}, {"load": 0.2, "rests": 1, "intensity": 1.2})
        self.assertNotIn("day_wear", staff["Chiefs"])
        self.assertEqual(staff[TEAM]["day_wear"], {"load": 0.2, "rests": 1})
        self.assertAlmostEqual(staff[TEAM]["training_intensity"], 1.2)
        self.assertIsNone(DC.staff_with_wear(self.save, None, None))


def make_save_for_wear():
    return {"year": 2026, "team": TEAM, "team_index": 0, "mode": "gm_coach", "phase": "season", "week": 0}


class WeeklyStepIsSkipped(Env):
    """Pas de double comptage : tant que le calendrier pilote, `_train` et `_train_situations` sautent votre équipe, jamais les autres."""
    def run_week(self, save, until=None):
        calls = {}
        book = StubBook()
        players = pd.DataFrame({"player_id": ["qb", "other"], "team": [TEAM, "Chiefs"]})
        with mock.patch.object(PL, "offense_players", lambda: players), mock.patch.object(PL, "defense_players", lambda: players.iloc[:0]), \
                mock.patch.object(PL, "Book", lambda frame: book), mock.patch.object(PL, "_change_of_staff", lambda b: None), \
                mock.patch.object(PL, "load_base", lambda: {}), mock.patch.object(PL, "_called", lambda y, g: ({}, {})), \
                mock.patch.object(PL, "_train", lambda *a, **k: calls.setdefault("train", k.get("skip_team"))), mock.patch.object(PL, "_train_defense", lambda *a, **k: None), \
                mock.patch.object(PL, "_learn_snaps", lambda *a, **k: None), mock.patch.object(PL, "_train_special_teams", lambda *a, **k: None), \
                mock.patch.object(PL, "_train_situations", lambda *a, **k: calls.setdefault("sit", k.get("skip_team"))), \
                mock.patch.object(PL, "_train_motions", lambda *a, **k: None), mock.patch.object(PL, "_train_nohuddle", lambda *a, **k: None):
            PL.week_update(save, 2, [])
        return calls, book

    def test_your_team_is_trained_by_the_calendar_and_the_others_by_the_week(self):
        calls, book = self.run_week(self.save)
        self.assertEqual(calls["train"], TEAM)
        self.assertEqual(calls["sit"], TEAM)
        self.assertTrue(any(k[0] == "qb" for k in book.gains))           # votre équipe a bien appris par les jours
        self.assertFalse(any(k[0] == "other" for k in book.gains))
        self.assertEqual(self.save["day_training"]["pending"], [])
        self.assertTrue(self.save["day_training"]["acts_week"])

    def test_without_a_calendar_the_weekly_step_trains_your_team_as_before(self):
        with mock.patch.object(DC, "regular_weeks", lambda s: 0):
            calls, book = self.run_week(self.save)
        self.assertIsNone(calls["train"])
        self.assertIsNone(calls["sit"])

    def test_a_week_fully_played_with_next_is_not_trained_again_by_the_weekly_step(self):
        DC.settle(self.save, DC.week_target(self.save, 2), DC.week_start(self.save, 2))
        DC.flush(self.save)
        # même si tous les jours sont déjà passés, le calendrier a piloté : le pas hebdomadaire saute toujours votre équipe
        self.save["day_training"]["driving"] = True
        calls, _book = self.run_week(self.save)
        self.assertEqual(calls["train"], TEAM)


class StaffWeekMatchesTheWeeklyStep(Env):
    def test_a_standard_week_of_staff_plans_trains_about_as_much_in_total_as_the_weekly_step(self):
        """La semaine type du staff (4 séances de jeux, réparties par famille) apprend, au total, de l'ordre du pas hebdomadaire : 6 jeux à WEEK_RATE (dilution 1)."""
        DC.settle(self.save, DC.week_target(self.save, 3), DC.week_start(self.save, 3))
        book = StubBook()
        PL.apply_day_activities(self.save, book, self.save["day_training"]["pending"])
        total = sum(v for (pid, key), v in book.gains.items() if pid == "qb" and not key.startswith("sit:"))
        weekly = 6 * PL.WEEK_RATE
        self.assertGreater(total, weekly * 0.5)
        self.assertLess(total, weekly * 2.0)


if __name__ == "__main__":
    unittest.main()
