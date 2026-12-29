"""Nouveau moteur de match (FootballEngine) : événements, tags, IA de défense, résolution, cohérence statistique."""
import copy
import json
import os
import random
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import ai, balance, playbook, resolve, roster  # noqa: E402
from FootballEngine.game import Game, simulate_game  # noqa: E402
from Tests import synthetic_league  # noqa: E402


def team(name):
    return roster.load_team(name)


class Tags(unittest.TestCase):
    def test_offense_tag_bonus_when_defense_plays_the_target_coverage(self):
        cov = playbook.COVERAGES
        self.assertGreater(playbook.offense_tag_points("man_beater", cov["cover_1"]), 0)
        self.assertLess(playbook.offense_tag_points("man_beater", cov["cover_3"]), 0)
        self.assertGreater(playbook.offense_tag_points("zone_beater", cov["cover_4"]), 0)
        self.assertGreater(playbook.offense_tag_points("cover_3_beater", cov["cover_3"]), 0)
        self.assertEqual(playbook.offense_tag_points(None, cov["cover_3"]), 0)

    def test_defense_second_tag_is_riskier_and_more_rewarding(self):
        p = playbook.defense_tag_points
        one_right = p(("run", None), "run", "inside")
        two_right = p(("run", "inside"), "run", "inside")
        two_wrong_detail = p(("run", "outside"), "run", "inside")
        wrong_family = p(("pass", None), "run", "inside")
        self.assertGreater(two_right, one_right)
        self.assertLess(two_wrong_detail, one_right)                 # un mauvais 2e tag fait perdre ce que le bon 1er tag gagnait
        self.assertLess(two_wrong_detail, 0)
        self.assertLess(wrong_family, 0)
        self.assertLess(p(("pass", "deep"), "run", "inside"), wrong_family)
        self.assertEqual(p((None, None), "run", "inside"), 0)

    def test_new_pass_concept_can_be_registered(self):
        playbook.register_pass_concept(playbook.PassConcept("test_concept", "Test", "short", (("WR", 0),), {"man": 5}))
        self.assertIn("test_concept", playbook.PASS_CONCEPTS)
        del playbook.PASS_CONCEPTS["test_concept"]


class DefenseDoesNotKnowThePlay(unittest.TestCase):
    def test_signature_has_no_access_to_the_offense_call(self):
        import inspect
        params = set(inspect.signature(ai.DefenseAI.call).parameters)
        self.assertFalse({"play", "call", "off_call", "kind"} & params)

    def test_pass_estimate_follows_personnel_and_situation(self):
        rng = random.Random(1)
        d = ai.DefenseAI(roster.Coach(gameplanning=99), roster.Coach(), rng)
        tend = ai.Tendencies()
        s = ai.State(3, 9, 40, 2, 600, 0)
        est = lambda pers, st=s: sum(d.estimate_pass(st, pers, tend, "X", roster.Coach()) for _ in range(300)) / 300
        self.assertGreater(est("10"), est("22") + 0.2)
        self.assertGreater(est("11"), est("11", ai.State(2, 1, 40, 2, 600, 0)) + 0.2)

    def test_defense_tendencies_are_learned(self):
        tend = ai.Tendencies()
        for _ in range(30):
            tend.record_off("A", "1-long", "run")
        self.assertLess(tend.pass_rate("A", "1-long")[0], 0.1)


