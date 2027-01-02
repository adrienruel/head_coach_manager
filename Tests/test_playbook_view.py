"""Schémas du playbook (Game/playbook_view.py) : chaque jeu offensif a un schéma complet, sans données de partie.
    python -m unittest Tests.test_playbook_view -v
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from FootballEngine.playbook import PASS_CONCEPTS, RUN_PLAYS  # noqa: E402
from Game import playbook_view as pv  # noqa: E402


class PlaybookDiagrams(unittest.TestCase):
    def test_every_play_has_eleven_players_and_a_category(self):
        cats = {c for c, _ in pv.CATEGORIES}
        for pid in list(RUN_PLAYS) + list(PASS_CONCEPTS):
            d = pv.diagram(pid)
            self.assertEqual(len(d["players"]), 11, pid)
            self.assertIn(pv.category(pid), cats, pid)
            self.assertTrue(d["routes"], pid)

    def test_passes_have_routes_that_go_downfield(self):
        for pid in PASS_CONCEPTS:
            deepest = max(p[1] for r in pv.diagram(pid)["routes"] if r["kind"] == "route" for p in r["pts"])
            self.assertGreater(deepest, 3, pid)

    def test_the_numbered_reads_are_the_ones_the_engine_follows(self):
        from types import SimpleNamespace as NS
        from FootballEngine import pass_reads as PR
        for pid in PASS_CONCEPTS:
            d = pv.diagram(pid)
            routes = [r for r in d["routes"] if r["kind"] == "route"]
            first = {r["label"] for r in routes if r.get("read") == 1}
            second = {r["label"] for r in routes if r.get("read") == 2}
            self.assertTrue(first, pid)
            if pid not in PR.READS:                                          # écran : une seule cible
                self.assertEqual((len(first), second), (1, set()), pid)
                continue
            self.assertTrue(second, pid)
            out = next((r["pts"][-1][0] for r in d["routes"] if r["kind"] == "qb"), None)
            mid = pv.G.FIELD_W / 2
            roll = 0.0 if out is None or pid not in pv.plays2d.BOOT_CONCEPTS else 1.0 if out > mid else -1.0
            men = [NS(state="route", p=r["label"], route=[(r["pts"] or [r["start"]])[-1][::-1]], info={"route": r["route"]}) for r in routes]
            order = PR.order(pid, men, [], roll, mid)
            self.assertEqual(set(order[:len(first)]), first, pid)
            self.assertEqual(set(order[len(first):len(first) + len(second)]), second, pid)

    def test_run_direction_follows_the_play(self):
        mid = pv.G.MID
        left = pv.diagram("inside_left")["routes"][0]["pts"][-1][0]
        right = pv.diagram("inside_right")["routes"][0]["pts"][-1][0]
        self.assertLess(left, mid)       # gauche = à gauche de l'écran
        self.assertGreater(right, mid)


class PlaybookArchitecture(unittest.TestCase):
    """Deux axes : formations d'un côté, concepts de l'autre ; chaque jeu a un concept et les défenses qu'il bat."""

    @classmethod
    def setUpClass(cls):
        from FootballEngine import roster
        cls.data = pv.view({"team": sorted(roster.coach_table())[0]})

    def test_every_play_has_one_concept_and_the_concept_lists_it(self):
        from FootballEngine import concepts as C
        for pid in list(RUN_PLAYS) + list(PASS_CONCEPTS):
            self.assertIn(pid, C.PLAY_CONCEPT, pid)
        self.assertEqual(sum(len(c.plays) for c in C.CONCEPTS.values()), len(C.PLAY_CONCEPT))   # aucun jeu dans deux concepts
        for p in self.data["plays"]:
            self.assertIn(p["id"], next(c for c in self.data["concepts"] if c["id"] == p["concept"])["plays"])

    def test_beats_come_from_the_engine_data(self):
        from FootballEngine import concepts as C
        self.assertTrue({"man", "two_man", "cover_1"} & set(C.beats("mesh")))
        fit = PASS_CONCEPTS["mesh"].fit
        self.assertGreater(max(fit.get(k, 0.0) for k in ("man", "two_man", "cover_1")), fit.get("cover_3", 0.0))
        self.assertIn("blitz", C.beats("screen"))
        self.assertIn("cover_3", C.beats("sail"))
        self.assertIn("dime", C.beats("draw"))
        self.assertTrue(set(C.beats("bubble_screen")) <= set(C.beats("rpo_bubble_left")))
        for k in C.beats("smash"):
            self.assertIn(k, C.DEFENSES)

    def test_formation_view_lists_every_play_once_per_formation(self):
        by = {f["id"]: f for f in self.data["formations"]}
        for p in self.data["plays"]:
            self.assertTrue(p["formations"], p["id"])
            for f in p["formations"]:
                self.assertIn(p["id"], by[f]["plays"], (p["id"], f))
        self.assertTrue(all(f["plays"] for f in self.data["formations"] if f["id"] in ("shotgun", "under_center", "pistol", "doubles")))

    def test_defense_view_is_sorted_by_advantage_and_consistent_with_beats(self):
        plays = {p["id"]: p for p in self.data["plays"]}
        for d in self.data["defenses"]:
            fits = [plays[i]["fits"][d["id"]] for i in d["plays"]]
            self.assertEqual(fits, sorted(fits, reverse=True), d["id"])
            for i in d["plays"]:
                self.assertIn(d["id"], plays[i]["beats"])
        self.assertTrue(any(d["plays"] for d in self.data["defenses"] if d["id"] == "cover_3"))

    def test_grand_types_cover_all_plays(self):
        ids = {c["id"] for c in self.data["categories"]}
        self.assertTrue({"run", "option", "screen", "pass_short", "pass_intermediate", "pass_deep", "play_action", "trick"} <= ids)
        for p in self.data["plays"]:
            self.assertIn(p["category"], ids, p["id"])
        self.assertEqual(next(p for p in self.data["plays"] if p["id"] == "read_option_left")["category"], "option")
        self.assertEqual(next(p for p in self.data["plays"] if p["id"] == "tunnel_screen")["category"], "screen")


