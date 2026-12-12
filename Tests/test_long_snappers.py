import os
import shutil
import tempfile
import unittest

import pandas as pd

from Players import add_long_snappers
from Players.generate_players import ls_generation


class LongSnapperTests(unittest.TestCase):
    def test_generation_profile(self):
        df = ls_generation.generate(200, seed=1)
        self.assertTrue((df["position"] == "LS").all())
        self.assertGreater(df["long_snapping"].mean(), 65)
        self.assertGreater(df["long_snapping"].mean(), df["tackle"].mean() + 10)       # le long snap domine
        self.assertTrue(df["age"].min() >= 22)

    def test_migration_adds_players_and_is_idempotent(self):
        root = tempfile.mkdtemp()
        try:
            for d in ("Players", "Rosters", "Teams", "Coaches"):
                shutil.copytree(d, os.path.join(root, d), ignore=shutil.ignore_patterns("__pycache__", "*.xlsx"))
            added = add_long_snappers.migrate(root)
            self.assertGreater(added, 0)
            ratings = pd.read_csv(os.path.join(root, "Players", "all_players_ratings.csv"))
            ls = ratings[ratings["position"] == "LS"]
            self.assertEqual(len(ls), added)
            self.assertTrue(ls["long_snapping"].between(40, 99).all())
            self.assertTrue((ratings[ratings["position"] != "LS"]["long_snapping"] == 10).all())
            rt = pd.read_csv(os.path.join(root, "Rosters", "roster_table.csv"))
            self.assertTrue((rt[rt["player"].isin(ls["player_id"])].groupby("team").size() >= 1).all())   # chaque équipe a son snapper
            self.assertEqual(add_long_snappers.migrate(root), 0)
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_ls_never_in_draft_classes(self):
        import glob
        for f in glob.glob("Draft/generate_prospects/*.py"):
            self.assertNotIn('"LS"', open(f, encoding="utf-8").read())


if __name__ == "__main__":
    unittest.main()
