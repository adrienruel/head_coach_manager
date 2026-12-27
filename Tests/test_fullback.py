"""Le fullback : un poste à part entière, voulu selon la philosophie offensive, qu'un RB ou un TE peut tenir sans pénalité de poste."""
import os
import sys
import tempfile
import unittest

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from FootballEngine import playbook as PB, resolve as R  # noqa: E402
from FootballEngine.roster import Player, TeamSheet  # noqa: E402
from Game import fullback  # noqa: E402
from Players import roles  # noqa: E402
from Players.generate_players import fb_generation  # noqa: E402


def mk(pos, i, **a):
    return Player(id=f"{pos}{i}", name=f"{pos}{i}", position=pos, grade=70.0, a=dict(a), role=pos if pos in ("RB", "FB") else "")


def team(fbs=(), rbs=None, tes=None, fb_order=()):
    rbs = rbs if rbs is not None else [mk("RB", 1), mk("RB", 2, run_block_strength=30), mk("RB", 3, run_block_strength=70, run_block_footwork=70, trucking=70, size=80)]
    tes = tes if tes is not None else [mk("TE", 1), mk("TE", 2), mk("TE", 3, run_block_strength=95, run_block_footwork=90, trucking=90, size=99)]
    players = {"QB": [mk("QB", 1)], "RB": rbs, "FB": list(fbs), "TE": tes, "WR": [mk("WR", i) for i in range(1, 6)], "OL": [mk("OL", i) for i in range(1, 8)]}
    return TeamSheet("T", players, fb_order=list(fb_order))


class Position(unittest.TestCase):
    def test_a_team_without_a_fullback_does_not_break_the_needs(self):
        import numpy
        from Teams.team_needs_generate import _need
        self.assertEqual(_need("FB", [], numpy.nan, numpy.nan, 0, 3, 1), "No Need")
        self.assertEqual(_need("FB", [], numpy.nan, numpy.nan, 0, 0, 1), "No Room")
        self.assertEqual(_need("FB", [], numpy.nan, numpy.nan, 1, 2, 1), "Heavy Need")

    def test_roles_follow_the_position(self):
        df = pd.DataFrame({"position": ["RB", "FB", "RB"], "size": [99, 99, 50], "speed": [40, 40, 95], "trucking": [99, 99, 50], "run_block_strength": [99, 99, 30],
                           "run_block_footwork": [99, 99, 30], "agility": [40, 40, 90], "catching": [30, 30, 70], "type": ["", "", ""]})
        self.assertEqual(list(roles.classify(df)), ["RB", "FB", "RB"])            # un RB massif reste un RB : le fullback est un poste
        self.assertTrue(roles.fullback_mask(df).iloc[0])                          # mais la migration le reconnaît

    def test_generated_fullbacks_block(self):
        fb = fb_generation.generate(200, seed=3)
        self.assertEqual(set(fb["position"]), {"FB"})
        self.assertGreater(fb["run_block_strength"].mean(), 70)
        self.assertGreater(fb["size"].mean(), 80)
        self.assertLess(fb["speed"].mean(), 72)
        self.assertEqual(set(fb["type"]), set(fb_generation.TYPES))
        self.assertTrue((fb_generation.generate(30, prospect=True)["age"] <= 24).all())


class Philosophy(unittest.TestCase):
    def test_wanted_by_scheme(self):
        self.assertEqual(fullback.count_for("Air Raid / Spread"), 0)
        self.assertEqual(fullback.count_for("Wide Zone (Shanahan)"), 1)
        self.assertEqual(fullback.count_for("Power Run"), 2)
        self.assertGreater(fullback.share("Power Run"), fullback.share("West Coast") - 0.2)
        self.assertLess(fullback.share("Air Raid / Spread"), fullback.NONE_BELOW)

    def test_limits_per_team(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "p.csv")
            pd.DataFrame({"Team": ["A", "B", "C"], "Off_philo": ["Air Raid / Spread", "Wide Zone (Shanahan)", "Power Run"]}).to_csv(path)
            self.assertEqual(fullback.limits("A", path), (0, 0, 1))
            self.assertEqual(fullback.limits("B", path), (1, 2, 1))
            self.assertEqual(fullback.limits("C", path), (2, 3, 2))
            self.assertEqual(fullback.limits("unknown", path)[0], 1)              # équipe sans philosophie : un fullback comme tout le monde


class Slot(unittest.TestCase):
    def test_a_real_fullback_takes_the_slot(self):
        t = team(fbs=[mk("FB", 1)])
        u = R.build_off_unit(t, PB.OFF_PERSONNEL["21"], "run", 3)
        self.assertEqual(u.fb.position, "FB")
        self.assertEqual(u.rbs[-1], u.fb)
        self.assertEqual(len(u.rbs), 2)
        self.assertEqual(len({p.id for p in u.everyone()}), 11)

    def test_one_back_sets_have_no_fullback(self):
        u = R.build_off_unit(team(fbs=[mk("FB", 1)]), PB.OFF_PERSONNEL["11"], "run", 3)
        self.assertIsNone(u.fb)
        self.assertEqual(len(u.rbs), 1)

    def test_without_a_fullback_the_best_blocker_of_the_rest_plays(self):
        u = R.build_off_unit(team(), PB.OFF_PERSONNEL["22"], "run", 1)
        self.assertIsNotNone(u.fb)
        self.assertEqual(u.fb.id, "TE3")                                          # le TE de réserve qui bloque le mieux, sans pénalité de poste
        self.assertEqual(u.fb.misfit, 0.0)
        self.assertEqual(len({p.id for p in u.everyone()}), 11)

    def test_the_players_choice_wins(self):
        t = team(fbs=[mk("FB", 1)], fb_order=["RB3", "FB1"])
        self.assertEqual(R.build_off_unit(t, PB.OFF_PERSONNEL["21"], "run", 3).fb.id, "RB3")
        t = team(fbs=[mk("FB", 1)], fb_order=["TE3"])
        self.assertEqual(R.build_off_unit(t, PB.OFF_PERSONNEL["21"], "run", 3).fb.id, "TE3")

    def test_a_tired_choice_is_replaced(self):
        t = team(fbs=[mk("FB", 1)], fb_order=["RB3"])
        t.players["RB"][2].resting = True
        self.assertEqual(R.build_off_unit(t, PB.OFF_PERSONNEL["21"], "run", 3).fb.id, "FB1")

    def test_lead_blocking_decides_in_the_run_game(self):
        good = mk("FB", 1, run_block_strength=95, run_block_footwork=90, trucking=90, size=95)
        bad = mk("FB", 1, run_block_strength=20, run_block_footwork=20, trucking=20, size=60)
        self.assertGreater(R.lead_block(good), R.lead_block(bad) + 40)


class Depth(unittest.TestCase):
    def test_depth_accepts_rb_and_te_at_fb_only(self):
        from Game import views
        self.assertEqual(views.DEPTH_ELIGIBLE["FB"], ("FB", "RB", "TE"))
        self.assertNotIn("QB", views.DEPTH_ELIGIBLE["FB"])
        self.assertNotIn("RB", views.DEPTH_ELIGIBLE.get("TE", ()))


if __name__ == "__main__":
    unittest.main()
