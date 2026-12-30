"""Règles de bloc lineman par lineman : ce qu'elles donnent selon le front, dans les courses du livre et dans celles de l'éditeur."""
import random
import unittest
from types import SimpleNamespace as N

from FootballEngine import block_rules as BR, custom_concept as CC, custom_play as CP, custom_run as RUN, plays2d as P, resolve as R, roster
from FootballEngine.playbook import COVERAGES, DEF_PERSONNEL, OFF_PERSONNEL, RUN_PLAYS

OL = {"LT": 4.2, "LG": 2.1, "C": 0.0, "RG": -2.1, "RT": -4.2, "Y": 6.4}


def front(*dl, lb=(-3.0, 0.5, 4.0)):
    """Un front vu d'en haut : places des joueurs de ligne, puis des linebackers (yards depuis le ballon, côté gauche positif)."""
    return [N(label=f"DL{y}", group="DL", x=1.0, y=y) for y in dl] + [N(label=f"LB{y}", group="LB", x=4.5, y=y) for y in lb]


def men(*skip):
    return [N(label=k, group="TE" if k == "Y" else "OL", x=-0.8, y=y) for k, y in OL.items() if k not in skip]


def solve(rules, defense, hole=9.0, skip=(), **kw):
    return {k: (b.how, None if b.man is None else b.man.y) for k, b in BR.resolve(rules, men(*skip), defense, 1.0, 0.0, 0.0, hole, **kw).items()}


PIN_PULL = {k: "pin_pull" for k in ("Y", "LT", "LG", "C", "RG")}


