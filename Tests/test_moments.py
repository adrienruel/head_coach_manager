"""
Conférences de presse rares et mémoire des journalistes (Game/pressroom.py), rituels (Game/rituals.py), lubie du propriétaire (Game/owner.py), demandes en dialogue (Game/player_scenes.py).
    python -m unittest Tests.test_moments -v
"""
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from Game import memories, moments as M, owner as O, player_scenes as PS, pressroom as P, rituals as R, saturday as S, special_skills as SK, tradeoffs as T  # noqa: E402


class InTemp(unittest.TestCase):
    def setUp(self):
        self.here, self.tmp = os.getcwd(), tempfile.mkdtemp()
        os.chdir(self.tmp)
        for d in ("Players", "Teams", "Coaches", "Rosters", "Games/2030"):
            os.makedirs(d)
        shutil.copy(os.path.join(ROOT, "Teams/team_info.csv"), "Teams/team_info.csv")
        self.save = {"year": 2030, "team": "Bears", "week": 6, "phase": "season", "mode": "gm_coach", "patience": 60.0, "finance": {"popularity": 50.0}}
        self.teams = {**{f"b{i}": "Bears" for i in range(12)}, **{f"j{i}": "Jets" for i in range(3)}}
        self.roster = pd.DataFrame([{"player_id": p, "name": f"DOE  {p.upper()}", "team_name": t, "position": "WR" if i else "QB", "grade": 80 - i, "age": 25, "starter": i < 8, "exp": 3, "leadership": 90 - 3 * i, "sens": 50}
                                    for i, (p, t) in enumerate(self.teams.items())])
        pd.DataFrame({"player_id": list(self.teams), "morale": 60.0, "production": 50.0, "injured_weeks": 0}).to_csv("Players/player_status.csv", index=False)
        self.roster[["player_id", "name", "age"]].to_csv("Players/all_players_ratings.csv", index=False)
        for t in ("Game.moments.write_save", "Game.saturday.write_save", "Game.news.enqueue"):
            self.patch(t)
        self.patch("Game.personas._teams", return_value=self.teams)
        self.patch("Game.season._roster_players", side_effect=lambda s: self.roster.copy())
        self.patch("Game.chemistry._frame", side_effect=lambda p, r: p.copy())
        self.patch("Game.gameweek.upcoming_game", return_value={"opponent": "Jets", "week": 7, "at_home": True})

    def patch(self, target, **kw):
        p = mock.patch(target, **kw)
        self.addCleanup(p.stop)
        return p.start()

    def tearDown(self):
        os.chdir(self.here)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def morale(self, pid):
        return float(pd.read_csv("Players/player_status.csv").set_index("player_id").loc[pid, "morale"])

    def game(self, hs=20, as_=23, home="Bears", away="Jets", **kw):
        return P.on_week(self.save, self.save["week"], pd.DataFrame([{"Home": home, "Away": away, "Home_Score": hs, "Away_Score": as_}]), ["1"], kw.get("events", []), kw.get("playoffs", False))


