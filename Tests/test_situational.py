"""Football de situation : classement des actions, préparation qui monte avec le temps d'entraînement, maîtrise des joueurs, effet en match."""
import os
import random
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import roster, situations as SIT  # noqa: E402
from FootballEngine.game import Game  # noqa: E402


class Classify(unittest.TestCase):
    def test_each_situation_and_priorities(self):
        self.assertEqual(SIT.classify(3, 1, 50, 1, 600), "short_yardage")
        self.assertEqual(SIT.classify(1, 1, 99, 1, 600), "goal_line")
        self.assertEqual(SIT.classify(3, 1, 99, 1, 600), "goal_line")               # la ligne de but passe avant la courte distance
        self.assertEqual(SIT.classify(3, 7, 50, 1, 600), "third_long")
        self.assertEqual(SIT.classify(3, 4, 50, 1, 600), "third_down")              # 3e essai moyen
        self.assertEqual(SIT.classify(3, 7, 85, 4, 60), "third_long")               # 3e essai avant zone rouge
        self.assertEqual(SIT.classify(1, 10, 40, 3, 600, "milk"), "five_minute")    # 5-minute offense : une appellation (équipe qui mène), pas l'horloge
        self.assertEqual(SIT.classify(1, 10, 40, 2, 900, "hurry"), "two_minute")    # 2-minute offense activée tôt (mené de 10 à 5:00)
        self.assertEqual(SIT.classify(1, 10, 40, 2, 100, "milk"), "five_minute")
        self.assertEqual(SIT.classify(1, 10, 85, 1, 600), "red_zone")
        self.assertEqual(SIT.classify(2, 6, 40, 2, 100), "two_minute")
        self.assertIsNone(SIT.classify(1, 10, 40, 3, 600))


class Points(unittest.TestCase):
    def setUp(self):
        self.team = roster.load_team("Patriots").fresh()
        self.players = self.team.at("QB", 1) + self.team.at("WR", 3) + self.team.at("OL", 5)
        for p in self.players:                                              # indépendant de la maîtrise déjà apprise dans les fichiers du jeu (camp, saison)
            p.mastery = {k: v for k, v in p.mastery.items() if not k.startswith("sit:")}

    def test_no_situation_no_points(self):
        self.assertEqual(SIT.points(self.team, "offense", None, self.players, 90), 0.0)

    def test_preparation_mastery_and_coach_raise_the_points(self):
        self.team.sit_ready = {"offense": SIT.READY_REF}
        base = SIT.points(self.team, "offense", "third_down", self.players, 70)
        self.team.sit_ready = {"offense": SIT.READY_REF + 20}
        self.assertGreater(SIT.points(self.team, "offense", "third_down", self.players, 70), base + 1.5)
        self.assertGreater(SIT.points(self.team, "offense", "third_down", self.players, 90), SIT.points(self.team, "offense", "third_down", self.players, 70))
        for p in self.players:
            p.mastery = {**p.mastery, SIT.key("third_down"): 90.0}
        self.assertLessEqual(SIT.points(self.team, "offense", "third_down", self.players, 99), SIT.MAX_POINTS)
        self.assertGreater(SIT.points(self.team, "offense", "third_down", self.players, 70), base + 3.0)


class Practice(unittest.TestCase):
    def setUp(self):
        from Game import training
        self.training = training
        self.old_cwd, self.tmp = os.getcwd(), tempfile.mkdtemp()
        os.chdir(self.tmp)
        os.makedirs("Teams")
        self.old_ws, training.write_save = training.write_save, (lambda s: None)

    def tearDown(self):
        self.training.write_save = self.old_ws
        os.chdir(self.old_cwd)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_settings_and_cost_on_the_rest_of_practice(self):
        t = self.training
        save = {"team": "A"}
        self.assertEqual(t.time_factor(save), 1.0)
        t.set_sit_share(save, "intense")
        self.assertEqual(t.sit_share(save), 20)
        self.assertAlmostEqual(t.time_factor(save), (100 - t.DEFAULT_ST - 20 - t.DEFAULT_NH) / (100 - t.DEFAULT_ST - t.DEFAULT_SIT - t.DEFAULT_NH))
        self.assertEqual(t.sit_share(save, "B"), t.DEFAULT_SIT)
        with self.assertRaises(ValueError):
            t.set_sit_share(save, 15)

    def test_readiness_rises_with_time_and_coordinator_then_fades_in_the_offseason(self):
        t = self.training
        save = {"team": "A", "sit_practice": 20, "year": 2030}
        coaches = {"A": {"offense": (70, 70), "defense": (70, 70)}, "B": {"offense": (70, 70), "defense": (70, 70)},
                   "C": {"offense": (95, 95), "defense": (40, 40)}}
        for _ in range(17):
            r = t.sit_week(save, ["A", "B", "C"], coaches)
        self.assertGreater(r["A"]["offense"], 95)
        self.assertAlmostEqual(r["B"]["defense"], SIT.READY_REF, delta=1.0)          # IA : 10 % du temps
        self.assertGreater(r["C"]["offense"], r["C"]["defense"] + 5)                    # le coordinateur compte
        self.assertEqual(save["sit_report"]["readiness"]["offense"], round(r["A"]["offense"], 1))
        self.assertEqual(roster.load_sit_readiness("Teams/situational_readiness.csv")["A"]["defense"], round(r["A"]["defense"], 2))
        t.sit_offseason()
        self.assertLess(t.load_sit_readiness()["A"]["offense"], r["A"]["offense"])


