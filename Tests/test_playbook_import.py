"""Import d'un playbook rendu par une IA : contexte, contrôles, écriture."""
import json
import os
import tempfile
import unittest

from FootballEngine import team_settings as TS
from Game import playbook_import as PI

SAVE = {"team": "Patriots", "year": 2026}


class Import(unittest.TestCase):
    def setUp(self):
        self.old, self.dir = TS.PATH, tempfile.TemporaryDirectory()
        TS.PATH = os.path.join(self.dir.name, "team_settings.json")
        TS._cache["mtime"] = None

    def tearDown(self):
        TS.PATH = self.old
        TS._cache["mtime"] = None
        self.dir.cleanup()

    def test_the_example_of_the_context_imports_entirely(self):
        text = PI.context(SAVE)
        example = text.split("```json")[1].split("```")[0]
        report = PI.check(SAVE, {"text": example})
        self.assertEqual([x for x in report["items"] if x["status"] == "error"], [])
        self.assertEqual(TS.get("Patriots").get("custom_plays"), None)                   # vérifier n'écrit rien
        done = PI.apply(SAVE, {"text": "Here is your file:\n```json\n" + example + "\n```"})
        self.assertEqual(done["imported"], 7)
        self.assertEqual(len(TS.get("Patriots")["custom_plays"]), 2)
        again = PI.apply(SAVE, {"text": example})
        self.assertEqual(len(TS.get("Patriots")["custom_plays"]), 2)
        self.assertIn("replaces", again["items"][0]["message"])

    def test_bad_items_are_reported_and_the_rest_imports(self):
        data = PI.example()
        data["formations"].append({"name": "Broken", "personnel": "11", "snap": "shotgun", "spots": []})
        data["plays"] += [{"name": "Ghost", "formation": "Nowhere", "play": "stick"}, {"name": "Magic", "formation": "shotgun", "play": "hail_magic"},
                          {"name": "Core edit", "formation": "Gun Base", "play": "stick", "changes": {"QB": "go"}}, "junk", {}]
        data["coverages"].append({"name": "Odd", "personnel": "4-3", "players": [{"who": "cb9", "job": "deep_middle"}]})
        report = PI.apply(SAVE, {"text": json.dumps(data)})
        bad = {x["name"] for x in report["items"] if x["status"] == "error"}
        self.assertEqual(bad, {"Broken", "Ghost", "Magic", "Odd", "?"})
        self.assertEqual([x["status"] for x in report["items"] if x["name"] == "Core edit"], ["warn"])

    def test_limits(self):
        data = {"format": PI.FORMAT, "fronts": [{**PI.example()["fronts"][0], "name": f"F{i}"} for i in range(12)]}
        report = PI.apply(SAVE, {"text": json.dumps(data)})
        self.assertEqual((report["ready"], report["errors"]), (10, 2))

    def test_not_a_playbook(self):
        for text in ("", "hello", "{}", '{"format": "other"}', "{oops}"):
            with self.assertRaises(ValueError):
                PI.check(SAVE, {"text": text})


if __name__ == "__main__":
    unittest.main()
