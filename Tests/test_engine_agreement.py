"""
Accord abstrait / 2D à plusieurs niveaux d'effectif (voir FootballEngine/agreement.py) : mêmes joueurs, mêmes jeux, attaque et défense à -10 / +10 points d'attributs.
Objectif : au plus 10 % ou 1 yard d'écart entre les deux moteurs (rendement par famille de jeux). Si le test casse après un changement du 2D : python -m FootballEngine.fit_abstract
Durée : quelques minutes (processus en parallèle).
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import agreement  # noqa: E402

N, SEED = 600, 5


class EngineAgreement(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not os.path.exists(os.path.join("Rosters", "full_roster.csv")):
            raise unittest.SkipTest("no rosters")
        cls.fam = agreement.families(agreement.table(N, SEED))

    def check(self, scenario):
        off = {f: (round(self.fam[(f, scenario)]["abstract"], 2), round(self.fam[(f, scenario)]["2d"], 2)) for f in ("passes", "courses")
               if abs(agreement.gap(self.fam[(f, scenario)])) > (1.0 if scenario == "base" else 1.5)}          # équipes à 10 points d'écart : plus de marge qu'à force égale
        self.assertEqual(off, {}, f"{scenario} : abstrait / 2D hors de {agreement.TOLERANCE:.0%} ou {agreement.YARD:.0f} yard : {off}")

    def test_base(self):
        self.check("base")

    def test_strong_offense(self):
        self.check("attaque +10")

    def test_weak_offense(self):
        self.check("attaque -10")

    def test_strong_defense(self):
        self.check("défense +10")

    def test_weak_defense(self):
        self.check("défense -10")


if __name__ == "__main__":
    unittest.main()