class Resolution(unittest.TestCase):
    def boosted(self, name, positions, delta):
        return balance.boosted(team(name), positions, delta)

    def avg_yards(self, off_team, def_team, kind, n=500):
        rng = random.Random(7)
        total = 0.0
        for _ in range(n):
            off = resolve.build_off_unit(off_team, playbook.OFF_PERSONNEL["11"])
            dfn = resolve.build_def_unit(def_team, playbook.DEF_PERSONNEL["4-3"])
            if kind == "run":
                total += resolve.resolve_run(off, dfn, playbook.RUN_PLAYS["inside_center"], playbook.COVERAGES["cover_3"], (None, None), 70, 70, rng).yards
            else:
                r = resolve.resolve_pass(off, dfn, playbook.PASS_CONCEPTS["intermediate"], playbook.COVERAGES["cover_3"], playbook.BLITZES["none"], None, (None, None), 70, 70, rng, 60)
                total += r.yards
        return total / n

    def test_better_offensive_line_gains_more_on_the_ground(self):
        a, b = team("Patriots"), team("Chiefs")
        self.assertGreater(self.avg_yards(a, b, "run"), self.avg_yards(self.boosted("Patriots", ("OL",), -15), b, "run") + 0.3)    # (baisse : certains attributs sont déjà au plafond)

    def test_better_quarterback_and_receivers_gain_more_in_the_air(self):
        a, b = team("Patriots"), team("Chiefs")
        self.assertGreater(self.avg_yards(a, b, "pass"), self.avg_yards(self.boosted("Patriots", ("QB", "WR", "TE"), -15), b, "pass") + 0.5)

    def test_coverage_choice_changes_results_by_pass_depth(self):
        a, b = team("Patriots"), team("Chiefs")
        rng = random.Random(3)
        off = resolve.build_off_unit(a, playbook.OFF_PERSONNEL["11"])
        dfn = resolve.build_def_unit(b, playbook.DEF_PERSONNEL["nickel"])

        def deep_ypa(cov):
            return sum(resolve.resolve_pass(off, dfn, playbook.PASS_CONCEPTS["deep"], playbook.COVERAGES[cov], playbook.BLITZES["none"], None,
                                            (None, None), 70, 70, rng, 70).yards for _ in range(1500)) / 1500
        self.assertGreater(deep_ypa("man"), deep_ypa("cover_4") + 0.4)           # Cover 4 protège le fond, la man laisse les receveurs libres

    def test_field_goal_probability_decreases_with_distance(self):
        p = [resolve.field_goal_probability(d, None) for d in (25, 40, 50, 60)]
        self.assertEqual(p, sorted(p, reverse=True))


class FullGame(unittest.TestCase):
    def test_game_is_consistent_and_serialisable(self):
        res = simulate_game(team("Patriots"), team("Chiefs"), seed=11)
        self.assertEqual(sum(res.score.values()), sum(e.points for e in res.events))      # tout compris : retours de coup de pied, de fumble et safeties
        json.dumps([e.to_dict() for e in res.events])
        self.assertTrue(all(e.next_situation is not None for e in res.events))
        self.assertGreater(len(res.events), 100)

    def test_same_seed_same_game(self):
        a = simulate_game(team("Patriots"), team("Chiefs"), seed=5)
        b = simulate_game(team("Patriots"), team("Chiefs"), seed=5)
        self.assertEqual((a.score, len(a.events)), (b.score, len(b.events)))

    def test_playoff_game_always_has_a_winner(self):
        for seed in range(12):
            self.assertNotEqual(simulate_game(team("Patriots"), team("Chiefs"), seed=seed, playoff=True).winner, "Tie")

    def test_engine_never_imports_a_renderer(self):
        for module in ("game", "resolve", "ai", "playbook", "roster", "events"):
            text = open(os.path.join(ROOT, "FootballEngine", f"{module}.py"), encoding="utf-8").read()
            self.assertNotIn("render_text", text)

    def test_text_renderer_describes_every_event(self):
        from FootballEngine import render_text
        res = simulate_game(team("Patriots"), team("Chiefs"), seed=2)
        self.assertTrue(all(render_text.describe(e) for e in res.events))
        self.assertIn("FINAL", render_text.transcript(res))

    def test_statistics_in_line_with_nfl(self):
        rep = balance.report(balance.run(120, seed=4, workers=1))
        self.assertTrue(15 <= rep["points"] <= 28, rep["points"])
        self.assertTrue(0.58 <= rep["comp_pct"] <= 0.72, rep["comp_pct"])
        self.assertTrue(3.6 <= rep["ypc"] <= 5.0, rep["ypc"])
        self.assertTrue(0.01 <= rep["int_rate"] <= 0.04, rep["int_rate"])
        self.assertTrue(0.04 <= rep["sack_rate"] <= 0.10, rep["sack_rate"])

    def test_adapter_writes_the_files_the_game_expects(self):
        from FootballEngine import adapter
        old = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "Games", "2030", "GameLogs"))
            try:
                os.chdir(tmp)
                roster.clear_cache()
                for folder in ("Rosters", "Players", "Coaches"):
                    os.symlink(os.path.join(ROOT, folder), os.path.join(tmp, folder), target_is_directory=True) if hasattr(os, "symlink") else None
                out = adapter.simulate_match("Patriots", "Chiefs", "2030", "1")
            except OSError:
                self.skipTest("unavailable symbolic links")
            finally:
                os.chdir(old)
                roster.clear_cache()
            self.assertEqual(out["Home"] + out["Away"] > 0, True)
            self.assertTrue(os.path.exists(os.path.join(tmp, "Games", "2030", "GameLogs", "1_events.json")))


