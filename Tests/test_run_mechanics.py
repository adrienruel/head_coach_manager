"""Mécanismes de la course en 2D : prises à deux des zones, clés des linebackers, ailier face à un down block, bord des courses larges, lecture du back."""
import math
import random
import statistics
import unittest
from types import SimpleNamespace as N

from FootballEngine import fouls2d as F, plays2d as P, resolve as R, roster, schemes as SCH
from FootballEngine.sim2d import Body
from FootballEngine.playbook import COVERAGES, DEF_PERSONNEL, OFF_PERSONNEL, RUN_PLAYS

TEAMS = ("Patriots", "Chiefs", "Eagles", "Lions")


def runs(play, n, edge="squeeze", formation="under_center", record=False, personnel="12", front=None):
    """Les mondes 2D de n courses, avec leur résultat."""
    seen, out, made = [], [], P.World.__init__

    def spy(w, *a, **k):
        seen.append(w)
        made(w, *a, **k)
    units = [(R.build_off_unit(roster.load_team(a).fresh(), OFF_PERSONNEL[personnel], "run"), R.build_def_unit(roster.load_team(b).fresh(), DEF_PERSONNEL["4-3"]))
             for a, b in zip(TEAMS, TEAMS[1:] + TEAMS[:1])]
    P.World.__init__ = spy
    try:
        for i in range(n):
            off, dfn = units[i % len(units)]
            dfn.edge, dfn.front = edge, front or dfn.front
            out.append(P.run_2d(off, dfn, RUN_PLAYS[play], COVERAGES["cover_3"], None, 70, 70, random.Random(i), formation=formation, record=record))
    finally:
        P.World.__init__ = made
    return seen, out


class DoubleTeams(unittest.TestCase):
    def test_inside_zone_doubles_a_lineman(self):
        worlds, _ = runs("inside_left", 60)
        two = [w for w in worlds if any(p.d.group == "DL" for _, _, _, _, p in w.helps)]
        self.assertGreater(len(two), 0.5 * len(worlds))

    def test_the_replay_shows_both_blockers(self):
        _, out = runs("inside_left", 12, record=True)
        shared = 0
        for r in out:
            men = {}
            for b, d, *_ in r.trace["duels"]:
                men.setdefault(d, set()).add(b)
            shared += any(len(v) > 1 for v in men.values())
        self.assertGreater(shared, 4)


class LinebackerKeys(unittest.TestCase):
    def look(self, awareness, pull=0.0, vy=0.0):
        """Un back à cinq yards de la ligne, un guard qui tire (pull : de combien, vers la gauche si positif) : où le linebacker croit-il que ça va, et à quelle allure part-il ?"""
        back = N(x=25.0, y=26.0, vx=2.0, vy=vy)
        guard = N(group="OL", y=26.0 + pull, y0=26.0, info={"pull_to": 30.0} if pull else {})
        backer = N(x=34.5, y=26.0, info={"beat": 1.0, "wrong": 0.0}, attr=lambda k: awareness, dist=lambda o: 9.5)
        return P._keys(N(trail={}, off=[guard], flow=[]), backer, back, None, 0.5, 0.6, 30.0), backer.info

    def test_an_aware_backer_goes_with_the_puller(self):
        aware, raw = self.look(95, pull=2.0)[0].y, self.look(60, pull=2.0)[0].y
        self.assertGreater(aware, raw + 0.5)
        self.assertAlmostEqual(self.look(95)[0].y, 26.0)

    def test_a_back_and_a_puller_going_opposite_ways_slow_him_down(self):
        same, against = self.look(75, pull=2.0, vy=3.0)[1], self.look(75, pull=2.0, vy=-3.0)[1]
        self.assertLess(against["pace"], same["pace"])
        self.assertFalse(against["press"])


