"""Pénalités montrées pendant l'action (fouls2d) et substitutions par package ou en plein match (substitutions, live_match)."""
import glob
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import fouls2d as F, game as GM, playbook as PB, resolve as R, roster, substitutions as SUB, team_settings as TS, view2d  # noqa: E402
from Game import live_match as LM  # noqa: E402


def play(seed, traces=True, packs=None):
    a, b = roster.load_team("Bears"), roster.load_team("Chiefs")
    g = GM.Game(a, b, seed=seed, engine="2d", keep_traces=traces)
    if packs:
        g.teams["Bears"].packages = packs
    return g, g.play()


class Fouls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pens = [e for s in range(6) for e in play(s)[1].events if e.type == "penalty"]

    def test_a_ten_yard_foul_on_the_offense_is_seen_during_a_real_play(self):
        live = [e for e in self.pens if any(f in e.flags for f in ("foul_holding", "foul_opi"))]
        self.assertGreater(len(live), 4)
        shown = [e for e in live if e.trace["scene"] == "foul"]
        self.assertGreater(len(shown) / len(live), 0.85)
        for e in shown:
            t = e.trace
            foul, flag = (next(m for m in t["marks"] if m["type"] == k) for k in ("foul", "flag"))
            self.assertTrue(0 < foul["t"] <= flag["t"] <= (len(t["frames"]) - 1) * t["dt"] + 1e-6)
            pos = {p["id"]: p for p in t["players"]}
            self.assertEqual((pos[foul["player"]]["team"], pos[foul["on"]]["team"]), ("O", "D"))
            self.assertTrue(-10 <= e.yards < 0 or e.situation.yard_line <= 1)          # sur sa ligne de 1, il n'y a plus rien à reculer
            self.assertIn(pos[foul["player"]]["name"].replace("  ", " "), view2d.play_view(e)["text"])

    def test_the_two_players_of_a_holding_stay_together(self):
        for e in self.pens:
            if "foul_holding" not in e.flags or e.trace["scene"] != "foul":
                continue
            t, f = e.trace, next(m for m in e.trace["marks"] if m["type"] == "foul")
            ids = [p["id"] for p in t["players"]]
            a, b, k = ids.index(f["player"]), ids.index(f["on"]), min(int(round(f["t"] / t["dt"])) + 2, len(t["frames"]) - 1)          # l'action peut finir juste après
            fr = t["frames"][k]
            self.assertLess(((fr[2 * a] - fr[2 * b]) ** 2 + (fr[2 * a + 1] - fr[2 * b + 1]) ** 2) ** 0.5 / t["scale"], 1.3)

    def test_every_penalty_has_a_name_that_fits_its_yards(self):
        for e in self.pens:
            v = view2d.play_view(e)
            self.assertIn(v["foul"]["id"], (*F.NAMES, "delay_of_game"))


class Packages(unittest.TestCase):
    def setUp(self):
        self.t = roster.load_team("Bears").fresh()

    def unit(self, pers="11"):
        return R.build_off_unit(self.t, PB.OFF_PERSONNEL[pers])

    def test_a_player_takes_the_spot_in_his_formation_only(self):
        te = self.t.players["RB"][-1].id
        self.t.packages = {"offense": {"trips": {"WR3": te}}}
        u = self.unit()
        self.assertEqual(SUB.apply(self.t, u, "offense", "11", "trips"), ["WR3"])
        self.assertEqual(u.wrs[2].id, te)
        self.assertEqual(len({p.id for p in u.everyone()}), 11)
        self.assertEqual(SUB.apply(self.t, self.unit(), "offense", "11", "shotgun"), [])

    def test_any_position_can_take_any_spot_except_kicking_units(self):
        lb = self.t.players["LB"][0].id
        self.t.packages = {"offense": {"trips": {"TE1": lb}}}
        u = self.unit("12")
        self.assertEqual(SUB.apply(self.t, u, "offense", "12", "trips"), ["TE1"])
        self.assertEqual(u.tes[0].id, lb)
        k = self.t.players["K"][0].id
        self.t.packages = {"offense": {"trips": {"TE1": k}}}
        self.assertEqual(SUB.apply(self.t, self.unit("12"), "offense", "12", "trips"), [])

    def test_a_player_already_on_the_field_swaps_places(self):
        u = self.unit()
        a, b = u.wrs[0].id, u.wrs[1].id
        self.t.packages = {"offense": {"p:11": {"WR1": b}}}
        SUB.apply(self.t, u, "offense", "11")
        self.assertEqual([p.id for p in u.wrs[:2]], [b, a])

    def test_an_injured_player_stays_on_the_bench(self):
        cb = self.t.players["CB"][3]
        cb.out = True
        self.t.packages = {"defense": {"p:nickel": {"CB1": cb.id}}}
        self.assertEqual(SUB.apply(self.t, R.build_def_unit(self.t, PB.DEF_PERSONNEL["nickel"]), "defense", "nickel"), [])

    def test_a_bad_setting_is_refused(self):
        for bad in ({"offense": {"nope": {"WR1": "x"}}}, {"offense": {"p:22": {"WR3": "x"}}}, {"offense": {"p:11": {"WR1": "x", "WR2": "x"}}}):
            with self.assertRaises(ValueError):
                SUB.clean(bad)

    def test_the_package_plays_in_a_real_game(self):
        lt = roster.load_team("Bears").players["OL"][6].id
        packs = {"offense": {k: {"LT": lt} for k in SUB.keys("offense") if k.startswith("p:")}}
        g, r = play(3, packs=packs)
        snaps = [e for e in r.events if e.type in ("run", "pass", "sack") and e.situation.offense == "Bears"]
        self.assertGreater(sum(lt in e.on_field["offense"] for e in snaps) / len(snaps), 0.9)


