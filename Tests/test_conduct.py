"""Troublemaker (Game/conduct.py) et paliers de scouting (Game/prospect_view.py), sans données de partie.
    python -m unittest Tests.test_conduct -v
"""
import collections
import os
import sys
import tempfile
import unittest

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Game import conduct, prospect_view as pv  # noqa: E402


class Levels(unittest.TestCase):
    def test_level_is_stable_and_shares_are_realistic(self):
        self.assertEqual(conduct.character_level("PLY1"), conduct.character_level("PLY1"))
        c = collections.Counter(conduct.character_level(f"PLY{i}") for i in range(4000))
        self.assertGreater(c[0] / 4000, 0.78)
        self.assertLess(c[0] / 4000, 0.86)
        self.assertTrue(c[1] > c[2] > c[3] > 0)

    def test_college_record_is_stable_and_major_is_not_always_flagged(self):
        a = conduct.college_record("PLY1", 2027, 70)
        self.assertEqual(a, conduct.college_record("PLY1", 2027, 70))
        majors = [p for p in (f"PLY{i}" for i in range(3000)) if conduct.character_level(p) == 3]
        flagged = sum(1 for p in majors if conduct.college_record(p, 2027)["incidents"])
        self.assertTrue(0.4 < flagged / len(majors) < 0.9)        # un dossier vierge ne garantit rien

    def test_less_durable_players_get_hurt_more_often(self):
        n = lambda dur: sum(len(conduct.college_record(f"P{i}", 2027, dur)["injuries"]) for i in range(1500))  # noqa: E731
        self.assertGreater(n(40), n(95))

    def test_scout_reading_is_mostly_right(self):
        ids = [f"PLY{i}" for i in range(2000)]
        right = sum(1 for p in ids if conduct.read_level(p, "Patriots", 2027) == conduct.character_level(p))
        self.assertTrue(0.72 < right / len(ids) < 0.88)


class WeekUpdate(unittest.TestCase):
    def setUp(self):
        self._cwd = os.getcwd()
        self.tmp = tempfile.TemporaryDirectory()
        os.chdir(self.tmp.name)
        os.makedirs("Players")

    def tearDown(self):
        os.chdir(self._cwd)
        self.tmp.cleanup()

    def test_incidents_suspend_players_and_suspensions_are_served(self):
        ids = [f"PLY{i}" for i in range(3000) if conduct.character_level(f"PLY{i}") == 3][:40]
        players = pd.DataFrame({"player_id": ids, "name": ids, "team_name": "Patriots"})
        save = {"year": 2026, "team": "Patriots"}
        rng = np.random.default_rng(3)
        events = []
        for week in range(1, 18):
            events += conduct.week_update(save, week, players, rng)
        self.assertTrue(events)
        self.assertTrue(any(e["games"] > 0 for e in events))
        self.assertTrue(save["notices"])
        self.assertEqual(len(conduct.load_log()), len(events))
        sus = conduct.suspended_weeks()
        self.assertTrue(all(w > 0 for w in sus.values()))
        conduct.week_update(save, 18, players.iloc[:0], rng)            # personne ne commet d'incident : chacun purge un match
        self.assertTrue(all(conduct.suspended_weeks().get(p, 0) == w - 1 for p, w in sus.items() if w > 1))
        conduct.new_season()
        self.assertEqual(conduct.suspended_weeks(), {})


