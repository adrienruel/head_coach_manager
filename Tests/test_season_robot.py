"""
Le jeu joué dans un vrai navigateur par Tests/season_robot.py, sur une copie du projet. Ignoré sans Playwright, sans navigateur ou sans ligue de départ.
    python -m unittest Tests.test_season_robot                      intersaison en mode Coach, tous les écrans (1 à 2 minutes)
    FULL_SEASON=1 python -m unittest Tests.test_season_robot        une saison entière dans chaque mode, playoffs compris (une demi-heure)
"""
import os
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
from Tests import season_robot  # noqa: E402


def ready():
    try:
        import playwright.sync_api  # noqa: F401
    except ImportError:
        return "Playwright is not installed (pip install playwright)"
    if not season_robot.find_browser():
        return "No browser (Chrome / Edge) found"
    presets = os.path.join(ROOT, "Game", "presets")
    if not any(os.path.isdir(os.path.join(presets, n)) for n in ("base", "ready")):
        return "No starting league in Game/presets"
    return ""


@unittest.skipIf(ready(), ready())
class SeasonRobot(unittest.TestCase):
    def play(self, mode, **kw):
        r = season_robot.run(mode, log=lambda *_: None, **kw)
        self.assertTrue(r.finished and not r.problems, season_robot.report(r))

    def test_an_offseason_can_be_played_from_the_browser(self):
        self.play("coach", until="preseason", quick=True)

    @unittest.skipUnless(os.environ.get("FULL_SEASON"), "FULL_SEASON=1 to play a full season in every mode")
    def test_a_full_season_can_be_played_in_every_mode(self):
        for mode in season_robot.MODES:
            with self.subTest(mode=mode):
                self.play(mode, team="49ers", quick=True)


class RobotCopy(unittest.TestCase):
    def test_the_robot_works_on_a_copy_without_the_git_history(self):
        with tempfile.TemporaryDirectory() as src, tempfile.TemporaryDirectory() as dst:
            os.makedirs(os.path.join(src, ".git"))
            os.makedirs(os.path.join(src, "Game", "__pycache__"))
            open(os.path.join(src, "Game", "a.py"), "w").close()
            season_robot.copy_project(os.path.join(dst, "copy"), src)
            self.assertEqual(sorted(os.listdir(os.path.join(dst, "copy"))), ["Game"])
            self.assertEqual(os.listdir(os.path.join(dst, "copy", "Game")), ["a.py"])


if __name__ == "__main__":
    unittest.main()
