"""
Compétences spéciales du head coach et du GM, scènes avec les joueurs (Game/special_skills.py).
    python -m unittest Tests.test_special_skills -v
"""
import json
import os
import re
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
from Game import conduct, free_agency as FA, gm, news_series as NS, personas as P, profile, special_skills as K  # noqa: E402

PLAYERS = ["star", "kid", "money", "vet"]
LOYAL = {"money": 15.0}


class InTemp(unittest.TestCase):
    """Une petite ligue : quatre joueurs chez les Bears, coach et GM tenus par l'utilisateur."""

    def setUp(self):
        self.here, self.tmp = os.getcwd(), tempfile.mkdtemp()
        os.chdir(self.tmp)
        for d in ("Players", "Rosters", "Teams", "Coaches"):
            os.makedirs(d)
        shutil.copy(os.path.join(ROOT, "Teams", "team_info.csv"), "Teams")
        names = pd.read_csv("Teams/team_info.csv", sep=";")["Team"].tolist()
        pd.DataFrame({"player_id": PLAYERS, "name": [f"DOE  {p}" for p in PLAYERS], "age": [27, 22, 28, 33], "drive": 60, "position": "WR", "exp": [5, 0, 6, 11], "grade": 80.0}).to_csv("Players/all_players_ratings.csv", index=False)
        pd.DataFrame({"team": names.index("Bears"), "player": PLAYERS, "contract": 1}).to_csv("Rosters/roster_table.csv", index=False)
        pd.DataFrame({"player_id": PLAYERS, "morale": 60.0}).to_csv("Players/player_status.csv", index=False)
        self.save = {"year": 2030, "week": 5, "phase": "season", "team": "Bears", "mode": "gm_coach", "user_gm": {"name": "Me", "negotiation": 55, "trading": 55, "seasons": 0},
                     "skills": {"hc": ["big_brother", "leader", "iron_fist"], "gm": ["smooth_talker", "investigator", "shark"]}}
        for m in (mock.patch.dict(os.environ, {"PERSONAS": "", "SKILLS": "", "NEWS_MODE": "off"}), mock.patch("FootballEngine.knowledge.sensitivity", return_value=50.0),
                  mock.patch("FootballEngine.knowledge.loyalty", side_effect=lambda p: LOYAL.get(p, 60.0)), mock.patch("Game.special_skills.write_save")):
            m.start()
            self.addCleanup(m.stop)

    def tearDown(self):
        os.chdir(self.here)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def morale(self, pid):
        st = pd.read_csv("Players/player_status.csv").set_index("player_id")
        return float(st.loc[pid, "morale"])

    def trouble(self, pid, state="troubled", **more):
        with P.edit() as S:
            S[pid].update(state=state, since=2028, last=2028, why="Bar fight", **more)

    def lucky(self, value):
        return mock.patch("Game.special_skills._u", return_value=value)


