"""
Un jeu = une procédure (départ, shift, motion) + un concept monté sur l'alignement au snap (Specs/spec_procedure_et_maitrise.md, lot 1).
    python -m unittest Tests.test_procedure -v
"""
import os
import random
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import custom_formation as CF, custom_play as CP, geometry as G, looks as LK, motions as MO, plays2d as P, presnap2d as PRE, resolve as R, roster, shifts as SH, team_settings as TS  # noqa: E402
from FootballEngine.ai import OffCall  # noqa: E402
from FootballEngine.game import simulate_game  # noqa: E402
from FootballEngine.playbook import BLITZES, COVERAGES, DEF_PERSONNEL, FORMATIONS, OFF_PERSONNEL, PASS_CONCEPTS, STANDARD_PERSONNEL  # noqa: E402
from Game import play_designer as PD  # noqa: E402

BASE = [[s.label, s.group, s.dx, s.dy] for s in CP.from_formation("doubles", "11")]
OVER = {"Z": [-1.6, 6.2]}                                    # le receveur de droite passe à gauche
JET = MO.drawn("SL", [(0, 0), (-3.5, 8), (-3.5, -10)])


def design(**kw):
    return {"play": "smash", "personnel": "11", "snap": "shotgun", "side": "left", "spots": BASE, "anchor": "snap", **kw}


def units():
    return R.build_off_unit(roster.load_team("Colts").fresh(), OFF_PERSONNEL["11"], "pass"), R.build_def_unit(roster.load_team("Jets").fresh(), DEF_PERSONNEL["nickel"])


class Assembly(unittest.TestCase):
    def test_saved_play_round_trip(self):
        d = design(shift=OVER, motion=JET)
        cp = CP.from_dict(d)
        self.assertEqual(CP.from_dict(CP.to_dict(cp)), cp)
        self.assertEqual(CP.build(cp).errors, [])

    def test_concept_follows_the_numbers_at_the_snap(self):
        """La motion change qui est #1 et #2 : le concept se monte sur l'alignement du snap ; un ancien jeu garde l'alignement de départ."""
        out = MO.drawn("SL", [(0, 0), (-3, 14), (-3, 18)])                        # le slot sort au large : il devient #1, X devient #2
        new, old = CP.build(CP.from_dict(design(motion=out))), CP.build(CP.from_dict({**design(motion=out), "anchor": "start"}))
        self.assertEqual((new.core.get("SL"), new.core.get("X")), (old.core.get("X"), old.core.get("SL")))

    def test_shift_only_the_second_alignment_must_be_legal(self):
        crowd = [[a, g, *((-1.2, 16.0) if a == "X" else (dx, dy))] for a, g, dx, dy in BASE]          # six hommes sur la ligne au départ
        self.assertTrue(CP.build(CP.from_dict(design(spots=crowd))).errors)
        self.assertEqual(CP.build(CP.from_dict(design(spots=crowd, shift={"X": [-0.4, 14.67]}))).errors, [])

    def test_a_drawn_motion_is_checked(self):
        for bad, word in ((MO.drawn("X", [(0, 0), (-3, 5)]), "seven men"), (MO.drawn("SL", [(0, 0), (-5, 5), (-2, 3)]), "toward the line"),
                          (MO.drawn("SL", [(0, 0), (-5.0, 0.2)]), "runs into"), ("path:SL:zz", "unreadable")):
            errors = CP.build(CP.from_dict(design(motion=bad))).errors
            self.assertTrue(errors and word in errors[0], (bad, errors))
        self.assertEqual(CP.build(CP.from_dict(design(motion=MO.drawn("SL", [(0, 0), (-5, 7), (-2, 10)], stops=True)))).errors, [])        # s'il s'arrête, il peut revenir

    def test_drawn_motion_starts_where_the_player_is(self):
        cp = CP.from_dict(design(shift={"SL": [-1.2, 10.0]}, motion=JET))
        self.assertEqual(MO.parse_drawn(cp.motion)[1][0], (-1.2, 10.0))

    def test_drawn_motion_counts_as_the_book_motion_it_looks_like(self):
        self.assertEqual(MO.book_id(CP.from_dict(design(motion=JET)).motion), "jet")
        self.assertEqual(MO.mastery_key(CP.from_dict(design(motion=JET)).motion), "motion:jet")

    def test_two_men_never_move_at_the_snap(self):
        self.assertTrue(all(m.kind == "shift" for m in MO.MOTIONS.values() if m.partner))


