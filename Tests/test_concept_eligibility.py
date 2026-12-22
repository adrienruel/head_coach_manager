"""Concepts permis par une formation.
    python -m unittest Tests.test_concept_eligibility -v
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import concept_eligibility as CE, concepts as C, geometry as G  # noqa: E402
from FootballEngine.custom_formation import Spot  # noqa: E402


def doubles():
    return [Spot("X", "WR", -0.4, 15.0), Spot("SL", "WR", -1.2, 8.5), Spot("Y", "TE", -1.0, -6.4),
            Spot("Z", "WR", -1.2, -15.0), Spot("RB", "RB", -5.2, -1.8)]


def i_form():      # deux backs, un seul receveur d'un côté
    return [Spot("X", "WR", -0.4, 15.0), Spot("Y", "TE", -1.0, -6.4), Spot("Z", "WR", -1.2, -15.0),
            Spot("RB", "RB", -7.0, 0.0), Spot("FB", "RB", -4.5, 0.0)]


def cores(found, family, play):
    """Les noyaux possibles d'une course du livre (tous côtés)."""
    return [o.core for o in found[family].options if not o.plays or play in o.plays]


class Concepts(unittest.TestCase):
    def test_doubles(self):
        r = CE.eligibility(doubles(), "11", "shotgun")
        self.assertEqual(r["mesh"].options[0].core, {"SL": "drag", "Y": "drag"})
        self.assertEqual([o.side for o in r["smash"].options], ["left", "right"])
        self.assertEqual(r["smash"].options[0].core, {"X": "hitch", "SL": "corner"})
        self.assertEqual([(o.side, o.core) for o in r["stick"].options], [("right", {"Y": "stick", "RB": "flat"})])
        self.assertEqual(r["verticals"].options[0].core, {"X": "go", "Z": "go", "Y": "seam", "SL": "seam"})

    def test_every_concept_has_a_rule(self):
        self.assertEqual(set(C.CONCEPTS), set(CE.RULES))

    def test_one_receiver_on_a_side(self):
        r = CE.eligibility(i_form(), "21", "under_center")
        self.assertEqual([o.side for o in r["smash"].options], ["right"])
        self.assertFalse(r["verticals"].eligible)
        self.assertTrue(r["verticals"].reason)
        self.assertFalse(r["mesh"].eligible)                                   # à gauche, seul X, trop écarté

    def test_runs(self):
        r = CE.eligibility(i_form(), "21", "under_center")
        self.assertEqual(cores(r, "inside_zone", "inside_left"), [{"RB": "carry", "FB": "lead"}])      # le fullback mène : il est dans le noyau
        self.assertEqual(cores(r, "inside_zone", "iso_right"), [{"RB": "carry", "FB": "lead"}])
        self.assertEqual(cores(r, "power", "power_right"), [{"RB": "carry", "FB": "lead"}])          # le TE n'est pas dans le noyau : la ligne fait le kick-out et le pull
        self.assertEqual(cores(r, "power", "trap_left"), [{"RB": "carry"}])                              # le trap n'a pas de bloqueur en plus : le fullback est libre
        self.assertEqual(cores(r, "power", "pin_pull_right"), [{"RB": "carry"}])
        self.assertEqual(cores(r, "counter", "counter_lead_left"), [{"RB": "carry", "FB": "lead"}])
        self.assertEqual(cores(r, "outside_zone", "lead_stretch_right"), [{"RB": "carry", "FB": "lead"}])
        self.assertEqual(cores(r, "outside_zone", "stretch_left"), [{"RB": "carry", "FB": "lead"}])
        single_back = CE.eligibility(doubles(), "11", "shotgun")
        for play in ("outside_left", "stretch_right", "buck_left", "pin_pull_left"):    # le bord est scellé par la ligne : aucun TE ni fullback requis
            self.assertEqual(cores(single_back, "outside_zone" if play[0] in "os" else "power", play), [{"RB": "carry"}], play)
        self.assertEqual(cores(single_back, "outside_zone", "lead_stretch_left"), [])
        self.assertTrue(r["option"].eligible)                                  # sous le centre, mais deux backs
        self.assertFalse(r["qb_run"].eligible)
        self.assertEqual(cores(r, "inside_zone", "qb_sneak"), [{}, {}])        # le sneak se joue sous le centre, sans back
        single = CE.eligibility(doubles(), "11", "shotgun")
        for play in ("power_left", "power_right", "power_1b_left"):               # un seul back, aucun TE du bon côté : le power se joue quand même
            self.assertEqual(cores(single, "power", play), [{"RB": "carry"}], play)
        self.assertEqual(cores(single, "counter", "counter_left"), [{"RB": "carry", "Y": "lead"}])    # il vient du côté opposé
        self.assertEqual(cores(single, "counter", "counter_right"), [])
        self.assertEqual(cores(single, "counter", "gt_counter_right"), [{"RB": "carry"}])      # deux linemen tirent : personne d'autre
        self.assertEqual(cores(single, "power", "wham_left"), [{"RB": "carry", "Y": "wham"}])

    def test_sniffer_does_the_fullbacks_job(self):
        sniffer = [Spot("X", "WR", -0.4, 15.0), Spot("SL", "WR", -1.2, 8.5), Spot("Y", "TE", -4.0, -1.0),
                   Spot("Z", "WR", -0.4, -15.0), Spot("RB", "RB", -7.0, 0.0)]          # un seul back : le TE en retrait mène à sa place
        r = CE.eligibility(sniffer, "11", "under_center")
        for play in ("iso_left", "power_right", "counter_lead_left", "lead_stretch_right", "inside_left"):
            self.assertEqual(cores(r, next(c for c in r if any(play in o.plays for o in r[c].options)), play), [{"RB": "carry", "Y": "lead"}], play)
        self.assertEqual(cores(r, "power", "wham_left"), [{"RB": "carry", "Y": "wham"}])
        self.assertEqual(cores(r, "counter", "counter_left"), [{"RB": "carry", "Y": "lead"}])      # le counter de base : le sniffer accompagne le guard

    def test_every_book_run_has_a_core(self):
        from FootballEngine.playbook import RUN_PLAYS
        for pid in RUN_PLAYS:
            if not RUN_PLAYS[pid].rpo and not RUN_PLAYS[pid].option:
                self.assertIn(CE.run_base(pid), CE.RUN_CORES, pid)

    def test_cores_speak_the_custom_run_language(self):
        from FootballEngine import custom_run as RUN
        for base, spec in CE.RUN_CORES.items():
            self.assertIn(spec.hole, RUN.HOLES, base)
            self.assertIn(spec.scheme, RUN.SCHEMES, base)
            self.assertIn(spec.pullers, RUN.PULLERS, base)

    def test_empty_backfield(self):
        empty = doubles()[:4] + [Spot("RB", "RB", -1.2, -10.5)]
        r = CE.eligibility(empty, "11", "shotgun")
        for cid in ("outside_zone", "power", "counter", "draw", "option", "backs", "texas", "play_action", "trick_pass"):
            self.assertFalse(r[cid].eligible, cid)
        self.assertEqual(cores(r, "inside_zone", "inside_left"), [])
        self.assertTrue(r["qb_run"].eligible)
        self.assertTrue(r["screens"].eligible)                                 # bulle / tunnel sans back

    def test_core_and_free_cover_the_five_players(self):
        for concept in CE.eligibility(doubles(), "11", "shotgun").values():
            for o in concept.options:
                self.assertEqual(sorted([*o.core, *o.free]), sorted(s.label for s in doubles()))
                self.assertTrue(set(o.core.values()) <= set(G.ROUTES) | set(CE.ASSIGNMENTS))

    def test_illegal_formation_allows_nothing(self):
        r = CE.eligibility(doubles()[:4], "11", "shotgun")
        self.assertFalse(any(c.eligible for c in r.values()))


if __name__ == "__main__":
    unittest.main()