class Queue(InTemp):
    def held(self, topics=(("heartbreak", {"score": "23-20"}),)):
        P.call(self.save, list(topics), "w6", "Week 6")
        return M.view(self.save)["waiting"][0]

    def test_answer_moves_things_and_is_final(self):
        m = self.held()
        own = next(i for i, o in enumerate(P.SCENES["heartbreak"]["a"]) if o[0] == "own")
        r = M.answer(self.save, m["id"], own)
        self.assertTrue(r["done"] and r["line"])
        self.assertGreater(self.morale("b1"), 60)
        self.assertLess(self.save["patience"], 60)
        self.assertEqual(self.morale("j1"), 60)
        with self.assertRaises(ValueError):
            M.answer(self.save, m["id"], own)
        self.assertEqual(self.save["press_log"][-1]["tone"], "own")

    def test_two_questions_two_journalists(self):
        m = self.held((("rival_loss", {"coach": "Al Roe", "team": "Jets"}), ("incident", {"name": "Bo Doe", "incident": "missed curfew", "player_id": "b2"})))
        self.assertEqual(m["steps"], 2)
        with mock.patch("Game.rivalries.speak", return_value=0) as speak:
            r = M.answer(self.save, m["id"], 0)
        speak.assert_called_once()
        self.assertFalse(r["done"])
        self.assertNotEqual(r["next"]["speaker"], m["speaker"])
        M.answer(self.save, m["id"], 1)                                      # accablé : il s'en souvient, et il coûtera plus cher
        self.assertLess(self.morale("b2"), 55)
        self.assertEqual(P.price_factor(self.save, "b2"), P.CALLED_OUT)
        self.assertEqual(P.said_of({**self.save, "year": 2034}, "b2"), None)

    def test_the_assistant_softens_everything_and_the_press_minds(self):
        m = self.held()
        self.assertIsNotNone(m["delegate"])
        M.delegate(self.save, m["id"])
        self.assertEqual(M.view(self.save)["waiting"], [])
        self.assertLess(abs(self.save["finance"]["popularity"] - 50), 0.3)
        self.assertLess(min(self.save["press"]["mood"].values()), 0)

    def test_next_week_it_is_too_late(self):
        self.held()
        M.expire(self.save)
        self.assertEqual(M.queue(self.save), [])
        P.call(self.save, [("heartbreak", {"score": "23-20"})], "w6", "Week 6")     # la même ne revient pas
        self.assertEqual(M.queue(self.save), [])

    def test_hints_show_gains_and_costs(self):
        m = self.held()
        for o in m["options"]:
            self.assertTrue(any(h["good"] for h in o["hints"]) or any(not h["good"] for h in o["hints"]))
            self.assertTrue(any(not h["good"] for h in o["hints"]))


class Rare(InTemp):
    def trick(self, week=6):
        return [{"id": "t", "year": 2030, "week": week, "kind": "trick", "intensity": 60, "team": "Bears", "opponent": "Jets", "headline": "Bold call: a reverse on fourth down", "detail": "", "people": [{"id": "H", "name": "Al", "position": "HC", "side": "good", "text": ""}]}]

    def test_an_ordinary_week_is_quiet(self):
        self.patch("Game.memories.load", return_value=[])
        self.assertFalse(self.game(31, 10))

    def test_never_two_weeks_in_a_row_and_four_a_season(self):
        load, n = self.patch("Game.memories.load"), 0
        for w in range(1, 19):
            self.save["week"] = w
            load.return_value = self.trick(w)
            got = self.game(24, 20)
            self.assertFalse(got and w > 1 and last == w - 1)
            if got:
                n, last = n + 1, w
            M.expire(self.save)
        self.assertEqual(n, P.MAX_POSTGAME)

    def test_the_question_fits_the_game(self):
        self.patch("Game.memories.load", return_value=self.trick())
        self.game(24, 20)
        m = M.queue(self.save)[0]
        self.assertEqual(m["steps"][0]["topic"], "trick_good")
        self.assertIn("a reverse", m["steps"][0]["text"])

    def test_only_a_starter_makes_the_news(self):
        self.patch("Game.memories.load", return_value=[])
        ev = {"team": "Bears", "name": "DOE  B2", "incident": "missed curfew", "games": 3, "cut": 0}
        self.assertFalse(self.game(31, 10, events=[{**ev, "player_id": "b11"}]))
        self.assertTrue(self.game(31, 10, events=[{**ev, "player_id": "b2"}]))

    def test_off_and_gm_mode(self):
        self.patch("Game.memories.load", return_value=self.trick())
        self.save["pressroom"] = False
        self.assertFalse(self.game(24, 20))
        self.save.update(pressroom=True, mode="gm")
        self.assertFalse(self.game(24, 20))

    def test_draft_question_depends_on_who_was_left(self):
        d = pd.DataFrame([{"player_id": "star", "name": "BIG  Name", "hype": 95.0, "pick": 9, "team": "Jets"}])
        self.patch("Game.hype.load", return_value=d)
        self.assertTrue(P.on_draft(self.save, [{"player_id": "b1", "pick": 5, "round": 1, "team": "Bears"}, {"player_id": "star", "pick": 9, "round": 1, "team": "Jets"}]))
        self.assertIn("Name Big", M.queue(self.save)[0]["steps"][0]["text"])
        self.assertFalse(P.on_draft({**self.save, "moments_done": []}, [{"player_id": "b1", "pick": 40, "round": 2, "team": "Bears"}]))