class LiveLineup(unittest.TestCase):
    def setUp(self):
        self.old, self.had = json.dumps(TS.get("Bears")), os.path.exists(TS.PATH)
        self.m = LM.LiveMatch({"year": 2026, "team": "Bears", "mode": "hc", "phase": "season", "week": 1}, {"week": 1, "game_id": "LINEUP", "home": "Bears", "away": "Chiefs"}, real=True)
        with self.m.cond:
            self.m.cond.wait_for(lambda: self.m.pending is not None, timeout=30)

    def tearDown(self):
        self.m.decide({"action": "auto_rest"})
        self.m.thread.join(timeout=60)
        for f in glob.glob("Games/2026/GameLogs/LINEUP_*"):
            os.remove(f)
        TS.update("Bears", {"packages": json.loads(self.old).get("packages")})
        if not self.had:
            os.remove(TS.PATH)

    def test_skip_to_stops_at_the_moment_asked(self):
        self.assertEqual(len(self.m.game.events) > 40, False)
        l = self.m.decide({"action": "skip_to", "to": "drive"})
        self.assertTrue(any(e.type in ("punt", "field_goal", "kickoff") or e.turnover or e.points for e in self.m.game.events[1:]))
        l = self.m.decide({"action": "skip_to", "to": "red_zone"})
        self.assertTrue(l["finished"] or self.m.game.yard >= 80)
        l = self.m.decide({"action": "skip_to", "to": "half"})
        self.assertTrue(l["pending"]["kind"].startswith("halftime") or l["quarter"] == 3)
        self.assertNotIn("half", {s["id"] for s in self.m.skips()} if l["quarter"] > 2 else set())
        l = self.m.decide({"action": "skip_to", "to": "fourth_quarter"})
        self.assertEqual(l["quarter"], 4)
        with self.assertRaises(ValueError):
            self.m.decide({"action": "skip_to", "to": "half"})
        self.assertTrue(self.m.decide({"action": "skip_to", "to": "end"})["finished"])

    def test_depth_and_packages_change_during_the_game(self):
        before = self.m.pending["id"]
        l = self.m.decide({"action": "lineup"})["lineup"]
        ids = [p["id"] for p in l["sides"]["offense"]["positions"]["WR"]]
        new = ids[1:2] + ids[:1] + ids[2:]
        out = self.m.decide({"action": "depth", "position": "WR", "order": new})
        self.assertEqual([p["id"] for p in out["lineup"]["sides"]["offense"]["positions"]["WR"]], new)
        self.assertEqual(out["pending"]["id"], before)                             # la décision en cours reste ouverte
        out = self.m.decide({"action": "package", "side": "offense", "key": "trips", "slot": "WR3", "player_id": ids[-1]})
        self.assertEqual(out["lineup"]["sides"]["offense"]["set"], {"trips": {"WR3": ids[-1]}})
        out = self.m.decide({"action": "package", "side": "offense", "key": "trips", "slot": "WR3", "player_id": None})
        self.assertEqual(out["lineup"]["sides"]["offense"]["set"], {})
        with self.assertRaises(ValueError):
            self.m.decide({"action": "depth", "position": "WR", "order": ids[:3]})

    def test_audibles_change_in_the_middle_of_a_game(self):
        a = self.m.decide({"action": "lineup"})["lineup"]["audibles"]
        rows = [{"trigger": "blitz", "kind": "pass", "play": "slant"}]
        out = self.m.decide({"action": "audibles", "side": "offense", "rows": rows})["lineup"]["audibles"]
        self.assertEqual([(r["trigger"], r["play"]) for r in out["offense"]], [("blitz", "slant")])
        self.assertEqual(out["defense"], a["defense"])                      # l'autre côté ne bouge pas
        self.assertEqual(self.m.game._audible_sheet(self.m.game.teams["Bears"], "offense"), rows)
        with self.assertRaises(ValueError):
            self.m.decide({"action": "audibles", "side": "offense", "rows": rows * 8})
        with self.assertRaises(ValueError):
            self.m.decide({"action": "audibles", "side": "defense", "rows": [{"trigger": "run", "coverage": "nope"}]})


if __name__ == "__main__":
    unittest.main()
