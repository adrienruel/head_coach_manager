"""Fronts défensifs créés par le joueur."""
import os
import tempfile
import unittest

from FootballEngine import ai, assignments as AS, custom_front as CF, game as GM, geometry as G, knowledge as KN, resolve as R, roster, team_settings as TS
from FootballEngine.playbook import DEF_PERSONNEL, front_allowed
from Game import front_designer as FD, live_match, playbook_learning as PL

SAVE = {"team": "Patriots", "year": 2026}


def front(personnel="4-3", base="base", **kw):
    d = {"name": "Wall", "personnel": personnel, "spots": CF.start(personnel, base)}
    d.update(kw)
    return CF.clean(d)


class Front(unittest.TestCase):
    def test_start_positions_are_legal_for_every_book_front(self):
        from FootballEngine.playbook import DEF_FRONTS
        for f in DEF_FRONTS.values():
            for personnel in f.personnel:
                front(personnel, f.id)

    def test_illegal(self):
        spots = CF.start("4-3")
        for bad in (spots[:-1], [[*spots[0][:2], -1.0, 0.0]] + spots[1:], [spots[0], [*spots[1][:2], 1.0, spots[0][3]]] + spots[2:]):
            with self.assertRaises(ValueError):
                front(spots=bad)

    def test_line_must_stay_balanced(self):
        def line(*ys):
            return [[s[0], s[1], s[2], ys[i] if s[1] == "DL" else s[3]] for i, s in enumerate(CF.start("4-3"))]

        for ys in ((-1, 2, 4, 6), (-7, -6, 1, 3), (1, 2, 3, 4)):
            with self.assertRaises(ValueError):
                front(spots=line(*ys))
        front(spots=line(-6, -1, 1, 6))

    def test_id_changes_with_alignment_not_name(self):
        a = front()
        self.assertNotEqual(CF.front_id(a), CF.front_id(front(base="wide_9")))
        self.assertEqual(CF.front_id(a).split(":")[-1], CF.front_id(front(name="Other")).split(":")[-1])

    def test_engine_lines_up_the_players_there(self):
        d = front(base="wide_9")
        roster.load_team("Patriots")
        th = roster.load_team("Patriots").fresh()
        off = R.build_off_unit(th, __import__("FootballEngine.playbook", fromlist=["x"]).OFF_PERSONNEL["11"], "pass")
        dfn = R.build_def_unit(roster.load_team("Patriots").fresh(), DEF_PERSONNEL["4-3"])
        dfn.front = CF.front_id(d)
        self.assertTrue(front_allowed(dfn.front, "4-3"))
        slots = G.offense_alignment(off, "shotgun", 30.0, G.MID)
        out, _jobs = G.defense_alignment(dfn, "cover_3", dfn.dl, slots, 30.0, G.MID)
        got = sorted((s.x - 30.0, round(s.y - G.MID, 2)) for s in out if s.group in ("DL", "LB"))
        self.assertEqual(got, sorted((s[2], s[3]) for s in d["spots"]))

    def test_new_front_is_unlearned_but_linemen_have_technique(self):
        key = f"front:{CF.front_id(front())}"
        dl = R.build_def_unit(roster.load_team("Patriots").fresh(), DEF_PERSONNEL["4-3"]).dl[0]
        dl.mastery = {}
        self.assertEqual(KN.own_mastery(dl, key), 0.0)
        self.assertTrue(AS.skills_for("DL", key))
        self.assertGreater(KN.mastery_of(dl, key), 20.0)

    def test_called_in_a_match(self):
        key = CF.front_id(front())

        class Coach:
            def defense_call(self, state, off_personnel, game):
                return ai.DefCall("4-3", "cover_3", front=key)

        roster.load_team("Patriots")
        home, away = sorted(roster._LEAGUE["teams"])[:2]
        game = GM.Game(roster.load_team(home).fresh(), roster.load_team(away).fresh(), seed=3, engine="2d", controllers={home: Coach()})
        game.play()
        self.assertGreater(sum(1 for e in game.events if (e.defense_call or {}).get("front") == key), 10)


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
        FD.save_front(SAVE, {"name": "Wall", "design": {"personnel": "4-3", "spots": CF.start("4-3")}})
        key = PL.my_fronts("Patriots")[0]
        self.assertEqual(PL.def_key_label(key), "Wall")
        option = live_match.options("Patriots")["front"][0]
        self.assertEqual(f"front:{option['id']}", key)
        call = {"personnel": "4-3", "coverage": "cover_3", "front": option["id"]}
        self.assertEqual(live_match.LiveMatch._validate("defense", {"call": call}, "Patriots")["front"], option["id"])
        FD.delete_front(SAVE, {"name": "Wall"})
        self.assertEqual(PL.my_fronts("Patriots"), [])


