"""Aperçu d'une course contre plusieurs fronts : ce que l'éditeur montre est ce que le moteur joue."""
import random
import unittest

from FootballEngine import custom_concept as CC, custom_play as CP, plays2d as P, resolve as R, roster, run_look as LOOK
from FootballEngine.playbook import COVERAGES, DEF_PERSONNEL, OFF_PERSONNEL, RUN_PLAYS, front_allowed
from Game import play_designer as PD

PIN = {k: "pin_pull" for k in ("te", "pt", "pg", "c", "bg")}


def pin_pull():
    c = CC.clean({"kind": "run", "name": "Pin", "hole": "edge", "scheme": "outside_zone", "pullers": "none", "action": "straight", "carrier": "back", "roles": [], "line": PIN})
    spots = CP.from_formation("under_center", "11")
    side = "left" if next(s for s in spots if s.label == "Y").dy > 0 else "right"
    return CP.CustomPlay(CC.base_play(c), "11", "under_center", spots, side, concept=c, anchor="snap")


class Look(unittest.TestCase):
    def test_every_front_exists_and_every_book_run_can_be_shown(self):
        self.assertTrue(all(front_allowed(f, p) for p, f in LOOK.FRONTS))
        at = CP.build(pin_pull()).at
        for pid, play in RUN_PLAYS.items():
            if play.min_rb < 2 and not play.rpo:
                seen = LOOK.look(play, at, "shotgun", "11", "Lions")
                self.assertGreaterEqual(len(seen["blocks"]), 8, pid)
                self.assertEqual(len(seen["defense"]), 11)

    def test_the_front_changes_who_pulls(self):
        cp = pin_pull()
        built = CP.build(cp)
        near, far = ("LG", "LT"), ("RG", "RT")
        g, t = (near if cp.side == "left" else far)
        pulls = {x["label"]: set(x["pulls"]) for x in LOOK.compare(built.concept, built.at, cp.snap, "11", "Lions")}
        self.assertEqual(pulls["4-3 Over"], {"LG", "RG"})
        self.assertEqual(pulls["4-3 Under"], {t, "C"})
        self.assertEqual(pulls["3-4 base"], {t, g})

    def test_what_is_shown_is_what_is_played(self):
        cp = pin_pull()
        built = CP.build(cp)
        for front in LOOK.FRONTS[:4]:
            seen = LOOK.look(built.concept, built.at, cp.snap, "11", "Lions", front)
            shown = {lab: b["man"] for lab, b in seen["blocks"].items() if b["how"] in ("base", "down", "out", "reach", "combo")}
            me = roster.load_team("Lions")
            dfn = R.build_def_unit(me.fresh(), DEF_PERSONNEL[front[0]])
            dfn.front = None if front[1] == "base" else front[1]
            kept, fits = [], P._assign_fits
            loose, P.G.STANCE = P.G.STANCE, {}                      # l'aperçu montre le front tel qu'il est dessiné, sans le petit écart de chaque snap (geometry.stance)
            P._assign_fits = lambda w, *a: (kept.append({b.label: b.info["target"].label for b in w.off if b.info.get("target") is not None}), fits(w, *a))[1]
            try:
                P.run_2d(R.build_off_unit(me.fresh(), OFF_PERSONNEL["11"], "run"), dfn, built.concept, COVERAGES["cover_3"], (None, None), 70, 70, random.Random(99), formation=cp.snap,
                         los=LOOK.LOS, spots=built.spots, start=built.start, record=False)
            finally:
                P._assign_fits, P.G.STANCE = fits, loose
            self.assertEqual({lab: kept[0].get(lab) for lab in shown}, shown, front)

    def test_the_editor_shows_the_front_it_is_asked_for(self):
        cp = pin_pull()
        out = PD.preview({"team": "Lions"}, {"design": CP.to_dict(cp), "front": "3-4:base"})
        self.assertEqual(out["errors"], [])
        self.assertEqual((out["front"]["id"], len(out["defense"]), len(out["compare"])), ("3-4:base", 11, 4))
        self.assertTrue(any(d["label"] == "NT" for d in out["defense"]))
        book = PD.preview({"team": "Lions"}, {"design": {**CP.to_dict(cp), "concept": None, "play": f"power_{cp.side}"}})          # une course du livre aussi
        self.assertEqual(book["errors"], [])
        self.assertTrue(book["compare"][0]["pulls"])


if __name__ == "__main__":
    unittest.main()