class Knowledge(unittest.TestCase):
    """Le niveau reste caché : on ne l'apprend que par suspension, alerte ou scouting de palier 5."""

    def setUp(self):
        self._cwd = os.getcwd()
        self.tmp = tempfile.TemporaryDirectory()
        os.chdir(self.tmp.name)
        os.makedirs("Players")

    def tearDown(self):
        os.chdir(self._cwd)
        self.tmp.cleanup()

    def test_unknown_by_default_then_revealed(self):
        self.assertIsNone(conduct.known_character("PLY1"))
        conduct.reveal("PLY1", 2, "scouting", 2027)
        self.assertEqual(conduct.known_character("PLY1"), {"level": 2, "source": "scouting"})
        self.assertEqual(conduct.known_levels(["PLY1", "PLY2"]), {"PLY1": 2})

    def test_a_past_suspension_makes_the_level_public_but_a_fine_does_not(self):
        pid = next(f"PLY{i}" for i in range(500) if conduct.character_level(f"PLY{i}") == 2)
        pd.DataFrame([{"year": 2026, "week": 3, "player_id": pid, "name": "X", "team": "A", "level": 2, "incident": "Amende", "games": 0, "fine": 1}]).to_csv(conduct.LOG_PATH, index=False)
        self.assertIsNone(conduct.known_character(pid))
        pd.DataFrame([{"year": 2026, "week": 4, "player_id": pid, "name": "X", "team": "A", "level": 2, "incident": "DUI", "games": 2, "fine": 1}]).to_csv(conduct.LOG_PATH, index=False)
        self.assertEqual(conduct.known_character(pid), {"level": 2, "source": "suspension"})
        self.assertNotIn("level", conduct.player_history(pid)[0])            # le dossier public ne livre pas le niveau

    def test_notices_never_leak_the_level_without_a_suspension_and_tips_reveal(self):
        ids = [f"PLY{i}" for i in range(3000) if conduct.character_level(f"PLY{i}") == 3][:30]
        players = pd.DataFrame({"player_id": ids, "name": ids, "team_name": "Patriots"})
        save, rng = {"year": 2026, "team": "Patriots"}, np.random.default_rng(5)
        for week in range(1, 18):
            conduct.week_update(save, week, players, rng)
        self.assertTrue(len(conduct.load_known()))                             # des alertes aléatoires ont eu lieu
        self.assertTrue(any("vous alerte" in n["text"] for n in save["notices"]))
        for n in save["notices"]:
            if "vous alerte" not in n["text"] and "public" not in n["text"]:
                self.assertNotIn("Major", n["text"])


class College(unittest.TestCase):
    def test_events_have_week_and_severity_tags_and_appear_as_the_season_goes(self):
        found = False
        for i in range(400):
            rec = conduct.college_record(f"PLY{i}", 2027, 40)
            for ev in rec["injuries"] + rec["incidents"]:
                self.assertIn(ev["severity"], (1, 2, 3))
                self.assertTrue(1 <= ev["week"] <= conduct.COLLEGE_WEEKS)
                found = True
            early = conduct.college_record(f"PLY{i}", 2027, 40, until_week=0)
            self.assertEqual(early, {"injuries": [], "incidents": []})
        self.assertTrue(found)

    def test_injury_severity_by_games_missed(self):
        self.assertEqual([conduct.injury_severity(g) for g in (1, 2, 3, 5, 6, 10)], [1, 1, 2, 2, 3, 3])


class GmPhilosophy(unittest.TestCase):
    def test_stance_thresholds(self):
        self.assertEqual(conduct.stance_of(20), "Trouble_Averse")
        self.assertEqual(conduct.stance_of(50), "Neutral")
        self.assertEqual(conduct.stance_of(80), "Troublemaker_Risk_Taker")

    def test_penalty_depends_on_the_philosophy(self):
        rec = {"incidents": [{"severity": 3}], "injuries": [{"severity": 3}]}
        averse = conduct.draft_penalty("Trouble_Averse", rec)
        neutral = conduct.draft_penalty("Neutral", rec)
        taker = conduct.draft_penalty("Troublemaker_Risk_Taker", rec)
        self.assertTrue(averse > neutral > taker > 0)
        clean = {"incidents": [], "injuries": []}
        self.assertEqual(conduct.draft_penalty("Trouble_Averse", clean), 0)
        self.assertGreater(conduct.draft_penalty("Neutral", clean, true_level_known=3), 0)     # niveau découvert par l'équipe

    def test_background_check_finds_the_hidden_level_only_sometimes(self):
        ids = [f"PLY{i}" for i in range(3000) if conduct.character_level(f"PLY{i}") == 3][:300]
        found = sum(1 for p in ids if conduct.ai_knows_level("Patriots", p, 2027))
        self.assertTrue(0.2 < found / len(ids) < 0.4)


