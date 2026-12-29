"""Maîtrise du playbook (FootballEngine/knowledge.py, Game/playbook_learning.py) et attributs cachés consistency / clutch."""
import json
import os
import random
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
import pandas as pd  # noqa: E402

from FootballEngine import assignments as AS  # noqa: E402
from FootballEngine import knowledge as KN, roster  # noqa: E402
from FootballEngine.game import Game, simulate_game  # noqa: E402

TEAMS = ("Patriots", "Chiefs")


class Knowledge(unittest.TestCase):
    def test_default_mastery_grows_with_experience_and_learning(self):
        self.assertLess(KN.default_mastery(0, 70), KN.default_mastery(6, 70))
        self.assertLess(KN.default_mastery(3, 55), KN.default_mastery(3, 95))
        self.assertLessEqual(KN.default_mastery(20, 99), 74.0)

    def test_execution_points_are_bounded_and_neutral_at_league_average(self):
        self.assertEqual(KN.exec_points(KN.NEUTRAL), 0.0)
        self.assertEqual(KN.exec_points(0), KN.EXEC_MIN)
        self.assertEqual(KN.exec_points(100), KN.EXEC_MAX)
        self.assertGreater(KN.learn_factor(95), KN.learn_factor(60))

    def test_hidden_traits_are_stable_and_in_range(self):
        a, b = KN.hidden_traits("123"), KN.hidden_traits("123")
        self.assertEqual(a, b)
        vals = [KN.hidden_traits(str(i)) for i in range(400)]
        self.assertTrue(all(20 <= c <= 99 and 5 <= k <= 99 for c, k in vals))
        self.assertGreater(len({v for v in vals}), 300)
        self.assertEqual(KN.hidden_traits("123", {"123": (90.0, 10.0)}), (90.0, 10.0))

    def test_inconsistent_players_vary_more_from_game_to_game(self):
        rng = random.Random(1)
        sd = lambda c: (sum(KN.day_form(c, rng) ** 2 for _ in range(3000)) / 3000) ** 0.5        # noqa: E731
        self.assertGreater(sd(25), 2 * sd(95))

    def test_clutch_only_in_close_late_games(self):
        self.assertTrue(KN.is_clutch(4, False, -7))
        self.assertTrue(KN.is_clutch(4, True, 0))
        self.assertFalse(KN.is_clutch(3, False, 0))
        self.assertFalse(KN.is_clutch(4, False, 14))
        self.assertGreater(KN.clutch_points(90), 0)
        self.assertLess(KN.clutch_points(10), 0)