class OnTheField(unittest.TestCase):
    def test_drawn_plays_are_never_mirrored(self):
        """Un alignement du joueur se joue comme il l'a dessiné : sinon les tracés partent sur les mauvais receveurs."""
        off, _ = units()
        cp = CP.from_dict(design(spots=[[s.label, s.group, s.dx, s.dy] for s in CP.from_formation("trips", "11")]))
        spots = CP.build(cp).spots
        for los in (30.0, 30.1):
            slots = G.offense_alignment(off, "shotgun", los, G.MID, spots, flip=G.formation_flip(los, G.MID))
            self.assertEqual({s.label: round(s.y - G.MID, 2) for s in slots if s.label in spots}, {k: round(v[1], 2) for k, v in spots.items()})

    def look(self, **kw):
        off, dfn = units()
        cp = CP.from_dict(design(**kw))
        b = CP.build(cp)
        return b, P.presnap_look(off, dfn, cp.snap, "man", BLITZES["none"], False, 30.0, G.MID, motion=cp.motion, motion_key="k", spots=b.spots, start=b.start)

    def test_shift_then_pause_then_motion(self):
        b, look = self.look(shift=OVER, motion=JET)
        at = {p["label"]: i for i, p in enumerate(look["players"]) if p["team"] == "O"}
        where = lambda f, lab: (look["frames"][f][2 * at[lab]] / look["scale"] - 30.0, look["frames"][f][2 * at[lab] + 1] / look["scale"] - G.MID)      # noqa: E731
        self.assertAlmostEqual(where(0, "Z")[1], -14.67, delta=0.1)
        self.assertAlmostEqual(where(-1, "Z")[1], 6.2, delta=0.1)
        self.assertLess(where(-1, "SL")[1], 0)
        first = next(i for i in range(len(look["frames"])) if abs(where(i, "SL")[1] - 8.5) > 0.3)
        self.assertTrue(all(abs(where(i, "Z")[1] - 6.2) < 0.1 for i in range(first - 3, first)))                      # une seconde figé avant la motion
        for i in range(len(look["frames"])):                                                                    # personne ne traverse la ligne ni le QB
            x, y = where(i, "Z")
            for lab in ("LT", "LG", "C", "RG", "RT", "QB"):
                a, c = where(i, lab)
                self.assertGreater(((x - a) ** 2 + (y - c) ** 2) ** 0.5, 0.8, (i, lab))

    def test_the_defense_lines_up_again(self):
        _, look = self.look(shift=OVER)
        _, there = self.look(spots=[[a, g, *(OVER[a] if a in OVER else (dx, dy))] for a, g, dx, dy in BASE])
        self.assertNotEqual(look["frames"][0][22:], there["frames"][0][22:])
        self.assertLess(max(abs(a - b) for a, b in zip(look["frames"][-1], there["frames"][-1])), 0.6 * look["scale"])

    def test_an_unsure_defense_can_be_late(self):
        gap = {}
        for known in (95.0, 5.0):
            off, dfn = units()
            dfn.known = known
            cp = CP.from_dict(design(shift={"SL": [-1.2, 18.5], "X": [-0.4, 9.0]}))
            b = CP.build(cp)
            args = (off, dfn, cp.snap, "man", BLITZES["none"], False, 30.0, G.MID)
            a, c = P.presnap_look(*args, spots=b.spots, start=b.start)["frames"][-1], P.presnap_look(*args, spots=b.spots)["frames"][0]
            gap[known] = max(abs(x - y) for x, y in zip(a, c))
        self.assertGreater(gap[5.0], gap[95.0])

    def test_the_play_runs_with_its_shift_and_motion(self):
        cp = CP.from_dict(design(shift=OVER, motion=JET))
        b = CP.build(cp)
        for seed in range(25):
            off, dfn = units()
            res = P.pass_2d(off, dfn, PASS_CONCEPTS["smash"], COVERAGES["cover_3"], BLITZES["none"], None, (None, None), 70, 70, random.Random(seed), 70, formation=cp.snap,
                            motion=cp.motion, motion_key=str(seed), spots=b.spots, start=b.start, routes=b.routes)
            self.assertGreater(len(res.trace["presnap"]), 10)
            self.assertTrue(res.motion["applied"])

    def test_called_in_a_match(self):
        """En match, le carnet de la défense retient l'alignement d'après le shift et la motion du livre qui ressemble au trajet."""
        cp = CP.from_dict(design(shift=OVER, motion=JET))

        class Coach:
            def offense_call(self, state, game):
                return OffCall(cp.personnel, cp.kind, cp.play, None, cp.snap, cp.motion, None, cp) if state.yard_line < 90 else None
        g = simulate_game(roster.load_team("Colts"), roster.load_team("Jets"), seed=4, engine="2d", controllers={"Colts": Coach()})
        mine = [e.offense_call for e in g.events if e.offense_call.get("custom")]
        self.assertGreater(len(mine), 10)
        self.assertTrue(all(c["shift"] == ["Z"] and c["look"].endswith("+jet") for c in mine))
        self.assertEqual({c["look"] for c in mine}, {LK.key(LK.formation_id(cp.snap, cp), cp.motion)})

    def test_shift_path_goes_behind_the_line(self):
        self.assertEqual(PRE.shift_path((-1.2, 12.0), (-1.2, 8.0), -5.0), [(-1.2, 8.0)])
        self.assertTrue(all(x <= PRE.BEHIND for x, _ in PRE.shift_path((-1.2, 12.0), (-1.2, -8.0), -5.0)[:-1]))


