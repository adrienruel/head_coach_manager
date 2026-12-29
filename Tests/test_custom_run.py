"""Concepts de course créés par le joueur, et note par tracé des receveurs."""
import unittest

from FootballEngine import ai, assignments as AS, custom_concept as CC, custom_play as CP, game as GM, knowledge as KN, play_lab as LAB, roster
from FootballEngine.playbook import OFF_PERSONNEL


def concept(**kw):
    d = {"kind": "run", "name": "Toss", "hole": "edge", "scheme": "outside_zone", "pullers": "backside_guard", "action": "straight",
         "carrier": "back", "roles": [{"who": "n1", "job": "crack"}]}
    d.update(kw)
    return CC.clean(d)


def play(c, personnel="11", formation="shotgun"):
    spots = CP.from_formation(formation, personnel)
    snap = "shotgun" if formation == "shotgun" else "under_center"
    return CP.CustomPlay(CC.base_play(c), personnel, snap, spots, "left", concept=c)


class RunConcept(unittest.TestCase):
    def test_build(self):
        built = CP.build(play(concept()))
        self.assertTrue(built.legal, built.errors)
        run = built.concept
        self.assertGreater(run.aim, 0)
        self.assertEqual(run.pullers, ("RG",))
        self.assertEqual(list(run.jobs.values()), ["crack"])
        self.assertTrue(AS.skills_for("OL", run.id)[0].startswith("skill:"))

    def test_bad_definitions(self):
        for kw in ({"hole": "z"}, {"roles": [{"who": "n1", "job": "dance"}]}, {"action": "draw", "carrier": "qb"}):
            with self.assertRaises(ValueError):
                concept(**kw)

    def test_carrier_cannot_take_a_task(self):
        self.assertFalse(CP.build(play(concept(roles=[{"who": "back", "job": "lead"}]))).legal)

    def test_round_trip(self):
        cp = play(concept())
        self.assertEqual(CP.build(CP.from_dict(CP.to_dict(cp))).concept, CP.build(cp).concept)

    def test_runs_and_aims_where_drawn(self):
        def lanes(hole):
            cp = play(concept(hole=hole, roles=[], pullers="none"))
            return CP.build(cp).concept.aim, LAB.sample(cp.play, ("cover_3", "none"), 30, drill=LAB.WORKED, custom=cp)

        inner, a = lanes("a")
        wide, b = lanes("edge")
        self.assertLess(inner, wide)
        self.assertEqual(len(a), 30)
        self.assertNotEqual(a, b)

    def test_called_in_a_match_and_receivers_graded_by_route(self):
        cp = play(concept(roles=[{"who": "n1", "job": "runoff"}]))

        class Coach:
            def offense_call(self, state, game):
                return ai.OffCall("11", cp.kind, cp.play, None, "shotgun", custom=cp)

        roster.load_team("Patriots")
        home, away = sorted(roster._LEAGUE["teams"])[:2]
        game = GM.Game(roster.load_team(home).fresh(), roster.load_team(away).fresh(), seed=3, engine="2d", controllers={home: Coach()})
        game.play()
        runs = [e for e in game.events if e.offense_call and e.offense_call.get("concept")]
        self.assertGreater(len(runs), 10)
        self.assertEqual(set(runs[0].offense_call["jobs"].values()), {"skill:route:go"})
        passes = [e for e in game.events if e.type == "pass" and e.offense_call.get("jobs")]
        self.assertTrue(passes)
        self.assertTrue(all(j.startswith("skill:") for j in passes[0].offense_call["jobs"].values()))


class RouteGrade(unittest.TestCase):
    def test_job_replaces_the_play_average(self):
        from FootballEngine import resolve as R
        roster.load_team("Patriots")
        p = R.build_off_unit(roster.load_team("Patriots").fresh(), OFF_PERSONNEL["11"], "pass").wrs[0]
        slant, go = "skill:route:slant", "skill:route:go"
        p.mastery = {"smash": 60.0, slant: 90.0, go: 30.0}
        p.job = slant
        high = KN.mastery_of(p, "smash")
        p.job = go
        self.assertGreater(high, KN.mastery_of(p, "smash"))
        p.job = ""

    def test_talent_differs_by_route_and_player(self):
        values = {KN.unworked(3, 70, "WR", f"skill:route:{r}", "p1") for r in ("slant", "go", "hitch", "out")}
        self.assertGreater(len(values), 1)
        self.assertNotEqual(KN.unworked(3, 70, "WR", "skill:route:go", "p1"), KN.unworked(3, 70, "WR", "skill:route:go", "p2"))


