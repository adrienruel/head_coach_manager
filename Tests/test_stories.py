"""
Histoires (Game/stories.py, Game/story_texts.py) : chapitres tirés de faits réels, visites, fins ; et fiches des 300 personnages (Draft/legends.csv).
    python -m unittest Tests.test_stories -v
"""
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from unittest import mock

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from Draft import legends as L  # noqa: E402
from Game import moments, stories as X, story_texts as T, tradeoffs  # noqa: E402

A, B = "dario-vance", "whit-calloway"                         # deux rivaux


class Texts(unittest.TestCase):
    def test_three_hundred_sound_cards(self):
        self.assertEqual(L.problems(), [])
        self.assertEqual(len(L.cards()), 300)
        arcs = L.cards()["arc"].value_counts()
        self.assertEqual(set(arcs.index), set(T.ARCS) - {"heir"})
        self.assertGreaterEqual(arcs.min(), 10)
        self.assertEqual(L.cards()["story"].nunique(), 300)

    def test_every_word_is_replaced(self):
        """Aucune accolade ne reste, dans aucun texte, quel que soit le personnage."""
        d = {**X._new("P1", "Ann Bee", "QB", "duel", "Jets", "a volleyball, signed", "his sister, who sings", ""), "other": "Cy Dee"}
        every = [t for a in T.ARCS.values() for v in a.values() for t in (v if isinstance(v, list) else [v])] + [t for v in T.STAGES.values() for t in v[0] + v[1]]
        for place, text, options, neutral in T.SCENES.values():
            every += [place, text, *neutral] + [t for o in options for t in (o[1], o[3], o[5])]
        for t in every:
            out = X._fill(t, d)
            self.assertNotRegex(out, r"[{}]", t)
            self.assertNotIn("\u2014", t)
            self.assertNotIn(", signed", out)
        self.assertEqual(X._fill("{T} and {w}", d), "The volleyball and his sister")

    def test_every_arc_can_be_told_to_the_end(self):
        for k, a in T.ARCS.items():
            for stage in ("breakout", "stall", "title", "great", "good", "short"):
                self.assertTrue(a[stage], (k, stage))
            self.assertIn(k, T.SCENES)
        self.assertEqual({k for k in T.SCENES if k.startswith("turn_")}, {"turn_hurt", "turn_stall", "turn_breakout", "turn_moved"})

    def test_every_answer_has_a_price(self):
        for k, (_, _, options, _) in T.SCENES.items():
            self.assertEqual(tradeoffs.problems(k, [(t, fx) for t, _, fx, *_ in options] + [(tradeoffs.NEUTRAL, {})]), [])


