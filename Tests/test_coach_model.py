"""Génération des coachs (Coaches/coach_model.py) : attributs, rôles, philosophies, physios, migration des anciennes données."""
import os
import sys
import unittest

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from Coaches import coach_model as M  # noqa: E402


def sample(n=300, seed=0):
    rng = np.random.default_rng(seed)
    return pd.DataFrame([M.generate_coach(side, rng, f"c{i}", f"ID{i}") for i, side in
                         enumerate((["OFF"] * n) + (["DEF"] * n) + (["ST"] * (n // 5)))])


class Generation(unittest.TestCase):
    def setUp(self):
        self.df = sample()

    def test_every_field_is_present_and_in_range(self):
        for col in M.ATTRS + M.PHILOSOPHY:
            self.assertTrue(self.df[col].between(0, 100).all(), col)
        self.assertGreater(self.df["gameplanning"].std(), 8)

    def test_positions_match_the_side_and_secondary_is_optional(self):
        off = self.df[self.df["scheme"].isin(M.OFFENSE_SCHEMES)]
        self.assertTrue(off["position"].isin(M.OFFENSE_POSITIONS).all())
        self.assertTrue((self.df[self.df["position"] == "ST"]["secondary position"] == "").all())
        sec = self.df[self.df["position"] != "ST"]
        self.assertTrue((sec["secondary position"] == "").any() and (sec["secondary position"] != "").any())
        self.assertTrue((sec["secondary position"] != sec["position"]).all())
        same_side = sec[sec["secondary position"] != ""]
        self.assertTrue(all(M.side_of(a) == M.side_of(b) for a, b in zip(same_side["position"], same_side["secondary position"])))

    def test_philosophy_follows_the_scheme(self):
        g = self.df.groupby("scheme")[["run_pass", "blitz", "man_zone"]].mean()
        self.assertGreater(g.loc["Air Raid / Spread", "run_pass"], g.loc["Power Run", "run_pass"] + 30)
        self.assertGreater(g.loc["46 Pressure", "blitz"], g.loc["Tampa 2", "blitz"] + 40)
        self.assertGreater(g.loc["Press Man", "man_zone"], g.loc["Tampa 2", "man_zone"] + 50)

    def test_physio_attributes(self):
        p = M.generate_physio(np.random.default_rng(1), "x", "P1")
        for a in M.PHYSIO_ATTRS:
            self.assertTrue(0 <= p[a] <= 100)


class Roles(unittest.TestCase):
    ATTRS = {"team_chemistry": 60, "play_calling": 90, "gameplanning": 80, "discipline": 60, "teaching": 70, "player_developpement": 40}

    def test_role_ratings_use_the_right_attributes(self):
        coach = dict(self.ATTRS)
        self.assertGreater(M.role_rating(coach, "OC"), M.role_rating(coach, "HC"))         # grand play calling : excellent coordinateur
        self.assertLess(M.role_rating(coach, "QB"), M.role_rating(coach, "OC"))            # développement faible : mauvais coach de poste
        coach["player_developpement"], coach["play_calling"] = 99, 0
        self.assertAlmostEqual(M.role_rating(coach, "HC"), M.role_rating({**coach, "player_developpement": 0, "play_calling": 99}, "HC"))

    def test_second_role_gets_a_penalty_but_the_main_one_does_not(self):
        held = ["HC", "OC"]
        self.assertEqual(M.effective_attributes(self.ATTRS, held, "HC")["play_calling"], 90)
        self.assertLess(M.effective_attributes(self.ATTRS, held, "OC")["play_calling"], 90)
        self.assertEqual(M.effective_attributes(self.ATTRS, ["OC"], "OC")["play_calling"], 90)

    def test_secondary_position_is_weaker_than_primary(self):
        self.assertEqual(M.specialty_multiplier("QB", "QB", "WR"), 1.0)
        self.assertLess(M.specialty_multiplier("WR", "QB", "WR"), 1.0)
        self.assertLess(M.specialty_multiplier("OL", "QB", "WR"), M.specialty_multiplier("WR", "QB", "WR"))


class Migration(unittest.TestCase):
    OLD = pd.DataFrame({"Unnamed: 0": [0, 1], "name": ["a", "b"], "age": [40, 55], "position": ["QB", "DL"], "secondary position": ["WR", ""],
                        "scheme": ["Vertical Passing", "Heavy Blitz"], "play_calling": [80, 50], "team_chemistry": [60, 70],
                        "player_developpement": [55, 66], "teaching": [58, 61], "discipline": [90, 40], "coach_id": ["C1", "C2"]})

    def test_old_coaches_get_new_fields_and_schemes(self):
        new = M.upgrade_frame(self.OLD)
        self.assertNotIn("Unnamed: 0", new.columns)
        self.assertEqual(list(new["scheme"]), ["Air Coryell", "46 Pressure"])
        for col in ["gameplanning"] + M.PHILOSOPHY:
            self.assertIn(col, new.columns)
        self.assertGreater(new.loc[1, "blitz"], 60)                      # 46 Pressure

    def test_upgrade_is_idempotent_and_reproducible(self):
        once = M.upgrade_frame(self.OLD)
        twice = M.upgrade_frame(once)
        self.assertTrue(once.equals(twice))
        self.assertTrue(once.equals(M.upgrade_frame(self.OLD)))



class Progression(unittest.TestCase):
    def coach(self, age=32):
        attrs = {a: 50 for a in M.ATTRS}
        return attrs, {"pot_" + a: 80 for a in M.ATTRS}, age

    def total_gain(self, mentor, years=5, age=32, seed=0):
        attrs, pots, age = self.coach(age)
        rng = np.random.default_rng(seed)
        for _ in range(years):
            attrs = M.progress_attributes(attrs, pots, age, mentor, rng)
        return sum(attrs.values()) - 50 * len(M.ATTRS)

    def test_every_coach_has_a_potential_above_the_attribute_and_young_ones_have_more_room(self):
        df = sample(400)
        for a in M.ATTRS:
            self.assertTrue((df["pot_" + a] >= df[a]).all(), a)
        gap = (df["pot_teaching"] - df["teaching"])
        self.assertGreater(gap[df["age"] <= 36].mean(), gap[df["age"] >= 57].mean() + 8)

    def test_good_mentors_make_a_coach_progress_faster_than_alone(self):
        alone, weak, strong = self.total_gain(None), self.total_gain(30), self.total_gain(95)
        self.assertGreater(alone, 0)                        # il progresse seul, mais lentement
        self.assertGreater(strong, 1.8 * alone)
        self.assertGreater(strong, weak)

    def test_never_exceeds_the_potential_and_old_coaches_decline(self):
        attrs, pots, _ = self.coach()
        rng = np.random.default_rng(1)
        for _ in range(40):
            attrs = M.progress_attributes(attrs, pots, 40, 100, rng)
        self.assertTrue(all(v <= 80 for v in attrs.values()))
        old = {a: 80 for a in M.ATTRS}
        for _ in range(10):
            old = M.progress_attributes(old, pots, 66, 100, rng)
        self.assertLess(sum(old.values()), 80 * len(M.ATTRS))

    def test_mentors_are_head_coach_and_coordinator_of_the_same_side_only(self):
        m = {"HC": 80, "OC": 60, "DC": 100}
        self.assertAlmostEqual(M.mentor_teaching("QB", m), 0.6 * 80 + 0.4 * 60)
        self.assertAlmostEqual(M.mentor_teaching("DL", m), 0.6 * 80 + 0.4 * 100)
        self.assertEqual(M.mentor_teaching("OC", m), 80)             # un coordinateur est formé par le head coach
        self.assertIsNone(M.mentor_teaching("HC", m))
        self.assertIsNone(M.mentor_teaching("QB", {}))

    def test_old_coaches_get_potentials_when_migrated(self):
        old = Migration.OLD
        new = M.upgrade_frame(old)
        for c in M.POTENTIAL_COLUMNS:
            self.assertIn(c, new.columns)
        self.assertTrue(M.upgrade_frame(new).equals(new))


class Calibration(unittest.TestCase):
    def test_league_does_not_drift_towards_99_over_30_years(self):
        rng = np.random.default_rng(3)
        df = sample(250, seed=3)
        df["coach_id"] = [f"K{i}" for i in range(len(df))]
        serial = len(df)
        for year in range(30):
            mentors = {cid: (float(rng.uniform(40, 90)) if rng.random() < 0.6 else None) for cid in df["coach_id"]}
            df = M.progress_frame(df, mentors, rng)
            df["age"] = df["age"] + 1
            retire = rng.random(len(df)) < np.clip((df["age"] - 60) * 0.05, 0, 0.99)
            df = df[~retire]
            fresh = sample(60, seed=100 + year).head(135)
            fresh["coach_id"] = [f"N{serial + i}" for i in range(len(fresh))]
            serial += len(fresh)
            df = pd.concat([df, fresh], ignore_index=True)
        for a in M.ATTRS:
            self.assertTrue(60 <= df[a].mean() <= 74, (a, df[a].mean()))
            self.assertLess((df[a] >= 95).mean(), 0.04, a)
            self.assertGreater(df[a].std(), 9, a)

    def test_progression_slows_near_the_ceiling(self):
        self.assertLess(M.ceiling_factor(92), M.ceiling_factor(70))
        self.assertEqual(M.ceiling_factor(40), 1.0)

    def test_normalization_pulls_an_inflated_league_back_down(self):
        df = sample(200)
        for a in M.ATTRS:
            df[a] = np.clip(df[a] + 12, 0, 95)
            df["pot_" + a] = np.clip(df["pot_" + a] + 12, 0, 95)
        out = M.normalize_frame(df, np.random.default_rng(0))
        self.assertLess(out["teaching"].mean(), df["teaching"].mean() - 1.5)
        self.assertTrue((out["pot_teaching"] >= out["teaching"]).all())


class RetireesBecomeCoaches(unittest.TestCase):
    def player(self, **kw):
        return {"player_id": "PLY1", "name": "DOE  John", "position": "CB", "age": 34, "grade": 90.0, "drive": 85.0, **kw}

    def test_position_and_age_follow_the_player(self):
        c = M.coach_from_player(self.player(), np.random.default_rng(0))
        self.assertEqual((c["name"], c["position"], c["age"], c["former_player_id"]), ("DOE  John", "DB", 34, "PLY1"))
        self.assertEqual(M.coach_from_player(self.player(position="P"), np.random.default_rng(0))["position"], "ST")

    def test_stars_are_better_leaders_but_not_better_teachers(self):
        star = [M.coach_from_player(self.player(grade=95.0), np.random.default_rng(i)) for i in range(150)]
        scrub = [M.coach_from_player(self.player(grade=60.0), np.random.default_rng(i)) for i in range(150)]
        chem = lambda cs: np.mean([c["team_chemistry"] for c in cs])
        teach = lambda cs: np.mean([c["teaching"] for c in cs])
        self.assertGreater(chem(star), chem(scrub) + 3)
        self.assertAlmostEqual(teach(star), teach(scrub), delta=3)

    def test_secondary_position_never_equals_primary(self):
        for i in range(60):
            c = M.coach_from_player(self.player(position="LB"), np.random.default_rng(i))
            self.assertNotEqual(c["secondary position"], c["position"])

if __name__ == "__main__":
    unittest.main()