class ZoneTagsAndProtection(unittest.TestCase):
    def test_specific_zone_tag_pays_more_when_exact_and_little_for_another_zone(self):
        c = playbook.COVERAGES
        exact = playbook.offense_tag_points("cover_2_beater", c["cover_2"])
        other_zone = playbook.offense_tag_points("cover_2_beater", c["cover_3"])
        man = playbook.offense_tag_points("cover_2_beater", c["cover_1"])
        self.assertGreater(exact, playbook.offense_tag_points("zone_beater", c["cover_2"]))
        self.assertTrue(exact > other_zone > man)
        self.assertLess(man, 0)

    def test_blitz_beater_reduces_pressure_especially_against_the_blitz(self):
        a, b = synthetic_league.team("Offense"), synthetic_league.team("Defense")          # équipes construites à la main : indépendant des données
        off = resolve.build_off_unit(a, playbook.OFF_PERSONNEL["11"])
        dfn = resolve.build_def_unit(b, playbook.DEF_PERSONNEL["4-3"])

        def pressure_rate(tag, blitz):
            rng = random.Random(9)
            n = 6000
            hit = sum(resolve.resolve_pass(off, dfn, playbook.PASS_CONCEPTS["intermediate"], playbook.COVERAGES["cover_1"],      # chance exacte, sans le bruit du tirage
                                           playbook.BLITZES[blitz], tag, (None, None), 70, 70, rng, 60).matchups["p_pressure"] for _ in range(n))
            return hit / n
        self.assertLess(pressure_rate("blitz_beater", "lb"), pressure_rate(None, "lb") - 0.05)
        self.assertLess(pressure_rate("blitz_beater", "none"), pressure_rate(None, "none"))
        gain_vs_blitz = pressure_rate(None, "all_out") - pressure_rate("blitz_beater", "all_out")
        gain_no_blitz = pressure_rate(None, "none") - pressure_rate("blitz_beater", "none")
        self.assertGreater(gain_vs_blitz, gain_no_blitz)

    def test_invalid_calls_are_rejected(self):
        with self.assertRaises(ValueError):
            ai.validate_off_call(ai.OffCall("11", "run", "slant"))
        with self.assertRaises(ValueError):
            ai.validate_off_call(ai.OffCall("11", "pass", "slant", "cover_9_beater"))
        with self.assertRaises(ValueError):
            ai.validate_def_call(ai.DefCall("nickel", "cover_3", "none", (None, "deep")))
        ai.validate_off_call(ai.OffCall("11", "pass", "slant", "cover_3_beater"))
        ai.validate_def_call(ai.DefCall("nickel", "cover_3", "lb", ("pass", "deep")))


