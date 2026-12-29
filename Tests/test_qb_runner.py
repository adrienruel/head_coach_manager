"""Le QB qui court : ses jambes comptent autant dans le moteur rapide que dans le 2D, et sa vision (non notée) ne compte pas."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from FootballEngine import resolve as R  # noqa: E402


class QB(dict):
    def mix(self, **w):
        return sum(self[k] * v for k, v in w.items()) / sum(w.values())


def qb(speed, agility, trucking, vision=10):
    return QB(speed=speed, agility=agility, trucking=trucking, vision=vision)


class QBRunner(unittest.TestCase):
    def test_legs_matter(self):
        slow, mid, fast = (R.qb_runner(q) for q in (qb(60, 45, 30), qb(75, 58, 40), qb(95, 90, 60)))
        self.assertAlmostEqual(mid, 50.75, delta=1.0)
        self.assertGreater(mid - slow, 18)
        self.assertGreater(fast - mid, 35)

    def test_unrated_vision_is_ignored(self):
        self.assertEqual(R.qb_runner(qb(80, 70, 50, 10)), R.qb_runner(qb(80, 70, 50, 90)))


if __name__ == "__main__":
    unittest.main()
