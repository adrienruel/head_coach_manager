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


class CustomNoHuddlePackage(unittest.TestCase):
    def test_the_package_you_set_is_the_one_that_trains_and_shows(self):
        from FootballEngine import nohuddle
        plays = ["slant", "mesh", "inside_left"]
        team = type("T", (), {"oc": None, "nh_package": plays})()
        self.assertEqual(nohuddle.default_package(team), plays)
        from Game import playbook_learning as PL
        with mock.patch.object(TS, "get", lambda t: {"nh_package": plays}):
            from FootballEngine import roster
            coaches = {"Patriots": {"OC": roster.coach_table().get("Patriots", {}).get("OC")}}
            with mock.patch.object(roster, "coach_table", lambda: coaches):
                import pandas as pd
                book = type("B", (), {"_team": {"p": "Patriots"}, "players": pd.DataFrame(index=["p"]), "_offense": {"p"}, "gains": {},
                                      "factor": lambda self, pid: 1.0,
                                      "learn": lambda self, pid, key, rate, mult=None: self.gains.__setitem__(key, rate)})()
                with mock.patch.object(PL.training, "nh_share", lambda s, t=None: 1.0), mock.patch.object(PL, "_teaching", lambda t: 1.0):
                    PL._train_nohuddle({"team": "Patriots"}, book)
        if coaches["Patriots"]["OC"] is not None:
            self.assertEqual(set(book.gains), {nohuddle.key(p) for p in plays})
