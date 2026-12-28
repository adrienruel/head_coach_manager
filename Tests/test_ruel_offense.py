"""Ruel Offense : hybride Erhardt-Perkins / Shanahan, petit livre, avantage pris à l'alignement (tight end isolé au large ou dans le slot)."""
import os
import random
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from Coaches import coach_model  # noqa: E402
from FootballEngine import ai, geometry as G, motions as M, playbook as PB, plays2d as P2, resolve as R, roster, schemes as SCH, system_playbooks as SP  # noqa: E402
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
        self.assertGreater(share(cs, lambda c: c.formation in SPLIT + ("h_wide",)), 0.35)
        self.assertGreater(share(cs, lambda c: PB.OFF_PERSONNEL[c.personnel].te >= 1), 0.9)

    def test_only_playbooks_that_list_them_use_the_split_formations(self):
        for name in ("West Coast", "Air Raid / Spread", "Power Run", "Wide Zone (Shanahan)"):
            self.assertEqual(share(calls(name, n=1500), lambda c: c.formation in SPLIT), 0.0, name)


class Feature(unittest.TestCase):
    def test_the_hip_iso_is_called_and_the_motion_does_not_give_it_away(self):
        coach = roster.Coach(scheme=NAME, play_calling=70)
        for k, v in coach_model.OFFENSE_SCHEMES[NAME].items():
            setattr(coach, k, v)
        off = ai.OffenseAI(coach, roster.Coach(), random.Random(3))
        off.motion_rng = random.Random(4)
        rng, cs = random.Random(5), []
        for _ in range(4000):
            s = ai.State(rng.choice([1, 1, 2, 3]), rng.choice([1, 3, 5, 8, 10]), rng.randint(10, 85), 2, 800, 0)
            cs.append(off.call(s, ai.Tendencies(), "X", roster.Coach(), {}))
        hip = [c for c in cs if c.formation == "h_wide" and c.motion == "hip"]
        iso = [c for c in hip if c.play == "iso_left"]
        self.assertGreater(len(iso), 0.02 * len(cs))
        self.assertLess(len(iso), 0.6 * len(hip))                          # le reste du temps, la même motion amène un autre jeu
        goal = [off.call(ai.State(1, 2, 98, 2, 800, 0), ai.Tendencies(), "X", roster.Coach(), {}) for _ in range(500)]
        self.assertFalse([c for c in goal if c.play == "iso_left" and c.personnel == "12"])      # pas la place pour la motion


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


class HipIso(unittest.TestCase):
    """Jeu phare : personnel 12, Y en bout de ligne, H au large côté fort, les deux receveurs de l'autre côté ; H revient en Hip puis prend le linebacker du trou."""

    @classmethod
    def setUpClass(cls):
        cls.a, cls.b = roster.load_team("Patriots").fresh(), roster.load_team("Chiefs").fresh()

    def jobs(self, defense, side):
        off, dfn = R.build_off_unit(self.a, PB.OFF_PERSONNEL["12"], "run"), R.build_def_unit(self.b, PB.DEF_PERSONNEL[defense])
        for p in off.tes + off.rbs:                                        # la motion est sue : il est à sa place au snap
            p.mastery = {"motion:hip": 95.0, M.TIMING_SKILL: 95.0}
        seen, fits = {}, P2._assign_fits

        def spy(w, *args):
            seen.update({o.label: o.info["target"].label for o in w.off if o.info.get("target") is not None and o.group in ("OL", "TE")})
            return fits(w, *args)
        with mock.patch.object(P2, "_assign_fits", spy):
            P2.run_2d(off, dfn, PB.RUN_PLAYS["iso_" + side], PB.COVERAGES["cover_3"], (None, None), 70, 70, random.Random(3), formation="h_wide",
                      blitz=PB.BLITZES["none"], los=30, motion="hip", motion_key="1|1", strength=side)
        return seen

    def test_alignment(self):
        off = R.build_off_unit(self.a, PB.OFF_PERSONNEL["12"], "run")
        for strength, sign in (("left", 1), ("right", -1)):
            at = {s.label: sign * (s.y - G.MID) for s in G.offense_alignment(off, "h_wide", 30.0, G.MID, strength=strength)}
            self.assertTrue(4.0 < at["Y"] < 8.0 and at["Y2"] > 12.0, at)
            self.assertTrue(at["X"] < 0 and at["Z"] < 0, at)

    def test_someone_lines_up_over_the_split_tight_end(self):
        off = R.build_off_unit(self.a, PB.OFF_PERSONNEL["12"], "run")
        for defense in ("4-3", "3-4", "nickel"):
            dfn = R.build_def_unit(self.b, PB.DEF_PERSONNEL[defense])
            for coverage in ("cover_1", "cover_2", "cover_3", "cover_4"):
                for strength in ("left", "right"):
                    o = G.offense_alignment(off, "h_wide", 30.0, G.MID, strength=strength)
                    d, _ = G.defense_alignment(dfn, coverage, list(dfn.dl), o, 30.0, G.MID)
                    h = next(s for s in o if s.label == "Y2")
                    self.assertTrue([s for s in d if abs(s.y - h.y) <= 1.5 and s.x <= 37.0], (defense, coverage, strength))

    def test_the_tackle_has_the_end_and_h_the_linebacker(self):
        for side, tackle, end in (("right", "RT", "LE"), ("left", "LT", "RE")):
            jobs = self.jobs("4-3", side)
            self.assertEqual(jobs[tackle], end)
            self.assertTrue(jobs["Y2"].endswith("LB"), jobs)
            guard = jobs["RG" if side == "right" else "LG"]
            self.assertTrue(guard.startswith("DT"))
            self.assertEqual(jobs["C"], guard)                             # prise à deux, puis l'un des deux monte au MLB
            self.assertNotIn(jobs["Y"], ("LE", "RE"))                      # le TE est libéré
            self.assertEqual(len(set(jobs.values())), len(jobs) - 1, jobs)      # personne d'autre en double

    def test_the_nose_is_for_the_center(self):
        self.assertEqual(self.jobs("3-4", "right")["C"], "NT")


if __name__ == "__main__":
    unittest.main()
