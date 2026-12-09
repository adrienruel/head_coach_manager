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

    def test_each_step_reveals_more(self):
        s = _save()
        ks = []
        for _ in P.STEPS:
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
        g.quarter = 1
        g._preseason_rotation()
        self.assertEqual(team.players["QB"][0].id, "QB0")                 # Q1 : titulaires
        g.quarter = 2
        g._preseason_rotation()
        self.assertEqual(team.players["QB"][0].id, "QB0")                 # Q2 : encore les titulaires
        g.quarter = 3
        g._preseason_rotation()
        self.assertEqual(team.players["QB"][0].id, "QB1")                 # Q3 : seconde garde
        self.assertEqual([p.id for p in team.players["OL"][:4]], ["OL4", "OL5", "OL6", "OL7"])     # 9 OL : la rotation est limitée par la profondeur (un titulaire reste)
        g.quarter = 4
        g._preseason_rotation()
        self.assertEqual(team.players["QB"][0].id, "QB2")                 # Q4 : troisième garde
        g.preseason = 0
        g.quarter = 1
        g._preseason_rotation()                                           # saison régulière : jamais de rotation forcée
        self.assertEqual(team.players["QB"][0].id, "QB2")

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


if __name__ == "__main__":
    unittest.main()
