"""
Réputations (Game/personas.py) : tags, rachat et rechute, surnoms.
    python -m unittest Tests.test_personas -v
"""
import json
import os
import random
import shutil
import sys
import tempfile
import unittest
from unittest import mock

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from Game import conduct, hall_of_fame as HOF, make_base, memories, news_series as NS, nicknames, personas as P, presets  # noqa: E402

TRAITS = {"cold": (70.0, 85.0), "warm": (70.0, 15.0), "metro": (95.0, 50.0), "wild": (40.0, 50.0), "plain": (68.0, 50.0)}
IDS = list(TRAITS)


def late(kind, result="", good=True, down=1, quarter=4, clock=60, score=(20, 17), **players):
    return {"type": kind, "result": result, "touchdown": False, "first_down": good, "situation": {"quarter": quarter, "clock": clock, "down": down, "score": dict(zip("AB", score))},
            "players": {k: {"id": v, "name": v} for k, v in players.items()}}


class InTemp(unittest.TestCase):
    def setUp(self):
        self.here, self.tmp = os.getcwd(), tempfile.mkdtemp()
        os.chdir(self.tmp)
        for d in ("Players", "Rosters", "Teams", "Coaches", "Draft"):
            os.makedirs(d)
        shutil.copy(os.path.join(ROOT, "Teams", "team_info.csv"), "Teams")
        self.save = {"year": 2030, "week": 5, "phase": "season", "team": "Bears"}
        for m in (mock.patch.dict(os.environ, {"PERSONAS": "", "NEWS_MODE": "off"}), mock.patch("FootballEngine.knowledge.hidden_traits", side_effect=lambda p, o=None: TRAITS.get(p, (68.0, 50.0))),
                  mock.patch("FootballEngine.knowledge.sensitivity", return_value=50.0)):
            m.start()
            self.addCleanup(m.stop)

    def tearDown(self):
        os.chdir(self.here)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def players(self, ids=IDS, team="Bears"):
        return pd.DataFrame({"player_id": ids, "name": [f"DOE  {i}" for i in ids], "team_name": team, "position": "WR", "grade": 80.0, "starter": True, "exp": 3})

    def week(self, logs=(), injuries=(), incidents=(), week=5):
        P.on_week(self.save, week, self.players(), list(injuries), list(incidents), list(logs))

    def ids(self, pid):
        return [t["id"] for t in P.tags_of(pid, None)]


class Tags(InTemp):
    def test_an_old_save_only_knows_who_was_suspended(self):
        self.assertEqual((P.load(), P.tags_of("cold"), P.nickname("cold")), ({}, [], None))
        pd.DataFrame([{"year": 2029, "week": 3, "player_id": "plain", "name": "X", "team": "Bears", "level": 2, "incident": "Bar fight", "games": 2, "fine": 0, "cut": 0},
                      {"year": 2029, "week": 3, "player_id": "wild", "name": "Y", "team": "Bears", "level": 1, "incident": "Late", "games": 1, "fine": 0, "cut": 0}]).to_csv(conduct.LOG_PATH, index=False)
        self.week()
        self.assertEqual((self.ids("plain"), self.ids("wild")), (["troubled"], []))

    def test_late_plays_only_count_in_close_finishes(self):
        got = P.late_plays([late("pass", qb="q", target="w"), late("field_goal", "missed", kicker="k"), late("run", "fumble", carrier="r", tackler="d"),
                            late("run", carrier="x", clock=400), late("run", carrier="x", quarter=3), late("run", carrier="x", score=(30, 10)), late("run", good=False, carrier="x"),
                            late("run", good=False, down=4, carrier="y")])
        self.assertEqual(got, {"q": [1, 0], "w": [1, 0], "k": [0, 2], "r": [0, 2], "d": [2, 0], "y": [0, 2]})

    def test_a_hidden_trait_is_not_enough(self):
        self.week([[late("run", carrier="cold")]])
        self.assertEqual(self.ids("cold"), [])
        self.week([[late("run", carrier="cold")] * 6, [late("run", carrier="plain")] * 9, [late("run", "fumble", carrier="warm")] * 3])
        self.assertEqual((self.ids("cold"), self.ids("plain"), self.ids("warm")), (["clutch"], [], ["shrinks"]))

    def season(self, year, **grades):
        self.save["year"] = year
        g = HOF._history()
        new = pd.DataFrame([{"player_id": p, "year": year, "team": "Bears", "position": "WR", "grade": v, "rank": 12, "starter": True} for p, v in grades.items()])
        pd.concat([g, new] if len(g) else [new]).to_csv(HOF.GRADES, index=False)
        pd.DataFrame({"player_id": IDS, "name": [f"DOE  {i.capitalize()}" for i in IDS], "position": "WR", "age": 27, "drive": [60, 60, 60, 60, 60]}).to_csv("Players/all_players_ratings.csv", index=False)
        P.on_season_end(self.save, random.Random(1))

    def test_a_full_season_shows_who_is_steady(self):
        self.week(injuries=[{"player_id": "wild", "weeks": 5}])
        self.season(2030, metro=80, wild=80, plain=80)
        self.assertEqual((self.ids("metro"), self.ids("wild"), self.ids("plain")), (["metronome"], [], []))        # wild a manqué 5 matchs
        self.season(2031, metro=80, wild=80)
        self.assertEqual(self.ids("wild"), ["streaky"])

    def test_a_long_injury_then_a_comeback_which_fades(self):
        self.season(2029, plain=84)
        self.save["year"] = 2030
        self.week(injuries=[{"player_id": "plain", "weeks": 11}])
        self.season(2031, plain=84)
        self.assertEqual(self.ids("plain"), ["comeback"])
        self.assertIn(P.nickname("plain"), nicknames.EARNED["comeback"])
        self.season(2033, plain=84)
        self.assertEqual(self.ids("plain"), [])
        self.assertIsNotNone(P.nickname("plain"))                                       # le tag s'efface, le surnom reste

    def test_three_injuries_in_three_years(self):
        for y in (2028, 2029, 2030):
            self.save["year"] = y
            self.week(injuries=[{"player_id": "plain", "weeks": 3}, {"player_id": "metro", "weeks": 1}])
        self.season(2030, plain=80, metro=80)
        self.assertEqual((self.ids("plain"), "glass" in self.ids("metro")), (["glass"], False))

    def test_two_tags_at_most_and_conduct_first(self):
        with P.edit() as S:
            S["plain"].update(state="reformed", since=2029, last=2028, tags=[{"id": k, "year": 2029, "why": "x"} for k in ("thin", "worker", "clutch")])
        self.assertEqual([t["id"] for t in P.tags_of("plain")], ["reformed", "clutch"])


