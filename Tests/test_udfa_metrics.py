import unittest

import pandas as pd

from Game import league_health as LH


class RoundShares(unittest.TestCase):
    def setUp(self):
        LH.ROUND_OF.clear()
        LH.INITIAL_CLASS.clear()

    def test_undrafted_starters_are_counted_and_initial_class_excluded(self):
        rows = []
        for i in range(120):
            rows.append({"player_id": f"d{i}", "position": "WR", "grade": 90.0 - i * 0.1, "entry_age": 22.0})
            LH.ROUND_OF[f"d{i}"] = 1 + i % 7
        for i in range(30):
            rows.append({"player_id": f"u{i}", "position": "WR", "grade": 70.0 - i * 0.1, "entry_age": 22.0})
        for i in range(30):
            rows.append({"player_id": f"i{i}", "position": "WR", "grade": 95.0 + i * 0.01, "entry_age": 22.0})
            LH.INITIAL_CLASS.add(f"i{i}")
        df = pd.DataFrame(rows)
        # le 32e meilleur WR : seuls les 32 premiers comptent ; ici les 30 de la draft initiale + 2 drafté -> trop peu de joueurs connus
        self.assertIsNone(LH.round_shares(df)["starters_r1"])
        df.loc[df["player_id"].str.startswith("i"), "grade"] = 10.0
        out = LH.round_shares(df)
        self.assertIsNone(out["starters_udfa"])           # 32 titulaires drafté seulement : moins de 50 joueurs connus

    def test_udfa_share(self):
        rows = [{"player_id": f"d{i}", "position": "WR", "grade": 90.0 - i * 0.01, "entry_age": 22.0} for i in range(60)]
        rows += [{"player_id": f"u{i}", "position": "WR", "grade": 80.0 - i * 0.01, "entry_age": 22.0} for i in range(20)]
        for i in range(60):
            LH.ROUND_OF[f"d{i}"] = 1
        df = pd.DataFrame(rows)
        # postes : 32 titulaires, tous des drafté -> 0 % de non-draftés ; avec 40 postes (4 positions) on en aurait plus
        rows2 = []
        for pos in ("WR", "RB"):
            for i in range(40):
                rows2.append({"player_id": f"{pos}d{i}", "position": pos, "grade": 90.0 - i * 0.1, "entry_age": 22.0})
                LH.ROUND_OF[f"{pos}d{i}"] = 1
            for i in range(12):
                rows2.append({"player_id": f"{pos}u{i}", "position": pos, "grade": 95.0 + i * 0.1, "entry_age": 22.0})
        out = LH.round_shares(pd.DataFrame(rows2))
        self.assertAlmostEqual(out["starters_udfa"] + out["starters_r1"], 100.0, places=5)
        self.assertGreater(out["starters_udfa"], 30.0)


if __name__ == "__main__":
    unittest.main()
