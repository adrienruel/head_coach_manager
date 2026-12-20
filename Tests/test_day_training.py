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

    def factor(self, pid):
        return 1.0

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
        with mock.patch.object(PL, "flush_day_training", lambda s, acts: (seen.extend(acts), s["day_training"].update(pending=[], acts_week=list(s["day_training"].get("acts_week") or []) + list(acts)))):
            DC.set_plan(self.save, DC.current_day(self.save).isoformat(), "workout", "plays:slant,curl")
            DC.next_day(self.save)
        self.assertEqual(seen, ["workout", "plays:slant,curl"])
        self.assertEqual(self.save["day_training"]["acts_week"], ["workout", "plays:slant,curl"])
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
        self.assertEqual(len(self.save["day_training"]["pending"]) + done, 2 * ((until - first).days - self.count_nfl_days(first, until)))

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
