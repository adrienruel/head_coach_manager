"""
Diagnostic des blessures de match (Game/injury_draw.py) : posé pendant le match, repris tel quel par la semaine.
    python -m unittest Tests.test_injury_draw -v
"""
import unittest
from collections import Counter

import numpy as np
import pandas as pd

from FootballEngine import roster
from Game import body, injury_draw
from Game import player_status as PS


def draw(i, game=1):
    d = injury_draw.InjuryDraw(2026, game, save={})
    d._damage, d._staff = {}, {}                       # sans fichiers : joueur sain, pas de staff
    return d("Colts", roster.Player(str(i), "P", "RB", 80, {"durability": 75.0}))


class InjuryDraw(unittest.TestCase):
    def test_same_game_and_player_same_diagnosis(self):
        self.assertEqual(draw(7), draw(7))
        self.assertNotEqual([draw(i) for i in range(20)], [draw(i, game=2) for i in range(20)])

    def test_levels_follow_the_usual_odds(self):
        seen = [draw(i) for i in range(1000)]
        levels = Counter(x["level"] for x in seen)
        self.assertGreater(levels[1], levels[2])
        self.assertGreater(levels[2], levels[injury_draw.SEASON] * 0.5)
        self.assertTrue(all(x["part"] in body.PARTS for x in seen))
        self.assertTrue(all(x["level"] == injury_draw.level(x["weeks"]) for x in seen))

    def test_the_week_keeps_the_diagnosis_made_on_the_field(self):
        ids = [str(i) for i in range(3)]
        players = pd.DataFrame({"player_id": ids, "team": "Colts", "position": "RB", "starter": True, "age": 25, "durability": 80.0, "exp": 3, "grade": 80.0})
        status = PS.ensure(PS.empty_status(), players, ids)
        seen = {"0": {"part": "knees", "weeks": 5, "complication": False, "hit": 3.0, "level": 2}}
        _, injuries = PS.week_update(status, players, {"Colts": (0.0, 0.0)}, np.random.default_rng(1), game_injuries=seen)
        mine = [i for i in injuries if i["player_id"] == "0"]
        self.assertEqual([(i["part"], i["weeks"], i["cause"]) for i in mine], [("knees", 5, "match")])

    def test_the_coach_sends_him_back_or_rules_him_out(self):
        from FootballEngine.game import Game
        from Tests.test_engine_phase2 import team
        g = Game(team("Patriots"), team("Chiefs"), seed=3)
        p = g.teams["Patriots"].players["RB"][0]
        p.out = True
        record = {"team": "Patriots", "player_id": p.id, "name": p.name, "position": "RB", "play_id": 0, "part": "knees", "weeks": 2, "complication": False, "hit": 1.0, "level": 1}
        g.injuries.append(record)
        self.assertEqual(g.injury_status(record), "evaluating")
        with self.assertRaises(ValueError):
            g.injury_decision(p.id, True)
        g.events.extend([None] * g.EVALUATION)
        speed = p.a["speed"]
        g.injury_decision(p.id, True)
        self.assertEqual((p.out, g.injury_status(record), p.a["speed"]), (False, "back", speed - g.HURT_PENALTY))
        g.injury_decision(p.id, False)
        self.assertEqual((p.out, g.injury_status(record)), (True, "out"))
        self.assertEqual(g.injury_status({**record, "player_id": "other", "level": 2}), "out")


if __name__ == "__main__":
    unittest.main()