class InGame(unittest.TestCase):
    def test_players_carry_traits_and_a_day_form(self):
        g = Game(roster.load_team("Patriots"), roster.load_team("Chiefs"), seed=3)
        qb = g.home.best("QB")
        self.assertEqual((qb.consistency, qb.clutch), KN.hidden_traits(qb.id))
        self.assertNotEqual(qb.day_form, 0.0)
        g2 = Game(roster.load_team("Patriots"), roster.load_team("Chiefs"), seed=3)
        self.assertEqual(g2.home.best("QB").day_form, qb.day_form)            # même graine, même forme du jour
        self.assertEqual(roster.load_team("Patriots").best("QB").day_form, 0.0)   # le cache de la ligue n'est pas modifié

    def test_play_adjustment_uses_mastery_and_resets_after_the_play(self):
        g = Game(roster.load_team("Patriots"), roster.load_team("Chiefs"), seed=4)
        r = g.play()
        snaps = [e for e in r.events if e.type in ("run", "pass", "sack")]
        self.assertTrue(all("mastery" in e.offense_call for e in snaps))
        self.assertTrue(all(p.play_adj == 0.0 for t in g.teams.values() for lst in t.players.values() for p in lst))

    def test_a_team_that_masters_its_plays_executes_better(self):
        """La maîtrise des jeux appelés (`offense_call["mastery"]`) suit le niveau donné aux joueurs et se traduit en points d'exécution : plus de points d'exécution à 98 qu'à 30. L'effet sur les yards est de
        l'ordre de 0,1 yard par action (mesuré à 120 matchs : 4,49 contre 4,61, dans le bruit), trop faible pour un test à 30 matchs : on teste le mécanisme, pas le bruit."""
        def execution(level):
            pts = []
            for seed in range(6):
                home, away = roster.load_team("Patriots"), roster.load_team("Chiefs")
                for lst in home.players.values():
                    for p in lst:
                        p.mastery = {**{s: level for s in AS.all_skills(p.position)}, **{k: level for k in ("inside_left", "inside_center", "inside_right", "outside_left", "outside_right", "short",
                                                        "intermediate", "deep", "slant", "mesh", "hitch", "curl", "dig", "out", "flood", "post",
                                                        "verticals", "corner", "pa_post", "pa_boot", "draw", "counter_left", "counter_right",
                                                        "screen", "qb_sneak")}}
                r = simulate_game(home, away, seed=seed)
                for lst in home.players.values():
                    for p in lst:
                        p.mastery = {}
                pts += [e.offense_call["mastery"] for e in r.events if e.type in ("run", "pass", "sack") and e.situation.offense == "Patriots" and "mastery" in (e.offense_call or {})]
            return sum(pts) / len(pts)
        roster.clear_cache()
        high, low = execution(98.0), execution(30.0)
        roster.clear_cache()
        self.assertGreater(high, low + 15.0)                                 # mesuré : 64 contre 37 (les assignations et les jeux non travaillés restent à leur valeur par défaut)
        self.assertGreater(KN.exec_points(high), KN.exec_points(low) + 1.0)


