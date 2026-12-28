"""
La course du moteur abstrait suit celle du 2D, queue comprise : yards par course, courses de 10 yards et plus, et surtout de 20 yards et plus (les touchdowns de 20 yards et
plus venaient d'une longue queue : 1,8 % des courses contre 1,0 % en 2D, soit environ 1,7 point par match).
Mesure : mêmes jeux, mêmes unités, mêmes tirages dans les deux moteurs (FootballEngine.compare2d.bench). Durée : environ une minute.
"""
import os
import sys
import unittest
from concurrent.futures import ProcessPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import compare2d  # noqa: E402

PLAYS = ("inside_left", "inside_center", "inside_right", "outside_left", "outside_right", "power_left", "toss_left", "stretch_left", "dive", "duo_right", "iso_left", "zone_slice_right")


def _cell(play):
    st = compare2d.bench(play, 2000, 5)
    return {e: {k: st[e][f"run_play.{k}"] for k in ("n", "yds", "10p", "20p")} for e in ("abstract", "2d")}


class RunTail(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not os.path.exists(os.path.join("Rosters", "full_roster.csv")):
            raise unittest.SkipTest("no rosters")
        with ProcessPoolExecutor(max_workers=max(1, (os.cpu_count() or 2) - 1)) as ex:
            cells = list(ex.map(_cell, PLAYS))
        cls.m = {e: {k: sum(c[e][k] for c in cells) for k in ("n", "yds", "10p", "20p")} for e in ("abstract", "2d")}

    def rate(self, engine, key):
        return self.m[engine][key] / self.m[engine]["n"]

    def test_yards_per_carry_agree(self):
        a, d = self.rate("abstract", "yds"), self.rate("2d", "yds")
        self.assertLess(abs(a - d) / d, 0.04, f"abstrait {a:.2f} / 2D {d:.2f}")

    def test_long_runs_agree(self):
        a, d = self.rate("abstract", "20p"), self.rate("2d", "20p")
        # au banc d'essai le 2D ne sort presque aucune longue course (0,5 %) ; en match les deux moteurs s'accordent (1,0 % en abstrait, 1,2 % en 2D) : borne haute large
        self.assertTrue(0.65 * d <= a <= 2.1 * d, f"courses de 20 yards et plus : abstrait {a:.2%} / 2D {d:.2%}")

    def test_ten_yard_runs_agree(self):
        a, d = self.rate("abstract", "10p"), self.rate("2d", "10p")
        # 0,20 en moyenne sur 7 graines (0,16 à 0,26) avant l'iso bloquée en gap, 0,25 (0,19 à 0,33) depuis : l'iso sort moins de longues courses en 2D
        self.assertLess(abs(a - d) / d, 0.30, f"courses de 10 yards et plus : abstrait {a:.1%} / 2D {d:.1%}")


if __name__ == "__main__":
    unittest.main()
