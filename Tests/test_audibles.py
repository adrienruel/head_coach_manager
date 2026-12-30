"""Audibles (FootballEngine/audibles.py) : responsabilité (OC/DC, HC, GM), lecture, réussite / échec, déterminisme, match complet."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import ai as ai_mod, audibles as AU, roster  # noqa: E402
from FootballEngine.game import Game  # noqa: E402


def dcall(cov="cover_1", blitz="none"):
    return ai_mod.DefCall("nickel", cov, blitz, (None, None), False, 0.5, None)


def ocall(kind="pass", play="slant", personnel="11", form="shotgun"):
    return ai_mod.OffCall(personnel, kind, play, None, form, None)


class Responsibility(unittest.TestCase):
    def setUp(self):
        self.t = roster.load_team("Patriots").fresh()

    def test_default_is_the_coordinator_of_the_side(self):
        by, q = AU.caller_of(self.t, "offense")
        self.assertEqual(by, "coordinator")
        self.assertAlmostEqual(q, 0.6 * self.t.oc.play_calling + 0.4 * self.t.oc.gameplanning)
        self.assertAlmostEqual(AU.caller_of(self.t, "defense")[1], 0.6 * self.t.dc.play_calling + 0.4 * self.t.dc.gameplanning)

    def test_head_coach_can_take_it(self):
        self.t.audible_by = "hc"
        by, q = AU.caller_of(self.t, "offense")
        self.assertEqual(by, "hc")
        self.assertAlmostEqual(q, 0.6 * self.t.hc.play_calling + 0.4 * self.t.hc.gameplanning)

    def test_gm_is_a_weak_caller_by_default(self):
        self.t.audible_by = "gm"
        self.assertEqual(AU.caller_of(self.t, "offense"), ("gm", AU.GM_BASELINE))

    def test_unknown_value_falls_back_to_the_coordinator(self):
        self.t.audible_by = "nobody"
        self.assertEqual(AU.caller_of(self.t, "offense")[0], "coordinator")

    def test_better_caller_reads_better(self):
        self.assertGreater(AU.read_accuracy(90), AU.read_accuracy(40))


class SheetAndRecall(unittest.TestCase):
    SHEET = [{"trigger": "man", "kind": "pass", "play": "mesh"}, {"trigger": "blitz", "kind": "pass", "play": "screen"}]

    def setUp(self):
        self.t = roster.load_team("Patriots").fresh()
        self.saved = (self.t.oc.play_calling, self.t.oc.gameplanning)           # les coachs sont partagés entre les tests

    def tearDown(self):
        self.t.oc.play_calling, self.t.oc.gameplanning = self.saved
        for a in ("audible_by", "audible_sheet"):
            self.t.__dict__.pop(a, None)

    def test_sheet_is_written_before_the_game_and_depends_on_the_staff(self):
        sizes = {}
        for q in (30, 60, 90):
            self.t.oc.play_calling = self.t.oc.gameplanning = q
            sizes[q] = len(AU.build_sheet(self.t, "offense", None, "k"))
        self.assertLess(sizes[30], sizes[90])
        self.assertTrue(all(r["play"] in AU.PASS_CONCEPTS or r["play"] in AU.RUN_PLAYS for r in AU.build_sheet(self.t, "offense", None, "k")))

    def test_a_better_staff_picks_better_targets(self):
        def avg(q):
            self.t.oc.play_calling = self.t.oc.gameplanning = q
            tot = 0.0
            for i in range(200):
                for r in AU.build_sheet(self.t, "offense", None, f"k{i}"):
                    if r["trigger"] == "man" and r["kind"] == "pass":
                        tot += AU.call_value(ai_mod.OffCall("11", "pass", r["play"], None, None, None), "cover_1", False)
            return tot / 200
        self.assertGreater(avg(95), avg(25))

    def test_forced_sheet_replaces_the_staff_sheet(self):
        self.t.audible_sheet = {"offense": self.SHEET}
        self.assertEqual(AU.build_sheet(self.t, "offense", None, "k"), self.SHEET)

    def test_hc_or_gm_responsibility_changes_the_sheet_quality(self):
        self.t.audible_by = "gm"
        self.assertEqual(len(AU.build_sheet(self.t, "offense", None, "k")), AU.slot_count(AU.GM_BASELINE, "offense"))

    def test_recall_needs_a_quarterback_who_knows_the_play(self):
        self.assertGreater(AU._recall(80, 90), AU._recall(80, 30))
        self.assertGreater(AU._recall(90, 66), AU._recall(50, 66))

    def test_only_audibles_of_the_sheet_are_called(self):
        n = 0
        for i in range(500):
            new, info = AU.offense_audible(ocall("pass", "slant"), dcall("cover_1"), self.SHEET, 90, lambda p: 95.0, f"k{i}")
            if new is not None:
                n += 1
                self.assertIn(new.play, ("mesh", "screen"))
                self.assertEqual((new.personnel, new.kind, new.formation), ("11", "pass", "shotgun"))
        self.assertGreater(n, 0)

    def test_a_qb_who_forgets_keeps_the_called_play(self):
        outs = [AU.offense_audible(ocall("pass", "slant"), dcall("cover_1"), self.SHEET, 50, lambda p: 5.0, f"k{i}") for i in range(600)]
        forgot = [o for o in outs if o[1] and o[1]["result"] == "forgot"]
        self.assertTrue(forgot)
        self.assertTrue(all(o[0] is None for o in forgot))

    def test_known_play_is_remembered_more_often(self):
        def ok(m):
            r = [AU.offense_audible(ocall("pass", "slant"), dcall("cover_1"), self.SHEET, 75, lambda p: m, f"k{i}")[1] for i in range(1500)]
            r = [i for i in r if i]
            return sum(1 for i in r if i["result"] == "ok") / len(r)
        self.assertGreater(ok(95), ok(20) + 0.3)

    def test_deterministic_for_a_key(self):
        a = AU.offense_audible(ocall("pass", "slant"), dcall("cover_1"), self.SHEET, 80, None, "same")
        b = AU.offense_audible(ocall("pass", "slant"), dcall("cover_1"), self.SHEET, 80, None, "same")
        self.assertEqual(a, b)

    def test_defense_keeps_personnel_front_and_blitz(self):
        sheet = [{"trigger": "run", "coverage": "cover_1"}, {"trigger": "pass", "coverage": "cover_4"}]
        seen = 0
        for i in range(600):
            new, info = AU.defense_audible(dcall("cover_2", "none"), ocall("pass", "slant"), sheet, 85, lambda f, c, b: 95.0, f"d{i}")
            if new is not None:
                seen += 1
                self.assertEqual((new.personnel, new.blitz, new.front, new.coverage), ("nickel", "none", None, new.coverage))
                self.assertIn(new.coverage, ("cover_1", "cover_4"))
        self.assertGreater(seen, 0)


class InGame(unittest.TestCase):
    def game(self, seed, audibles=True, engine="abstract"):
        g = Game(roster.load_team("Patriots").fresh(), roster.load_team("Chiefs").fresh(), seed, engine=engine, keep_traces=False)
        g.audibles = audibles
        g.play()
        return g

    def test_a_game_has_a_few_audibles_each_side_and_logs_them(self):
        g = self.game(3)
        infos = [e.offense_call["audible_info"] for e in g.events if e.offense_call and e.offense_call.get("audible_info")]
        self.assertGreater(len(infos), 3)
        for d in infos:
            for side, i in d.items():
                self.assertIn(i["result"], ("ok", "forgot"))
                self.assertIn(i["by"], AU.CALLERS)

    def test_switch_off_gives_no_audible(self):
        g = self.game(3, audibles=False)
        self.assertFalse(any(e.offense_call and e.offense_call.get("audible_info") for e in g.events))

    def test_same_seed_same_game(self):
        a, b = self.game(5), self.game(5)
        self.assertEqual(a.score, b.score)
        self.assertEqual(len(a.events), len(b.events))

    def test_ok_audible_plays_the_new_play(self):
        for seed in range(1, 8):
            for e in self.game(seed).events:
                ai = (e.offense_call or {}).get("audible_info", {}).get("offense")
                if ai and ai["result"] == "ok":
                    self.assertEqual(e.offense_call["play"], ai["to"])
                    self.assertEqual(e.offense_call["audible"], ai["from"])
                    return
        self.skipTest("pas d'audible réussi sur cette graine")

    def test_2d_engine_runs_with_audibles(self):
        g = self.game(2, engine="2d")
        self.assertTrue(g.events)


if __name__ == "__main__":
    unittest.main()


class Situation(unittest.TestCase):
    """L'audible tient compte de la situation : pas de screen à 3rd and 9 à la place d'un jeu profond (mesuré : -2,8 yards par action sans cela)."""

    def test_a_short_play_costs_yards_against_a_deep_one(self):
        deep, short = ocall("pass", "yankee"), ocall("pass", "stick")          # mesuré : 8 à 9 yards contre 5 à 6
        self.assertGreater(AU.situation_cost(deep, short, {"down": 1, "distance": 10, "yard_line": 40}), 2.0)
        self.assertLess(AU.situation_cost(short, deep, {"down": 1, "distance": 10, "yard_line": 40}), 0.0)

    def test_falling_short_of_the_sticks_costs_more_on_third_down(self):
        deep, short = ocall("pass", "drive"), ocall("pass", "middle_screen")
        first = AU.situation_cost(deep, short, {"down": 1, "distance": 9, "yard_line": 40})
        third = AU.situation_cost(deep, short, {"down": 3, "distance": 9, "yard_line": 40})
        self.assertGreater(third, first)

    def test_no_situation_no_cost(self):
        self.assertEqual(AU.situation_cost(ocall("pass", "drive"), ocall("pass", "middle_screen"), None), 0.0)

    def test_near_the_goal_line_yards_beyond_the_end_zone_do_not_count(self):
        deep, short = ocall("pass", "drive"), ocall("pass", "stick")
        self.assertLess(AU.situation_cost(deep, short, {"down": 1, "distance": 3, "yard_line": 97}), 0.5)

    def test_an_audible_from_a_deep_play_to_a_screen_is_not_called_at_third_and_nine(self):
        sheet = [{"trigger": "blitz", "kind": "pass", "play": "middle_screen"}]
        asked = 0
        for k in range(60):
            new, info = AU.offense_audible(ocall("pass", "drive"), dcall("cover_3", "all_out"), sheet, 99.0, None, f"k{k}", {"down": 3, "distance": 9, "yard_line": 40})
            asked += bool(info)
        self.assertLess(asked, 6)                                # le fit annonce un gros gain, mais la perte de yards l'annule presque toujours
