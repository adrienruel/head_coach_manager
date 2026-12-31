"""Informations du calendrier pré-draft : mesures du Combine cohérentes avec les attributs, lectures stables, rien d'exact sur les attributs cachés."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Game import predraft_info as info  # noqa: E402


def row(pid, **kw):
    base = {"player_id": pid, "position": "WR", "speed": 70, "agility": 70, "strength": 60, "size": 60, "durability": 70, "drive": 70, "learning": 70,
            "catching": 80, "route running": 60}
    return {**base, **kw}


class Measurables(unittest.TestCase):
    def test_faster_players_run_faster_forties_and_results_are_stable(self):
        fast, slow = info.measurables(row("A", speed=96)), info.measurables(row("A", speed=50))
        self.assertLess(fast["forty"], slow["forty"] - 0.3)
        self.assertEqual(info.measurables(row("A")), info.measurables(row("A")))
        self.assertGreater(info.measurables(row("B", strength=95))["bench"], info.measurables(row("B", strength=30))["bench"])

    def test_heavy_linemen_do_not_run_like_corners(self):
        dt = info.measurables(row("D", position="DL", speed=75, size=90))
        cb = info.measurables(row("D", position="CB", speed=75, size=50))
        self.assertGreater(dt["forty"], cb["forty"] + 0.3)
        self.assertGreater(dt["forty"], 4.6)

    def test_technical_reads_use_the_position_key_attributes_and_are_stable(self):
        reads = info.technical(row("A"), "workout", "T", 2026)
        self.assertEqual([r["attribute"] for r in reads], ["catching", "route running", "agility", "speed"])
        self.assertEqual(reads, info.technical(row("A"), "workout", "T", 2026))
        self.assertIn(reads[0]["label"], ("Elite", "Very good", "Good", "Medium", "Limited"))

    def test_medical_flags_fragile_players_more_often(self):
        bad = sum(info.medical(row(f"P{i}", durability=25), "T", 2026) != "RAS" for i in range(200))
        good = sum(info.medical(row(f"P{i}", durability=90), "T", 2026) != "RAS" for i in range(200))
        self.assertGreater(bad, good + 80)


class NegativeNoise(unittest.TestCase):
    def test_label_never_raises_below_the_lowest_threshold(self):
        # un attribut très bas + un bruit négatif donne une valeur < 0 : le palier le plus bas, pas une StopIteration
        self.assertEqual(info._label(-12.0, info.GRADES), "Limited")
        self.assertEqual(info._label(-3.0, info.BUCKETS), "Problematic")
        self.assertEqual(info._label(99.0, info.BUCKETS), "Exceptional")


if __name__ == "__main__":
    unittest.main()
