"""Formations et jeux de spécialité (split backs, heavy, trips, bunch, off balanced, empty, doubles, ace, offset I, wing, trey ; courses power, toss,
read option, reverse, dive, trap, iso, stretch, buck, triple option, QB power, jet sweep ; passes stick, smash, drive, y-cross, comeback, double move,
spacing, shallow, bubble screen, levels, mills, wheel, fade...) : géométrie, règles de personnel, choix de l'IA selon le schéma et la philosophie.
    python -m unittest Tests.test_playbook_formations -v
"""
import math
import os
import random
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from Coaches import coach_model  # noqa: E402
from FootballEngine import ai, geometry as G, playbook as PB, plays2d, resolve as R, roster, schemes as SCH  # noqa: E402
from Game import playbook_learning as PL, playbook_view as PV  # noqa: E402
from types import SimpleNamespace  # noqa: E402

NEW_FORMATIONS = ("split_back", "heavy", "trips", "bunch", "off_balanced", "empty", "doubles", "ace", "offset_i", "wing", "trey")
NEW_RUNS = ("power_left", "power_right", "toss_left", "toss_right", "read_option_left", "read_option_right", "reverse",
            "dive", "trap_left", "trap_right", "iso_left", "iso_right", "stretch_left", "stretch_right", "buck_left", "buck_right",
            "triple_option_left", "triple_option_right", "qb_power_left", "qb_power_right", "jet_sweep_left", "jet_sweep_right")
NEW_PASSES = ("stick", "smash", "drive", "y_cross", "comeback", "double_move", "pa_leak", "flea_flicker",
              "spacing", "shallow", "bubble_screen", "swing", "choice", "levels", "dagger", "angle", "mills", "wheel", "fade", "deep_out",
              "pa_cross", "pa_dig")
ABSTRACT_ONLY_RUNS = ("reverse", "jet_sweep_left", "jet_sweep_right")
ABSTRACT_ONLY_PASSES = ("flea_flicker",)


def stub_unit(code):
    p = PB.OFF_PERSONNEL[code]
    mk = lambda n: [SimpleNamespace() for _ in range(n)]  # noqa: E731
    return SimpleNamespace(ol=mk(5), qb=SimpleNamespace(), rbs=mk(p.rb), tes=mk(p.te), wrs=mk(p.wr))


def calls(scheme, n=2500, seed=3, **philosophy):
    coach = roster.Coach(scheme=scheme, play_calling=70, **philosophy)
    for k, v in coach_model.OFFENSE_SCHEMES.get(scheme, {}).items():
        if k not in philosophy:
            setattr(coach, k, v)
    o = ai.OffenseAI(coach, roster.Coach(), random.Random(seed))
    rng = random.Random(seed + 1)
    out = []
    for _ in range(n):
        s = ai.State(rng.choice([1, 1, 2, 3]), rng.choice([1, 3, 5, 8, 10, 12]), rng.randint(10, 85), 2, 800, 0)
        out.append(o.call(s, ai.Tendencies(), "X", roster.Coach(), {}))
    return out


def share(cs, pred):
    return sum(1 for c in cs if pred(c)) / len(cs)


class FormationGeometry(unittest.TestCase):
    def test_every_allowed_formation_puts_eleven_separate_players_on_the_field(self):
        for form in PB.FORMATIONS:
            for code in PB.OFF_PERSONNEL:
                if not any(PB.formation_allowed(form, code, k) for k in ("run", "pass")):
                    continue
                slots = G.offense_alignment(stub_unit(code), form, 30.0, G.MID)
                self.assertEqual(len(slots), 11, (form, code))
                for i, a in enumerate(slots):
                    self.assertTrue(0.0 < a.y < G.FIELD_W, (form, code, a.label))
                    for b in slots[i + 1:]:
                        self.assertGreater(math.hypot(a.x - b.x, a.y - b.y), 0.45, (form, code, a.label, b.label))

    def test_trips_and_bunch_put_three_receivers_on_the_same_side(self):
        for form in ("trips", "bunch"):
            slots = G.offense_alignment(stub_unit("11"), form, 30.0, G.MID)
            left = [s for s in slots if s.group == "WR" and s.y > G.MID]
            self.assertEqual(len(left), 3, form)
        bunch = [s for s in G.offense_alignment(stub_unit("11"), "bunch", 30.0, G.MID) if s.group == "WR"]
        span = max(s.y for s in bunch) - min(s.y for s in bunch)
        trips = [s for s in G.offense_alignment(stub_unit("11"), "trips", 30.0, G.MID) if s.group == "WR"]
        self.assertLess(span, max(s.y for s in trips) - min(s.y for s in trips))       # le bunch est plus serré que trips

    def test_heavy_stacks_the_backs_behind_the_quarterback(self):
        slots = {s.label: s for s in G.offense_alignment(stub_unit("22"), "heavy", 30.0, G.MID)}
        self.assertAlmostEqual(slots["RB"].y, slots["FB"].y, places=1)
        self.assertLess(slots["FB"].x - 30.0, 0.0)
        self.assertGreater(slots["FB"].x, slots["RB"].x)                                 # le fullback est devant le running back


