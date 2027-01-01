"""Green dog (le défenseur en homme part sur le QB si son vis-à-vis bloque), « Everyone » à sept, blitz d'un défensive back, et bloquer puis sortir."""
import random
import unittest
from dataclasses import replace

from FootballEngine import play_lab as L, playbook as PB, plays2d as P, protections as PROT, resolve as R, roster
from FootballEngine.playbook import BLITZES, COVERAGES, DEF_PERSONNEL, OFF_PERSONNEL, PASS_CONCEPTS


class GreenDogTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.off_team, cls.def_team = roster.load_team("Patriots"), roster.load_team("Ravens")

    def snaps(self, n, blitz, cover="cover_1", back="auto", te="auto", play="stick"):
        """Les événements vus sur n actions : [(types, résultat)]."""
        form, _ = L._look(play)
        concept = replace(PASS_CONCEPTS[play], protection=PROT.custom("half_left", back, te))
        out, mark = [], P.World.mark
        seen = []

        def spy(w, kind, **k):
            seen.append((kind, k))
            return mark(w, kind, **k)
        P.World.mark = spy
        try:
            for i in range(n):
                seen.clear()
                off = R.build_off_unit(self.off_team.fresh(), OFF_PERSONNEL["11"], "pass")
                dfn = R.build_def_unit(self.def_team.fresh(), DEF_PERSONNEL["nickel"])
                r = P.pass_2d(off, dfn, concept, COVERAGES[cover], BLITZES[blitz], None, (None, None), 70, 70, random.Random(i), 60, formation=form, record=False, motion_key=str(i))
                out.append(({k for k, _ in seen}, r, list(seen)))
        finally:
            P.World.mark = mark
        return out

    def test_he_rushes_when_his_man_blocks_only_in_man_and_only_on_the_call(self):
        self.assertTrue(all("green_dog" in s for s, _, _ in self.snaps(20, "green_dog", back="stay", te="stay")))
        self.assertFalse(any("green_dog" in s for s, _, _ in self.snaps(20, "none", back="stay", te="stay")))
        self.assertFalse(any("green_dog" in s for s, _, _ in self.snaps(20, "green_dog", cover="cover_3", back="stay", te="stay")))

    def test_he_does_not_rush_when_his_man_runs_a_route(self):
        rushed = [k["on"] for _, _, ev in self.snaps(30, "green_dog", back="stay", te="release") for kind, k in ev if kind == "green_dog"]
        tes = {p.id for p in R.build_off_unit(self.off_team.fresh(), OFF_PERSONNEL["11"], "pass").tes}
        self.assertTrue(rushed)
        self.assertFalse(tes & set(rushed))

    def test_block_then_release_beats_it(self):
        out = self.snaps(150, "green_dog", back="chip", te="chip")
        both = [(s, r) for s, r, _ in out if {"green_dog", "slips_out"} <= s]
        self.assertGreater(len(both), 100)
        hits = [r.yards for _, r in both if r.kind == "complete" and r.target is not None and r.target.position in ("RB", "TE")]
        self.assertGreater(len(hits), 8)
        self.assertGreater(sum(hits) / len(hits), 7.0)          # il sort dans le dos de celui qui est parti

    def test_everyone_sends_seven_and_a_back_blitz_sends_a_back(self):
        for pers in ("4-3", "3-4", "nickel", "dime"):
            dfn = R.build_def_unit(self.def_team.fresh(), DEF_PERSONNEL[pers])
            self.assertGreaterEqual(len(P._rushers(dfn, BLITZES["all_out"])), 7, pers)
            extra = P._rushers(dfn, BLITZES["db"])[len(dfn.dl):]
            self.assertTrue(extra and all(p in dfn.cb + dfn.s for p in extra), pers)
            self.assertEqual(PB.blitzers(BLITZES["green_dog"], dfn), [])


if __name__ == "__main__":
    unittest.main()
