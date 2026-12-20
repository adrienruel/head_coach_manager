"""Calendrier daté de la saison (Game/season_calendar.py) : dates NFL de référence, camp selon la date de la semaine 1, repos, usure d'intersaison."""
import datetime as dt
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
import pandas as pd  # noqa: E402

from Game import player_status as PS, season_calendar as C  # noqa: E402


class Dates(unittest.TestCase):
    def test_week1_is_the_thursday_after_labor_day(self):
        self.assertEqual(C.reference_week1(2025), dt.date(2025, 9, 4))
        self.assertEqual(C.reference_week1(2025).weekday(), 3)
        for y in range(2026, 2036):
            self.assertEqual(C.reference_week1(y).weekday(), 3)

    def test_nfl_2025_calendar(self):
        p = C.plan(2025)
        self.assertEqual([x["id"] for x in p], ["camp_1", "camp_2", "pre_1", "pre_2", "pre_3"])
        pre = [dt.date.fromisoformat(x["start"]) for x in p if x["kind"] == "preseason"]
        self.assertEqual(pre, [dt.date(2025, 8, 7), dt.date(2025, 8, 14), dt.date(2025, 8, 21)])
        self.assertEqual(C.camp_weeks(2025), 2)

    def test_an_earlier_start_shortens_the_camp_and_a_later_one_lengthens_it(self):
        self.assertEqual(C.camp_weeks(2025, -1), C.camp_weeks(2025) - 1)
        self.assertEqual(C.camp_weeks(2025, 1), C.camp_weeks(2025) + 1)
        self.assertGreaterEqual(C.camp_weeks(2025, -2), 1)

    def test_shift_is_bounded(self):
        self.assertEqual(C.week1(2025, -9), C.week1(2025, -C.MAX_SHIFT))
        self.assertEqual(C.week1(2025, 9), C.week1(2025, C.MAX_SHIFT))

    def test_each_week_is_seven_days_apart_until_the_season(self):
        p = C.plan(2026, -1)
        for a, b in zip(p, p[1:]):
            self.assertEqual((dt.date.fromisoformat(b["start"]) - dt.date.fromisoformat(a["start"])).days, a["days"])
        self.assertEqual(dt.date.fromisoformat(p[-1]["start"]) + dt.timedelta(days=p[-1]["days"]), C.week1(2026, -1))

    def test_rest_days(self):
        self.assertEqual(C.rest_days(6, 6), 7)               # dimanche -> dimanche
        self.assertEqual(C.rest_days(3, 6), 4)               # dimanche -> jeudi
        self.assertEqual(C.rest_days(6, 0), 6)               # lundi soir -> dimanche
        self.assertEqual(C.rest_days(6, None), 7)


class OffseasonWear(unittest.TestCase):
    def status(self, wear):
        return pd.DataFrame({"player_id": ["a"], "production": [50.0], "games": [10], "injured_weeks": [0], "injury_total": [0], "refuses_extension": [False],
                             "ask_prev": [float("nan")], "wear": [wear]})

    def test_earlier_start_leaves_more_wear_and_a_later_one_less(self):
        keep = lambda s: C.offseason_keep(PS.WEAR_OFFSEASON_KEEP, 2025, s)
        self.assertGreater(keep(-2), keep(-1))
        self.assertGreater(keep(-1), keep(0))
        self.assertGreater(keep(0), keep(1))

    def test_reference_calendar_keeps_the_reference_share(self):
        self.assertAlmostEqual(C.offseason_keep(PS.WEAR_OFFSEASON_KEEP, 2025, 0), PS.WEAR_OFFSEASON_KEEP)

    def test_new_season_uses_the_given_share(self):
        out = PS.new_season(self.status(80.0), wear_keep=0.5)
        self.assertAlmostEqual(float(out["wear"].iloc[0]), 40.0)
        default = PS.new_season(self.status(80.0))
        self.assertAlmostEqual(float(default["wear"].iloc[0]), 80.0 * PS.WEAR_OFFSEASON_KEEP)


def _players(n=2, position="RB", starter=True, team="A"):
    return pd.DataFrame({"player_id": [f"p{i}" for i in range(n)], "position": position, "age": 25, "team": team, "starter": starter})


def _status(ids, wear=0.0):
    return pd.DataFrame({"player_id": ids, "production": 50.0, "games": 0, "injured_weeks": 0, "injury_total": 0, "refuses_extension": False,
                         "ask_prev": float("nan"), "wear": wear})


