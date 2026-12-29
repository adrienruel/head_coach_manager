"""La note d'un quarterback suit ce qui compte en match, et ce que cherche la philosophie de l'équipe (Players/qb_weights.py)."""
import os
import shutil
import sys
import tempfile
import unittest

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Players import qb_weights as Q  # noqa: E402

OLD = {"awareness": 21, "accuracy": 23, "arm_talent": 15, "speed": 6, "learning": 7, "size": 4, "durability": 5, "trucking": 1, "agility": 1, "carrying": 1}
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def grade(player, kind="Balanced"):
    w = Q.PROFILES[kind]
    return sum(player[a] * v for a, v in w.items()) / sum(w.values())


class Profiles(unittest.TestCase):
    base = {a: 75.0 for a in OLD}

    def test_every_profile_sums_to_one_hundred_and_the_engine_to_one(self):
        for kind, w in Q.PROFILES.items():
            self.assertEqual(sum(w.values()), 100, kind)
        self.assertAlmostEqual(sum(Q.ENGINE.values()), 1.0)

    def test_accuracy_counts_most_then_awareness_then_the_arm(self):
        w = Q.PROFILES["Balanced"]
        self.assertTrue(w["accuracy"] > w["awareness"] > w["arm_talent"] > 2 * w["speed"])

    def test_each_philosophy_prefers_its_quarterback(self):
        arm, brain = {**self.base, "arm_talent": 95.0}, {**self.base, "awareness": 90.0, "learning": 85.0}
        legs = {**self.base, "speed": 95.0, "agility": 90.0, "carrying": 85.0}
        self.assertEqual(max((arm, brain, legs), key=lambda p: grade(p, "Strong Arm")), arm)
        self.assertEqual(max((arm, brain, legs), key=lambda p: grade(p, "Game Manager")), brain)
        self.assertEqual(max((arm, brain, legs), key=lambda p: grade(p, "Scrambler")), legs)

    def test_the_game_files_carry_these_weights(self):
        w = pd.read_csv(os.path.join(ROOT, "Players", "Players_weights.csv"), sep=";")
        for kind, mine in Q.PROFILES.items():
            row = w[(w["Position"] == "QB") & (w["Philosophy"] == kind)].iloc[0]
            self.assertEqual({a: float(row[a]) for a in mine}, {a: float(v) for a, v in mine.items()})


class Migration(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        for d in ("Players", "Rosters", "Draft"):
            os.makedirs(os.path.join(self.root, d))
        table = pd.read_csv(os.path.join(ROOT, "Players", "Players_weights.csv"), sep=";")
        for a in [c for c in table.columns if c not in ("Position", "Philosophy")]:
            table.loc[table["Position"] == "QB", a] = OLD.get(a, 0)
        table.to_csv(self.p("Players/Players_weights.csv"), sep=";", index=False)
        shutil.copy(os.path.join(ROOT, "Players", "engine_weights.csv"), self.p("Players/engine_weights.csv"))
        sharp = {**{a: 70.0 for a in OLD}, "accuracy": 95.0}
        rows = pd.DataFrame([{"player_id": "q", "position": "QB", **sharp, "grade": 1.0}, {"player_id": "w", "position": "WR", **sharp, "grade": 61.0}])
        rows.to_csv(self.p("Players/all_players_ratings.csv"), index=False)
        rows.assign(Team="Jets").to_csv(self.p("Rosters/full_roster.csv"), index=False)
        rows.assign(accuracy=60.0, potential_grade=1.0).to_csv(self.p("Players/all_players_potentials.csv"), index=False)
        self.sharp = sharp

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def p(self, name):
        return os.path.join(self.root, *name.split("/"))

    def test_an_old_save_gets_the_new_weights_and_grades_once(self):
        self.assertTrue(Q.migrate(self.root))
        for name in ("Players/all_players_ratings.csv", "Rosters/full_roster.csv"):
            df = pd.read_csv(self.p(name)).set_index("player_id")
            self.assertAlmostEqual(df.loc["q", "grade"], grade(self.sharp))
            self.assertEqual(df.loc["w", "grade"], 61.0)                         # les autres postes ne bougent pas
        pot = pd.read_csv(self.p("Players/all_players_potentials.csv")).set_index("player_id")
        self.assertAlmostEqual(pot.loc["q", "potential_grade"], grade(self.sharp))   # jamais sous le niveau actuel
        engine = pd.read_csv(self.p("Players/engine_weights.csv"), sep=";")
        self.assertEqual(dict(zip(*engine.loc[engine["Position"] == "QB", ["attribute", "weight"]].T.values)), Q.ENGINE)
        self.assertGreater(len(engine[engine["Position"] == "WR"]), 0)
        self.assertFalse(Q.migrate(self.root))                                   # sans effet la deuxième fois


if __name__ == "__main__":
    unittest.main()
