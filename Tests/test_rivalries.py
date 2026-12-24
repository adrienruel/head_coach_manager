"""
Rivalités entre head coachs (Game/rivalries.py).
    python -m unittest Tests.test_rivalries -v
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
from Game import hall_of_fame as HOF, news_characters as NC, news_series as NS, presets, prime_time, rivalries as V  # noqa: E402

TEAMS = {"Bears": "NFC North", "Packers": "NFC North", "Lions": "NFC North", "Jets": "AFC East", "Bills": "AFC East"}


class InTemp(unittest.TestCase):
    def setUp(self):
        self.here, self.tmp = os.getcwd(), tempfile.mkdtemp()
        os.chdir(self.tmp)
        for d in ("Players", "Teams", "Coaches", "Games/2030"):
            os.makedirs(d)
        shutil.copy(os.path.join(ROOT, "Teams/team_info.csv"), "Teams/team_info.csv")
        self.save = {"year": 2030, "team": "Bears", "week": 5}
        self.staff({t: {"HC": f"H-{t}", "OC": f"O-{t}", "QB": f"Q-{t}"} for t in TEAMS})
        self.patches = [mock.patch("Game.news.enqueue"), mock.patch("Coaches.coach_legends.temperament", return_value=46.0), mock.patch("Game.saturday._record_table", return_value={})]
        self.enqueue = self.patches[0].start()
        for p in self.patches[1:]:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        os.chdir(self.here)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def staff(self, who):
        pd.DataFrame([{"Team": t, "Position": p, "Coach": c, "contract": 2, "salary": 1e6} for t, d in who.items() for p, c in d.items()]).to_csv("Coaches/team_coaches.csv", index=False)
        ids = {c for d in who.values() for c in d.values()} | {f"{k}-{t}" for k in "HOQ" for t in TEAMS}
        pd.DataFrame([{"coach_id": c, "name": f"{c.replace('-', '').upper()}  Al"} for c in sorted(ids)]).to_csv("Coaches/coaches.csv", index=False)

    def play(self, home, hs, away, as_, gid="1", week=6, playoffs=False, **over):
        rows = pd.DataFrame([{"Home": home, "Away": away, "Home_Score": hs, "Away_Score": as_}])
        return V.on_games({**self.save, **over}, week, rows, [gid], playoffs)

    def heat(self, a="H-Bears", b="H-Packers"):
        r = V.find(V.load(), a, b)
        return r["heat"] if r else 0.0


class Birth(InTemp):
    def test_one_close_division_game_is_not_a_rivalry(self):
        self.play("Bears", 20, "Packers", 17)
        self.assertGreater(self.heat(), 0)
        self.assertEqual(V.by_teams(self.save), {})

    def test_an_ordinary_game_leaves_nothing(self):
        self.play("Bears", 27, "Jets", 13)
        self.play("Bears", 27, "Packers", 10, "2")
        self.assertEqual(V.load(), [])
        self.assertEqual(len(V.meetings()), 2)                                  # mais le bilan est tenu

    def test_a_close_playoff_exit_is_a_tension_and_the_second_a_rivalry(self):
        self.play("Bears", 20, "Jets", 23, "DR1", 20, True)
        self.assertEqual(V.level(self.heat("H-Bears", "H-Jets")), 1)
        self.save["year"] = 2031
        self.play("Jets", 30, "Bears", 28, "WC1", 19, True, notices=self.save.setdefault("notices", []))
        self.assertGreaterEqual(V.level(self.heat("H-Bears", "H-Jets")), 2)
        self.assertIn("second time", V.load()[0]["episodes"][-1]["text"])
        self.assertTrue(any("rivalry" in n["text"] for n in self.save["notices"]))

    def test_the_former_assistant(self):
        V.on_season_start(self.save)
        self.staff({**{t: {"HC": f"H-{t}", "OC": f"O-{t}", "QB": f"Q-{t}"} for t in TEAMS}, "Jets": {"HC": "O-Bears", "OC": "O-Jets", "QB": "Q-Jets"}, "Bears": {"HC": "H-Bears", "OC": "X", "QB": "Q-Bears"}})
        save = {**self.save, "year": 2031}
        V.on_season_start(save)
        r = V.find(V.load(), "H-Bears", "O-Bears")
        self.assertEqual((r["episodes"][0]["kind"], V.level(r["heat"])), ("pupil", 1))
        V.on_season_start(save)                                                  # rechargement : rien ne se répète
        self.assertEqual(len(V.find(V.load(), "H-Bears", "O-Bears")["episodes"]), 1)

    def test_first_season_of_an_ongoing_game_invents_nothing(self):
        V.on_season_start(self.save)
        self.assertEqual(V.load(), [])

    def test_a_poached_assistant(self):
        V.on_season_start(self.save)
        self.staff({**{t: {"HC": f"H-{t}", "OC": f"O-{t}", "QB": f"Q-{t}"} for t in TEAMS}, "Jets": {"HC": "H-Jets", "OC": "Q-Bears"}, "Bears": {"HC": "H-Bears", "OC": "O-Bears"}})
        V.on_season_start({**self.save, "year": 2031})
        self.assertEqual(V.find(V.load(), "H-Bears", "H-Jets")["episodes"][0]["kind"], "stolen")

    def test_old_rivals_meet_again(self):
        from Coaches import coach_legends as L
        L.register("rocco-bellandi", 2029, "H-Bears")
        L.register("thaddeus-whitlow", 2030, "H-Jets")
        V.on_season_start(self.save)
        self.assertEqual(V.level(self.heat("H-Bears", "H-Jets")), 1)
        self.assertEqual(len(V.load()), 1)


class Life(InTemp):
    def rival(self, a="H-Bears", b="H-Packers", heat=60.0, last=2030):
        rows = V.load() + [{"a": min(a, b), "b": max(a, b), "name_a": min(a, b), "name_b": max(a, b), "heat": heat, "peak": V.level(heat), "since": 2029, "last": last, "episodes": [{"year": last, "week": 3, "kind": "jab", "text": "x", "hot": True}]}]
        V._store(rows)

    def test_it_cools_down_without_news(self):
        self.rival(last=2028)
        V.on_season_start(self.save)
        self.assertLess(self.heat(), 35)
        self.rival("H-Jets", "H-Bills", last=2029)
        self.assertGreater(V._cool(V.load(), 2030)[-1]["heat"], 50)

    def test_retirement_ends_it(self):
        self.rival("H-Bears", "GONE")
        V.on_season_start(self.save)
        self.assertEqual(V.load(), [])

    def test_never_more_than_two_rivals(self):
        self.rival("H-Bears", "H-Packers")
        self.rival("H-Bears", "H-Lions")
        self.play("Bears", 20, "Jets", 23, "SB", 20, True)
        self.play("Bears", 20, "Jets", 23, "SB", 20, True, year=2031)
        self.assertEqual(V.level(self.heat("H-Bears", "H-Jets")), 1)

    def test_words_matter(self):
        self.rival(heat=45.0)
        self.assertEqual(V.speak(self.save, "Packers", V.JAB, "A jab"), 2)
        V.speak(self.save, "Packers", V.RESPECT, "A tribute")
        self.assertEqual(V.level(self.heat()), 1)
        self.assertEqual(V.speak(self.save, "Jets", V.RESPECT, "A tribute"), 0)    # un hommage ne crée pas une rivalité
        self.assertIsNone(V.find(V.load(), "H-Bears", "H-Jets"))

    def test_it_follows_the_man(self):
        self.rival()
        self.staff({"Bears": {"HC": "New"}, "Jets": {"HC": "H-Bears"}, "Packers": {"HC": "H-Packers"}})
        self.assertEqual(V.by_teams(self.save), {frozenset(("Jets", "Packers")): 2})

    def test_effects(self):
        self.rival()
        rows = pd.DataFrame([{"Home": "Bears", "Away": "Packers", "Home_Score": 20, "Away_Score": 23}])
        self.assertEqual(V.stakes(self.save, rows), {"Bears": V.MORALE[2], "Packers": V.MORALE[2]})
        self.play("Bears", 20, "Packers", 23)
        self.assertEqual(V.owner_delta(self.save), V.OWNER_LOSS)
        for i in range(6):
            self.play("Bears", 20, "Packers", 23, f"9{i}")
        self.assertEqual(V.owner_delta(self.save), -V.OWNER_MAX)
        ctx = {"base": {}, "champion": None, "stars": {}, "shared": {}, "year": 2030}
        self.assertGreater(prime_time.appeal("Bears", "Packers", "", {**ctx, "rivals": V.by_teams(self.save)}), prime_time.appeal("Bears", "Packers", "", ctx))

    def test_a_hothead_talks_before_the_game(self):
        self.rival()
        pd.DataFrame([{"Week": 7, "GameId": 1, "Home": "Bears", "Away": "Packers"}]).to_csv("Games/2030/schedule.csv", index=False)
        with mock.patch("Coaches.coach_legends.temperament", return_value=90.0), mock.patch.object(V, "_u", return_value=0.1):
            V._taunts(self.save, 7)
        self.assertEqual(self.save["rival_quote"]["week"], 7)
        self.assertIn(self.save["rival_quote"]["text"], V.AI_QUOTES)
        self.assertEqual(sum(e["kind"] == "jab" for e in V.load()[0]["episodes"]), 2)   # le vôtre ne parle pas tout seul

    def test_off(self):
        self.rival()
        off = {**self.save, "rivalries": False}
        self.play("Bears", 20, "Packers", 23, "SB", 20, True, rivalries=False)
        self.assertEqual((V.by_teams(off), V.owner_delta(off), V.speak(off, "Packers", V.JAB, "x"), V.brief(off, "Bears", "Packers"), V.view(off)["on"]), ({}, 0.0, 0, None, False))
        self.assertEqual(self.heat(), 60.0)

    def test_card_and_article(self):
        self.rival()
        self.play("Bears", 20, "Packers", 23)
        self.play("Packers", 10, "Bears", 14, "2", 9)
        c = V.view(self.save)["mine"][0]
        self.assertEqual((c["you"]["team"], c["them"]["team"], c["record"]), ("Bears", "Packers", "1-1"))
        self.assertEqual(V.brief(self.save, "Bears", "Packers")["record"], "All square, 1-1")
        title, body = NS.SERIES["rivalry"]["template"](NC.rivalry_facts(self.save, {"a": "H-Bears", "b": "H-Packers"}), {})
        self.assertIn("week 9", body)

    def test_files_follow_the_save(self):
        for p in (V.PATH, V.MEETINGS, V.STAFF):
            self.assertIn(p, presets.STATE_FILES)


if __name__ == "__main__":
    unittest.main()
