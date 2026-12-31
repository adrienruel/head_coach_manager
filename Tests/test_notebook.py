"""Carnet du coach (Game/notebook.py)."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from Game import notebook as N


@mock.patch.object(N, "write_save", lambda s: None)
class Notebook(unittest.TestCase):
    def test_write_edit_delete_and_find_again(self):
        s = {"year": 2026, "week": 3, "phase": "season"}
        N.put(s, {"team": "Bears", "text": "  Corner   blitz ", "when": "third_long", "side": "offense"})
        v = N.put(s, {"team": "Bears", "text": "Run weak"})
        self.assertEqual([n["text"] for n in v["notes"]], ["Corner blitz", "Run weak"])
        v = N.put(s, {"team": "Bears", "id": 1, "text": "Corner blitz: screen", "when": "third_long"})
        self.assertEqual(v["notes"][0], {"id": 1, "text": "Corner blitz: screen", "side": "", "when": "third_long"})
        self.assertEqual(N.view(s, "Lions")["notes"], [])
        self.assertEqual(len(N.drop(s, {"team": "Bears", "id": 1})["notes"]), 1)
        s.update(year=2028)
        self.assertEqual(len(N.view(s, "Bears")["notes"]), 1)

    def test_bad_notes_are_refused(self):
        s = {"year": 2026, "week": 3}
        for body in ({"text": "  "}, {"text": "x", "when": "never"}, {"text": "x", "side": "up"}):
            with self.assertRaises(ValueError):
                N.put(s, {"team": "Bears", **body})
        for i in range(N.MAX_NOTES):
            N.put(s, {"team": "Bears", "text": str(i)})
        with self.assertRaises(ValueError):
            N.put(s, {"team": "Bears", "text": "one more"})


if __name__ == "__main__":
    unittest.main()
