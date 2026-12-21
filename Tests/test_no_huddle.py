"""No huddle (FootballEngine/nohuddle.py) : paquet, maîtrise, activation de la 2-minute / 5-minute offense, personnel figé, scouting des situations spéciales."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import ai as ai_mod, nohuddle as NH, roster, season_tendencies as ST  # noqa: E402
from FootballEngine.game import Game  # noqa: E402


class Package(unittest.TestCase):
    def setUp(self):
        self.t = roster.load_team("Patriots").fresh()
        self.saved = (self.t.oc.play_calling, self.t.oc.scheme)

    def tearDown(self):
        self.t.oc.play_calling, self.t.oc.scheme = self.saved

    def test_better_play_caller_has_a_bigger_package(self):
        self.assertLess(NH.package_size(40), NH.package_size(95))
        self.assertLessEqual(NH.package_size(100, "Air Raid"), NH.MAX_SIZE)

    def test_package_has_the_basic_passes_runs_and_named_concepts(self):
        pk = NH.default_package(self.t)
        self.assertTrue(set(NH.BASIC) <= set(pk))
        self.assertTrue(any(p in NH.RUN_PLAYS for p in pk))
        self.assertTrue(any(p in NH.PASS_CONCEPTS and p not in NH.BASIC for p in pk))
        self.assertEqual(len(pk), len(set(pk)))

    def test_forced_package_replaces_the_default(self):
        self.t.nh_package = ["slant", "inside_left"]
        try:
            self.assertEqual(NH.default_package(self.t), ["slant", "inside_left"])
        finally:
            del self.t.nh_package

    def test_a_play_outside_the_package_is_played_worse(self):
        inside = NH.blended_mastery(70.0, 70.0, True)
        outside = NH.blended_mastery(70.0, 70.0, False)
        self.assertGreater(inside, outside + 10)

    def test_no_huddle_mastery_is_capped_by_the_normal_one(self):
        self.assertLessEqual(NH.blended_mastery(40.0, 99.0, True), 0.4 * 40 + 0.6 * (40 + NH.CAP_ON_PLAY) + 1e-9)


class Activation(unittest.TestCase):
    def test_trailing_by_ten_starts_the_two_minute_offense_at_five_minutes(self):
        self.assertEqual(ai_mod.hurry_window(10), 300)
        self.assertEqual(ai_mod.clock_mode(4, 300, -10), "hurry")
        self.assertIsNone(ai_mod.clock_mode(4, 330, -10))

    def test_bigger_deficit_goes_earlier_and_a_small_one_later(self):
        self.assertGreater(ai_mod.hurry_window(17), ai_mod.hurry_window(10))
        self.assertLess(ai_mod.hurry_window(3), ai_mod.hurry_window(10))

    def test_aggressive_head_coach_goes_earlier(self):
        self.assertGreater(ai_mod.hurry_window(10, 90), ai_mod.hurry_window(10, 20))

    def test_tied_game_does_not_run_the_clock(self):
        self.assertIsNone(ai_mod.clock_mode(4, 200, 0))

    def test_five_minute_offense_is_for_the_leader_only(self):
        self.assertEqual(ai_mod.clock_mode(4, 280, 4), "milk")
        self.assertNotEqual(ai_mod.clock_mode(4, 280, -4), "milk")

    def test_two_minute_offense_always_without_huddle_and_five_minute_never(self):
        self.assertTrue(NH.wants("k", 50, "", "hurry", 4))
        self.assertFalse(NH.wants("k", 99, "Air Raid", "milk", 4))

    def test_fast_offenses_go_without_huddle_more_often(self):
        n = lambda tempo: sum(NH.wants(f"k{i}", tempo, "", None, 2) for i in range(3000))
        self.assertEqual(n(40), 0)
        self.assertGreater(n(95), n(60))


class Scouting(unittest.TestCase):
    def test_special_situations_are_recorded_apart(self):
        t = ai_mod.Tendencies()
        for _ in range(8):
            t.record_special("A", "two_minute", "pass", "slant", "11")
        t.record_special("A", "five_minute", "run", "inside_left", "21")
        share, n, pred = t.special_view("A", "two_minute")
        self.assertEqual((share, n), (1.0, 8))
        self.assertGreater(pred, 0.9)
        self.assertEqual(t.special_view("A", "five_minute")[1], 1)

    def test_varied_calls_are_not_predictable(self):
        t = ai_mod.Tendencies()
        for p in ("slant", "mesh", "stick", "smash", "hitch", "curl", "dig", "post"):
            t.record_special("A", "two_minute", "pass", p, "11")
        self.assertEqual(t.special_view("A", "two_minute")[2], 0.0)

    def test_defense_leans_on_what_the_offense_showed_in_that_situation(self):
        dc = roster.load_team("Chiefs").fresh().dc
        ai = ai_mod.DefenseAI(dc, dc, __import__("random").Random(1))
        s = ai_mod.State(2, 6, 50, 4, 150, -8)
        oc = roster.load_team("Patriots").fresh().oc
        blank = ai_mod.Tendencies()
        seen = ai_mod.Tendencies()
        for _ in range(30):
            seen.record_special("P", "two_minute", "run", "inside_left", "21")
        mean = lambda tend: sum(ai.estimate_pass(s, "11", tend, "P", oc) for _ in range(300)) / 300
        self.assertLess(mean(seen), mean(blank) - 0.08)

    def test_season_file_keeps_two_and_five_minute_counts(self):
        ev = [{"type": "pass", "situation": {"offense": "A", "defense": "B", "down": 1, "distance": 10}, "offense_call": {"play": "slant", "personnel": "11", "clock_mode": "hurry"}},
              {"type": "run", "situation": {"offense": "A", "defense": "B", "down": 1, "distance": 10}, "offense_call": {"play": "inside_left", "personnel": "21", "clock_mode": "milk"}}]
        out = ST.from_events(ev)
        self.assertEqual(out["A"]["special"]["two_minute"]["pass"], 1)
        self.assertEqual(out["A"]["special"]["five_minute"]["play:inside_left"], 1)

    def test_seeding_from_the_season_history(self):
        t = ai_mod.Tendencies()
        t.seed_special("A", {"two_minute": {"pass": 20, "play:slant": 12}}, 1.0)
        self.assertEqual(t.special_view("A", "two_minute")[:2], (1.0, 20))


class InGame(unittest.TestCase):
    def game(self, seed):
        g = Game(roster.load_team("Patriots").fresh(), roster.load_team("Chiefs").fresh(), seed, keep_traces=False)
        g.play()
        return g

    def test_games_have_no_huddle_snaps_flagged_and_faster(self):
        secs = {True: [], False: []}
        for seed in range(1, 6):
            for e in self.game(seed).events:
                if e.type in ("run", "pass"):
                    secs[bool((e.offense_call or {}).get("no_huddle"))].append(e.seconds)
        self.assertTrue(secs[True])
        self.assertLess(sum(secs[True]) / len(secs[True]), sum(secs[False]) / len(secs[False]) - 5)

    def test_personnel_is_frozen_between_two_no_huddle_snaps_of_a_drive(self):
        frozen = total = 0
        for seed in range(1, 6):
            g = self.game(seed)
            prev = None
            for i, e in enumerate(g.events):
                o = e.offense_call or {}
                if e.type in ("run", "pass") and o.get("no_huddle") and prev is not None and prev[0] == e.situation.offense and prev[2] == i - 1:
                    total += 1
                    frozen += o["personnel"] == prev[1]
                prev = (e.situation.offense, o.get("personnel"), i) if e.type in ("run", "pass") else None
        self.assertGreater(total, 5)
        self.assertGreater(frozen / total, 0.8)

    def test_no_defensive_audible_without_a_huddle(self):
        for seed in range(1, 6):
            for e in self.game(seed).events:
                o = e.offense_call or {}
                if o.get("no_huddle"):
                    self.assertNotIn("defense", o.get("audible_info", {}))

    def test_the_mode_is_logged_and_scouted_in_game(self):
        g = self.game(2)
        modes = [e.offense_call["clock_mode"] for e in g.events if e.offense_call and e.offense_call.get("clock_mode")]
        self.assertTrue(modes)
        seen = sum(sum(v for k, v in g.tend["Chiefs"].special["Patriots"][s].items() if k in ("pass", "run")) for s in ("two_minute", "five_minute"))
        self.assertGreater(seen, 0)


if __name__ == "__main__":
    unittest.main()


class UserChoice(unittest.TestCase):
    class Ctrl:
        def __init__(self, nh):
            self.nh = nh

        def offense_call(self, s, game):
            return ai_mod.OffCall("11", "pass", "slant", None, "shotgun", None, self.nh)

    def play(self, nh, seed=3):
        g = Game(roster.load_team("Patriots").fresh(), roster.load_team("Chiefs").fresh(), seed, controllers={"Patriots": self.Ctrl(nh)}, keep_traces=False)
        g.play()
        return [e for e in g.events if e.type in ("run", "pass", "sack") and e.situation.offense == "Patriots"]

    def test_checked_box_plays_every_snap_without_huddle_except_in_five_minute_offense(self):
        evs = self.play(True)
        self.assertTrue(evs)
        for e in evs:
            o = e.offense_call
            self.assertEqual(bool(o.get("no_huddle")), o.get("clock_mode") != "milk")

    def test_unchecked_box_never_goes_without_huddle(self):
        self.assertFalse(any((e.offense_call or {}).get("no_huddle") for e in self.play(False)))

    def test_live_screen_validates_the_choice(self):
        from Game.live_match import LiveMatch
        ok = LiveMatch._validate("offense", {"call": {"personnel": "11", "kind": "pass", "play": "slant", "formation": "shotgun", "motion": "", "no_huddle": True}})
        self.assertIs(ok["no_huddle"], True)
        self.assertIsNone(LiveMatch._validate("offense", {"call": {"personnel": "11", "kind": "pass", "play": "slant", "no_huddle": "x"}})["no_huddle"])


class ScoutingReport(unittest.TestCase):
    @staticmethod
    def ev(play, mode, typ="pass", yards=5, nh=True):
        return {"type": typ, "yards": yards, "situation": {"offense": "A", "defense": "B", "down": 1, "distance": 10},
                "offense_call": {"play": play, "personnel": "11", "clock_mode": mode, "no_huddle": nh}}

    def test_special_report_lists_two_and_five_minute_offense_apart(self):
        from FootballEngine import scouting
        events = [self.ev("slant", "hurry")] * 9 + [self.ev("mesh", "hurry")] + [self.ev("inside_left", "milk", "run", 3, False)] * 4 + [self.ev("slant", None)]
        sp = scouting.special_report("A", [{"events": events}])
        self.assertEqual(sp["two_minute"]["plays"], 10)
        self.assertEqual(sp["two_minute"]["pass_pct"], 100.0)
        self.assertTrue(sp["two_minute"]["predictable"])
        self.assertEqual(sp["two_minute"]["no_huddle_pct"], 100.0)
        self.assertEqual(sp["five_minute"]["plays"], 4)
        self.assertEqual(sp["five_minute"]["run_pct"], 100.0)
        self.assertFalse(sp["five_minute"]["predictable"])       # moins de 8 snaps : rien à lire

    def test_varied_offense_is_not_flagged(self):
        from FootballEngine import scouting
        events = [self.ev(p, "hurry") for p in ("slant", "mesh", "stick", "smash", "hitch", "curl", "dig", "post", "flat", "wheel")]
        self.assertFalse(scouting.special_report("A", [{"events": events}])["two_minute"]["predictable"])

    def test_full_report_carries_the_special_section_and_a_key_point(self):
        from FootballEngine import scouting
        games = []
        for seed in range(1, 5):
            g = Game(roster.load_team("Patriots").fresh(), roster.load_team("Chiefs").fresh(), seed, keep_traces=False)
            g.play()
            games.append({"week": seed, "opponent": "Chiefs", "events": [e.to_dict() for e in g.events], "points_for": g.score["Patriots"], "points_against": g.score["Chiefs"]})
        rep = scouting.build_report("Patriots", games)
        self.assertIn("two_minute", rep["special"])
        self.assertGreater(rep["special"]["two_minute"]["plays"] + rep["special"]["five_minute"]["plays"], 0)
        self.assertIsNone(scouting.build_report("Patriots", [])["special"])


class TrainingSlot(unittest.TestCase):
    def test_default_share_leaves_time_factor_at_one_and_more_no_huddle_takes_time_from_the_rest(self):
        from Game import training
        base = training.time_factor({"team": "Patriots"}, "Patriots")
        self.assertAlmostEqual(base, 1.0)
        self.assertLess(training.time_factor({"team": "Patriots", "nh_practice": 20}, "Patriots"), 1.0)
        self.assertGreater(training.time_factor({"team": "Patriots", "nh_practice": 0}, "Patriots"), 1.0)

    def test_share_setting_is_validated_and_ai_teams_keep_the_default(self):
        from Game import training
        self.assertEqual(training.nh_share({"team": "Patriots", "nh_practice": 20}), 20)
        self.assertEqual(training.nh_share({"team": "Patriots", "nh_practice": 20}, "Chiefs"), training.DEFAULT_NH)
        with self.assertRaises(ValueError):
            training.set_nh_share({"team": "Patriots"}, 15)

    def test_view_lists_the_package_with_the_mastery_of_the_starters(self):
        from Game import training
        v = training.nh_view({"team": "Patriots"})
        self.assertTrue(v["package"])
        self.assertTrue(all({"id", "label", "nh", "play"} <= set(x) for x in v["package"]))
        self.assertIsNotNone(v["mastery"])


class SchemeNames(unittest.TestCase):
    def test_every_scheme_key_is_a_real_scheme(self):
        from FootballEngine import schemes
        names = list(schemes.OFFENSE_SCHEMES)
        for key in NH.SCHEME_NH:
            self.assertTrue(any(n.startswith(key) for n in names), key)
