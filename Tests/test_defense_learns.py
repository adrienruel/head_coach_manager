"""La défense apprend pendant le match : un concept revu est reconnu plus tôt, dans les deux moteurs, et la contre-attaque du même concept la punit."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from FootballEngine import audibles as AU, play_lab as L, plays2d as P, resolve as R


def _yards(concept, n=70, **kw):
    f = P.pass_2d
    P.pass_2d = lambda *a, **k: f(*a, **{**k, **kw})
    try:
        v = [y for cov in ("cover_1", "cover_3", "cover_2", "cover_4") for y in L._short(L.sample(concept, (cov, "none"), n, seed=9, drill=74))]
    finally:
        P.pass_2d = f
    return sum(v) / len(v)


class DefenseLearns(unittest.TestCase):
    def test_familiarity_grows_with_repetition_and_coordinator(self):
        self.assertEqual(R.familiarity(0, 80), 0.0)
        self.assertEqual(R.familiarity(1, 80), 0.0)
        self.assertLess(R.familiarity(3, 80), R.familiarity(5, 80))
        self.assertLess(R.familiarity(4, 45), R.familiarity(4, 85))
        self.assertLess(R.familiarity(40, 99), 1.0)

    def test_a_repeated_concept_gains_less_on_the_field(self):
        self.assertLess(_yards("out", known=0.8), _yards("out") - 0.8)
        self.assertLess(_yards("curl", known=0.8), _yards("curl") - 0.4)

    def test_the_counter_punishes_the_defense_that_jumps(self):
        gain = sum(_yards(c, 100, baited=0.8) - _yards(c, 100) for c in ("sluggo", "stick_nod", "double_move")) / 3.0
        self.assertGreater(gain, 0.6)

    def test_a_double_move_is_thrown_after_the_fake(self):
        air, f = [], P.pass_2d

        def spy(*a, **k):
            r = f(*a, **k)
            if r.kind == "complete" and r.target.position == "WR":
                air.append(r.air_yards)
            return r
        P.pass_2d = spy
        try:
            L.sample("double_move", ("cover_1", "none"), 80, seed=3, drill=74)
        finally:
            P.pass_2d = f
        self.assertGreater(sum(air) / len(air), 14.0)

    def test_the_quarterback_drops_a_worn_audible(self):
        from FootballEngine import ai
        here, alt = (ai.OffCall("11", "pass", c, None, None, None) for c in ("pa_leak", "slant"))
        s = {"down": 1, "distance": 10, "yard_line": 40}
        self.assertGreater(AU.situation_cost(here, alt, {**s, "known": {"slant": 0.8}}), AU.situation_cost(here, alt, s))


if __name__ == "__main__":
    unittest.main()
