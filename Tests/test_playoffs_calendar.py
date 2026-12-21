"""Playoffs dans le calendrier jour par jour : le parcours de votre équipe (repos du premier tour, rondes, élimination), les dates, et la mise à jour de chaque ronde (blessures, usure, moral) sans
semaines de progression en plus."""
import datetime as dt
import os
import sys
import tempfile
import unittest
from unittest import mock

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from Game import day_calendar as DC, day_plan as DP, playbook_learning as PL  # noqa: E402
from Tests.test_day_training import Env, StubBook, TEAM, make_save  # noqa: E402

YEAR = 2026
RESULT_FILES = {"wildcard": "wildcard_round_results", "divisional": "divisional_round_results", "conference": "conference_round_results", "super_bowl": "super_bowl_result"}


def write_results(key, rows):
    pd.DataFrame(rows, columns=["Home", "Away", "Home_Score", "Away_Score"]).to_csv(f"Games/{YEAR}/{RESULT_FILES[key]}.csv", index=False)


class PlayoffFiles(Env):
    """Un dossier Games/<année> temporaire : classement des playoffs et résultats ronde par ronde ; `next_playoff_round` lit ces fichiers."""
    def setUp(self):
        super().setUp()
        self.tmp = tempfile.TemporaryDirectory()
        self.old = os.getcwd()
        os.chdir(self.tmp.name)
        os.makedirs(f"Games/{YEAR}")
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(os.chdir, self.old)
        self.save["regular_done"] = True
        self.seeded([TEAM, "Chiefs", "Bills", "Ravens", "Texans", "Colts", "Jets"])
        self.upcoming = None
        import Games.play_season as ps
        p = mock.patch.object(ps, "next_playoff_round", lambda year: self.upcoming)
        p.start()
        self.addCleanup(p.stop)

    def seeded(self, teams):
        pd.DataFrame({"Team": teams, "Seed": range(1, len(teams) + 1)}).to_csv(f"Games/{YEAR}/playoffs_seeding.csv", index=False)


class Run(PlayoffFiles):
    def test_the_top_seed_has_a_bye_in_the_first_round_then_plays_the_divisional_round(self):
        write_results("wildcard", [("Bills", "Jets", 20, 17)])
        self.upcoming = ("divisional", "Divisional", [(TEAM, "Bills", "DR_1")])
        run = DC.playoff_run(self.save)
        self.assertEqual([(r["key"], r["bye"], r["played"]) for r in run], [("wildcard", True, True), ("divisional", False, False)])
        self.assertEqual(run[1]["opponent"], "Bills")
        self.assertTrue(run[1]["at_home"])

    def test_a_wild_card_team_plays_the_first_round_and_is_out_after_a_loss(self):
        self.save["team"] = "Bills"
        write_results("wildcard", [("Chiefs", "Bills", 24, 10)])
        self.upcoming = ("divisional", "Divisional", [(TEAM, "Chiefs", "DR_1")])
        run = DC.playoff_run(self.save)
        self.assertEqual(len(run), 1)
        self.assertEqual((run[0]["played"], run[0]["won"], run[0]["opponent"]), (True, False, "Chiefs"))

    def test_a_win_keeps_the_run_going_until_the_next_round_is_known(self):
        self.save["team"] = "Bills"
        write_results("wildcard", [("Bills", "Jets", 20, 17)])
        self.upcoming = ("divisional", "Divisional", [(TEAM, "Bills", "DR_1")])
        run = DC.playoff_run(self.save)
        self.assertEqual([r["key"] for r in run], ["wildcard", "divisional"])
        self.assertTrue(run[0]["won"])
        self.assertFalse(run[1]["at_home"])

    def test_a_team_that_missed_the_playoffs_or_a_regular_season_in_progress_has_no_run(self):
        self.save["team"] = "Giants"
        self.assertEqual(DC.playoff_run(self.save), [])
        self.save["team"] = TEAM
        self.save["regular_done"] = False
        self.assertEqual(DC.playoff_run(self.save), [])

    def test_the_champion_run_ends_with_the_super_bowl(self):
        write_results("wildcard", [("Bills", "Jets", 20, 17)])
        write_results("divisional", [(TEAM, "Bills", 30, 10)])
        write_results("conference", [(TEAM, "Ravens", 27, 24)])
        write_results("super_bowl", [(TEAM, "Texans", 31, 17)])
        run = DC.playoff_run(self.save)
        self.assertEqual([r["key"] for r in run], ["wildcard", "divisional", "conference", "super_bowl"])
        self.assertTrue(run[-1]["won"])


