"""Playbook créé par le joueur (FootballEngine/playbook_design.py, Game/playbook_create.py)."""
import os
import random
import tempfile
import unittest
from unittest import mock

import pandas as pd

from FootballEngine import ai, coach_book as CB, playbook_design as PD, roster, team_settings as TS
from FootballEngine.playbook import PASS_CONCEPTS, RUN_PLAYS, run_family
from Game import playbook_create as PC, playbook_learning as PL


def coach(cid, name, scheme):
    return {"coach_id": cid, "name": name, "scheme": scheme, "run_pass": 50, "play_calling": 70, "gameplanning": 70, "teaching": 70}


def chosen():
    passes = PD.concepts()
    picked = [c for depth, n in (("short", 4), ("intermediate", 4), ("deep", 2)) for c in [k for k, v in passes.items() if v.depth == depth and not v.play_action and not v.trick][:n]]
    return {"mode": "scratch", "scheme": "West Coast" if "West Coast" in PC.SCH.OFFENSE_SCHEMES else sorted(PC.SCH.OFFENSE_SCHEMES)[0],
            "runs": list(PD.run_families())[:5], "concepts": picked, "formations": {"shotgun": 1, "under_center": 2, "pistol": 1}, "fav": picked[:2]}


class PlaybookDesign(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        pd.DataFrame([coach("h", "Chief", "Power Run"), coach("o", "Coord", "Air Raid / Spread"), coach("d", "Stopper", "Tampa 2")]).to_csv(os.path.join(self.dir, "coaches.csv"), index=False)
        pd.DataFrame([{"Team": "Testers", "Position": p, "Coach": c} for p, c in (("HC", "h"), ("OC", "o"), ("DC", "d"))]).to_csv(os.path.join(self.dir, "team_coaches.csv"), index=False)
        load = roster._load_coaches
        for patch in (mock.patch.object(TS, "PATH", os.path.join(self.dir, "team_settings.json")), mock.patch.object(roster, "_load_coaches", lambda *a, **k: load(self.dir))):
            patch.start()
            self.addCleanup(patch.stop)
        TS._cache["mtime"] = None
        roster.clear_cache()
        self.addCleanup(roster.clear_cache)
        self.addCleanup(TS._cache.update, mtime=None)
        self.save = {"team": "Testers", "mode": "coach", "year": 2026, "start_year": 2026, "phase": "resign"}

    def create(self, design, side="offense"):
        with mock.patch.object(PL, "level_start"):
            PC.save_design(self.save, {"side": side, "design": design})
        return roster.coach_table(self.dir)["Testers"]["OC" if side == "offense" else "DC"]

    def calls(self, oc, n=600):
        off, rng = ai.OffenseAI(oc, oc, random.Random(1)), random.Random(2)
        return [off.call(ai.State(rng.choice((1, 2, 3)), rng.choice((1, 3, 6, 10)), rng.randint(20, 90), rng.choice((1, 2, 3)), 600, 0), ai.Tendencies(), "X", oc, {}) for _ in range(n)]

    def test_a_playbook_from_scratch_needs_enough_plays(self):
        with self.assertRaisesRegex(ValueError, "at least"):
            PC.save_design(self.save, {"side": "offense", "design": {**chosen(), "runs": []}})

    def test_only_the_chosen_plays_and_formations_are_called(self):
        design = chosen()
        calls = self.calls(self.create(design))
        runs = {run_family(c.play) for c in calls if c.kind == "run"}
        passes = {c.play for c in calls if c.kind == "pass"}
        self.assertLessEqual(runs, set(design["runs"]))
        self.assertLessEqual(passes, set(design["concepts"]))
        self.assertLessEqual({c.formation for c in calls}, set(design["formations"]))
        self.assertGreaterEqual(len(passes), 6)

    def test_the_pass_share_of_a_situation_is_the_player_s(self):
        design = {**chosen(), "pass_by": {"third_short": 95}}
        off = ai.OffenseAI(self.create(design), roster.Coach(), random.Random(3))
        off.sit = "third_short"
        calls = [off.call(ai.State(3, 2, 45, 2, 600, 0), ai.Tendencies(), "X", roster.Coach(), {}) for _ in range(200)]
        self.assertGreater(sum(c.kind == "pass" for c in calls), 160)

    def test_quick_creation_gives_other_versions_and_can_be_used(self):
        scheme = chosen()["scheme"]
        versions = [PC.quick(self.save, {"side": "offense", "scheme": scheme, "seed": i}) for i in range(4)]
        self.assertGreater(len({tuple(v["fav"]) for v in versions}), 1)
        self.assertTrue(versions[0]["content"]["runs"] and versions[0]["content"]["concepts"])
        oc = self.create(versions[1])
        self.assertEqual(CB.of("off", oc)["fav"], versions[1]["fav"])
        self.assertEqual((oc.name, oc.scheme), ("Coord", scheme))
        self.calls(oc, 100)

    def test_quick_defense(self):
        v = PC.quick(self.save, {"side": "defense", "scheme": "Tampa 2", "seed": 1})
        dc = self.create(v, "defense")
        self.assertEqual(CB.of("def", dc)["fav"], v["fav"])

    def test_a_created_playbook_can_be_deleted_and_does_not_follow_a_new_game(self):
        self.create(chosen())
        PC.delete(self.save, {"side": "offense"})
        self.assertEqual(roster.coach_table(self.dir)["Testers"]["OC"].scheme, "Air Raid / Spread")
        self.create(chosen())
        PC.new_game()
        roster.clear_cache()
        self.assertIsNone(roster.coach_table(self.dir)["Testers"]["OC"].design)

    def test_only_those_who_call_the_plays_create_one(self):
        with self.assertRaises(ValueError):
            PC.save_design({**self.save, "mode": "gm"}, {"side": "offense", "design": chosen()})


if __name__ == "__main__":
    unittest.main()
