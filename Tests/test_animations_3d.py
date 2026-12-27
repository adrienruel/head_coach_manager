"""Animations du moteur 3D : la trace dit vrai dès le snap, et un contrôleur rejoue des actions dans le navigateur (Tests/animation_audit.js) pour relever les gestes impossibles."""
import collections
import http.server
import json
import math
import os
import random
import re
import subprocess
import sys
import threading
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import playbook as PB, plays2d as P, resolve as R, returns2d as RT, roster, scenes2d as SC, special_teams as ST, view2d  # noqa: E402
from FootballEngine.ai import DefCall, OffCall  # noqa: E402
from FootballEngine.game import simulate_game  # noqa: E402
from Tests.test_ui_smoke import BROWSERS  # noqa: E402


def at(t, i, f):
    return t["frames"][f][2 * i] / t["scale"], t["frames"][f][2 * i + 1] / t["scale"]


class Trace(unittest.TestCase):
    def setUp(self):
        self.a, self.b = roster.load_team("Bears").fresh(), roster.load_team("Chiefs").fresh()

    def units(self, kind):
        return R.build_off_unit(self.a, PB.OFF_PERSONNEL["11"], kind), R.build_def_unit(self.b, PB.DEF_PERSONNEL["nickel"])

    def run_play(self, play, seed, **kw):
        off, dfn = self.units("run")
        return P.run_2d(off, dfn, PB.RUN_PLAYS[play], PB.COVERAGES["cover_3"], (None, None), 70, 70, random.Random(seed), **{"formation": "shotgun", **kw}).trace

    def test_the_first_image_is_the_snap(self):
        for seed in range(5):
            t = self.run_play("inside_center", seed)
            self.assertEqual(t["ball"][0][2], 0)                                  # au sol, sous le centre
            c = next(i for i, p in enumerate(t["players"]) if p["label"] == "C")
            self.assertLess(math.dist(at(t, c, 0), (t["ball"][0][0] / t["scale"], t["ball"][0][1] / t["scale"])), 1.2)
            hand = next((m for m in t["marks"] if m["type"] == "handoff"), None)
            if hand:                                                              # au moment de la remise, le ballon arrive sur le back
                k, i = round(hand["t"] / t["dt"]), next(i for i, p in enumerate(t["players"]) if p["id"] == hand["player"])
                bx = [v / t["scale"] for v in t["ball"][k][:2]]
                self.assertLess(math.dist(at(t, i, k), bx), 0.3)
                self.assertGreater(math.dist(at(t, i, k - 1), [v / t["scale"] for v in t["ball"][k - 1][:2]]), 0.3)

    def test_a_sweep_runner_runs_to_his_spot_before_the_snap(self):
        for play in ("reverse", "jet_sweep_left"):
            t = self.run_play(play, 3)
            pre = t["presnap"]
            top = max(math.dist(q[2 * i:2 * i + 2], r[2 * i:2 * i + 2]) for q, r in zip(pre + [t["frames"][0]], pre[1:] + [t["frames"][0]]) for i in range(11)) / t["scale"] / 0.3
            self.assertLess(top, 11.0, play)
            self.assertEqual(pre[-1], t["frames"][0])

    def test_a_flag_falls_on_the_alignment_already_shown(self):
        off, dfn = self.units("pass")
        ctx = (OffCall("11", "pass", "slant", None, "trips"), "trips", off, dfn, DefCall("nickel", "cover_2"))
        t = SC.penalty(self.a, self.b, 40.0, 26.65, True, -5, (1,), ctx)
        look = P.presnap_look(off, dfn, "trips", "cover_2", PB.BLITZES["none"], False, 40.0, 26.65)
        self.assertEqual([p["id"] for p in t["players"]], [p["id"] for p in look["players"]])
        self.assertEqual(t["frames"][0], look["frames"][0])

    def test_the_second_returner_is_there_and_blocks(self):
        met = 0
        for seed in range(30):
            t = RT.kickoff_return(self.a, self.b, self.b.best("K"), random.Random(seed)).trace
            i = next(k for k, p in enumerate(t["players"]) if p["label"] == "R2")
            self.assertEqual(t["players"][i]["id"], dict(ST.unit(self.a, "KR"))["R2"].id)
            self.assertEqual(len({p["id"] for p in t["players"]}), 22)
            met += min(math.dist(at(t, i, f), at(t, j, f)) for f in range(len(t["frames"])) for j, p in enumerate(t["players"]) if p["team"] == "D") < 1.4
        self.assertGreater(met, 8)


