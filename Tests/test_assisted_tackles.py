"""Plaquages assistés et sacks au bilan (Game._tackle) : totaux comme en NFL, un sack est un plaquage pour perte, le tirage ne change pas le match."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import game as G, roster  # noqa: E402


def season(engine, n):
    rows = []
    for seed in range(n):
        rows += G.simulate_game(roster.load_team("Bears"), roster.load_team("Lions"), seed=seed, engine=engine, keep_traces=False).stats.values()
    return rows


class Assists(unittest.TestCase):
    def test_a_third_of_the_tackles_are_shared(self):
        for engine, n in (("abstract", 8), ("2d", 4)):
            rows = season(engine, n)
            total, shared = sum(r["tackles"] for r in rows), sum(r["assist_tackles"] for r in rows)
            self.assertTrue(45 < total / n / 2 < 85, (engine, total / n / 2))
            self.assertTrue(0.2 < shared / total < 0.6, (engine, shared / total))
            self.assertEqual(shared % 2, 0)                                       # toujours deux joueurs

    def test_a_sack_is_a_tackle_for_loss(self):
        for r in season("abstract", 6):
            self.assertGreaterEqual(r["tackles"], r["sacks"])
            self.assertGreaterEqual(r["tfl"], r["sacks"])


if __name__ == "__main__":
    unittest.main()