class Edges(unittest.TestCase):
    def test_the_philosophy_says_how_the_end_plays_a_down_block(self):
        self.assertEqual({SCH.edge_of(s) for s in SCH.SPILL_SCHEMES}, {"spill"})
        self.assertEqual(SCH.edge_of("4-3 Under"), "squeeze")
        self.assertTrue(set(SCH.SPILL_SCHEMES) <= set(SCH.DEFENSE_SCHEMES))

    def test_spilling_ends_send_the_back_outside(self):
        width = {}
        for edge in ("spill", "squeeze"):
            worlds, out = runs("power_left", 160, edge, record=True, personnel="21")
            width[edge] = []
            for w, r in zip(worlds, out):
                if any(d.info.get("wise") for d in w.dfn):
                    t = r.trace
                    width[edge].append(max(b[1] for b in t["ball"]) / t["scale"] - t["ball_y"])
        self.assertGreater(min(map(len, width.values())), 15)
        self.assertGreater(statistics.mean(width["spill"]), statistics.mean(width["squeeze"]) + 0.5)

    def test_the_end_keeps_the_edge_of_a_wide_run(self):
        """Un ailier qui tient son bord ne monte pas dans le champ arrière : une seconde après le snap, il est encore près de la ligne."""
        worlds, out = runs("outside_left", 60, record=True)
        depth = []
        for w, r in zip(worlds, out):
            t, ids = r.trace, [p["id"] for p in r.trace["players"]]
            for d in w.dfn:
                if d.info.get("sets"):
                    depth.append(t["frames"][min(len(t["frames"]) - 1, round(1.0 / t["dt"]))][2 * ids.index(d.p.id)] / t["scale"] - w.los)
        self.assertGreater(len(depth), 30)
        self.assertGreater(statistics.quantiles(depth, n=10)[0], -2.0)


class Exchange(unittest.TestCase):
    """La remise se fait au contact ; plus loin, c'est un pitch et le ballon vole."""

    def test_the_ball_never_jumps_from_the_quarterback_to_the_back(self):
        for play, formation in (("inside_left", "under_center"), ("outside_left", "under_center"), ("outside_left", "shotgun"), ("counter_left", "shotgun"),
                                ("power_right", "doubles"), ("toss_left", "under_center"), ("speed_option_left", "shotgun")):
            for r in runs(play, 12, formation=formation, record=True)[1]:
                t = r.trace
                took = next((m["t"] for m in t["marks"] if m["type"] == "handoff"), None)
                if took is None:                                                 # option gardée, remise jamais faite
                    continue
                k = round(took / t["dt"])
                ball = [(b[0] / t["scale"], b[1] / t["scale"]) for b in t["ball"][max(2, k - 4):k + 3]]
                self.assertLess(max(math.dist(a, b) for a, b in zip(ball, ball[1:])), 2.4, (play, formation))

    def test_a_shotgun_run_to_the_side_of_the_back_is_a_pitch(self):
        for play in ("outside_left", "outside_right"):
            side = 1 if play.endswith("left") else -1
            for w, r in zip(*runs(play, 10, formation="shotgun", record=True)):
                back = next(b for b in w.off if b.label == "RB")
                self.assertEqual(any(m["type"] == "pitch" for m in r.trace["marks"]), side * (back.y0 - w.ball_y) > 0)


class BuckSweep(unittest.TestCase):
    def test_both_guards_attack_the_alley_and_find_a_man(self):
        """Les deux guards passent la ligne avec le back, le second plus à l'intérieur que le premier ; dans la plupart des actions au moins un bloque."""
        worlds, out = runs("buck_left", 100)
        worlds = [w for w, r in zip(worlds, out) if r.yards > 0]                 # course arrêtée dans le champ arrière : les guards n'ont pas eu le temps de passer la ligne
        self.assertGreater(len(worlds), 55)
        first = [next(b for b in w.off if b.label == "LG") for w in worlds]
        second = [next(b for b in w.off if b.label == "RG") for w in worlds]
        self.assertGreater(sum(b.x > w.los for b, w in zip(first, worlds)), 0.8 * len(worlds))
        self.assertGreater(sum(b.x > w.los - 0.7 for b, w in zip(second, worlds)), 0.5 * len(worlds))          # il arrive à la ligne avec le ballon
        order = [a.info["pull_to"] > b.info["pull_to"] for a, b in zip(first, second) if a.info.get("turned") and b.info.get("turned")]
        self.assertGreater(sum(order), 0.92 * len(order))
        self.assertGreater(sum(any(p.b.label in ("LG", "RG") for p in w.duels) for w in worlds), 0.15 * len(worlds))          # encore au contact à la fin : un bloc ne tient pas toute l action

    def test_a_tackle_nobody_blocks_attacks_the_play(self):
        """Personne sur lui et le lineman d'à côté tire : il part avec lui et se rapproche du ballon, il n'attend pas dans son trou."""
        early, late = [], []
        for f in ("under", "over", "base"):
            for w, r in zip(*runs("buck_right", 60, personnel="11", front=f, record=True)):
                t, ids = r.trace, [p["id"] for p in r.trace["players"]]
                for d in w.dfn:
                    if d.group == "DL" and abs(d.y0 - w.ball_y) < 2.6 and not any(p.d is d for p in w.duels):
                        j = ids.index(d.p.id)
                        gap = [math.dist(t["frames"][k][2 * j:2 * j + 2], t["ball"][k][:2]) / t["scale"] for k in (min(len(t["frames"]) - 1, round(s / t["dt"])) for s in (0.9, 1.6))]
                        early.append(gap[0])
                        late.append(gap[1])
        self.assertGreater(len(late), 5)
        self.assertLess(statistics.mean(late), 2.0)                             # assez près pour plaquer
        self.assertLess(statistics.mean(late), statistics.mean(early))


