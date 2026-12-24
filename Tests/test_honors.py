"""
Départs à la retraite, cérémonie du Hall of Fame (Game/farewell.py), Hall of Fame des franchises (Game/franchise_hof.py) et prospects suivis par la presse (Game/hype.py).
    python -m unittest Tests.test_honors -v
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
from Game import career_stats, farewell as F, franchise_hof as H, hall_of_fame as HOF, hype as Y, news_prospects as NP, presets  # noqa: E402
from Game import stats as game_stats  # noqa: E402


def cand(pid, share=0.0, score=30.0, love=0.0, kind="player"):
    return {"id": pid, "kind": kind, "name": f"DOE  {pid}", "position": "WR", "years": 5, "score": score, "love": love, "share": share, "summary": "2x All-Pro"}


class InTemp(unittest.TestCase):
    def setUp(self):
        self.here, self.tmp = os.getcwd(), tempfile.mkdtemp()
        os.chdir(self.tmp)
        for d in ("Players", "Rosters", "Teams", "Coaches", "Draft", "Games/2031"):
            os.makedirs(d)
        for f in ("Teams/team_info.csv", "Teams/team_colors.csv", "Draft/legends.csv"):
            if os.path.exists(os.path.join(ROOT, f)):
                shutil.copy(os.path.join(ROOT, f), f)
        self.save = {"year": 2030, "team": "Bears", "phase": "season_done", "mode": "gm_coach", "finance": {"popularity": 50.0}}
        self.patches = [mock.patch("Game.farewell.write_save"), mock.patch("Game.franchise_hof.write_save"), mock.patch("Game.news.enqueue")]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        os.chdir(self.here)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def careers(self, rows):
        """[(joueur, équipe, années)] : lignes de carrière avec 1000 yards par saison, premier de la ligue à son poste."""
        t = pd.DataFrame([{"player_id": p, "name": f"DOE  {p}", "position": "WR", "team": team, "year": y, "games": 17, "rec": 80, "rec_yds": 1000, "rec_td": 8} for p, team, years in rows for y in years])
        for c in game_stats.COUNTING + career_stats.EXTRA:
            if c not in t.columns:
                t[c] = 0
        t = t.fillna(0)
        pd.DataFrame([{"player_id": p, "year": y, "team": team, "position": "WR", "grade": 90.0, "rank": 1, "starter": True} for p, team, years in rows for y in years]).to_csv(HOF.GRADES, index=False)
        return mock.patch.object(career_stats, "season_table", return_value=t)


class Vote(unittest.TestCase):
    """Les fans et vous pesez autant ; à égalité, vous tranchez."""

    def test_the_fans_decide_when_you_do_not(self):
        self.assertEqual(H.count({"a": .5, "b": .3, "c": .2})[0], "a")

    def test_your_second_choice_of_the_fans_passes(self):
        self.assertEqual(H.count({"a": .45, "b": .3, "c": .25}, "b")[0], "b")

    def test_a_tie_is_yours(self):
        won, pts = H.count({"a": .4, "b": .3, "c": .2, "d": .1}, "d")
        self.assertEqual(pts["a"], pts["d"])
        self.assertEqual(won, "d")

    def test_a_landslide_beats_the_last_choice(self):
        self.assertEqual(H.count({"a": .7, "b": .15, "c": .1, "d": .05}, "d")[0], "a")

    def test_agreeing_is_always_safe(self):
        self.assertEqual(H.count({"a": .7, "b": .3}, "a")[0], "a")


class Franchise(InTemp):
    def open(self, shares=(.5, .3, .15, .05)):
        self.save["franchise_ballot"] = {"year": 2030, "team": "Bears", "finalists": [cand(p, s) for p, s in zip("abcd", shares)]}

    def test_following_the_fans_pays(self):
        self.open()
        r = H.vote(self.save, "a")
        self.assertEqual((r["by"], len(H.members("Bears"))), ("both", 1))
        self.assertGreater(self.save["finance"]["popularity"], 50)
        with self.assertRaises(ValueError):
            H.vote(self.save, "b")                                       # un seul par an

    def test_an_unloved_choice_costs(self):
        self.open((.45, .35, .15, .05))
        r = H.vote(self.save, "d")
        self.assertTrue(r["disliked"])
        self.assertLess(self.save["finance"]["popularity"], 50)

    def test_no_vote_means_the_fans(self):
        self.open()
        self.save["year"] = 2031
        H.close(self.save)
        self.assertEqual(H.members("Bears").iloc[0]["id"], "a")
        self.assertNotIn("franchise_ballot", self.save)

    def test_leaving_the_team_does_not_leave_the_ballot_open(self):
        self.open()
        self.save["team"] = "Jets"
        H.close(self.save)
        self.assertEqual(H.members("Bears").iloc[0]["id"], "a")
        self.assertEqual(self.save["finance"]["popularity"], 50.0)

    def test_only_seasons_with_the_franchise_count(self):
        pd.DataFrame({"player_id": ["star", "guest", "active"]}).assign(name="x").iloc[:2].to_csv("Players/retired_players.csv", index=False)
        with self.careers([("star", "Bears", range(2022, 2028)), ("guest", "Jets", range(2020, 2026)), ("guest", "Bears", range(2026, 2028)), ("active", "Bears", range(2022, 2031))]):
            ids = [c["id"] for c in H.candidates(2030, "Bears", log=[])]
            early = H.candidates(2028, "Bears", log=[])
        self.assertEqual(ids, ["star"])
        self.assertEqual(early, [])                                      # retiré depuis un an seulement

    def test_one_per_year_for_every_team(self):
        pd.DataFrame({"player_id": ["a", "b", "c"], "name": "x"}).to_csv("Players/retired_players.csv", index=False)
        with self.careers([("a", "Bears", range(2022, 2028)), ("b", "Jets", range(2022, 2028)), ("c", "Jets", range(2021, 2028))]), mock.patch("Game.memories.load", return_value=[]):
            H.on_season_end(self.save)
            H.on_season_end(self.save)
        self.assertEqual(len(H.members("Jets")), 1)
        self.assertEqual(self.save["franchise_ballot"]["finalists"][0]["id"], "a")
        self.assertEqual(len(H.members("Bears")), 0)

    def test_ceremony_at_the_first_home_game_from_week_four(self):
        HOF._append(H.PATH, H.COLS, [H._row(2030, "Bears", cand("a"), "fans")])
        sc = pd.DataFrame({"Week": [1, 4, 5, 6], "Home": ["Bears", "Jets", "Bears", "Bears"], "Away": ["Jets", "Bears", "Jets", "Jets"]})
        save = {**self.save, "year": 2031}
        self.assertEqual([w for w in range(1, 8) if H.honored_at(save, "Bears", w, sc)], [5])
        self.assertIsNone(H.honored_at({**save, "year": 2032}, "Bears", 5, sc))

    def test_can_be_turned_off(self):
        self.save["ceremonies"] = False
        pd.DataFrame({"player_id": ["a"], "name": "x"}).to_csv("Players/retired_players.csv", index=False)
        with self.careers([("a", "Bears", range(2022, 2028))]), mock.patch("Game.memories.load", return_value=[]):
            H.on_season_end(self.save)
        self.assertNotIn("franchise_ballot", self.save)
        self.assertEqual(F.pending(self.save), {})


class Farewells(InTemp):
    def leave(self, rows, retired, team="Bears"):
        pd.DataFrame([{"player_id": p, "name": f"DOE  {p}", "position": "WR", "age": 34, "exp": e} for p, e in retired]).to_csv("Players/retired_players.csv", index=False)
        with self.careers(rows), mock.patch("Game.memories.load", return_value=[]):
            return {r["id"]: r for r in F.after(2031, team, {"teams": {"mate": "Bears"}, "gone": set(), "coaches": {}})}

    def test_never_more_than_three_full_screens(self):
        ids = [f"s{i}" for i in range(6)]
        out = self.leave([(p, "Jets", range(2020, 2031)) for p in ids], [(p, 11) for p in ids])
        self.assertEqual(sum(r["tier"] == "star" for r in out.values()), F.STARS)

    def test_a_nobody_stays_in_the_list(self):
        out = self.leave([("star", "Jets", range(2020, 2031))], [("star", 11), ("nobody", 2)])
        self.assertEqual((out["star"]["tier"], out["nobody"]["tier"]), ("star", "list"))

    def test_seasons_before_the_game_are_not_forgotten(self):
        rows = [("vet", "Bears", range(2028, 2031))]
        self.leave(rows, [("vet", 14)])
        with self.careers(rows), mock.patch("Game.memories.of_person", return_value=[]):
            t = F.tribute("vet")
        self.assertEqual((t["seasons"], t["since"]), (14, 2028))
        self.assertNotIn("One locker", t["words"])

    def test_shown_once(self):
        self.leave([("star", "Jets", range(2020, 2031))], [("star", 11)])
        save = {**self.save, "year": 2031, "phase": "coach_hiring"}
        self.assertEqual(F.pending(save), {"farewells": 2031})
        F.mark_seen(save, "farewells")
        self.assertEqual(F.pending(save), {})

    def test_a_speech_names_coach_and_teammates(self):
        rows = [("star", "Bears", range(2022, 2031)), ("mate", "Bears", range(2023, 2031))]
        self.leave(rows, [("star", 9)])
        pd.DataFrame([[y, "Bears", "C1", "SMITH  Lou", 11, 6, False] for y in range(2022, 2031)], columns=F.HISTORY_COLS).to_csv(F.HISTORY, index=False)
        with self.careers(rows), mock.patch("Game.memories.of_person", return_value=[]):
            t = F.tribute("star")
        text = " ".join(F.speech(t))
        self.assertIn("Smith", text)
        self.assertIn(t["mates"][0]["name"], text)

    def test_retirees_keep_becoming_coaches(self):
        """Les nouveaux retraités n'ont pas encore de valeur dans la colonne became_coach : ils restent candidats."""
        import numpy as np
        import Coaches.create_coaches as CC
        pd.DataFrame({"player_id": ["old", "new"], "name": ["A  A", "B  B"], "grade": [70, 70], "became_coach": [True, None]}).to_csv("Players/retired_players.csv", index=False)
        self.assertEqual([r["player_id"] for r in CC.take_retirees(5, np.random.default_rng(1))], ["new"])

    def test_files_follow_the_save(self):
        for path in (F.PATH, F.HISTORY, H.PATH, Y.PATH):
            self.assertIn(path, presets.STATE_FILES)


