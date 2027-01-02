"""Bloquer puis sortir (chip, delay, sneak), la liste des tracés par ordre alphabétique et leur glossaire."""
import random
import unittest
from dataclasses import replace

from FootballEngine import assignments as AS, custom_concept as CC, geometry as G, play_lab as L, plays2d as P, resolve as R, roster
from FootballEngine.playbook import BLITZES, COVERAGES, DEF_PERSONNEL, OFF_PERSONNEL, PASS_CONCEPTS
from Game import route_glossary as GL


def snap(route, who, i, blitz="green_dog", cover="cover_1"):
    """Une action : (événements, résultat, le corps de celui qui court ce tracé)."""
    form, _ = L._look("stick")
    off = R.build_off_unit(roster.load_team("Patriots").fresh(), OFF_PERSONNEL["11"], "pass")
    dfn = R.build_def_unit(roster.load_team("Ravens").fresh(), DEF_PERSONNEL["nickel"])
    routes = {"X": "go", "Z": "curl", "SL": "dig", "SR": "dig", "Y": "drag", "RB": "checkdown", who: route}
    concept = replace(PASS_CONCEPTS["stick"], id="custom:t", read_labels=(who, "Z", "SL", "SR", "X"))
    AS.register_concept("custom:t", routes.values(), False)
    seen, mark = [], P.World.mark

    def spy(w, kind, **k):
        seen.append((kind, k, w))
        return mark(w, kind, **k)
    P.World.mark = spy
    try:
        r = P.pass_2d(off, dfn, concept, COVERAGES[cover], BLITZES[blitz], None, (None, None), 70, 70, random.Random(i), 60, formation=form, record=False, motion_key=str(i), routes=routes)
    finally:
        P.World.mark = mark
    return seen, r, off


class Routes(unittest.TestCase):
    def test_the_list_is_alphabetical_and_every_route_is_explained(self):
        self.assertEqual(CC.routes(), sorted(CC.routes()))
        self.assertTrue({"chip", "delay", "sneak"} <= set(CC.routes()))
        view = GL.view()
        self.assertEqual({v["id"] for v in view}, set(G.ROUTES))
        self.assertEqual([v["id"] for v in view], sorted(G.ROUTES))
        self.assertTrue(set(GL.TEXT) == set(G.ROUTES) and all(GL.TEXT.values()))

    def test_he_trains_the_route_he_runs_and_his_blocking(self):
        AS.register_concept("custom:chips", ["chip", "go"], False)
        self.assertEqual(set(AS._play_routes("TE", "custom:chips")), {"skill:route:flat", "skill:route:go", "skill:block:pass"})

    def test_he_blocks_first_then_releases_into_his_route(self):
        for who in ("Y", "RB"):
            for route, ran in G.CHIP_ROUTES.items():
                out, targets = 0, 0
                for i in range(25):
                    seen, r, off = snap(route, who, i)
                    me = (off.tes if who == "Y" else off.rbs)[0]
                    gone = [w.body(me) for k, kw, w in seen if k == "slips_out" and kw["player"] == me.id]
                    if gone:
                        out += 1
                        self.assertEqual(gone[0].info["route"], ran)
                        hit = any(k == "chip" and kw["player"] == me.id for k, kw, _ in seen)          # il part dès qu'il a cogné son rusher, sinon après un vrai temps de bloc
                        self.assertGreaterEqual(gone[0].info["slipped"], (0.4 if hit else P.CHIP_T) - 1e-6)
                    targets += r.target is not None and r.target.id == me.id
                self.assertGreater(out, 12, (who, route))
                self.assertGreater(targets, 2, (who, route))

    def test_a_back_gets_past_the_line(self):
        pts, _ = G.route_points("delay", 30.0, 26.0, 1, los=35.0)
        self.assertGreater(pts[-1][0], 37.5)


if __name__ == "__main__":
    unittest.main()