class Learning(unittest.TestCase):
    """Apprentissage sur une petite ligue de 2 équipes, dans un dossier temporaire (jamais les fichiers du jeu)."""

    def setUp(self):
        self.old = os.getcwd()
        self.tmp = tempfile.mkdtemp()
        full = pd.read_csv("Rosters/full_roster.csv")
        os.makedirs(os.path.join(self.tmp, "Rosters"))
        os.makedirs(os.path.join(self.tmp, "Players"))
        os.makedirs(os.path.join(self.tmp, "Teams"))
        full[full["Team"].isin(TEAMS)].to_csv(os.path.join(self.tmp, "Rosters/full_roster.csv"), index=False)
        os.chdir(self.tmp)
        roster.clear_cache()
        from Game import playbook_learning as PL
        self.PL = PL
        self._write = PL.write_save
        PL.write_save = lambda s: None
        self.save = {"year": 2030, "team": "Patriots", "phase": "preseason"}

    def tearDown(self):
        self.PL.write_save = self._write
        os.chdir(self.old)
        shutil.rmtree(self.tmp, ignore_errors=True)
        roster.clear_cache()

    def mastery(self, pid, play):
        return self.PL.Book(self.PL.offense_players()).get(str(pid), play)

    def test_camp_raises_mastery_of_the_base_offense_only(self):
        players = self.PL.offense_players()
        pid = players.loc[players["team"] == "Patriots", "player_id"].iloc[0]
        before_base, before_other = self.mastery(pid, "slant"), self.mastery(pid, "verticals")
        view = self.PL.run_camp(self.save, ["inside_center", "outside_left", "short", "slant", "curl", "pa_post"])
        self.assertTrue(view["done"])
        self.assertGreater(self.mastery(pid, "slant"), before_base + 3)
        self.assertAlmostEqual(self.mastery(pid, "verticals"), before_other, places=3)
        self.assertEqual(self.PL.load_base()["Patriots"][:2], ["inside_left", "outside_left"])          # inside_center et inside_left sont un seul concept
        with self.assertRaises(ValueError):
            self.PL.run_camp(self.save, ["short"] * 4)                    # déjà fait cette saison

    def test_camp_rules(self):
        with self.assertRaises(ValueError):
            self.PL.run_camp(self.save, ["short", "slant"])               # trop peu de jeux
        with self.assertRaises(ValueError):
            self.PL.run_camp({**self.save, "phase": "season"}, ["short", "slant", "curl", "dig"])

    def test_fast_learners_and_a_narrow_camp_learn_more(self):
        players = self.PL.offense_players()
        mine = players[players["team"] == "Patriots"].sort_values("learning")
        slow, fast = str(mine["player_id"].iloc[0]), str(mine["player_id"].iloc[-1])
        self.assertLess(mine["learning"].iloc[0], mine["learning"].iloc[-1])
        b_slow, b_fast = self.mastery(slow, "curl"), self.mastery(fast, "curl")
        book = self.PL.Book(players)
        self.PL._camp_gain(book, [slow, fast], ["curl", "dig", "out", "flood"], 1.0)
        gain_slow = (book.get(slow, "curl") - b_slow) / (100 - b_slow)
        gain_fast = (book.get(fast, "curl") - b_fast) / (100 - b_fast)
        self.assertGreater(gain_fast, gain_slow)
        wide = self.PL.Book(players)
        self.PL._camp_gain(wide, [slow, fast], self.PL.OFF_PLAYS[:12], 1.0)
        self.assertGreater(book.get(fast, "curl"), wide.get(fast, "curl"))

    def test_week_practice_and_match_snaps(self):
        os.makedirs("Games/2030/GameLogs")
        players = self.PL.offense_players()
        pid = str(players.loc[players["team"] == "Patriots", "player_id"].iloc[0])
        events = [{"type": "pass", "situation": {"offense": "Patriots"}, "offense_call": {"play": "verticals"},
                   "on_field": {"offense": [pid]}}] * 10
        with open("Games/2030/GameLogs/G1_events.json", "w", encoding="utf-8") as f:
            json.dump(events, f)
        self.PL._write_base({"Patriots": ["inside_center", "short", "slant", "curl"], "Chiefs": ["deep", "post", "draw", "out"]})
        b_vert, b_base, b_other = self.mastery(pid, "verticals"), self.mastery(pid, "slant"), self.mastery(pid, "mesh")
        self.PL.week_update({**self.save, "phase": "season", "mode": "gm_coach"}, 1, ["G1"])
        self.assertGreater(self.mastery(pid, "verticals"), b_vert)          # snaps en match
        self.assertGreater(self.mastery(pid, "slant"), b_base)              # base offense entretenue (pas de feuille)
        self.assertAlmostEqual(self.mastery(pid, "mesh"), b_other, places=3)

    def test_offseason_and_new_team_forget_part_of_the_playbook(self):
        self.PL.run_camp(self.save, ["inside_center", "outside_left", "short", "slant"])
        players = self.PL.offense_players()
        pid = str(players.loc[players["team"] == "Patriots", "player_id"].iloc[0])
        trained, d = self.mastery(pid, "slant"), self.PL.Book(players).default(pid, "slant")          # un jeu : 0
        self.PL.offseason_decay()
        after = self.mastery(pid, "slant")
        learning = float(players.loc[players["player_id"] == pid, "learning"].iloc[0])
        self.assertAlmostEqual(after - d, (trained - d) * self.PL.decay_keep(learning), delta=0.15)     # maîtrises enregistrées au dixième près
        full = pd.read_csv("Rosters/full_roster.csv")
        full.loc[full["player_id"].astype(str) == pid, "Team"] = "Chiefs"            # échangé
        full.to_csv("Rosters/full_roster.csv", index=False)
        book = self.PL.Book(self.PL.offense_players())
        self.assertEqual(self.PL._change_of_team(book), {pid})
        self.assertAlmostEqual(book.get(pid, "slant") - d, (after - d) * self.PL.DECAY_NEW_TEAM, places=1)

    def two_players(self):
        """Un joueur lent et un joueur rapide des Patriots, avec le livre."""
        players = self.PL.offense_players()
        mine = players[players["team"] == "Patriots"].sort_values("learning")
        return self.PL.Book(players), str(mine["player_id"].iloc[0]), str(mine["player_id"].iloc[-1])

    def test_a_play_left_aside_fades_every_week_and_a_practiced_one_holds(self):
        book, slow, fast = self.two_players()
        for pid in (slow, fast):
            book.m[(pid, "slant")] = book.m[(pid, "curl")] = 60.0
            book.learn(pid, "curl", self.PL.WEEK_HOLD)
        book.forget()
        self.assertLess(book.get(slow, "slant"), book.get(fast, "slant"))            # un joueur lent oublie plus vite
        self.assertLess(book.get(fast, "slant"), 60.0)
        self.assertGreater(book.get(slow, "curl"), 60.0)                             # répété : rien ne se perd
        before = book.get(fast, "curl")
        book.forget()                                                                # semaine suivante, sans le répéter
        self.assertLess(book.get(fast, "curl"), before)

    def test_learning_sets_how_many_plays_a_player_keeps(self):
        self.assertLess(KN.play_volume(45), KN.play_volume(62))
        self.assertLess(KN.play_volume(62), KN.play_volume(90))
        book, slow, fast = self.two_players()
        plays = list(dict.fromkeys(KN.concept_key(p) for p in self.PL.OFF_PLAYS))[:14]
        for _ in range(40):                                                          # les deux répètent 14 jeux à fond, au même rythme
            for pid in (slow, fast):
                for p in plays:
                    book.learn(pid, p, 0.1)
            book.forget()
        held = {pid: sum(book.get(pid, p) for p in plays) / 100.0 for pid in (slow, fast)}
        self.assertGreater(held[fast], held[slow] + 1.0)
        room = KN.play_volume(book._career[slow][1])
        self.assertLess(held[slow], room + 4.0)                                      # le joueur lent reste près de sa capacité, malgré le travail

    def test_overload_drops_the_least_practiced_plays_first(self):
        book, slow, _fast = self.two_players()
        plays = list(dict.fromkeys(KN.concept_key(p) for p in self.PL.OFF_PLAYS))[:16]
        for p in plays:
            book.m[(slow, p)] = 90.0
        for p in plays[:4]:
            book.learn(slow, p, 0.05)
        book.forget()
        self.assertGreater(min(book.get(slow, p) for p in plays[:4]), max(book.get(slow, p) for p in plays[4:]))

    def test_day_by_day_practice_counts_as_work_at_the_end_of_the_week(self):
        """Les séances appliquées jour par jour (un livre chargé à chaque fois) protègent encore les jeux à la fin de la semaine."""
        PL, (book, _slow, fast) = self.PL, self.two_players()
        PL._write_base({"Patriots": ["slant"], "Chiefs": ["deep"]})
        PL.apply_day_activities(self.save, book, ["plays:slant,curl"])
        self.assertFalse(book.worked)
        self.assertIn("slant", self.save["day_training"]["worked"])
        later = PL.Book(PL.offense_players())
        PL._replay_work(self.save, later)
        self.assertGreater(later.worked[(fast, "slant")], 0.0)
        self.assertNotIn("worked", self.save["day_training"])                         # compté une seule fois

    def test_ai_camps_cover_every_team_and_keep_the_user_camp(self):
        self.PL.run_camp(self.save, ["inside_center", "outside_left", "short", "slant"])
        self.PL.ai_camps(self.save)
        base = self.PL.load_base()
        self.assertEqual(set(base), set(TEAMS))
        self.assertEqual(base["Patriots"], ["inside_left", "outside_left", "short", "slant"])          # un concept se retient d'un seul bloc : inside_center devient le concept inside
        self.assertEqual(len(base["Chiefs"]), 10)
        roster.clear_cache()
        p = roster.load_team("Chiefs").best("QB")
        self.assertTrue(p.mastery and all(KN.mastery_of(p, play) > KN.default_mastery(p.exp, p.a["learning"]) for play in base["Chiefs"]))

    def test_player_sheet_lists_every_play(self):
        players = self.PL.offense_players()
        pid = players.loc[players["team"] == "Patriots", "player_id"].iloc[0]
        rows = self.PL.player_mastery(pid)
        self.assertEqual(len([r for r in rows if not r.get("skill")]), len(self.PL.OFF_PLAYS))
        self.assertIsNone(self.PL.player_mastery("nobody"))


