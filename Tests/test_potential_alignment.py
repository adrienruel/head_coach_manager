"""Le potentiel rejoint le niveau avec l'âge : plus d'ancien espoir en déclin avec un potentiel de jeune."""
import os
import sys
import unittest

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from Players import development as dev  # noqa: E402

ATTRS = pd.DataFrame({"Attribute": ["speed", "awareness", "accuracy"], "Category": ["physical", "mental", "technical"]})


def frame(ages, level=70, pot=90):
    ratings = pd.DataFrame({"player_id": [f"P{i}" for i in range(len(ages))], "age": ages, "speed": level, "awareness": level, "accuracy": 5})
    potentials = pd.DataFrame({"player_id": ratings["player_id"], "speed": pot, "awareness": pot, "accuracy": pot})
    return ratings, potentials


class Alignment(unittest.TestCase):
    def test_headroom_shrinks_with_age(self):
        self.assertIsNone(dev.potential_headroom(22))
        self.assertIsNone(dev.potential_headroom(24))
        values = [dev.potential_headroom(a) for a in (25, 26, 27, 28, 29, 30, 34)]
        self.assertEqual(values, sorted(values, reverse=True))
        self.assertEqual(dev.potential_headroom(30), 0)

    def test_young_keep_their_potential_veterans_lose_it(self):
        ages = [21, 24, 25, 27, 29, 30, 33]
        ratings, pot = frame(ages)
        out = dev.align_potentials(ratings, pot, ATTRS).set_index("player_id")
        self.assertEqual(out.loc["P0", "speed"], 90)                       # 21 ans : inchangé
        self.assertEqual(out.loc["P1", "speed"], 90)                       # 24 ans : inchangé
        self.assertEqual(out.loc["P2", "speed"], 70 + dev.POTENTIAL_HEADROOM[25])
        self.assertEqual(out.loc["P3", "speed"], 70 + dev.POTENTIAL_HEADROOM[27])
        self.assertEqual(out.loc["P5", "speed"], 70)                       # 30 ans : potentiel = niveau
        self.assertEqual(out.loc["P6", "awareness"], 70)

    def test_never_below_the_level_and_inapplicable_attributes_untouched(self):
        ratings, pot = frame([31, 31], level=70, pot=60)                   # potentiel déjà sous le niveau : relevé au niveau (comme ailleurs)
        out = dev.align_potentials(ratings, pot, ATTRS)
        self.assertTrue((out["speed"] >= 70).all())
        self.assertTrue((out["accuracy"] == 60).all())                     # niveau <= 10 : attribut non applicable, on n'y touche pas

    def test_alignment_is_by_player_id_not_by_row_order(self):
        ratings, pot = frame([22, 32])
        out = dev.align_potentials(ratings, pot.iloc[::-1].reset_index(drop=True), ATTRS).set_index("player_id")
        self.assertEqual(out.loc["P0", "speed"], 90)
        self.assertEqual(out.loc["P1", "speed"], 70)


class RealLeague(unittest.TestCase):
    @unittest.skipUnless(os.path.exists(os.path.join(ROOT, "Players", "all_players_potentials.csv")), "données absentes")
    def test_no_veteran_keeps_a_young_potential_after_alignment(self):
        os.chdir(ROOT)
        ratings, pot = pd.read_csv("Players/all_players_ratings.csv"), pd.read_csv("Players/all_players_potentials.csv")
        attrs = pd.read_csv("Players/attribute_cat.csv", sep=";")
        out = dev.align_potentials(ratings, pot, attrs).set_index("player_id")
        cur = ratings.drop_duplicates("player_id").set_index("player_id")
        old = cur[cur["age"] >= 30].index.intersection(out.index)
        for attr in attrs["Attribute"]:
            if attr in out.columns and attr in cur.columns:
                gap = (out.loc[old, attr] - cur.loc[old, attr])[cur.loc[old, attr] > 10].dropna()
                self.assertLessEqual(float(gap.max()) if len(gap) else 0.0, 0.0 + 1e-9, attr)


if __name__ == "__main__":
    unittest.main()