class Controllers(unittest.TestCase):
    def test_a_controller_drives_the_calls_and_none_falls_back_to_ai(self):
        seen = {"off": 0, "def": 0, "fourth": 0}

        class Always:
            def offense_call(self, s, game):
                seen["off"] += 1
                return ai.OffCall("12", "run", "inside_center")

            def defense_call(self, s, off_personnel, game):
                seen["def"] += 1
                return ai.DefCall("4-3", "cover_3", "none", ("run", "inside"))

            def fourth_down(self, s, options, game):
                seen["fourth"] += 1
                return None
        res = Game(team("Patriots"), team("Chiefs"), seed=3, controllers={"Patriots": Always()}).play()
        mine = [e for e in res.events if e.situation.offense == "Patriots" and e.type in ("run", "pass")]
        self.assertTrue(mine and all(e.offense_call["play"] == "inside_center" and e.offense_call["personnel"] == "12" for e in mine))
        theirs = [e for e in res.events if e.situation.defense == "Patriots" and e.type in ("run", "pass", "sack")
                  and "defense" not in (e.offense_call.get("audible_info") or {})]           # un audible du coordinateur peut changer l'appel
        self.assertTrue(all(e.defense_call["coverage"] == "cover_3" and e.defense_call["tags"] == ["run", "inside"] for e in theirs))
        self.assertGreater(seen["fourth"], 0)
        self.assertTrue(any(e.offense_call.get("play") != "inside_center" for e in res.events if e.situation.offense == "Chiefs" and e.type in ("run", "pass")))

    def test_console_controller_accepts_scripted_answers(self):
        import builtins
        import contextlib
        import io
        from FootballEngine.play import ConsoleController
        answers = iter(["?"] * 5000)
        old = builtins.input
        builtins.input = lambda prompt="": next(answers)
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                res = Game(team("Patriots"), team("Chiefs"), seed=1, controllers={"Patriots": ConsoleController("Patriots")}).play()
        finally:
            builtins.input = old
        self.assertGreater(len(res.events), 100)


class Timeouts(unittest.TestCase):
    def test_timeouts_are_limited_and_only_used_late_in_halves(self):
        for seed in range(25):
            res = simulate_game(team("Patriots"), team("Chiefs"), seed=seed)
            used = {}
            for e in res.events:
                if e.type == "timeout":
                    used.setdefault((e.result, 1 if e.situation.quarter <= 2 else 2 if e.situation.quarter <= 4 else 3), 0)
                    used[(e.result, 1 if e.situation.quarter <= 2 else 2 if e.situation.quarter <= 4 else 3)] += 1
                    self.assertIn(e.situation.quarter, (2, 4, 5))
            self.assertTrue(all(n <= (3 if half < 3 else 2) for (_, half), n in used.items()), used)

    def test_timeout_gives_back_the_clock(self):
        res = simulate_game(team("Patriots"), team("Chiefs"), seed=4)
        events = res.events
        checked = 0
        for i, e in enumerate(events):
            if e.type == "timeout" and i > 0 and events[i - 1].next_situation:
                prev = events[i - 1]
                self.assertGreaterEqual(e.situation.clock, prev.next_situation.clock)
                checked += 1
        self.assertGreater(checked, 0)

    def test_no_timeout_in_the_first_quarter_and_never_with_none_left(self):
        for _ in range(50):
            self.assertFalse(ai.timeout_choice(1, 100, -7, False, 50, 3, 35, 50, random.Random(0)))
            self.assertFalse(ai.timeout_choice(4, 100, -7, False, 50, 0, 35, 50, random.Random(0)))

    def test_trailing_team_late_in_the_game_uses_its_timeouts(self):
        calls = sum(ai.timeout_choice(4, 90, -3, False, 50, 3, 38, 50, random.Random(i)) for i in range(200))
        self.assertGreater(calls, 150)
        leading = sum(ai.timeout_choice(4, 90, 7, False, 50, 3, 38, 50, random.Random(i)) for i in range(200))
        self.assertEqual(leading, 0)

    def test_timeouts_are_kept_for_the_end(self):
        for i in range(100):
            for on_offense in (False, True):
                self.assertFalse(ai.timeout_choice(4, 300, -3, on_offense, 50, 3, 38, 90, random.Random(i)))      # à 5 minutes : personne
            self.assertFalse(ai.timeout_choice(4, 150, -3, True, 50, 3, 38, 90, random.Random(i)))                # l'attaque les garde jusqu'à 2 minutes

    def test_trailing_offense_stops_the_clock_in_the_two_minute_drill(self):
        used = sum(ai.timeout_choice(4, 80, -4, True, 50, 3, 18, 60, random.Random(i)) for i in range(200))
        self.assertGreater(used, 140)
        self.assertFalse(any(ai.timeout_choice(4, 80, -4, True, 50, 3, 8, 60, random.Random(i)) for i in range(50)))          # horloge déjà arrêtée : rien à gagner
        self.assertFalse(any(ai.timeout_choice(4, 80, 4, False, 50, 3, 18, 60, random.Random(i)) for i in range(50)))

    def test_field_goal_in_hand_lets_the_clock_run(self):
        s = ai.State(quarter=4, clock=100, down=1, distance=10, yard_line=72, diff=-2)
        self.assertLess(ai.situation_pass_prob(s), 0.1)                      # il court
        self.assertEqual(ai.clock_mode(4, 100, -2, 50, 70), "milk")          # à portée : on écoule
        self.assertEqual(ai.clock_mode(4, 100, -2, 50, 50), "hurry")         # trop loin : il faut avancer
        self.assertEqual(ai.clock_mode(4, 100, -4, 50, 70), "hurry")         # il faut un touchdown

    def test_controller_can_call_a_timeout(self):
        class Always:
            def timeout(self, s, game):
                return True
        res = simulate_game(team("Patriots"), team("Chiefs"), seed=2) if False else Game(team("Patriots"), team("Chiefs"), seed=2, controllers={"Patriots": Always()}).play()
        mine = [e for e in res.events if e.type == "timeout" and e.result == "Patriots"]
        self.assertTrue(mine and len(mine) <= 8)