class BackReads(unittest.TestCase):
    def test_the_back_does_not_always_take_the_same_hole(self):
        """Outside zone : rebond dehors, tout droit ou retour à l'intérieur, selon ce que la ligne lui donne."""
        _, out = runs("outside_left", 120, record=True, personnel="11")
        side = []
        for r in out:
            t = r.trace
            i = next((k for k, b in enumerate(t["ball"]) if k * t["dt"] > 0.6 and b[0] / t["scale"] > t["los"]), None)
            if i is not None:
                side.append(t["ball"][i][1] / t["scale"] - t["ball_y"])
        self.assertGreater(statistics.pstdev(side), 1.5)
        self.assertGreater(max(side) - min(side), 5.0)


class EngagedDefenders(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.worlds, cls.out = [], []
        for play, front in (("inside_left", "over"), ("counter_left", "under"), ("buck_left", "over"), ("outside_left", "under")):
            w, r = runs(play, 60, record=True, front=front, personnel="11")
            cls.worlds += w
            cls.out += r

    def test_a_blocked_defender_slows_the_back_down(self):
        """Encore bloqué, il l'accroche d'un bras : s'il ne le fait pas tomber, le porteur perd de la vitesse et les autres arrivent."""
        after = []
        for r in self.out:
            t, ids = r.trace, [p["id"] for p in r.trace["players"]]
            for m in t["marks"]:
                if m["type"] == "arm":
                    k, c = round(m["t"] / t["dt"]), ids.index(m["on"])
                    if 3 < k < len(t["frames"]) - 3:
                        v = lambda i: math.dist(t["frames"][i][2 * c:2 * c + 2], t["frames"][i + 2][2 * c:2 * c + 2])      # noqa: E731
                        after.append(v(k + 1) / max(1, v(k - 3)))
        self.assertGreater(len(after), 5)
        self.assertLess(statistics.median(after), 0.9)

    def test_a_powerful_back_keeps_more_speed(self):
        backs = [Body(p, "O", "RB", "RB", 0.0, 0.0) for t in TEAMS for p in roster.load_team(t).players["RB"][:3]]
        tackle = Body(roster.load_team("Bears").players["DL"][0], "D", "DT", "DL", 0.0, 0.0)
        backs.sort(key=lambda b: b.p.mix(trucking=.75, size=.25))
        kept = [P._through_arm(b, tackle) for b in backs]
        self.assertEqual(kept, sorted(kept))
        self.assertGreater(kept[-1], kept[0] + 0.1)

    def test_a_beaten_blocker_holds_or_lets_go(self):
        """Le défenseur passe entre son bloqueur et le porteur : le bloqueur s'accroche (res.holds) ou le laisse libre."""
        past = [p for w in self.worlds for p in w.duels if p.past]
        held = [p for p in past if p.grab is not None]
        self.assertGreater(len(held), 5)
        self.assertGreater(len(past), len(held))
        self.assertEqual(sum(len(r.holds) for r in self.out), len(held))

    def test_a_flag_needs_a_real_hold(self):
        clean = [r for r in self.out if not r.holds]
        self.assertFalse(any((F.live(r, "run", random.Random(i), 0.5, 0.0, 70) or ("",))[0] == "holding" for i, r in enumerate(clean)))
        dirty = [r for r in self.out if r.holds]
        called = [r for i, r in enumerate(dirty) if (F.live(r, "run", random.Random(i), 0.5, 0.0, 70) or ("",))[0] == "holding"]
        self.assertGreater(len(called), 0)
        self.assertTrue(all(r.called in r.holds and F.show(r, "holding", "run") == r.called["by"].name for r in called))

    def test_the_same_duel_is_not_played_twice_the_same_way(self):
        edges = {}
        for w in self.worlds[:60]:
            for p in w.duels:
                if p.t0 < 0.6 and p.b.group == "OL":
                    edges.setdefault((id(p.b.p.name), p.b.p.id, p.d.p.id), []).append(p.edge)
        many = [v for v in edges.values() if len(v) >= 8]
        self.assertGreater(len(many), 0)
        self.assertGreater(statistics.mean(statistics.pstdev(v) for v in many), 3.0)


if __name__ == "__main__":
    unittest.main()