class Dates(PlayoffFiles):
    def setUp(self):
        super().setUp()
        write_results("wildcard", [("Bills", "Jets", 20, 17)])
        self.upcoming = ("divisional", "Divisional", [(TEAM, "Bills", "DR_1")])

    def test_the_playoff_game_is_on_the_sunday_after_the_bye_week(self):
        games = DC.build_games(self.save)
        playoff = {d: g for d, g in games.items() if g["type"] == DC.GAME_PLAYOFF}
        self.assertEqual(len(playoff), 1)
        day, g = next(iter(playoff.items()))
        self.assertEqual(day.weekday(), 6)                           # dimanche
        self.assertEqual(g["week"], 18 + DC.PLAYOFF_OFFSETS["divisional"])
        self.assertFalse(g["played"])
        self.assertEqual(g["opponent"], "Bills")

    def test_the_first_round_bye_is_a_bye_week_and_the_calendar_reaches_the_game(self):
        self.assertIn(18 + DC.PLAYOFF_OFFSETS["wildcard"], DC.bye_weeks(self.save))
        games = DC.build_games(self.save)
        self.assertGreaterEqual(DC.bounds(self.save)[1], max(games) + dt.timedelta(days=1))

    def test_the_regular_season_calendar_is_unchanged_without_playoffs(self):
        self.save["regular_done"] = False
        self.assertEqual(DC.bounds(self.save)[1], DC.week_thursday(self.save, 18) + dt.timedelta(days=5))
        self.assertTrue(all(g["type"] != DC.GAME_PLAYOFF for g in DC.build_games(self.save).values()))

    def test_week_targets_exist_for_your_rounds_only(self):
        bye = 18 + DC.PLAYOFF_OFFSETS["wildcard"]
        self.assertEqual(DC.week_target(self.save, bye), DC.week_thursday(self.save, bye) + dt.timedelta(days=4))
        div = 18 + DC.PLAYOFF_OFFSETS["divisional"]
        self.assertEqual(DC.week_target(self.save, div), DC.week_thursday(self.save, div) + dt.timedelta(days=4))
        self.assertIsNone(DC.week_target(self.save, 18 + DC.PLAYOFF_OFFSETS["conference"]))      # pas encore connue
        self.assertEqual(DC.week_target(self.save, 18), DC.week_target(self.save, 18))
        start = DC.week_start(self.save, div)
        self.assertGreater(start, DC.week_thursday(self.save, 18))

    def test_next_game_leads_to_the_playoff_game_and_the_bye_week_is_all_recovery_free_days(self):
        DC._set_day(self.save, DC.week_target(self.save, 18))
        games, byes = DC.build_games(self.save), DC.bye_weeks(self.save)
        with mock.patch.object(PL, "flush_day_training", lambda s, acts, learn_only=(): s["day_training"].update(pending=[])):
            out = DC.skip_to(self.save, "next_game", games, byes)
        self.assertEqual(out["stopped_at_game"], None)
        self.assertEqual(DC.current_day(self.save, games), min(d for d, g in games.items() if g["type"] == DC.GAME_PLAYOFF))
        self.assertTrue(all(e["source"] in ("staff", "nfl") for e in self.save["day_log"]))

    def test_the_season_is_over_for_a_team_that_lost(self):
        self.save["team"] = "Bills"
        write_results("divisional", [(TEAM, "Bills", 30, 10)])
        self.upcoming = ("conference", "Conference Finals", [])
        run = DC.playoff_run(self.save)
        self.assertEqual(run[-1]["won"], False)
        games = DC.build_games(self.save)
        last = max(d for d, g in games.items() if g["type"] == DC.GAME_PLAYOFF)
        self.assertEqual(DC.bounds(self.save)[1], DC.week_thursday(self.save, run[-1]["week"]) + dt.timedelta(days=5))
        self.assertGreaterEqual(DC.bounds(self.save)[1], last)