class ScoutingReport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from FootballEngine import scouting
        cls.scouting = scouting
        cls.games = []
        for i, opp in enumerate(["Chiefs", "Bills", "Jets", "Dolphins", "Ravens", "Browns"]):
            res = simulate_game(team("Patriots"), team(opp), seed=20 + i)
            cls.games.append({"week": i + 1, "opponent": opp, "events": [e.to_dict() for e in res.events],
                              "points_for": res.score["Patriots"], "points_against": res.score[opp]})
        cls.report = scouting.build_report("Patriots", cls.games)

    def test_report_summarises_offense_and_defense(self):
        r = self.report
        self.assertEqual(r["games"], 6)
        self.assertAlmostEqual(r["offense"]["pass_pct"] + r["offense"]["run_pct"], 100.0, delta=0.2)
        self.assertAlmostEqual(sum(c["share"] for c in r["defense"]["coverages"]), 100.0, delta=0.5)
        self.assertTrue(r["offense"]["by_situation"] and r["offense"]["personnel"] and r["keys"])
        self.assertEqual(r["record"]["wins"] + r["record"]["losses"] + sum(g["points_for"] == g["points_against"] for g in self.games), 6)

    def test_report_matches_the_events(self):
        mine = [e for g in self.games for e in g["events"] if e["situation"]["offense"] == "Patriots" and e["type"] in ("run", "pass", "sack")]
        self.assertEqual(self.report["offense"]["plays"], len(mine))

    def test_old_engine_logs_give_an_offense_only_report(self):
        light = [{**g, "events": [{**e, "defense_call": {}} for e in g["events"]]} for g in self.games]
        r = self.scouting.build_report("Patriots", light)
        self.assertEqual(r["detail"], "basic")
        self.assertIsNone(r["defense"])
        self.assertIsNotNone(r["offense"])

    def test_empty_report(self):
        self.assertIsNone(self.scouting.build_report("Patriots", [])["offense"])


if __name__ == "__main__":
    unittest.main()


class QuarterbackCurve(unittest.TestCase):
    def test_curve_is_neutral_on_average_flat_above_steep_below(self):
        from FootballEngine import knowledge as KN
        for attr, pivot in KN.QB_PIVOTS.items():
            self.assertEqual(KN.qb_curve(attr, pivot), pivot)
            self.assertAlmostEqual(KN.qb_curve(attr, pivot + 3.0), pivot + 3.0)              # un QB moyen n'est pas touché
            self.assertLess(KN.qb_curve(attr, pivot + 12.0), pivot + 12.0)                    # un grand QB gagne moins qu'en ligne droite
            self.assertGreater(KN.qb_curve(attr, pivot + 12.0), pivot + 4.0)                  # ... mais gagne toujours
            self.assertLess(KN.qb_curve(attr, pivot - 20.0), pivot - 20.0)                    # un QB faible perd plus qu'en ligne droite
        self.assertEqual(KN.qb_curve("speed", 70.0), 70.0)                                    # seuls awareness, accuracy et arm_talent sont courbés
