"""Head coach : l'équipe joue votre playbook ou celui du coordinateur (roster._with_playbook_choice, Game/playbook_view.choice_view)."""
import os
import tempfile
import unittest
from unittest import mock

import pandas as pd

from FootballEngine import coach_book as CB, roster, team_settings as TS
from Game import playbook_learning as PL, playbook_view as PV


def coach(cid, name, scheme, run_pass):
    return {"coach_id": cid, "name": name, "scheme": scheme, "run_pass": run_pass, "play_calling": 70, "gameplanning": 70, "teaching": 70}


class PlaybookChoice(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.staff("Chief", "Coord")
        patch = mock.patch.object(TS, "PATH", os.path.join(self.dir, "team_settings.json"))
        patch.start()
        self.addCleanup(patch.stop)
        TS._cache["mtime"] = None
        roster.clear_cache()
        self.addCleanup(roster.clear_cache)
        self.addCleanup(TS._cache.update, mtime=None)

    def staff(self, hc, oc):
        pd.DataFrame([coach("h", hc, "Power Run", 20), coach("o", oc, "Air Raid / Spread", 80), coach("d", "Stopper", "Tampa 2", 50)]).to_csv(os.path.join(self.dir, "coaches.csv"), index=False)
        pd.DataFrame([{"Team": "Testers", "Position": p, "Coach": c} for p, c in (("HC", "h"), ("OC", "o"), ("DC", "d"))]).to_csv(os.path.join(self.dir, "team_coaches.csv"), index=False)

    def choose(self, source, scheme="Power Run"):
        TS.update("Testers", {"playbook_choice": {"offense": {"from": source, "hc": "Chief", "scheme": scheme}}})
        roster.clear_cache()
        return roster.coach_table(self.dir)["Testers"]["OC"]

    def test_the_coordinator_runs_the_head_coach_playbook_with_his_own_skills(self):
        before = roster.coach_table(self.dir)["Testers"]["OC"]
        after = self.choose("HC")
        self.assertEqual((after.name, after.play_calling, after.teaching), (before.name, before.play_calling, before.teaching))
        self.assertEqual((after.scheme, after.run_pass, CB.owner(after)), ("Power Run", 20.0, "Chief"))
        self.assertNotEqual(CB.of("off", after)["fav"], CB.of("off", before)["fav"])

    def test_going_back_restores_the_coordinator(self):
        self.choose("HC")
        back = self.choose("coordinator")
        self.assertEqual((back.scheme, back.run_pass, CB.owner(back)), ("Air Raid / Spread", 80.0, "Coord"))

    def test_a_new_head_coach_cancels_the_choice(self):
        self.choose("HC")
        self.staff("Other", "Coord")
        roster.clear_cache()
        self.assertEqual(roster.coach_table(self.dir)["Testers"]["OC"].scheme, "Air Raid / Spread")

    def test_switching_books_is_not_a_change_of_coordinator(self):
        self.choose("HC")
        staff = roster._load_coaches(self.dir)
        with mock.patch.object(roster, "_load_coaches", return_value=staff):
            self.assertTrue(PL._own_switch("Testers", "OC", "Coord", "Chief"))
            self.assertTrue(PL._own_switch("Testers", "OC", "Chief", "Coord"))
            self.assertFalse(PL._own_switch("Testers", "OC", "Someone else", "Coord"))    # un autre coordinateur : là, on réapprend
            self.assertFalse(PL._own_switch("Testers", "DC", "Coord", "Chief"))

    def test_only_the_head_coach_chooses(self):
        staff = roster._load_coaches(self.dir)
        with mock.patch.object(roster, "_load_coaches", return_value=staff):
            self.assertIsNone(PV.choice_view({"team": "Testers", "mode": "gm"}))
            with self.assertRaises(ValueError):
                PV.set_choice({"team": "Testers", "mode": "gm"}, {"side": "offense", "from": "HC"})
            shown = PV.set_choice({"team": "Testers", "mode": "coach"}, {"side": "offense", "from": "HC"})
        self.assertEqual((shown["sides"]["offense"]["from"], shown["sides"]["offense"]["scheme"]), ("HC", "Power Run"))
        self.assertEqual(shown["sides"]["defense"]["own_scheme"], "")               # un head coach offensif n'a pas de système défensif à lui


if __name__ == "__main__":
    unittest.main()
