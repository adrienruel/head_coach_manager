"""La matrice concept de passe x couverture : ce que le livre annonce doit rester vrai sur le terrain (python -m FootballEngine.play_lab matchups pour la refaire)."""
import os
import statistics
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import concepts, play_lab as L  # noqa: E402
from FootballEngine.playbook import PASS_CONCEPTS, PASS_MATCHUPS  # noqa: E402

N = 260
MAN, ZONE = ("cover_1", "man"), ("cover_3", "cover_4")
# les classiques : (jeu, il doit y gagner plus..., ...que là) ; tirages différents de ceux de la mesure
CLASSICS = (("wheel", MAN, ZONE), ("mesh_wheel", MAN, ZONE), ("curl", ("cover_3",), ("cover_2",)), ("fade", MAN, ("cover_4",)),
            ("twin_post", ("cover_2",), ("cover_4",)), ("verticals", MAN, ("cover_4",)))


def yards(play, covers, n=N, seed=90_000):
    return statistics.mean(x for c in covers for x in L._short(L.sample(play, (c, "none"), n, seed=seed, drill=L.READY)))


class Matrix(unittest.TestCase):
    def test_every_pass_is_measured_against_every_defense(self):
        self.assertEqual({p for p in L.supported() if p in PASS_CONCEPTS}, set(PASS_MATCHUPS["plays"]))
        for gaps in PASS_MATCHUPS["plays"].values():
            self.assertEqual(set(gaps), {*L.COVERAGES, "blitz"})

    def test_labels_come_from_the_matrix(self):
        for pid, gaps in PASS_MATCHUPS["plays"].items():
            for k in concepts.beats(pid):
                self.assertGreaterEqual(gaps[k], 0.98, (pid, k))

    def test_the_classics_beat_what_they_are_built_to_beat(self):
        for play, good, bad in CLASSICS:
            self.assertGreater(yards(play, good), yards(play, bad), play)

    def test_the_matrix_is_up_to_date(self):
        """Les étiquettes les plus nettes, rejouées avec d'autres tirages : si le moteur ou un tracé a changé au point de les démentir, la matrice est à refaire."""
        strong = sorted(((g, p, k) for p, gaps in PASS_MATCHUPS["plays"].items() for k, g in gaps.items() if k in concepts.beats(p) and k != "blitz"), reverse=True)[:12]
        kept = 0
        for _, p, k in strong:
            others = [c for c in ("cover_1", "cover_2", "cover_3", "cover_4") if c != k and c not in concepts.beats(p)]
            kept += yards(p, (k,)) - PASS_MATCHUPS["usual"][k] > yards(p, others, N // 2) - statistics.mean(PASS_MATCHUPS["usual"][c] for c in others)
        self.assertGreaterEqual(kept, 9, f"{kept} / {len(strong)} labels still hold: run python -m FootballEngine.play_lab matchups")

    def test_the_page_shows_every_pass(self):
        with tempfile.TemporaryDirectory() as d:
            with open(L.matrix(os.path.join(d, "m.html")), encoding="utf-8") as f:
                page = f.read()
        self.assertEqual(page.count('class="m"'), len(PASS_MATCHUPS["plays"]))


if __name__ == "__main__":
    unittest.main()
