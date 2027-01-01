"""Routes à lecture (option, seam_option) : le receveur choisit la fin de sa route selon le défenseur qu'il lit.
    python -m unittest Tests.test_option_routes -v
"""
import os
import sys
import unittest
from statistics import mean
from types import SimpleNamespace

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import assignments as AS, custom_concept as CC, custom_play as CP, geometry as G, play_lab as LAB, plays2d as P2  # noqa: E402


def spot(x, y, group, route=None):
    return SimpleNamespace(x=x, y=y, group=group, p=SimpleNamespace(id="wr", mix=lambda **w: 81.0, a={}, position="WR", mastery={"y_option": 55.0}), state="route", wp=1, route=[(x, y)], settle=False, info={"route": route} if route else {},
                           dist=lambda o, s=None: 0.0)


class World:
    def __init__(self, defenders, ball_y=26.5, right=True):
        self.ball_y, self.dfn, self.t, self.seen, self.play = ball_y, defenders, 1.0, [], "y_option"
        self.rng = SimpleNamespace(random=lambda: 0.0 if right else 1.0)          # il lit juste, ou il se trompe

    def mark(self, kind, **kw):
        self.seen.append((kind, kw))


def d(x, y, group="CB"):
    return SimpleNamespace(x=x, y=y, group=group, dist=lambda o, x=x, y=y: ((x - o.x) ** 2 + (y - o.y) ** 2) ** 0.5)


class Read(unittest.TestCase):
    def test_routes_are_offered_and_learned(self):
        self.assertIn("option", CC.routes())
        self.assertIn("seam_option", CC.routes())
        self.assertEqual(AS.nearest_route("option"), "option")

    def test_leverage_decides_the_break(self):
        for lat, expected in ((3.0, "out"), (-3.0, "in"), (0.0, "sit")):          # défenseur à l'intérieur (+), à l'extérieur (-), tête à tête
            b = spot(105.0, 10.0, "WR", "option")
            P2._option_read(World([d(108.0, 10.0 + lat * 1.0, "CB")]), b)
            end = b.route[-1]
            if expected == "out":
                self.assertLess(end[1], 10.0)
            elif expected == "in":
                self.assertGreater(end[1], 10.0)
            else:
                self.assertTrue(b.settle)
        self.assertTrue(b.info["read_done"])

    def test_fade_or_comeback_depending_on_the_corner(self):
        cushion = spot(70.0, 4.0, "WR", "fade_option")
        P2._option_read(World([d(75.0, 4.5, "CB")]), cushion)                 # corner à 5 yards devant : comeback
        self.assertTrue(cushion.settle)
        self.assertLess(cushion.route[-1][0], 75.0)
        tight = spot(70.0, 4.0, "WR", "fade_option")
        P2._option_read(World([d(70.5, 4.5, "CB")]), tight)                   # corner collé : fade
        self.assertFalse(tight.settle)
        self.assertGreater(tight.route[-1][0], 85.0)
        self.assertIn("fade_option", CC.routes())

    def test_a_wrong_read_runs_into_the_coverage(self):
        b, w = spot(105.0, 10.0, "WR", "option"), World([d(108.0, 13.0)], right=False)          # défenseur à l'intérieur : il aurait fallu sortir
        P2._option_read(w, b)
        self.assertGreater(b.route[-1][1], 10.0)
        self.assertEqual(w.seen, [("option_read", {"player": "wr", "ok": False})])

    def test_one_read_only(self):
        b = spot(105.0, 10.0, "WR", "option")
        w = World([d(108.0, 13.0)])
        P2._option_read(w, b)
        n = len(b.route)
        P2._option_read(w, b)
        self.assertEqual(len(b.route), n)

    def test_seam_stays_when_nobody_is_over_the_top_and_sits_when_a_safety_is(self):
        free = spot(70.0, 20.0, "TE", "seam_option")
        P2._option_read(World([d(75.0, 40.0, "S")]), free)
        self.assertGreater(free.route[-1][0], 85.0)
        self.assertFalse(free.settle)
        covered = spot(70.0, 20.0, "TE", "seam_option")
        P2._option_read(World([d(80.0, 22.0, "S")]), covered)
        self.assertTrue(covered.settle)
        self.assertLess(covered.route[-1][0], 75.0)

    def test_the_quarterback_sees_the_defender_he_reads_from_the_pistol(self):
        """Le back part derrière lui : le QB s'écarte et le laisse passer entre eux, il ne tourne pas le dos au défenseur lu."""
        import math
        import random
        from FootballEngine import playbook as PB, resolve as R, roster
        a, b = roster.load_team("Bears").fresh(), roster.load_team("Chiefs").fresh()
        seen, mark = [], P2.World.mark

        def spy(w, kind, **kw):
            if kind == "read":
                w.read_man = next(x for x in w.dfn if x.p.id == kw["player"])
            if kind in ("handoff", "fake") and not hasattr(w, "angle"):
                qb, back = next(x for x in w.off if x.group == "QB"), next(x for x in w.off if x.p.id == kw["player"])
                u, v = (math.atan2(q.y - qb.y, q.x - qb.x) for q in (back, w.read_man))
                w.angle = abs(math.degrees((u - v + math.pi) % (2 * math.pi) - math.pi))
                seen.append(w.angle)
            return mark(w, kind, **kw)
        P2.World.mark = spy
        try:
            for s in range(10):
                P2.run_2d(R.build_off_unit(a, PB.OFF_PERSONNEL["11"], "run"), R.build_def_unit(b, PB.DEF_PERSONNEL["nickel"]), PB.RUN_PLAYS["read_option_left"], PB.COVERAGES["cover_3"],
                          (None, None), 70, 70, random.Random(s), formation="pistol", record=False)
        finally:
            P2.World.mark = mark
        self.assertLess(mean(seen), 115.0)                                          # 141 degrés avant : dans son dos

    def test_a_custom_concept_with_option_routes_plays(self):
        def play(routes):
            c = CC.clean({"name": "Reads", "roles": [{"who": "n1", "route": routes[0]}, {"who": "n2", "route": routes[1]}, {"who": "back", "route": "flat"}]})
            cp = CP.from_dict({"play": "short", "personnel": "11", "snap": "shotgun", "side": "left", "concept": c, "changes": {},
                               "spots": [[s.label, s.group, s.dx, s.dy] for s in CP.from_formation("shotgun", "11")]})
            self.assertEqual(CP.build(cp).errors, [])
            return {cov: mean(LAB.sample(cp.play, (cov, "none"), 60, custom=cp)) for cov in ("cover_3", "cover_2", "man")}
        reads, fixed = play(("fade_option", "seam_option")), play(("fade", "seam"))
        for cov, y in reads.items():
            self.assertGreater(y, -1.0, cov)
        print("\n  option routes :", {k: round(v, 1) for k, v in reads.items()}, " fixed routes :", {k: round(v, 1) for k, v in fixed.items()})


if __name__ == "__main__":
    unittest.main()
