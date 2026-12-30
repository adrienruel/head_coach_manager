"""
The Weekly Report (Game/weekly_report.py) et l'action remontrée (FootballEngine/rerun.py).
    python -m unittest Tests.test_weekly_report -v
"""
import os
import sys
import unittest
from unittest import mock

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import rerun, roster  # noqa: E402
from FootballEngine.game import simulate_game  # noqa: E402
from Game import weekly_report as W  # noqa: E402

GAMES = {}


def played(home, away, seed):
    """Un vrai match du moteur rapide : (fiche, journal), gardé pour les autres tests."""
    key = (home, away, seed)
    if key not in GAMES:
        r = simulate_game(roster.load_team(home), roster.load_team(away), seed=seed)
        GAMES[key] = ({"gid": f"{seed}", "home": home, "away": away, "hs": r.score[home], "as": r.score[away], "kind": "Division"}, [e.to_dict() for e in r.events])
    return GAMES[key]


class Choices(unittest.TestCase):
    def test_chance_of_winning(self):
        self.assertAlmostEqual(W.chance(0, 1800), 0.5)
        self.assertGreater(W.chance(3, 60), W.chance(3, 3000))               # trois points d'avance valent plus à une minute de la fin
        self.assertGreater(W.chance(10, 600), W.chance(3, 600))
        self.assertLess(W.chance(-7, 120), 0.1)

    def test_an_upset_needs_a_real_gap(self):
        g = {"gid": "1", "home": "Bears", "away": "Lions", "hs": 24, "as": 10}
        self.assertGreater(W._upset(g, {"Bears": (1, 7, 0), "Lions": (7, 1, 0)}), 0)
        self.assertEqual(W._upset(g, {"Bears": (4, 4, 0), "Lions": (5, 3, 0)}), 0)
        self.assertEqual(W._upset(g, {"Bears": (0, 1, 0), "Lions": (1, 0, 0)}), 0)      # trop tôt dans la saison
        self.assertEqual(W._upset({**g, "hs": 3}, {"Bears": (1, 7, 0), "Lions": (7, 1, 0)}), 0)

    def test_the_close_game_beats_the_rout(self):
        games = [played("Patriots", "Chiefs", s) for s in range(4)]
        close, rout = min(games, key=lambda x: abs(x[0]["hs"] - x[0]["as"])), max(games, key=lambda x: abs(x[0]["hs"] - x[0]["as"]))
        self.assertGreater(W.drama(*close, {})[0], W.drama(*rout, {})[0])

    def test_the_moments_tell_the_score(self):
        g, events = played("Patriots", "Chiefs", 1)
        steps, end = W.moments_of(2030, g, events)
        self.assertLessEqual(len(steps), W.MOMENTS)
        self.assertEqual([s["id"] for s in steps], sorted(s["id"] for s in steps))
        if end:
            self.assertEqual(sum(s["decisive"] for s in steps), 1)
        line = W._lead_line(events, g)
        self.assertEqual(line[-1][1], g["hs"] - g["as"])

    def test_the_best_play_is_a_big_one(self):
        g, events = played("Patriots", "Chiefs", 2)
        e = dict(next(x for x in events if x["type"] == "run" and x["result"] == "rush" and not x["touchdown"]), flags=[])
        e["situation"] = {**e["situation"], "quarter": 2}
        short, long = {**e, "yards": 3}, {**e, "yards": 60, "touchdown": True}
        self.assertGreater(W.beauty(long, g), W.beauty(short, g) + 20)
        self.assertGreater(W.beauty({**long, "flags": ["broken_tackle"]}, g), W.beauty(long, g))
        late = {**long, "situation": {**e["situation"], "quarter": 4, "clock": 40, "score": {"Patriots": 20, "Chiefs": 20}}, "points": 6}
        self.assertGreater(W.beauty(late, g), W.beauty({**late, "situation": {**late["situation"], "score": {"Patriots": 40, "Chiefs": 3}}}, g))

    def test_every_play_has_its_sentence(self):
        for s in range(3):
            for e in played("Patriots", "Chiefs", s)[1]:
                if e["type"] in ("run", "pass", "sack", "field_goal"):
                    text = W.tell(2030, "0", e)
                    self.assertTrue(text and "  " not in text and "None" not in text, text)


