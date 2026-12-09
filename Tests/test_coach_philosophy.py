import os
import tempfile
import unittest

import pandas as pd

from Teams import coach_philosophy as CP


class Profiles(unittest.TestCase):
    def test_man_coverage_dc_wants_man_corners_and_zone_dc_wants_zone(self):
        self.assertEqual(CP.defense_profile({"man_zone": 90, "blitz": 50})["CB"], "Man")
        self.assertEqual(CP.defense_profile({"man_zone": 10, "blitz": 50})["CB"], "Zone")
        self.assertEqual(CP.defense_profile({"man_zone": 50, "blitz": 90})["DL"], "Pass Rusher")
        self.assertEqual(CP.defense_profile({"man_zone": 50, "blitz": 10})["DL"], "Run Stopper")

    def test_offense_follows_the_playbook(self):
        deep = CP.offense_profile({"run_pass": 70, "pass_depth": 90, "scheme": "Air Coryell"})
        self.assertEqual((deep["QB"], deep["WR"], deep["OL"]), ("Strong Arm", "Speedster", "Pass Pro"))
        ground = CP.offense_profile({"run_pass": 20, "pass_depth": 40, "scheme": "Power Run"})
        self.assertEqual((ground["RB"], ground["OL"], ground["TE"]), ("Power", "Run Block", "Blocking"))

    def test_profiles_exist_in_the_weights_table(self):
        w = pd.read_csv("Players/Players_weights.csv", sep=";")
        known = set(zip(w["Position"], w["Philosophy"]))
        for rp in (10, 50, 90):
            for depth in (10, 50, 90):
                for scheme in ("", "Option / RPO", "Power Run", "West Coast", "Wide Zone (Shanahan)"):
                    for pos, kind in CP.offense_profile({"run_pass": rp, "pass_depth": depth, "scheme": scheme}).items():
                        self.assertIn((pos, kind), known)
        for blitz in (10, 50, 90):
            for mz in (10, 50, 90):
                for scheme in ("", "3-4 Base"):
                    for pos, kind in CP.defense_profile({"blitz": blitz, "man_zone": mz, "scheme": scheme}).items():
                        self.assertIn((pos, kind), known)

    def test_sync_rewrites_only_the_coach_driven_columns(self):
        coaches = pd.DataFrame([{"coach_id": "O", "scheme": "Air Coryell", "run_pass": 70, "pass_depth": 90},
                                {"coach_id": "D", "scheme": "Press Man", "blitz": 55, "man_zone": 92}])
        tc = pd.DataFrame([{"Team": "A", "Position": "OC", "Coach": "O"}, {"Team": "A", "Position": "DC", "Coach": "D"}])
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "p.csv")
            pd.DataFrame([{"Team": "A", "Off_philo": "x", "Def_philo": "y", "QB": "Balanced", "RB": "Balanced", "WR": "Balanced", "TE": "Balanced", "OL": "Balanced",
                           "DL": "Balanced", "LB": "Balanced", "CB": "Balanced", "S": "Balanced", "K": "Kick Power", "P": "Big Foot Punter"}]).to_csv(path)
            out = CP.sync(coaches, tc, path).iloc[0]
        self.assertEqual((out["QB"], out["CB"], out["K"], out["P"], out["Off_philo"]), ("Strong Arm", "Man", "Kick Power", "Big Foot Punter", "Air Coryell"))


class Selection(unittest.TestCase):
    def test_a_72_with_85_in_man_coverage_starts_ahead_of_a_75_with_70_for_a_man_team(self):
        from FootballEngine import roster as R
        w = pd.read_csv("Players/Players_weights.csv", sep=";")
        get = lambda k: w[(w.Position == "CB") & (w.Philosophy == k)].iloc[0].drop(["Position", "Philosophy"]).dropna().astype(float)
        man, bal = get("Man"), get("Balanced")
        base = {c: 70.0 for c in set(man.index) | set(bal.index)}
        g = pd.DataFrame([{**base, "man_coverage": 85.0, "zone_coverage": 65.0}, {**base, "man_coverage": 70.0}])
        sel = pd.Series([72.0, 75.0]) + R.PHILOSOPHY_SELECTION * R.philosophy_delta(g, (man, bal))
        self.assertGreater(sel[0], sel[1])

    def test_philosophy_weights_cover_every_team(self):
        from FootballEngine import roster as R
        self.assertEqual(len(R.philosophy_weights()), 32)


if __name__ == "__main__":
    unittest.main()
