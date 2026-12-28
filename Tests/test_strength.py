"""Côté fort choisi par l'attaque : les joueurs éligibles changent de côté, la ligne reste en place."""
import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import ai, callsheet, geometry as G, resolve as R, roster  # noqa: E402
from FootballEngine.game import Game  # noqa: E402
from FootballEngine.playbook import DEF_PERSONNEL, OFF_PERSONNEL  # noqa: E402

FORMATIONS = [("shotgun", "11"), ("trips", "11"), ("under_center", "12"), ("split_back", "21"), ("wing", "12"), ("trey", "12"), ("doubles", "11"), ("off_balanced", "12")]


def unit(personnel="11"):
    roster.load_team("Patriots")
    team = roster.load_team(sorted(roster._LEAGUE["teams"])[0]).fresh()
    return R.build_off_unit(team, OFF_PERSONNEL[personnel], "pass")


_UNITS = {}


def align(formation, personnel, strength=None, flip=False):
    off = _UNITS.setdefault(personnel, unit(personnel))              # les mêmes joueurs d'un appel à l'autre : on compare les places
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


class ShownIsPlayed(unittest.TestCase):
    def test_the_offense_does_not_switch_sides_at_the_snap(self):
        """L'alignement montré avant le snap est celui de l'action : le staff choisit le côté fort avant de s'aligner."""
        roster.load_team("Patriots")
        a, b = sorted(roster._LEAGUE["teams"])[:2]
        seen, moved, plays = [None], 0, 0

        class Coach:
            def presnap(self, state, call, look, game):
                seen[0] = look
        game = Game(roster.load_team(a), roster.load_team(b), seed=3, engine="2d", controllers={a: Coach(), b: Coach()})
        emit, events = game._emit, []

        def spy(ev, *x, **k):
            events.append((seen[0], ev))
            seen[0] = None
            return emit(ev, *x, **k)
        game._emit = spy
        game.play()
        for look, ev in events:
            if look is None or not ev.trace or ev.type not in ("run", "pass", "sack") or ev.trace.get("scene"):
                continue
            shown = {p["id"]: look["frames"][-1][2 * i + 1] for i, p in enumerate(look["players"]) if p["team"] == "O"}
            first = {p["id"]: ev.trace["frames"][0][2 * i + 1] for i, p in enumerate(ev.trace["players"])}
            plays += 1
            moved += any(abs(y - first[i]) > 30 for i, y in shown.items() if i in first)          # 3 yards en largeur
        self.assertGreater(plays, 80)
        self.assertLessEqual(moved, 0.03 * plays)


class DefenseAdjusts(unittest.TestCase):
    def setUp(self):
        roster.load_team("Patriots")
        self.team = roster.load_team(sorted(roster._LEAGUE["teams"])[1]).fresh()

    def defense(self, personnel, coverage, strength, formation="trips", off_personnel="11"):
        off = _UNITS.setdefault(off_personnel, unit(off_personnel))
        o = G.offense_alignment(off, formation, 40.0, G.MID, strength=strength)
        dfn = R.build_def_unit(self.team, DEF_PERSONNEL[personnel])
        d, _ = G.defense_alignment(dfn, coverage, [], o, 40.0, G.MID)
        return d

    def test_backers_and_backs_switch_but_not_the_line(self):
        for coverage in ("cover_3", "cover_2", "cover_1", "man"):
            for personnel in ("4-3", "nickel"):
                left, right = self.defense(personnel, coverage, "left"), self.defense(personnel, coverage, "right")
                line = lambda slots: [(s.label, round(s.y, 2)) for s in slots if s.group == "DL"]       # noqa: E731
                self.assertEqual(line(left), line(right), (coverage, personnel))
                for group in ("LB", "S"):
                    a = sorted(round(s.y - G.MID, 1) for s in left if s.group == group)
                    b = sorted(round(G.MID - s.y, 1) for s in right if s.group == group)
                    self.assertEqual(a, b, (coverage, personnel, group))

    def test_the_strong_safety_and_backer_go_to_the_strength(self):
        for strength, sign in (("left", 1), ("right", -1)):
            d = self.defense("4-3", "cover_3", strength)
            slb = next(s for s in d if s.label == "SLB")
            ss = next(s for s in d if s.label == "SS")
            self.assertGreater(sign * (slb.y - G.MID), 0, strength)
            self.assertGreater(sign * (ss.y - G.MID), 0, strength)


class StaffChoosesTheStrength(unittest.TestCase):
    """Quand l'appel n'impose rien, le staff décide : côté ouvert pour une passe, côté du jeu pour une course, duel de ligne pour un jeu au centre."""

    def setUp(self):
        roster.load_team("Patriots")
        a, b = sorted(roster._LEAGUE["teams"])[:2]
        self.g = Game(roster.load_team(a), roster.load_team(b), seed=3)
        self.off = R.build_off_unit(self.g.teams[a], OFF_PERSONNEL["11"], "run")
        self.dfn = R.build_def_unit(self.g.teams[b], DEF_PERSONNEL["nickel"])

    def pick(self, kind, play, ball_y):
        self.g.ball_y = ball_y
        return self.g._strength_for(ai.OffCall("11", kind, play), self.off, self.dfn)

    def test_a_pass_goes_to_the_open_side(self):
        self.assertEqual(self.pick("pass", "smash", G.MID + 8.0), "right")        # le ballon est du côté gauche du terrain : le côté large est à droite
        self.assertEqual(self.pick("pass", "smash", G.MID - 8.0), "left")
        self.assertIsNone(self.pick("pass", "smash", G.MID))

    def test_a_strong_play_goes_with_the_strength_and_a_weak_play_against_it(self):
        """Le staff choisit où il veut courir (meilleur duel de ligne) : le côté fort y est pour un jeu « strong » (_left), à l'opposé pour un jeu « weak » (_right)."""
        for play in ("inside", "outside", "counter"):
            for side, other in (("left", "right"), ("right", "left")):
                with mock.patch.object(self.g, "_side_duels", lambda *a: {side: 5.0, other: 0.0}):
                    self.assertEqual(self.pick("run", play + "_left", G.MID), side)
                    self.assertEqual(self.pick("run", play + "_right", G.MID), other)

    def test_a_run_up_the_middle_goes_where_the_line_wins_its_duels(self):
        for strong, blockers in (("left", self.off.ol[0:2]), ("right", self.off.ol[3:5])):
            saved = [(p, dict(p.a)) for p in self.off.ol]
            for p in self.off.ol:
                p.a = {**p.a, "run_block_strength": 40.0, "run_block_footwork": 40.0}
            for p in blockers:
                p.a = {**p.a, "run_block_strength": 99.0, "run_block_footwork": 99.0}
            self.assertEqual(self.pick("run", "inside_center", G.MID), strong)
            for p, a in saved:
                p.a = a


if __name__ == "__main__":
    unittest.main()
