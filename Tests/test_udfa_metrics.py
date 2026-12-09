import unittest

import pandas as pd

from Game import league_health as LH


class RoundShares(unittest.TestCase):
    def setUp(self):
        LH.ROUND_OF.clear()
        LH.INITIAL_CLASS.clear()

    def test_starter_line_uses_every_starter_slot_of_the_position(self):
        df = pd.DataFrame({"position": ["WR"] * 200, "grade": [100.0 - i * 0.1 for i in range(200)]})
        self.assertAlmostEqual(LH.starter_lines(df)["WR"], 100.0 - 95 * 0.1)             # 32 équipes x 3 WR = 96 titulaires

    def test_undrafted_share_and_initial_class_excluded(self):
        rows = []
        for i in range(70):                                                              # drafté tour 1, notes moyennes
            rows.append({"player_id": f"d{i}", "position": "WR", "grade": 80.0 - i * 0.1, "entry_age": 22.0})
            LH.ROUND_OF[f"d{i}"] = 1
        for i in range(30):                                                              # non-draftés, meilleures notes
            rows.append({"player_id": f"u{i}", "position": "WR", "grade": 90.0 - i * 0.1, "entry_age": 22.0})
        for i in range(30):                                                              # draft initiale : exclus du total
            rows.append({"player_id": f"i{i}", "position": "WR", "grade": 70.0 - i * 0.1, "entry_age": 22.0})
            LH.INITIAL_CLASS.add(f"i{i}")
        out = LH.round_shares(pd.DataFrame(rows))
        self.assertAlmostEqual(out["starters_udfa"] + out["starters_r1"], 100.0, places=5)
        self.assertGreater(out["starters_udfa"], 25.0)

    def test_not_enough_known_players(self):
        df = pd.DataFrame({"player_id": [f"p{i}" for i in range(40)], "position": "WR", "grade": 80.0, "entry_age": 22.0})
        self.assertIsNone(LH.round_shares(df)["starters_r1"])


if __name__ == "__main__":
    unittest.main()
