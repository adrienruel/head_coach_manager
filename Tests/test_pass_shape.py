"""La passe telle qu'on la voit : rôles des safeties, rushers qui courent au lieu de sauter, back qui protège, route signature toujours courue."""
import math
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from FootballEngine import geometry as G, pass_reads as PR, playbook as PB, plays2d, resolve as R, roster      # noqa: E402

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


class Reads(unittest.TestCase):
    def test_every_play_of_the_book_reads_its_own_routes(self):
        for c in PB.PASS_CONCEPTS:
            if c in PR.READS:
                self.assertTrue(set(PR.READS[c]) & set(G.CONCEPT_ROUTES[c].values()), c)
        for c, (a, b) in PR.KEYS.items():
            self.assertIn(a, PR.READS[c]), self.assertIn(b, PR.READS[c])

    def test_the_ball_goes_to_the_routes_that_make_the_play(self):
        for play, good in (("smash", ("corner", "hitch")), ("curl", ("curl", "flat")), ("mesh", ("drag",)), ("stick", ("stick", "flat"))):
            hit = n = 0
            for seed in range(80):
                off, dfn = units(seed)
                slots = G.offense_alignment(off, "shotgun", 30.0, G.MID)
                r = plays2d.pass_2d(off, dfn, PB.PASS_CONCEPTS[play], PB.COVERAGES["cover_3"], PB.BLITZES["none"], None, (None, None), 70, 70, random.Random(seed), 70, record=False)
                if r.target is not None:
                    names = {str(s.player.id): G.concept_routes(play, slots).get(s.label.replace("SR", "SL")) for s in slots}
                    n += 1
                    hit += names.get(str(r.target.id)) in good
            self.assertGreater(hit / n, 0.6, play)

    def test_the_quarterback_waits_for_the_break(self):
        t = {}
        for play in ("hitch", "post"):
            v = [m["t"] for seed in range(50) for m in throw(seed, play).trace["marks"] if m["type"] == "throw"]
            t[play] = sum(v) / len(v)
        self.assertGreater(t["post"], t["hitch"] + 0.3)

    def test_a_missed_key_costs_yards(self):
        """Mêmes joueurs, mêmes tirages : le QB lit toujours juste, puis toujours faux ; on compare les ballons lancés vers la route qu'il a choisie."""
        def avg(ok):
            keep, plays2d.READ_AWARE = (R.read_probability, plays2d.READ_AWARE), 0.0
            R.read_probability = lambda *a, **k: 1.0 if ok else 0.0
            clip, R.clip = R.clip, (lambda x, lo, hi: x if (lo, hi) == (0.2, 0.98) else clip(x, lo, hi))
            try:
                out = []
                for seed in range(900):
                    r = throw(seed, ("curl", "smash", "stick", "slant")[seed % 4], ("cover_1", "cover_2", "cover_3", "cover_4")[seed // 4 % 4])
                    k = next((m for m in r.trace["marks"] if m["type"] == "key"), None)
                    if k and r.target is not None and r.target.id == k["to"]:
                        out.append(r.kind == "complete")          # la part de passes complétées : les yards bougent trop d'un tirage à l'autre
                return sum(out) / len(out)
            finally:
                (R.read_probability, plays2d.READ_AWARE), R.clip = keep, clip
        good, bad = avg(True), avg(False)
        self.assertGreater(good, bad, (good, bad))          # 71 % contre 67 % mesurés

    def test_no_hidden_points_on_a_concept(self):
        self.assertEqual(plays2d.T2.CONCEPT_ADJ, {})
        self.assertEqual(plays2d.T2.READ_EDGE, 0.0)


if __name__ == "__main__":
    unittest.main()
