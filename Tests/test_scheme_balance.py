"""Équilibre des systèmes (schémas offensifs et défensifs) : voir Tests/scheme_balance.py pour la méthode."""
import os
import statistics as st
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

from Tests import scheme_balance as SB  # noqa: E402

TOLERANCE = 1.2          # points par match : un schéma ne doit pas marquer / concéder plus de 1,2 point de mieux ou de pire que la moyenne des schémas, toutes choses égales


class SchemeSmoke(unittest.TestCase):
    def test_every_scheme_plays_a_complete_game_against_every_kind(self):
        from FootballEngine import schemes as SCH
        for o in SCH.OFFENSE_SCHEMES:
            _, _, pts = SB.cell((o, "Multiple (Hybrid)", [("Packers", "Bears")], [1]))
            self.assertGreaterEqual(pts, 0, o)
        for d in SCH.DEFENSE_SCHEMES:
            _, _, pts = SB.cell(("West Coast", d, [("Packers", "Bears")], [1]))
            self.assertGreaterEqual(pts, 0, d)


@unittest.skipUnless(os.environ.get("SCHEME_BALANCE"), "long (plusieurs minutes) : SCHEME_BALANCE=1 [WORKERS=n] pour la jouer")
class SchemeBalance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.grid, cls.off, cls.dfn = SB.measure(16, 6, workers=int(os.environ.get("WORKERS", "8")))

    def test_no_offense_scheme_is_intrinsically_better_than_another(self):
        mean = st.mean(self.off.values())
        for k, v in self.off.items():
            self.assertLess(abs(v - mean), TOLERANCE, f"{k} : {v - mean:+.1f} point par match")

    def test_no_defense_scheme_is_intrinsically_better_than_another(self):
        mean = st.mean(self.dfn.values())
        for k, v in self.dfn.items():
            self.assertLess(abs(v - mean), TOLERANCE, f"{k} : {v - mean:+.1f} point par match")


if __name__ == "__main__":
    unittest.main()
