"""Corrections de la revue de code : départage du classement, 4e tentative en fin de match, genou à terre face aux temps morts, temps morts après les 2 minutes."""
import os
import sys
import tempfile
import unittest

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import ai, roster  # noqa: E402
from FootballEngine.game import Game  # noqa: E402
from Games import play_season as ps  # noqa: E402


class Standings(unittest.TestCase):
    def test_tie_on_record_is_broken_by_head_to_head_then_is_stable(self):
        info = pd.read_csv(os.path.join(ROOT, "Teams", "team_info.csv"), sep=";").set_index("Team")
        # Patriots et Jets : 1-1 chacun ; les Jets ont battu les Patriots
        res = pd.DataFrame([("Patriots", "Jets", 10, 20), ("Patriots", "Bills", 30, 0), ("Jets", "Bills", 0, 3)],
                           columns=["Home", "Away", "Home_Score", "Away_Score"])
        rec = ps._records(res, info)
        order = ps.rank_teams(["Patriots", "Jets"], rec, info)
        self.assertEqual(order, ["Jets", "Patriots"])
        self.assertEqual(order, ps.rank_teams(["Jets", "Patriots"], rec, info))

    def test_seeding_gives_seven_teams_per_conference(self):
        old = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "Games", "2030"))
            os.makedirs(os.path.join(tmp, "Teams"))
            info = pd.read_csv(os.path.join(ROOT, "Teams", "team_info.csv"), sep=";")
            info.to_csv(os.path.join(tmp, "Teams", "team_info.csv"), sep=";", index=False)
            teams = list(info["Team"])
            rows = [(teams[i], teams[(i + k) % 32], 20, 17 if (i + k) % 3 else 24) for k in (1, 3, 5) for i in range(32)]
            pd.DataFrame(rows, columns=["Home", "Away", "Home_Score", "Away_Score"]).to_csv(os.path.join(tmp, "Games", "2030", "season_results.csv"), index=False)
            try:
                os.chdir(tmp)
                ps.compute_standings(2030)
                seeding = ps.compute_playoffs_seeding(2030)
                again = ps.compute_playoffs_seeding(2030)
            finally:
                os.chdir(old)
        for conf in ("AFC", "NFC"):
            self.assertEqual(sorted(seeding.loc[seeding["Conference"] == conf, "Seed"]), list(range(1, 8)))
        self.assertTrue(seeding.equals(again))


class Decisions(unittest.TestCase):
    def setUp(self):
        self.hc = roster.load_team("Patriots").hc

    def test_trailing_by_a_field_goal_late_does_not_punt(self):
        s = ai.State(4, 8, 40, 4, 90, -2)
        self.assertEqual(ai.fourth_down_choice(s, self.hc, 0.05, 77), "go")

    def test_trailing_in_overtime_does_not_punt(self):
        s = ai.State(4, 9, 30, 5, 400, -3)
        self.assertEqual(ai.fourth_down_choice(s, self.hc, 0.02, 87), "go")

    def test_normal_punt_is_kept(self):
        s = ai.State(4, 8, 30, 2, 600, 0)
        self.assertEqual(ai.fourth_down_choice(s, self.hc, 0.02, 87), "punt")


class Clock(unittest.TestCase):
    def setUp(self):
        self.g = Game(roster.load_team("Patriots"), roster.load_team("Chiefs"), seed=1)

    def test_kneel_window_counts_the_defense_timeouts(self):
        g = self.g
        g.down = 1
        g.timeouts[g.other(g.offense)] = 3
        self.assertLess(g._kneel_window(), 20)
        g.timeouts[g.other(g.offense)] = 0
        self.assertEqual(g._kneel_window(), 120)

    def test_kneel_against_a_timeout_burns_little_time(self):
        g = self.g
        g.quarter, g.clock, g.down = 4, 100, 1
        defense = g.other(g.offense)
        g.timeouts[defense] = 2
        g._kneel()
        self.assertEqual(g.clock, 100 - g.KNEEL_STOPPED)
        self.assertEqual(g.timeouts[defense], 1)

    def test_no_timeout_refund_after_the_two_minute_warning(self):
        g = self.g
        g.quarter, g.clock = 4, 140
        g._tick(40)
        self.assertEqual(g.clock, 120)
        self.assertTrue(g._two_minute_hit)


if __name__ == "__main__":
    unittest.main()


class LeagueBalance(unittest.TestCase):
    """Garde-fous des réglages de la revue (moteur abstrait, 150 matchs à graine fixe)."""

    @classmethod
    def setUpClass(cls):
        import random
        from collections import Counter
        from FootballEngine import gameplan
        from FootballEngine.game import simulate_game
        roster.load_team("Patriots")
        names = sorted(roster._LEAGUE["teams"])
        teams = {n: roster.load_team(n) for n in names}
        rng, c = random.Random(17), Counter()
        for i in range(150):
            h, a = rng.sample(names, 2)
            plans = {h: gameplan.ai_plan(teams[h], opponent=teams[a]), a: gameplan.ai_plan(teams[a], opponent=teams[h])}
            r = simulate_game(teams[h], teams[a], seed=500 + i, plans=plans, keep_traces=False)
            drive, red = None, False
            for e in r.events:
                if e.type in ("pass", "sack"):
                    c["dropbacks"] += 1
                    c["max_protect"] += (e.matchups or {}).get("star_plan") == "max"
                    c["throwaway"] += e.result == "throwaway"
                if e.type in ("run", "pass", "sack") and e.situation.down == 3:
                    c["third"] += 1
                    c["third_ok"] += bool(e.first_down or e.touchdown)
                if e.type in ("run", "pass", "sack", "field_goal", "punt", "kneel", "penalty"):
                    if e.situation.offense != drive:
                        drive, red = e.situation.offense, False
                    if e.situation.yard_line >= 80 and not red:
                        red = True
                        c["red"] += 1
                    if red and e.touchdown and e.type in ("run", "pass") and e.result not in ("interception", "fumble"):
                        c["red_td"] += 1
        cls.c = c

    def test_max_protection_is_an_occasional_answer(self):
        self.assertLess(self.c["max_protect"] / self.c["dropbacks"], 0.15)

    def test_few_throwaways(self):
        self.assertLess(self.c["throwaway"] / self.c["dropbacks"], 0.07)

    def test_third_down_conversion_near_nfl(self):
        self.assertTrue(0.35 <= self.c["third_ok"] / self.c["third"] <= 0.46, self.c["third_ok"] / self.c["third"])

    def test_red_zone_is_not_automatic(self):
        self.assertTrue(0.48 <= self.c["red_td"] / self.c["red"] <= 0.70, self.c["red_td"] / self.c["red"])
