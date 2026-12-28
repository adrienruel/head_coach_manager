"""Ruel Offense : hybride Erhardt-Perkins / Shanahan, petit livre, avantage pris à l'alignement (tight end isolé au large ou dans le slot)."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import geometry as G, playbook as PB, resolve as R, roster, schemes as SCH, system_playbooks as SP  # noqa: E402
from Tests.test_playbook_formations import calls, share  # noqa: E402

NAME = "Ruel Offense"
SPLIT = ("te_iso", "flex")


class Book(unittest.TestCase):
    def test_the_smallest_playbook(self):
        off = SP.summary(SCH.OFFENSE_SCHEMES, SCH.DEFENSE_SCHEMES)["offense"]
        self.assertEqual(min(off, key=lambda n: off[n]["total"]), NAME)
        self.assertGreater(off[NAME]["formations"], off["Air Raid / Spread"]["formations"])            # peu de jeux, mais plusieurs alignements

    def test_outside_zone_and_the_bootleg_are_the_base(self):
        w = lambda p, k: SCH.play_weight(SCH.OFFENSE_SCHEMES[NAME], k, p)      # noqa: E731
        self.assertGreater(w("stretch_left", "runs"), w("power_left", "runs"))
        self.assertGreater(w("pa_boot", "concepts"), w("pa_post", "concepts"))

    def test_the_tight_end_is_split_on_many_calls(self):
        cs = calls(NAME, n=2500)
        self.assertGreater(share(cs, lambda c: c.formation in SPLIT), 0.35)
        self.assertGreater(share(cs, lambda c: PB.OFF_PERSONNEL[c.personnel].te >= 1), 0.9)

    def test_only_playbooks_that_list_them_use_the_split_formations(self):
        for name in ("West Coast", "Air Raid / Spread", "Power Run", "Wide Zone (Shanahan)"):
            self.assertEqual(share(calls(name, n=1500), lambda c: c.formation in SPLIT), 0.0, name)


class Mismatch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.a, cls.b = roster.load_team("Patriots").fresh(), roster.load_team("Chiefs").fresh()

    def look(self, formation, personnel, strength=None):
        off = R.build_off_unit(self.a, PB.OFF_PERSONNEL[personnel], "pass")
        slots = G.offense_alignment(off, formation, 30.0, G.MID, strength=strength)
        return off, slots, next(s for s in slots if s.label == "Y")

    def test_the_tight_end_is_alone_outside(self):
        for personnel in ("11", "12", "21", "22"):
            for strength in ("left", "right"):
                _, slots, te = self.look("te_iso", personnel, strength)
                side = 1 if te.y > G.MID else -1
                self.assertGreater(abs(te.y - G.MID), 12.0)
                same = [s for s in slots if s.group in ("WR", "TE") and s is not te and (s.y - G.MID) * side > 0]
                self.assertEqual(same, [], (personnel, strength))
                self.assertEqual(G.alignment_problems(slots, 30.0), [])

    def test_a_safety_or_a_linebacker_has_to_follow_him_in_man(self):
        for formation in SPLIT:
            for defense in ("4-3", "3-4", "nickel"):
                _, slots, te = self.look(formation, "12")
                dfn = R.build_def_unit(self.b, PB.DEF_PERSONNEL[defense])
                placed, jobs = G.defense_alignment(dfn, "cover_1", list(dfn.dl), slots, 30.0, G.MID)
                who = [s.group for s in placed if jobs.get(id(s.player)) and jobs[id(s.player)].kind == "man" and jobs[id(s.player)].target is te.player]
                self.assertTrue(who and who[0] in ("S", "LB"), (formation, defense, who))


if __name__ == "__main__":
    unittest.main()