class RoundUpdate(unittest.TestCase):
    """sim_playoffs : avant chaque ronde les blessés sortent de la liste, après chaque ronde blessures, usure et moral sont mis à jour comme pour une semaine, sans progression de plus."""
    def test_every_round_updates_the_league_once_with_playoff_weeks(self):
        import Games.play_season as ps
        from Game import season as S
        order, tmp = [], tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        old = os.getcwd()
        os.chdir(tmp.name)
        self.addCleanup(os.chdir, old)
        os.makedirs(f"Games/{YEAR}")
        state = {"i": 0}
        rounds = [("wildcard", "Wild card", [("A", "B", "WC_1")]), ("divisional", "Divisional", [("A", "C", "DR_1")]),
                  ("conference", "Conference Finals", [("A", "D", "CCG_AFC")]), ("super_bowl", "Super Bowl", [("A", "E", "SB")])]

        def next_round(year):
            return rounds[state["i"]] if state["i"] < len(rounds) else None

        def play(key):
            def run(year):
                order.append(("play", key))
                write_results(key, [("A", "B", 21, 14)])
                state["i"] += 1
            return run
        sched = pd.DataFrame({"Week": [18], "Home": ["A"], "Away": ["B"], "GameId": [1]})
        save = {"year": YEAR, "team": "A", "regular_done": True, "phase": "season", "week": 18}
        with mock.patch.object(ps, "next_playoff_round", next_round), mock.patch.object(ps, "play_wildcard_round", play("wildcard")), \
                mock.patch.object(ps, "play_divisional_round", play("divisional")), mock.patch.object(ps, "play_conference_championships", play("conference")), \
                mock.patch.object(ps, "play_super_bowl", play("super_bowl")), mock.patch.object(S, "_schedule", lambda y: sched), \
                mock.patch.object(S, "_write_game_roster", lambda rested=(): order.append(("roster", None))), \
                mock.patch.object(S, "_after_week", lambda sv, week, rows, ids, rested=(), playoffs=False: order.append(("after", week, tuple(ids), playoffs))), \
                mock.patch.object(S, "write_save", lambda sv: None), mock.patch.object(S, "compute_awards", lambda sv: None), mock.patch.object(S, "evaluate_owner", lambda sv: None), \
                mock.patch("Game.career_points.award", lambda *a, **k: None):
            S.sim_playoffs(save, lambda text: None)
        self.assertEqual([o for o in order if o[0] == "after"],
                         [("after", 19, ("WC_1",), True), ("after", 20, ("DR_1",), True), ("after", 21, ("CCG_AFC",), True), ("after", 23, ("SB",), True)])
        self.assertEqual(order[:3], [("roster", None), ("play", "wildcard"), ("after", 19, ("WC_1",), True)])          # le roster est écrit avant, la mise à jour après
        self.assertEqual(save["phase"], "season_done")

    def test_one_round_at_a_time(self):
        import Games.play_season as ps
        from Game import season as S
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        old = os.getcwd()
        os.chdir(tmp.name)
        self.addCleanup(os.chdir, old)
        os.makedirs(f"Games/{YEAR}")
        calls = []
        sched = pd.DataFrame({"Week": [18], "Home": ["A"], "Away": ["B"], "GameId": [1]})
        save = {"year": YEAR, "team": "A", "regular_done": True, "phase": "season"}

        def play(year):
            write_results("wildcard", [("A", "B", 21, 14)])
        with mock.patch.object(ps, "next_playoff_round", lambda y: ("wildcard", "Wild card", [("A", "B", "WC_1")]) if not calls else ("divisional", "Divisional", [])), \
                mock.patch.object(ps, "play_wildcard_round", play), mock.patch.object(S, "_schedule", lambda y: sched), mock.patch.object(S, "_write_game_roster", lambda rested=(): None), \
                mock.patch.object(S, "_after_week", lambda *a, **k: calls.append(a[1])), mock.patch.object(S, "write_save", lambda sv: None):
            S.sim_playoffs(save, lambda text: None, one_round=True)
        self.assertEqual(calls, [19])
        self.assertNotEqual(save.get("phase"), "season_done")


class PlayoffLearning(Env):
    def test_only_the_teams_playing_the_round_train_in_the_playoffs(self):
        seen = {}
        players = pd.DataFrame({"player_id": ["qb", "other"], "team": [TEAM, "Chiefs"]})
        dplayers = pd.DataFrame({"player_id": ["lb", "dother"], "team": [TEAM, "Chiefs"]})

        def book(frame):
            seen["teams"] = set(frame["team"])
            return StubBook()
        with mock.patch.object(PL, "offense_players", lambda: players), mock.patch.object(PL, "defense_players", lambda: dplayers), mock.patch.object(PL, "Book", book), \
                mock.patch.object(PL, "_change_of_staff", lambda b: None), mock.patch.object(PL, "load_base", lambda: {}), mock.patch.object(PL, "_called", lambda y, g: ({}, {})), \
                mock.patch.object(PL, "_train", lambda *a, **k: None), mock.patch.object(PL, "_train_defense", lambda *a, **k: None), mock.patch.object(PL, "_learn_snaps", lambda *a, **k: None), \
                mock.patch.object(PL, "_train_special_teams", lambda *a, **k: None), mock.patch.object(PL, "_train_situations", lambda *a, **k: None), \
                mock.patch.object(PL, "_train_motions", lambda *a, **k: None), mock.patch.object(PL, "_train_nohuddle", lambda *a, **k: None), \
                mock.patch.object(DC, "week_target", lambda s, w: None):
            PL.week_update(self.save, 19, ["WC_1"], teams={TEAM})
        self.assertEqual(seen["teams"], {TEAM})


if __name__ == "__main__":
    unittest.main()