class NamedShifts(unittest.TestCase):
    def test_every_named_shift_ends_legal_from_every_formation(self):
        done = 0
        for p in STANDARD_PERSONNEL:
            for t in SH.targets(p):
                start, snap = CP.from_formation(t["id"][3:], p), FORMATIONS[t["id"][3:]]["snap"]
                for call in [SH.RULE + r for r in SH.RULES] + [x["id"] for x in SH.targets(p)]:
                    try:
                        moved = CP.moved(start, SH.places(call, start, p, snap))
                    except ValueError:
                        continue
                    done += 1
                    self.assertEqual(CF.validate(moved, p, snap).errors, [], (p, t["id"], call))
        self.assertGreater(done, 500)

    def test_formation_to_formation(self):
        """« Doubles TO Trips » : on arrive exactement en trips, sans bouger ceux qui y sont déjà."""
        start, end = CP.from_formation("doubles", "11"), CP.from_formation("trips", "11")
        shift = SH.places("to:trips", start, "11", "shotgun")
        self.assertEqual(LK._spots(CP.moved(start, shift)), LK._spots(end))
        self.assertNotIn("X", shift)
        self.assertEqual(SH.label("to:trips"), "to Trips")

    def test_a_rule_follows_the_formation(self):
        save = {"team": "Patriots"}
        for f in ("doubles", "trips", "twins"):
            d = design(spots=[[s.label, s.group, s.dx, s.dy] for s in CP.from_formation(f, "11")], shift_call="rule:flip", side="both", play="deep")
            p = PD.preview(save, {"design": d})
            self.assertEqual(p["errors"], [], f)
            end = sorted((g, round(p["aligned"][lab][0], 1), round(p["aligned"][lab][1], 1)) for lab, g, _dx, _dy in d["spots"])
            self.assertEqual(end, sorted((g, round(dx, 1), round(-dy, 1) + 0.0) for _lab, g, dx, dy in d["spots"]), f)
            self.assertTrue(p["names"]["shift"].startswith("Mirror"), p["names"])

    def test_a_start_shift_keeps_the_called_formation(self):
        """« Bounce to Trips » : la formation appelée est celle d'après le shift, et refaire l'aperçu n'y change rien."""
        save = {"team": "Patriots"}
        for f, p in (("under_center", "11"), ("trips", "11"), ("ace", "12"), ("i_form", "21")):
            goal = [[s.label, s.group, s.dx, s.dy] for s in CP.from_formation(f, p)]
            want = {lab: [dx, dy] for lab, _g, dx, dy in goal}
            for call, movers in (("from:bounce", 2), ("from:scatter", 3)):
                shown = PD.preview(save, {"design": design(spots=goal, personnel=p, snap=FORMATIONS[f]["snap"], shift_call=call, side="both", play="deep")})
                self.assertEqual((shown["errors"], shown["aligned"]), ([], want), (f, call))
                self.assertEqual(len(shown["design"]["shift"]), movers, (f, call))
                again = PD.preview(save, {"design": shown["design"]})
                self.assertEqual((again["aligned"], again["design"]["spots"]), (want, shown["design"]["spots"]), (f, call))
                self.assertEqual(CP.build(CP.from_dict(shown["design"])).errors, [], (f, call))
                self.assertEqual(shown["names"]["shift"], f"{call[5:].capitalize()} to {shown['names']['end']}")
                self.assertTrue(shown["names"]["end"], f)

    def test_flip_sends_the_tight_end_and_the_h_to_the_other_side(self):
        for f, p, movers in (("under_center", "11", {"Y", "SL"}), ("trips", "11", {"Y", "SL"}), ("bunch", "11", {"Y", "SL"}), ("i_form", "21", {"Y"})):
            goal = [[s.label, s.group, s.dx, s.dy] for s in CP.from_formation(f, p)]
            want = {lab: [dx, dy] for lab, _g, dx, dy in goal}
            shown = PD.preview({"team": "Patriots"}, {"design": design(spots=goal, personnel=p, snap=FORMATIONS[f]["snap"], shift_call="from:flip", side="both", play="deep")})
            self.assertEqual((shown["errors"], shown["aligned"], set(shown["design"]["shift"])), ([], want, movers), f)
            for lab, _g, _dx, dy in shown["design"]["spots"]:
                if lab in movers:
                    self.assertLess(dy * want[lab][1], 0, (f, lab))
            self.assertEqual(CP.build(CP.from_dict(shown["design"])).errors, [], f)
            self.assertEqual(shown["names"]["shift"], f"Flip to {shown['names']['end']}")
            self.assertEqual(PD.preview({"team": "Patriots"}, {"design": shown["design"]})["design"]["spots"], shown["design"]["spots"], f)
        with self.assertRaisesRegex(ValueError, "hides nothing"):
            SH.hide("from:flip", CP.from_formation("ace", "12"))

    def test_a_play_saved_with_the_old_flip_still_opens(self):
        goal = [[s.label, s.group, s.dx, s.dy] for s in CP.from_formation("trips", "11")]
        shown = PD.preview({"team": "Patriots"}, {"design": design(spots=goal, shift_call="rule:flip", side="both", play="deep")})
        self.assertEqual(shown["errors"], [])
        self.assertTrue(shown["design"]["shift"])

    def test_where_bounce_and_scatter_start(self):
        goal = CP.from_formation("under_center", "11")                        # tight end à droite, slot à gauche
        at = {s.label: s for s in SH.hide("from:bounce", goal)}
        self.assertTrue(at["Y"].dy > 5 and at["Y"].on_line and at["SL"].dy > at["Y"].dy and not at["SL"].on_line)
        at = {s.label: s for s in SH.hide("from:scatter", goal)}
        self.assertTrue(all(-9 < at[lab].dy < -5 for lab in ("Y", "SL", "Z")))
        with self.assertRaisesRegex(ValueError, "needs a tight end"):
            SH.hide("from:bounce", CP.from_formation("shotgun", "10"))
        crowd = [CF.Spot("X", "WR", -0.4, 6.4) if s.label == "X" else s for s in goal]        # la place est prise : il se met à côté
        self.assertTrue(all((s.dx + 0.4) ** 2 + (s.dy - 6.4) ** 2 >= 1.0 for s in SH.hide("from:bounce", crowd) if s.label != "X"))
        crowd = [CF.Spot("X", "WR", -0.4, -6.8) if s.label == "X" else s for s in goal]
        with self.assertRaisesRegex(ValueError, "X already stands"):
            SH.hide("from:scatter", crowd)

    def test_a_start_shift_plays_on_the_field(self):
        goal = [[s.label, s.group, s.dx, s.dy] for s in CP.from_formation("under_center", "11")]
        for call in ("from:flip", "from:bounce", "from:scatter"):
            d = PD.preview({"team": "Patriots"}, {"design": design(spots=goal, snap="under_center", shift_call=call, side="both", play="deep")})["design"]
            cp = CP.from_dict(d)
            for strength in ("left", "right"):
                b = CP.oriented(cp, strength)
                off, dfn = units()
                look = P.presnap_look(off, dfn, cp.snap, "man", BLITZES["none"], False, 30.0, G.MID, motion_key="k", spots=b.spots, start=b.start)
                at = {p["label"]: i for i, p in enumerate(look["players"]) if p["team"] == "O"}
                for lab in b.start:
                    first, last = (look["frames"][k][2 * at[lab] + 1] / look["scale"] - G.MID for k in (0, -1))
                    self.assertAlmostEqual(first, b.start[lab][1], delta=0.2)
                    self.assertAlmostEqual(last, b.spots[lab][1], delta=0.3)

    def test_how_a_shift_is_announced(self):
        twins = [[s.label, s.group, s.dx, s.dy] for s in CP.from_formation("doubles", "11")]
        shown = PD.preview({"team": "Patriots"}, {"design": design(spots=twins, shift_call="to:trips", side="both", play="deep")})
        self.assertTrue(shown["names"]["shift"].endswith(" to Trips") and shown["names"]["shift"].startswith(shown["names"]["start"]), shown["names"])
        self.assertEqual(SH.full_name("to:trips", "Twins", "Trips"), "Twins to Trips")
        self.assertEqual(SH.full_name("from:bounce", "", "Trips"), "Bounce to Trips")

    def test_an_impossible_rule_says_why(self):
        p = PD.preview({"team": "Patriots"}, {"design": design(shift_call="rule:nope")})
        self.assertIn("unknown shift", p["errors"][0])