if __name__ == "__main__":
    unittest.main()


class FormationsAreAlignments(unittest.TestCase):
    """Une formation est un alignement (I-formation, Strong I, Twins...) ; sous le centre / shotgun / pistol est le snap."""

    def test_every_engine_key_has_a_formation_and_a_snap(self):
        from FootballEngine.playbook import FORMATIONS, SNAPS
        for k, f in FORMATIONS.items():
            self.assertIn(f["snap"], SNAPS, k)
            self.assertTrue(f["set"] and f["set_label"], k)

    def test_the_view_lists_alignments_not_snaps(self):
        sets = {f["id"]: f for f in pv.formations()}
        for snap in ("under_center", "shotgun", "pistol"):
            self.assertNotIn(snap, sets)
        for sid in ("singleback", "i_form", "strong_i", "weak_i", "pro_set", "twins", "trips", "bunch", "empty", "ace"):
            self.assertIn(sid, sets)
        self.assertEqual(set(sets["singleback"]["snaps"]), {"under_center", "shotgun", "pistol"})

    def test_under_center_with_two_backs_is_an_i_formation(self):
        from FootballEngine.playbook import canonical_formation
        self.assertEqual(canonical_formation("under_center", "21"), "i_form")
        self.assertEqual(canonical_formation("under_center", "11"), "under_center")
        self.assertEqual(canonical_formation("shotgun", "21"), "shotgun")

    def test_i_form_family_is_legal_and_has_plays(self):
        from FootballEngine.playbook import OFF_PERSONNEL, formation_allowed
        for f in ("i_form", "weak_i", "twins"):
            self.assertTrue(any(formation_allowed(f, c, "run") for c in OFF_PERSONNEL), f)
        self.assertFalse(formation_allowed("i_form", "11", "run"))        # un seul back : pas de I
        data = pv.view({"team": sorted(__import__("FootballEngine.roster", fromlist=["x"]).coach_table())[0]})
        by = {f["id"]: f for f in data["formations"]}
        for sid in ("i_form", "weak_i", "twins"):
            self.assertGreater(len(by[sid]["plays"]), 10, sid)

    def test_games_never_report_a_two_back_under_center_as_singleback(self):
        from FootballEngine import roster
        from FootballEngine.game import simulate_game
        res = simulate_game(roster.load_team("Chiefs"), roster.load_team("Eagles"), seed=3, engine="2d")
        seen = set()
        for e in res.events:
            c = e.offense_call
            if c.get("formation"):
                seen.add(c["formation"])
                if c["personnel"] in ("20", "21", "22"):
                    self.assertNotEqual(c["formation"], "under_center", c)
        self.assertTrue(seen)
