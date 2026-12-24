"""
Créneaux, prime time, déplacements d'affiches et semaines courtes (Game/prime_time.py).
    python -m unittest Tests.test_prime_time -v
"""
import collections
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from Game import gameweek, memories, playbook_learning, prime_time as PT, season_calendar as CAL, week_days  # noqa: E402

YEAR = 2030


class InTemp(unittest.TestCase):
    """Une vraie saison générée, et un bilan l'année d'avant pour savoir qui est bon."""

    @classmethod
    def setUpClass(cls):
        cls.base = tempfile.mkdtemp()
        here = os.getcwd()
        os.chdir(cls.base)
        os.makedirs("Teams")
        shutil.copy(os.path.join(ROOT, "Teams", "team_info.csv"), "Teams")
        from Games import generate_schedule
        from contextlib import redirect_stdout
        from io import StringIO
        with redirect_stdout(StringIO()):
            generate_schedule.main(YEAR)
        os.chdir(here)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.base, ignore_errors=True)

    def setUp(self):
        self.here, self.tmp = os.getcwd(), tempfile.mkdtemp()
        shutil.copytree(self.base, self.tmp, dirs_exist_ok=True)
        os.chdir(self.tmp)
        os.makedirs("Players", exist_ok=True)
        self.save = {"year": YEAR, "week": 0, "phase": "season", "team": "Bears"}
        self.names = pd.read_csv("Teams/team_info.csv", sep=";")["Team"].tolist()
        base = {t: 0.2 + 0.6 * i / 31 for i, t in enumerate(self.names)}
        self.ctx = {"base": base, "champion": self.names[-1], "stars": {}, "shared": {}, "year": YEAR}
        m = mock.patch.object(PT, "_context", return_value=self.ctx)
        m.start()
        self.addCleanup(m.stop)

    def tearDown(self):
        os.chdir(self.here)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def results(self, week, better):
        """Résultats jusqu'à `week` : l'équipe la mieux classée dans `better` gagne."""
        s = pd.read_csv(f"Games/{YEAR}/schedule.csv").sort_values(["Week", "GameId"])
        s = s[s["Week"] <= week]
        pd.DataFrame([[r.Home, r.Away, 24 if better[r.Home] > better[r.Away] else 10, 17] for r in s.itertuples()], columns=["Home", "Away", "Home_Score", "Away_Score"]).to_csv(f"Games/{YEAR}/season_results.csv", index=False)
        self.save["week"] = week


