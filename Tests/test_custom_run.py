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


if __name__ == "__main__":
    unittest.main()
