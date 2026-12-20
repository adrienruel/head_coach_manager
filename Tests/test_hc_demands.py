"""Les demandes du head coach : ce que ses schémas réclament et que l'effectif ne donne pas."""
import copy
import os
import unittest

from FootballEngine import roster, schemes as SCH
from Game import hc_demands as H


@unittest.skipUnless(os.path.exists(os.path.join("Rosters", "full_roster.csv")), "no rosters")
class Demands(unittest.TestCase):
    def team(self, off=None, dfn=None):
        t = copy.deepcopy(roster.load_team("Lions"))
        if off:
            t.oc.scheme = off
        if dfn:
            t.dc.scheme = dfn
        return t

    def test_a_cover_3_coach_asks_for_coverage_not_for_blockers(self):
        t = self.team(off="Power Run", dfn="Cover 3 (Seattle)")
        for p in t.players["CB"] + t.players["S"]:                      # une secondary sans niveau
            p.a = {k: (40.0 if isinstance(v, (int, float)) else v) for k, v in p.a.items()}
        d = H.demands(t)
        asked = {x["unit"]: x for x in d["demands"]}
        self.assertIn("zone_cov", asked)
        self.assertEqual(asked["zone_cov"]["scheme"], "Cover 3 (Seattle)")
        self.assertEqual(asked["zone_cov"]["positions"], ["CB", "S"])
        self.assertEqual(asked["zone_cov"]["weakest"]["position"] in ("CB", "S"), True)
        self.assertNotIn("man_cov", asked)                                  # la Cover 3 ne réclame pas de man coverage

    def test_demands_are_sorted_by_what_they_are_worth_and_are_positive(self):
        d = H.demands(self.team(off="Air Raid / Spread", dfn="Press Man"))
        points = [x["points"] for x in d["demands"]]
        self.assertEqual(points, sorted(points, reverse=True))
        self.assertTrue(all(p > 0 for p in points))
        self.assertTrue(all(x["level"] in ("urgent", "weak") for x in d["demands"]))
        self.assertTrue(all(x["level"] in ("ok", "good") for x in d["satisfied"]))

    def test_a_perfect_unit_is_not_asked_for(self):
        t = self.team(dfn="Press Man")
        for p in t.players["CB"] + t.players["S"]:
            p.a = {k: (99.0 if isinstance(v, (int, float)) else v) for k, v in p.a.items()}
        d = H.demands(t)
        self.assertNotIn("man_cov", {x["unit"] for x in d["demands"]})
        self.assertIn("man_cov", {x["unit"] for x in d["satisfied"]})

    def test_levels_follow_the_thresholds(self):
        self.assertEqual(H.level(-1.5), "urgent")
        self.assertEqual(H.level(-0.3), "weak")
        self.assertEqual(H.level(0.3), "ok")
        self.assertEqual(H.level(1.0), "good")

    def test_fixing_everything_is_worth_what_the_scheme_fit_says(self):
        d = H.demands(self.team(off="Power Run", dfn="Cover 3 (Seattle)"))
        self.assertGreaterEqual(sum(x["points"] for x in d["demands"]), 0.0)
        self.assertLessEqual(abs(d["fit"]["offense"]), SCH.SCHEME_FIT_POINTS * SCH.SCHEME_FIT_CAP + 1e-9)

    def test_no_team_no_demands(self):
        self.assertEqual(H.for_save({}), {"available": False})
        self.assertTrue(H.for_save({"team": "Lions"})["available"])

    def test_units_cover_every_scheme_need(self):
        needed = {u for spec in SCH.SCHEME_NEEDS.values() for u in spec["needs"]}
        self.assertTrue(needed <= set(H.UNITS))


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(os.path.exists(os.path.join("Rosters", "full_roster.csv")), "no rosters")
class WantedProfiles(unittest.TestCase):
    def test_every_scheme_describes_every_position_of_its_side(self):
        for name in SCH.OFFENSE_SCHEMES:
            self.assertEqual(set(H.PROFILES[name]), set(H.OFFENSE_POS), name)
        for name in SCH.DEFENSE_SCHEMES:
            self.assertEqual(set(H.PROFILES[name]), set(H.DEFENSE_POS), name)

    def test_key_attributes_exist_on_players(self):
        t = roster.load_team("Lions")
        keys = set(t.players["QB"][0].a)
        for table in H.PROFILES.values():
            for text, attrs in table.values():
                self.assertTrue(text)
                self.assertTrue(set(attrs) <= keys, attrs)

    def test_an_air_raid_offense_wants_an_accurate_qb_and_air_coryell_a_big_arm(self):
        self.assertIn("accuracy", H.PROFILES["Air Raid / Spread"]["QB"][1])
        self.assertIn("arm_talent", H.PROFILES["Air Coryell"]["QB"][1])
        t = copy.deepcopy(roster.load_team("Lions"))
        t.oc.scheme = "Air Coryell"
        qb = next(w for w in H.wants(t) if w["position"] == "QB")
        self.assertIn("arm", qb["attrs"])
        self.assertEqual(len(qb["starters"]), 1)

    def test_identity_shows_the_mentality_of_the_coordinators(self):
        t = roster.load_team("Lions")
        i = H.identity(t)
        self.assertEqual([m["id"] for m in i["offense"]["mentality"]], list(H.OFFENSE_MENTALITY))
        self.assertEqual([m["id"] for m in i["defense"]["mentality"]], list(H.DEFENSE_MENTALITY))
        self.assertTrue(all(0 <= m["value"] <= 100 for m in i["offense"]["mentality"]))
        self.assertTrue(i["offense"]["culture"].get("tagline"))
        d = H.for_save({"team": "Lions"})
        self.assertEqual(len(d["wants"]), len(H.OFFENSE_POS) + len(H.DEFENSE_POS))
        self.assertIn("identity", d)


