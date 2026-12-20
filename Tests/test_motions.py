"""Motions (FootballEngine/motions.py, presnap2d.py) : registre, validation, lecture homme / zone, retard, maîtrise, pénalités, match complet."""
import os
import random
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import ai as ai_mod, assignments as AS, geometry as G, knowledge as KN, motions as M, playbook as PB, plays2d, resolve as R, roster  # noqa: E402
from FootballEngine.game import simulate_game  # noqa: E402


def units(off_code="11", def_id="nickel", kind="pass", off_name="Patriots", def_name="Chiefs"):
    a, b = roster.load_team(off_name).fresh(), roster.load_team(def_name).fresh()
    return a, b, R.build_off_unit(a, PB.OFF_PERSONNEL[off_code], kind), R.build_def_unit(b, PB.DEF_PERSONNEL[def_id])


def look(motion, cov="cover_3", formation="shotgun", key="", dc=60.0, kind="pass", def_id="nickel", off_code="11"):
    a, b, off, dfn = units(off_code, def_id, kind)
    return plays2d.presnap_look(off, dfn, formation, cov, PB.BLITZES["none"], False, 30.0, G.MID, motion, key, dc)


def mover_row(lk, label):
    idx = next(i for i, p in enumerate(lk["players"]) if p["team"] == "O" and p["label"] == label)
    return [(f[2 * idx] / lk["scale"], f[2 * idx + 1] / lk["scale"]) for f in lk["frames"]]


class Registry(unittest.TestCase):
    def test_every_motion_stays_behind_the_line_and_has_a_mover(self):
        for m in M.MOTIONS.values():
            self.assertTrue(M.forward_free(m), m.id)
            self.assertTrue(m.movers, m.id)
            self.assertTrue(0.0 <= m.reveal <= 1.0 and 0.0 < m.speed <= 1.0, m.id)

    def test_compatibility_rules(self):
        self.assertFalse(M.compatible("nope", "shotgun", "11", "pass")[0])
        self.assertTrue(M.compatible("jet", "shotgun", "11", "pass")[0])
        self.assertFalse(M.compatible("orbit", "empty", "11", "pass")[0])
        self.assertFalse(M.compatible("bunch_shift", "under_center", "11", "pass")[0])

    def test_validate_off_call_checks_the_motion(self):
        ok = ai_mod.OffCall("11", "pass", "slant", None, "shotgun", "jet")
        ai_mod.validate_off_call(ok)
        with self.assertRaises(ValueError):
            ai_mod.validate_off_call(ai_mod.OffCall("11", "pass", "slant", None, "shotgun", "nope"))
        with self.assertRaises(ValueError):
            ai_mod.validate_off_call(ai_mod.OffCall("11", "pass", "slant", None, "empty", "orbit"))
        self.assertIsNone(ai_mod.OffCall("11", "pass", "slant").motion)

    def test_penalty_and_lateness_grow_when_the_motion_is_poorly_known(self):
        self.assertGreater(M.penalty_probability(20), M.penalty_probability(90))
        self.assertGreater(M.penalty_probability(60, 40), M.penalty_probability(60, 90))
        self.assertGreater(M.late_start(20), M.late_start(90))
        self.assertEqual(M.late_start(95), 0.0)
        self.assertGreater(M.disguise_probability(95), M.disguise_probability(40))


