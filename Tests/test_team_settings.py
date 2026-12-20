import unittest
from unittest import mock

from FootballEngine import team_settings as TS
from Game import preseason as P, playbook_view as PV


class Store(unittest.TestCase):
    def setUp(self):
        self.mem = {}
        for name, val in [("load", lambda: dict(self.mem)), ("_write", lambda d: (self.mem.clear(), self.mem.update(d)))]:
            p = mock.patch.object(TS, name, val); p.start(); self.addCleanup(p.stop)

    def test_update_keeps_only_valid_fields_and_none_clears(self):
        TS.update("T1", {"audible_by": "hc"})
        self.assertEqual(TS.get("T1").get("audible_by"), "hc")
        TS.update("T1", {"audible_by": None})
        self.assertNotIn("audible_by", TS.get("T1"))

    def test_unknown_caller_is_refused(self):
        with self.assertRaises(Exception):
            TS.update("T1", {"audible_by": "mascot"})


class StartShift(unittest.TestCase):
    def _save(self):
        return {"year": 2026, "phase": "preseason", "team": "X", "week": 0}

    def setUp(self):
        p = mock.patch.object(P, "write_save", lambda s: None); p.start(); self.addCleanup(p.stop)

    def test_shift_is_stored_and_bounded(self):
        s = self._save()
        out = P.set_start_shift(s, -1)
        self.assertEqual(s["season_start_shift"], -1)
        self.assertGreater(out["wear_effect"], 0)
        with self.assertRaises(ValueError):
            P.set_start_shift(s, 9)
        with self.assertRaises(ValueError):
            P.set_start_shift(s, "x")

    def test_no_change_once_camp_started(self):
        s = self._save()
        P._state(s)["camp_week"] = 1
        with self.assertRaises(ValueError):
            P.set_start_shift(s, 1)

    def test_a_later_start_means_fresher_players(self):
        s = self._save()
        self.assertLess(P.set_start_shift(s, 2)["wear_effect"], 0)


if __name__ == "__main__":
    unittest.main()