class Library(unittest.TestCase):
    def setUp(self):
        self.old, self.dir = TS.PATH, tempfile.TemporaryDirectory()
        TS.PATH = os.path.join(self.dir.name, "team_settings.json")
        TS._cache["mtime"] = None

    def tearDown(self):
        TS.PATH = self.old
        TS._cache["mtime"] = None
        self.dir.cleanup()

    def test_a_procedure_lists_its_plays(self):
        save, d = {"team": "Patriots"}, design(shift=OVER, motion=JET)
        PD.save_procedure(save, {"name": "Z over jet", "design": d})
        PD.save_play(save, {"name": "One", "design": d})
        PD.save_play(save, {"name": "Other look", "design": design()})
        mine, = PD.procedures_view(save)
        self.assertEqual((mine["plays"], mine["expected"]), (["One"], None))
        with self.assertRaises(ValueError):
            PD.save_procedure(save, {"name": "Bad", "design": design(shift={"Z": [-0.4, 2.0]})})
        PD.delete_procedure(save, {"name": "Z over jet"})
        self.assertEqual(PD.procedures_view(save), [])
        self.assertEqual(len(TS.get("Patriots")["custom_plays"]), 2)

    def test_preview_and_sheet_diagram(self):
        p = PD.preview({"team": "Patriots"}, {"design": design(shift=OVER, motion=JET)})
        self.assertEqual(p["errors"], [])
        self.assertEqual((p["at"]["Z"], p["at"]["SL"]), ([-1.6, 6.2], [-3.5, -10.0]))
        self.assertGreater(p["seconds"]["shift"], 2)
        self.assertEqual({r["kind"] for r in PD.diagram(design(shift=OVER, motion=JET))["routes"]} & {"shift", "motion"}, {"shift", "motion"})


if __name__ == "__main__":
    unittest.main()
