"""Scènes d'affichage (FootballEngine/scenes2d.py) : toutes les actions ont une trace, elle raconte le bon résultat et ne change jamais le match."""
import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import geometry as G, roster, scenes2d as SC, view2d  # noqa: E402
from FootballEngine.game import Game, simulate_game  # noqa: E402

PAIRS = (("Bears", "Chiefs"), ("Patriots", "Bills"), ("Eagles", "Cowboys"))


def play(i):
    a, b = PAIRS[i % len(PAIRS)]
    return simulate_game(roster.load_team(a), roster.load_team(b), seed=i, engine="2d", keep_traces=True)


def summary(r):
    return [(e.type, e.result, e.yards, e.seconds, tuple(e.flags), str(e.players), str(e.score_after)) for e in r.events]


def mark(t, *kinds):
    return next((m for m in t["marks"] if m["type"] in kinds), None)


class Match(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.games = [play(i) for i in range(6)]
        cls.events = [e for r in cls.games for e in r.events]

    def test_every_action_can_be_seen(self):
        missing = [(e.type, e.result) for e in self.events if e.trace is None and e.type not in ("timeout", "injury") and "tacked_on" not in e.flags]      # faute ajoutée au bout : montrée pendant l'action
        self.assertEqual(missing, [])

    def test_the_scenes_never_change_the_match(self):
        with mock.patch.object(Game, "_scene", lambda *a, **k: None):
            bare = [play(i) for i in range(6)]
        self.assertEqual([summary(r) for r in self.games], [summary(r) for r in bare])

    def test_a_good_kick_goes_between_the_posts_and_a_missed_one_does_not(self):
        n = 0
        for e in self.events:
            if e.type not in ("field_goal", "extra_point"):
                continue
            t, sc = e.trace, e.trace["scale"]
            m = mark(t, "good", "no_good")
            if m is None:                                             # contré
                self.assertIsNotNone(mark(t, "block"))
                self.assertEqual(e.result, "blocked")
                continue
            x, y, z = (v / sc for v in t["ball"][int(round(m["t"] / t["dt"]))])
            inside = abs(y - G.MID) < SC.POST_HALF and z > SC.BAR
            self.assertEqual(inside, e.result == "good", (e.result, x, y, z))
            self.assertAlmostEqual(x, SC.POST_X, delta=3.0)
            n += 1
        self.assertGreater(n, 15)

    def test_positions_are_continuous(self):
        """Personne ne se téléporte dans une scène (plus de 3 yards en un dixième de seconde ; un duel de blocage qui se dénoue déplace déjà un joueur d'environ 2,5 yards)."""
        for e in self.events:
            t = e.trace
            if not t or not t.get("scene") or t["scene"] == "two_point":
                continue
            sc = t["scale"]
            for a, b in zip(t["frames"], t["frames"][1:]):
                for i in range(0, len(a), 2):
                    self.assertLess(((a[i] - b[i]) ** 2 + (a[i + 1] - b[i + 1]) ** 2) ** 0.5 / sc, 3.0, (e.type, t["scene"], t["players"][i // 2]["label"]))

    def test_the_view_carries_the_scoreboard_and_the_scene(self):
        for e in self.events:
            if e.type == "field_goal":
                v = view2d.play_view(e)
                self.assertEqual(v["trace"]["scene"], "kick")
                self.assertEqual(sum(v["score"].values()) - sum(v["before"].values()), 3 if e.result == "good" else 6 if e.touchdown else 0)


class RareCases(unittest.TestCase):
    def setUp(self):
        self.a, self.b = roster.load_team("Bears").fresh(), roster.load_team("Chiefs").fresh()

    def test_blocks_spike_and_two_points(self):
        self.assertIsNotNone(mark(SC.place_kick(self.a, self.b, 70.0, 26.0, False, True, (1,)), "block"))
        self.assertIsNotNone(mark(SC.blocked_punt(self.a, self.b, 30.0, 26.0, (1,)), "block"))
        self.assertIsNotNone(mark(SC.spike(self.a, self.b, 60.0, 26.0), "incomplete"))
        for good in (True, False):
            t = SC.two_point(self.a, self.b, good, (3,))
            self.assertEqual(max(b[0] for b in t["ball"]) / t["scale"] >= 99.5, good)

    def test_dead_punts(self):
        for how, spot in (("touchback", 20), ("fair_catch", 6), ("return", 15), ("touchdown", 1)):
            t = SC.dead_punt(self.a, self.b, self.b.best("P"), 60.0, 54.0, how, spot, (2,))
            end = t["ball"][-1][0] / t["scale"]
            self.assertTrue({"touchback": end < 0, "fair_catch": 4 < end < 8, "return": 13 < end < 17, "touchdown": end >= 100}[how], (how, end))


class Numbers(unittest.TestCase):
    def test_numbers_are_unique_and_stable(self):
        ps = [(p.id, p.position) for lst in roster.load_team("Bears").players.values() for p in lst]
        a, b = view2d.jersey_numbers(ps), view2d.jersey_numbers(list(reversed(ps)))
        self.assertEqual(a, b)
        self.assertEqual(len(set(a.values())), len(ps))
        self.assertTrue(all(1 <= n <= 99 for n in a.values()))


if __name__ == "__main__":
    unittest.main()