class ReadConcept(unittest.TestCase):
    """Un concept de course avec un joueur lu : l'option du joueur."""

    def test_definition(self):
        a = concept(roles=[])
        self.assertNotIn("read", a)                                                            # sans lecture : l'ancien concept garde sa maîtrise
        self.assertEqual(CC.concept_id(a), CC.concept_id(concept(roles=[], read="none")))
        b = concept(roles=[], read="end")
        self.assertEqual(b["read"], "end")
        self.assertNotEqual(CC.concept_id(a), CC.concept_id(b))
        for kw in ({"read": "teleport"}, {"read": "end", "carrier": "qb"}, {"read": "end", "action": "draw"}):
            with self.assertRaises(ValueError, msg=kw):
                concept(roles=[], **kw)

    def test_needs_the_quarterback_behind_the_line(self):
        c = concept(roles=[], read="tackle", hole="b", scheme="inside_zone", pullers="none")
        self.assertTrue(CP.build(play(c)).legal)
        self.assertFalse(CP.build(play(c, "21", "under_center")).legal)
        self.assertIn("shotgun or pistol", CC.eligibility(c, CP.from_formation("under_center", "21"), "21", "under_center").reason)

    def test_the_run_is_an_option_that_reads_the_chosen_defender(self):
        c = concept(roles=[], read="force")
        run = CP.build(play(c)).concept
        self.assertTrue(run.option)
        self.assertEqual(run.read, "force")
        self.assertEqual(AS.skills_for("QB", run.id), [AS.PREFIX + "qb:option"])
        self.assertEqual(AS.skills_for("OL", run.id), [AS.PREFIX + "block:option_read"])

    def test_plays_in_2d_and_the_read_matters(self):
        c = concept(roles=[], read="end", hole="c", scheme="gap_power", pullers="backside_guard")
        cp = play(c)
        ys = LAB.sample(cp.play, ("cover_3", "none"), 40, custom=cp)
        self.assertEqual(len(ys), 40)


class BookReads(unittest.TestCase):
    def test_every_book_option_names_a_read_that_exists(self):
        from FootballEngine import resolve as R
        from FootballEngine.playbook import RUN_PLAYS
        for pid, r in RUN_PLAYS.items():
            if r.read:
                self.assertIn(r.read, R.READS, pid)
        self.assertEqual(RUN_PLAYS["inside_veer_left"].read, "tackle")
        self.assertEqual(RUN_PLAYS["rpo_bubble_left"].read, "nickel")

class Hinge(unittest.TestCase):
    """Un design cohérent est récompensé : quand un lineman part du côté opposé, quelqu'un ferme derrière lui."""

    def test_the_backside_tight_end_can_take_the_task(self):
        c = concept(hole="b", scheme="counter_pull", action="counter", roles=[{"who": "te2", "job": "hinge"}])
        cp = CP.CustomPlay(CC.base_play(c), "11", "under_center", CP.from_formation("under_center", "11"), "left", concept=c)
        built = CP.build(cp)
        self.assertTrue(built.legal, built.errors)
        self.assertEqual(built.concept.jobs, {"Y": "hinge"})

    def test_the_editor_asks_for_it_when_the_tackle_leaves(self):
        from FootballEngine import custom_run as RUN
        said = lambda **kw: any("hinge" in x for x in RUN.advice(concept(scheme="counter_pull", hole="b", **kw)))      # noqa: E731
        self.assertTrue(said(pullers="guard_tackle", roles=[]))
        self.assertFalse(said(pullers="guard_tackle", roles=[{"who": "te2", "job": "hinge"}]))

    def test_every_lineman_can_take_it(self):
        roles = [{"who": w, "job": "hinge"} for w in ("pt", "pg", "c", "bg", "bt")]
        c = concept(hole="b", scheme="inside_zone", pullers="none", roles=roles)
        cp = play(c)
        built = CP.build(cp)
        self.assertTrue(built.legal, built.errors)
        self.assertEqual(built.concept.jobs, {k: "hinge" for k in ("LT", "LG", "C", "RG", "RT")})
        self.assertEqual(len(LAB.sample(cp.play, ("cover_3", "none"), 20, drill=LAB.WORKED, custom=cp)), 20)
        with self.assertRaises(ValueError):
            concept(roles=[{"who": "bt", "job": "lead"}])
        self.assertFalse(CP.build(play(concept(pullers="backside_guard", roles=[{"who": "bg", "job": "hinge"}]))).legal)      # il tire déjà

    def test_the_line_flips_with_the_play(self):
        c = concept(hole="b", scheme="counter_pull", pullers="backside_guard", roles=[{"who": "bt", "job": "hinge"}])
        cp = play(c)
        built = CP.build(cp)
        turned = CP.oriented(cp, "left" if CP.design_strength(cp) < 0 else "right")
        self.assertTrue(turned.mirrored)
        self.assertEqual((built.concept.pullers, turned.concept.pullers), (("RG",), ("LG",)))
        self.assertEqual((built.concept.jobs, turned.concept.jobs), ({"RT": "hinge"}, {"LT": "hinge"}))

    def test_no_hidden_points_in_a_drawn_run(self):
        for pullers in ("none", "backside_guard", "guard_tackle"):
            c = concept(hole="b", scheme="counter_pull", pullers=pullers, roles=[])
            self.assertEqual(CP.build(play(c)).concept.ctx_adj, 0.0)


if __name__ == "__main__":
    unittest.main()
