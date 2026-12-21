"""Couvertures créées par le joueur : missions et règles."""
import os
import random
import tempfile
import unittest

from FootballEngine import ai, custom_coverage as CC, front_lab as LAB, game as GM, geometry as G, knowledge as KN, plays2d, resolve as R, roster, team_settings as TS
from FootballEngine.playbook import COVERAGES, DEF_PERSONNEL
from Game import coverage_designer as CD, live_match, playbook_learning as PL


def coverage(players=None, preset="Cover 3", personnel="4-3"):
    return CC.clean({"name": "Web", "personnel": personnel, "players": CC.presets(personnel)[preset] if players is None else players})


class Coverage(unittest.TestCase):
    def jobs(self, d):
        roster.load_team("Patriots")
        off = R.build_off_unit(roster.load_team("Patriots").fresh(), __import__("FootballEngine.playbook", fromlist=["x"]).OFF_PERSONNEL["11"])
        dfn = R.build_def_unit(roster.load_team("Patriots").fresh(), DEF_PERSONNEL["4-3"])
        slots = G.offense_alignment(off, "shotgun", 50.0, G.MID)
        _, jobs = G.defense_alignment(dfn, CC.coverage_id(d), dfn.dl, slots, 50.0, G.MID)
        return dfn, slots, jobs

    def test_jobs_and_rules(self):
        d = coverage([{"who": "cb1", "job": "man_left_1", "rule": "press"}, {"who": "s1", "job": "deep_middle", "rule": "match"},
                      {"who": "lb1", "job": "man_left_3"}])
        dfn, slots, jobs = self.jobs(d)
        self.assertEqual(jobs[id(dfn.cb[0])].kind, "man")
        self.assertTrue(jobs[id(dfn.cb[0])].press)
        self.assertTrue(jobs[id(dfn.s[0])].match and jobs[id(dfn.s[0])].deep)
        self.assertEqual(len(jobs), 11)

    def test_family_and_presets(self):
        self.assertEqual(COVERAGES[CC.coverage_id(coverage(preset="Man, one deep"))].family, "man")
        for personnel in DEF_PERSONNEL:
            for name in CC.presets(personnel):
                coverage(preset=name, personnel=personnel)
        for p in LAB._plays():
            for d in (coverage([]), coverage(preset="Man, one deep"), coverage([{**r, "rule": "match"} for r in coverage()["players"]])):
                LAB.yards(p, None, "4-3", 3, coverage=CC.coverage_id(d))

    def test_bad_definitions(self):
        for players in ([{"who": "cb9", "job": "deep_middle"}], [{"who": "cb1", "job": "moon"}], [{"who": "cb1", "job": "deep_middle"}] * 2):
            with self.assertRaises(ValueError):
                coverage(players)

    def test_new_coverage_is_unlearned(self):
        key = f"cov:{CC.coverage_id(coverage())}"
        cb = R.build_def_unit(roster.load_team("Patriots").fresh(), DEF_PERSONNEL["4-3"]).cb[0]
        cb.mastery = {"cov:cover_3": 80.0}
        self.assertEqual(KN.own_mastery(cb, key), 0.0)
        self.assertAlmostEqual(KN.mastery_of(cb, key), 56.0)

    def test_called_in_a_match(self):
        key = CC.coverage_id(coverage())

        class Coach:
            def defense_call(self, state, off_personnel, game):
                return ai.DefCall("4-3", key, "none")

        roster.load_team("Patriots")
        home, away = sorted(roster._LEAGUE["teams"])[:2]
        game = GM.Game(roster.load_team(home).fresh(), roster.load_team(away).fresh(), seed=3, engine="2d", controllers={home: Coach()})
        game.play()
        self.assertGreater(sum(1 for e in game.events if (e.defense_call or {}).get("coverage") == key), 10)


