"""Philosophie des universités : les rookies arrivent en connaissant un peu les jeux de leur programme."""
import unittest

from FootballEngine import assignments, schemes
from Game import college_playbook as CP


class CollegePlaybook(unittest.TestCase):
    def test_every_known_college_has_real_schemes(self):
        for college, (off, dfn) in CP.PHILOSOPHY.items():
            self.assertIn(off, schemes.OFFENSE_SCHEMES, college)
            self.assertIn(dfn, schemes.DEFENSE_SCHEMES, college)

    def test_unknown_college_gets_a_stable_philosophy(self):
        self.assertEqual(CP.philosophy("Petite Université"), CP.philosophy("Petite Université"))

    def test_rookie_knows_his_college_plays_but_not_all(self):
        known = CP.known_plays("Clemson", "QB", 50.0, 70.0)
        plays = {k: v for k, v in known.items() if assignments.is_play(k)}
        self.assertTrue(plays)
        self.assertLess(len(plays), 0.5 * (len(assignments.PASS_CONCEPTS) + len(assignments.RUN_PLAYS)))
        self.assertLessEqual(max(plays.values()), 45.0)

    def test_philosophy_decides_what_he_knows(self):
        air_raid = CP.known_plays("Clemson", "QB", 50.0, 70.0)        # Air Raid
        power = CP.known_plays("Alabama", "QB", 50.0, 70.0)           # Power Run
        self.assertGreater(air_raid.get("mesh", 0.0), power.get("mesh", 0.0))
        self.assertGreater(power.get("power_left", 0.0), air_raid.get("power_left", 0.0))

    def test_better_staff_and_learning_know_more(self):
        low = CP.known_plays("Clemson", "QB", 25.0, 55.0)["mesh"]
        high = CP.known_plays("Clemson", "QB", 85.0, 90.0)["mesh"]
        self.assertGreater(high, low)

    def test_defenders_know_fronts_and_coverages_not_offense(self):
        known = CP.known_plays("Alabama", "LB", 50.0, 70.0)
        self.assertTrue(any(k.startswith(("front:", "cov:")) for k in known))
        self.assertFalse(any(assignments.is_play(k) for k in known))

    def test_special_teamers_know_nothing(self):
        self.assertEqual(CP.known_plays("Alabama", "K", 50.0, 70.0), {})


if __name__ == "__main__":
    unittest.main()


class RouteLearning(unittest.TestCase):
    def test_route_families_are_disjoint_and_known(self):
        from FootballEngine import geometry as G
        seen = set()
        for fam in assignments.ROUTE_FAMILIES:
            for r in fam:
                self.assertIn(r, G.ROUTES, r)
                self.assertNotIn(r, seen, r)
                seen.add(r)

    def test_route_mates_stay_in_family(self):
        mates = assignments.route_mates("skill:route:slant")
        self.assertIn("skill:route:hitch", mates)
        self.assertNotIn("skill:route:post", mates)
        self.assertEqual(assignments.route_mates("skill:block:stalk"), [])

    def test_working_a_route_lifts_its_family_less_than_itself(self):
        import pandas as pd
        from Game import playbook_learning as PL
        players = pd.DataFrame([{"player_id": "W1", "exp": 0, "learning": 75, "team": "X", "position": "WR"}])
        book = PL.Book(players)
        before = {k: book.get("W1", k) for k in ("skill:route:slant", "skill:route:hitch", "skill:route:post")}
        book.learn("W1", "slant", 0.3, skills=["skill:route:slant"])
        gain = {k: book.get("W1", k) - v for k, v in before.items()}
        self.assertGreater(gain["skill:route:slant"], gain["skill:route:hitch"])
        self.assertGreater(gain["skill:route:hitch"], 0.0)
        self.assertAlmostEqual(gain["skill:route:post"], 0.0)