class Rules(unittest.TestCase):
    def test_the_front_decides_who_pins_and_who_pulls(self):
        three = solve(PIN_PULL, front(-4.4, -0.4, 2.4, 6.4))                       # tackle en 3 technique, entre le guard et le tackle
        self.assertEqual((three["LT"], three["C"]), (("down", 2.4), ("down", -0.4)))      # le centre est couvert : il garde son homme
        self.assertEqual({k for k, v in three.items() if v[0].startswith("sweep")}, {"LG", "RG"})          # les deux guards sont libres : ils tirent
        shade = solve(PIN_PULL, front(-6.4, -2.4, 0.4, 4.4))                       # tackle en shade sur le centre, end à l'intérieur du TE
        self.assertEqual((shade["LG"], shade["Y"]), (("down", 0.4), ("down", 4.4)))
        self.assertEqual({k for k, v in shade.items() if v[0].startswith("sweep")}, {"LT", "C"})

    def test_against_a_nose_the_center_is_covered(self):
        odd = solve(PIN_PULL, front(-4.0, 0.0, 4.0, lb=(-7.0, -2.5, 2.5)))
        self.assertEqual((odd["C"], odd["Y"]), (("down", 0.0), ("down", 4.0)))
        self.assertEqual({k for k, v in odd.items() if v[0].startswith("sweep")}, {"LT", "LG"})

    def test_a_fan_block_is_the_mirror_of_a_down_block(self):
        """Le même front : vers le centre pour un down block, vers la touche pour un fan. Le centre sort l'homme du côté du jeu. Personne dehors : son homme, sinon il monte."""
        defense = front(-5.6, -3.2, 1.2, 3.2, 5.6)
        self.assertEqual(solve({"LG": "down"}, defense)["LG"], ("down", 1.2))
        self.assertEqual(solve({"LG": "out"}, defense)["LG"], ("out", 3.2))
        self.assertEqual(solve({"RG": "out"}, defense)["RG"], ("out", -3.2))
        self.assertEqual(solve({"C": "out"}, defense)["C"], ("out", 1.2))
        self.assertEqual(solve({"LG": "out", "LT": "out"}, defense), {"LG": ("out", 3.2), "LT": ("out", 5.6)})
        self.assertEqual(solve({"LG": "out", "LT": "out"}, front(-4.4, 1.2, 4.4))["LT"], ("out", 4.4))          # l'ailier en face du tackle reste au tackle
        self.assertEqual(solve({"LG": "out", "LT": "down"}, front(-4.4, 4.4))["LG"], ("out", 4.4))               # le tackle part à l'intérieur : le guard sort l'ailier
        self.assertEqual(solve({"RT": "out"}, front(-3.4, 1.2))["RT"], ("base", -3.4))
        self.assertEqual(solve({"RT": "out"}, front(0.0, 1.2))["RT"][0], "climb")

    def test_an_uncovered_lineman_helps_then_climbs(self):
        zone = solve({k: "zone" for k in OL}, front(-5.6, -1.2, 1.2, 5.6), hole=2.0)
        self.assertEqual({v[1] for v in zone.values()}, {-5.6, -1.2, 1.2, 5.6})     # chaque joueur de ligne a un bloqueur...
        self.assertEqual(sum(v[0] == "combo" for v in zone.values()), 4)           # ... et les deux linemen non couverts font deux prises à deux
        nobody = solve({"LG": "zone"}, front(-6.0, 6.0), hole=2.0)
        self.assertEqual(nobody["LG"][0], "climb")

    def test_two_blockers_never_take_the_same_man_unless_they_double(self):
        rng = random.Random(4)
        for _ in range(400):
            defense = front(*sorted(rng.uniform(-8, 8) for _ in range(rng.choice((3, 4, 5)))))
            rules = {k: rng.choice(list(BR.RULES)) for k in OL}
            got = BR.resolve(rules, men(), defense, 1.0, 0.0, 0.0, rng.choice((1.3, 3.2, 5.8, 9.0)))
            by = {}
            for k, b in got.items():
                if b.man is not None and b.man.group == "DL":
                    by.setdefault(id(b.man), []).append(b.how)
            for hows in by.values():
                self.assertTrue(len(hows) == 1 or set(hows) == {"combo"} and len(hows) == 2, hows)
            self.assertEqual(set(got) | {k for k, r in rules.items() if r == "auto" or r == "pin_pull" and k in ("RG", "RT")}, set(OL))          # personne n'est oublié

    def test_the_read_defender_is_left_alone(self):
        defense = front(-5.6, -1.2, 1.2, 5.6)
        got = solve({"LT": "base", "Y": "base"}, defense, hole=2.0, skip=())
        self.assertIn(5.6, [v[1] for v in got.values()])
        left = BR.resolve({"LT": "base", "Y": "base"}, men(), defense, 1.0, 0.0, 0.0, 2.0, skip=[defense[3]])
        self.assertNotIn(5.6, [b.man.y for b in left.values() if b.man is not None])

    def test_every_rule_is_explained(self):
        self.assertEqual(set(BR.RULES), set(BR.WHY))


def drawn(line, hole="edge", scheme="outside_zone", **kw):
    d = {"kind": "run", "name": "Mine", "hole": hole, "scheme": scheme, "pullers": "none", "action": "straight", "carrier": "back", "roles": [], "line": line, **kw}
    c = CC.clean(d)
    spots = CP.from_formation("under_center", "11")
    side = "left" if any(s.group == "TE" and s.dy > 0 for s in spots) else "right"             # côté du tight end
    return CP.CustomPlay(CC.base_play(c), "11", "under_center", spots, side, concept=c)


def play_it(play, front_name, seed, spots=None, personnel="11"):
    off = R.build_off_unit(roster.load_team("Lions").fresh(), OFF_PERSONNEL[personnel], "run")
    dfn = R.build_def_unit(roster.load_team("Bears").fresh(), DEF_PERSONNEL["4-3"])
    dfn.front = front_name
    seen, front_ = [], P._scheme_front

    def spy(w, *a):
        seen.append({b.label: (b.info.get("target").y0 - w.ball_y if b.info.get("target") is not None else None, bool(b.info.get("pull_to")), b.info.get("kick")) for b in w.off if b.group in ("OL", "TE")})
        return front_(w, *a)
    P._scheme_front = spy
    try:
        r = P.run_2d(off, dfn, play, COVERAGES["cover_3"], (None, None), 70, 70, random.Random(seed), formation="under_center", spots=spots, record=False)
    finally:
        P._scheme_front = front_
    return r, seen[0]


