"""Concepts créés par le joueur : définition, montage, tracés dessinés, jeu en 2D, apprentissage.
    python -m unittest Tests.test_custom_concept -v
"""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import ai, game as GM, roster, custom_concept as CC, custom_play as CP, geometry as G, knowledge as KN, play_lab as LAB, team_settings as TS  # noqa: E402
from Game import play_designer as PD, playbook_learning as PL  # noqa: E402

SAVE = {"team": "Patriots"}


def concept(**kw):
    return {"name": "Trail", "roles": [{"who": "n2", "route": "corner"}, {"who": "n1", "route": "path:8,0;9,6!"}, {"who": "back", "route": "flat"}], **kw}


def play(c, side="left", formation="shotgun", **changes):
    return CP.from_dict({"play": "short", "personnel": "11", "snap": "shotgun", "side": side, "concept": c, "changes": changes,
                         "spots": [[s.label, s.group, s.dx, s.dy] for s in CP.from_formation(formation, "11")]})


class Concept(unittest.TestCase):
    def test_refused_definitions(self):
        for bad in (concept(name=""), concept(name="a:b"), concept(roles=[]), concept(roles=[{"who": "n1", "route": "block"}]),
                    concept(roles=[{"who": "n1", "route": "go"}] * 2), concept(roles=[{"who": "n1", "route": "bubble"}]),
                    concept(roles=[{"who": "n1", "route": "path:90,0"}]), concept(others="tunnel")):
            with self.assertRaises(ValueError, msg=bad):
                CC.clean(bad)

    def test_mounts_on_a_side_in_read_order(self):
        built = CP.build(play(CC.clean(concept())))
        self.assertEqual(built.errors, [])
        self.assertEqual(list(built.core.values())[0], "corner")
        self.assertEqual(built.concept.read_labels[:3], tuple(built.core))
        self.assertTrue(built.concept.id.startswith("custom:Trail:"))

    def test_drawn_route_mirrors_with_the_receiver(self):
        for side in ("left", "right"):
            built = CP.build(play(CC.clean(concept()), side))
            lab = next(k for k, v in built.core.items() if v.startswith("abs:"))
            x, y = built.spots[lab]
            pts, settle = G.route_points(built.routes[lab], x, G.MID + y, 1 if y > 0 else -1)
            self.assertTrue(settle)
            self.assertLess(abs(pts[-1][1] - G.MID), abs(y), side)          # « vers l'intérieur » des deux côtés

    def test_alignment_requirement(self):
        c = CC.clean(concept(roles=[{"who": "n1", "route": "go", "need": "tight"}]))
        built = CP.build(play(c))
        self.assertIn("close to the formation", built.errors[0])

    def test_first_role_cannot_be_next_to_itself(self):
        roles = [{"who": "n1", "route": "go", "need": "near"}, {"who": "n2", "route": "flat", "need": "near"}]
        c = CC.clean(concept(roles=roles))
        self.assertEqual([r["need"] for r in c["roles"]], ["any", "near"])
        run = CC.clean({"kind": "run", "name": "Wall", "hole": "b", "scheme": "inside_zone", "pullers": "none", "action": "straight", "carrier": "back",
                        "roles": [{"who": "te", "job": "block", "need": "near"}]})
        self.assertEqual(run["roles"][0]["need"], "any")

    def test_redesign_is_a_new_thing_to_learn(self):
        a, b = CC.clean(concept()), CC.clean(concept(depth="deep"))
        self.assertNotEqual(CC.concept_id(a), CC.concept_id(b))
        self.assertEqual(CC.concept_id(a), CC.concept_id(CC.clean(concept())))

    def test_called_in_a_match(self):
        cp = play(CC.clean(concept()))

        class Coach:
            def offense_call(self, state, game):
                return ai.OffCall("11", "pass", cp.play, None, "shotgun", custom=cp)

        roster.load_team("Patriots")
        home, away = sorted(roster._LEAGUE["teams"])[:2]
        game = GM.Game(roster.load_team(home).fresh(), roster.load_team(away).fresh(), seed=3, engine="2d", controllers={home: Coach()})
        game.play()
        played = [e for e in game.events if e.offense_call and e.offense_call.get("concept")]
        self.assertGreater(len(played), 10)
        self.assertTrue(any(e.type == "pass" and e.yards > 0 for e in played))
        self.assertLess(played[0].offense_call["mastery"], KN.NEUTRAL)          # concept neuf : mal su

    def test_lab_plays_it(self):
        cp = play(CC.clean(concept()))
        self.assertEqual(len(LAB.sample(cp.play, ("cover_3", "none"), 20, drill=LAB.WORKED, custom=cp)), 20)


class Saved(unittest.TestCase):
    def setUp(self):
        self.old, self.dir = TS.PATH, tempfile.TemporaryDirectory()
        TS.PATH = os.path.join(self.dir.name, "team_settings.json")
        TS._cache["mtime"] = None

    def tearDown(self):
        TS.PATH = self.old
        TS._cache["mtime"] = None
        self.dir.cleanup()

    def test_saving_a_play_saves_its_concept_and_it_gets_practised(self):
        design = CP.to_dict(play(CC.clean(concept())))
        self.assertEqual(PD.preview(SAVE, {"design": design})["errors"], [])
        PD.save_play(SAVE, {"name": "My trail", "design": design})
        key = PL.my_concepts("Patriots")[0]
        self.assertIn(key, PL.user_week_plays({"team": "Patriots", "year": 2026}))
        self.assertEqual(PL.play_label(key), "Trail")
        with self.assertRaises(ValueError):
            PD.delete_concept(SAVE, {"name": "Trail"})
        PD.delete_play(SAVE, {"name": "My trail"})
        self.assertEqual(PD.delete_concept(SAVE, {"name": "Trail"})["my_concepts"], [])

    def test_preview_keeps_a_drawn_route_on_a_free_player(self):
        design = CP.to_dict(play(CC.clean(concept())))
        lab = CP.build(play(CC.clean(concept()))).free[0]
        out = PD.preview(SAVE, {"design": {**design, "changes": {lab: "path:9,3"}}})
        self.assertEqual((out["errors"], out["dropped"]), ([], []))
        self.assertTrue(out["assigned"][lab].startswith("abs:"))

    def test_a_new_concept_starts_low(self):
        PD.save_concept(SAVE, {"concept": concept()})
        self.assertLess(PD.concepts_view(SAVE)[0]["mastery"], KN.NEUTRAL)


if __name__ == "__main__":
    unittest.main()