if __name__ == "__main__":
    unittest.main()


class TrainingTradeoff(unittest.TestCase):
    """Arbitrage des entraînements en saison : playbook contre entraînement personnel (Game/training.py)."""

    def frames(self, n=400, age=23):
        from Game import training
        ids = [f"P{i}" for i in range(n)]
        base = {a: 60.0 for a in training.TRAINABLE}
        r = pd.DataFrame([{**base, "position": "WR", "age": age, "drive": 60, "speed": 80.0} for _ in ids], index=ids)
        pot = pd.DataFrame([{**{a: 80.0 for a in training.TRAINABLE}, "speed": 95.0} for _ in ids], index=ids)
        return r, pot, {p: "A" for p in ids[: n // 2]} | {p: "B" for p in ids[n // 2:]}

    def test_personal_training_raises_attributes_toward_the_potential_only(self):
        import numpy as np
        from Game import training
        r, pot, team_of = self.frames()
        new, gains = training.develop(r, pot, team_of, {"A": 0.75, "B": 0.25}, {}, np.random.default_rng(1))
        a = sum(v for p, v in gains.items() if team_of[p] == "A")
        b = sum(v for p, v in gains.items() if team_of[p] == "B")
        self.assertGreater(a, 2 * b)                                     # plus de temps personnel, plus de progrès
        self.assertTrue((new["speed"] == 80.0).all())                    # la vitesse ne s'entraîne pas en semaine
        pot2 = pot.copy()
        for c in training.TRAINABLE:
            pot2[c] = 60.0
        _, none = training.develop(r, pot2, team_of, {"A": 1.0, "B": 1.0}, {}, np.random.default_rng(1))
        self.assertEqual(none, {})                                       # rien au-delà du potentiel

    def test_young_players_progress_more_than_veterans(self):
        import numpy as np
        from Game import training
        young = sum(training.develop(*self.frames(age=22)[:2], self.frames()[2], {"A": .5, "B": .5}, {}, np.random.default_rng(2))[1].values())
        old = sum(training.develop(*self.frames(age=32)[:2], self.frames()[2], {"A": .5, "B": .5}, {}, np.random.default_rng(2))[1].values())
        self.assertGreater(young, 2 * old)

    def test_share_setting(self):
        from Game import training
        save = {"team": "A"}
        old = training.write_save
        training.write_save = lambda s: None
        try:
            training.set_share(save, "playbook")
            self.assertEqual(training.share(save), 75)
            self.assertEqual(training.share(save, "B"), training.DEFAULT_SHARE)
            with self.assertRaises(ValueError):
                training.set_share(save, 140)
        finally:
            training.write_save = old


class SpecialTeamsTraining(unittest.TestCase):
    """Temps d'entraînement des équipes spéciales : préparation qui monte, coût sur le reste, effet en match (Game/training.py)."""

    def setUp(self):
        from Game import training
        self.old_cwd, self.tmp = os.getcwd(), tempfile.mkdtemp()
        os.chdir(self.tmp)
        os.makedirs("Teams")
        self.old_ws, training.write_save = training.write_save, (lambda s: None)

    def tearDown(self):
        from Game import training
        training.write_save = self.old_ws
        os.chdir(self.old_cwd)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_settings_and_cost_on_the_rest_of_practice(self):
        from Game import training
        save = {"team": "A"}
        self.assertEqual(training.time_factor(save), 1.0)
        training.set_st_share(save, "intense")
        self.assertEqual(training.st_share(save), 20)
        self.assertAlmostEqual(training.time_factor(save), (100 - 20 - 10 - training.DEFAULT_NH) / (100 - training.DEFAULT_ST - training.DEFAULT_SIT - training.DEFAULT_NH))       # 20 % ST + 10 % football de situation (part par défaut), contre 10 + 10 par défaut
        self.assertEqual(training.st_share(save, "B"), training.DEFAULT_ST)
        with self.assertRaises(ValueError):
            training.set_st_share(save, 35)

    def test_readiness_rises_with_practice_time(self):
        from Game import training
        save = {"team": "A", "st_practice": 20, "year": 2030}
        for _ in range(17):
            r = training.st_week(save, ["A", "B"], {})
        self.assertGreater(r["A"], 95)
        self.assertAlmostEqual(r["B"], 75, delta=1.0)                     # IA : 10 % du temps
        self.assertEqual(save["st_report"]["readiness"], round(r["A"], 1))
        training.st_offseason()
        self.assertLess(training.load_st_readiness()["A"], r["A"])


class SpecialTeamsInGame(unittest.TestCase):
    def test_better_prepared_special_teams_win_field_position(self):
        import dataclasses
        from FootballEngine import roster
        from FootballEngine.game import simulate_game

        def net(ready):
            tot = n = 0
            for seed in range(8):
                home = dataclasses.replace(roster.load_team("Patriots"), st_ready=ready)
                res = simulate_game(home, roster.load_team("Chiefs"), seed=seed, keep_traces=False)
                for e in res.events:
                    if e.type == "punt" and e.situation.offense == "Patriots":
                        tot += 100 - e.next_situation.yard_line - e.situation.yard_line
                        n += 1
            return tot / max(1, n)
        self.assertGreater(net(100.0), net(45.0))

    def test_onside_kicks(self):
        import random
        from FootballEngine import returns2d as RT, roster
        from FootballEngine.game import Game
        g = Game(roster.load_team("Patriots"), roster.load_team("Chiefs"), seed=1)
        g.quarter, g.clock = 4, 100
        g.score = {"Patriots": 10, "Chiefs": 14}
        self.assertTrue(g._onside_wanted("Patriots"))
        self.assertFalse(g._onside_wanted("Chiefs"))
        g.quarter = 2
        self.assertFalse(g._onside_wanted("Patriots"))
        rate = {}
        for exp in (True, False):
            rng, k = random.Random(5), 0
            for _ in range(300):
                a, b = roster.load_team("Patriots").fresh(), roster.load_team("Chiefs").fresh()
                k += RT.onside_2d(a, b, b.best("K"), rng, expected=exp, record=False).kicking_recovers
            rate[exp] = k / 300
        self.assertLess(rate[True], 0.25)
        self.assertGreater(rate[False], rate[True] + 0.15)

    def test_the_user_is_offered_the_onside_kick_when_trailing(self):
        from FootballEngine import roster
        from FootballEngine.game import simulate_game

        class Always:
            asked = 0

            def onside(self, game, kicking):
                Always.asked += 1
                return True
        ons = []
        for seed in range(2, 14):                       # un match où les Patriots finissent par courir derrière au score (le momentum change les scénarios)
            Always.asked = 0
            res = simulate_game(roster.load_team("Patriots"), roster.load_team("Chiefs"), seed=seed, controllers={"Patriots": Always()})
            ons = [e for e in res.events if "onside" in e.flags]
            if ons:
                break
        self.assertTrue(Always.asked > 0 and Always.asked <= len(ons))      # l'adversaire IA peut tenter lui aussi un onside
        self.assertTrue(all(e.result in ("onside_recovered", "onside_lost") for e in ons))