class Hype(InTemp):
    def follow(self, **over):
        base = {"draft_year": 2031, "name": "DOE  Kid", "position": "WR", "college": "Ohio State", "rank": 3, "hype": 88.0, "peak": 90.0, "claim": "a hundred catches a year", "profiled": 0,
                "pick": None, "round": None, "team": None, "verdict1": None, "verdict3": None}
        rows = [{**base, "player_id": p, **over.get(p, {})} for p in over or ("kid",)]
        pd.DataFrame(rows)[Y.COLS].to_csv(Y.PATH, index=False)

    def setUp(self):
        super().setUp()
        p = mock.patch("Game.news.mode", side_effect=lambda s: s.get("news_mode", "template"))
        p.start()
        self.patches.append(p)
        self.save["year"] = 2031

    def test_rank_leads_and_noise_can_mislead(self):
        self.assertGreater(Y.level(1, 60, False, .5), Y.level(20, 60, False, .5))
        self.assertGreater(Y.level(6, 60, True, 1.0), Y.level(2, 60, False, 0.0))      # la presse peut s'emballer pour le mauvais

    def test_a_star_pick_lifts_the_city_a_little(self):
        self.follow(kid={})
        Y.on_draft(self.save, [{"player_id": "kid", "pick": 5, "round": 1, "team": "Bears"}])
        self.assertTrue(50 < self.save["finance"]["popularity"] <= 50 + Y.POPULARITY)
        self.assertTrue(0 < Y.expected_bonus(self.save) <= Y.EXPECTED)
        self.assertEqual(Y.expected_bonus({**self.save, "team": "Jets"}), 0.0)

    def test_nothing_without_the_press(self):
        self.follow(kid={"team": "Bears", "pick": 5, "round": 1})
        off = {**self.save, "news_mode": "off"}
        self.assertEqual((Y.expected_bonus(off), Y.verdicts(off), Y.board(off)), (0.0, [], []))

    def test_verdicts_come_once_after_one_and_three_seasons(self):
        self.follow(kid={"team": "Bears", "pick": 5, "round": 1})
        pd.DataFrame([{"player_id": "kid", "year": y, "team": "Bears", "position": "WR", "grade": 60, "rank": r, "starter": False} for y, r in ((2031, 60), (2033, 90))]).to_csv(HOF.GRADES, index=False)
        got = Y.verdicts(self.save)
        self.assertEqual([(n, r[0]["verdict"]) for n, r in got], [(1, "waiting")])
        self.assertEqual(Y.verdicts(self.save), [])
        got = Y.verdicts({**self.save, "year": 2033})
        self.assertEqual([(n, r[0]["verdict"]) for n, r in got], [(3, "miss")])
        self.assertLess(self.save["finance"]["popularity"], 50)
        title, body = NP.verdict_template(NP.verdict_facts(self.save, {"seasons": 3, "rows": got[0][1]}), {})
        self.assertIn("a hundred catches a year", body)
        self.assertIn("We were wrong about Kid Doe", body)

    def test_draft_night_remembers_the_long_wait(self):
        self.follow(a={"name": "ONE  Al", "rank": 1}, b={"name": "TWO  Bo", "rank": 4}, c={"name": "THREE  Cy", "rank": 9})
        d = Y.on_draft(self.save, [{"player_id": "a", "pick": 1, "round": 1, "team": "Jets"}, {"player_id": "b", "pick": 41, "round": 2, "team": "Bears"}])
        facts = NP.night_facts(self.save, {"board": d})
        self.assertEqual((facts["longest_wait"]["player"], facts["never_called"]), ("Bo Two", ["Cy Three"]))
        self.assertIn("number 41", NP.night_template(facts, {})[1])

    def test_nobody_gets_the_same_promise_twice(self):
        ranks = pd.Series({f"p{i}": i + 1 for i in range(30)})
        pros = pd.DataFrame({"name": [f"DOE  N{i}" for i in range(30)], "position": "WR", "college": "Iowa", "production": 60.0}, index=ranks.index)
        with mock.patch.object(Y, "_class", return_value=(2031, 0, pros, ranks)), mock.patch("Draft.legends.public_class", return_value={}):
            rows = Y.board(self.save)
            again = Y.board(self.save)
        self.assertEqual(len(rows), Y.BOARD)
        self.assertEqual([r["player_id"] for r in rows], [r["player_id"] for r in again])
        self.assertNotEqual(rows[0]["claim"], rows[1]["claim"])

    def test_ordinals(self):
        from Game.news_series import _ordinal
        self.assertEqual([_ordinal(n) for n in (1, 2, 3, 11, 12, 21, 41, 112, 123)], ["1st", "2nd", "3rd", "11th", "12th", "21st", "41st", "112th", "123rd"])

    def test_duel_prefers_the_same_position(self):
        self.follow(a={"hype": 95.0, "position": "QB"}, b={"hype": 90.0}, c={"hype": 70.0})
        with mock.patch.object(Y, "refresh", side_effect=lambda s: Y.load(2031).to_dict("records")):
            a, b, why = Y.duel(self.save)
        self.assertEqual((a["player_id"], b["player_id"], why), ("b", "c", "position"))


class Rounds(InTemp):
    def test_hall_of_famers_by_draft_round(self):
        from Game import league_health as LH
        ids = [f"p{i}" for i in range(10)] + ["before", "undrafted"]
        first = {**{p: 2031 for p in ids}, "before": 2026}
        with mock.patch.dict(LH.ROUND_OF, {f"p{i}": r for i, r in enumerate([1, 1, 1, 1, 1, 2, 2, 3, 5, 7])}, clear=True):
            got = LH.hof_rounds(pd.DataFrame({"player_id": ids}), first)
        self.assertEqual(got["hof_drafted"], 11)                                       # celui d'avant la partie ne compte pas
        self.assertAlmostEqual(got["hof_r1"], 500 / 11)
        self.assertAlmostEqual(got["hof_r1_3"] + got["hof_late"], 100.0)


if __name__ == "__main__":
    unittest.main()