class Owning(InTemp):
    def test_one_at_creation_then_experience(self):
        built = profile.build("gm_coach", {"name": "Me", "age": 40, "scheme": "West Coast", "skills": {"hc": "teacher", "gm": "shark"}})
        self.assertEqual(built["skills"], {"hc": ["teacher"], "gm": ["shark"]})
        self.assertEqual(profile.build("coach", {"name": "Me", "age": 40, "scheme": "West Coast", "skills": {"hc": "teacher", "gm": "shark"}})["skills"], {"hc": ["teacher"]})
        with self.assertRaises(ValueError):
            K.at_creation({"hc"}, {"hc": "shark"})
        self.save["skills"] = {"hc": ["teacher"]}
        self.assertEqual((K.choices(self.save, "hc"), len(K.choices(self.save, "gm"))), ([], 3))          # une partie en cours choisit la première quand elle veut
        K.choose(self.save, "gm", "shark")
        with self.assertRaises(ValueError):
            K.choose(self.save, "gm", "investigator")
        self.save["skills"]["xp"] = {"hc": 7}
        K.choose(self.save, "hc", "leader")
        K.choose(self.save, "hc", "iron_fist")
        self.assertEqual(K.choices(self.save, "hc"), [])                                                   # trois au plus

    def test_your_role_decides_what_is_active(self):
        self.assertEqual(len(K.mine(self.save)), 6)
        self.assertEqual(K.mine({**self.save, "mode": "gm"}), self.save["skills"]["gm"])
        self.assertEqual(K.mine({**self.save, "special_skills": False}), [])

    def test_the_league_has_some_too(self):
        attrs = {"team_chemistry": 70, "teaching": 70, "discipline": 70}
        got = [K.of_person(f"C{i}", "hc", attrs) for i in range(2000)]
        self.assertEqual(got, [K.of_person(f"C{i}", "hc", attrs) for i in range(2000)])                      # stable
        self.assertLessEqual(max(map(len, got)), 2)
        self.assertTrue(0.35 < sum(bool(g) for g in got) / 2000 < 0.65)
        clean = sum("big_brother" in K.of_person(f"C{i}", "hc", attrs, True) for i in range(2000)) / 2000
        self.assertGreater(clean, 0.65)                                                                    # un ancien repenti devenu coach
        strict = sum("iron_fist" in K.of_person(f"C{i}", "hc", {**attrs, "discipline": 90}) for i in range(2000)) / 2000
        self.assertGreater(strict, 0.25)

    def test_the_creation_screen_says_the_same_thing(self):
        with open(os.path.join(ROOT, "Game", "ui", "js", "skills.js"), encoding="utf-8") as f:
            js = f.read()
        for k, s in K.SKILLS.items():
            self.assertIn(f'{k}:["{s["icon"]}","{s["name"]}",{json.dumps(s["text"])}]', js)


class BigBrother(InTemp):
    def test_success_only_raises_the_odds(self):
        self.trouble("star")
        with self.lucky(0.0):
            out = K.use(self.save, "big_brother", "star", "listen")
        self.assertTrue(out["ok"])
        self.assertEqual(P.load()["star"]["state"], "troubled")                                            # pas repenti sur-le-champ
        self.assertEqual(self.morale("star"), 64.0)
        self.assertEqual(K.talk_bonus(self.save, P.load()["star"], "Bears", 2030), K.TALK_BONUS)
        self.assertEqual(K.talk_bonus(self.save, P.load()["star"], "Bears", 2031), 0.0)
        with self.assertRaises(ValueError):
            K.use(self.save, "big_brother", "star", "firm")                                                # une fois par saison
        self.save["year"] = 2031
        self.assertTrue(K.scenes(self.save, "star")[0]["options"])

    def test_the_odds_reach_the_end_of_the_season(self):
        ratings = pd.read_csv("Players/all_players_ratings.csv").set_index("player_id")
        now = pd.DataFrame({"rank": [50.0]}, index=["star"])
        def share(talk):
            n = 0
            for i in range(600):
                S = mock.Mock(rows={"star": {"state": "troubled", "since": 2028, "last": 2028, "why": "x", **talk}})
                P._redemption(self.save, S, 2030, ratings, now, random.Random(i))
                n += S.rows["star"]["state"] == "reformed"
            return n / 600
        self.assertAlmostEqual(share({"talk": {"year": 2030, "ok": 1}}) - share({}), K.TALK_BONUS, delta=0.07)

    def test_failure_costs_and_may_leak(self):
        self.trouble("star")
        with self.lucky(0.999):
            out = K.use(self.save, "big_brother", "star", "listen")
        self.assertEqual((out["ok"], out["leaked"], self.morale("star")), (False, False, 52.0))
        facts = {"player": "Joe Doe", "team": "Bears", "change": "leak", "what_he_did": "Bar fight", "year_of_the_incident": 2028, "_pick": 1}
        self.assertIn("Joe Doe", " ".join(NS.portrait_template(facts, None)))
        self.assertIn("leak", NS.PORTRAIT_BRIEF)

    def test_each_approach_has_its_man(self):
        base = {"sens": 50.0, "lead": 52.0, "loyal": 50.0, "age": 25, "drive": 60.0}
        best = lambda **kw: max(K.TALK, key=lambda h: K.talk_chance(h, {**base, **kw}))      # noqa: E731
        self.assertEqual((best(sens=85), best(sens=15), best(lead=85)), ("listen", "firm", "trust"))

    def test_only_for_your_troubled_players(self):
        self.assertIsNone(next((s for s in K.scenes(self.save, "star") or [] if s["skill"] == "big_brother"), None))
        with self.assertRaises(ValueError):
            K.use(self.save, "big_brother", "star", "listen")