class Focus(unittest.TestCase):
    def test_focus_points_and_learning_share(self):
        team = roster.load_team("Patriots").fresh()
        team.sit_focus = None
        self.assertEqual(SIT.focus_points(team, "red_zone"), 0.0)
        team.sit_focus = "red_zone"
        self.assertEqual(SIT.focus_points(team, "red_zone"), SIT.FOCUS_BONUS)
        self.assertEqual(SIT.focus_points(team, "third_down"), -SIT.FOCUS_COST)
        self.assertEqual(SIT.learning_weight(None, "red_zone"), 1.0)
        self.assertAlmostEqual(sum(SIT.learning_weight("red_zone", s) for s in SIT.SITUATIONS), len(SIT.SITUATIONS))
        self.assertEqual(SIT.learning_weight("red_zone", "red_zone"), 2.0)


class FocusAndAdvice(unittest.TestCase):
    def setUp(self):
        from Game import training
        self.training = training
        self.old_cwd, self.tmp = os.getcwd(), tempfile.mkdtemp()
        os.chdir(self.tmp)
        os.makedirs("Teams")
        self.old_ws, training.write_save = training.write_save, (lambda s: None)

    def tearDown(self):
        self.training.write_save = self.old_ws
        os.chdir(self.old_cwd)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_user_focus_is_saved_and_written_for_the_engine(self):
        t = self.training
        save = {"team": "A"}
        t.set_sit_focus(save, "red_zone")
        self.assertEqual(t.sit_focus(save), "red_zone")
        self.assertEqual(roster.load_sit_focus()["A"], "red_zone")
        t.set_sit_focus(save, "")
        self.assertIsNone(t.sit_focus(save))
        self.assertNotIn("A", roster.load_sit_focus())
        with self.assertRaises(ValueError):
            t.set_sit_focus(save, "hail_mary")

    def test_advice_points_at_the_costliest_situation(self):
        t = self.training
        save = {"team": "A", "year": 2030, "sit_practice": 10}
        record = {"third_down": {"offense": (60, 15), "defense": (60, 22)}, "red_zone": {"offense": (40, 14), "defense": (40, 13)},
                  "short_yardage": {"offense": (20, 13), "defense": (20, 12)}, "two_minute": {"offense": (3, 0), "defense": (3, 3)}}
        a = t.sit_advice(save, record)
        self.assertEqual(a["focus"], "third_down")                       # 25 % contre 37 % sur 60 actions
        self.assertEqual(a["issues"][0]["side"], "offense")
        self.assertNotIn("two_minute", [i["situation"] for i in a["issues"]])          # trop peu d'actions pour juger
        good = {s: {"offense": (40, int(40 * (SIT.LEAGUE_SUCCESS[s] + 0.1))), "defense": (40, int(40 * (SIT.LEAGUE_SUCCESS[s] - 0.1)))} for s in SIT.SITUATIONS}
        b = t.sit_advice(save, good)
        self.assertIsNone(b["focus"])
        self.assertIn(b["level"], ("light", "normal"))
        self.assertIsNone(t.sit_advice(save, {})["focus"])


class Snaps(unittest.TestCase):
    def test_events_of_a_situation_teach_the_players_on_the_field(self):
        from Game import playbook_learning as PL
        self.assertEqual(PL._situation_of({"down": 3, "distance": 6, "yard_line": 40, "quarter": 1, "clock": 500}), "third_down")
        self.assertIsNone(PL._situation_of({"down": 1, "distance": 10, "yard_line": 40, "quarter": 1, "clock": 500}))
        self.assertIsNone(PL._situation_of({}))


class InGame(unittest.TestCase):
    def test_a_better_prepared_offense_converts_more_third_downs(self):
        def rate(ready):
            ok = n = 0
            for i in range(500):
                a, b = roster.load_team("Patriots"), roster.load_team("Chiefs")
                for t in (a, b):                                            # indépendant de la maîtrise déjà apprise dans les fichiers du jeu (camp, saison)
                    for lst in t.players.values():
                        for p in lst:
                            p.mastery = {k: v for k, v in p.mastery.items() if not k.startswith("sit:")}
                a.sit_ready = {"offense": ready, "defense": SIT.READY_REF}
                b.sit_ready = {"offense": SIT.READY_REF, "defense": SIT.READY_REF}
                a.sit_focus = b.sit_focus = None                           # la priorité de la semaine (Teams/situational_focus.csv, écrite par d'autres tests) ne doit pas fausser la mesure
                r = Game(a, b, seed=900 + i).play()
                for e in r.events:
                    if e.type in ("run", "pass", "sack") and e.situation.down == 3 and e.situation.distance >= 3 and e.situation.offense == "Patriots":
                        n += 1
                        ok += bool(e.first_down or e.touchdown)
            return ok / max(1, n)
        try:
            self.assertGreater(rate(100.0), rate(40.0) + 0.015)                 # moteur 2D (la référence) : +3,8 points sur 250 matchs ; abstrait : environ +3
        finally:
            for t in ("Patriots", "Chiefs"):
                roster.load_team(t).sit_ready = {}


if __name__ == "__main__":
    unittest.main()
