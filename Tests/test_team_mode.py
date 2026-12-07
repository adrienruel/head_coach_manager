"""
Tests du mode d'équipe (win now / reconstruction) et de son effet sur la valeur d'échange.
    python -m unittest Tests.test_team_mode -v
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Game import player_trading as PT, team_mode as TM  # noqa: E402

REPL = {p: 65.0 for p in PT.STARTERS}


def player(pid, pos, grade, age=26, years=3, salary=3e6):
    return {"player_id": pid, "position": pos, "grade": float(grade), "age": age, "years": years, "salary": salary, "ask": salary}


class Classification(unittest.TestCase):
    def test_contenders_and_bad_teams(self):
        self.assertEqual(TM.classify(TM.mode_score(0.95, 0.9, 27.5)), "win_now")
        self.assertEqual(TM.classify(TM.mode_score(0.05, 0.1, 27.5)), "rebuild")
        self.assertEqual(TM.classify(TM.mode_score(0.5, 0.5, 27.5)), "balanced")

    def test_score_increases_with_record_and_strength(self):
        self.assertGreater(TM.mode_score(0.8, 0.5, 27.5), TM.mode_score(0.4, 0.5, 27.5))
        self.assertGreater(TM.mode_score(0.5, 0.8, 27.5), TM.mode_score(0.5, 0.4, 27.5))

    def test_old_core_pushes_toward_win_now_and_young_core_toward_rebuild(self):
        mid = TM.mode_score(0.5, 0.5, 27.5)
        self.assertGreater(TM.mode_score(0.5, 0.5, 30), mid)
        self.assertLess(TM.mode_score(0.5, 0.5, 25), mid)

    def test_philosophy_shifts_the_score(self):
        base = TM.mode_score(0.5, 0.5, 27.5, "Neutral")
        self.assertGreater(TM.mode_score(0.5, 0.5, 27.5, "Value_Now"), base)
        self.assertLess(TM.mode_score(0.5, 0.5, 27.5, "Value_Future"), base)

    def test_score_is_bounded(self):
        self.assertTrue(0 <= TM.mode_score(1, 1, 40, "Value_Now") <= 1)
        self.assertTrue(0 <= TM.mode_score(0, 0, 18, "Value_Future") <= 1)


class Multipliers(unittest.TestCase):
    def test_age_multipliers(self):
        self.assertGreater(TM.age_multiplier("win_now", 31), 1.0)
        self.assertLess(TM.age_multiplier("rebuild", 31), 0.7)
        self.assertGreater(TM.age_multiplier("rebuild", 22), 1.0)
        self.assertLess(TM.age_multiplier("win_now", 22), 1.0)
        for age in (21, 26, 33):
            self.assertEqual(TM.age_multiplier("balanced", age), 1.0)

    def test_pick_multipliers(self):
        self.assertLess(TM.pick_multiplier("win_now"), 1.0)
        self.assertGreater(TM.pick_multiplier("rebuild"), 1.0)
        self.assertEqual(TM.pick_multiplier("balanced"), 1.0)


class TradeValueByMode(unittest.TestCase):
    def vet_roster(self):
        return [player("V", "QB", 88, age=32, years=2), player("B", "QB", 74, age=25)]

    def test_a_rebuilding_team_sells_its_veteran_cheaper(self):
        roster = self.vet_roster()
        cost = {m: PT.trade_delta(roster, [], [roster[0]], REPL, mode=m)["given"] for m in ("win_now", "balanced", "rebuild")}
        self.assertGreater(cost["win_now"], cost["balanced"])
        self.assertGreater(cost["balanced"], cost["rebuild"])

    def test_same_offer_accepted_by_rebuild_but_not_by_win_now(self):
        found = False
        for pick in range(50, 2500, 25):
            roster = self.vet_roster()
            ok = {m: PT.ai_accepts(PT.trade_delta(roster, [], [roster[0]], REPL, pick_in=float(pick), mode=m))
                  for m in ("win_now", "rebuild")}
            self.assertTrue(ok["rebuild"] or not ok["win_now"])          # jamais l'inverse
            found = found or (ok["rebuild"] and not ok["win_now"])
        self.assertTrue(found)

    def test_a_contender_pays_more_for_a_veteran_than_a_rebuilding_team(self):
        roster = [player("S", "WR", 75, age=26), player("T", "WR", 72, age=26), player("U", "WR", 70, age=26)]
        vet = player("X", "WR", 90, age=33, years=2)
        gain = {m: PT.trade_delta(roster, [vet], [], REPL, mode=m)["delta"] for m in ("win_now", "balanced", "rebuild")}
        self.assertGreater(gain["win_now"], gain["balanced"])
        self.assertGreater(gain["balanced"], gain["rebuild"])

    def test_a_rebuilding_team_pays_more_for_a_young_player(self):
        roster = [player("S", "WR", 75, age=26), player("T", "WR", 72, age=26), player("U", "WR", 70, age=26)]
        kid = player("Y", "WR", 85, age=22, years=4)
        self.assertGreater(PT.trade_delta(roster, [kid], [], REPL, mode="rebuild")["delta"],
                           PT.trade_delta(roster, [kid], [], REPL, mode="win_now")["delta"])

    def test_picks_are_worth_more_to_a_rebuilding_team(self):
        roster = [player("S", "RB", 80), player("T", "RB", 78), player("U", "RB", 70)]
        gains = {m: PT.trade_delta(roster, [], [], REPL, pick_in=500.0, mode=m)["delta"] for m in ("win_now", "balanced", "rebuild")}
        self.assertGreater(gains["rebuild"], gains["balanced"])
        self.assertGreater(gains["balanced"], gains["win_now"])
        self.assertAlmostEqual(gains["balanced"], 500.0)

    def test_default_mode_is_unchanged(self):
        roster = self.vet_roster()
        self.assertEqual(PT.trade_delta(roster, [], [roster[0]], REPL), PT.trade_delta(roster, [], [roster[0]], REPL, mode="balanced"))


class Description(unittest.TestCase):
    def test_text_mentions_mode_and_context(self):
        text = TM.describe("rebuild", "4-13", 28)
        self.assertIn("Reconstruction", text)
        self.assertIn("4-13", text)
        self.assertIn("n°28", text)


if __name__ == "__main__":
    unittest.main()


class HoardPush(unittest.TestCase):
    def test_no_push_for_a_normal_capital_and_growing_push_for_a_hoarder(self):
        from Game import team_mode as tm
        self.assertEqual(tm.hoard_push(1.0), 0.0)
        self.assertEqual(tm.hoard_push(1.5), 0.0)
        self.assertGreater(tm.hoard_push(2.5), tm.hoard_push(2.0))
        self.assertLessEqual(tm.hoard_push(10.0), tm.HOARD_MAX)
