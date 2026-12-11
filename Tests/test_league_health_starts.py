"""Titulaires réels match par match (Game/league_health.game_starts, start_metrics)."""
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from Game import league_health as LH  # noqa: E402


def ev(off, dfn, off_ids, def_ids, kind="run"):
    return {"type": kind, "situation": {"offense": off, "defense": dfn}, "on_field": {"offense": off_ids, "defense": def_ids}}


class GameStarts(unittest.TestCase):
    def setUp(self):
        self.dir, self.cwd = tempfile.mkdtemp(), os.getcwd()
        os.chdir(self.dir)
        os.makedirs("Games/2030/GameLogs")

    def tearDown(self):
        os.chdir(self.cwd)
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_first_snap_of_each_unit_defines_the_starters(self):
        events = [{"type": "kickoff"}, ev("A", "B", ["a1", "a2"], ["b1", "b2"]), ev("A", "B", ["a1", "SUB"], ["b1", "b2"]),
                  ev("B", "A", ["b1", "b3"], ["a1", "a4"], kind="pass"), ev("B", "A", ["b1", "SUB2"], ["a1", "a4"])]
        with open("Games/2030/GameLogs/7_events.json", "w") as f:
            json.dump(events, f)
        out = LH.game_starts(2030)
        self.assertEqual(sorted(out[("7", "A")]), sorted(["a1", "a2", "a1", "a4"]))      # attaque puis défense de A
        self.assertEqual(sorted(out[("7", "B")]), sorted(["b1", "b2", "b1", "b3"]))
        self.assertNotIn("SUB", out[("7", "A")])

    def test_backup_share_and_availability(self):
        teams = ["A", "B"]
        rows = [("A", f"a{i}", "WR", 80.0 - i, 25, 21) for i in range(5)] + [("B", f"b{i}", "WR", 80.0 - i, 29, 21) for i in range(5)]
        full = pd.DataFrame(rows, columns=["team", "player_id", "position", "grade", "age", "entry_age"])
        roster = full.assign(player=full["player_id"]).copy()
        roster["team"] = roster["team"].map({"A": 0, "B": 1})
        starts = {}
        for g in range(20):                                    # a0 manque la moitié des matchs : a3 le remplace
            starts[(str(g), "A")] = (["a0"] if g % 2 == 0 else ["a3"]) + ["a1", "a2"] * 20
            starts[(str(g), "B")] = ["b0", "b1", "b2"] * 20
        status = pd.DataFrame({"player_id": ["a0"], "idle_weeks": [6.0]})                  # a0 a manqué 10 matchs, dont 6 expliqués par une blessure
        m = LH.start_metrics(starts, roster, full, status, teams)
        self.assertGreater(m["gs_loss_injury"], 0.0)
        self.assertGreater(m["gs_loss_other"], 0.0)
        self.assertAlmostEqual(m["gs_loss_injury"] + m["gs_loss_other"], 100.0 - m["gs_availability"], places=3)
        self.assertGreater(m["gs_backup_share"], 0.0)
        self.assertLess(m["gs_availability"], 100.0)
        self.assertAlmostEqual(m["gs_exp0"] + m["gs_exp1_3"] + m["gs_exp4_6"] + m["gs_exp7p"], 100.0)


class RealRounds(unittest.TestCase):
    def test_shares_follow_real_starts_not_the_depth_by_grade(self):
        full = pd.DataFrame({"player_id": ["r1", "r2", "u1", "old"], "position": ["WR", "WR", "WR", "WR"], "entry_age": [21, 21, 21, None]})
        with mock.patch.dict(LH.ROUND_OF, {"r1": 1, "r2": 2}, clear=True), mock.patch.object(LH, "INITIAL_CLASS", set()):
            starts = {("1", "A"): ["r1"] * 150 + ["u1"] * 50 + ["old"] * 100, ("2", "A"): ["r2"] * 100}
            out = LH.round_shares_real(starts, full)
        self.assertAlmostEqual(out["starters_r1"], 150 / 300 * 100)                  # les départs de "old" (hors classes suivies) ne comptent pas
        self.assertAlmostEqual(out["starters_r2"], 100 / 300 * 100)
        self.assertAlmostEqual(out["starters_udfa"], 50 / 300 * 100)
        self.assertIsNone(LH.round_shares_real({}, full)["starters_r1"])


class CycleRebase(unittest.TestCase):
    def test_incomplete_export_is_not_rebased(self):
        from unittest import mock
        from Game import make_base
        d = tempfile.mkdtemp()
        try:
            self.assertIsNone(LH.rebase_after_cycle(d, 2026, 25))                       # pas d'export.json
            with open(os.path.join(d, "export.json"), "w") as f:
                json.dump({"last_season": 2037, "seasons": 12}, f)
            with mock.patch.object(make_base, "build_base") as build:
                self.assertIsNone(LH.rebase_after_cycle(d, 2026, 25))                   # run interrompu à 12 saisons
                build.assert_not_called()
                with open(os.path.join(d, "export.json"), "w") as f:
                    json.dump({"last_season": 2050, "seasons": 25}, f)
                build.return_value = {"label": "ok"}
                self.assertEqual(LH.rebase_after_cycle(d, 2026, 25), {"label": "ok"})
                build.assert_called_once_with(d, start_year=2026)                       # picks gardés : pas de reset_picks
        finally:
            shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
