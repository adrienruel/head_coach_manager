"""La passe telle qu'on la voit : rôles des safeties, rushers qui courent au lieu de sauter, back qui protège, route signature toujours courue."""
import math
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from FootballEngine import geometry as G, playbook as PB, plays2d, resolve as R, roster      # noqa: E402

TEAMS = ("Ravens", "Chiefs", "Eagles", "Bills", "Lions", "Bears")


def units(seed, pers="11", kind="pass"):
    rng = random.Random(seed)
    h, a = rng.sample(TEAMS, 2)
    return (R.build_off_unit(roster.load_team(h).fresh(), PB.OFF_PERSONNEL[pers], kind), R.build_def_unit(roster.load_team(a).fresh(), PB.DEF_PERSONNEL["nickel"]))


def throw(seed, concept="curl", coverage="cover_3", ball_y=G.MID, pers="11", blitz="none"):
    off, dfn = units(seed, pers)
    return plays2d.pass_2d(off, dfn, PB.PASS_CONCEPTS[concept], PB.COVERAGES[coverage], PB.BLITZES[blitz], None, (None, None), 70, 70, random.Random(seed), 70, ball_y=ball_y)


class Coverage(unittest.TestCase):
    def test_in_cover_3_the_deep_safety_stays_deep_from_every_hash(self):
        for ball_y in (G.MID, G.MID + 3.1, G.MID - 3.1):
            for seed in range(12):
                off, dfn = units(seed)
                slots = G.offense_alignment(off, "shotgun", 30.0, ball_y, flip=seed % 2 == 0)
                spots, jobs = G.defense_alignment(dfn, "cover_3", dfn.dl, slots, 30.0, ball_y)
                s = sorted((x for x in spots if x.group == "S"), key=lambda x: -x.x)
                self.assertTrue(jobs[id(s[0].player)].deep)
                self.assertFalse(jobs[id(s[1].player)].deep)


class Rush(unittest.TestCase):
    def test_a_rusher_runs_around_his_man(self):
        jumps = n = 0
        for seed in range(60):
            t = throw(seed).trace
            for j, p in enumerate(t["players"]):
                if p["group"] != "DL":
                    continue
                n += 1
                jumps += any(math.hypot(b[2 * j] - a[2 * j], b[2 * j + 1] - a[2 * j + 1]) / t["scale"] / t["dt"] > 13 for a, b in zip(t["frames"], t["frames"][1:]))
        self.assertLess(jumps / n, 0.05)

    def test_the_back_takes_a_rusher_who_beat_his_man(self):
        backs = 0
        for seed in range(150):
            t = throw(seed, "curl", "cover_4").trace
            backs += any(t["players"][d[0]]["group"] == "RB" for d in t["duels"])
        self.assertGreater(backs, 6)


class Signature(unittest.TestCase):
    def test_the_route_that_names_the_play_is_always_run(self):
        for play, route in G.SIGNATURE.items():
            for pers in ("11", "12", "21", "10"):
                off, _ = units(1, pers)
                for flip in (False, True):
                    slots = G.offense_alignment(off, "shotgun", 30.0, G.MID, flip=flip)
                    routes = G.concept_routes(play, slots)
                    self.assertIn(route, [routes.get(s.label) for s in slots if s.group in ("WR", "TE")], (play, pers, flip))


if __name__ == "__main__":
    unittest.main()
