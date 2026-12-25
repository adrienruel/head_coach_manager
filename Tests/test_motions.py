"""Motions (FootballEngine/motions.py, presnap2d.py) : registre, validation, lecture homme / zone, retard, maîtrise, pénalités, match complet."""
import os
import random
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import ai as ai_mod, assignments as AS, audibles as AU, geometry as G, knowledge as KN, motions as M, playbook as PB, plays2d, presnap2d as PRE, resolve as R, roster  # noqa: E402
from FootballEngine.game import simulate_game  # noqa: E402


def units(off_code="11", def_id="nickel", kind="pass", off_name="Patriots", def_name="Chiefs"):
    a, b = roster.load_team(off_name).fresh(), roster.load_team(def_name).fresh()
    return a, b, R.build_off_unit(a, PB.OFF_PERSONNEL[off_code], kind), R.build_def_unit(b, PB.DEF_PERSONNEL[def_id])


class KeepMastery:
    """Les joueurs des équipes chargées sont partagés d'un test à l'autre : on rend leur maîtrise telle qu'elle était."""
    def __init__(self, players):
        self.players = list(players)

    def __enter__(self):
        self.saved = [(p, getattr(p, "mastery", None)) for p in self.players]
        return self

    def __exit__(self, *exc):
        for p, m in self.saved:
            p.mastery = m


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
        with KeepMastery(off.wrs + off.tes + off.rbs):
            for p in off.wrs + off.tes + off.rbs:
                p.mastery = {M.mastery_key("jet"): 0.0, M.TIMING_SKILL: 0.0}
            poor = plays2d.presnap_look(off, dfn, "shotgun", "cover_3", PB.BLITZES["none"], False, 30.0, G.MID, "jet", "", 60.0)["motion"]
            for p in off.wrs + off.tes + off.rbs:
                p.mastery = {M.mastery_key("jet"): 100.0, M.TIMING_SKILL: 100.0}
            great = plays2d.presnap_look(off, dfn, "shotgun", "cover_3", PB.BLITZES["none"], False, 30.0, G.MID, "jet", "", 60.0)["motion"]
        self.assertGreater(poor["late"], great["late"])
        self.assertGreaterEqual(abs(great["end"][1] - G.MID), abs(poor["end"][1] - G.MID) - 0.01)


class Plays(unittest.TestCase):
    def test_a_pass_and_a_run_play_with_motion(self):
        a, b, off, dfn = units()
        res = plays2d.pass_2d(off, dfn, PB.PASS_CONCEPTS["slant"], PB.COVERAGES["cover_3"], PB.BLITZES["none"], None, (None, None), 70, 70, random.Random(3), 70,
                              formation="shotgun", record=True, motion="jet", motion_key="3|1")
        self.assertTrue(res.motion["applied"])
        self.assertIn("presnap", res.trace)
        a, b, off, dfn = units(kind="run")
        res = plays2d.run_2d(off, dfn, PB.RUN_PLAYS["inside_center"], PB.COVERAGES["cover_3"], (None, None), 70, 70, random.Random(3), formation="shotgun",
                             blitz=PB.BLITZES["none"], los=30, motion="jet", motion_key="3|2")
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
        self.assertNotIn(AS.MOTION_SKILL, AS.skills_for("WR", "slant"))
        self.assertIn(AS.MOTION_SKILL, AS.all_skills("TE"))
        self.assertEqual(AS.MOTION_SKILL, M.TIMING_SKILL)

    def test_a_player_who_has_the_timing_skill_knows_a_new_motion_better(self):
        a, b, off, dfn = units()
        p = off.wrs[0]
        with KeepMastery([p]):
            p.mastery = {}
            base = KN.mastery_of(p, "motion:jet")
            p.mastery = {AS.MOTION_SKILL: 100.0}
            self.assertGreater(KN.mastery_of(p, "motion:jet"), base)
            slant = KN.mastery_of(p, "slant")
            p.mastery = {}
            self.assertEqual(KN.mastery_of(p, "slant"), slant)          # le timing des motions ne change rien à un jeu