class NewFormationGeometry(unittest.TestCase):
    def slots(self, form, code):
        return {s.label: s for s in G.offense_alignment(stub_unit(code), form, 30.0, G.MID)}

    def test_off_balanced_moves_the_left_tackle_to_the_strong_side(self):
        sl = self.slots("off_balanced", "12")
        self.assertLess(sl["LT"].y, sl["C"].y)                      # le tackle gauche est passé du côté droit du centre
        right = [s for s in sl.values() if s.group == "OL" and s.y < G.MID]
        self.assertEqual(len(right), 3)
        self.assertLess(sl["Y"].y, sl["LT"].y)                       # le TE est au-delà du tackle déplacé
        base = self.slots("under_center", "12")
        self.assertGreater(base["LT"].y, base["C"].y)

    def test_empty_has_no_back_in_the_backfield(self):
        sl = self.slots("empty", "11")
        self.assertLess(sl["QB"].x, 30.0 - 4.0)
        self.assertTrue(all(abs(s.y - G.MID) > 6.0 for s in sl.values() if s.group in ("RB", "WR", "TE")), "tous les receveurs sont écartés")
        self.assertGreaterEqual(sum(1 for s in sl.values() if s.group in ("WR", "RB")), 4)

    def test_doubles_put_two_receivers_on_each_side(self):
        sl = self.slots("doubles", "10")
        left = [s for s in sl.values() if s.group == "WR" and s.y > G.MID]
        right = [s for s in sl.values() if s.group == "WR" and s.y < G.MID]
        self.assertEqual((len(left), len(right)), (2, 2))

    def test_offset_i_and_wing_offset_the_fullback_and_the_tight_end(self):
        oi = self.slots("offset_i", "21")
        self.assertNotAlmostEqual(oi["FB"].y, oi["RB"].y, places=1)
        self.assertGreater(oi["FB"].x, oi["RB"].x)
        wing = self.slots("wing", "21")
        self.assertGreaterEqual(wing["Y"].x, 29.0)                   # le TE reste en ligne (extrémité éligible)
        self.assertLess(wing["FB"].x, wing["Y"].x)                   # l'aile : le fullback est en retrait, à l'extérieur du TE
        self.assertLess(wing["FB"].y, wing["Y"].y)

    def test_trey_puts_the_tight_end_and_two_receivers_on_the_same_side(self):
        sl = self.slots("trey", "11")
        side = [s for s in sl.values() if s.group in ("WR", "TE") and s.y > G.MID]
        self.assertEqual(len(side), 3)

    def test_ace_needs_two_tight_ends_and_a_single_back(self):
        self.assertTrue(PB.formation_allowed("ace", "12", "run"))
        self.assertFalse(PB.formation_allowed("ace", "11", "run"))   # un seul TE
        self.assertFalse(PB.formation_allowed("ace", "22", "run"))   # deux backs
        self.assertFalse(PB.formation_allowed("empty", "21", "pass"))
        self.assertTrue(PB.formation_allowed("empty", "11", "pass"))
        self.assertFalse(PB.formation_allowed("empty", "11", "run"))
        self.assertTrue(PB.formation_allowed("doubles", "10", "pass"))
        self.assertFalse(PB.formation_allowed("doubles", "11", "pass"))
        self.assertFalse(PB.formation_allowed("trips", "20", "pass"))     # pas d'éligible à droite : extrémité de ligne illégale
        self.assertFalse(PB.formation_allowed("trey", "21", "pass"))
        self.assertTrue(PB.formation_allowed("off_balanced", "21", "run"))
        self.assertFalse(PB.formation_allowed("off_balanced", "10", "run"))
        self.assertTrue(PB.formation_allowed("offset_i", "21", "run"))
        self.assertFalse(PB.formation_allowed("offset_i", "11", "run"))
        self.assertTrue(PB.formation_allowed("wing", "21", "run"))
        self.assertFalse(PB.formation_allowed("wing", "20", "run"))   # pas de TE
        self.assertTrue(PB.formation_allowed("trey", "11", "pass"))
        self.assertFalse(PB.formation_allowed("trey", "22", "pass"))  # un seul WR

    def test_empty_exposes_the_quarterback_trips_beat_zone(self):
        self.assertGreater(PB.FORMATIONS["empty"]["pressure"], PB.FORMATIONS["shotgun"]["pressure"] + 1.0)
        zone, man = PB.COVERAGES["cover_3"], PB.COVERAGES["man"]
        self.assertGreater(PB.formation_cover_points("trips", zone), PB.formation_cover_points("trips", man))
        self.assertGreater(PB.FORMATIONS["off_balanced"]["run"]["outside"], PB.FORMATIONS["under_center"]["run"]["outside"])
        self.assertGreater(PB.FORMATIONS["offset_i"]["run"]["inside"], PB.FORMATIONS["shotgun"]["run"]["inside"])


