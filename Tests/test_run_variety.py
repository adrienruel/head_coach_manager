"""Variété et lectures de la course : même front, mêmes joueurs, des courses différentes ; et ce qui se passe avant le snap est ce qui est joué."""
import os
import random
import statistics
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import geometry as G, playbook as PB, plays2d as P, resolve as R, roster  # noqa: E402


def units(personnel="11", defense="nickel", front="under", kind="run"):
    off = R.build_off_unit(roster.load_team("Patriots").fresh(), PB.OFF_PERSONNEL[personnel], kind)
    dfn = R.build_def_unit(roster.load_team("Chiefs").fresh(), PB.DEF_PERSONNEL[defense])
    dfn.front, dfn.edge = front, "squeeze"
    return off, dfn


def run(play, seed, formation="under_center", off=None, dfn=None, **kw):
    if off is None:
        off, dfn = units()
    return P.run_2d(off, dfn, PB.RUN_PLAYS[play], PB.COVERAGES["cover_3"], (None, None), 70, 70, random.Random(seed), formation=formation, blitz=PB.BLITZES["none"], los=30.0, **kw)


def track(res, label="RB"):
    """Course d'un joueur, en yards depuis le ballon : (profondeur, côté) image par image."""
    t = res.trace
    i = next(k for k, p in enumerate(t["players"]) if p["label"] == label)
    return [(f[2 * i] / t["scale"] - t["los"], f[2 * i + 1] / t["scale"] - t["ball_y"]) for f in t["frames"]]


class Stance(unittest.TestCase):
    def test_the_defense_never_lines_up_twice_on_the_same_spot(self):
        off, dfn = units()
        spots = set()
        for seed in range(12):
            t = run("inside_left", seed, off=off, dfn=dfn).trace
            i = next(k for k, p in enumerate(t["players"]) if p["label"] == "MLB")
            spots.add(tuple(t["frames"][0][2 * i:2 * i + 2]))
        self.assertGreater(len(spots), 8)

    def test_the_look_before_the_snap_is_the_one_that_is_played(self):
        off, dfn = units()
        for key in ("7|1", "7|2", "7|3"):
            look = P.presnap_look(off, dfn, "shotgun", "cover_3", PB.BLITZES["none"], False, 30.0, G.MID, motion_key=key)
            res = run("inside_left", 5, formation="shotgun", off=off, dfn=dfn, motion_key=key)
            self.assertEqual(look["frames"][0], res.trace["frames"][0])

    def test_a_smart_player_lines_up_closer_to_his_spot(self):
        off, dfn = units()
        slots = G.offense_alignment(off, "shotgun", 30.0, G.MID)
        far = {}
        for aware in (55, 95):
            for p in dfn.lb:
                p.a = {**p.a, "awareness": aware}
            drift = []
            for k in range(60):
                book, _ = G.defense_alignment(dfn, "cover_3", dfn.dl, slots, 30.0, G.MID)
                real, _ = G.defense_alignment(dfn, "cover_3", dfn.dl, slots, 30.0, G.MID)
                G.stance(real, 30.0, str(k))
                drift += [abs(a.y - b.y) for a, b in zip(book, real) if a.group == "LB"]
            far[aware] = statistics.mean(drift)
        self.assertGreater(far[55], 1.5 * far[95])


class Reads(unittest.TestCase):
    def test_the_counter_hits_behind_the_kick_out(self):
        """Il prend le ballon déjà tourné vers le trou : il ne rentre plus dans le tas au milieu."""
        crossed = []
        for seed in range(40):
            crossed += [y for x, y in track(run("counter_left", seed)) if x > 0.0][:1]
        self.assertGreater(len(crossed), 30)
        self.assertGreater(statistics.median(crossed), 2.5)

    def test_the_back_of_a_counter_read_goes_wide_away_from_the_pullers(self):
        sides = []
        for seed in range(60):
            r = run("counter_read_left", seed, formation="shotgun")
            if any(m["type"] == "handoff" for m in r.trace["marks"]):
                sides.append(min(y for _, y in track(r)))
        self.assertGreater(len(sides), 10)
        self.assertLess(statistics.median(sides), -3.0)

    def test_an_rpo_give_is_decided_on_the_field(self):
        """Le linebacker lu est parti sur la passe : il est plus loin du ballon quand le back arrive à la ligne que s'il jouait déjà la course."""
        off, dfn = units()
        name = R.read_defender(dfn, "linebacker").id
        gap = {}
        for commit in (True, False):
            v = []
            for seed in range(40):
                r = run("inside_left", seed, formation="shotgun", off=off, dfn=dfn, rpo={"commit": commit, "correct": not commit})
                t = r.trace
                k = min(len(t["frames"]) - 1, round(1.1 / t["dt"]))
                j = next(i for i, p in enumerate(t["players"]) if p["id"] == name)
                v.append(t["frames"][k][2 * j] / t["scale"] - t["los"])
            gap[commit] = statistics.mean(v)
        self.assertGreater(gap[False], gap[True] + 1.0)


class Techniques(unittest.TestCase):
    def test_the_trace_names_the_hinge_and_the_wrong_arm(self):
        """La 3D montre ces gestes : la trace dit qui les fait et de quel côté."""
        off, dfn = units(defense="4-3", front="wide_9")
        dfn.edge = "spill"
        seen = {"hinge": 0, "wrong_arm": 0}
        for seed in range(80):
            for play in ("power_left", "counter_left"):
                t = run(play, seed, off=off, dfn=dfn).trace
                team = {p["id"]: k < 11 for k, p in enumerate(t["players"])}
                for m in t["marks"]:
                    if m["type"] in seen:
                        seen[m["type"]] += 1
                        self.assertEqual(team[m["player"]], m["type"] == "hinge")
                        self.assertIn(m["side"], (-1.0, 1.0))
        self.assertGreater(seen["hinge"], 60)
        self.assertGreater(seen["wrong_arm"], 0)


if __name__ == "__main__":
    unittest.main()