class Life(unittest.TestCase):
    """Deux rivaux dans deux équipes : P1 (Jets, la vôtre) et P2 (Bears)."""

    def setUp(self):
        self.cwd, self.tmp = os.getcwd(), tempfile.TemporaryDirectory()
        os.chdir(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(os.chdir, self.cwd)
        for d in ("Game", "Players", "Rosters", "Draft", "Teams", "Coaches"):
            os.makedirs(d)
        shutil.copy(os.path.join(ROOT, "Teams", "team_info.csv"), "Teams/team_info.csv")
        pd.DataFrame({"player_id": ["P1", "P2", "P3"], "name": ["VANCE  Dario", "CALLOWAY  Whit", "SMITH  Al"], "position": "QB", "age": [22, 23, 27], "exp": [0, 0, 4]}).to_csv("Players/all_players_ratings.csv", index=False)
        pd.DataFrame({"legend_id": [A, B], "draft_year": 2030, "player_id": ["P1", "P2"]}).to_csv(L.SEEN_PATH, index=False)
        self.teams = {"P1": "Jets", "P2": "Bears", "P3": "Jets"}
        self.save = {"team": "Jets", "year": 2030, "week": 0, "mode": "gm_coach", "phase": "season", "news": {"mode": "off"},
                     "draft": {"picks": [{"player_id": "P1", "pick": 1, "round": 1, "team": "Jets"}, {"player_id": "P2", "pick": 130, "round": 4, "team": "Bears"}, {"player_id": "P3", "pick": 200, "round": 6, "team": "Jets"}]}}
        for p in (mock.patch("Game.personas._teams", lambda: dict(self.teams)), mock.patch("Game.special_skills._add_morale"), mock.patch("Game.delegation.is_delegated", return_value=False),
                  mock.patch.object(moments, "write_save", lambda s: None)):
            p.start()
            self.addCleanup(p.stop)

    def week(self, n, rows=(), injuries=(), playoffs=False):
        self.save["week"] = n
        X.on_week(self.save, n, None, list(injuries), pd.DataFrame(list(rows), columns=["Home", "Away", "Home_Score", "Away_Score"]), playoffs)

    def end(self, grades, champion=None, awards=None):
        """grades : {joueur: (note, rang, titulaire)}."""
        g = pd.DataFrame([{"player_id": p, "year": self.save["year"], "team": self.teams[p], "position": "QB", "grade": v[0], "rank": v[1], "starter": v[2]} for p, v in grades.items()])
        with mock.patch("Game.hall_of_fame._history", return_value=g), mock.patch("Game.hall_of_fame.pro_bowl_mask", lambda x: pd.Series(False, index=x.index)):
            X.on_season_end(self.save, awards, champion)

    def stages(self, pid):
        return [c["stage"] for c in X.load()[pid]["chapters"]]

    def test_draft_opens_a_story_for_the_known_names_only(self):
        X.on_draft(self.save)
        S = X.load()
        self.assertEqual(set(S), {"P1", "P2"})
        self.assertEqual((self.stages("P1"), self.stages("P2")), (["high"], ["low"]))
        self.assertIn("first pick of the draft", S["P1"]["chapters"][0]["fact"])
        self.assertEqual((S["P1"]["other"], S["P1"]["other_id"]), ("Whit Calloway", "P2"))
        self.assertTrue(any("Dario Vance" in n["text"] for n in self.save["notices"]))             # le vôtre vous est raconté
        self.assertFalse(any("Whit Calloway," in n["text"] for n in self.save["notices"]))

    def test_undrafted_and_older_games(self):
        self.save["draft"]["picks"] = []
        X.on_draft(self.save)
        X.on_season_start(self.save)
        self.assertEqual(self.stages("P1"), ["low"])
        os.remove(X.PATH)
        self.save["year"] = 2034                                                                 # partie commencée avant les histoires
        X.on_season_start(self.save)
        self.assertEqual(self.stages("P1"), ["arrive"])
        self.assertEqual(X.load()["P1"]["seasons"], 4)

    def test_rivals_meet_once_then_only_in_january(self):
        X.on_draft(self.save)
        self.week(4, [("Jets", "Bears", 24, 17)])
        self.assertEqual((self.stages("P1")[-1], self.stages("P2")[-1]), ("duel_won", "duel_lost"))
        self.assertIn("Jets 24, Bears 17", X.load()["P1"]["chapters"][-1]["fact"])
        self.week(12, [("Bears", "Jets", 3, 10)])
        self.assertEqual(len(self.stages("P1")), 2)
        self.week(20, [("Bears", "Jets", 13, 10)], playoffs=True)
        self.assertEqual(self.stages("P1")[-1], "duel_lost")

    def test_injury_then_return(self):
        X.on_draft(self.save)
        pd.DataFrame({"player_id": ["P1"], "injured_weeks": [8.0]}).to_csv("Players/player_status.csv", index=False)
        self.week(2, [("Jets", "Rams", 10, 7)], [{"player_id": "P1", "weeks": 8, "part": "knees"}, {"player_id": "P2", "weeks": 2, "part": "arms"}])
        self.assertEqual((self.stages("P1")[-1], self.stages("P2")), ("hurt", ["low"]))
        self.assertIn("Knee injury", X.load()["P1"]["chapters"][-1]["fact"])
        self.week(5, [("Jets", "Colts", 10, 7)])
        self.assertEqual(self.stages("P1")[-1], "hurt")
        pd.DataFrame({"player_id": ["P1"], "injured_weeks": [0.0]}).to_csv("Players/player_status.csv", index=False)
        self.week(11, [("Jets", "Titans", 21, 7)])
        self.assertEqual(self.stages("P1")[-1], "back")

    def test_season_end_and_the_three_endings(self):
        X.on_draft(self.save)
        self.end({"P1": (88.0, 1, True), "P2": (60.0, 40, False)}, champion="Jets")
        self.assertEqual(set(self.stages("P1")[1:]), {"title", "breakout"})
        self.assertEqual(self.stages("P2")[1:], ["bench"])
        for y in (2031, 2032):
            self.save["year"] = y
            self.end({"P1": (90.0, 1, True), "P2": (60.0, 40, False)})
        self.assertIn("crown", self.stages("P1"))
        self.assertEqual(self.stages("P2")[-1], "stall")
        pd.DataFrame([[2033, "P1", "player", "star", "VANCE  Dario", "QB", 36], [2033, "P2", "player", "list", "CALLOWAY  Whit", "QB", 27]],
                     columns=["year", "id", "kind", "tier", "name", "position", "age"]).to_csv("Players/farewells.csv", index=False)
        self.save["year"] = 2033
        X.on_offseason(self.save)
        S = X.load()
        self.assertEqual((S["P1"]["end"], S["P2"]["end"]), ("great", "short"))
        self.assertIn("1 ring", S["P1"]["chapters"][-1]["fact"])
        n = len(S["P1"]["chapters"])
        X.on_offseason(self.save)
        self.week(3, [("Jets", "Bears", 1, 0)])
        self.assertEqual(len(X.load()["P1"]["chapters"]), n)                                      # un livre refermé ne se rouvre pas
        v = X.view(self.save)
        self.assertEqual((len(v["mine"]), len(v["league"]), len(v["closed"])), (0, 0, 2))

    def test_he_changes_teams_and_joins_his_rival(self):
        X.on_draft(self.save)
        self.teams["P2"] = "Jets"
        self.week(6)
        self.assertEqual(self.stages("P2")[1:], ["moved", "together"])
        self.assertEqual(self.stages("P1")[1:], ["together"])
        self.assertIn("leaves the Bears", X.load()["P2"]["chapters"][1]["fact"])

    def test_he_comes_to_talk_and_remembers(self):
        X.on_draft(self.save)
        self.assertFalse(X.talk(self.save, 1))                                                   # pas dès le premier jour
        self.assertTrue(X.talk(self.save, 3))
        self.assertFalse(X.talk(self.save, 4))
        m = self.save["moments"][0]
        self.assertEqual(m["kind"], "story")
        self.assertEqual(m["steps"][0]["options"][-1]["fx"], {})
        view = moments.view(self.save)["waiting"][0]
        self.assertTrue(all(o["hints"] for o in view["options"]))
        r = moments.answer(self.save, m["id"], 0)
        self.assertTrue(r["done"] and r["line"])
        d = X.load()["P1"]
        self.assertEqual((d["trust"], len(d["said"])), (1, 1))
        self.assertNotRegex(json.dumps(X.view(self.save)), r"\{[a-zA-Z]+\}")
        pd.DataFrame([[2031, "P1", "player", "star", "VANCE  Dario", "QB", 36]], columns=["year", "id", "kind", "tier", "name", "position", "age"]).to_csv("Players/farewells.csv", index=False)
        self.save["year"] = 2031
        X.on_offseason(self.save)
        self.assertIn(d["said"][0]["text"], X.load()["P1"]["chapters"][-1]["you"])                # et il le raconte à la fin

    def test_a_late_pick_who_becomes_a_star_gets_his_own(self):
        with mock.patch("Game.memories._watch", return_value=[{"kind": "draft", "year": 2027, "key": "P3", "team": "Jets", "data": {"round": 6, "pick": 200}}]):
            X.on_draft(self.save)
            self.end({"P3": (88.0, 1, True)})
        d = X.load()["P3"]
        self.assertEqual((d["arc"], d["legend"], self.stages("P3")), ("doubted", "", ["breakout"]))
        self.assertIn("pick number 200", d["past"])

    def test_it_can_be_turned_off(self):
        self.save["stories"] = False
        X.on_draft(self.save)
        X.on_season_start(self.save)
        self.assertFalse(X.talk(self.save, 5))
        self.assertFalse(os.path.exists(X.PATH))
        self.assertEqual(X.view(self.save)["enabled"], False)
        self.assertIsNone(X.of(self.save, "P1"))

    def test_the_show_and_the_papers(self):
        X.on_draft(self.save)
        self.week(4, [("Jets", "Bears", 24, 17)])
        s = X.of_the_week(self.save, 2030, 4)
        self.assertEqual(s["name"], "Dario Vance")
        self.assertIsNone(X.of_the_week(self.save, 2030, 5))
        from Game import news_characters as N
        d = X.load()["P1"]
        f = N.story_facts(self.save, {"player_id": "P1", "chapter": 1, "story": d})
        title, body = N.story_template(f, {})
        self.assertIn("Vance", title)
        self.assertIn("Jets 24, Bears 17", body)
        self.assertFalse(re.search(r"\{\w+\}", body))


if __name__ == "__main__":
    unittest.main()
