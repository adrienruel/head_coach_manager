"""Match en 3D : long snapper sur les punts, vraies feintes de course du back, faux départ après votre appel en défense, équipes spéciales modifiables en plein match."""
import glob
import math
import os
import random
import time
import unittest

from FootballEngine import playbook as PB, plays2d as P, resolve as R, returns2d as RT, roster, special_teams as ST
from Game.live_match import LiveMatch

TEAM = "Bears"


def spot(t, i, sec):
    f = t["frames"][min(len(t["frames"]) - 1, round(sec / t["dt"]))]
    return f[2 * i] / t["scale"], f[2 * i + 1] / t["scale"]


class Snapper(unittest.TestCase):
    def test_every_returned_punt_has_its_long_snapper_over_the_ball(self):
        a, b = roster.load_team("Bears").fresh(), roster.load_team("Chiefs").fresh()
        for seed in range(6):
            t = RT.punt_return(a, b, b.best("P"), 70.0, 45, random.Random(seed)).trace
            i = next(k for k, p in enumerate(t["players"]) if p["label"] == "LS")
            self.assertEqual(t["players"][i]["id"], dict(ST.unit(b, "PUNT"))["LS"].id)
            self.assertLess(math.dist(spot(t, i, 0), (70.0, 26.65)), 1.6)
            self.assertEqual(len(t["players"]), 22)
            self.assertEqual(len({p["id"] for p in t["players"]}), 22)


    def test_without_a_long_snapper_a_lineman_does_it(self):
        t = roster.load_team("Bears").fresh()
        t.players["LS"] = []
        for lst in t.players.values():
            for p in lst:
                p.a = {**p.a, "long_snapping": 40.0}
        self.assertEqual(ST.snapper(t).position, "OL")


class Fakes(unittest.TestCase):
    def setUp(self):
        self.a, self.b = roster.load_team("Bears").fresh(), roster.load_team("Chiefs").fresh()

    def ride(self, t):
        fake = next((m for m in t["marks"] if m["type"] == "fake"), None)
        if fake is None:
            return None
        q = next(k for k, p in enumerate(t["players"]) if p["group"] == "QB")
        r = next(k for k, p in enumerate(t["players"]) if p["id"] == fake["player"])
        gap = min(math.dist(spot(t, q, fake["t"] + d), spot(t, r, fake["t"] + d)) for d in (-0.2, -0.1, 0.0, 0.1))
        return gap, spot(t, r, fake["t"] + 0.4)[0] - spot(t, r, fake["t"])[0]

    def pass_play(self, concept, form, seed, **kw):
        off, dfn = R.build_off_unit(self.a, PB.OFF_PERSONNEL["11"], "pass"), R.build_def_unit(self.b, PB.DEF_PERSONNEL["nickel"])
        return P.pass_2d(off, dfn, PB.PASS_CONCEPTS[concept], PB.COVERAGES["cover_3"], PB.BLITZES["none"], None, (None, None), 70, 70, random.Random(seed), 60, formation=form, **kw).trace

    def test_play_action_meets_the_quarterback_and_runs_on(self):
        for form in ("shotgun", "under_center", "pistol"):
            for concept in ("pa_post", "pa_boot", "pa_dig"):
                gap, on = self.ride(self.pass_play(concept, form, 4))
                self.assertLess(gap, 1.6, (form, concept))
                self.assertGreater(on, 1.0, (form, concept))                       # il continue vers la ligne au lieu de s'arrêter

    def test_rpo_throw_shows_the_run(self):
        self.assertIsNone(self.ride(self.pass_play("slant", "shotgun", 4)))
        self.assertIsNotNone(self.ride(self.pass_play("slant", "shotgun", 4, rpo=True)))

    def test_the_quarterback_keeps_what_he_is_said_to_keep(self):
        keeps = fakes = 0
        for play in ("read_option_left", "power_read_right", "counter_read_left"):
            for seed in range(30):
                off, dfn = R.build_off_unit(self.a, PB.OFF_PERSONNEL["11"], "run"), R.build_def_unit(self.b, PB.DEF_PERSONNEL["nickel"])
                res = P.run_2d(off, dfn, PB.RUN_PLAYS[play], PB.COVERAGES["cover_3"], (None, None), 70, 70, random.Random(seed), formation="shotgun")
                if "option_keep" in res.flags:
                    keeps += 1
                    self.assertIs(res.carrier, off.qb, play)
                    fakes += self.ride(res.trace) is not None
        self.assertGreater(keeps, 10)
        self.assertGreater(fakes, 0.7 * keeps)


