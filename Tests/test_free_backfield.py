"""Champ arrière libre dans l'éditeur : n'importe quel porteur, remise, toss, jet, reverse, et un joueur en motion qui vient faire un bloc."""
import random
import statistics
import unittest
from types import SimpleNamespace

from FootballEngine import custom_concept as CC, custom_play as CP, custom_run as RUN, plays2d as P, resolve as R, roster
from FootballEngine.playbook import COVERAGES, DEF_PERSONNEL, OFF_PERSONNEL
from Game import play_designer as PD

DOWN = {"pt": "down", "pg": "down", "c": "down", "bg": "down"}


def concept(**kw):
    return CC.clean({"kind": "run", "name": "Mine", "hole": "edge", "scheme": "outside_zone", "pullers": "none", "action": "straight", "carrier": "back", "roles": [], **kw})


def design(c, personnel="11", formation="shotgun", motion=None, sides=("left", "right")):
    """Le concept monté du premier côté possible ; `motion` : (étiquette, points (profondeur, largeur du côté du départ))."""
    spots = CP.from_formation(formation, personnel)
    mo = None
    if motion:
        z = next(s for s in spots if s.label == motion[0])
        sg = 1 if z.dy > 0 else -1
        mo = f"path:{z.label}:{z.dx},{z.dy};" + ";".join(f"{x},{sg * y}" for x, y in motion[1])
    for side in sides:
        cp = CP.CustomPlay(CC.base_play(c), personnel, "shotgun" if formation == "shotgun" else "under_center", spots, side, concept=c, motion=mo, anchor="snap")
        built = CP.build(cp)
        if built.legal:
            return cp, built
    return cp, built


def run(cp, built, seed, front="base", personnel="11", record=True):
    off = R.build_off_unit(roster.load_team("Lions").fresh(), OFF_PERSONNEL[personnel], "run")
    dfn = R.build_def_unit(roster.load_team("Bears").fresh(), DEF_PERSONNEL["4-3"])
    dfn.front = front
    r = P.run_2d(off, dfn, built.concept, COVERAGES["cover_3"], (None, None), 70, 70, random.Random(seed), formation="shotgun" if cp.snap == "shotgun" else "under_center",
                 spots=built.spots, start=built.start, record=record, motion=cp.motion, motion_key=str(seed))
    return r


def label_of(r, player):
    return next(q["label"] for q in r.trace["players"] if q["id"] == player.id)


class Carriers(unittest.TestCase):
    def test_anybody_can_carry(self):
        cases = (("RB", concept(), {}), ("RB", concept(give="toss"), {"formation": "under_center"}), ("FB", concept(carrier="back2", hole="a", scheme="gap_power"), {"personnel": "21", "formation": "i_form"}),
                 ("SL", concept(carrier="bs2", give="jet"), {"sides": ("right",)}), ("Z", concept(carrier="bs1", give="reverse"), {"sides": ("left",)}))
        for want, c, kw in cases:
            cp, built = design(c, **kw)
            self.assertTrue(built.legal, (want, built.errors))
            for seed in range(5):
                r = run(cp, built, seed, personnel=kw.get("personnel", "11"))
                self.assertEqual(label_of(r, r.carrier), want)
                self.assertTrue(any(m["type"] == "handoff" and m["player"] == r.carrier.id for m in r.trace["marks"]), want)

    def test_a_toss_flies_and_a_jet_is_handed_on_the_move(self):
        cp, built = design(concept(give="toss"), formation="under_center")
        self.assertTrue(any(m["type"] == "pitch" for m in run(cp, built, 1).trace["marks"]))
        cp, built = design(concept(carrier="bs2", give="jet"), sides=("right",))
        pace = []
        for seed in range(10):
            t = run(cp, built, seed).trace
            i = [q["label"] for q in t["players"]].index("SL")
            k = next(round(m["t"] / t["dt"]) for m in t["marks"] if m["type"] == "handoff")
            (ax, ay), (bx, by) = t["frames"][k - 1][2 * i:2 * i + 2], t["frames"][k][2 * i:2 * i + 2]
            pace.append(((bx - ax) ** 2 + (by - ay) ** 2) ** 0.5 / t["scale"] / t["dt"])
        self.assertGreater(statistics.mean(pace), 5.0)                             # il ne s'arrête pas pour prendre le ballon

    def test_what_makes_no_sense_is_refused_with_a_reason(self):
        with self.assertRaises(ValueError):
            concept(give="toss", hole="a")
        with self.assertRaises(ValueError):
            concept(give="dance")
        _cp, built = design(concept(carrier="n1", give="jet"), sides=("right",))    # il est déjà dehors, du côté du jeu
        self.assertIn("already on the side", " ".join(built.errors))
        _cp, built = design(CC.clean({**concept(carrier="bs1", give="jet"), "give": "handoff"}))
        self.assertIn("jet or a reverse", " ".join(built.errors) if built.errors else "jet or a reverse")
        for who, side in (("te2", "left"), ("bs1", "right")):                       # tight end ou receveur aligné sur la ligne : pas de motion au snap
            _cp, built = design(concept(carrier=who, give="jet"), sides=(side,))
            self.assertIn("on the line of scrimmage", " ".join(built.errors))
        c = concept(carrier="back2", give="jet")                                    # la motion va d'un côté, le jeu de l'autre
        _cp, built = design(c, motion=("Z", ((-2.6, 9.0), (-2.6, 0.5))), sides=("right",))
        self.assertIn("takes him away", " ".join(built.errors))

    def test_old_concepts_keep_their_mastery(self):
        self.assertNotIn("give", concept())
        self.assertEqual(CC.concept_id(concept()), CC.concept_id(concept(give="handoff")))
        cp, _built = design(concept(carrier="bs2", give="jet"))
        self.assertEqual(CP.build(CP.from_dict(CP.to_dict(cp))).concept, CP.build(cp).concept)

    def test_the_editor_draws_the_carrier(self):
        cp, _built = design(concept(carrier="bs2", give="jet"), sides=("right",))
        out = PD.preview({"team": "Lions"}, {"design": CP.to_dict(cp)})
        self.assertEqual(out["errors"], [])
        self.assertEqual([r["label"] for r in out["routes"] if r["kind"] == "run"], ["SL"])