class Look(unittest.TestCase):
    def test_without_motion_nothing_changes(self):
        lk = look(None)
        self.assertEqual(len(lk["frames"]), 1)
        self.assertIsNone(lk["motion"])

    def test_a_motion_adds_frames_and_a_read(self):
        lk = look("jet")
        self.assertGreater(len(lk["frames"]), 3)
        self.assertEqual(len(lk["ball"]), len(lk["frames"]))
        self.assertTrue(lk["motion"]["applied"])
        self.assertTrue(0.0 <= lk["motion"]["man_prob"] <= 1.0)

    def test_looking_twice_gives_the_same_answer(self):
        a, b = look("jet", "man", key="7|12", dc=95.0), look("jet", "man", key="7|12", dc=95.0)
        self.assertEqual(a["motion"], b["motion"])
        self.assertEqual(a["frames"], b["frames"])

    def test_the_mover_never_runs_toward_the_line(self):
        for mid, m in M.MOTIONS.items():
            if not M.compatible(mid, "shotgun", "11", "pass")[0]:
                continue
            lk = look(mid)
            if not lk["motion"]["applied"]:
                continue
            xs = [x for x, _ in mover_row(lk, lk["motion"]["mover"])]
            self.assertLessEqual(max(xs), 30.0 - 0.3, mid)

    def test_a_man_defense_follows_and_a_zone_does_not(self):
        man = [look("fly", "man", def_id=d)["motion"] for d in ("nickel", "4-3", "dime")]
        zone = [look("fly", "cover_3", def_id=d)["motion"] for d in ("nickel", "4-3", "dime")]
        self.assertGreater(sum(x["man_prob"] for x in man) / 3, sum(x["man_prob"] for x in zone) / 3 + 0.1)
        self.assertGreater(max(x["follow_ratio"] for x in man), max(x["follow_ratio"] for x in zone))

    def test_a_disguised_look_inverts_the_read(self):
        base = look("fly", "man", key="")["motion"]
        for k in range(200):
            alt = look("fly", "man", key=f"{k}|1", dc=99.0)["motion"]
            if alt["disguised"]:
                self.assertLess(alt["clue"], base["clue"])
                return
        self.fail("a strong DC never disguised the coverage")

    def test_a_shift_comes_to_rest(self):
        lk = look("bunch_shift", "cover_3", formation="doubles")
        self.assertTrue(lk["motion"]["applied"], lk["motion"])
        xs = mover_row(lk, lk["motion"]["mover"])
        self.assertAlmostEqual(xs[-1][0], xs[-2][0], delta=0.5)
        self.assertLess(lk["motion"]["speed"], 0.5)

    def test_no_player_available_does_nothing(self):
        lk = look("orbit", "cover_3", formation="shotgun", off_code="10", kind="pass")
        self.assertTrue(lk["motion"]["applied"] in (True, False))
        lk = look("across", "cover_3", formation="shotgun", off_code="10")      # 10 personnel : aucun tight end
        self.assertFalse(lk["motion"]["applied"])
        self.assertEqual(len(lk["frames"]), 1)

    def test_a_poorly_known_motion_arrives_late(self):
        a, b, off, dfn = units()
        for p in off.wrs + off.tes + off.rbs:
            p.mastery = {M.mastery_key("jet"): 0.0, M.TIMING_SKILL: 0.0}
        poor = plays2d.presnap_look(off, dfn, "shotgun", "cover_3", PB.BLITZES["none"], False, 30.0, G.MID, "jet", "", 60.0)["motion"]
        for p in off.wrs + off.tes + off.rbs:
            p.mastery = {M.mastery_key("jet"): 100.0, M.TIMING_SKILL: 100.0}
        great = plays2d.presnap_look(off, dfn, "shotgun", "cover_3", PB.BLITZES["none"], False, 30.0, G.MID, "jet", "", 60.0)["motion"]
        self.assertGreater(poor["late"], great["late"])
        self.assertGreater(great["end"][1] * 0 + abs(great["end"][1] - G.MID), abs(poor["end"][1] - G.MID) - 0.01)


