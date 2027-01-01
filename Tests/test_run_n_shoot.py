"""Run n Shoot : le système, ses cinq concepts, et la lecture partagée entre le QB et le receveur.
    python -m unittest Tests.test_run_n_shoot -v
"""
import os
import sys
import unittest
from types import SimpleNamespace

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import geometry as G, pass_reads as PR, play_lab as LAB, playbook as PB, plays2d as P2, schemes as SCH  # noqa: E402
from Tests.test_option_routes import World, d  # noqa: E402

CONCEPTS = ("rns_go", "rns_streak", "rns_switch", "rns_choice", "rns_slide")
NAME = "Run n Shoot"


class System(unittest.TestCase):
    def test_four_receivers_and_no_tight_end(self):
        people = SCH.OFFENSE_SCHEMES[NAME]["personnel"]
        self.assertGreater(people["10"] / sum(people.values()), 0.9)

    def test_it_is_known_everywhere_a_system_is_described(self):
        from Coaches import coach_model
        from FootballEngine import motions
        from Game import coaching, hc_demands, scheme_culture
        for table in (coach_model.OFFENSE_SCHEMES, motions.SCHEME_USE, coaching.SCHEME_POSITIONS, hc_demands.PROFILES, scheme_culture.OFFENSE, SCH.SCHEME_NEEDS):
            self.assertIn(NAME, table)
        with open(os.path.join("Game", "ui", "js", "setup.js"), encoding="utf-8") as f:
            self.assertIn(f'"{NAME}"', f.read())

    def test_most_receivers_read_the_coverage(self):
        for c in CONCEPTS:
            self.assertTrue(P2.supports("pass", c) and c in PB.PASS_CONCEPTS and c in PR.READS, c)
            form, code = LAB._look(c)
            self.assertEqual(code, "10", c)
            core = G.SIDE_CORE[c]
            lanes = (*core["side"], core["far"], core["wide"])
            self.assertGreaterEqual(sum(r in G.OPTION_ROUTES for r in lanes), 3, c)


class SharedRead(unittest.TestCase):
    def way(self, defenders, good=True):
        return P2._option_way(World(defenders), "choice", 70.0, 8.0, good)[0]

    def test_the_choice_follows_the_corner_then_the_safety(self):
        self.assertEqual(self.way([d(75.0, 8.0)]), "out")                                     # coussin
        self.assertEqual(self.way([d(70.5, 8.5), d(80.0, 26.0, "S")]), "go")                  # collé, un safety seul au centre
        self.assertEqual(self.way([d(70.5, 8.5), d(80.0, 12.0, "S"), d(80.0, 41.0, "S")]), "post")      # collé, deux safeties écartés

    def test_a_bad_read_goes_somewhere_else(self):
        for who in ([d(75.0, 8.0)], [d(70.5, 8.5)]):
            self.assertNotEqual(self.way(who), self.way(who, False))

    def test_the_qb_sees_what_the_receiver_sees(self):
        """Avant la lecture, un QB qui voit juste vise la route que le receveur va choisir ; un QB qui se trompe en vise une autre."""
        for right in (True, False):
            r = SimpleNamespace(info={"route": "option"}, route=[(70.0, 10.0)], vmax=9.0, dist_to=lambda x, y: 0.0)
            w = World([d(73.0, 13.0)], right=right)
            seen = P2._guess(w, SimpleNamespace(p={"awareness": 80.0}), r)
            truth = P2._option_way(w, "leverage", 70.0, 10.0, True)[1:]
            self.assertEqual(seen == truth, right)

    def test_once_he_has_read_the_qb_can_throw(self):
        b = SimpleNamespace(info={"route": "switch_read_in", "read_at": 2.0}, x=40.0, x0=30.0, y=20.0, y0=20.0, wp=2, route=[(35.0, 20.0), (39.0, 20.0), (63.0, 20.0)])
        self.assertTrue(PR.ready(b, 2.1, 0.0))


class OnTheField(unittest.TestCase):
    def test_each_concept_gains_like_a_good_play_of_the_book(self):
        for c in CONCEPTS:
            v = [x for cov in ("cover_1", "cover_2", "cover_3", "cover_4") for x in LAB._short(LAB.sample(c, (cov, "none"), 30, seed=3, drill=LAB.READY))]
            self.assertGreater(sum(v) / len(v), 4.5, c)
            self.assertLess(sum(v) / len(v), 15.0, c)


if __name__ == "__main__":
    unittest.main()
