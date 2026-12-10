import unittest

from Coaches import coach_model as M
from Game import playbook_view as PV
from Game import scheme_culture as SC


class SchemePreview(unittest.TestCase):
    def test_every_scheme_has_football_culture(self):
        for name in M.OFFENSE_SCHEMES:
            c = SC.OFFENSE[name]
            self.assertTrue(all(c.get(k) for k in ("tagline", "origin", "philosophy", "known_for", "strengths", "weaknesses", "ideal")), name)
        for name in M.DEFENSE_SCHEMES:
            c = SC.DEFENSE[name]
            self.assertTrue(all(c.get(k) for k in ("tagline", "origin", "philosophy", "known_for", "strengths", "weaknesses", "ideal")), name)

    def test_list_matches_the_coach_creation_schemes(self):
        lst = PV.scheme_list()
        self.assertEqual([x["name"] for x in lst["offense"]], list(M.OFFENSE_SCHEMES))
        self.assertEqual([x["name"] for x in lst["defense"]], list(M.DEFENSE_SCHEMES))

    def test_offense_preview_has_diagrams_and_the_signature_plays(self):
        for name in M.OFFENSE_SCHEMES:
            d = PV.scheme_preview("offense", name)
            self.assertTrue(d["passes"] and d["signature"] and d["formations"], name)
            self.assertTrue(all(p["diagram"]["players"] for p in d["passes"] + d["runs"]), name)
            self.assertEqual({m["id"] for m in d["philosophy"]}, {"run_pass", "pass_depth", "tempo", "trick_plays", "aggressiveness"})
        raid, power = PV.scheme_preview("offense", "Air Raid / Spread"), PV.scheme_preview("offense", "Power Run")
        self.assertEqual(raid["formations"][0]["id"], "trips")
        self.assertEqual(power["formations"][0]["id"], "offset_i")

    def test_defense_preview_and_errors(self):
        d = PV.scheme_preview("defense", "Tampa 2")
        self.assertEqual(d["coverages"][0]["id"], "cover_2")
        self.assertTrue(PV.scheme_preview("defense", "Multiple (Hybrid)")["coverages"])      # the hybrid defense now has its own coverage table
        with self.assertRaises(ValueError):
            PV.scheme_preview("defense", "Nope")
        with self.assertRaises(ValueError):
            PV.scheme_preview("special", "Tampa 2")


if __name__ == "__main__":
    unittest.main()


class OpposingStaff(unittest.TestCase):
    def test_staff_profile_gives_philosophy_and_a_prior_game_plan(self):
        from unittest import mock

        from FootballEngine.roster import Coach
        from Game import scouting_api
        table = {"Chiefs": {"HC": Coach(name="A Reid"), "OC": Coach(name="B Bates", scheme="Air Raid / Spread", run_pass=82, pass_depth=62, tempo=82, trick_plays=55),
                            "DC": Coach(name="C Spags", scheme="Press Man", blitz=55, man_zone=92)}}
        with mock.patch("FootballEngine.roster.coach_table", return_value=table):
            st = scouting_api.staff_profile("Chiefs")
            none = scouting_api.staff_profile("Nobody")
        self.assertEqual(st["offense"]["scheme"], "Air Raid / Spread")
        self.assertIn("pass-heavy", st["offense"]["expect"])
        self.assertIn("hurry-up", st["offense"]["expect"])
        focuses = {(x["side"], x["focus"]) for x in st["prior"]}
        self.assertIn(("defense", "cover_short"), focuses)          # a pass-heavy air raid: expect short throws
        self.assertIn(("offense", "beat_man"), focuses)             # press man defense
        self.assertEqual(none["prior"], [])


class StaffHistory(unittest.TestCase):
    def test_staff_log_tracks_changes_between_seasons(self):
        from unittest import mock

        from FootballEngine.roster import Coach
        from Game import scouting_api
        old = {"Chiefs": {"OC": Coach(name="B Bates", scheme="West Coast"), "DC": Coach(name="C Spags", scheme="Press Man")}}
        new = {"Chiefs": {"OC": Coach(name="D New", scheme="Air Raid / Spread"), "DC": Coach(name="C Spags", scheme="Press Man")}}
        save = {"year": 2026}
        with mock.patch("FootballEngine.roster.coach_table", return_value=old):
            scouting_api.log_staff(save)
        save["year"] = 2027
        with mock.patch("FootballEngine.roster.coach_table", return_value=new):
            st = scouting_api.staff_profile("Chiefs", save)
        h = st["history"][0]
        self.assertEqual(h["year"], 2026)
        self.assertFalse(h["oc"]["same"])
        self.assertTrue(h["dc"]["same"])
        self.assertEqual(scouting_api.staff_profile("Chiefs")["history"], [])