class Redemption(InTemp):
    def setUp(self):
        super().setUp()
        names = pd.read_csv("Teams/team_info.csv", sep=";")["Team"].tolist()
        pd.DataFrame({"team": names.index("Bears"), "player": IDS, "contract": 2}).to_csv("Rosters/roster_table.csv", index=False)

    EVENT = {"player_id": "plain", "name": "DOE  Plain", "team": "Bears", "level": 2, "incident": "Bar fight", "games": 2}

    def end(self, year, roll):
        self.save["year"] = year
        pd.DataFrame({"player_id": IDS, "name": "DOE  Joe", "position": "WR", "age": 30, "drive": 60}).to_csv("Players/all_players_ratings.csv", index=False)
        P.on_season_end(self.save, mock.Mock(random=mock.Mock(return_value=roll)))

    def state(self):
        return P.load()["plain"]["state"]

    def test_the_whole_road(self):
        self.week(incidents=[self.EVENT])
        self.end(2030, 0.0)
        self.assertEqual(self.state(), "troubled")                                       # la saison de l'incident ne compte pas
        self.end(2031, 0.99)
        self.assertEqual(self.state(), "troubled")                                       # le tirage a dit non
        self.end(2032, 0.0)
        self.assertEqual(self.state(), "reformed")
        self.assertIn("turned the page", self.save["notices"][-1]["text"])
        self.assertLess(P.risks(self.save)["plain"], 1.0)
        self.save["year"] = 2033
        self.week(incidents=[self.EVENT])
        self.assertEqual((self.state(), P.load()["plain"]["falls"]), ("relapsed", 1))
        self.assertGreater(P.risks(self.save)["plain"], 1.0)
        self.end(2034, 0.0)
        for y in (2035, 2036):
            self.end(y, 0.5)
        self.assertEqual(self.state(), "settled")
        self.assertLess(P.risks(self.save)["plain"], 0.2)

    def test_what_helps(self):
        self.assertGreater(P.reform_chance(31), P.reform_chance(23))
        self.assertGreater(P.reform_chance(26, lead=95, discipline=85), P.reform_chance(26, lead=40, discipline=40))
        self.assertAlmostEqual(P.reform_chance(26, falls=1), P.reform_chance(26) / 2)

    def test_the_risk_is_halved_on_average_and_capped_after_falls(self):
        self.assertAlmostEqual(np.mean([P.risk({"state": "reformed", "sincere": s}) for s in np.linspace(0, 1, 11)]), 0.5)
        self.assertEqual(P.risk({"state": "relapsed", "falls": 9}), P.RELAPSE_CAP)
        self.assertEqual(P.risk({}), 1.0)

    def test_fewer_incidents_for_a_reformed_player(self):
        crowd = [f"p{i}" for i in range(3000)]
        players = pd.DataFrame({"player_id": crowd, "name": "X", "team_name": "Bears"})
        with mock.patch.object(conduct, "character_level", return_value=3), mock.patch.object(conduct, "tip_off"):
            before = len(conduct.week_update({"year": 2030}, 1, players, np.random.default_rng(3)))
            with P.edit() as S:
                for p in crowd:
                    S[p].update(state="settled", since=2030)
            after = len(conduct.week_update({"year": 2030}, 2, players[["player_id", "name", "team_name"]], np.random.default_rng(3)))
            off = len(conduct.week_update({"year": 2030, "personas": False}, 3, players, np.random.default_rng(3)))
        self.assertLess(after, before / 3)
        self.assertGreater(off, before / 2)

    def test_every_article_stands_without_a_model(self):
        for state in ("reformed", "relapsed", "settled"):
            for k in range(4):
                f = NS.portrait_facts(self.save, {"player_id": "plain", "name": "Joe Doe" + "x" * k, "team": "Bears", "state": state, "why": "Bar fight", "last": 2028, "falls": 1})
                title, body = NS.portrait_template(f, {})
                self.assertTrue(title and "bar fight" in body and "Doe" in body, body)


