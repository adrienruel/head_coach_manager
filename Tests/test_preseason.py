import unittest
from unittest import mock

from Game import preseason as P
from Game import rookie_reveal as R


def _save(phase="preseason"):
    return {"year": 2026, "phase": phase, "week": 0, "team": "X", "team_index": 1, "mode": "gm",
            "no_preseason_games": True, "rookie_reveal": {"year": 2026, "players": {"a": {"k": 0.5, "letter": "B", "pot_letter": "A", "year": 2026}}}}


class Preseason(unittest.TestCase):
    def setUp(self):
        for name, val in [("_is_free_agent", lambda pid: False)]:
            p = mock.patch.object(R, name, val); p.start(); self.addCleanup(p.stop)
        p = mock.patch.object(P, "write_save", lambda s: None); p.start(); self.addCleanup(p.stop)
        p = mock.patch.object(R, "write_save", lambda s: None, create=True); p.start(); self.addCleanup(p.stop)
        from Game import playbook_learning as PLN

        def minicamp(save):                                         # les camps réels lisent l'effectif complet : ici on ne vérifie que l'enchaînement des étapes
            save["rookie_minicamp"] = save.get("year")
            return 0
        self.camps = []
        for name, val in [("run_minicamp", minicamp), ("ai_camps", lambda save: self.camps.append(save.get("year")))]:
            p = mock.patch.object(PLN, name, val); p.start(); self.addCleanup(p.stop)

    def test_the_minicamp_comes_first_then_the_camp_then_the_games(self):
        s = _save()
        self.assertEqual([x["id"] for x in P.view(s)["steps"]], ["minicamp", "camp", "g1", "g2", "g3"])
        self.assertTrue(P.view(s)["camps_stage"])
        self.assertEqual(R.exposure(s), 0.0)
        self.assertEqual(P.advance(s)["step"], "Rookie minicamp")
        self.assertAlmostEqual(R.exposure(s), P.MINICAMP_EXPOSURE)        # le minicamp fait déjà monter la connaissance des rookies
        self.assertEqual(P.step(s), 0)                              # le minicamp est une sous-étape : le camp reste à faire
        self.assertEqual([x["state"] for x in P.view(s)["steps"]][:2], ["done", "current"])
        weeks = P.camp_weeks(s)                                     # le camp dure plusieurs semaines (calendrier NFL : il ouvre à date fixe)
        self.assertGreaterEqual(weeks, 2)
        self.assertEqual([x["id"] for x in P.view(s)["steps"]][:1 + weeks], ["minicamp"] + [f"camp_{i + 1}" for i in range(weeks)])
        for i in range(weeks - 1):
            self.assertEqual(P.advance(s)["step"], f"Training camp — week {i + 1}")
            self.assertEqual(P.step(s), 0)
            self.assertAlmostEqual(R.exposure(s), P.MINICAMP_EXPOSURE)          # la connaissance des rookies monte à la fin du camp
        self.assertEqual(P.advance(s)["step"], "Training camp")
        self.assertAlmostEqual(R.exposure(s), P.MINICAMP_EXPOSURE + P.EXPOSURE_PER_STEP)          # puis le camp
        self.assertEqual(self.camps, [2026])                        # le camp de la ligue se joue à cette étape
        self.assertFalse(P.view(s)["camps_stage"])
        self.assertEqual(P.step(s), 1)

    def test_the_coaches_meeting_runs_at_camp_and_in_preseason(self):
        from Game import gameweek
        s = _save()
        s.update(team="Patriots", mode="coach")
        m = gameweek.meeting(s)
        self.assertTrue(m["available"])
        self.assertEqual(m["week"], f"Training camp — week 1 of {P.camp_weeks(s)}")
        self.assertIsNone(m["next_game"])
        self.assertTrue(m["training"]["no_huddle"]["package"])                    # les mêmes réglages d'entraînement qu'en saison
        P._state(s)["step"] = 1
        m = gameweek.meeting(s)
        self.assertEqual(m["week"], "Preseason game 1")
        self.assertTrue(m["next_game"]["opponent"])
        self.assertTrue(m["focus"] and m["scouting"])                             # focus de la semaine et préparation du match de pré-saison

    def test_the_call_sheet_has_an_opponent_from_camp_on(self):
        s = _save()
        s.update(team="Patriots", mode="coach")
        self.assertIsNone(P.upcoming_game(s))                       # pas de match à jouer pendant le camp...
        first = P.sheet_game(s)
        self.assertEqual(first["preseason"], 1)                     # ...mais la feuille se prépare déjà pour le premier
        P._state(s)["step"] = 1
        self.assertEqual(P.sheet_game(s), P.upcoming_game(s))
        self.assertEqual(P.sheet_game(s), first)
        P._state(s)["step"] = 4
        self.assertIsNone(P.sheet_game(s))

    def test_the_view_gives_the_camp_calendar(self):
        s = _save()
        P.advance(s)
        v = P.view(s)
        self.assertEqual(v["camp"]["weeks"], P.camp_weeks(s))
        self.assertEqual([c["kind"] for c in v["camp"]["calendar"]], ["camp"] * P.camp_weeks(s) + ["preseason"] * 3)

    def test_an_earlier_season_start_shortens_the_camp(self):
        s = _save()
        s["season_start_shift"] = -1
        self.assertEqual(P.camp_weeks(s), P.camp_weeks(_save()) - 1)

    def test_each_step_reveals_more(self):
        s = _save()
        ks = []
        for _ in range(len(P.STEPS) + P.camp_weeks(s)):             # + la sous-étape du minicamp, moins une : la dernière semaine de camp est l'étape elle-même
            ks.append(R.exposure(s))
            P.advance(s)
        self.assertEqual(ks, sorted(ks))
        self.assertEqual(P.step(s), len(P.STEPS))
        with self.assertRaises(ValueError):
            P.advance(s)

    def test_season_continues_from_preseason_exposure(self):
        full = _save(); P.finish(full)
        self.assertAlmostEqual(R.exposure(full), P.TOTAL_EXPOSURE)
        season = _save("season")
        self.assertGreaterEqual(R.exposure(season), R.exposure(full))

    def test_finish_runs_remaining_steps_and_is_idempotent(self):
        s = _save(); P.advance(s); P.finish(s); P.finish(s)
        self.assertEqual(P.step(s), len(P.STEPS))

    def test_observation_costs_budget_and_adds_knowledge(self):
        s = _save()
        with mock.patch.object(P, "budget", lambda save: 6), mock.patch.object(P, "candidates", lambda save: [{"player_id": "a", "tier": 1, "mine": True}]), \
             mock.patch.object(P.modes, "controls_gm", lambda save: True):
            r = P.observe(s, "a")
            self.assertEqual(s["rookie_reveal"]["players"]["a"]["k"], 0.5 + P.OBSERVE_GAIN)
            self.assertEqual(r["spent"], P.OBSERVE_COST)
            P.observe(s, "a")
            with self.assertRaises(ValueError):                                  # budget de 6 pts épuisé
                P.observe(s, "a")
            with mock.patch("pandas.read_csv", lambda *a, **k: __import__("pandas").DataFrame({"player_id": ["a"], "name": ["A"], "position": ["QB"]})):
                P.advance(s)
            self.assertEqual(s["preseason"]["spent"], 0)                         # budget remis à zéro à chaque étape

    def test_observation_refused_outside_preseason_or_without_gm_powers(self):
        with self.assertRaises(ValueError):
            P.observe(_save("season"), "a")
        with mock.patch.object(P.modes, "controls_gm", lambda save: False), self.assertRaises(ValueError):
            P.observe(_save(), "a")


