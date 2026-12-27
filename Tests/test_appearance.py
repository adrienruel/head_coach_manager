import os
import tempfile
import unittest

import pandas as pd

from Game import appearance as AP


class AppearanceTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old = AP.PATH, AP.SOURCES
        AP.PATH = os.path.join(self.tmp.name, "appearance.csv")
        AP.SOURCES = (os.path.join(self.tmp.name, "ratings.csv"),)
        self.write([("P1", "OL", 90), ("P2", "CB", 40)])

    def tearDown(self):
        AP.PATH, AP.SOURCES = self.old
        self.tmp.cleanup()

    def write(self, rows):
        pd.DataFrame(rows, columns=["player_id", "position", "size"]).to_csv(AP.SOURCES[0], index=False)

    def test_fixed_once_created(self):
        first = AP.looks(["P1", "P2"])
        self.write([("P1", "DL", 30), ("P2", "S", 99)])                  # nouveau poste, autre gabarit
        self.assertEqual(AP.looks(["P1", "P2"]), first)

    def test_position_drives_build(self):
        t = AP.of(["P1", "P2"])
        self.assertGreater(t["P1"]["weight"], t["P2"]["weight"] + 80)
        self.assertGreater(t["P1"]["height"], t["P2"]["height"])

    def test_same_weight_as_combine(self):
        from Game.predraft_info import measurables
        self.assertEqual(AP.of(["P1"])["P1"]["weight"], measurables({"player_id": "P1", "position": "OL", "size": 90})["weight"])

    def test_unknown_player_ignored(self):
        self.assertEqual(AP.looks(["nobody"]), {})
        self.assertFalse(os.path.exists(AP.PATH))

    def test_measures_text(self):
        self.assertEqual(AP.measures({"height": 74, "weight": 215}), "6'2\" · 215 lb")


if __name__ == "__main__":
    unittest.main()