class Browser(unittest.TestCase):
    """Les gestes ajoutés par le rendu. Demande un navigateur (Chrome, Edge) avec WebGL ; sauté sinon."""

    @classmethod
    def setUpClass(cls):
        exe = next((b for b in BROWSERS if os.path.exists(b)), None)
        if not exe:
            raise unittest.SkipTest("no browser")
        plays, kits = [], {}
        for seed, (h, a) in enumerate((("Ravens", "Chiefs"), ("Eagles", "Bills"))):
            r = simulate_game(roster.load_team(h), roster.load_team(a), seed=40 + seed, engine="2d")
            kits.update(view2d.payload(r)["kits"])
            plays += [view2d.play_view(e) for e in r.events if e.trace][::3]
        cls.n = len(plays)
        with open("Tests/animation_audit.js", "rb") as f:
            audit = f.read()
        page = ("<!DOCTYPE html><meta charset=utf-8><body><div id=bx style='position:fixed;inset:0'></div><script>const esc=x=>String(x);</script>"
                "<script src=/static/js/replay_extras.js></script><script src=/static/js/replay_moves.js></script><script src=/static/js/replay_scenes.js></script><script src=/static/js/replay_crowd.js></script><script src=/static/js/replay_director.js></script><script src=/static/js/replay_weather.js></script><script src=/static/js/replay3d_stage.js></script><script src=/static/js/replay3d.js></script><script src=/audit.js></script>"
                "<script>fetch('/data').then(r=>r.json()).then(async D=>{const o=document.createElement('pre');o.id='out';try{const ok=await R3D.load();R3D.kits=D.kits;R3D.quality.set(3);"
                "o.textContent=ok?'AUDIT'+JSON.stringify(D.plays.flatMap(p=>{R3D.home=p.offense;R3D.away=p.defense;return AUD(p,D.kits).map(e=>[e.k,p.text,e.t,e.who,e.v])}))+'END':'NOGL'}"
                "catch(e){o.textContent='ERROR '+e.stack}document.body.append(o)})</script>")
        files = {"/": (page.encode(), "text/html"), "/data": (json.dumps({"plays": plays, "kits": kits}).encode(), "application/json"),
                 "/audit.js": (audit, "text/javascript")}

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                body, kind = files.get(self.path, (None, "text/javascript"))
                path = os.path.join("Game", "ui", self.path.replace("/static/", "", 1))
                if body is None and ".." not in path and os.path.isfile(path):
                    with open(path, "rb") as f:
                        body = f.read()
                self.send_response(200 if body is not None else 404)
                self.send_header("Content-Type", kind + "; charset=utf-8")
                self.end_headers()
                self.wfile.write(body or b"")

            def log_message(self, *a):
                pass
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            out = subprocess.run([exe, "--headless=new", "--no-sandbox", "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist", "--window-size=560,400",
                                  "--virtual-time-budget=600000", "--dump-dom", f"http://127.0.0.1:{srv.server_address[1]}/"], capture_output=True, text=True, encoding="utf-8", timeout=280).stdout
        finally:
            srv.shutdown()
            srv.server_close()
        if ">NOGL<" in out:
            raise unittest.SkipTest("no WebGL")
        found = re.search(r">AUDIT(.*?)END<", out, re.S)
        if not found:
            raise AssertionError("no audit result: " + out[-600:])
        cls.seen = collections.defaultdict(dict)
        for k, text, t, who, v in json.loads(found.group(1).replace("&gt;", ">").replace("&lt;", "<").replace("&amp;", "&")):
            cls.seen[k].setdefault(text, (t, who, v))

    def few(self, kind, share):
        bad = self.seen.get(kind, {})
        self.assertLessEqual(len(bad), max(1, share * self.n), f"{kind}: {list(bad.items())[:5]}")

    def test_nobody_jumps_or_spins_in_one_image(self):
        self.few("saut", 0.0)
        self.few("pivot", 0.0)

    def test_everybody_faces_the_opponent_before_the_snap(self):
        self.few("mal-tourné", 0.01)

    def test_the_ball_stays_in_the_hands(self):
        self.few("ballon-tele", 0.0)
        self.few("ballon-saut", 0.04)
        self.few("ballon-loin", 0.02)

    def test_bodies_do_not_cross_and_nobody_runs_backwards(self):
        self.few("imbriqués", 0.06)
        self.few("moonwalk", 0.02)


if __name__ == "__main__":
    unittest.main()
