"""Écran de création : aperçu, enregistrement, appel en match.
    python -m unittest Tests.test_play_designer -v
"""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import custom_play as CP, team_settings as TS  # noqa: E402
from FootballEngine.playbook import OFF_PERSONNEL  # noqa: E402
from Game import live_match, play_designer as PD  # noqa: E402

SAVE = {"team": "Patriots"}


class Designer(unittest.TestCase):
    def setUp(self):
        self.old, self.dir = TS.PATH, tempfile.TemporaryDirectory()
        TS.PATH = os.path.join(self.dir.name, "team_settings.json")
        TS._cache["mtime"] = None

    def tearDown(self):
        TS.PATH = self.old
        TS._cache["mtime"] = None
        self.dir.cleanup()

    def design(self, **kw):
        return {**PD.view(SAVE)["start"], "play": "smash", "side": "left", "choice": 0, "changes": {}, **kw}

    def test_every_preset_is_a_legal_start(self):
        for personnel in OFF_PERSONNEL:
            for f in PD.presets(personnel):
                start = PD.view(SAVE, personnel, f["id"])["start"]
                self.assertEqual(PD.preview(SAVE, {"design": {**start, "play": "deep", "side": "both"}})["errors"], [], (personnel, f["id"]))

    def test_preview_drops_a_change_on_a_core_player(self):
        first = PD.preview(SAVE, {"design": self.design()})
        core = next(iter(first["core"]))
        out = PD.preview(SAVE, {"design": self.design(changes={core: "go"})})
        self.assertEqual((out["errors"], out["dropped"], out["design"]["changes"]), ([], [core], {}))

    def test_illegal_formation_is_reported(self):
        d = self.design()
        d["spots"] = [[lab, g, 1.0, dy] for lab, g, dx, dy in d["spots"]]
        self.assertTrue(PD.preview(SAVE, {"design": d})["errors"])

    def test_formation_save_and_delete(self):
        design = self.design()
        saved = PD.save_formation(SAVE, {"name": "Doubles", "design": design})["my_formations"]
        self.assertEqual(PD.view(SAVE)["my_formations"], saved)
        self.assertTrue(any(c["ok"] for c in PD.preview(SAVE, {"design": design})["concepts"]))
        bad = {**design, "spots": design["spots"][:4]}
        for body in ({"name": "", "design": design}, {"name": "Broken", "design": bad}):
            with self.assertRaises(ValueError):
                PD.save_formation(SAVE, body)
        self.assertEqual(PD.delete_formation(SAVE, {"name": "Doubles"})["my_formations"], [])

    def test_a_new_play_is_labelled_by_the_engine(self):
        """À la création, le moteur joue le jeu contre toutes les défenses et lui met ses étiquettes ; un dessin modifié repart de zéro."""
        PD.save_play(SAVE, {"name": "My smash", "design": {**self.design(), "beats": ["cover_1"]}})
        try:
            self.assertIsNone(PD.saved_play(SAVE["team"], "My smash").beats)          # une étiquette se gagne sur le terrain
            found = PD.label_play(SAVE["team"], "My smash", 60)
            self.assertEqual(list(PD.saved_play(SAVE["team"], "My smash").beats), found)
        finally:
            PD.delete_play(SAVE, {"name": "My smash"})

    def test_save_call_and_delete(self):
        PD.save_play(SAVE, {"name": "My smash", "design": self.design()})
        self.assertIsNotNone(PD.saved_play("Patriots", "My smash"))
        answer = live_match.LiveMatch._validate("offense", {"call": {"custom": "My smash"}}, "Patriots")
        self.assertEqual(answer["custom"], "My smash")
        with self.assertRaises(ValueError):
            live_match.LiveMatch._validate("offense", {"call": {"custom": "nope"}}, "Patriots")
        self.assertEqual(PD.delete_play(SAVE, {"name": "My smash"})["saved"], [])


if __name__ == "__main__":
    unittest.main()
