"""Plans de match (focus), coaches meeting et match en direct pilotés depuis l'interface."""
import os
import random
import shutil
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import gameplan, playbook, resolve, roster  # noqa: E402
from Game import gameweek, live_match  # noqa: E402


class FocusPoints(unittest.TestCase):
    def test_validation(self):
        gameplan.validate(["run_inside", "pass_deep"], ["pass_rush"])
        with self.assertRaises(ValueError):
            gameplan.validate(["run_inside", "pass_deep", "protection"], [])
        with self.assertRaises(ValueError):
            gameplan.validate(["inconnu"], [])
        with self.assertRaises(ValueError):
            gameplan.validate(["run_inside", "run_inside"], [])

    def test_bonus_only_when_the_call_matches_the_focus(self):
        plan = gameplan.make_plan(["run_inside", "beat_man"], ["cover_deep", "pass_rush"], 90, 90)
        a, d = gameplan.run_points(plan, plan, "inside")
        self.assertGreater(a, 0)
        self.assertEqual(gameplan.run_points(plan, plan, "outside")[0], 0)
        self.assertEqual(gameplan.run_points(plan, plan, "outside")[1], 0)
        pa, pd_, pp = gameplan.pass_points(plan, plan, "deep", "man")
        self.assertGreater(pa, 0)                      # beat_man
        self.assertGreater(pd_, 0)                     # cover_deep
        self.assertGreater(pp, 0)                      # pass_rush
        self.assertEqual(gameplan.pass_points(plan, plan, "short", "zone")[:2], (0.0, 0.0))

    def test_better_coordinator_gets_more_from_the_same_focus(self):
        good = gameplan.make_plan(["run_inside"], [], 95, 95)
        weak = gameplan.make_plan(["run_inside"], [], 40, 40)
        self.assertGreater(gameplan.run_points(good, None, "inside")[0], gameplan.run_points(weak, None, "inside")[0])

    def test_focus_changes_the_results(self):
        a, b = roster.load_team("Patriots"), roster.load_team("Chiefs")
        off = resolve.build_off_unit(a, playbook.OFF_PERSONNEL["11"])
        dfn = resolve.build_def_unit(b, playbook.DEF_PERSONNEL["4-3"])
        rng = random.Random(1)
        n = 800
        run = lambda bonus: sum(resolve.resolve_run(off, dfn, playbook.RUN_PLAYS["inside_center"], playbook.COVERAGES["cover_3"], (None, None), 70, 70, rng, bonus, 0).yards for _ in range(n)) / n  # noqa: E731
        self.assertGreater(run(5.0), run(0.0) + 0.3)

    def test_ai_plan_follows_the_coach_philosophy(self):
        t = roster.load_team("Patriots")
        run_heavy = roster.TeamSheet(t.name, t.players, t.hc, roster.Coach(run_pass=20, pass_depth=40), t.dc)
        air_raid = roster.TeamSheet(t.name, t.players, t.hc, roster.Coach(run_pass=85, pass_depth=80), t.dc)
        old = gameplan.unit_profile
        gameplan.unit_profile = lambda team: {k: 0.0 for k in gameplan.UNIT_LEAGUE}     # average roster: the philosophy alone decides (roster strengths are tested elsewhere)
        try:
            self.assertTrue({"run_inside", "run_outside"} & set(gameplan.ai_plan(run_heavy).offense))
            self.assertIn("pass_deep", gameplan.ai_plan(air_raid).offense)
        finally:
            gameplan.unit_profile = old


class Suggestions(unittest.TestCase):
    def test_scouting_report_drives_the_advice(self):
        report = {"offense": {"pass_pct": 70, "run_pct": 30, "sack_pct": 9, "pass_depth": [{"name": "deep", "share": 25}]},
                  "defense": {"man_pct": 55, "zone_pct": 45, "blitz_pct": 40, "ypc_allowed": 4.0}}
        focus = {s["focus"] for s in gameweek._suggestions(report)}
        self.assertTrue({"beat_man", "protection", "cover_short", "pass_rush", "cover_deep"} <= focus)
        self.assertEqual(gameweek._suggestions(None), [])