class Legality(unittest.TestCase):
    def test_every_formation_the_game_offers_is_a_legal_alignment(self):
        """7 joueurs sur la ligne, 4 au plus en retrait, homme d'extrémité éligible, pour chaque formation autorisée avec chaque personnel."""
        offered = 0
        for form in PB.FORMATIONS:
            for code in PB.OFF_PERSONNEL:
                for kind in ("run", "pass"):
                    if PB.formation_allowed(form, code, kind):
                        offered += 1
                        slots = G.offense_alignment(stub_unit(code), form, 30.0, G.MID)
                        self.assertEqual(G.alignment_problems(slots, 30.0), [], (form, code))
        self.assertGreater(offered, 60)

    def test_the_audit_catches_an_illegal_alignment(self):
        slots = G.offense_alignment(stub_unit("11"), "shotgun", 30.0, G.MID)
        for s in slots:
            if s.group == "WR":
                s.x = 28.0                                           # tous les receveurs en retrait : trop peu d'hommes sur la ligne
        self.assertTrue(G.alignment_problems(slots, 30.0))


class FormationRules(unittest.TestCase):
    def test_personnel_decides_which_formations_are_possible(self):
        self.assertTrue(PB.formation_allowed("trips", "11", "pass"))
        self.assertFalse(PB.formation_allowed("trips", "22", "pass"))        # 1 seul WR
        self.assertFalse(PB.formation_allowed("trips", "11", "run"))         # trips : passes seulement
        self.assertTrue(PB.formation_allowed("split_back", "21", "run"))
        self.assertFalse(PB.formation_allowed("split_back", "11", "run"))    # un seul RB
        self.assertTrue(PB.formation_allowed("heavy", "22", "run"))
        self.assertFalse(PB.formation_allowed("heavy", "10", "run"))         # pas assez de bloqueurs
        for base in PB.BASE_FORMATIONS:
            self.assertTrue(all(PB.formation_allowed(base, c, k) for c in PB.OFF_PERSONNEL for k in ("run", "pass")))

    def test_a_call_with_an_impossible_formation_is_refused(self):
        ai.validate_off_call(ai.OffCall("11", "pass", "stick", None, "trips"))
        with self.assertRaises(ValueError):
            ai.validate_off_call(ai.OffCall("22", "pass", "stick", None, "trips"))
        with self.assertRaises(ValueError):
            ai.validate_off_call(ai.OffCall("11", "run", "power_left", None, "bunch"))

    def test_formations_change_how_the_coverage_is_beaten(self):
        zone, man = PB.COVERAGES["cover_3"], PB.COVERAGES["man"]
        self.assertGreater(PB.formation_cover_points("trips", zone), PB.formation_cover_points("trips", man))
        self.assertGreater(PB.formation_cover_points("bunch", man), PB.formation_cover_points("bunch", zone))
        self.assertEqual(PB.formation_cover_points("shotgun", man), 0.0)
        self.assertEqual(PB.formation_cover_points(None, man), 0.0)


