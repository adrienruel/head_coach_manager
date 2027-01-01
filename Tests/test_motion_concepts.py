"""Une motion change la distribution des routes d'un concept (presnap2d.called_slots)."""
import random
import unittest
from unittest import mock

from FootballEngine import geometry as G
from FootballEngine import playbook as PB
from FootballEngine import plays2d, presnap2d
from Tests.test_pass_shape import units

I_FORM = next(k for k, f in PB.FORMATIONS.items() if f["set"] == "i_form")


class SmashFromTheIForm(unittest.TestCase):
    def slots(self):
        off, dfn = units(1, "21")
        return off, dfn, G.offense_alignment(off, I_FORM, 30.0, G.MID)

    def test_without_motion_y_and_the_flanker_run_it(self):
        _, _, slots = self.slots()
        r = G.concept_routes("smash", presnap2d.called_slots(slots, None, 30.0, G.MID))
        self.assertEqual((r["Z"], r["Y"]), ("hitch", "corner"))

    def test_the_flanker_in_motion_takes_the_smash_to_the_split_end(self):
        _, _, slots = self.slots()
        r = G.concept_routes("smash", presnap2d.called_slots(slots, "fly", 30.0, G.MID))
        self.assertEqual((r["X"], r["Z"], r["Y"]), ("hitch", "corner", "post"))

    def test_the_2d_play_runs_the_routes_of_the_new_alignment(self):
        off, dfn, _ = self.slots()
        seen, real = [], G.concept_routes

        def spy(play, slots, *a, **k):
            seen.append(real(play, slots, *a, **k))
            return seen[-1]
        with mock.patch.object(G, "concept_routes", spy):
            plays2d.pass_2d(off, dfn, PB.PASS_CONCEPTS["smash"], PB.COVERAGES["cover_3"], PB.BLITZES["none"], None, (None, None), 70, 70,
                            random.Random(1), 70, record=False, formation=I_FORM, motion="fly")
        self.assertEqual({seen[0]["X"], seen[0]["Z"]}, {"hitch", "corner"})          # en miroir, X et Z échangent leurs noms


if __name__ == "__main__":
    unittest.main()
