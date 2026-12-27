"""Schémas de blocage des courses : deux jeux ne se ressemblent pas, les guards passent par le trou, les prises à deux montent au linebacker, l'éditeur bloque vraiment."""
import random
import unittest
from itertools import combinations

from FootballEngine import custom_concept as CC, custom_run as CR, plays2d as P, resolve as R, roster, run_schemes as RSC
from FootballEngine.playbook import COVERAGES, DEF_PERSONNEL, OFF_PERSONNEL, RUN_PLAYS
from Game import playbook_view as V

ALIKE = {frozenset(("power", "power_1b"))}          # le même jeu, avec ou sans fullback


class Worlds:
    """Joue des courses en gardant le monde 2D de chacune."""

    def __init__(self):
        teams = ("Patriots", "Chiefs", "Eagles", "Lions")
        self.units = [(R.build_off_unit(roster.load_team(a).fresh(), OFF_PERSONNEL["21"], "run"), R.build_def_unit(roster.load_team(b).fresh(), DEF_PERSONNEL["4-3"]))
                      for a, b in zip(teams, teams[1:] + teams[:1])]

    def run(self, play, n, formation="under_center"):
        seen, front = [], P._scheme_front

        def spy(w, *a):
            seen.append(w)
            return front(w, *a)
        P._scheme_front = spy
        try:
            for i in range(n):
                off, dfn = self.units[i % len(self.units)]
                P.run_2d(off, dfn, play, COVERAGES["cover_3"], None, 70, 70, random.Random(i), formation=formation, record=False)
        finally:
            P._scheme_front = front
        return seen


class Book(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.w = Worlds()

    def test_no_two_runs_look_the_same(self):
        plays = [p for p in RUN_PLAYS if not p.endswith("_right") and not RUN_PLAYS[p].rpo]
        drawn = {p: [r for r in V.diagram(p, "under_center", "21")["routes"] if r["label"] not in ("X", "Z")] for p in plays}
        for a, b in combinations(plays, 2):
            if frozenset((RSC.base(a), RSC.base(b))) not in ALIKE:
                self.assertNotEqual(drawn[a], drawn[b], f"{a} = {b}")

    def test_every_run_says_who_does_what(self):
        for p in RUN_PLAYS:
            d = V.diagram(p)
            told = {x.strip() for labels, _ in d["who"] for x in labels.split(",")}
            self.assertTrue({"LT", "LG", "C", "RG", "RT"} <= told, f"{p}: {told}")

    def test_left_and_right_go_to_their_side(self):
        for p in RUN_PLAYS:
            if p.endswith("_left"):
                left, right = P.G.run_aim(p, 26.0)[0], P.G.run_aim(p[:-5] + "_right", 26.0)[0]
                self.assertGreater(left, 26.0, p)
                self.assertLess(right, 26.0, p)

    def test_the_guard_pulls_through_the_hole(self):
        worlds = self.w.run(RUN_PLAYS["power_left"], 80)
        guards = [next(b for b in w.off if b.label == "RG") for w in worlds]
        through = [(g, w) for g, w in zip(guards, worlds) if g.x > w.los]
        self.assertGreater(len(through), 0.55 * len(worlds))
        for g, w in zip(guards, worlds):
            self.assertLess(abs(g.info["pull_to"] - g.info["hole"]), P.HOLE_REACH + 0.01)

    def test_an_aware_guard_reads_the_hole_better(self):
        self.assertAlmostEqual(P.pull_read(90), 1.0)
        self.assertLess(P.pull_read(50), 0.3)
        for w in self.w.run(RUN_PLAYS["power_left"], 60):
            g = next(b for b in w.off if b.label == "RG")
            if g.info.get("reads") is False:                                      # il n'a pas lu : il va au trou prévu
                self.assertEqual(g.info["pull_to"], g.info["hole"])

    def test_the_text_names_the_side_really_run(self):
        from types import SimpleNamespace as N
        from FootballEngine import render_text
        ev = lambda side: N(type="run", offense_call={"play": "power_left", "strength": side})      # noqa: E731
        self.assertEqual(render_text._ran(ev("left")), "power_left")
        self.assertEqual(render_text._ran(ev("right")), "power_right")              # le TE est à droite : la Power strong part à droite

    def test_a_double_team_sends_one_man_to_the_linebacker(self):
        worlds = self.w.run(RUN_PLAYS["duo_left"], 80)
        left = [b for w in worlds for b in w.off if b.info.get("combo_left")]
        stuck = [b for w in worlds for b in w.off if b.info.get("combo_stay")]
        self.assertGreater(len(left), 40)
        self.assertGreater(len(left), len(stuck))
        self.assertTrue(all(b.info["target"] is None or b.info["target"].group in ("LB", "S", "CB", "DL") for b in left))

    def test_the_read_defender_is_not_blocked(self):
        for w in self.w.run(RUN_PLAYS["read_option_left"], 20, "pistol"):
            lu = next((d for d in w.dfn if d.info.get("kept") is d), None)
            self.assertIsNotNone(lu)
            self.assertFalse(any(p.d is lu and p.t0 < 1.0 for p in w.duels))


class Designer(unittest.TestCase):
    def play(self, scheme, pullers="none", jobs=None, hole="c"):
        d = CC.clean({"kind": "run", "name": "x", "hole": hole, "scheme": scheme, "pullers": pullers, "action": "straight", "carrier": "back", "roles": []})
        return CR.play(d, "concept_x", "left", jobs or {})

    def test_every_scheme_blocks_its_own_way(self):
        made = {s: RSC.custom(self.play(s, "backside_guard").front, "", ("RG",)) for s in CR.SCHEMES}
        for a, b in combinations(made, 2):
            self.assertNotEqual(made[a], made[b], f"{a} = {b}")
        self.assertEqual(set(CR.NOTES), set(CR.SCHEMES))

    def test_kick_out_and_counter(self):
        w = Worlds()
        for play, label in ((self.play("gap_power", "backside_guard", {"FB": "kick"}), "FB"), (self.play("counter_pull", "backside_guard"), "RG")):
            for world in w.run(play, 8):
                man = next(b for b in world.off if b.label == label)
                self.assertEqual(man.info.get("kick"), 1.0)

    def test_advice(self):
        d = CC.clean({"kind": "run", "name": "x", "hole": "b", "scheme": "counter_pull", "pullers": "none", "action": "straight", "carrier": "back", "roles": []})
        self.assertTrue(CR.advice(d))


if __name__ == "__main__":
    unittest.main()
