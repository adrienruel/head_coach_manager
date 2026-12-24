"""
Record Watch : paliers et records en vue (Game/record_watch.py), et leur suivi action par action (Game/record_live.py).
    python -m unittest Tests.test_record_watch -v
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
os.chdir(ROOT)
from FootballEngine import roster  # noqa: E402
from FootballEngine.game import simulate_game  # noqa: E402
from Game import record_live as L, record_watch as R  # noqa: E402

ZERO = {c: 0 for c in R.SEASON}


def past(*rows):
    """(joueur, année, équipe, {statistiques})"""
    return R._add_td(pd.DataFrame([{**ZERO, "player_id": p, "year": y, "name": f"DOE  {p}", "team": t, "position": "RB", **s} for p, y, t, s in rows]))


def week(n, **players):
    """Une semaine de matchs : joueur = (équipe, {statistiques})."""
    return [{**ZERO, "fga": 0, "week": n, "game_id": n, "player_id": p, "name": f"DOE  {p}", "team": t, "position": "RB", **s} for p, (t, s) in players.items()]


def book(before, rows, w, **people):
    return R.Book(2035, w, before, R._add_td(pd.DataFrame(rows)), {p: {"team": t, "start": s} for p, (t, s) in people.items()})


def history(first=2026, best=1800):
    """Neuf saisons, record de la ligue 1 800 yards (Lions), record des Bears 1 500."""
    return past(*[("old", y, "Lions", {"rush_yds": best - 10 * (y != 2030)}) for y in range(first, 2035)], *[("bear", y, "Bears", {"rush_yds": 1500 - (y != 2031)}) for y in range(first, 2035)])


class Marks(unittest.TestCase):
    def of(self, b, pid):
        return {(m["kind"], m["scope"], m["col"], m["target"]) for m in R.marks(b, pid, b.now.loc[pid])}

    def test_season_records_and_their_holder(self):
        b = book(history(), week(1, A=("Bears", {"rush_yds": 100})), 1, A=("Bears", 0))
        got = self.of(b, "A")
        self.assertIn(("season", "league", "rush_yds", 1801), got)
        self.assertIn(("season", "team", "rush_yds", 1501), got)
        m = next(m for m in R.marks(b, "A", b.now.loc["A"]) if m["scope"] == "league" and m["kind"] == "season")
        self.assertIn("1,800 in 2030", m["holder"])

    def test_a_young_league_has_no_records(self):
        b = book(history(first=2033), week(1, A=("Bears", {"rush_yds": 100})), 1, A=("Bears", 0))
        self.assertFalse([k for k in self.of(b, "A") if k[1] in ("league", "team")])

    def test_veterans_have_no_career_marks(self):
        rows = week(1, V=("Bears", {"rush_yds": 100}), K=("Bears", {"rush_yds": 100}))
        b = book(history(), rows, 1, V=("Bears", 12), K=("Bears", 4))                  # V est arrivé avant la première saison connue
        self.assertFalse([k for k in self.of(b, "V") if k[0] == "career"])
        self.assertIn(("career", "mark", "rush_yds", 5000), self.of(b, "K"))

    def test_a_career_record_needs_a_retired_holder(self):
        rows = week(1, A=("Bears", {"rush_yds": 100}))
        old = pd.concat([history(first=2024), past(("A", 2034, "Bears", {"rush_yds": 9000}))], ignore_index=True)
        self.assertTrue([k for k in self.of(book(old, rows, 1, A=("Bears", 1)), "A") if k[:2] == ("career", "league")])
        self.assertFalse([k for k in self.of(book(old, rows, 1, A=("Bears", 1), old=("Lions", 9), bear=("Bears", 9)), "A") if k[:2] == ("career", "league")])


class Weeks(unittest.TestCase):
    def test_reached_only_once_and_only_the_best(self):
        old = history()
        rows = week(1, A=("Bears", {"rush_yds": 1700}), B=("Lions", {"rush_yds": 1795})) + week(2, A=("Bears", {"rush_yds": 150}), B=("Lions", {"rush_yds": 10})) + week(3, A=("Bears", {"rush_yds": 50}))
        people = {"A": ("Bears", 0), "B": ("Lions", 0)}
        b = {w: book(old, rows, w, **people) for w in (1, 2, 3)}
        got = [(m["id"], m["scope"], m["target"]) for m in R.reached(b[2], b[1]) if m["col"] == "rush_yds"]
        self.assertIn(("A", "league", 1801), got)
        self.assertNotIn(("B", "league", 1801), got)                                     # 1 805 : l'ancien record est battu, mais A est déjà passé devant
        self.assertEqual([m for m in R.reached(b[3], b[2]) if m["col"] == "rush_yds"], [])

    def test_the_text_never_calls_him_the_other_man(self):
        self.assertIn("his own mark", R._old({"name": "Sam Doe", "holder": "Sam Doe, 12 in 2029"}))
        self.assertIn("old mark was Joe Roe", R._old({"name": "Sam Doe", "holder": "Joe Roe, 12 in 2029"}))

    def test_single_game_records(self):
        rows = R._add_td(pd.DataFrame(week(1, A=("Bears", {"rush_yds": 180})) + week(2, A=("Bears", {"rush_yds": 170}), B=("Lions", {"rush_yds": 240}))))
        with mock.patch.object(R, "_faced", return_value={"Bears": "Jets", "Lions": "Rams"}):
            records = {}
            R._games_of(records, 2035, 1, rows)
            self.assertEqual(records["rush_yds", None]["value"], 180)
            new = R._games_of(records, 2035, 2, rows)
        self.assertEqual([(n["scope"], n["value"], o["value"], t) for o, n, t in new if n["stat"] == "rush_yds"], [("league", 240, 180, "Lions")])
        self.assertEqual((records["rush_yds", "Bears"]["value"], records["rush_yds", None]["opponent"], records["rush_yds", None]["since"]), (180, "Rams", 2035))

    def test_runs(self):
        self.assertEqual(R._run([True, False, True, True]), 2)
        self.assertEqual(R._run([True, False]), 0)


class LastGame(unittest.TestCase):
    def test_the_choice_and_the_bench(self):
        from Game import moments
        save = {"year": 2035, "week": 17}
        with mock.patch.object(moments, "_roster", return_value=[]):
            moments.apply(save, {"hold_out": "A"})
        self.assertEqual(R.held_out(save, 18), {"A"})
        self.assertEqual(R.held_out(save, 17), set())
        self.assertEqual(R.held_out({**save, "year": 2036}, 18), set())


class Live(unittest.TestCase):
    """Ce que l'écran annonce est vraiment dans les statistiques."""

    def test_same_count_as_the_engine(self):
        for engine, seeds in (("fast", range(4)), ("2d", range(2))):
            for s in seeds:
                r = simulate_game(roster.load_team("Patriots"), roster.load_team("Chiefs"), seed=s, **({"engine": "2d"} if engine == "2d" else {}))
                mine = {}
                for e in r.events:
                    for p, _, d in L.credits(e):
                        for k, v in d.items():
                            mine[p["id"], k] = mine.get((p["id"], k), 0) + v
                for pid, st in r.stats.items():
                    for k in R.SEASON:
                        self.assertEqual(st.get(k, 0), mine.get((pid, k), 0), (engine, s, st["name"], k))

    def follow(self, items, games=(), seed=3):
        r = simulate_game(roster.load_team("Patriots"), roster.load_team("Chiefs"), seed=seed)
        live = L.Live.__new__(L.Live)
        live.items, live.games, live.seen, live.today, live.who, live.done, live.views = items, list(games), 0, {}, {}, [], {}
        qb = max((p for p in r.stats.items() if p[1]["team"] == "Patriots"), key=lambda x: x[1]["pass_yds"])
        return r, live, qb

    def item(self, pid, need, **kw):
        return {"kind": "season", "scope": "league", "col": "pass_yds", "target": 4000 + need, "cur": 4000, "holder": "Joe Roe, 5,000 in 2030", "big": True, "id": pid, "name": "Sam Doe", "team": "Patriots", "pos": "QB", "games": 16, "avg": 250.0, "need": need, "w": 100, **kw}

    def test_the_banner_comes_on_the_right_play(self):
        r, live, (qb, st) = self.follow([])
        live.items = [self.item(str(qb), 100), self.item(str(qb), 5000, col="pass_td", target=9999)]
        total, when = 0, None
        for e in r.events:
            v = live.play(r.events, e)
            total += sum(d.get("pass_yds", 0) for p, _, d in L.credits(e) if p["id"] == qb)
            if v["near"] and v["near"]["noun"] == "passing yards":
                self.assertEqual(v["near"]["left"], 100 - total)
                self.assertIsNone(when)
            if v["hit"]:
                self.assertIsNone(when)
                when = total
        self.assertIsNotNone(when)
        self.assertGreaterEqual(when, 100)
        self.assertTrue(any(x["done"] and "League record" in x["text"] for x in live.recap("Patriots")))

    def test_asking_twice_counts_once(self):
        r, live, (qb, _) = self.follow([])
        live.items = [self.item(str(qb), 100)]
        half = r.events[:len(r.events) // 2]
        for _ in range(3):
            live.play(half, half[-1])
        live.play(r.events, r.events[-1])
        self.assertEqual(live.today.get((str(qb), "pass_yds"), 0), r.stats[qb]["pass_yds"])

    def test_a_near_miss_is_told_at_the_end(self):
        r, live, (qb, st) = self.follow([])
        live.items = [self.item(str(qb), st["pass_yds"] + 13)]
        live.play(r.events, r.events[-1])
        self.assertEqual([(x["done"], x["text"][:16]) for x in live.recap("Patriots")], [(False, "13 passing yards")])

    def test_records_of_one_game(self):
        r, live, (qb, st) = self.follow([], [{"col": "pass_yds", "scope": "team", "team": "Patriots", "target": 60, "holder": "Joe Roe, 59 in 2030"}])
        live.play(r.events, r.events[-1])
        self.assertEqual([h["title"] for h in live.done], ["Patriots franchise record"])


class Rest(unittest.TestCase):
    def test_file_is_kept_with_the_game(self):
        from Game import presets
        self.assertIn(R.PATH, presets.STATE_FILES)

    def test_records_file_round_trip(self):
        tmp, old = tempfile.mkdtemp(), os.getcwd()
        os.makedirs(os.path.join(tmp, "Players"))
        try:
            os.chdir(tmp)
            R._save_games({("sacks", None): {"stat": "sacks", "scope": "league", "value": 6, "player_id": "A", "name": "DOE  A", "opponent": "Jets", "year": 2030, "week": 3, "since": 2026}})
            got = R.game_records()
            self.assertEqual(int(got["sacks", None]["value"]), 6)
            m = R.game_marks({"year": 2035}, "Bears", "Jets")
            self.assertEqual((m[0]["target"], m[0]["scope"]), (7, "league"))
        finally:
            os.chdir(old)
            shutil.rmtree(tmp)

    def test_off_means_off(self):
        self.assertEqual(R.on_week({"year": 2035, "record_watch": False}, 5), [])
        self.assertEqual(R.for_game({"year": 2035, "record_watch": False}, "Bears", "Jets", 5), [])
        self.assertFalse(R.view({"year": 2035, "record_watch": False})["on"])


if __name__ == "__main__":
    unittest.main()
