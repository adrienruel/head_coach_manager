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
        self.assertIn("man", C.beats("mesh"))
        self.assertNotIn("cover_3", C.beats("mesh"))             # mesh : -4 contre Cover 3
        self.assertIn("blitz", C.beats("screen"))
        self.assertIn("dime", C.beats("draw"))
        self.assertEqual(C.beats("rpo_bubble_left"), C.beats("bubble_screen") if C.beats("bubble_screen") else C.beats("rpo_bubble_left"))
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