class Slate(InTemp):
    def test_a_season_of_prime_time(self):
        t = PT.build(self.save)
        self.assertEqual(len(t), 272)
        turkey = PT.thanksgiving_week(YEAR)
        for w in range(1, 18):
            c = t[t["Week"] == w]["slot"].value_counts()
            self.assertEqual((c.get("snf", 0), c.get("mnf", 0)), (1, 1), w)
            self.assertEqual(c.get("tnf", 0) + c.get("kickoff", 0), 0 if w == turkey else 1)
            self.assertEqual(c.get("thanksgiving", 0), 3 if w == turkey else 0)
            self.assertEqual(c.get("sat", 0), 2 if w in PT.SATURDAYS else 0)
        self.assertEqual(set(t[t["Week"] == 18]["slot"]), {"early"})                                    # affiches de la dernière semaine : plus tard
        first = t[t["slot"] == "kickoff"].iloc[0]
        self.assertIn(self.ctx["champion"], (first["Home"], first["Away"]))
        seen = collections.Counter(x for r in t[t["slot"].isin(PT.PRIME)].itertuples() for x in (r.Home, r.Away))
        self.assertLessEqual(max(seen.values()), PT.CAP_FLEX)
        self.assertGreaterEqual(len(seen), 28)
        best, worst = self.names[-8:], self.names[:8]
        self.assertGreater(sum(seen[t] for t in best), 1.4 * sum(seen[t] for t in worst))

    def test_nobody_plays_on_three_days_of_rest(self):
        PT.build(self.save)
        s = pd.read_csv(f"Games/{YEAR}/schedule.csv")
        for w in range(2, 19):
            self.assertGreaterEqual(min(CAL.rest_days_for_week(YEAR, w, s).values()), 4.0)

    def test_thanksgiving_is_the_fourth_thursday(self):
        for year in range(2026, 2040):
            d = PT.date_of({"year": year}, PT.thanksgiving_week(year), CAL.THURSDAY)
            self.assertEqual((d.month, d.weekday(), (d.day - 1) // 7), (11, 3, 3))

    def test_an_ongoing_season_keeps_the_days_already_played(self):
        s = pd.read_csv(f"Games/{YEAR}/schedule.csv")
        before = {w: CAL.game_days(YEAR, w, list(zip(s[s["Week"] == w]["Home"], s[s["Week"] == w]["Away"]))) for w in range(1, 7)}
        self.save["week"] = 6
        PT.ensure(self.save)
        for w, days in before.items():
            self.assertEqual(CAL.game_days(YEAR, w, list(zip(s[s["Week"] == w]["Home"], s[s["Week"] == w]["Away"]))), days)

    def test_last_week_is_set_at_the_last_moment(self):
        PT.build(self.save)
        self.results(17, self.ctx["base"])
        self.assertEqual({g["time"] for g in PT.by_game({**self.save, "week": 10}).values() if g["day"] == "Sun" and g["date"] == f"{PT.date_of(self.save, 18, 6):%b} {PT.date_of(self.save, 18, 6).day}"}, {"TBD"})
        PT.on_week(self.save, 17)
        last = PT.load(YEAR)
        last = last[last["Week"] == 18]
        self.assertEqual(last["slot"].value_counts().to_dict(), {"early": 7, "late": 6, "sat": 2, "snf": 1})
        self.assertFalse({3, 7} & set(last["day"]))


class Flex(InTemp):
    def test_limits_and_notice(self):
        PT.build(self.save)
        upside = {t: -v for t, v in self.ctx["base"].items()}                                           # le monde à l'envers : les affiches prévues deviennent mauvaises
        moved = []
        for w in range(1, 18):
            self.results(w, upside)
            moved += [(w, new["Week"], slot, new, old) for new, old, slot in PT.on_week(self.save, w) if old]
        self.assertGreater(len(moved), 3)
        for w, target, slot, new, old in moved:
            first, last, notice = PT.FLEX[slot]
            self.assertTrue(first <= target <= last and target == w + notice)
        self.assertLessEqual(sum(s == "snf" and t <= 10 for _, t, s, _, _ in moved), 2)
        self.assertLessEqual(sum(s == "tnf" for _, _, s, _, _ in moved), 2)
        t, s = PT.load(YEAR), pd.read_csv(f"Games/{YEAR}/schedule.csv")
        self.assertEqual(len(t[(t["slot"] == "snf")]), 18)
        for w in range(2, 19):
            self.assertGreaterEqual(min(CAL.rest_days_for_week(YEAR, w, s).values()), 4.0)

    def test_your_own_moves_are_announced(self):
        g = {"Home": "Bears", "Away": "Lions", "Week": 13, "time": "1:00 PM"}
        PT._tell(self.save, 11, [(g, {**g, "Home": "Jets", "Away": "Bills"}, "snf")])
        PT._tell(self.save, 11, [({**g, "Home": "Jets", "Away": "Bills"}, g, "snf")])
        a, b = (n["text"] for n in self.save["notices"])
        self.assertIn("moves to Sunday Night Football", a)
        self.assertIn("loses its prime time spot", b)


class ShortWeek(InTemp):
    def view(self, day, rest):
        game = {"game_id": 5, "week": 6, "opponent": "Lions"}
        self.save.pop("week_days", None)
        with mock.patch.object(gameweek, "upcoming_game", return_value=game), mock.patch.object(week_days, "_calendar", return_value=(day, rest)), \
                mock.patch.object(week_days, "write_save"), mock.patch.object(week_days.adapter, "load_call_sheet", return_value=None), mock.patch.object(week_days.modes, "can_plan", return_value=True), \
                mock.patch.object(week_days.adapter, "save_user_plan"), mock.patch.object(week_days.modes, "controls_coach", return_value=True), mock.patch.object(week_days.modes, "runs_week", return_value=True):
            v = week_days.view(self.save)
            walk = [v["day"]]
            while walk[-1] != "sun":
                walk.append(week_days.advance(self.save)["day"])
            return v, walk

    def test_practices_follow_the_calendar(self):
        v, walk = self.view(3, 4.0)
        self.assertEqual([d["label"] for d in v["days"]], ["Monday", "Tuesday", "Wednesday", "Thursday"])
        self.assertEqual(walk, ["mon", "wed", "sat", "sun"])
        v, walk = self.view(6, 7.0)
        self.assertEqual([d["label"] for d in v["days"]], ["Monday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"])
        v, _ = self.view(6, 6.0)                                                                         # après un lundi soir
        self.assertEqual((len(v["days"]), v["short"]), (5, 1))
        v, _ = self.view(7, 8.0)
        self.assertEqual((v["days"][-1]["label"], v["short"]), ("Monday", 0))

    def test_ai_teams_practice_less_too(self):
        PT.build(self.save)
        t = PT.load(YEAR)
        thursday = t[(t["Week"] == 6) & (t["slot"] == "tnf")].iloc[0]
        short = playbook_learning.short_weeks(self.save, 5)
        for team in (thursday["Home"], thursday["Away"]):
            before = t[(t["Week"] == 5) & ((t["Home"] == team) | (t["Away"] == team))]
            self.assertEqual(team in short, len(before) == 1 and before.iloc[0]["day"] > 3)
        self.assertTrue(all(0.5 <= v < 1.0 for v in short.values()))


class MondayNight(InTemp):
    def test_a_great_evening_is_remembered(self):
        cols = dict(pass_yds=0, pass_td=0, int_thrown=0, pass_att=0, rush_yds=0, rush_td=0, rush_att=0, rec=0, rec_yds=0, rec_td=0, tackles=0, sacks=0, ints=0)
        line = lambda pid, team, yds: {**cols, "player_id": pid, "name": "DOE  John", "team": team, "position": "WR", "rec": 9, "rec_yds": yds, "rec_td": 1}      # noqa: E731
        season = pd.DataFrame([line(f"p{i}", "Jets", i) for i in range(150)])
        from Game.show import _score
        season["_s"] = _score(season)
        run = lambda yds, week=8, score=(27, 20): memories.monday_night(self.save, week, 40, "Bears", "Lions", dict(zip(("Bears", "Lions"), score)), pd.DataFrame([line("x", "Bears", yds)]), season)      # noqa: E731
        found = run(190)
        self.assertEqual((found[0]["kind"], found[0]["team"], found[0]["intensity"]), ("monday", "Bears", 60))
        self.assertEqual((run(120), run(190, week=2), run(190, score=(10, 20))), ([], [], []))


class Setting(InTemp):
    def test_off_means_no_slate(self):
        self.save["prime_time"] = False
        self.assertIsNone(PT.ensure(self.save))
        self.assertEqual(PT.showcase(self.save), [])
        self.assertEqual(PT.of_game(self.save, "1"), {})
        self.assertEqual(PT.on_week(self.save, 6), [])


if __name__ == "__main__":
    unittest.main()