class Live(unittest.TestCase):
    def setUp(self):
        self.depth = open(ST.DEPTH_PATH, encoding="utf-8").read() if os.path.exists(ST.DEPTH_PATH) else None
        self.m = LiveMatch({"team": TEAM, "year": 2026, "week": 1, "mode": "hc"}, {"home": TEAM, "away": "Jets", "week": 1, "game_id": f"KF{time.time_ns()}"}, real=True)
        with self.m.cond:
            self.m.cond.wait_for(lambda: self.m.pending or self.m.finished, timeout=60)

    def tearDown(self):
        self.m.decide({"action": "auto_rest"})
        self.m.thread.join(timeout=60)
        for f in glob.glob(f"Games/2026/GameLogs/{self.m.game_id}*"):
            os.remove(f)
        if self.depth is not None:
            with open(ST.DEPTH_PATH, "w", encoding="utf-8") as f:
                f.write(self.depth)
        elif os.path.exists(ST.DEPTH_PATH):
            os.remove(ST.DEPTH_PATH)

    def test_no_flag_before_your_defensive_call(self):
        from FootballEngine import game as G
        for _ in range(300):
            if self.m.pending["kind"] == "defense":
                break
            self.m.decide({"action": "call", "keep": True, "elapsed": 9} if self.m.pending["kind"] in ("presnap", "set") else {"action": "auto", "elapsed": 9})
        flags = lambda: sum(e.type == "penalty" for e in self.m.game.events)       # noqa: E731
        kept, G.PENALTY_RATE = G.PENALTY_RATE, 9.0                                  # à coup sûr une pénalité à cet avant-snap
        try:
            before = flags()
            self.m.decide({"action": "call", "call": {"personnel": "nickel", "coverage": "cover_3"}})
            self.assertEqual((self.m.pending["kind"], flags()), ("set", before))    # l'appel est fait, le drapeau n'est pas encore tombé
            self.m.decide({"action": "call", "keep": True, "elapsed": 9})
            self.assertGreater(flags(), before)
        finally:
            G.PENALTY_RATE = kept

    def test_special_teams_can_change_during_the_game(self):
        from unittest import mock
        view = self.m.decide({"action": "lineup"})["lineup"]["special"]
        self.assertEqual(set(view), set(ST.PHASES))
        slot = next(s for s in view["PR"]["slots"] if s["slot"] == "R1")
        new = next(c for c in slot["candidates"] if c["player_id"] != slot["player"]["player_id"])
        import pandas as pd
        index = int(pd.read_csv("Rosters/roster_table.csv").set_index("player").loc[new["player_id"], "team"])
        with mock.patch("Game.engine.load_save", return_value={"team": TEAM, "team_index": index}):
            after = self.m.decide({"action": "st", "phase": "PR", "slot": "R1", "player_id": new["player_id"]})["lineup"]["special"]
        got = next(s for s in after["PR"]["slots"] if s["slot"] == "R1")
        self.assertTrue(got["fixed"])
        self.assertEqual(dict(ST.unit(self.m.game.teams[TEAM], "PR"))["R1"].id, new["player_id"])      # celui qui retournera le prochain punt
        back = self.m.decide({"action": "st", "phase": "PR"})["lineup"]["special"]
        self.assertFalse(back["PR"]["custom"])


if __name__ == "__main__":
    unittest.main()