class Memory(InTemp):
    CTX = {"record": (3, 3, 0)}
    GAME = {"opponent": "Jets", "week": 7}

    def topics(self):
        self.patch("Game.memories.load", return_value=[])
        self.patch("Game.rivalries.coaches", return_value={})
        return {t: f for t, _, f in P.saturday_topics(self.save, self.GAME, self.CTX)}

    def test_a_broken_promise_comes_back_once(self):
        q = {"topic": "opponent_strong", "facts": {"next": "Jets"}, "by": "priya"}
        P.saturday_said(self.save, q, "confident", {"promise": "win", "opp": 1.5}, "We win on Sunday.", 6, "Jets")
        self.assertGreater(self.morale("j0"), 60)                             # l'adversaire l'a lu avant le match
        self.assertNotIn("broken", self.topics())
        P.judge(self.save, 6, False)
        f = self.topics()["broken"]
        self.assertEqual((f["quote"], f["opp"]), ("We win on Sunday.", "Jets"))
        P.saturday_said(self.save, {"topic": "broken", "facts": {**f, "next": "Jets"}, "by": "nora"}, "own", {}, "x", 7, "Jets")
        self.assertNotIn("broken", self.topics())

    def test_a_struggling_starter(self):
        st = pd.read_csv("Players/player_status.csv")
        st.loc[st["player_id"] == "b3", "production"] = 20.0
        st.loc[st["player_id"] == "b11", "production"] = 5.0                  # remplaçant
        st.to_csv("Players/player_status.csv", index=False)
        f = self.topics()["struggling"]
        self.assertEqual(f["player_id"], "b3")
        P.saturday_said(self.save, {"topic": "struggling", "facts": f, "by": "priya"}, "defend", {"player": 5.0}, "He is my starter.", 7, "Jets")
        self.assertEqual(self.morale("b3"), 65)
        self.assertNotIn("struggling", self.topics())
        self.assertEqual(SK.ask_factor(self.save, "b3"), P.DEFENDED)

    def test_the_mood_of_a_journalist_changes_the_echo(self):
        self.assertEqual(P.echo(self.save, "nora", 1.0), 1.0)
        for _ in range(4):
            P._feel(self.save, "nora", -0.7)
        self.assertLess(P.echo(self.save, "nora", 1.0), 1.0)
        self.assertLess(P.echo(self.save, "nora", -1.0), -1.0)
        self.assertEqual(P.mood(self.save, "nora"), "Has stopped believing you")

    def test_saturday_still_works_without_the_press_room(self):
        save = {**self.save, "pressroom": False}
        self.assertEqual(P.saturday_topics(save, self.GAME, self.CTX), [])
        st = {}
        with mock.patch("Game.saturday._topics", return_value=[("expectations", {})]):
            q = S._questions(save, self.GAME, st, {})
        self.assertEqual(q[0]["by"], "")


