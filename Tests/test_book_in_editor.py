"""Toutes les courses du livre s'ouvrent dans l'éditeur et y sont refaites : mêmes blocs contre les fronts de référence, mêmes joueurs au ballon."""
import random
import unittest

from FootballEngine import ai, custom_concept as CC, custom_play as CP, custom_run as RUN, game as GM, plays2d as P, resolve as R, roster, run_look as LOOK, run_schemes as RSC
from FootballEngine.playbook import COVERAGES, DEF_PERSONNEL, OFF_PERSONNEL, RUN_PLAYS
from Game import play_designer as PD

BASES = sorted({RSC.base(p) if RSC.base(p) in RUN.BOOK else p for p in RUN_PLAYS})
# jeux qui n'ont pas de côté : le livre les joue toujours vers la gauche, l'éditeur du côté du tight end ; ou bloqueur nommé autrement (il cherche la force au lieu du corner)
OTHER_SIDE = {"draw", "inside_center", "qb_draw", "qb_sneak", "dive", "reverse"}
ONE_MAN = {"crack_toss", "lead_stretch"}


def mount(base):
    pid = base if base in RUN_PLAYS else f"{base}_left"
    personnel, formation, d = RUN.book_concept(pid)
    c = CC.clean(d)
    spots = CP.from_formation(formation, personnel)
    near = "left" if next(s for s in spots if s.label == "Y").dy > 0 else "right"
    for side in (near, "right" if near == "left" else "left"):
        cp = CP.CustomPlay(CC.base_play(c), personnel, "shotgun" if formation == "shotgun" else "under_center", spots, side, concept=c, anchor="snap")
        built = CP.build(cp)
        if built.legal and not built.errors:
            return cp, built
    raise AssertionError((base, built.errors))


def jobs(look):
    return {lab: (b["man"], b["how"] in LOOK.PULLING) for lab, b in look["blocks"].items() if lab in ("LT", "LG", "C", "RG", "RT", "Y", "FB", "RB")}


class BookInTheEditor(unittest.TestCase):
    def test_every_book_run_has_its_drawing(self):
        self.assertEqual(set(BASES), set(RUN.BOOK))
        for base in BASES:
            cp, built = mount(base)
            self.assertEqual(RSC.base(cp.play) if RSC.base(cp.play) in RUN.BOOK else cp.play, {"power_1b": "power", "qb_power": "power", "duo": "power", "trap": "power", "wham": "power", "buck": "power",
                                                                                               "iso": "power", "qb_draw": "power", "pin_pull": "outside", "stretch": "outside", "lead_stretch": "outside",
                                                                                               "inside_center": "inside", "zone_slice": "inside", "gt_counter": "counter", "counter_lead": "counter",
                                                                                               "crack_toss": "toss"}.get(base, base))
            self.assertEqual(CP.build(CP.from_dict(CP.to_dict(cp))).concept, built.concept, base)

    def test_same_blocks_as_the_book_against_every_front(self):
        for base in BASES:
            if base in OTHER_SIDE:
                continue
            cp, built = mount(base)
            book = RUN_PLAYS.get(f"{base}_{cp.side}") or RUN_PLAYS[base]
            for front in LOOK.FRONTS[:4]:
                mine, theirs = (jobs(LOOK.look(p, built.at, cp.snap, cp.personnel, "Lions", front)) for p in (built.concept, book))
                other = [lab for lab in theirs if mine.get(lab) != theirs[lab]]
                self.assertLessEqual(len(other), 2 if base in ONE_MAN else 0, (base, front, other, mine, theirs))

    def test_options_are_kept_and_given(self):
        for opt in RSC.OPTIONS:
            base = next(b for b, (_p, _f, d) in RUN.BOOK.items() if d.get("opt") == opt)
            cp, built = mount(base)
            seen = set()
            for seed in range(25):
                off = R.build_off_unit(roster.load_team("Ravens").fresh(), OFF_PERSONNEL[cp.personnel], "run")
                r = P.run_2d(off, R.build_def_unit(roster.load_team("Bears").fresh(), DEF_PERSONNEL["4-3"]), built.concept, COVERAGES["cover_3"], (None, None), 70, 70, random.Random(seed),
                             formation=cp.snap, spots=built.spots, start=built.start)
                kept = "option_keep" in r.flags
                self.assertEqual(r.carrier is off.qb, kept, opt)
                seen.add(kept)
            self.assertEqual(seen, {True, False}, opt)

    def test_a_drawn_rpo_throws_or_hands_off(self):
        cp, _built = mount("rpo_slant")

        class Coach:
            def offense_call(self, state, game):
                return ai.OffCall("11", cp.kind, cp.play, None, "shotgun", custom=cp)

        roster.load_team("Patriots")
        home, away = sorted(roster._LEAGUE["teams"])[:2]
        g = GM.Game(roster.load_team(home).fresh(), roster.load_team(away).fresh(), seed=3, engine="2d", controllers={home: Coach()})
        g.play()
        mine = [e for e in g.events if (e.offense_call or {}).get("rpo") and e.offense_call.get("concept")]
        self.assertGreater(len(mine), 10)
        calls = {e.offense_call["rpo"] for e in mine}
        self.assertEqual(calls, {"throw", "give"})

    def test_rules_of_the_new_choices(self):
        ok = lambda **kw: CC.clean({"kind": "run", "name": "X", "hole": "guard", "scheme": "inside_zone", "pullers": "none", "action": "straight", "carrier": "back", "roles": [], **kw})      # noqa: E731
        self.assertEqual(ok(opt="veer")["opt"], "veer")
        for bad in ({"opt": "speed"}, {"opt": "veer", "hole": "edge"}, {"opt": "dance"}, {"rpo": "slant", "hole": "edge"}, {"rpo": "slant", "opt": "veer"}, {"give": "sneak"}):
            with self.assertRaises(ValueError, msg=bad):
                ok(**bad)
        self.assertNotIn("opt", ok())                                     # un concept d'avant garde sa maîtrise

    def test_the_editor_offers_them(self):
        meta = PD.view({"team": "Lions"})["run_options"]
        self.assertEqual({b["id"] for b in meta["book"]}, set(RUN.BOOK))
        self.assertEqual(set(meta["opt"]), set(meta["opt_why"]))


if __name__ == "__main__":
    unittest.main()