class Effect(unittest.TestCase):
    def test_points_need_timing_and_stay_capped(self):
        self.assertGreater(M.points("jet", "man", "run", 0.0), 0.0)
        self.assertEqual(M.points("jet", "man", "run", M.LATE_MAX), 0.0)
        self.assertGreater(M.points("jet", "man", "run", 0.0), M.points("jet", "man", "run", 0.6))
        for mid in M.MOTIONS:
            for fam in ("man", "zone"):
                for kind in ("run", "pass"):
                    self.assertLessEqual(abs(M.points(mid, fam, kind, 0.0, True)), M.MOTION_CAP)

    def test_a_clear_true_read_helps_a_bluffed_read_hurts(self):
        self.assertGreater(M.read_effect(0.9, "man"), 0.0)
        self.assertGreater(M.read_effect(0.1, "cover_3"), 0.0)
        self.assertLess(M.read_effect(0.9, "cover_3"), 0.0)
        self.assertGreater(M.read_effect(0.9, "man", 95.0), M.read_effect(0.9, "man", 50.0))
        self.assertLess(abs(M.read_effect(0.9, "cover_3")), abs(M.read_effect(0.9, "man")))

    def test_the_abstract_engine_reads_coverage_like_the_2d_one(self):
        man = M.abstract_info("fly", "man", 90.0, 60.0, "")
        zone = M.abstract_info("fly", "zone", 90.0, 60.0, "")
        self.assertGreater(man["man_prob"], 0.5)
        self.assertLess(zone["man_prob"], 0.5)
        self.assertGreater(M.abstract_info("fly", "man", 20.0, 60.0, "")["late"], man["late"])

    def test_the_ai_never_calls_a_motion_without_its_own_stream(self):
        from FootballEngine.roster import Coach
        a, b, off, dfn = units()
        ai = ai_mod.OffenseAI(a.oc, a.hc, random.Random(1))
        st = ai_mod.State(1, 10, 40, 1, 800, 0)
        self.assertIsNone(ai._motion("pass", "11", "shotgun", st, ai_mod.Tendencies(), "Chiefs", b.dc))
        saved = a.oc.scheme
        a.oc.scheme = "Wide Zone (Shanahan)"                       # le coordinateur est partagé d'un test à l'autre : on le remet à la fin
        try:
            ai = ai_mod.OffenseAI(a.oc, a.hc, random.Random(1))
            ai.motion_rng = random.Random(2)
            seen = {ai._motion("pass", "11", "shotgun", st, ai_mod.Tendencies(), "Chiefs", b.dc) for _ in range(200)}
            goal = ai_mod.State(1, 2, 98, 1, 800, 0)
            at_goal = {ai._motion("pass", "11", "shotgun", goal, ai_mod.Tendencies(), "Chiefs", b.dc) for _ in range(50)}
        finally:
            a.oc.scheme = saved
        self.assertIn(None, seen)
        self.assertTrue(seen - {None})
        self.assertTrue(all(m is None or M.compatible(m, "shotgun", "11", "pass")[0] for m in seen))
        self.assertEqual(at_goal, {None})


class Learning(unittest.TestCase):
    def test_a_week_of_practice_teaches_the_schemes_motions_to_receivers(self):
        import pandas as pd
        from Game import playbook_learning as PL
        players = pd.concat([PL.offense_players(), PL.defense_players()], ignore_index=True)
        book = PL.Book(players)
        wr = players[(players["position"] == "WR") & players["team"].notna()].iloc[0]
        team, pid = wr["team"], wr["player_id"]
        oc = roster.coach_table()[team]["OC"]
        saved = oc.scheme
        try:
            if not M.SCHEME_USE.get(oc.scheme):                       # le schéma de cette équipe n'a pas de vocabulaire de motion : on en donne un
                oc.scheme = "Wide Zone (Shanahan)"
            mid = next(iter(M.SCHEME_USE[oc.scheme]["weights"]))
            before = book.get(pid, M.mastery_key(mid))
            PL._train_motions({}, book)
        finally:
            oc.scheme = saved
        self.assertGreater(book.get(pid, M.mastery_key(mid)), before)
        self.assertGreater(book.get(pid, AS.MOTION_SKILL), PL.Book(players).get(pid, AS.MOTION_SKILL))
        ol = players[(players["position"] == "OL") & (players["team"] == team)].iloc[0]["player_id"]
        self.assertEqual(book.get(ol, M.mastery_key(mid)), PL.Book(players).get(ol, M.mastery_key(mid)))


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
        pens = [e for e in g.events if e.type == "penalty" and e.offense_call.get("motion") and "wiped" not in e.matchups]
        self.assertTrue(all(e.yards == -5 and e.flags for e in pens))

    def test_without_any_scheme_vocabulary_no_motion_is_ever_called(self):
        saved = dict(M.SCHEME_USE)
        M.SCHEME_USE.clear()
        try:
            home, away = roster.load_team("Patriots"), roster.load_team("Chiefs")
            games = [simulate_game(home, away, seed=s, engine="2d") for s in (1, 2)]
            again = simulate_game(home, away, seed=1, engine="2d")
        finally:
            M.SCHEME_USE.update(saved)
        for g in games:
            self.assertFalse(any((e.offense_call or {}).get("motion") for e in g.events))
        self.assertEqual(games[0].score, again.score)

    def test_coordinators_call_motions_at_their_scheme_rate(self):
        home, away = roster.load_team("Patriots"), roster.load_team("Chiefs")
        g = simulate_game(home, away, seed=4, engine="2d")
        snaps = [e for e in g.events if e.type in ("run", "pass")]
        share = len([e for e in snaps if e.offense_call.get("motion")]) / len(snaps)
        self.assertTrue(0.05 < share < 0.75, share)
        for e in snaps:
            if e.offense_call.get("motion"):
                kind = "run" if e.offense_call["play"] in PB.RUN_PLAYS else "pass"                # un sack ou une course de QB reste un appel de passe
                self.assertTrue(M.compatible(e.offense_call["motion"], e.offense_call.get("formation"), e.offense_call["personnel"], kind)[0])

    def test_the_choice_rate_follows_the_scheme_and_the_coach(self):
        self.assertGreater(M.choice_rate("Wide Zone (Shanahan)", 50, 50), M.choice_rate("Power Run", 50, 50))
        self.assertGreater(M.choice_rate("West Coast", 90, 90), M.choice_rate("West Coast", 10, 10))
        self.assertEqual(M.choice_rate("Unknown", 50, 50), 0.0)

    def test_a_motion_whose_player_is_missing_is_dropped_before_the_snap(self):
        a, b, off, dfn = units("11", "nickel", "pass")
        slots = G.offense_alignment(off, "shotgun", 30.0, G.MID)
        self.assertFalse(PRE.applicable(slots, "across", 30.0, G.MID)[0])             # le seul tight end est sur la ligne
        self.assertTrue(PRE.applicable(slots, "jet", 30.0, G.MID)[0])


if __name__ == "__main__":
    unittest.main()
