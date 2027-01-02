"""Bubble screen, wheel, sprint out : trois jeux qui doivent valoir la peine d'être appelés, sans devenir des jeux magiques."""
import statistics as st
import unittest

from FootballEngine import play_lab as L

COVERS = ("cover_2", "cover_3", "cover_4", "cover_1")


def mean(play, cover, n=70):
    return st.mean(L.sample(play, (cover, "none"), n, drill=70))


class WeakPlays(unittest.TestCase):
    def test_worth_calling_but_not_magic(self):
        for play in ("bubble_screen", "wheel", "sprint_out"):
            y = st.mean(mean(play, c) for c in COVERS)
            self.assertGreater(y, 2.8, f"{play} ne rapporte rien : {y:.1f}")
            self.assertLess(y, 10.5, f"{play} bat tout : {y:.1f}")

    def test_bubble_punishes_soft_corners(self):
        """La bulle prend ce que donne un corner qui recule ; collé, il l'arrête."""
        self.assertGreater(mean("bubble_screen", "cover_3", 120), mean("bubble_screen", "cover_1", 120) + 0.8)


if __name__ == "__main__":
    unittest.main()
