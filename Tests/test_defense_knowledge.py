"""Playbook knowledge on defense (fronts, coverages, blitzes), new-coordinator reset (OC and DC) and the lower default mastery."""
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
import pandas as pd  # noqa: E402

from FootballEngine import knowledge as KN, roster  # noqa: E402
from FootballEngine.game import Game, simulate_game  # noqa: E402

TEAMS = ("Patriots", "Chiefs")
DEF_KEYS_PATRIOTS = ["front:under", "cov:cover_3", "blitz:lb"]


class Basics(unittest.TestCase):
    def test_default_mastery_is_low_and_grows_a_little_with_experience(self):
        self.assertLessEqual(KN.default_mastery(20, 99), 50.0)
        self.assertGreaterEqual(KN.default_mastery(0, 30), 15.0)
        self.assertLess(KN.default_mastery(0, 70), KN.default_mastery(6, 70))
        self.assertLess(KN.exec_points(KN.default_mastery(0, 70)), 0)           # an unpractised play costs points

    def test_defense_keys(self):
        self.assertEqual(KN.def_keys("under", "cover_3", "dog"), ["front:under", "cov:cover_3", "blitz:dog"])
        self.assertEqual(KN.def_keys(None, "cover_2", "none"), ["front:base", "cov:cover_2"])

    def test_call_mastery_averages_the_components(self):
        p = type("P", (), {"mastery": {"front:under": 90.0, "cov:cover_3": 60.0}, "exp": 0.0, "a": {"learning": 70.0}})()
        self.assertAlmostEqual(KN.call_mastery(p, ["front:under", "cov:cover_3"]), 75.0)


class InGame(unittest.TestCase):
    def test_defense_events_carry_a_mastery_and_adjustments_are_reset(self):
        roster.clear_cache()
        g = Game(roster.load_team("Patriots"), roster.load_team("Chiefs"), seed=5)
        r = g.play()
        snaps = [e for e in r.events if e.type in ("run", "pass", "sack")]
        self.assertTrue(snaps and all("mastery" in e.defense_call for e in snaps))
        self.assertTrue(all(p.play_adj == 0.0 for t in g.teams.values() for lst in t.players.values() for p in lst))

    def test_a_defense_that_masters_its_calls_allows_less(self):
        def allowed(level):
            tot = n = 0
            for seed in range(24):
                home, away = roster.load_team("Patriots"), roster.load_team("Chiefs")
                keys = {f"{k}:{i}": level for k, ids in (("front", list(__import__("FootballEngine.playbook", fromlist=["x"]).DEF_FRONTS)),
                                                          ("cov", list(__import__("FootballEngine.playbook", fromlist=["x"]).COVERAGES)),
                                                          ("blitz", list(__import__("FootballEngine.playbook", fromlist=["x"]).BLITZES))) for i in ids}
                for lst in home.players.values():
                    for p in lst:
                        p.mastery = dict(keys) if p.position in KN.DEFENSE_POSITIONS else {}
                r = simulate_game(home, away, seed=seed)
                for lst in home.players.values():
                    for p in lst:
                        p.mastery = {}
                for e in r.events:
                    if e.type in ("run", "pass", "sack") and e.situation.defense == "Patriots":
                        tot += e.yards
                        n += 1
            return tot / n
        roster.clear_cache()
        self.assertLess(allowed(98.0), allowed(15.0))
        roster.clear_cache()


class Selection(unittest.TestCase):
    def test_defensive_starters_weigh_knowledge_of_the_base_defense(self):
        full = pd.read_csv("Rosters/full_roster.csv")
        s = full[(full["Team"] == "Patriots") & (full["position"] == "S")].head(2).copy()
        s["grade"] = 75.0
        a, b = (str(x) for x in s["player_id"])
        mastery = {a: {k: 5.0 for k in DEF_KEYS_PATRIOTS}, b: {k: 100.0 for k in DEF_KEYS_PATRIOTS}}
        team = roster.build_team("Patriots", s, None, None, mastery, base_def=DEF_KEYS_PATRIOTS)
        self.assertEqual(team.players["S"][0].id, b)
        team = roster.build_team("Patriots", s, None, None, mastery)                      # without base defense: no effect
        self.assertEqual(len(team.players["S"]), 2)