class Saved(unittest.TestCase):
    def setUp(self):
        self.old, self.dir = TS.PATH, tempfile.TemporaryDirectory()
        TS.PATH = os.path.join(self.dir.name, "team_settings.json")
        TS._cache["mtime"] = None

    def tearDown(self):
        TS.PATH = self.old
        TS._cache["mtime"] = None
        self.dir.cleanup()

    def test_save_call_and_practise(self):
        save = {"team": "Patriots", "year": 2026}
        CD.save_coverage(save, {"name": "Web", "design": {"personnel": "4-3", "players": CC.presets("4-3")["Cover 2"]}})
        key = PL.my_coverages("Patriots")[0]
        self.assertEqual(PL.def_key_label(key), "Web")
        option = live_match.options("Patriots")["coverage"][0]
        call = {"personnel": "4-3", "coverage": option["id"], "blitz": "none"}
        self.assertEqual(live_match.LiveMatch._validate("defense", {"call": call}, "Patriots")["coverage"], option["id"])
        with self.assertRaises(ValueError):
            live_match.LiveMatch._validate("defense", {"call": {**call, "personnel": "nickel"}}, "Patriots")
        CD.delete_coverage(save, {"name": "Web"})
        self.assertEqual(PL.my_coverages("Patriots"), [])


if __name__ == "__main__":
    unittest.main()


class Reads(unittest.TestCase):
    def test_book_cover_4_and_presets_read_number_two(self):
        d = coverage(preset="Palms")
        d = CC.clean({**d, "reads": {"left": CC.PALMS, "right": CC.QUARTERS}})
        dfn, _, jobs = Coverage().jobs(d)
        self.assertEqual(sum(1 for j in jobs.values() if j.read), 4)
        self.assertEqual(d["reads"]["left"]["out"], ["2", "1"])
        roster.load_team("Patriots")
        off = R.build_off_unit(roster.load_team("Patriots").fresh(), __import__("FootballEngine.playbook", fromlist=["x"]).OFF_PERSONNEL["11"])
        _, book = G.defense_alignment(dfn, "cover_4", dfn.dl, G.offense_alignment(off, "shotgun", 50.0, G.MID), 50.0, G.MID)
        self.assertEqual(sum(1 for j in book.values() if j.read), 4)

    def test_sides_can_be_mixed(self):
        players = CC.side_style("4-3", "left", "palms") + CC.side_style("4-3", "right", "man")
        d = CC.clean({"name": "Mix", "personnel": "4-3", "players": players, "reads": {"left": CC.PALMS}})
        self.assertEqual(list(d["reads"]), ["left"])
        for p in LAB._plays():
            LAB.yards(p, None, "4-3", 3, coverage=CC.coverage_id(d))

    def test_bad_rule(self):
        with self.assertRaises(ValueError):
            CC.clean({"name": "x", "personnel": "4-3", "players": CC.side_style("4-3", "left", "palms"), "reads": {"left": {"out": ["3", "1"]}}})


class Review(unittest.TestCase):
    def test_reads_count_receivers_after_the_motion(self):
        roster.load_team("Patriots")
        off = R.build_off_unit(roster.load_team("Patriots").fresh(), __import__("FootballEngine.playbook", fromlist=["x"]).OFF_PERSONNEL["11"])
        dfn = R.build_def_unit(roster.load_team("Patriots").fresh(), DEF_PERSONNEL["4-3"])
        slots = G.offense_alignment(off, "shotgun", 50.0, G.MID)
        defs, jobs = G.defense_alignment(dfn, "cover_4", dfn.dl, slots, 50.0, G.MID)
        w = plays2d.World(random.Random(0), 50.0, G.MID, slots, defs, jobs, False)
        mover = next(b for b in w.off if b.group == "WR" and b.y0 > G.MID)
        mover.y0 = G.MID - 20.0                                                   # parti à droite en motion
        left = plays2d._numbers(w, w.body(dfn.cb[0]), "left")
        right = plays2d._numbers(w, w.body(dfn.cb[1]), "right")
        self.assertNotIn(mover.p, left)
        self.assertIs(right[0], mover.p)

    def test_mirror_for_right_side_trips(self):
        d = CC.mirror(coverage(preset="Trips"))
        self.assertEqual(list(d["reads"]), ["right"])
        self.assertIn("poach_right", [r["job"] for r in d["players"]])
        self.assertEqual(CC.mirror(d)["players"], coverage(preset="Trips")["players"])