class LockerRoom(InTemp):
    def frame(self):
        return pd.DataFrame({"player_id": PLAYERS, "name": PLAYERS, "team_name": "Bears", "position": "WR", "grade": 80.0, "age": 27, "starter": True})

    def test_speech_once_and_only_at_the_bottom(self):
        with mock.patch("Game.season._roster_players", return_value=self.frame()), mock.patch("Game.special_skills._losing", return_value=2):
            with self.assertRaises(ValueError):
                K.use(self.save, "leader", None, "blame")
            K._add_morale(dict.fromkeys(PLAYERS, -25.0))
            self.assertTrue(K.view(self.save)["speech"]["ready"])
            K.use(self.save, "leader", None, "together")
            self.assertTrue(39.0 < self.morale("star") < 48.0)
            K._add_morale(dict.fromkeys(PLAYERS, -20.0))
            with self.assertRaises(ValueError):
                K.use(self.save, "leader", None, "blame")

    def test_iron_fist(self):
        self.assertEqual(K.iron_teams(self.save), {"Bears"})
        with mock.patch("FootballEngine.knowledge.sensitivity", return_value=80.0):
            K.on_week(self.save, 5, self.frame())
        self.assertLess(self.morale("star"), 60.0)
        rng, many = np.random.default_rng(1), pd.DataFrame({"player_id": [f"p{i}" for i in range(30000)], "name": "x", "team_name": ["Bears", "Lions"] * 15000})
        with mock.patch("Game.conduct.character_level", return_value=1), mock.patch("Game.conduct.release_after_incidents", return_value=[]), mock.patch("Game.conduct.tip_off"):
            events = conduct.week_update(self.save, 5, many, rng)
        n = {t: sum(e["team"] == t for e in events) for t in ("Bears", "Lions")}
        self.assertTrue(0.5 < n["Bears"] / n["Lions"] < 0.92, n)


class Contracts(InTemp):
    def test_a_promise_is_worth_money(self):
        full = gm.user_negotiation_factor(self.save, "money")
        with self.lucky(0.0):
            self.assertTrue(K.use(self.save, "smooth_talker", "money", "starter")["ok"])
            self.assertFalse(K.use(self.save, "smooth_talker", "vet", "starter")["ok"])                     # l'argent n'est pas ce qui le décide
        self.assertAlmostEqual(gm.user_negotiation_factor(self.save, "money"), K.CHARM_FACTOR * full)
        self.assertEqual(gm.user_negotiation_factor(self.save, "vet"), full)
        self.assertEqual(list(self.save["charmed"]), ["money"])
        with self.assertRaises(ValueError):
            K.use(self.save, "smooth_talker", "money", "winner")

    def test_at_equal_offers_he_picks_you(self):
        def winner(charm):
            p = [{"player_id": "x", "position": "WR", "age": 27, "market": 10e6, "asking": 8e6, "true_grade": 80}]
            st = {"Lions": {"cap_room": 90e6, "size": 40, "counts": {}, "thresholds": {}, "minimum": {}, "starters": {}, "grades": {"x": 85.0}}}
            with mock.patch("Game.free_agency.team_valuation", return_value=10.4e6), mock.patch("Game.signing.bid_factor", return_value=1.0), mock.patch.object(FA, "ATTENTION", 1.0), mock.patch.object(FA, "STAR_ATTENTION", 1.0):
                r = FA.resolve_week(p, st, {"x": {"max": 10e6, "years": 3, "charm": charm}}, 1, np.random.default_rng(0), "Bears")
            return r["signings"][0]["team"]
        self.assertEqual((winner(1.0), winner(1 / K.CHARM_FACTOR)), ("Lions", "Bears"))

    def test_promises_are_judged(self):
        self.save["charmed"] = {"money": {"promise": "starter", "year": 2030, "name": "Joe", "late": False}, "vet": {"promise": "winner", "year": 2030, "name": "Bob", "late": False},
                                "gone": {"promise": "starter", "year": 2030, "name": "Z", "late": False}, "star": {"promise": "winner", "year": 2030, "name": "Late", "late": True}}
        K._judge_promises(self.save, {"money"}, wins=7)
        self.assertEqual((self.morale("money"), self.morale("vet")), (68.0, 40.0))
        self.assertEqual((self.save["broken_words"], list(self.save["charmed"])), (1, ["star"]))
        self.assertLess(K.charm_chance({"sens": 50}, 55, 1), K.charm_chance({"sens": 50}, 55, 0))             # la parole ne vaut plus pareil

    def test_the_investigator_is_right_four_times_out_of_five(self):
        right = 0
        with mock.patch("Game.conduct.character_level", return_value=3):
            for i in range(400):
                self.save["skill_used"] = {}
                right += "trouble" in K._probe(self.save, f"p{i}", "character")["effect"]
        self.assertAlmostEqual(right / 400, K.PROBE_TRUE, delta=0.07)
        self.save["skill_used"] = {}
        for i in range(K.PROBES):
            K.use(self.save, "investigator", f"p{i}", "character")
        with self.assertRaises(ValueError):
            K.use(self.save, "investigator", "other", "character")

    def test_the_shark_wears_out(self):
        base, seen = 55.0, []
        for _ in range(7):
            seen.append(gm.user_trading_skill(self.save) - base)
            K.on_trade(self.save)
        self.assertEqual((seen[0], seen[1], seen[-1]), (K.SHARK_SKILL, K.SHARK_SKILL - K.SHARK_WEAR, K.SHARK_FLOOR))
        self.save["year"] = 2031
        self.assertEqual(gm.user_trading_skill(self.save) - base, K.SHARK_SKILL)