class Learning(unittest.TestCase):
    def setUp(self):
        self.old = os.getcwd()
        self.tmp = tempfile.mkdtemp()
        full = pd.read_csv("Rosters/full_roster.csv")
        for d in ("Rosters", "Players", "Teams", "Coaches"):
            os.makedirs(os.path.join(self.tmp, d))
        full[full["Team"].isin(TEAMS)].to_csv(os.path.join(self.tmp, "Rosters/full_roster.csv"), index=False)
        tc = pd.read_csv("Coaches/team_coaches.csv")
        tc[tc["Team"].isin(TEAMS)].to_csv(os.path.join(self.tmp, "Coaches/team_coaches.csv"), index=False)
        shutil.copy("Coaches/coaches.csv", os.path.join(self.tmp, "Coaches/coaches.csv"))
        shutil.copy("Players/all_players_ratings.csv", os.path.join(self.tmp, "Players/all_players_ratings.csv"))
        os.chdir(self.tmp)
        roster.clear_cache()
        from Game import playbook_learning as PL
        self.PL = PL
        self._write = PL.write_save
        PL.write_save = lambda s: None

    def tearDown(self):
        self.PL.write_save = self._write
        os.chdir(self.old)
        shutil.rmtree(self.tmp, ignore_errors=True)
        roster.clear_cache()

    def book(self):
        return self.PL.Book(self.PL.all_players())

    def players_of(self, team, side):
        df = self.PL.offense_players() if side == "OC" else self.PL.defense_players()
        return [str(p) for p in df.loc[df["team"] == team, "player_id"]]

    def swap_coordinator(self, side):
        """Patriots take the Chiefs' coordinator (a different coach, so a real change)."""
        tc = pd.read_csv("Coaches/team_coaches.csv")
        chiefs = tc[(tc["Team"] == "Chiefs") & (tc["Position"] == side)]["Coach"].iloc[0]
        tc.loc[(tc["Team"] == "Patriots") & (tc["Position"] == side), "Coach"] = chiefs
        tc.to_csv("Coaches/team_coaches.csv", index=False)
        roster.clear_cache()

    def test_first_read_only_records_the_staff(self):
        book = self.book()
        self.assertEqual(self.PL._change_of_staff(book), [])
        self.assertTrue(os.path.exists(self.PL.STAFF_PATH))
        self.assertEqual(self.PL._change_of_staff(self.book()), [])                    # same staff: nothing

    def test_new_offensive_coordinator_zeroes_the_unknown_and_keeps_part_of_the_familiar(self):
        PL = self.PL
        PL._change_of_staff(self.book())
        pid, other = self.players_of("Patriots", "OC")[0], self.players_of("Chiefs", "OC")[0]
        self.swap_coordinator("OC")
        new_book = roster.coach_table()["Patriots"]["OC"]
        playbook = PL.offense_playbook(new_book)
        familiar = sorted(playbook)[0]
        outside = next(p for p in PL.OFF_PLAYS if p not in playbook)
        fresh = next(p for p in sorted(playbook)[1:])
        book = self.book()
        book.m[(pid, familiar)], book.m[(pid, outside)], book.m[(other, familiar)] = 80.0, 90.0, 70.0
        book.save()
        book = self.book()
        self.assertEqual(PL._change_of_staff(book), [("Patriots", "OC")])
        self.assertAlmostEqual(book.get(pid, familiar), 80.0 * PL.KEEP_FAMILIAR)
        self.assertEqual(book.get(pid, outside), 0.0)
        self.assertEqual(book.get(pid, fresh), 0.0)                                    # never learned: 0, not the default
        self.assertEqual(book.get(other, familiar), 70.0)                               # other team untouched
        dpid = self.players_of("Patriots", "DC")[0]
        self.assertEqual(book.get(dpid, "cov:cover_3"), book.default(dpid))             # the defense is not touched by an OC change
        self.assertEqual(PL._change_of_staff(self.book()), [])                          # only once

    def test_new_defensive_coordinator_resets_the_defense(self):
        PL = self.PL
        PL._change_of_staff(self.book())
        pid = self.players_of("Patriots", "DC")[0]
        opid = self.players_of("Patriots", "OC")[0]
        coaches, tc = pd.read_csv("Coaches/coaches.csv"), pd.read_csv("Coaches/team_coaches.csv")
        new = tc[(tc["Team"] == "Chiefs") & (tc["Position"] == "DC")]["Coach"].iloc[0]
        col = next(c for c in coaches.columns if c.lower() == "defensive_scheme" or c.lower() == "scheme")
        name = next(c for c in coaches.columns if (coaches[c].astype(str) == str(new)).any())
        coaches.loc[coaches[name].astype(str) == str(new), col] = "3-4 Base"           # the Multiple scheme plays everything: nothing would be unknown
        coaches.to_csv("Coaches/coaches.csv", index=False)
        self.swap_coordinator("DC")
        playbook = PL.defense_playbook(roster.coach_table()["Patriots"]["DC"])
        familiar = sorted(playbook)[0]
        outside = next(k for k in PL.def_keys_all() if k not in playbook)
        book = self.book()
        book.m[(pid, familiar)], book.m[(pid, outside)], book.m[(opid, "short")] = 60.0, 95.0, 77.0
        book.save()
        book = self.book()
        self.assertEqual(PL._change_of_staff(book), [("Patriots", "DC")])
        self.assertAlmostEqual(book.get(pid, familiar), 60.0 * PL.KEEP_FAMILIAR)
        self.assertEqual(book.get(pid, outside), 0.0)
        self.assertEqual(book.get(opid, "short"), 77.0)

    def test_camp_teaches_the_base_defense_to_every_team(self):
        PL = self.PL
        pid = self.players_of("Patriots", "DC")[0]
        keys = PL.ai_base_defense("Patriots")
        self.assertEqual(len(keys), 8)
        other = next(k for k in PL.def_keys_all() if k not in keys)
        before, before_other = self.book().get(pid, keys[0]), self.book().get(pid, other)
        PL.ai_camps({"year": 2030, "team": "Patriots", "phase": "preseason"})
        book = self.book()
        self.assertGreater(book.get(pid, keys[0]), before + 3)
        self.assertAlmostEqual(book.get(pid, other), before_other, places=3)
        self.assertEqual(PL.load_base_defense()["Patriots"], keys)

    def test_the_user_chooses_the_base_defense_and_who_works_on_it(self):
        PL = self.PL
        dp = PL.defense_players()
        mine = list(dp.loc[dp["team"] == "Patriots", "player_id"])
        chosen, left_out = mine[:-1], mine[-1]
        keys = ["front:wide_9", "front:bear", "cov:cover_2", "cov:cover_4", "blitz:corner"]
        save = {"year": 2030, "team": "Patriots", "phase": "preseason"}
        view = PL.defense_camp_view(save)
        self.assertEqual(len(view["keys"]), len(PL.def_keys_all()))
        self.assertTrue(set(view["recommended"]) <= {k["id"] for k in view["keys"]})
        before = {(p, k): self.book().get(p, k) for p in (chosen[0], left_out) for k in keys}
        PL.run_defense_camp(save, keys, chosen)
        book = self.book()
        self.assertGreater(book.get(chosen[0], keys[0]), before[(chosen[0], keys[0])] + 3)
        self.assertEqual(book.get(left_out, keys[0]), before[(left_out, keys[0])])             # not selected: no camp gain
        self.assertEqual(PL.load_base_defense()["Patriots"], keys)
        self.assertTrue(save["defense_camp"]["done"])
        with self.assertRaises(ValueError):
            PL.run_defense_camp(save, keys, chosen)                                            # once a season
        PL.ai_camps(dict(save))                                                                 # the league camp leaves the user's choice alone
        self.assertEqual(PL.load_base_defense()["Patriots"], keys)

    def test_defense_camp_validates_the_choice(self):
        PL = self.PL
        save = {"year": 2030, "team": "Patriots", "phase": "preseason"}
        with self.assertRaises(ValueError):
            PL.run_defense_camp(save, ["front:base"])
        with self.assertRaises(ValueError):
            PL.run_defense_camp(save, ["front:base", "cov:cover_3", "blitz:lb", "nope:x"])

    def test_defenders_learn_from_the_calls_they_face(self):
        import json
        PL = self.PL
        os.makedirs("Games/2030/GameLogs")
        pid = self.players_of("Patriots", "DC")[0]
        events = [{"type": "pass", "situation": {"offense": "Chiefs", "defense": "Patriots"}, "offense_call": {"play": "short"},
                   "defense_call": {"front": "mug", "coverage": "cover_6", "blitz": "corner"}, "on_field": {"offense": [], "defense": [pid]}}] * 12
        with open("Games/2030/GameLogs/G1_events.json", "w", encoding="utf-8") as f:
            json.dump(events, f)
        before = self.book().get(pid, "front:mug")
        PL.week_update({"year": 2030, "team": "Chiefs", "phase": "season", "mode": "gm_coach"}, 1, ["G1"])
        self.assertGreater(self.book().get(pid, "front:mug"), before)
        self.assertGreater(self.book().get(pid, "cov:cover_6"), self.book().default(pid))

    def test_rookie_minicamp_gives_rookies_a_learning_based_bonus_once_a_year(self):
        PL = self.PL
        off, dpl = PL.offense_players(), PL.defense_players()
        ratings = pd.read_csv("Players/all_players_ratings.csv")
        young = pd.concat([off, dpl]).sort_values("age").groupby("team").head(12)["player_id"]          # this season's rookies: first season = age == entry age
        ratings.loc[ratings["player_id"].astype(str).isin(set(young)), "entry_age"] = ratings["age"]
        ratings.to_csv("Players/all_players_ratings.csv", index=False)
        rookies = PL.rookies_of(pd.concat([off, dpl]))
        self.assertTrue(rookies)
        book = self.book()
        learning = dict(zip(off["player_id"], off["learning"]))
        pool = sorted((p for p in rookies if p in learning), key=lambda p: learning[p])
        slow, fast = pool[0], pool[-1]
        vets = [p for p in self.players_of("Patriots", "OC") if p not in rookies]
        team_of = dict(zip(off["player_id"], off["team"]))
        key = lambda p: (PL.load_base().get(team_of[p]) or PL.ai_base_offense(team_of[p]))[0]       # noqa: E731
        before = {p: book.get(p, key(p)) for p in (slow, fast, vets[0])}
        save = {"year": 2030, "team": "Patriots"}
        self.assertGreater(PL.rookie_minicamp(save, book, off, dpl), 0)
        result = save["rookie_minicamp_result"]                                                  # shown in the camp card
        self.assertEqual(result["year"], 2030)
        self.assertTrue(result["mine"] and all(x["after"] > x["before"] for x in result["mine"]))
        gain = lambda p: (book.get(p, key(p)) - before[p]) / (100.0 - before[p])                   # noqa: E731
        self.assertGreater(gain(slow), 0)
        self.assertGreater(gain(fast), gain(slow))                                               # the bonus depends on learning
        self.assertEqual(book.get(vets[0], key(vets[0])), before[vets[0]])                       # veterans do not attend
        self.assertEqual(PL.rookie_minicamp(save, book, off, dpl), 0)                           # once per season

    def test_offseason_decay_also_applies_to_the_defense_playbook(self):
        PL = self.PL
        pid = self.players_of("Patriots", "DC")[0]
        book = self.book()
        default = book.default(pid)
        book.m[(pid, "front:under")] = 90.0
        book.m[(pid, "cov:cover_3")] = 10.0
        book.save()
        PL.offseason_decay()
        book = self.book()
        keep = PL.decay_keep(float(PL.defense_players().set_index("player_id").loc[pid, "learning"]))
        self.assertAlmostEqual(book.get(pid, "front:under"), default + (90.0 - default) * keep, delta=0.1)
        self.assertAlmostEqual(book.get(pid, "cov:cover_3"), default + (10.0 - default) * keep, delta=0.1)

    def test_fast_learners_forget_less_over_the_offseason(self):
        PL = self.PL
        self.assertAlmostEqual(PL.decay_keep(75.0), PL.DECAY_OFFSEASON)
        self.assertGreater(PL.decay_keep(95.0), PL.decay_keep(55.0))
        self.assertLess(PL.decay_keep(30.0), PL.DECAY_OFFSEASON)

    def test_player_sheet_lists_defensive_mastery(self):
        pid = self.players_of("Patriots", "DC")[0]
        rows = self.PL.player_mastery(pid)
        self.assertEqual({r["play"].split(":")[0] for r in rows if not r.get("skill")}, {"front", "cov", "blitz"})     # hors assignations (skill:...)