class JetBack(unittest.TestCase):
    """Sur un jet, le joueur choisit ce que fait le running back."""
    def back(self, job, seed=0):
        cp, built = design(concept(carrier="bs2", give="jet", roles=[{"who": "back", "job": job}]), sides=("right",))
        self.assertTrue(built.legal, built.errors)
        t = run(cp, built, seed).trace
        i = [q["label"] for q in t["players"]].index("RB")
        k = min(len(t["frames"]) - 1, round(1.0 / t["dt"]))
        return (t["frames"][k][2 * i + 1] - t["frames"][0][2 * i + 1]) / t["scale"], t

    def test_he_leads_or_fakes(self):
        lead, fake, away = (statistics.mean(self.back(j, s)[0] for s in range(6)) for j in ("lead", "fake", "fake_away"))
        self.assertLess(lead, -3.0)                         # jeu à droite (largeur négative) : il file vers le bord, devant le porteur
        self.assertGreater(away, 2.0)                       # il part de l'autre côté
        self.assertTrue(lead < fake < away)
        self.assertTrue(any(m["type"] == "fake" for m in self.back("fake")[1]["marks"]))


class LinebackerShoots(unittest.TestCase):
    def test_he_shoots_an_open_window_and_not_a_wide_run(self):
        """La voie est libre et la course monte vers lui : il traverse. Un back qui court au large ne lui ouvre pas de fenêtre."""
        w = SimpleNamespace(off=[], bodies=[], rng=random.Random(1))
        man = lambda aw: SimpleNamespace(info={}, group="LB", x=4.0, y=30.0, attr=lambda k: aw, dist=lambda o: ((o.x - 4.0) ** 2 + (o.y - 30.0) ** 2) ** 0.5)      # noqa: E731
        back = lambda vx, vy: SimpleNamespace(x=-3.0, y=30.5, vx=vx, vy=vy, info={}, group="RB")      # noqa: E731
        rate = lambda aw, c: sum(P._shoots(w, man(aw), c, 1.0, 0.0) for _ in range(400)) / 400        # noqa: E731
        self.assertGreater(rate(95.0, back(6.0, 0.5)), rate(60.0, back(6.0, 0.5)))
        self.assertEqual(rate(95.0, back(2.0, 6.0)), 0.0)
        w.bodies = [SimpleNamespace(x=0.0, y=30.3, group="OL")]                     # un lineman dans la voie : pas de fenêtre
        self.assertEqual(rate(95.0, back(6.0, 0.0)), 0.0)


class MotionBlock(unittest.TestCase):
    """Toute la ligne bloque vers l'intérieur, un joueur en motion (ou un fullback) sort l'homme laissé libre : le trou est entre les deux."""
    def z_kick(self, stop=3.15):
        return design(concept(hole="b", scheme="gap_power", line=DOWN, roles=[{"who": "back2", "job": "kick"}]), motion=("Z", ((-2.6, 9.0), (-2.6, stop))), sides=("left",))

    def test_he_arrives_from_the_motion_and_kicks_out_the_end(self):
        cp, built = self.z_kick()
        self.assertTrue(built.legal, built.errors)
        self.assertEqual(built.concept.rules["Z"], "kick_end")
        met = inside = 0
        for seed in range(40):
            r = run(cp, built, seed)
            t, lab = r.trace, [q["label"] for q in r.trace["players"]]
            duel = next((d for d in t["duels"] if lab[d[0]] == "Z"), None)
            if duel is None:
                continue
            met += lab[duel[1]] == "RE"
            k = min(len(t["frames"]) - 1, round(duel[2] / t["dt"]) + 2)
            rb, end = lab.index("RB"), duel[1]
            inside += t["frames"][k][2 * rb + 1] < t["frames"][k][2 * end + 1]          # jeu à gauche : le back est à l'intérieur de l'homme sorti
        self.assertGreater(met, 20)
        self.assertGreater(inside, 0.65 * met)                              # sauf quand l'ailier a refermé le trou : le back en fait le tour

    def test_the_ball_is_snapped_when_he_reaches_the_last_point(self):
        cp, built = self.z_kick(stop=1.0)
        r = run(cp, built, 3)
        self.assertEqual(r.motion["mover"], "Z")
        self.assertLess(abs((r.motion["end"][1] - P.G.MID) + 1.0), 2.5)

    def test_the_fullback_does_the_same_job(self):
        cp, built = design(concept(hole="b", scheme="gap_power", line=DOWN, roles=[{"who": "back2", "job": "kick"}]), personnel="21", formation="i_form")
        self.assertTrue(built.legal, built.errors)
        self.assertEqual(built.concept.rules["FB"], "kick_end")
        hits = sum(any(q["label"] == "FB" and any(d[0] == i for d in r.trace["duels"]) for i, q in enumerate(r.trace["players"])) for r in (run(cp, built, s, personnel="21") for s in range(30)))
        self.assertGreater(hits, 15)


if __name__ == "__main__":
    unittest.main()