class PreseasonGames(unittest.TestCase):
    def test_starters_rest_in_preseason_games_and_backups_play(self):
        from types import SimpleNamespace as NS

        from FootballEngine.game import Game
        mk = lambda pos, n: [NS(id=f"{pos}{i}") for i in range(n)]            # noqa: E731
        players = {"QB": mk("QB", 3), "OL": mk("OL", 9), "WR": mk("WR", 6)}
        team = NS(name="A", players={k: list(v) for k, v in players.items()})
        g = Game.__new__(Game)
        g.teams, g._base_depth, g.preseason = {"A": team}, {}, 2          # match 2 : titulaires 2 quarts
        g.tiers, g.tier_choice, g._tier_notes, g.clock, g.score, g.other = {"A": 0}, {}, [], 900, {"A": 0, "B": 0}, lambda t: "B"
        g.quarter = 1
        g.who_plays()
        self.assertEqual(team.players["QB"][0].id, "QB0")                 # Q1 : titulaires
        g.quarter = 2
        g.who_plays()
        self.assertEqual(team.players["QB"][0].id, "QB0")                 # Q2 : encore les titulaires
        g.quarter = 3
        g.who_plays()
        self.assertEqual(team.players["QB"][0].id, "QB1")                 # Q3 : seconde garde
        self.assertEqual([p.id for p in team.players["OL"][:4]], ["OL4", "OL5", "OL6", "OL7"])     # 9 OL : la rotation est limitée par la profondeur (un titulaire reste)
        g.quarter = 4
        g.who_plays()
        self.assertEqual(team.players["QB"][0].id, "QB2")                 # Q4 : troisième garde
        g.preseason = 0
        g.quarter = 1
        g.who_plays()                                                     # saison régulière : jamais de rotation forcée
        self.assertEqual({k: [p.id for p in v] for k, v in team.players.items()}, {k: [p.id for p in v] for k, v in players.items()})

    def test_pairings_play_every_team_once_without_rematch(self):
        from unittest import mock

        import pandas as pd
        teams = pd.DataFrame({"Team": [f"T{i}" for i in range(32)]})
        save = {"year": 2026, "phase": "preseason"}
        with mock.patch("Game.core.teams_info", return_value=teams):
            seen = set()
            for n in (1, 2, 3):
                pairs = P._pairings(save, n)
                self.assertEqual(sorted(t for p in pairs for t in p), sorted(teams["Team"]))
                for h, a in pairs:
                    self.assertNotIn(frozenset((h, a)), seen)
                    seen.add(frozenset((h, a)))
                    P._state(save)["games"].append({"round": n, "home": h, "away": a})

    def test_view_exposes_games_and_next_step(self):
        s = _save()
        s["preseason"] = {"year": 2026, "step": 1, "spent": 0, "observed": {}, "log": [],
                          "games": [{"round": 1, "home": "X", "away": "Y", "home_score": 17, "away_score": 10, "game_id": "g"}, {"round": 1, "home": "A", "away": "B", "home_score": 3, "away_score": 0, "game_id": "h"}],
                          "played": {}}
        with mock.patch.object(P, "candidates", lambda save: []), mock.patch.object(P, "budget", lambda save: 6):
            v = P.view(s)
        self.assertEqual(len(v["games"]), 1)                     # your game only
        self.assertTrue(v["next_is_game"])


