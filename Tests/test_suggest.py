"""Suggestions du staff (FootballEngine/suggest.py) : variées, valides, et sans aucun effet sur le match."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import ai, concepts, roster, suggest  # noqa: E402
from FootballEngine.game import Game  # noqa: E402


class Coach:
    """Laisse le staff décider ; regarde (ou non) les suggestions avant chaque action."""

    def __init__(self, look):
        self.look, self.off, self.dfn = look, [], []

    def offense_call(self, s, game):
        if self.look:
            self.off.append((s, suggest.offense(game, s)))

    def defense_call(self, s, off_personnel, game):
        if self.look:
            self.dfn.append(suggest.defense(game, s, off_personnel))

    def snap_elapsed(self):
        return 25.0


def play(look, seed=4):
    c = Coach(look)
    r = Game(roster.load_team("Bears"), roster.load_team("Chiefs"), seed=seed, controllers={"Bears": c}, engine="2d", real_clock=True).play()
    return c, [(e.type, e.result, e.yards, e.seconds, str(e.players)) for e in r.events]


class Suggestions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.coach, cls.seen = play(True)

    def test_looking_never_changes_the_match(self):
        self.assertEqual(self.seen, play(False)[1])

    def test_offense_gets_varied_and_valid_calls(self):
        self.assertGreater(len(self.coach.off), 30)
        for s, calls in self.coach.off:
            self.assertTrue(2 <= len(calls) <= 4, calls)           # deux seulement quand peu de concepts conviennent à la situation
            self.assertEqual(len({concepts.PLAY_CONCEPT.get(c["play"], c["play"]) for c in calls}), len(calls))
            for c in calls:
                ai.validate_off_call(ai.OffCall(c["personnel"], c["kind"], c["play"], c["tag"] or None, c["formation"] or None, c["motion"] or None))
        both = sum({c["kind"] for c in calls} == {"run", "pass"} for _, calls in self.coach.off)
        self.assertGreater(both / len(self.coach.off), 0.95)

    def test_staff_sheet_covers_every_situation(self):
        from FootballEngine import callsheet
        g = Game(roster.load_team("Bears"), roster.load_team("Chiefs"), seed=4)
        state = g.rng.getstate()
        out = suggest.sheet(g, "Bears")
        self.assertEqual(g.rng.getstate(), state)
        self.assertEqual(set(out), set(callsheet.SITUATIONS))
        self.assertEqual(callsheet.validate_sheet(out).keys(), out.keys())
        for calls in out.values():
            self.assertGreaterEqual(len({c["play"] for c in calls}), 3)

    def test_defense_gets_different_coverages(self):
        for calls in self.coach.dfn:
            self.assertEqual(len({c["coverage"] for c in calls}), len(calls))
            for c in calls:
                ai.validate_def_call(ai.DefCall(c["personnel"], c["coverage"], c["blitz"], tuple(c["tags"]), c["press"], front=c["front"], show=c["show"]))


if __name__ == "__main__":
    unittest.main()