class FrontStrength(unittest.TestCase):
    def test_the_front_turns_with_the_strength(self):
        """Une over a son tackle en 3 technique du côté du tight end, une under de l'autre côté, que ce côté soit à gauche ou à droite."""
        for te in (1.0, -1.0):
            slots = [N(label="Y", group="TE", x=-1.0, y=30.0 + 6.4 * te)]
            for name, want in (("over", True), ("under", False)):
                dl = [te * (d.y - 30.0) for d in BR.nominal_front(30.0, 0.0, slots, "4-3", name) if d.group == "DL"]
                self.assertEqual(any(2.0 < y < 3.0 for y in dl), want, (te, name, dl))

    def test_everybody_keeps_his_place_in_the_line(self):
        for te in (1.0, -1.0):
            dl = [d for d in BR.nominal_front(30.0, 0.0, [N(label="Y", group="TE", x=-1.0, y=30.0 + 6.4 * te)], "4-3", "over") if d.group == "DL"]
            self.assertEqual([d.label for d in sorted(dl, key=lambda d: d.y)], ["LE", "DT", "DT2", "RE"])


class InTheEditor(unittest.TestCase):
    def test_a_rule_reaches_the_field_and_turns_with_the_play(self):
        cp = drawn({"pg": "down", "te": "reach"})
        self.assertEqual(cp.concept["line"], {"pg": "down", "te": "reach"})
        built = CP.build(cp)
        self.assertTrue(built.legal, built.errors)
        near, far = ("LG", "RG") if cp.side == "left" else ("RG", "LG")
        self.assertEqual(built.concept.rules, {near: "down", "Y": "reach"})
        turned = CP.oriented(cp, "right" if cp.side == "left" else "left")
        self.assertEqual(turned.concept.rules, {far: "down", "Y": "reach"})

    def test_a_fan_block_moves_the_man_toward_the_sideline(self):
        """Dessiné à l'éditeur puis joué : son homme finit plus près de la touche qu'avec un down block sur le voisin."""
        built = CP.build(drawn({"pg": "out", "c": "down"}, hole="a", scheme="gap_power"))
        self.assertTrue(built.legal, built.errors)
        s, label = (1.0, "LG") if built.concept.rules.get("LG") == "out" else (-1.0, "RG")
        moved = []
        for seed in range(40):
            off = R.build_off_unit(roster.load_team("Lions").fresh(), OFF_PERSONNEL["11"], "run")
            dfn = R.build_def_unit(roster.load_team("Bears").fresh(), DEF_PERSONNEL["4-3"])
            dfn.front = "over"
            t = P.run_2d(off, dfn, built.concept, COVERAGES["cover_3"], (None, None), 70, 70, random.Random(seed), formation="under_center", los=30, spots=built.spots, start=built.start).trace
            names = [p["label"] for p in t["players"]]
            for b, d, t0, t1, *_ in t["duels"]:
                if names[b] == label and t0 < 0.8:
                    y = [t["frames"][min(len(t["frames"]) - 1, round(u / t["dt"]))][2 * d + 1] / t["scale"] for u in (t0, t0 + 0.8)]
                    moved.append(s * (y[1] - y[0]))
                    break
        self.assertGreater(len(moved), 20)
        self.assertGreater(sum(moved) / len(moved), 0.2)

    def test_auto_keeps_the_concept_as_it_was(self):
        plain = drawn({})
        self.assertNotIn("line", plain.concept)
        self.assertEqual(CC.concept_id(plain.concept), CC.concept_id(drawn({"pg": "auto"}).concept))
        self.assertNotEqual(CC.concept_id(plain.concept), CC.concept_id(drawn({"pg": "down"}).concept))

    def test_bad_rules_are_refused(self):
        for line in ({"pg": "dance"}, {"qb": "down"}):
            with self.assertRaises(ValueError):
                drawn(line)
        with self.assertRaises(ValueError):
            drawn({"bt": "down"}, roles=[{"who": "bt", "job": "hinge", "need": "any"}])

    def test_pin_and_pull_can_be_drawn_and_plays_like_the_book(self):
        """La même règle sert au livre et à l'éditeur : contre chaque front, les mêmes hommes font le pin et les mêmes tirent."""
        cp = drawn({k: "pin_pull" for k in ("te", "pt", "pg", "c", "bg")})
        built = CP.oriented(cp, "left")
        side = "left" if built.concept.aim > 0 else "right"
        for name in ("over", "under", "wide_9"):
            _, mine = play_it(built.concept, name, 1)
            _, book = play_it(RUN_PLAYS[f"pin_pull_{side}"], name, 1)
            for lab in ("LT", "LG", "C", "RG", "RT", "Y"):
                if built.concept.rules.get(lab):
                    self.assertEqual(mine[lab][:2], book[lab][:2], (name, lab))

    def test_runs_the_editor_could_not_draw(self):
        """Buck (deux guards), trap (sortir un tackle), duo (deux prises à deux), zone slice (l'ailier opposé) : chacun se dessine et se joue."""
        for name, line, kw in (("buck", {"pg": "kick_force", "bg": "pull", "pt": "down", "te": "down", "c": "down"}, {"scheme": "gap_power"}),
                               ("trap", {"bg": "kick_dt"}, {"hole": "a", "scheme": "gap_power"}),
                               ("duo", {"pg": "combo_in", "te": "base", "pt": "combo_out"}, {"hole": "a", "scheme": "gap_power"}),
                               ("slice", {"te": "kick_back"}, {"hole": "a", "scheme": "inside_zone"})):
            built = CP.oriented(drawn(line, **kw), "left")
            self.assertTrue(built.legal, (name, built.errors))
            ys, info = [], None
            for seed in range(25):
                r, info = play_it(built.concept, "over", seed)
                ys.append(r.yards)
            self.assertGreater(sum(ys) / len(ys), 0.5, name)
            if name == "buck":
                self.assertEqual(sum(1 for lab in ("LG", "RG") if info[lab][1]), 2)
            if name in ("trap", "slice"):
                self.assertTrue(any(v[2] for v in info.values()), name)

    def test_every_player_has_his_responsibility_explained(self):
        """Receveurs et backs compris : chaque tâche a sa phrase, et l'aperçu donne le joueur qui tient chaque rôle du bon côté."""
        from Game import play_designer as PD
        self.assertEqual(set(RUN.JOBS), set(RUN.JOB_WHY))
        cp = drawn({"te": "reach"}, roles=[{"who": "n1", "job": "crack"}])
        for side in ("left", "right"):                      # demandé du mauvais côté, le jeu passe du côté du tight end : les rôles suivent
            out = PD.preview({"team": "Lions"}, {"design": {**CP.to_dict(cp), "side": side}})
            self.assertEqual(out["errors"], [])
            self.assertEqual(out["who"]["te"], "Y")
            self.assertEqual(out["who"]["pt"], "LT" if out["design"]["side"] == "left" else "RT")

    def test_the_advice_follows_the_rules(self):
        said = lambda **kw: " ".join(RUN.advice(drawn(**kw).concept))              # noqa: E731
        self.assertIn("wide hole", said(line={"pg": "kick_force"}, hole="b", scheme="gap_power"))
        self.assertIn("nobody closes behind him", said(line={"bt": "pull"}, hole="b", scheme="gap_power"))


if __name__ == "__main__":
    unittest.main()
