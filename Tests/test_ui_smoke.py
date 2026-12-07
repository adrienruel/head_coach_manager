"""
Test de démarrage de l'interface : la page doit s'afficher (en-tête, écran de choix d'équipe) sans erreur de script.
Utilise Chrome ou Edge en mode sans fenêtre s'il est installé (sinon le test est ignoré).
    python -m unittest Tests.test_ui_smoke -v
Ce test aurait attrapé une page vide causée par une erreur de syntaxe JavaScript.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from Game import server  # noqa: E402

BROWSERS = [r"C:\Program Files\Google\Chrome\Application\chrome.exe", r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            "/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser"]


def find_browser():
    return next((b for b in BROWSERS if os.path.exists(b)), shutil.which("chrome") or shutil.which("msedge"))


def load_page(browser, port, query=""):
    r = subprocess.run([browser, "--headless=new", "--disable-gpu", "--no-sandbox", "--enable-logging=stderr", "--v=0",
                        "--virtual-time-budget=8000", "--dump-dom", f"http://localhost:{port}/{query}"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    errors = [line.split("CONSOLE:")[1].strip() for line in r.stderr.splitlines() if "CONSOLE" in line and ("Uncaught" in line or "Error" in line)]
    main = re.search(r'<main[^>]*id="main"[^>]*>(.*?)</main>', r.stdout, re.S)
    text = re.sub(r"\s+", " ", re.sub("<[^>]+>", " ", main.group(1))).strip() if main else ""
    return {"errors": errors, "fatal": '<div id="fatal"' in r.stdout, "text": text, "dom": r.stdout}


class UiSmoke(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.browser = find_browser()
        if not cls.browser:
            raise unittest.SkipTest("Aucun navigateur (Chrome / Edge) trouvé")
        cls._cwd = os.getcwd()
        cls.tmp = tempfile.TemporaryDirectory()
        os.chdir(cls.tmp.name)
        os.makedirs("Teams")
        pd.DataFrame({"Team": ["Patriots", "Eagles"], "City": ["New England", "Philadelphia"], "Conference": ["AFC", "NFC"],
                      "Division": ["AFC East", "NFC East"]}).to_csv("Teams/team_info.csv", sep=";", index=False)
        cls.httpd, cls.port = server.bind(18765, server.Handler)
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        os.chdir(cls._cwd)
        cls.tmp.cleanup()

    def test_home_screen_renders_without_script_errors(self):
        page = load_page(self.browser, self.port)
        self.assertEqual(page["errors"], [], page["errors"])
        self.assertFalse(page["fatal"], "bannière d'erreur affichée")
        self.assertIn("Nouvelle partie", page["text"])
        self.assertIn("Charger", page["text"])                    # l'accueil est un assistant : les équipes viennent après le choix du mode

    def test_header_is_present(self):
        page = load_page(self.browser, self.port)
        self.assertIn("Draft GM", page["dom"])
        self.assertIn("Presets", page["dom"])


if __name__ == "__main__":
    unittest.main()