class LiveMatchFlow(unittest.TestCase):
    YEAR = 2099

    def setUp(self):
        os.makedirs(f"Games/{self.YEAR}/GameLogs", exist_ok=True)
        roster.clear_cache()

    def tearDown(self):
        shutil.rmtree(f"Games/{self.YEAR}", ignore_errors=True)
        live_match.CURRENT = None

    def make(self):
        row = {"week": 1, "game_id": "T1", "home": "Patriots", "away": "Chiefs"}
        return live_match.LiveMatch({"year": self.YEAR, "team": "Patriots"}, row)

    def wait_pending(self, lm):
        with lm.cond:
            lm.cond.wait_for(lambda: lm.pending is not None or lm.finished, timeout=20)

    def test_game_waits_for_the_user_and_rejects_invalid_calls(self):
        lm = self.make()
        self.wait_pending(lm)
        if lm.pending["kind"] == "kickoff":                       # votre équipe donne le coup d'envoi : il se choisit d'abord
            lm.decide({"action": "call", "id": lm.pending["id"], "choice": "placement"})
            self.wait_pending(lm)
        self.assertIn(lm.pending["kind"], ("offense", "defense"))
        kind, pid = lm.pending["kind"], lm.pending["id"]
        with self.assertRaises(ValueError):
            lm.decide({"action": "call", "id": pid, "call": {"personnel": "99", "kind": "run", "play": "inside_center"}} if kind == "offense"
                      else {"action": "call", "id": pid, "call": {"personnel": "4-3", "coverage": "cover_9"}})
        self.assertEqual(lm.pending["id"], pid)                  # la décision reste en attente
        with self.assertRaises(ValueError):
            lm.decide({"action": "auto", "id": pid + 99})
        lm.decide({"action": "auto_rest"})
        self.assertTrue(lm.finished)

    def test_user_calls_are_used_and_files_are_written(self):
        lm = self.make()
        n = 0
        while True:
            self.wait_pending(lm)
            if lm.finished or n > 400:
                break
            p = lm.pending
            n += 1
            if p["kind"] == "offense":
                lm.decide({"action": "call", "id": p["id"], "call": {"personnel": "12", "kind": "run", "play": "inside_center"}})
            elif p["kind"] == "defense":
                lm.decide({"action": "call", "id": p["id"], "call": {"personnel": "4-3", "coverage": "cover_3", "blitz": "none", "tags": ["run", "inside"]}})
            elif p["kind"] == "fourth":
                lm.decide({"action": "call", "id": p["id"], "choice": "punt"})
            elif p["kind"] == "halftime":
                lm.decide({"action": "call", "id": p["id"], "choice": "calm"})
            elif p["kind"] in ("punt_call", "kickoff"):
                lm.decide({"action": "call", "id": p["id"], "choice": p["options"][1]["id"]})
            else:
                lm.decide({"action": "call", "id": p["id"], "choice": False})
        self.assertTrue(lm.finished and lm.error is None, lm.error)
        mine = [e for e in lm.result.events if e.situation.offense == "Patriots" and e.type in ("run", "pass")]
        self.assertTrue(mine and all(e.offense_call["play"] == "inside_center" for e in mine))
        base = f"Games/{self.YEAR}/GameLogs/T1"
        for suffix in ("_play_log.csv", "_player_stats.csv", "_events.json", "_live.flag"):
            self.assertTrue(os.path.exists(base + suffix), suffix)
        self.assertTrue(lm.final and "Patriots" in lm.final["teams"])

    def test_live_match_follows_the_sheet_until_script_mode(self):
        from FootballEngine import adapter
        adapter.save_call_sheet(self.YEAR, "Patriots", {"1st": [{"personnel": "12", "kind": "run", "play": "inside_center"}]})
        lm = self.make()
        self.wait_pending(lm)
        self.assertTrue(lm.state()["has_sheet"] and not lm.state()["script"])
        while lm.pending and not lm.finished:                     # les premiers essais sont appelés par la feuille : jamais de question « 1er essai »
            p = lm.pending
            self.assertFalse(p["kind"] == "offense" and p["down"] == 1)
            if len(lm.game.events) > 40:
                break
            lm.decide({"action": "auto", "id": p["id"]})
            self.wait_pending(lm)
        self.assertGreater(lm.sheet_calls, 0)
        self.assertTrue(lm.decide({"action": "script"})["script"])
        self.assertFalse(lm.decide({"action": "sheet"})["script"])
        lm.decide({"action": "auto_rest"})

    def test_simulation_skips_a_match_already_played_live(self):
        import Games.play_season as ps
        lm = self.make()
        self.wait_pending(lm)
        lm.decide({"action": "auto_rest"})
        _, _, home_score, away_score = ps._simulate_single_game("Patriots", "Chiefs", str(self.YEAR), "T1")
        self.assertEqual((home_score, away_score), (lm.result.score["Patriots"], lm.result.score["Chiefs"]))

    def test_live_match_is_played_in_2d_with_a_replay(self):
        from FootballEngine import adapter
        lm = self.make()
        self.wait_pending(lm)
        lm.decide({"action": "auto_rest"})
        self.assertTrue(lm.finished and lm.error is None, lm.error)
        self.assertEqual(lm.engine, "2d")
        st = lm.state()
        self.assertTrue(st["replay"] and st["replay"]["trace"]["frames"])
        self.assertEqual(set(st["kits"]), {"Patriots", "Chiefs"})
        live_match.CURRENT = lm
        full = live_match.replay()
        self.assertTrue(any(p["trace"] for p in full["plays"]))
        stored = adapter.load_replay(self.YEAR, "T1")                 # replay compressé écrit avec les fichiers du match
        self.assertTrue(stored and any(p["trace"] for p in stored["plays"]))
        self.assertEqual(live_match.replay({"year": self.YEAR}, "T1")["home"], "Patriots")

    def test_presnap_mode_shows_the_defense_and_allows_an_audible(self):
        row = {"week": 1, "game_id": "T3", "home": "Patriots", "away": "Chiefs"}
        lm = live_match.LiveMatch({"year": self.YEAR, "team": "Patriots", "live_presnap": True}, row)
        seen = 0
        for _ in range(300):
            self.wait_pending(lm)
            p = lm.pending
            if lm.finished or p is None or seen >= 6:
                break
            if p["kind"] == "offense":
                lm.decide({"action": "call", "id": p["id"], "call": {"personnel": "11", "kind": "pass", "play": "short"}})
            elif p["kind"] == "presnap":
                seen += 1
                look = p["look"]["trace"]
                self.assertEqual(len(look["frames"]), 1)
                self.assertEqual(sum(1 for x in look["players"] if x["t"] == "D"), 11)
                self.assertEqual(p["call"]["play"], "short")
                lm.decide({"action": "call", "id": p["id"], "call": {"kind": "run", "play": "inside_left"}})
            else:
                lm.decide({"action": "auto", "id": p["id"]})
        self.assertEqual(seen, 6)                              # une pénalité peut effacer un audible : il en faut plusieurs
        lm.decide({"action": "auto_rest"})
        self.assertIsNone(lm.error)
        aud = [e for e in lm.result.events if e.offense_call.get("audible") and "offense" not in e.offense_call.get("audible_info", {})]          # les audibles du staff (feuille) ont leur propre trace
        self.assertTrue(aud)
        self.assertTrue(all(e.type in ("run", "penalty") and e.offense_call["play"] == "inside_left" and e.offense_call["personnel"] == "11" for e in aud))

    def test_live_match_can_stay_text_only(self):
        row = {"week": 1, "game_id": "T2", "home": "Patriots", "away": "Chiefs"}
        lm = live_match.LiveMatch({"year": self.YEAR, "team": "Patriots", "live_engine": "abstract"}, row)
        self.wait_pending(lm)
        lm.decide({"action": "auto_rest"})
        self.assertIsNone(lm.state()["replay"])
        self.assertFalse(os.path.exists(f"Games/{self.YEAR}/GameLogs/T2_replay.json.gz"))

    def test_guard_blocks_simulation_while_a_match_is_running(self):
        lm = self.make()
        live_match.CURRENT = lm
        self.wait_pending(lm)
        with self.assertRaises(ValueError):
            live_match.guard()
        lm.decide({"action": "auto_rest"})
        live_match.guard()


if __name__ == "__main__":
    unittest.main()
