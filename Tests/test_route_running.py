"""Le route running se joue à la cassure : la feinte, les appuis, la fenêtre qui se referme, l'espace en zone et les routes à lecture (plays2d)."""
import os
import re
import sys
import unittest
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import geometry as G, play_lab as L, plays2d as P, resolve as R  # noqa: E402
from FootballEngine.roster import Player  # noqa: E402


def body(position="WR", side="O", x=25.0, y=26.0, **a):
    base = {"route running": 84, "speed": 85, "agility": 75, "size": 80, "awareness": 78, "man_coverage": 83, "zone_coverage": 83}
    return P.Body(Player("p", "p", position, 85, {**base, **a}, ""), side, "Z", position, x, y)


def run(route, rr, steps=45):
    b = body(**{"route running": rr})
    b.state, b.wp = "route", 0
    b.route, b.settle = G.route_points(route, b.x, b.y, 1)
    path = []
    for k in range(1, steps):
        P._route_step(b, k * P.DT)
        path.append((b.x - 25.0, b.y - 26.0))
    return b, path


class TheBreak(unittest.TestCase):
    def duel(self, rr, cover, t=0.3):
        r, d = body(**{"route running": rr}), body("CB", "D", man_coverage=cover, awareness=cover)
        d.job = G.Job("man", r.p)
        r.info["broke"] = 1.0
        return P._sold(r, d, 1.0 + t), P._trail(r, d, 2.2, 0.3)

    def test_a_good_route_runner_sells_it_and_a_bad_one_gives_it_away(self):
        self.assertGreater(self.duel(97, 80)[0], 0.15)
        self.assertLess(self.duel(65, 88)[0], -0.15)
        self.assertGreater(self.duel(90, 70)[0], self.duel(90, 95)[0])                    # et le corner compte
        self.assertEqual(self.duel(97, 80, t=5.0)[0], 0.0)                                # l'avantage ne dure pas

    def test_the_window_closes_faster_on_a_bad_route_runner(self):
        self.assertLess(self.duel(65, 85)[1], self.duel(97, 85)[1])

    def test_an_out_goes_to_the_sideline_and_never_back_to_the_line(self):
        for rr in (65, 84, 97):
            _, path = run("out", rr)
            deep = max(x for x, _ in path)
            self.assertGreater(path[-1][0], deep - 3.0, rr)
            self.assertGreater(abs(path[-1][1]), 12.0, rr)

    def test_the_stem_is_the_same_for_everyone(self):
        good, bad = run("dig", 97)[1], run("dig", 65)[1]
        self.assertEqual(good[:12], bad[:12])


class OptionRoutes(unittest.TestCase):
    def reads(self, delta):
        seen, build, mark = [], R.build_off_unit, P.World.mark

        def shifted(*a, **k):
            u = build(*a, **k)
            for p in {id(p): p for p in u.everyone()}.values():
                p.a = {**p.a, "route running": max(25.0, min(99.0, p.a.get("route running", 40.0) + delta))}
            return u

        def spy(w, kind, **k):
            if kind == "option_read":
                seen.append(k["ok"])
            return mark(w, kind, **k)
        R.build_off_unit, P.World.mark = shifted, spy
        try:
            L.sample("y_option", ("cover_3", "none"), 120, seed=5, drill=L.READY)
        finally:
            R.build_off_unit, P.World.mark = build, mark
        return sum(seen) / max(1, len(seen)), len(seen)

    def test_a_better_route_runner_reads_it_right_more_often(self):
        (good, n), (bad, m) = self.reads(15), self.reads(-20)
        self.assertGreater(min(n, m), 20)
        self.assertGreater(good, bad + 0.1)


    def test_the_diagram_shows_every_branch_and_the_engine_runs_one_of_them(self):
        from Game import playbook_view as V
        route = next(r for r in V.diagram("y_option", "shotgun", "11")["routes"] if r.get("route") == "y_opt")
        self.assertEqual(len(route["options"]), 3)
        self.assertEqual(sorted(b["settle"] for b in route["options"]), [False, False, True])
        self.assertEqual(V.diagram("curl", "shotgun", "11")["routes"][0].get("options", []), [])
        for kind in set(G.OPTION_ROUTES.values()):
            self.assertGreaterEqual(len(G.option_branches(kind, 30.0, 12.0, 26.0)), 2)


class Constants(unittest.TestCase):
    def test_no_constant_of_the_engine_is_defined_twice(self):
        """Une constante redéfinie plus bas dans le fichier remplace la première partout, sans erreur : c'est arrivé trois fois."""
        for name in ("plays2d", "resolve", "geometry", "game", "ai"):
            with open(os.path.join("FootballEngine", name + ".py"), encoding="utf-8") as f:
                lines = re.findall(r"^([A-Z][A-Z0-9_]*(?:, [A-Z][A-Z0-9_]*)*) = ", f.read(), re.M)
            twice = [k for k, n in Counter(x for l in lines for x in l.split(", ")).items() if n > 1]
            self.assertEqual(twice, [], name)


if __name__ == "__main__":
    unittest.main()
