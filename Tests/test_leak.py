"""Le back bloque puis sort : ce qu'il fait au rusher du bord, ce qu'il rapporte contre un green dog, et quand l'IA l'appelle."""
import random
import statistics as st
import unittest
from types import SimpleNamespace

from FootballEngine import ai as AI, plays2d as P, resolve as R, roster
from FootballEngine.playbook import BLITZES, COVERAGES, DEF_PERSONNEL, OFF_PERSONNEL, PASS_CONCEPTS


class LeakTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.off_team, cls.def_team = roster.load_team("Patriots"), roster.load_team("Ravens")

    def snaps(self, n, play, blitz="green_dog", cover="cover_1", leak=""):
        out, mark, seen = [], P.World.mark, []

        def spy(w, kind, **k):
            seen.append(kind)
            return mark(w, kind, **k)
        P.World.mark = spy
        try:
            for i in range(n):
                seen.clear()
                off = R.build_off_unit(self.off_team.fresh(), OFF_PERSONNEL["11"], "pass")
                dfn = R.build_def_unit(self.def_team.fresh(), DEF_PERSONNEL["nickel"])
                r = P.pass_2d(off, dfn, PASS_CONCEPTS[play], COVERAGES[cover], BLITZES[blitz], None, (None, None), 70, 70, random.Random(i), 60,
                              formation="shotgun", record=False, motion_key=str(i), leak=leak)
                out.append((set(seen), r))
        finally:
            P.World.mark = mark
        return out

    def test_he_hits_the_edge_rusher_then_goes(self):
        out = self.snaps(40, "curl", "none", "cover_3", "RB")
        both = sum({"chip", "slips_out"} <= s for s, _ in out)
        self.assertGreater(both, 20)
        self.assertFalse(any("chip" in s for s, _ in self.snaps(20, "curl", "none", "cover_3")))

    def test_the_tight_end_slows_the_edge_and_still_gets_out_early(self):
        plain, bump = self.snaps(300, "dig", "none", "cover_3"), self.snaps(300, "dig", "none", "cover_3", "TE")
        self.assertGreater(sum("chip" in s for s, _ in bump), 200)
        pressed = lambda out: sum("pressure" in r.flags for _, r in out)      # noqa: E731
        self.assertLessEqual(pressed(bump), pressed(plain) + 6)

    def test_he_punishes_a_green_dog(self):
        hits = [r.yards for s, r in self.snaps(150, "dig", leak="RB") if {"green_dog", "slips_out"} <= s and r.target is not None and r.target.position == "RB"]
        self.assertGreater(len(hits), 50)
        self.assertGreater(st.mean(hits), 6.5)

    def test_the_ai_calls_it_more_after_a_green_dog_and_never_on_a_screen(self):
        def share(play, man, dogs, pc=85, pers="11", who="RB", blitz=0.2):
            oc = AI.OffenseAI.__new__(AI.OffenseAI)
            oc.oc, oc.rng = SimpleNamespace(play_calling=pc), random.Random(1)
            return sum(who in (oc._leak(PASS_CONCEPTS[play], pers, None, man, blitz, dogs) or "").split() for _ in range(1500)) / 1500
        self.assertGreater(share("dig", 0.5, 2), share("dig", 0.5, 0) + 0.15)
        self.assertGreater(share("dig", 0.7, 0), share("dig", 0.3, 0))
        self.assertGreater(share("dig", 0.5, 2), share("dig", 0.5, 2, pc=50) + 0.15)          # il faut un coordinateur qui l'a vu
        self.assertGreater(share("dig", 0.3, 0, who="TE"), share("dig", 0.3, 0, who="TE", blitz=0.6) + 0.03)          # contre un blitz, il garde son tight end comme sortie
        self.assertEqual(share("dig", 0.7, 3, pers="10", who="TE"), 0.0)
        for play in ("screen", "bubble_screen", "pa_post", "sprint_out", "swing"):
            self.assertEqual(share(play, 0.7, 3), 0.0, play)
        self.assertEqual(share("dig", 0.7, 3, pers="21"), 0.0)


if __name__ == "__main__":
    unittest.main()