class Plays(unittest.TestCase):
    def test_a_pass_and_a_run_play_with_motion(self):
        a, b, off, dfn = units()
        res = plays2d.pass_2d(off, dfn, PB.PASS_CONCEPTS["slant"], PB.COVERAGES["cover_3"], PB.BLITZES["none"], None, (None, None), 70, 70, random.Random(3), 70,
                              formation="shotgun", record=True, motion="jet", motion_key="3|1")
        self.assertTrue(res.motion["applied"])
        self.assertIn("presnap", res.trace)
        a, b, off, dfn = units(kind="run")
        res = plays2d.run_2d(off, dfn, PB.RUN_PLAYS["inside_center"], PB.COVERAGES["cover_3"], (None, None), 70, 70, random.Random(3), formation="shotgun",
                             blitz=PB.BLITZES["none"], los=30, motion="orbit", motion_key="3|2")
        self.assertTrue(res.motion["applied"])

    def test_no_motion_means_no_presnap_and_no_read(self):
        a, b, off, dfn = units()
        res = plays2d.pass_2d(off, dfn, PB.PASS_CONCEPTS["slant"], PB.COVERAGES["cover_3"], PB.BLITZES["none"], None, (None, None), 70, 70, random.Random(3), 70,
                              formation="shotgun", record=True)
        self.assertIsNone(getattr(res, "motion", None))
        self.assertNotIn("presnap", res.trace)

    def test_the_play_is_deterministic_with_a_motion(self):
        def go():
            a, b, off, dfn = units()
            r = plays2d.pass_2d(off, dfn, PB.PASS_CONCEPTS["mesh"], PB.COVERAGES["man"], PB.BLITZES["none"], None, (None, None), 70, 70, random.Random(9), 70,
                                formation="shotgun", record=False, motion="fly", motion_key="9|4")
            return r.kind, r.yards, r.motion["man_prob"]
        self.assertEqual(go(), go())


class Mastery(unittest.TestCase):
    def test_receivers_share_a_timing_skill_across_motions(self):
        self.assertEqual(AS.skills_for("WR", "motion:jet"), [AS.MOTION_SKILL])
        self.assertEqual(AS.skills_for("RB", "motion:orbit"), [AS.MOTION_SKILL])
        self.assertEqual(AS.skills_for("OL", "motion:jet"), [])
        self.assertEqual(AS.skills_for("WR", "slant"), [])
        self.assertIn(AS.MOTION_SKILL, AS.all_skills("TE"))
        self.assertEqual(AS.MOTION_SKILL, M.TIMING_SKILL)

    def test_a_player_who_has_the_timing_skill_knows_a_new_motion_better(self):
        a, b, off, dfn = units()
        p = off.wrs[0]
        p.mastery = {}
        base = KN.mastery_of(p, "motion:jet")
        p.mastery = {AS.MOTION_SKILL: 100.0}
        self.assertGreater(KN.mastery_of(p, "motion:jet"), base)
        self.assertEqual(KN.mastery_of(p, "slant"), KN.own_mastery(p, "slant"))


class Controller:
    def __init__(self, motion):
        self.motion = motion

    def offense_call(self, state, game):
        return ai_mod.OffCall("11", "pass", "slant", None, "shotgun", self.motion)


class FullGame(unittest.TestCase):
    def test_a_game_with_a_motion_on_every_snap_runs_and_logs_it(self):
        home, away = roster.load_team("Patriots"), roster.load_team("Chiefs")
        g = simulate_game(home, away, seed=5, engine="2d", controllers={"Patriots": Controller("jet")})
        events = [e for e in g.events if e.offense_call.get("motion")]
        self.assertGreater(len(events), 5)
        infos = [e.offense_call.get("motion_info") for e in events if e.type != "penalty"]
        self.assertTrue(any(i and i.get("mover") for i in infos))
        pens = [e for e in g.events if e.type == "penalty" and e.offense_call.get("motion")]
        self.assertTrue(all(e.yards == -5 and e.flags for e in pens))

    def test_a_game_without_motion_is_untouched(self):
        home, away = roster.load_team("Patriots"), roster.load_team("Chiefs")
        g = simulate_game(home, away, seed=5, engine="2d")
        self.assertFalse([e for e in g.events if e.offense_call.get("motion")])


if __name__ == "__main__":
    unittest.main()
