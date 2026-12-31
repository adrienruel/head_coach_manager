"""Salle vidéo (Game/film_room.py) et échelle de mots (Game/levels.py)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from FootballEngine import roster
from FootballEngine.game import simulate_game
from Game import chemistry, film_room as F, hidden_read, levels


class Levels(unittest.TestCase):
    def test_seven_words_in_order(self):
        self.assertEqual([levels.label(v) for v in (5, 25, 40, 55, 70, 85, 97)], list(levels.NAMES))
        for cuts in (*hidden_read.CUTS.values(), chemistry.LEAD_CUTS):
            e = levels.edges(*cuts)
            self.assertEqual(sorted(e), list(e))
            self.assertLess(e[-1], 99)


class FilmRoom(unittest.TestCase):
    def test_every_snap_is_there_and_nothing_the_camera_cannot_see(self):
        r = simulate_game(roster.load_team("Bears"), roster.load_team("Lions"), seed=3, keep_traces=False)
        events = [e.to_dict() for e in r.events]
        rows = [dict(zip(F.FIELDS, x)) for x in F.snaps(events, "Bears", 4, "Lions")]
        self.assertEqual(len(rows), sum(e["type"] in ("run", "pass", "sack") for e in events))
        self.assertEqual({x["side"] for x in rows}, {"offense", "defense"})
        self.assertFalse({"mastery", "known", "baited", "sit", "tags"} & set(F.FIELDS))
        for x in rows:
            self.assertNotEqual((x["form"], x["cov"], x["play"]), ("?", "?", ""))
            self.assertIn(x["result"], ("Sack", "Touchdown", "Interception", "Fumble lost", "Complete", "Incomplete", "Scramble", "Run"))
        self.assertEqual(rows[0]["diff"], 0)
        tonight = [dict(zip(F.FIELDS, x)) for x in F.snaps(events, "Bears", 4, "Lions", tonight=True)]
        self.assertEqual({x["film"] for x in tonight}, {"Tonight"})
        self.assertEqual([x["id"] for x in tonight], sorted(x["id"] for x in tonight))
        self.assertEqual({x["id"] for x in rows}, {None})


if __name__ == "__main__":
    unittest.main()
