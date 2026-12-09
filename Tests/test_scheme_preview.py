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
        self.assertEqual(PV.scheme_preview("defense", "Multiple (Hybrid)")["coverages"], [])
        with self.assertRaises(ValueError):
            PV.scheme_preview("defense", "Nope")
        with self.assertRaises(ValueError):
            PV.scheme_preview("special", "Tampa 2")


if __name__ == "__main__":
    unittest.main()