@unittest.skipUnless(all(os.path.exists(p) for p in ("Rosters/full_roster.csv", "Teams/team_scouts.csv", "Players/attribute_cat.csv")), "no data")
class CoachTypeTag(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import pandas as pd
        cls.save = {"team": "Lions", "team_index": 22, "phase": "season"}
        cls.ratings = pd.read_csv("Players/all_players_ratings.csv", usecols=["player_id", "position"])

    def ids(self, pos):
        return list(self.ratings[self.ratings["position"] == pos]["player_id"])

    def test_only_some_players_get_the_tag_and_only_at_positions_the_schemes_describe(self):
        tags = H.fit_tags(self.save, self.ids("WR") + self.ids("K"))
        self.assertTrue(tags)
        self.assertLess(len(tags), 0.5 * len(self.ids("WR")))                 # une étiquette est une recommandation, pas un état par défaut
        self.assertTrue(all(t["position"] == "WR" for t in tags.values()))     # pas de K ni de P : aucun profil
        self.assertTrue(all(t["level"] in ("good", "ideal") and t["z"] >= H.TAG_GOOD for t in tags.values()))
        self.assertTrue(all(t["level"] == ("ideal" if t["z"] >= H.TAG_IDEAL else "good") for t in tags.values()))

    def test_the_tag_follows_the_scheme_of_the_coordinator(self):
        import copy
        orig = roster.load_team
        try:
            def fake(name):
                t = copy.deepcopy(orig(name))
                t.oc.scheme = "Air Coryell"
                return t
            roster.load_team = fake
            H._REF["teams"] = None
            tags = H.fit_tags(self.save, self.ids("QB"))
        finally:
            roster.load_team = orig
            H._REF["teams"] = None
        self.assertTrue(tags)
        self.assertTrue(all(t["scheme"] == "Air Coryell" for t in tags.values()))

    def test_no_team_or_no_ids_no_tags(self):
        self.assertEqual(H.fit_tags({}, ["PLY1"]), {})
        self.assertEqual(H.fit_tags(self.save, []), {})
        self.assertEqual(H.fit_tags(self.save, ["NOPE"]), {})

    def test_it_reads_what_the_scouts_see_not_the_truth(self):
        ids = self.ids("QB")[:30]
        wanted = {i: ["accuracy", "awareness"] for i in ids}
        seen = H._perceived(self.save, ids, wanted)
        truth = self.ratings.merge(__import__("pandas").read_csv("Players/all_players_ratings.csv", usecols=["player_id", "accuracy"]), on="player_id").set_index("player_id")["accuracy"]
        diffs = [abs(seen[i]["attrs"]["accuracy"] - truth[i]) for i in seen]
        self.assertTrue(any(d > 0 for d in diffs))                           # perçu : bruité, pas la vraie valeur
        self.assertLess(sum(diffs) / len(diffs), 12)                           # mais pas n'importe quoi
