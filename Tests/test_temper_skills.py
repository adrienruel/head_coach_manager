"""Potentiel de précision (QB), routes et mains (WR, TE) des nouvelles classes : moins haut en moyenne, mais un 99 reste possible (Draft/generate_prospects_potential.temper_skills)."""
import os
import sys
import unittest

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Draft import generate_prospects_potential as GP  # noqa: E402

N = 2000


def _class(level, potential):
    """N prospects par poste (QB, WR, CB), même niveau et même potentiel partout."""
    pos = np.repeat(["QB", "WR", "CB"], N)
    cols = ["accuracy", "route running", "catching", "man_coverage"]
    now = pd.DataFrame({"position": pos, **{c: float(level) for c in cols}})
    now.loc[now["position"] != "QB", "accuracy"] = 10.0                 # attribut sans objet à ce poste
    pot = now.copy()
    for c in cols:
        pot[c] = np.where(now[c] > 10, float(potential), now[c])
    return now, pot


class TemperSkills(unittest.TestCase):
    def test_lower_on_average_but_the_ceiling_stays(self):
        now, pot = _class(78, 99)
        out = GP.temper_skills(pot, now, np.random.default_rng(1))
        for position, skills in GP.SKILL_CUTS.items():
            if position == "TE":
                continue
            for att, cut in skills.items():
                v = out.loc[out["position"] == position, att]
                self.assertAlmostEqual(99 - v.mean(), cut * (1 - GP.GIFTED_SHARE), delta=0.4, msg=f"{position} {att}")
                self.assertAlmostEqual((v == 99).mean(), GP.GIFTED_SHARE, delta=0.04, msg=f"{position} {att} : part de 99")

    def test_other_positions_and_attributes_do_not_move(self):
        now, pot = _class(78, 95)
        out = GP.temper_skills(pot, now, np.random.default_rng(1))
        cb = out["position"] == "CB"
        pd.testing.assert_frame_equal(out[cb], pot[cb])
        self.assertTrue((out["man_coverage"] == pot["man_coverage"]).all())
        self.assertTrue((out.loc[out["position"] == "WR", "accuracy"] == 10).all())

    def test_never_below_the_current_level(self):
        now, pot = _class(94, 96)
        out = GP.temper_skills(pot, now, np.random.default_rng(1))
        self.assertGreaterEqual(out.loc[out["position"] == "QB", "accuracy"].min(), 94)


if __name__ == "__main__":
    unittest.main()
