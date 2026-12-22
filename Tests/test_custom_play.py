"""Jeu personnalisé : règles, effet dans le moteur 2D, jeu en match.
    python -m unittest Tests.test_custom_play -v
"""
import dataclasses
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import ai, custom_play as CP, game as GM, play_lab as L, roster  # noqa: E402


def smash(**kw):
    base = dict(play="smash", personnel="11", snap="shotgun", spots=CP.from_formation("shotgun", "11"), side="left")
    return CP.CustomPlay(**{**base, **kw})


class Build(unittest.TestCase):
    def test_core_is_imposed_and_free_players_can_change(self):
        built = CP.build(smash())
        self.assertEqual(built.errors, [])
        for lab, job in built.core.items():
            self.assertEqual(built.routes[lab], job)
        lab = built.free[0]
        self.assertEqual(CP.build(smash(changes={lab: "post"})).routes[lab], "post")

    def test_refusals(self):
        built = CP.build(smash())
        core, free = next(iter(built.core)), built.free[0]
        for bad in (smash(changes={core: "go"}), smash(changes={free: "bubble"}), smash(changes={free: "teleport"}),
                    smash(side="both"), smash(spots=smash().spots[:4])):
            self.assertFalse(CP.build(bad).legal, bad.changes)

    def test_covered_player_blocks(self):
        spots = tuple(dataclasses.replace(s, dx=-0.4) if s.label == "SL" else s for s in CP.from_formation("shotgun", "11"))
        built = CP.build(smash(spots=spots, side="right"))
        covered = [lab for lab, route in built.routes.items() if route == "block" and lab not in built.free]
        self.assertTrue(built.legal and covered, built)

    def test_run_keeps_formation_and_refuses_routes(self):
        run = CP.CustomPlay("inside_left", "11", "shotgun", CP.from_formation("shotgun", "11"), "left")
        self.assertEqual(CP.build(run).errors, [])
        self.assertFalse(CP.build(dataclasses.replace(run, changes={"X": "go"})).legal)
        self.assertFalse(CP.build(dataclasses.replace(run, side="right")).legal)


class Sniffer(unittest.TestCase):
    def test_off_ball_tight_end_leads_like_a_fullback(self):
        spots = tuple(dataclasses.replace(s, dx=-4.0, dy=-1.0) if s.group == "TE" else dataclasses.replace(s, dx=-0.4) if s.label == "Z" else s
                      for s in CP.from_formation("under_center", "11"))
        cp = CP.CustomPlay("iso_left", "11", "under_center", spots, "left")
        self.assertEqual(CP.build(cp).core, {"RB": "carry", "Y": "lead"})
        self.assertGreater(len(L.sample("iso_left", ("cover_3", "none"), 20, custom=cp)), 0)


class Engine(unittest.TestCase):
    def test_changes_reach_the_2d_engine(self):
        free = CP.build(smash()).free[:2]
        call = ("cover_3", "none")
        base = L.sample("smash", call, 40, custom=smash())
        self.assertNotEqual(L.sample("smash", call, 40, custom=smash(changes={lab: "go" for lab in free})), base)

    def test_call_is_validated(self):
        cp = smash()
        ai.validate_off_call(ai.OffCall("11", "pass", "smash", None, "shotgun", custom=cp))
        with self.assertRaises(ValueError):
            ai.validate_off_call(ai.OffCall("11", "pass", "slant", None, "shotgun", custom=cp))

    def test_custom_play_in_a_match(self):
        spots = tuple(dataclasses.replace(s, dy=20.0) if s.label == "X" else s for s in CP.from_formation("shotgun", "11"))
        cp = smash(spots=spots)

        class Coach:
            def offense_call(self, state, game):
                return ai.OffCall("11", "pass", "smash", None, "shotgun", custom=cp)

        roster.load_team("Patriots")
        home, away = sorted(roster._LEAGUE["teams"])[:2]
        game = GM.Game(roster.load_team(home).fresh(), roster.load_team(away).fresh(), seed=3, engine="2d", controllers={home: Coach()})
        game.play()
        played = [e for e in game.events if e.offense_call and e.offense_call.get("custom")]
        self.assertGreater(len(played), 10)


if __name__ == "__main__":
    unittest.main()