class DefenseView(unittest.TestCase):
    def test_view_lists_fronts_with_tactics_and_mastery(self):
        from Game import playbook_view
        roster.clear_cache()
        v = playbook_view.defense_team_view({"team": "Patriots"})
        self.assertTrue(v["fronts"] and v["scheme"])
        f = v["fronts"][0]
        self.assertTrue(f["coverages"] and f["blitzes"] and 0 <= f["mastery"] <= 100)
        self.assertEqual(len(v["coverages"]), 7)
        self.assertTrue(any(x["base"] for x in v["fronts"]))

    def test_defense_diagrams_place_eleven_defenders_with_assignments(self):
        from FootballEngine import playbook as PB
        from FootballEngine.playbook import BLITZES, COVERAGES, DEF_FRONTS
        from Game import playbook_view as V
        for front in DEF_FRONTS:
            d = V.defense_diagram(front, "cover_3")
            self.assertEqual(sum(p["group"] in KN.DEFENSE_POSITIONS for p in d["players"]), 11, front)
            self.assertTrue(all(r["kind"] in ("rush", "man", "zone") for r in d["routes"]))
            self.assertGreaterEqual(sum(r["kind"] == "rush" for r in d["routes"]), 3)
        zones = V.defense_diagram("base", "cover_3", personnel="nickel")
        self.assertTrue(any(r["kind"] == "zone" and r["deep"] for r in zones["routes"]))
        man = V.defense_diagram("base", "cover_1", personnel="nickel")
        self.assertTrue(any(r["kind"] == "man" for r in man["routes"]))
        base = sum(r["kind"] == "rush" for r in V.defense_diagram("base", "cover_1", "none", "nickel")["routes"])
        for b, spec in BLITZES.items():
            rush = sum(r["kind"] == "rush" for r in V.defense_diagram("base", "cover_1", b, "nickel")["routes"])
            self.assertEqual(rush, base + (PB.extra_rushers(spec, base) if spec.extra_rushers else 0), b)
        for c in COVERAGES:
            V.defense_diagram("base", c, personnel="dime")

    def test_view_carries_a_diagram_for_every_item(self):
        from Game import playbook_view as V
        v = V.defense_team_view({"team": "Patriots"})
        for item in v["fronts"] + v["coverages"] + v["blitzes"]:
            self.assertTrue(item["diagram"]["players"] and item["diagram"]["routes"], item["key"])


if __name__ == "__main__":
    unittest.main()
