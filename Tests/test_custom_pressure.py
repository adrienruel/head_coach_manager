"""Systèmes de pression créés par le joueur : de 0 à 11 rushers."""
import os
import tempfile
import unittest

from FootballEngine import ai, custom_pressure as CP, front_lab as LAB, game as GM, knowledge as KN, plays2d, resolve as R, roster, team_settings as TS
from FootballEngine.playbook import DEF_PERSONNEL, blitz_of
from Game import live_match, playbook_learning as PL, pressure_designer as PD


def pressure(who=None, personnel="4-3", **kw):
    rushers = CP.default_rushers(personnel) if who is None else [{"who": w, **kw} for w in who]
    return CP.clean({"name": "Heat", "personnel": personnel, "rushers": rushers})


class Pressure(unittest.TestCase):
    def test_from_zero_to_eleven(self):
        roster.load_team("Patriots")
        dfn = R.build_def_unit(roster.load_team("Patriots").fresh(), DEF_PERSONNEL["4-3"])
        for who in ([], ["s1"], CP.slots("4-3")):
            sent = plays2d._rushers(dfn, blitz_of(CP.pressure_id(pressure(who))))
            self.assertEqual(len(sent), len(who))
        for p in LAB._plays():
            for who in ([], CP.slots("4-3")):
                LAB.yards(p, None, "4-3", 3, CP.pressure_id(pressure(who)))

    def test_bad_definitions(self):
        for who, kw in ((["dl1", "dl1"], {}), (["cb9"], {}), (["dl1"], {"path": "z_left"}), (["dl1"], {"timing": "later"})):
            with self.assertRaises(ValueError):
                pressure(who, **kw)

    def test_stunt_and_identity(self):
        self.assertFalse(CP.stunts(pressure()))
        self.assertTrue(CP.stunts(pressure(["dl1"], path="a_left")))
        self.assertNotEqual(CP.pressure_id(pressure(["lb1"])), CP.pressure_id(pressure(["lb1"], timing="delayed")))

    def test_new_pressure_is_unlearned(self):
        key = f"blitz:{CP.pressure_id(pressure(['lb1']))}"
        lb = R.build_def_unit(roster.load_team("Patriots").fresh(), DEF_PERSONNEL["4-3"]).lb[0]
        lb.mastery = {"blitz:lb": 80.0}
        self.assertEqual(KN.own_mastery(lb, key), 0.0)
        self.assertAlmostEqual(KN.mastery_of(lb, key), 56.0)

    def test_called_in_a_match(self):
        key = CP.pressure_id(pressure(["dl1", "dl4", "lb1", "lb2", "s1"], path="free"))

        class Coach:
            def defense_call(self, state, off_personnel, game):
                return ai.DefCall("4-3", "cover_1", key)

        roster.load_team("Patriots")
        home, away = sorted(roster._LEAGUE["teams"])[:2]
        game = GM.Game(roster.load_team(home).fresh(), roster.load_team(away).fresh(), seed=3, engine="2d", controllers={home: Coach()})
        game.play()
        self.assertGreater(sum(1 for e in game.events if (e.defense_call or {}).get("blitz") == key), 10)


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
        PD.save_pressure(save, {"name": "Heat", "design": {"personnel": "4-3", "rushers": CP.default_rushers("4-3")}})
        key = PL.my_pressures("Patriots")[0]
        self.assertEqual(PL.def_key_label(key), "Heat")
        option = live_match.options("Patriots")["blitz"][0]
        call = {"personnel": "4-3", "coverage": "cover_3", "blitz": option["id"]}
        self.assertEqual(live_match.LiveMatch._validate("defense", {"call": call}, "Patriots")["blitz"], option["id"])
        with self.assertRaises(ValueError):
            live_match.LiveMatch._validate("defense", {"call": {**call, "personnel": "nickel"}}, "Patriots")
        PD.delete_pressure(save, {"name": "Heat"})
        self.assertEqual(PL.my_pressures("Patriots"), [])


if __name__ == "__main__":
    unittest.main()