class Cuts(unittest.TestCase):
    def test_only_big_incidents_lead_to_a_cut_and_the_philosophy_matters(self):
        major = {"level": 3, "games": 8}
        minor = {"level": 1, "games": 0}
        moderate_long = {"level": 2, "games": 3}
        moderate_short = {"level": 2, "games": 1}
        p = lambda e, st, rep=False, star=False: conduct.cut_probability(e, st, rep, star)  # noqa: E731
        self.assertEqual(p(minor, "Trouble_Averse"), 0)
        self.assertEqual(p(moderate_short, "Trouble_Averse"), 0)
        self.assertGreater(p(moderate_long, "Neutral"), 0)
        self.assertGreater(p(major, "Neutral"), p(moderate_long, "Neutral"))
        self.assertTrue(p(major, "Trouble_Averse") > p(major, "Neutral") > p(major, "Troublemaker_Risk_Taker"))
        self.assertGreater(p(major, "Neutral", rep=True), p(major, "Neutral"))
        self.assertLess(p(major, "Neutral", star=True), p(major, "Neutral"))
        self.assertLessEqual(p(major, "Trouble_Averse", rep=True), 0.95)


class TeamView(unittest.TestCase):
    def setUp(self):
        self._cwd = os.getcwd()
        self.tmp = tempfile.TemporaryDirectory()
        os.chdir(self.tmp.name)
        os.makedirs("Players")

    def tearDown(self):
        os.chdir(self._cwd)
        self.tmp.cleanup()

    def test_ai_sees_nothing_without_public_record_or_background_check(self):
        view = conduct.CharacterView(2026, ["A", "B"])
        clean = next(f"PLY{i}" for i in range(500) if conduct.character_level(f"PLY{i}") == 0)
        self.assertEqual(view.penalty("A", clean), 0)
        hidden = [f"PLY{i}" for i in range(3000) if conduct.character_level(f"PLY{i}") == 3][:200]
        seen = sum(1 for p in hidden if view.penalty("A", p) > 0)
        self.assertTrue(0.2 < seen / len(hidden) < 0.4)                    # seule l'enquête de moralité (~30 %) révèle le niveau caché

    def test_a_public_incident_is_seen_by_everyone_and_the_stance_scales_it(self):
        pid = next(f"PLY{i}" for i in range(500) if conduct.character_level(f"PLY{i}") == 3)
        pd.DataFrame([{"year": 2026, "week": 2, "player_id": pid, "name": "X", "team": "A", "level": 3, "incident": "Arrestation", "games": 6,
                       "fine": 1, "cut": 0}]).to_csv(conduct.LOG_PATH, index=False)
        view = conduct.CharacterView(2026, ["A", "B", "C"])
        view.stance = {"A": "Trouble_Averse", "B": "Neutral", "C": "Troublemaker_Risk_Taker"}
        self.assertTrue(view.penalty("A", pid) > view.penalty("B", pid) > view.penalty("C", pid) > 0)
        self.assertGreaterEqual(view.penalty("A", pid), conduct.RESIGN_REFUSAL)       # la prudente ne re-signe plus
        self.assertLess(view.penalty("C", pid), conduct.RESIGN_REFUSAL)


class Tiers(unittest.TestCase):
    def test_tier_follows_the_knowledge_score(self):
        self.assertEqual(pv.tier_of(0), 1)
        self.assertEqual(pv.tier_of(1.0), 2)
        self.assertEqual(pv.tier_of(2.0), 3)
        self.assertEqual(pv.tier_of(3.5), 4)
        self.assertEqual(pv.tier_of(5.0), 5)

    def test_score_adds_player_position_and_notoriety(self):
        self.assertEqual(pv.knowledge_score("QB", "P1", {}, {}), 0)
        self.assertAlmostEqual(pv.knowledge_score("QB", "P1", {"QB": 5}, {}), 2.0)           # 5 séances sur le poste : palier 3
        self.assertEqual(pv.tier_of(pv.knowledge_score("QB", "P1", {}, {"P1": 1})), 2)       # une séance sur le joueur : palier 2
        self.assertEqual(pv.tier_of(pv.knowledge_score("QB", "P1", {}, {"pub:P1": 2})), 2)   # notoriété du top 10


if __name__ == "__main__":
    unittest.main()
