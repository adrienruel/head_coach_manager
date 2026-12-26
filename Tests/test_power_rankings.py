"""
Power rankings (Game/power_rankings.py) : l'effectif d'abord, puis les résultats ; mouvements, blessés, fin de saison.
    python -m unittest Tests.test_power_rankings -v
"""
import unittest
from unittest import mock

from Game import power_rankings as PW
from Game.core import teams_info

TEAMS = teams_info()["Team"].tolist()
A, B, C, D = TEAMS[:4]


class Rate(unittest.TestCase):
    def test_results_take_over_from_the_roster(self):
        prior = {A: 4.0, B: -4.0}
        start = PW.rate(TEAMS, prior, [], 0)
        self.assertEqual(max(start, key=start.get), A)
        games = [(w, B, t, 31, 10) for w, t in enumerate(TEAMS[4:14], 1)] + [(w, A, t, 10, 27) for w, t in enumerate(TEAMS[14:24], 1)]
        late = PW.rate(TEAMS, prior, games, 10)
        self.assertGreater(late[B], late[A])

    def test_blowouts_are_capped_and_opponents_matter(self):
        self.assertAlmostEqual(PW.rate(TEAMS, {}, [(1, A, B, 70, 0)], 1)[A], PW.rate(TEAMS, {}, [(1, A, B, 35, 0)], 1)[A])
        r = PW.rate(TEAMS, {C: 8.0, D: -8.0}, [(1, A, C, 24, 20), (1, B, D, 24, 20)], 1)
        self.assertGreater(r[A], r[B])


class Build(unittest.TestCase):
    def setUp(self):
        self.games, self.finals = [], {}
        for name, fn in (("_games", lambda y: self.games), ("_finals", lambda y: self.finals), ("_last_regular", lambda y: 18), ("_last_year", lambda y: {}),
                         ("_roster", lambda s: ({t: -i / 10 for i, t in enumerate(TEAMS)}, {}, {A: [("QB", "X")]}))):
            p = mock.patch.object(PW, name, fn)
            p.start()
            self.addCleanup(p.stop)
        self.save = {"year": 2026, "team": B, "phase": "season"}

    def test_first_ranking_then_moves(self):
        d = PW.update(self.save)
        self.assertEqual([r["rank"] for r in d["rows"]], list(range(1, 33)))
        self.assertIn("Preseason", d["label"])
        self.assertIn("quarterback", next(r for r in d["rows"] if r["team"] == A)["text"])
        last = d["rows"][-1]["team"]
        self.games = [(1, last, A, 45, 3)]
        d = PW.update(self.save)
        me = next(r for r in d["rows"] if r["team"] == last)
        self.assertEqual((me["prev"], me["record"], len(d["history"][last])), (32, "1-0", 2))
        self.assertLess(me["rank"], 32)
        again = PW.update(self.save)                                            # la même semaine : rien ne bouge
        self.assertEqual([(r["team"], r["prev"]) for r in again["rows"]], [(r["team"], r["prev"]) for r in d["rows"]])
        self.assertEqual(len(again["history"][last]), 2)
        self.assertEqual(PW.view(self.save)["riser"]["team"], last)

    def test_champion_first_and_switch(self):
        self.games = [(19, C, D, 20, 17)]
        self.finals = {TEAMS[20]: "Champions.", TEAMS[21]: "One win short."}
        self.assertEqual(PW.update(self.save)["rows"][0]["team"], TEAMS[20])
        self.save["rankings"] = False
        self.assertIsNone(PW.update(self.save))
        self.assertEqual(PW.view(self.save), {"on": False})
        self.assertIsNone(PW.update({"year": 2026, "team": None}))


if __name__ == "__main__":
    unittest.main()