class PreseasonLiveAndCuts(unittest.TestCase):
    def setUp(self):
        import pandas as pd
        p = mock.patch("Game.core.teams_info", return_value=pd.DataFrame({"Team": [f"T{i}" for i in range(32)]}))
        p.start(); self.addCleanup(p.stop)

    def _save(self, step=1, team="T5"):
        s = _save()
        s["team"] = team
        s["preseason"] = {"year": 2026, "step": step, "spent": 0, "observed": {}, "log": [], "games": [], "played": {}}
        return s

    def test_your_game_has_the_id_the_round_will_use(self):
        s = self._save(step=2)
        g = P.upcoming_game(s)
        self.assertEqual(g["preseason"], 2)
        pairs = P._pairings(s, 2)
        i = next(k for k, (h, a) in enumerate(pairs) if "T5" in (h, a))
        self.assertEqual(g["game_id"], f"PS2026-2-{i + 1}")                        # same id as play_round: the live game will be recognised
        self.assertEqual({g["home"], g["away"]} - {"T5"}, {g["opponent"]})

    def test_no_live_game_at_camp_or_after_the_third_game(self):
        self.assertIsNone(P.upcoming_game(self._save(step=0)))
        self.assertIsNone(P.upcoming_game(self._save(step=4)))
        self.assertIsNone(P.upcoming_game(dict(self._save(), phase="season")))

    def test_live_game_is_not_replayed_by_the_round(self):
        s = self._save()
        with mock.patch("os.path.exists", lambda path: str(path).endswith("_live.flag")):
            self.assertTrue(P.live_played(s))
        with mock.patch("os.path.exists", lambda path: False):
            self.assertFalse(P.live_played(s))

    def test_live_start_accepts_the_preseason(self):
        from Game import live_match
        with mock.patch.object(live_match, "LiveMatch") as lm, mock.patch("Game.season._write_game_roster"), mock.patch.object(live_match.roster, "clear_cache"), \
             mock.patch("os.path.exists", lambda path: False), mock.patch.object(live_match.modes, "controls_coach", lambda save: True):
            lm.return_value.pending, lm.return_value.finished = {"id": 1}, False
            lm.return_value.game_id = "x"
            live_match.CURRENT = None
            try:
                live_match.start(self._save())
                self.assertEqual(lm.call_args[0][1]["preseason"], 1)               # the engine plays it with the preseason rotation
            finally:
                live_match.CURRENT = None

    def test_injuries_of_the_preseason_carry_into_the_season(self):
        import pandas as pd

        from Game import season
        s = self._save()
        s["injuries"] = [{"player_id": "a", "week": 0, "year": 2026, "preseason": 2, "weeks": 5}, {"player_id": "b", "week": 3, "year": 2026, "weeks": 4},
                         {"player_id": "c", "week": 0, "year": 2025, "preseason": 1, "weeks": 9}]
        status = pd.DataFrame({"player_id": ["a", "b", "c", "d"], "injured_weeks": [3, 2, 4, 0]})
        self.assertEqual(season.preseason_carryover(s, status), {"a": 3})        # only a preseason injury of this year, still running

    def test_ai_cutdown_is_recorded_when_the_last_game_ends(self):
        s = self._save(step=3)
        report = [{"team": "T1", "cut": [{"player_id": "p", "name": "Q", "position": "WR", "age": 24, "grade": 60.0}, {"player_id": "q", "name": "R", "position": "WR", "age": 28, "grade": 70.0}]}]
        with mock.patch("Game.season.ai_cutdown", return_value=report):
            P._ai_cuts(s)
        cuts = s["preseason"]["cuts"]
        self.assertEqual((cuts["total"], cuts["teams"]), (2, 1))
        self.assertEqual(cuts["notable"][0]["name"], "R")                        # best players cut first
        self.assertEqual(cuts["notable"][0]["team"], "T1")


    def test_notable_cuts_are_weighted_by_position(self):
        s = self._save(step=3)
        cut = lambda pid, pos, g: {"player_id": pid, "name": pid, "position": pos, "age": 25, "grade": g}      # noqa: E731
        report = [{"team": "T1", "cut": [cut("kicker", "K", 83.0), cut("qb", "QB", 62.0), cut("cb", "CB", 70.0)]}]
        with mock.patch("Game.season.ai_cutdown", return_value=report):
            P._ai_cuts(s)
        self.assertEqual([c["name"] for c in s["preseason"]["cuts"]["notable"]], ["qb", "cb", "kicker"])      # a 62 QB matters more than an 83 kicker


if __name__ == "__main__":
    unittest.main()
