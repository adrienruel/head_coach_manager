"""Côté fort choisi par l'attaque : les joueurs éligibles changent de côté, la ligne reste en place."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import ai, callsheet, geometry as G, resolve as R, roster  # noqa: E402
from FootballEngine.playbook import DEF_PERSONNEL, OFF_PERSONNEL  # noqa: E402

FORMATIONS = [("shotgun", "11"), ("trips", "11"), ("under_center", "12"), ("split_back", "21"), ("wing", "12"), ("trey", "12"), ("doubles", "11"), ("off_balanced", "12")]


def unit(personnel="11"):
    roster.load_team("Patriots")
    team = roster.load_team(sorted(roster._LEAGUE["teams"])[0]).fresh()
    return R.build_off_unit(team, OFF_PERSONNEL[personnel], "pass")


_UNITS = {}


def align(formation, personnel, strength=None, flip=False):
    off = _UNITS.setdefault(personnel, unit(personnel))              # les m�mes joueurs d'un appel � l'autre : on compare les places
    return G.offense_alignment(off, formation, 40.0, G.MID, flip=flip, strength=strength)


class Strength(unittest.TestCase):
    def test_the_choice_decides_the_strong_side(self):
        for formation, personnel in FORMATIONS:
            left, right = align(formation, personnel, "left"), align(formation, personnel, "right")
            sl, sr = G.strength_side(left, G.MID), G.strength_side(right, G.MID)
            if sl == 0 and sr == 0:
                continue                                                         # formation équilibrée : rien à choisir
            self.assertEqual((sl, sr), (1, -1), formation)

    def test_the_line_stays_and_the_others_switch(self):
        for formation, personnel in [f for f in FORMATIONS if f[0] != "off_balanced"]:
            left, right = align(formation, personnel, "left"), align(formation, personnel, "right")
            if G.strength_side(left, G.MID) == G.strength_side(right, G.MID):
                continue
            line = lambda slots: [(s.label, id(s.player), round(s.y, 2)) for s in slots if s.group == "OL"]       # noqa: E731
            self.assertEqual(line(left), line(right), formation)
            moved = [(a, b) for a, b in zip(left, right) if a.group != "OL" and abs(a.y - G.MID) > 0.5]
            self.assertTrue(moved)
            self.assertTrue(all(abs((a.y - G.MID) + (b.y - G.MID)) < 1e-6 for a, b in moved), formation)

    def test_every_alignment_stays_legal(self):
        for formation, personnel in FORMATIONS:
            for strength in ("left", "right", None):
                self.assertEqual(G.alignment_problems(align(formation, personnel, strength), 40.0), [], (formation, strength))

    def test_no_choice_keeps_the_usual_alignment(self):
        for formation, personnel in FORMATIONS:
            a, b = align(formation, personnel), align(formation, personnel, None, flip=False)
            self.assertEqual([(s.label, round(s.y, 2)) for s in a], [(s.label, round(s.y, 2)) for s in b])

    def test_the_choice_beats_the_automatic_flip(self):
        a = align("trips", "11", "left", flip=True)
        b = align("trips", "11", "left", flip=False)
        self.assertEqual([(s.label, round(s.y, 2)) for s in a], [(s.label, round(s.y, 2)) for s in b])

    def test_the_call_is_validated_and_kept(self):
        ai.validate_off_call(ai.OffCall("11", "pass", "smash", None, "shotgun", None, strength="left"))
        with self.assertRaises(ValueError):
            ai.validate_off_call(ai.OffCall("11", "pass", "smash", None, "shotgun", None, strength="up"))
        entry = callsheet.validate_entry({"personnel": "11", "kind": "pass", "play": "smash", "formation": "shotgun", "strength": "right"})
        self.assertEqual(entry["strength"], "right")
        self.assertEqual(callsheet.to_call(entry).strength, "right")
        self.assertNotIn("strength", callsheet.validate_entry({"personnel": "11", "kind": "pass", "play": "smash", "formation": "shotgun"}))


if __name__ == "__main__":
    unittest.main()
