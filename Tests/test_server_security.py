"""
Sécurité du serveur local et des presets : noms de preset validés, requêtes d'origine étrangère refusées,
un match raté ne devient jamais un 0-0.
    python -m unittest Tests.test_server_security -v
"""
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from Game import presets, server  # noqa: E402


class PresetNames(unittest.TestCase):
    def test_traversal_and_absolute_paths_are_rejected(self):
        victim = tempfile.mkdtemp()
        for bad in (victim, "../..", "..", "a/b", "a\\b", "", ".", "x" * 200, None, 5):
            with self.assertRaises(ValueError):
                presets.delete(bad)
        self.assertTrue(os.path.isdir(victim))

    def test_regular_names_are_accepted(self):
        for ok in ("base", "ready", "autosave", "save_20261215_221200", "scenario_rebuild"):
            self.assertTrue(presets._path(ok).endswith(ok))


class LocalOnlyServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = server.GameServer(("127.0.0.1", 0), server.Handler)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def call(self, method, path, body=b"{}", headers=None):
        h = {"Content-Type": "application/json", **(headers or {})}
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=body if method == "POST" else None, headers=h, method=method)
        try:
            with urllib.request.urlopen(req) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code

    def test_foreign_origin_is_refused(self):
        self.assertEqual(self.call("POST", "/api/nope", headers={"Origin": "https://evil.example"}), 403)
        self.assertEqual(self.call("GET", "/api/nope", headers={"Origin": "https://evil.example"}), 403)

    def test_foreign_host_is_refused(self):
        self.assertEqual(self.call("POST", "/api/nope", headers={"Host": "evil.example"}), 403)

    def test_text_plain_post_is_refused(self):
        self.assertEqual(self.call("POST", "/api/nope", headers={"Content-Type": "text/plain"}), 415)

    def test_malformed_body_gets_an_answer(self):
        self.assertEqual(self.call("POST", "/api/nope", body=b"{not json"), 400)

    def test_local_origin_passes_through(self):
        self.assertEqual(self.call("POST", "/api/nope", headers={"Origin": f"http://localhost:{self.port}"}), 404)


class FailedGameIsNotAScore(unittest.TestCase):
    def test_exception_propagates(self):
        from Games import play_season
        with self.assertRaises(RuntimeError):
            play_season._simulate_single_game("Equipe inconnue A", "Equipe inconnue B", "1999", "X_1")


if __name__ == "__main__":
    unittest.main()
