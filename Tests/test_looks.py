import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import ai as AI, custom_play as CP, looks as LK, roster, season_tendencies as ST  # noqa: E402
from FootballEngine.game import Game  # noqa: E402


def play(motion=None, formation="shotgun", play_id="smash"):
    spots = CP.from_formation(formation, "11")
    return CP.CustomPlay(play_id, "11", "shotgun", spots, "left", motion=motion)


class Read(unittest.TestCase):
    def test_two_sightings_then_she_bets(self):
        one = {"pass|short|smash": 1}
        self.assertIsNone(LK.read(one))
        two = LK.read({"pass|short|smash": 2})
        three = LK.read({"pass|short|smash": 3})
        self.assertGreater(three["conf"], two["conf"])
        self.assertIsNone(LK.read({"pass|short|smash": 2, "run|inside|dive": 1}))
        self.assertIsNone(LK.read({"pass|short|smash": 3, "run|inside|dive": 3}))

    def test_hit_and_bait(self):
        found = LK.read({"pass|short|smash": 4}, 90)
        self.assertGreater(LK.expected(found, "pass|short|smash")[0], 0.5)          # il sort : reconnu
        self.assertGreater(LK.expected(found, "run|inside|dive")[1], 0.3)          # un autre sort : la défense est trompée
        self.assertEqual(LK.tags(found), ("pass", "short"))

    def test_look_is_formation_plus_motion(self):
        self.assertEqual(LK.formation_id("shotgun", play()), "shotgun")
        moved = CP.CustomPlay("smash", "11", "shotgun", tuple(s if s.label != "Z" else type(s)(s.label, s.group, s.dx, s.dy + 1.0) for s in play().spots), "left")
        self.assertTrue(LK.formation_id("shotgun", moved).startswith("my:"))
        self.assertNotEqual(LK.key("shotgun", None), LK.key("shotgun", "jet"))

    def test_custom_play_keeps_its_motion(self):
        cp = play("jet")
        self.assertEqual(CP.from_dict(CP.to_dict(cp)), cp)
        self.assertTrue(CP.build(cp).legal, CP.build(cp).errors)
        self.assertFalse(CP.build(play("nope")).legal)
        AI.validate_off_call(AI.OffCall("11", "pass", "smash", None, "shotgun", "jet", custom=cp))
        with self.assertRaises(ValueError):
            AI.validate_off_call(AI.OffCall("11", "pass", "smash", None, "shotgun", None, custom=cp))

    def test_season_film_carries_the_notebook(self):
        e = {"type": "pass", "situation": {"offense": "A", "defense": "B", "down": 1, "distance": 10},
             "offense_call": {"look": "trips+jet", "look_play": "pass|short|smash", "play": "smash"}, "defense_call": {}}
        data = ST.from_events([e, e])
        self.assertEqual(data["A"]["looks"]["trips+jet"]["pass|short|smash"], 2)


class Labels(unittest.TestCase):
    def test_labels_for_the_screen(self):
        rows = LK.labelled(LK.burned({"trips+jet": {"pass|short|smash": 3}, "my:00000000+none": {"run|inside|dive": 3}}), "Patriots")
        self.assertEqual({r["motion_label"] == "no motion" for r in rows}, {True, False})
        self.assertIn("Your own formation", [r["formation_label"] for r in rows])


class Spam:
    """Attaque qui répète la même procédure."""
    def __init__(self, motion):
        self.motion = motion

    def offense_call(self, s, game):
        return AI.OffCall("11", "pass", "smash", None, "shotgun", self.motion)


class InGame(unittest.TestCase):
    def test_the_defense_reads_a_repeated_look(self):
        a, b = roster.load_team("Patriots").fresh(), roster.load_team("Bills").fresh()
        g = Game(a, b, seed=3, engine="2d", keep_traces=False, controllers={"Patriots": Spam("jet")})
        r = g.play()
        mine = [e for e in r.events if (e.offense_call or {}).get("look") and e.situation.offense == "Patriots"]
        self.assertGreater(len(mine), 20)
        self.assertNotIn("read", mine[0].defense_call)
        self.assertEqual(mine[-1].defense_call["read"]["play"], "smash")
        self.assertEqual(LK.burned(g.tend["Bills"].looks["Patriots"])[0]["motion"], "jet")


if __name__ == "__main__":
    unittest.main()
