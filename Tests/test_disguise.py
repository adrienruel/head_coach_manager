"""
Quand toute la ligue apprend son playbook, l'attaque ne doit pas être seule à en profiter : une défense qui maîtrise son appel le déguise (resolve.disguise).
    python -m unittest Tests.test_disguise -v
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from FootballEngine import resolve as R  # noqa: E402


class Unit:
    def __init__(self, known=None):
        self.known = known


def read(qb_mastery, defense_mastery, awareness=83.0):
    skill = (1 - R.READ_MASTERY_WEIGHT) * awareness + R.READ_MASTERY_WEIGHT * (70.0 + qb_mastery - R.READ_MASTERY_REF)
    return R.read_probability(skill - R.disguise(Unit(defense_mastery)), 70.0, 70.0, 0.0)


class Disguise(unittest.TestCase):
    def test_the_league_reads_as_well_when_everybody_has_learned(self):
        """Maîtrises mesurées dans une ligue simulée : semaine 1 de la première année, puis fin de la deuxième."""
        start, later = read(32.0, 32.0), read(67.0, 79.0)
        self.assertLess(abs(start - later), 0.05)

    def test_each_side_gains_from_its_own_work(self):
        self.assertGreater(read(80.0, 60.0), read(50.0, 60.0))
        self.assertLess(read(65.0, 90.0), read(65.0, 40.0))

    def test_awareness_keeps_its_weight(self):
        for defense in (None, 30.0, 90.0):
            gain = read(65.0, defense, 88.0) - read(65.0, defense, 78.0)
            self.assertAlmostEqual(gain, R.Tuning.READ_SLOPE * 10 * (1 - R.READ_MASTERY_WEIGHT), places=6)

    def test_benches_without_mastery_are_unchanged(self):
        self.assertEqual(R.disguise(Unit()), 0.0)


if __name__ == "__main__":
    unittest.main()
