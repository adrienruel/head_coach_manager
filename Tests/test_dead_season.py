"""Saison perdue : équipes éliminées ou presque, QB vétéran remplacé par le jeune, rien avant la semaine 9 ni pour les équipes en course."""
import os
import sys
import unittest

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Game import dead_season as D  # noqa: E402

TEAMS = [f"T{i}" for i in range(16)]
CONF = {t: "A" for t in TEAMS}


def season(week_done=10):
    """T0..T7 gagnent tout, T15 perd tout ; chacun a joué `week_done` matchs contre un adversaire fictif (hors conférence = ignoré)."""
    rows = []
    for w in range(1, week_done + 1):
        for i, t in enumerate(TEAMS):
            rows.append({"Home": t, "Away": f"X{i}", "Home_Score": 30 if i < 8 else 10, "Away_Score": 10 if i < 8 else 30})
    sched = pd.DataFrame([{"Week": w, "Home": t, "Away": f"X{i}"} for w in range(1, 18) for i, t in enumerate(TEAMS)])
    return pd.DataFrame(rows), sched


class Dead(unittest.TestCase):
    def test_losers_are_dead_and_leaders_are_not(self):
        results, sched = season(10)
        dead = D.dead_teams(results, sched, CONF, 11)
        self.assertEqual(dead.get("T15"), "dead")
        self.assertNotIn("T0", dead)

    def test_nothing_before_week_nine(self):
        results, sched = season(6)
        self.assertEqual(D.dead_teams(results, sched, CONF, 7), {})

    def test_near_dead_when_the_gap_is_too_big(self):
        results, sched = season(14)                      # 14 défaites, 3 matchs restants : la 7e place est hors de portée
        self.assertIn("T9", D.dead_teams(results, sched, CONF, 15))


def players():
    rows = [("vet", "T15", "QB", 80, 33), ("kid", "T15", "QB", 72, 22), ("vet2", "T14", "QB", 80, 33), ("old", "T14", "QB", 78, 31), ("vet3", "T13", "QB", 80, 33), ("kid3", "T13", "QB", 50, 22)]
    return pd.DataFrame(rows, columns=["player_id", "team_name", "position", "grade", "age"])


class QuarterbackPlan(unittest.TestCase):
    def test_veteran_benched_for_the_young_qb(self):
        out = set()
        for week in range(10, 18):
            out |= D.plan(2030, week, {"T15": "dead"}, players())
        self.assertEqual(out, {"vet"})

    def test_no_young_qb_or_too_weak_means_no_change(self):
        for week in range(10, 18):
            self.assertEqual(D.plan(2030, week, {"T14": "dead", "T13": "dead"}, players()), set())

    def test_injured_and_user_team_are_skipped(self):
        self.assertEqual(D.plan(2030, 12, {"T15": "dead"}, players(), injured={"kid"}), set())
        self.assertEqual(D.plan(2030, 12, {"T15": "dead"}, players(), skip_teams=["T15"]), set())


if __name__ == "__main__":
    unittest.main()