class Nicknames(InTemp):
    def rosters(self, mine=("plain",), others=("metro",)):
        names = pd.read_csv("Teams/team_info.csv", sep=";")["Team"].tolist()
        pd.DataFrame([{"team": names.index("Bears"), "player": p, "contract": 2} for p in mine] + [{"team": (names.index("Bears") + 1) % 32, "player": p, "contract": 1} for p in others]).to_csv("Rosters/roster_table.csv", index=False)

    def test_about_one_prospect_in_ten_and_no_double(self):
        pd.DataFrame([{"player_id": f"n{i}", "name": f"DOE  Al{i}", "position": p} for i, p in enumerate(["QB", "WR", "OL", "DL", "S"] * 200)]).to_csv("Draft/all_prospects_ratings.csv", index=False)
        with P.edit() as S:
            S["n3"].update(nick="Old Ghost Name", tags=[{"id": "thin", "year": 2020, "why": ""}])          # identifiant qui resservait
        n = P.on_class(self.save)
        nicks = [d["nick"] for d in P.load().values()]
        self.assertTrue(60 < n < 145 and len(set(nicks)) == len(nicks) == n)
        self.assertNotIn("Old Ghost Name", nicks)

    def test_heroes_earn_theirs_once(self):
        self.rosters()
        hero = {"id": "plain", "name": "Joe Doe", "position": "K", "team": "Bears", "side": "good", "text": "Kicked the winner"}
        coach = {"id": "C1", "name": "Al Boss", "position": "HC", "team": "Bears", "side": "good", "text": "Called it"}
        with P.edit() as S:
            S["plain"].update(nick="Metro", nick_from="arrival")
        P.on_memories(self.save, [{"kind": "playoff", "headline": "h", "people": [hero, coach]}])
        first = P.nickname("plain")
        self.assertIn(first, nicknames.EARNED["playoff"])                                # il remplace celui d'arrivée
        self.assertIsNone(P.nickname("C1"))
        P.on_memories(self.save, [{"kind": "trick", "headline": "h", "people": [hero, coach]}])
        self.assertEqual(P.nickname("plain"), first)
        self.assertIn(P.nickname("C1"), nicknames.EARNED["coach"])
        P.on_memories(self.save, [{"kind": "trick", "headline": "h", "people": [{**hero, "id": "warm", "side": "bad"}]}])
        self.assertIsNone(P.nickname("warm"))

    def test_you_name_your_own_players_only(self):
        self.rosters()
        self.assertEqual(P.rename(self.save, "plain", '  The  "Wall-E" ')["nickname"], "The Wall-E")
        with P.edit() as S:
            S["metro"].update(nick="Zigzag", nick_from="arrival")
        for pid, text in (("metro", "Bob"), ("plain", "zigzag"), ("plain", "x" * 25), ("plain", "<b>hey</b>")):
            with self.assertRaises(ValueError):
                P.rename(self.save, pid, text)
        self.assertIsNone(P.rename(self.save, "plain", "")["nickname"])
        self.assertIsNone(P.nickname("plain"))

    def test_the_lists(self):
        every = [n for v in nicknames.ARRIVAL.values() for n in v.split("|")] + [n for v in nicknames.EARNED.values() for n in v]
        self.assertEqual(len(every), len(set(every)))
        self.assertTrue(all(nicknames.clean(n) == n for n in every))


class Settings(InTemp):
    def test_switched_off_nothing_is_written(self):
        self.save["personas"] = False
        self.week([[late("run", carrier="cold")] * 9], incidents=[Redemption.EVENT])
        P.on_memories(self.save, [{"kind": "playoff", "headline": "h", "people": []}])
        self.assertFalse(os.path.exists(P.PATH))
        self.assertEqual(P.risks(self.save), {})

    def test_it_belongs_to_the_save(self):
        self.assertIn(P.PATH, presets.STATE_FILES)
        self.assertIn(P.PATH, make_base.STATE_AND_RECORDS)

    def test_scouts_only_hint_and_sometimes_miss(self):
        said = [(P.hint("cold", f"T{i}", 2030) or {}).get("label") for i in range(400)]
        self.assertAlmostEqual(said.count("Ice in his veins") / 400, 0.75, delta=0.08)
        self.assertGreater([(P.hint("nobody", f"T{i}", 2030)) for i in range(200)].count(None), 100)

    def test_the_file_is_readable(self):
        with P.edit() as S:
            S["a"].update(good=2)
            S["b"]
        df = pd.read_csv(P.PATH)
        self.assertEqual([json.loads(d) for d in df["data"]], [{"good": 2}])
        self.assertTrue(memories.safe(P.view, "a"))


if __name__ == "__main__":
    unittest.main()