class NewPlays(unittest.TestCase):
    def test_registries_are_consistent(self):
        for pid in NEW_RUNS:
            self.assertIn(pid, PB.RUN_PLAYS)
        for pid in NEW_PASSES:
            self.assertIn(pid, PB.PASS_CONCEPTS)
            self.assertIn(pid, G.CONCEPT_ROUTES, pid)
        for table in (SCH.PLAY_STYLE, SCH.PLAY_HOME):
            for pid in table:
                self.assertTrue(pid in PB.RUN_PLAYS or pid in PB.PASS_CONCEPTS, pid)
        for pid in SCH.SPECIALTY + SCH.TRICK_PLAYS:
            self.assertTrue(pid in PB.RUN_PLAYS or pid in PB.PASS_CONCEPTS, pid)
        for name, sch in SCH.OFFENSE_SCHEMES.items():
            for pid in list(sch.get("concepts", {})) + list(sch.get("runs", {})) + list(sch.get("signature", [])):
                self.assertTrue(pid in PB.RUN_PLAYS or pid in PB.PASS_CONCEPTS, (name, pid))
            for f in sch.get("formations", {}):
                self.assertIn(f, PB.FORMATIONS, (name, f))
        for route in {r for table in G.CONCEPT_ROUTES.values() for r in table.values()}:
            self.assertIn(route, G.ROUTES, route)

    def test_trick_plays_are_flagged(self):
        self.assertTrue(PB.RUN_PLAYS["reverse"].trick)
        self.assertTrue(PB.PASS_CONCEPTS["flea_flicker"].trick)
        self.assertFalse(PB.RUN_PLAYS["power_left"].trick)

    def test_new_plays_run_in_every_allowed_formation(self):
        a, b = roster.load_team("Patriots").fresh(), roster.load_team("Chiefs").fresh()
        for form in PB.FORMATIONS:
            for code in ("10", "11", "12", "21", "22"):
                for kind, plays in (("run", NEW_RUNS), ("pass", NEW_PASSES)):
                    if not PB.formation_allowed(form, code, kind):
                        continue
                    for pid in plays:
                        off, dfn = R.build_off_unit(a, PB.OFF_PERSONNEL[code], kind), R.build_def_unit(b, PB.DEF_PERSONNEL["nickel"])
                        rng = random.Random(5)
                        if kind == "run":
                            fn = plays2d.run_2d if plays2d.supports("run", pid) else R.resolve_run
                            kw = dict(formation=form, los=30, record=False, blitz=PB.BLITZES["none"]) if fn is plays2d.run_2d else dict(formation=form)
                            res = fn(off, dfn, PB.RUN_PLAYS[pid], PB.COVERAGES["cover_3"], (None, None), 70, 70, rng, **kw)
                            self.assertIsNotNone(res.carrier)
                        else:
                            if plays2d.supports("pass", pid):
                                res = plays2d.pass_2d(off, dfn, PB.PASS_CONCEPTS[pid], PB.COVERAGES["cover_3"], PB.BLITZES["none"], None, (None, None), 70, 70,
                                                      rng, 70, formation=form, record=False)
                            else:
                                res = R.resolve_pass(off, dfn, PB.PASS_CONCEPTS[pid], PB.COVERAGES["cover_3"], PB.BLITZES["none"], None, (None, None), 70, 70,
                                                     rng, 70, formation=form)
                            self.assertIn(res.kind, ("complete", "incomplete", "interception", "sack", "scramble", "throwaway"))
                        self.assertTrue(-15 <= res.yards <= 100, (form, code, pid, res.yards))

    def test_receiver_carriers_and_trick_passes_stay_in_the_abstract_engine(self):
        for pid in ABSTRACT_ONLY_RUNS:
            self.assertFalse(plays2d.supports("run", pid), pid)
        for pid in ABSTRACT_ONLY_PASSES:
            self.assertFalse(plays2d.supports("pass", pid), pid)
        for pid in set(NEW_RUNS) - set(ABSTRACT_ONLY_RUNS):
            self.assertTrue(plays2d.supports("run", pid), pid)
        for pid in set(NEW_PASSES) - set(ABSTRACT_ONLY_PASSES):
            self.assertTrue(plays2d.supports("pass", pid), pid)

    def test_a_play_that_needs_a_fullback_is_badly_executed_without_one(self):
        iso = PB.RUN_PLAYS["iso_left"]
        self.assertEqual(iso.min_rb, 2)
        self.assertEqual(PB.run_bonus(iso, 2), iso.bonus)
        self.assertLess(PB.run_bonus(iso, 1), PB.run_bonus(iso, 2) - 1.0)
        self.assertEqual(PB.run_bonus(PB.RUN_PLAYS["inside_left"], 1), PB.RUN_PLAYS["inside_left"].bonus)

    def test_a_quarterback_keeper_is_driven_by_the_quarterbacks_legs(self):
        a, b = roster.load_team("Patriots").fresh(), roster.load_team("Chiefs").fresh()

        def avg(speed_bonus):
            total = 0
            for seed in range(60):
                off, dfn = R.build_off_unit(a, PB.OFF_PERSONNEL["11"], "run"), R.build_def_unit(b, PB.DEF_PERSONNEL["nickel"])
                for k in ("speed", "agility"):
                    off.qb.a[k] = 60 + speed_bonus
                total += R.resolve_run(off, dfn, PB.RUN_PLAYS["read_option_left"], PB.COVERAGES["cover_3"], (None, None), 70, 70, random.Random(seed)).yards
            return total / 60
        self.assertGreater(avg(30), avg(-30) + 0.5)

    def test_playbook_diagrams_show_the_new_formations(self):
        forms = {PV.diagram(pid)["formation"] for pid in list(PB.RUN_PLAYS) + list(PB.PASS_CONCEPTS)}
        self.assertTrue(set(NEW_FORMATIONS) <= forms, forms)
        self.assertTrue(all(f["label"] and f["note"] for f in PV.formations()))
        reverse = PV.diagram("reverse")
        self.assertTrue(any(r["kind"] == "run" for r in reverse["routes"]))