class Teaching(InTemp):
    def test_a_lesson(self):
        from Game import playbook_learning as PL
        self.save["skills"]["hc"] = ["teacher"]
        people = pd.DataFrame({"player_id": PLAYERS, "team": "Bears", "position": "WR", "exp": [5, 0, 6, 11], "learning": 60.0})
        with mock.patch.object(PL, "all_players", return_value=people), mock.patch.object(PL, "user_week_plays", return_value=["slant", "mesh"]):
            book = PL.Book(people)
            before = book.get("kid", "slant")
            K.use(self.save, "teacher", "kid", "go")
            self.assertGreater(PL.Book(people).get("kid", "slant"), before + 2)
            self.assertEqual(PL.Book(people).get("star", "slant"), PL.Book(people).default("star", "slant"))
            with self.assertRaises(ValueError):
                K.use(self.save, "teacher", "kid", "go")                                                   # une par semaine
        self.assertEqual(self.save["lesson_debt"], 1)
        with self.assertRaises(ValueError):
            K._lesson(self.save, "vet", "go")


class Everything(InTemp):
    def test_season_end_opens_new_skills(self):
        self.save["skills"] = {"hc": ["big_brother"], "gm": ["shark"], "xp": {"hc": 0, "gm": 2}}
        with mock.patch("Game.personas._grades", return_value=(pd.DataFrame(columns=["starter"]),) * 3):
            K.on_season_end(self.save, 12, champion=True)
        self.assertEqual(self.save["skills"]["xp"], {"hc": 3, "gm": 5})
        self.assertEqual(len(self.save["notices"]), 2)

    def test_off_means_off(self):
        self.trouble("star", talk={"year": 2030, "ok": 1})
        off = {**self.save, "special_skills": False, "charmed": {"money": {}}}
        self.assertEqual((K.scenes(off, "star"), K.view(off), K.iron_teams(off), K.ask_factor(off, "money"), K.shark_edge(off)), (None, {"on": False}, set(), 1.0, 0.0))
        self.assertEqual(K.talk_bonus(off, P.load()["star"], "Bears", 2030), 0.0)
        with self.assertRaises(ValueError):
            K.use(off, "big_brother", "star", "listen")

    def test_every_scene_has_its_words(self):
        self.assertEqual(set(K.TALK_LINES), {(h, ok) for h in K.TALK for ok in (True, False)})
        self.assertEqual(set(K.SPEECH_LINES), set(K.SPEECH))
        words = [x for v in list(K.TALK_LINES.values()) + list(K.SPEECH_LINES.values()) + list(K.CHARM_LINES.values()) for x in v] + K.LESSON_LINES
        self.assertEqual(len(words), len(set(words)))
        self.assertFalse([w for w in words if re.search(r"[{}]|—", w)])


if __name__ == "__main__":
    unittest.main()
