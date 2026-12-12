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
            r = pd.read_csv(os.path.join(root, "Players", "all_players_ratings.csv"))              # la base du jeu est déjà migrée : repartir sans LS
            for f in ("all_players_ratings", "all_players_potentials", "all_players_espn"):
                path = os.path.join(root, "Players", f + ".csv")
                d = pd.read_csv(path)
                d[d["position"] != "LS"].to_csv(path, index=False)
            rt_path = os.path.join(root, "Rosters", "roster_table.csv")
            rt0 = pd.read_csv(rt_path)
            rt0[~rt0["player"].isin(r[r["position"] == "LS"]["player_id"])].to_csv(rt_path, index=False)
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


class SnapEngineTests(unittest.TestCase):
    def _game(self):
        from FootballEngine import game as G
        g = G.Game.__new__(G.Game)
        return G, g

    def test_snap_effect_scales_with_quality(self):
        import random
        from FootballEngine import game as G
        from FootballEngine.roster import Player

        class Team:
            def __init__(self, p):
                self.p = p

            def best(self, pos):
                return self.p if pos == "LS" else None

        def bad_rate(skill):
            ls = Player("x", "X", "LS", 70.0, {"long_snapping": skill, "awareness": skill})
            g = G.Game.__new__(G.Game)
            g.rng, g.teams, g.stats = random.Random(3), {"T": Team(ls)}, {}
            n = sum(g._snap("T")[1] for _ in range(6000))
            return n / 6000

        self.assertLess(bad_rate(95), bad_rate(50))
        self.assertGreater(bad_rate(50), 0.015)


if __name__ == "__main__":
    unittest.main()
