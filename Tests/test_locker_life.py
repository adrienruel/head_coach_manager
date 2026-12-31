"""La vie du vestiaire (Game/locker_life.py) : la spirale se casse, l'euphorie se paie, le joueur tranche au plus deux fois par mois."""
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from Game import locker_life as L


def state(**k):
    return {"all": ["1", "2"], "morale": 60.0, "streak": 0, "wins": 5, "week": 8, "next": "Bears", "pick": .3, "gap": 0.0, "lead": 0.0, "hc": 0.0, "captain": "Joe", "slump": ("1", "Al"), "star": ("2", "Bo"), "slump_line": "", "star_line": "", "unit": ("offensive", 3, "Al Coach"), "worn": True, **k}


def keys(**k):
    out = set()
    for i in range(80):
        s = L._scene(state(**k), np.random.default_rng(i))
        out.add(s["key"] if s else None)
    return out


class Scenes(unittest.TestCase):
    def test_nothing_happens_in_a_quiet_room(self):
        self.assertEqual(keys(), {None})

    def test_low_room_fights_back(self):
        self.assertEqual(keys(morale=45.0, streak=-3, gap=-9.0), {"meeting", "bench", "trap"})

    def test_high_room_has_its_own_troubles(self):
        self.assertEqual(keys(morale=72.0, streak=5, gap=9.0, wins=8, week=10), {"sleep", "ego", "courted", "tired"})

    def test_every_choice_can_work_or_fail_and_is_explained(self):
        for k in (dict(morale=45.0, streak=-3, gap=-9.0), dict(morale=45.0, slump=None, next=None), dict(morale=72.0, streak=5, gap=9.0, wins=8, week=10)):
            for i in range(40):
                s = L._scene(state(**k), np.random.default_rng(i))
                self.assertGreaterEqual(len(s["options"]), 2)
                for o in s["options"]:
                    self.assertTrue(0.05 <= o["odds"] <= 0.95 and o["hint"][0] in "+-" and o["line"] != o["sour"])
                    self.assertGreater(L._worth(o["good"]), L._worth(o["bad"]))

    def test_leaders_make_the_meeting_work(self):
        def odds(lead):
            return L._scene(state(streak=-3, slump=None, next=None, lead=lead), np.random.default_rng(1))["options"][0]["odds"]
        self.assertGreater(odds(1.0), odds(-1.0) + 0.4)

    def test_events_follow_the_facts(self):
        high = dict(morale=72.0, streak=5, gap=0.0, wins=8, week=10)
        self.assertNotIn("bench", keys(morale=45.0, slump=None))                    # personne sous son niveau : personne n'est remis en cause
        self.assertNotIn("courted", keys(**high, unit=None))                         # ni attaque ni défense dans les huit meilleures
        self.assertNotIn("tired", keys(**high, worn=False))
        self.assertNotIn("ego", keys(**high, star=None))
        self.assertIsNone(L._courted({"Bears": (20, 15)}, "Bears", {}))

    def test_match_effect_is_given_back(self):
        save, out = {"year": 2026}, {"players": {}, "chem": {}, "wear": {}}
        L._spread(out, "Bears", ["1", "2"], {"match": 13.0, "morale": 2.0}, 1.0, save)
        self.assertEqual(out["players"], {"1": 15.0, "2": 15.0})
        self.assertEqual(save["locker_undo"], {"Bears": 13.0})


if __name__ == "__main__":
    unittest.main()
