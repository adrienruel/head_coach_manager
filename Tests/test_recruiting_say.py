"""Qui décide des joueurs que l'équipe cherche : le head coach selon sa réputation, le GM pour le reste (Coaches/reputation.py, Teams/coach_philosophy.py)."""
import unittest

import pandas as pd

from Coaches import coach_model as M, reputation as R
from Teams import coach_philosophy as CP, gm_model as G
from Teams.scouting import coach_say, team_weights

WEIGHTS = pd.read_csv("Players/Players_weights.csv", sep=";")
COLS = [c for c in WEIGHTS.columns if c not in ("Position", "Philosophy")]
COACHES = pd.DataFrame([{"coach_id": "O", "scheme": "Air Coryell", "run_pass": 70, "pass_depth": 90}, {"coach_id": "D", "scheme": "Press Man", "blitz": 55, "man_zone": 92}])
STAFF = pd.DataFrame([{"Team": "A", "Position": "OC", "Coach": "O"}, {"Team": "A", "Position": "DC", "Coach": "D"}])


def coach(level=78, age=54):
    return {**{a: level for a in M.ATTRS}, "age": age}


def zone_gm():
    return next(g for g in ({"gm_id": f"GM-{i}", "name": "X"} for i in range(200)) if CP.defense_profile(G.vision(g)["DEF"])["CB"] == "Zone")


def weights(rep, gm=True):
    philo = CP.sync(COACHES, STAFF, _tmp(), gms={"A": zone_gm()} if gm else None, reputations={"A": rep})
    return team_weights("CB", philo, WEIGHTS, COLS), philo


def _tmp():
    import os
    import tempfile
    return os.path.join(tempfile.mkdtemp(), "p.csv")


class Reputation(unittest.TestCase):
    def test_level_experience_and_record_make_a_name(self):
        base = R.reputation(coach())
        self.assertGreater(R.reputation(coach(85)), base)
        self.assertGreater(R.reputation(coach(age=66)), base)
        self.assertGreater(R.reputation(coach(), (40, 11, 0)), base)
        self.assertGreater(R.reputation(coach(), (40, 11, 2)), R.reputation(coach(), (40, 11, 0)))
        self.assertLess(R.reputation(coach(), (11, 40, 0)), base)

    def test_authority_grows_and_never_silences_the_gm(self):
        values = [R.authority(x) for x in (0, 20, 40, 60, 80, 100)]
        self.assertEqual(values, sorted(values))
        self.assertEqual((values[0], values[-1]), (R.AUTHORITY_MIN, R.AUTHORITY_MAX))


class Say(unittest.TestCase):
    def test_a_big_name_gets_his_corners_and_an_unknown_gets_the_gms(self):
        (big, _), (unknown, _) = weights(95), weights(10)
        self.assertGreater(big["man_coverage"], unknown["man_coverage"])
        self.assertLess(big["zone_coverage"], unknown["zone_coverage"])
        self.assertAlmostEqual(big.sum(), 1.0)
        self.assertAlmostEqual(unknown.sum(), 1.0)

    def test_the_lineup_still_follows_the_coaches(self):
        _, philo = weights(10)
        self.assertEqual((philo["CB"].iloc[0], philo["GM_CB"].iloc[0]), ("Man", "Zone"))

    def test_without_an_ai_gm_the_coaches_decide_alone(self):
        w, philo = weights(10, gm=False)
        old = philo[CP.COLUMNS]                                             # fichier d'une ancienne partie, sans vision de GM
        pd.testing.assert_series_equal(w, team_weights("CB", old, WEIGHTS, COLS))
        self.assertEqual((coach_say(philo), coach_say(old)), (1.0, 1.0))

    def test_a_gms_vision_is_his_own_and_stable(self):
        a, b = G.vision({"gm_id": "GM-A"}), G.vision({"gm_id": "GM-B"})
        self.assertEqual(a, G.vision({"gm_id": "GM-A"}))
        self.assertNotEqual(a, b)
        known = set(zip(WEIGHTS["Position"], WEIGHTS["Philosophy"]))
        for i in range(100):
            see = G.vision({"gm_id": str(i)})
            for pair in {**CP.offense_profile(see["OFF"]), **CP.defense_profile(see["DEF"])}.items():
                self.assertIn(pair, known)

    def test_every_team_can_be_described(self):
        d = CP.describe("Patriots")
        self.assertEqual([p["position"] for p in d["positions"]], CP.GM_POSITIONS)
        self.assertTrue(0 < d["share"] <= 100)


if __name__ == "__main__":
    unittest.main()