class CampWear(unittest.TestCase):
    def test_a_camp_week_adds_wear_to_starters_less_than_a_game_and_more_to_a_rb_than_a_qb(self):
        rb = PS.camp_week(_status(["p0"]), _players(1, "RB"))
        qb = PS.camp_week(_status(["p0"]), _players(1, "QB"))
        self.assertGreater(float(rb["wear"].iloc[0]), float(qb["wear"].iloc[0]))
        self.assertLess(float(rb["wear"].iloc[0]), PS.WEAR_LOAD["RB"])

    def test_camp_wear_builds_up_over_weeks_but_levels_off(self):
        st = _status(["p0"])
        seen = []
        for _ in range(8):
            st = PS.camp_week(st, _players(1, "DL"))
            seen.append(float(st["wear"].iloc[0]))
        self.assertTrue(all(b > a for a, b in zip(seen, seen[1:3])))
        self.assertLess(seen[-1] - seen[-2], seen[1] - seen[0])

    def test_a_better_medical_staff_recovers_faster(self):
        slow = PS.camp_week(_status(["p0"], 40.0), _players(1), {"A": {"recovery": 1.4}})          # recovery < 1 : l'usure retombe plus vite (Game/player_status)
        fast = PS.camp_week(_status(["p0"], 40.0), _players(1), {"A": {"recovery": 0.8}})
        self.assertLess(float(fast["wear"].iloc[0]), float(slow["wear"].iloc[0]))

    def test_an_injured_player_recovers_instead_of_working(self):
        st = _status(["p0"], 40.0)
        st["injured_weeks"] = 3
        self.assertLess(float(PS.camp_week(st, _players(1))["wear"].iloc[0]), 40.0)


class GameDaysAndRest(unittest.TestCase):
    def schedule(self):
        return [(w, f"T{i}", f"T{i + 8}") for w in range(1, 7) for i in range(8) if not (w == 3 and i == 0)]

    def test_each_week_has_one_thursday_and_one_monday_game(self):
        g = [(f"T{i}", f"T{i + 8}") for i in range(8)]
        d = C.game_days(2025, 2, g)
        self.assertEqual(sum(1 for v in d.values() if v == C.THURSDAY), 2)
        self.assertEqual(sum(1 for v in d.values() if v == C.MONDAY), 2)
        self.assertEqual(d, C.game_days(2025, 2, g))

    def test_rest_between_games(self):
        rest = C.rest_days_for_week(2025, 4, self.schedule())
        self.assertTrue(all(3 <= v <= 15 for v in rest.values()))
        self.assertEqual(rest["T0"], 14.0 + (C.game_days(2025, 4, [(f"T{i}", f"T{i + 8}") for i in range(8)])["T0"] - C.game_days(2025, 2, [(f"T{i}", f"T{i + 8}") for i in range(8)])["T0"]))
        self.assertTrue(any(v < 7 for v in rest.values()) or any(v < 7 for w in (2, 3, 5, 6) for v in C.rest_days_for_week(2025, w, self.schedule()).values()))

    def test_first_game_of_the_season_has_a_normal_week(self):
        self.assertTrue(all(v == 7.0 for v in C.rest_days_for_week(2025, 1, self.schedule()).values()))

    def test_a_short_week_keeps_more_wear(self):
        base = dict(measured=None, staff=None, game_injuries=set())
        import numpy as np
        pl = _players(1, "DL")
        ctx = {"A": (0.0, 0.0)}
        long = PS.week_update(_status(["p0"], 50.0), pl.assign(durability=80, grade=70), ctx, np.random.default_rng(1), rest_days={"A": 10.0}, **base)[0]
        short = PS.week_update(_status(["p0"], 50.0), pl.assign(durability=80, grade=70), ctx, np.random.default_rng(1), rest_days={"A": 4.0}, **base)[0]
        self.assertGreater(float(short["wear"].iloc[0]), float(long["wear"].iloc[0]))

    def test_a_preseason_game_wears_less_than_a_regular_one(self):
        import numpy as np
        pl = _players(1, "DL").assign(durability=80, grade=70)
        ctx = {"A": (0.0, 0.0)}
        full = PS.week_update(_status(["p0"]), pl, ctx, np.random.default_rng(1), game_injuries=set())[0]
        pre = PS.week_update(_status(["p0"]), pl, ctx, np.random.default_rng(1), game_injuries=set(), load_scale=0.3)[0]
        self.assertLess(float(pre["wear"].iloc[0]), float(full["wear"].iloc[0]))


if __name__ == "__main__":
    unittest.main()