class Rituals(InTemp):
    def test_captains_vote(self):
        self.save["captains"] = ["b9", "b10", "b11"]
        self.assertTrue(R.on_season_start(self.save))
        self.assertFalse(R.on_season_start(self.save))                        # une fois par an
        m = M.view(self.save)["waiting"][0]
        M.answer(self.save, m["id"], 0)
        self.assertEqual(len(self.save["captains"]), 3)
        self.assertNotIn("b11", self.save["captains"])

    def test_overruling_hurts_the_elected(self):
        self.save["captains"] = ["b9", "b10", "b11"]
        R.on_season_start(self.save)
        first = R.votes(self.save, self.roster[self.roster["team_name"] == "Bears"])[0]
        M.answer(self.save, M.view(self.save)["waiting"][0]["id"], 1)
        self.assertEqual(self.save["captains"], ["b9", "b10", "b11"])
        self.assertLess(self.morale(first), 55)

    def test_rookies(self):
        self.roster.loc[self.roster["player_id"].isin(["b4", "b5"]), "exp"] = 8
        picks = [{"player_id": f"b{i}", "team": "Bears"} for i in (1, 2, 3)]
        self.assertTrue(R.on_rookies(self.save, picks))
        *real, neutral = M.queue(self.save)[0]["steps"][0]["options"]
        self.assertEqual((neutral["tone"], neutral["fx"]), ("neutral", {}))    # le dernier ne change rien
        for o in real:                                                         # chaque choix a son prix
            self.assertTrue(any(h["good"] for h in o["hints"]) and any(not h["good"] for h in o["hints"]))

    def test_last_walk(self):
        self.roster.loc[self.roster["player_id"] == "b2", "age"] = 35
        self.patch("Game.rituals._years_here", return_value={"b2": 5})
        self.patch("Game.rituals.last_home_week", return_value=16)
        self.assertFalse(R.on_week(self.save, 14))
        self.assertTrue(R.on_week(self.save, 15))
        M.answer(self.save, M.view(self.save)["waiting"][0]["id"], 0)
        self.assertEqual(memories.load()[0]["kind"], "ovation")
        self.assertEqual(self.morale("b2"), 72)
        self.save.update(year=2031, moments_done=[])
        self.assertFalse(R.on_week(self.save, 15))                             # une seule fois dans sa carrière

    def test_a_gm_does_not_run_the_locker_room(self):
        self.save["mode"] = "gm"
        self.assertFalse(R.on_season_start(self.save))


class Owner(InTemp):
    def test_introduced_once_per_club(self):
        self.assertIsNone(O.view(self.save))
        O.introduce(self.save)
        O.introduce(self.save)
        self.assertEqual(len(self.save["notices"]), 1)
        w = O.whim(self.save)
        self.assertEqual(w, O.whim(self.save))
        self.assertIn(w, O.WHIMS)

    def test_ranked_against_the_league(self):
        O.introduce(self.save)
        teams = [f"T{i}" for i in range(31)]
        for mine, want in ((100, O.MAX), (-1, -O.MAX)):
            with mock.patch.object(O, "_measure", return_value={"Bears": mine, **{t: i for i, t in enumerate(teams)}}):
                self.assertEqual(O.delta(self.save), want)
        with mock.patch.object(O, "_measure", return_value={}):
            self.assertEqual(O.delta(self.save), 0.0)
        self.assertEqual(O.delta({**self.save, "owner_whim": False}), 0.0)

    def test_a_coach_is_not_judged_on_the_payroll(self):
        for t in ("Bears", "Jets", "Colts", "Rams", "Lions", "Bills"):
            self.assertIn(O.whim({**self.save, "team": t, "mode": "coach"}), ("youth", "show"))


class Scenes(InTemp):
    def test_earn_it_depends_on_the_man(self):
        for drive, sens, case in ((85, 50, "good"), (50, 80, "bad"), (50, 40, "flat")):
            with mock.patch.object(SK, "_person", return_value={}), mock.patch.object(SK, "_traits", return_value={"drive": drive, "sens": sens}):
                self.assertEqual(PS.earn("b1")[0], case)

    def test_every_answer_has_words(self):
        self.assertTrue(PS.opening(self.save, {"player_id": "b1", "week": 3}))
        for a, c in (("promise", ""), ("refuse", ""), ("earn", "good"), ("earn", "flat"), ("earn", "bad")):
            self.assertTrue(PS.reply("b1", a, c))


if __name__ == "__main__":
    unittest.main()