class PhilosophyDrivesTheCalls(unittest.TestCase):
    def test_a_trick_loving_coach_calls_trick_plays_a_trick_hating_coach_does_not(self):
        trick = lambda c: c.play in SCH.TRICK_PLAYS  # noqa: E731
        fond = share(calls("Option / RPO", trick_plays=100), trick)
        averse = share(calls("Option / RPO", trick_plays=0), trick)
        self.assertGreater(fond, 0.005)
        self.assertLess(averse, fond / 4)

    def test_run_first_coaches_favor_the_power_game_pass_first_coaches_the_quick_game(self):
        power = lambda c: c.play.startswith("power")  # noqa: E731
        quick = lambda c: c.play in ("stick", "smash", "slant", "hitch")  # noqa: E731
        run_first, pass_first = calls("Erhardt-Perkins", run_pass=15), calls("Erhardt-Perkins", run_pass=85, tempo=80)
        self.assertGreater(share(run_first, power), share(pass_first, power) * 1.5)
        self.assertGreater(share(pass_first, quick), share(run_first, quick))

    def test_aggressive_coaches_throw_more_double_moves(self):
        dm = lambda c: c.play == "double_move"  # noqa: E731
        self.assertGreater(share(calls("Air Coryell", aggressiveness=95), dm), share(calls("Air Coryell", aggressiveness=5), dm))

    def test_each_playbook_type_has_its_own_plays_and_formations(self):
        raid, power, option, ep = (calls(s) for s in ("Air Raid / Spread", "Power Run", "Option / RPO", "Erhardt-Perkins"))
        self.assertGreater(share(raid, lambda c: c.formation == "trips"), share(power, lambda c: c.formation == "trips") + 0.03)
        self.assertGreater(share(power, lambda c: c.formation == "heavy"), share(raid, lambda c: c.formation == "heavy") + 0.02)
        self.assertGreater(share(power, lambda c: c.play.startswith("power")), share(raid, lambda c: c.play.startswith("power")) + 0.03)
        self.assertGreater(share(option, lambda c: c.play.startswith("read_option")), share(power, lambda c: c.play.startswith("read_option")) + 0.02)
        self.assertGreater(share(ep, lambda c: c.play == "drive"), share(power, lambda c: c.play == "drive") + 0.02)
        self.assertGreater(share(raid, lambda c: c.formation == "bunch"), share(power, lambda c: c.formation == "bunch"))

    def test_new_formations_follow_the_playbook(self):
        raid, power, wide = calls("Air Raid / Spread", n=4000), calls("Power Run", n=4000), calls("Wide Zone (Shanahan)", n=4000)
        f = lambda name: (lambda c: c.formation == name)  # noqa: E731
        self.assertGreater(share(raid, f("empty")), share(power, f("empty")) + 0.01)
        self.assertGreater(share(raid, f("doubles")), share(power, f("doubles")))
        self.assertGreater(share(power, f("offset_i")), share(raid, f("offset_i")))
        self.assertGreater(share(wide, f("wing")), share(raid, f("wing")))
        self.assertGreater(share(power, f("ace")), share(raid, f("ace")))

    def test_the_ai_only_calls_iso_with_a_fullback_and_never_fakes_from_empty(self):
        for scheme in SCH.OFFENSE_SCHEMES:
            for c in calls(scheme, n=1500):
                if c.play.startswith("iso"):
                    self.assertGreaterEqual(PB.OFF_PERSONNEL[c.personnel].rb, 2, (scheme, c))
                if c.formation == "empty":
                    self.assertEqual(c.kind, "pass")
                    self.assertFalse(PB.PASS_CONCEPTS[c.play].play_action, (scheme, c))

    def test_new_runs_and_passes_belong_to_playbooks_with_the_right_identity(self):
        raid, option, power, wide = (calls(s, n=4000) for s in ("Air Raid / Spread", "Option / RPO", "Power Run", "Wide Zone (Shanahan)"))
        starts = lambda *p: (lambda c: c.play.startswith(p))  # noqa: E731
        self.assertGreater(share(option, starts("triple_option", "qb_power", "jet_sweep")), share(power, starts("triple_option", "qb_power", "jet_sweep")))
        self.assertGreater(share(power, starts("iso", "trap")), share(raid, starts("iso", "trap")) + 0.01)
        self.assertGreater(share(wide, starts("stretch", "buck")), share(power, starts("stretch", "buck")))
        self.assertGreater(share(raid, lambda c: c.play == "bubble_screen"), share(power, lambda c: c.play == "bubble_screen"))

    def test_every_call_the_ai_makes_is_valid(self):
        for scheme in SCH.OFFENSE_SCHEMES:
            for c in calls(scheme, n=400):
                ai.validate_off_call(c)

    def test_philosophy_weight_is_neutral_for_a_neutral_coach_and_monotonic(self):
        neutral = roster.Coach()
        for pid in SCH.PLAY_STYLE:
            self.assertAlmostEqual(SCH.philosophy_weight(neutral, pid), 1.0)
        self.assertGreater(SCH.philosophy_weight(roster.Coach(trick_plays=90), "reverse"), SCH.philosophy_weight(roster.Coach(trick_plays=10), "reverse"))
        self.assertGreater(SCH.philosophy_weight(roster.Coach(run_pass=10), "power_left"), SCH.philosophy_weight(roster.Coach(run_pass=90), "power_left"))

    def test_unlisted_specialty_plays_are_rare_in_a_playbook_that_does_not_list_them(self):
        self.assertLess(SCH.play_weight(SCH.offense_scheme("West Coast"), "runs", "read_option_left"), 1.0)
        self.assertEqual(SCH.play_weight(SCH.offense_scheme("West Coast"), "runs", "inside_center"), 1.0)
        self.assertGreater(SCH.play_weight(SCH.offense_scheme("Option / RPO"), "runs", "read_option_left"), 1.0)


class BaseOffense(unittest.TestCase):
    def test_ai_base_offense_follows_the_scheme(self):
        table = roster.coach_table()
        seen = {}
        for team, coaches in table.items():
            oc = coaches.get("OC")
            if oc is not None:
                seen.setdefault(oc.scheme, team)
        for scheme, team in seen.items():
            base = PL.ai_base_offense(team)
            self.assertEqual(len(base), 10, scheme)
            self.assertEqual(len(set(base)), 10, scheme)
            self.assertTrue(all(p in PB.RUN_PLAYS or p in PB.PASS_CONCEPTS for p in base), scheme)
            self.assertIn("inside_center", base)
        for team, coaches in table.items():
            oc = coaches.get("OC")
            if oc is not None and oc.trick_plays <= 30:
                self.assertFalse(set(PL.ai_base_offense(team)) & set(SCH.TRICK_PLAYS), team)

    def test_new_plays_belong_to_a_training_focus(self):
        focused = {p for plays in PL.FOCUS_PLAYS.values() for p in plays}
        for pid in NEW_RUNS + NEW_PASSES:
            self.assertIn(pid, focused, pid)


if __name__ == "__main__":
    unittest.main()