class Stack335(unittest.TestCase):
    """Package 3-3-5 (trois linemen, trois linebackers, cinq defensive backs) et front « 3-3 stack »."""

    def test_package_exists_and_has_its_fronts(self):
        p = DEF_PERSONNEL["3-3-5"]
        self.assertEqual((p.dl, p.lb, p.cb, p.s), (3, 3, 3, 2))
        for f in ("base", "stack_33"):
            self.assertTrue(front_allowed(f, "3-3-5"), f)
        self.assertFalse(front_allowed("stack_33", "4-3"))

    def test_stack_puts_each_linebacker_behind_a_lineman(self):
        spots = CF.start("3-3-5", "stack_33")
        dl = sorted(s[3] for s in spots if s[1] == "DL")
        lb = sorted(s[3] for s in spots if s[1] == "LB")
        self.assertEqual(dl, lb)
        CF.clean({"name": "Stack", "personnel": "3-3-5", "spots": spots})

    def test_designer_offers_the_package(self):
        self.assertIn("3-3-5", FD.view(SAVE, "3-3-5")["personnel"])
        self.assertIn("stack_33", [f["id"] for f in FD.view(SAVE, "3-3-5")["fronts"]])

    def test_a_match_with_the_package_runs_in_both_engines(self):
        roster.load_team("Patriots")
        home, away = sorted(roster._LEAGUE["teams"])[:2]

        class Coach:
            def defense_call(self, state, personnel, game):
                return ai.DefCall("3-3-5", "cover_3", "none", (None, None), False, 0.5, "stack_33")

        for engine in ("abstract", "2d"):
            game = GM.Game(roster.load_team(home).fresh(), roster.load_team(away).fresh(), seed=4, engine=engine, controllers={away: Coach()})
            game.play()
            self.assertGreater(len([e for e in game.events if e.defense_call and e.defense_call.get("personnel") == "3-3-5"]), 10, engine)


if __name__ == "__main__":
    unittest.main()


class FrontBacks(unittest.TestCase):
    """Corners et safeties placés par le joueur (facultatif)."""

    def test_backs_are_optional_all_or_none(self):
        front()
        d = front(spots=CF.start("4-3", backs=True))
        self.assertEqual(sorted({s[1] for s in d["spots"]}), ["CB", "DL", "LB", "S"])
        with self.assertRaises(ValueError):
            front(spots=CF.start("4-3", backs=True)[:-1])

    def test_ids_differ_with_backs(self):
        self.assertNotEqual(CF.front_id(front()), CF.front_id(front(spots=CF.start("4-3", backs=True))))

    def test_box_counts_safeties(self):
        spots = CF.start("4-3", backs=True)
        for s in spots:
            if s[0] == "S1":
                s[2], s[3] = 5.5, 2.5
        d = front(spots=spots)
        before = CF.box(front(spots=CF.start("4-3", backs=True)))
        self.assertEqual(CF.box(d)["safeties"], before["safeties"] + 1)
        self.assertEqual(CF.box(d)["total"], before["total"] + 1)

    def test_engine_lines_up_the_backs_there_and_keeps_their_job(self):
        spots = CF.start("4-3", backs=True)
        for s in spots:
            if s[0] == "S1":
                s[2], s[3] = 4.0, 3.0
            if s[1] == "CB":
                s[2] = 1.0
        d = front(spots=spots)
        from FootballEngine.playbook import OFF_PERSONNEL
        th = roster.load_team("Patriots").fresh()
        off = R.build_off_unit(th, OFF_PERSONNEL["11"], "pass")
        dfn = R.build_def_unit(roster.load_team("Patriots").fresh(), DEF_PERSONNEL["4-3"])
        dfn.front = CF.front_id(d)
        slots = G.offense_alignment(off, "shotgun", 30.0, G.MID)
        out, jobs = G.defense_alignment(dfn, "cover_3", dfn.dl, slots, 30.0, G.MID)
        got = sorted((round(s.x - 30.0, 2), round(s.y - G.MID, 2)) for s in out if s.group in ("CB", "S"))
        self.assertEqual(got, sorted((s[2], s[3]) for s in d["spots"] if s[1] in ("CB", "S")))
        self.assertTrue(all(id(s.player) in jobs for s in out if s.group in ("CB", "S")))

    def test_designer_preview_reports_box(self):
        out = FD.preview(SAVE, {"design": {"personnel": "4-3", "spots": CF.start("4-3", backs=True)}})
        self.assertEqual(out["error"], "")
        self.assertTrue(out["box"]["placed"])
        self.assertTrue(all(s[1] in ("DL", "LB", "CB", "S") for s in out["design"]["spots"]))
        self.assertEqual(len(FD.view(SAVE, "nickel")["backs"]), 5)