class Edition(unittest.TestCase):
    def test_which_edition(self):
        self.assertIsNone(W.current({"year": 2999, "phase": "season", "week": 0}))
        self.assertIsNone(W.current({"year": 2999, "phase": "draft", "week": 18}))
        self.assertEqual(W.current({"year": 2999, "phase": "season", "week": 4})[0], "2999-w4")
        self.assertIsNone(W.info({"year": 2999, "phase": "season", "week": 4, "weekly_report": False}))
        self.assertTrue(W.info({"year": 2999, "phase": "season", "week": 4, "report_seen": "2999-w4"})["seen"])

    def test_playoffs_and_special_edition(self):
        seen = []
        with mock.patch.object(W.os.path, "exists", side_effect=lambda p: seen.append(p) or "wildcard" in p or "divisional" in p):
            self.assertEqual(W.current({"year": 2999, "phase": "season", "week": 18, "regular_done": True})[0], "2999-divisional")
        with mock.patch.object(W.os.path, "exists", return_value=True):
            self.assertEqual(W.current({"year": 2999, "phase": "season_done", "week": 18})[2], "The Super Bowl")

    def test_a_whole_show(self):
        pairs = [played("Patriots", "Chiefs", s) for s in range(3)]
        logs = {g["gid"]: ev for g, ev in pairs}
        stats = pd.DataFrame([{"player_id": f"p{i}", "team": "Patriots" if i % 2 else "Chiefs", "name": f"DOE  Sam{i}", "position": "WR" if i < 20 else "LB", "week": 5, "rec": i, "rec_yds": 10 * i, "rec_td": 0, "tackles": i, "sacks": 0,
                               "ints": 0, "pass_yds": 0, "pass_td": 0, "int_thrown": 0, "rush_yds": 0, "rush_td": 0, "rush_att": 0, "pass_att": 0} for i in range(1, 40)])
        save = {"year": 2999, "phase": "season", "week": 5, "team": "Bears", "injuries": []}
        with mock.patch.object(W, "_games", return_value=[g for g, _ in pairs]), mock.patch.object(W, "_records", return_value={}), mock.patch.object(W.memories, "game_events", lambda y, g: logs.get(g)), \
                mock.patch.object(W, "_week_stats", return_value=(stats, stats)), mock.patch.object(W, "_next", return_value=None), mock.patch.object(W.pd, "read_csv", return_value=pd.DataFrame({"Week": [18]})), \
                mock.patch.object(W, "_hurt", return_value={"id": "injuries", "title": "", "line": "", "players": []}), mock.patch.object(W, "_game_stats", return_value=None), mock.patch.object(W, "_returner", return_value=("Sam Doe", None)), mock.patch.object(W, "_nick", return_value=""):
            W._CACHE.clear()
            d = W.edition(save)
            W._CACHE.clear()
        self.assertEqual([s["id"] for s in d["segments"]], ["results", "game", "players", "play", "injuries"])
        self.assertTrue(all(s["line"] or s["id"] == "injuries" for s in d["segments"]))
        self.assertEqual({p["side"] for p in d["segments"][2]["players"]}, {"Offense", "Defense"})
        import json
        json.dumps(d)


class Rerun(unittest.TestCase):
    """L'action remontrée finit comme dans le journal, avec les mêmes hommes."""

    def show(self, e):
        s = e["situation"]
        return rerun.trace(e, roster.load_team(s["offense"]), roster.load_team(s["defense"]), (e["play_id"],))

    def test_touchdowns_are_found_again(self):
        plays = [e for s in range(3) for e in played("Patriots", "Chiefs", s)[1] if e["type"] in ("run", "pass") and e["touchdown"] and not e["turnover"] and rerun.supported(e)][:6]
        self.assertTrue(plays)
        found = 0
        for e in plays:
            t = self.show(e)
            if t is None:
                continue
            found += 1
            self.assertGreaterEqual(t["ball"][-1][0] / t["scale"], 99.0)
            ids = {str(p.get("id")) for p in t["players"]}
            self.assertIn(str((e["players"].get("target") or e["players"].get("carrier"))["id"]), ids)
        self.assertGreaterEqual(found, len(plays) - 2)          # un long touchdown rare peut ne pas se retrouver

    def test_the_teams_come_back_unchanged(self):
        e = next(e for e in played("Patriots", "Chiefs", 0)[1] if e["type"] == "run" and rerun.supported(e))
        t = roster.load_team(e["situation"]["offense"])
        before = [(p.id, getattr(p, "misfit", 0), p.play_adj) for lst in t.players.values() for p in lst]
        self.show(e)
        self.assertEqual(before, [(p.id, getattr(p, "misfit", 0), p.play_adj) for lst in t.players.values() for p in lst])

    def test_a_field_goal_and_an_event(self):
        e = next(e for s in range(3) for e in played("Patriots", "Chiefs", s)[1] if e["type"] == "field_goal")
        self.assertIsNotNone(self.show(e))
        self.assertEqual(rerun.event(e).to_dict()["yards"], e["yards"])
        self.assertFalse(rerun.supported({**e, "type": "timeout"}))

    def test_a_quarterback_scramble_is_not_replayed(self):
        e = next(e for e in played("Patriots", "Chiefs", 0)[1] if e["type"] == "run" and rerun.supported(e))
        self.assertFalse(rerun.supported({**e, "offense_call": {**e["offense_call"], "play": "glance"}}))

    def test_a_missing_player_means_no_footage(self):
        e = next(e for e in played("Patriots", "Chiefs", 0)[1] if e["type"] == "run" and rerun.supported(e))
        self.assertIsNone(self.show({**e, "on_field": {**e["on_field"], "offense": ["nobody"] + e["on_field"]["offense"][1:]}}))


if __name__ == "__main__":
    unittest.main()
