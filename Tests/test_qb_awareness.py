"""
L'awareness du QB compte : +10 points d'awareness lui font lire la défense plus souvent (moins de balles lancées dans une défense qu'il n'a pas vue), dans les deux moteurs,
pour une part de ce que rapporte la précision (le poids de l'awareness dans la note du QB est de 0,26 contre 0,34 pour la précision). Mesure : yards par dropback
(interception = -45), mêmes jeux et mêmes tirages avant et après.
Durée : environ une minute.
"""
import os
import sys
import unittest
from concurrent.futures import ProcessPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import compare2d  # noqa: E402

PLAYS = ("short", "intermediate", "deep", "slant", "curl", "pa_post", "pa_boot", "sprint_out")
N = 1400                                     # 700 : trop de bruit (0,14 à 0,51 yard selon les fichiers de maîtrise présents)


def _cell(args):
    play, attr = args
    if attr:
        def boost(players, delta, attr=attr):
            for p in players:
                p.a = dict(p.a)
                p.a[attr] = min(99.0, p.a.get(attr, 40.0) + delta)
        compare2d._boost = boost
        stats = compare2d.bench(play, N, 11, ("off", ("QB",), 10.0))
    else:
        stats = compare2d.bench(play, N, 11)
    return {e: compare2d._per_play(stats[e]) for e in ("abstract", "2d")}


def gains():
    with ProcessPoolExecutor(max_workers=max(1, (os.cpu_count() or 2) - 1)) as ex:
        runs = {a: list(ex.map(_cell, [(p, a) for p in PLAYS])) for a in (None, "awareness", "accuracy")}
    out = {}
    for attr in ("awareness", "accuracy"):
        out[attr] = {e: sum(r[e] - b[e] for r, b in zip(runs[attr], runs[None])) / len(PLAYS) for e in ("abstract", "2d")}
    return out


class QBAwareness(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not os.path.exists(os.path.join("Rosters", "full_roster.csv")):
            raise unittest.SkipTest("no rosters")
        cls.g = gains()

    def test_awareness_pays_in_both_engines(self):
        for engine in ("abstract", "2d"):
            self.assertGreater(self.g["awareness"][engine], 0.2, f"{engine} : +10 d'awareness rapporte {self.g['awareness'][engine]:+.2f} yard par dropback")

    def test_awareness_is_a_real_part_of_the_quarterback(self):
        """Au moins un tiers de ce que rapporte la précision (le 2D donnait 10 % avant la lecture de la défense)."""
        for engine in ("abstract", "2d"):
            share = self.g["awareness"][engine] / self.g["accuracy"][engine]
            self.assertGreater(share, 0.31, f"{engine} : l'awareness rapporte {share:.0%} de la précision")

    def test_the_two_engines_agree_on_awareness(self):
        a, d = self.g["awareness"]["abstract"], self.g["awareness"]["2d"]
        self.assertLess(abs(a - d), 0.35, f"abstrait {a:+.2f} / 2D {d:+.2f}")


if __name__ == "__main__":
    unittest.main()
