"""
Coups de pied bloqués : punts, field goals et extra points. Le travail des équipes spéciales (préparation, connaissance de la phase) en fait bloquer plus et en fait subir moins.
    python -m unittest Tests.test_blocked_kicks -v
"""
import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import punt_calls as PC, render_text, rerun, roster, special_teams as ST, view2d  # noqa: E402
from FootballEngine.game import Game  # noqa: E402
from Game import boxscore, weekly_report  # noqa: E402

A, B = "Bears", "Chiefs"


def game(seed=1, engine="abstract", traces=False):
    return Game(roster.load_team(A), roster.load_team(B), seed=seed, engine=engine, keep_traces=traces)


def level(team, ready, known):
    team.st_ready = ready
    for p in (p for lst in team.players.values() for p in lst):
        p.mastery = {**(p.mastery or {}), **{ST.mastery_key(ph): known for ph in ST.PHASES}}
    return team


class Work(unittest.TestCase):
    def factor(self, rushing, protecting):
        g = game()
        level(g.teams[A], *protecting), level(g.teams[B], *rushing)
        with mock.patch.dict(ST.BLOCK_WEIGHT, skill=0.0):                    # à talent égal : seuls le travail et la connaissance changent
            return g._block_edge(B, A, False), g._block_edge(B, A, True)

    def test_practice_and_knowledge_block_more_kicks(self):
        for hard, normal, easy in zip(self.factor((95, 80), (70, 57)), self.factor((70, 57), (70, 57)), self.factor((50, 40), (70, 57))):
            self.assertGreater(hard, 1.7 * normal)
            self.assertLess(easy, 0.75 * normal)

    def test_practice_and_knowledge_protect_your_own_kicks(self):
        for good, bad in zip(self.factor((70, 57), (95, 80)), self.factor((70, 57), (50, 40))):
            self.assertLess(2.5 * good, bad)

    def test_the_effect_is_bounded(self):
        self.assertAlmostEqual(ST.block_factor(9.0), ST.block_factor(ST.BLOCK_EDGE_MAX))
        self.assertLessEqual(PC.kick_block_chance(60, 100.0), 0.15)

    def test_the_practice_screen_follows(self):
        low, high = ST.block_outlook(level(roster.load_team(A), 50, 40)), ST.block_outlook(level(roster.load_team(A), 95, 80))
        for k in ("fg", "punt"):
            self.assertGreater(high[k], low[k])
            self.assertLess(high["own_" + k], low["own_" + k])


class Rates(unittest.TestCase):
    def test_a_long_kick_is_blocked_more_often_and_the_scoring_rate_does_not_move(self):
        self.assertGreater(PC.kick_block_chance(52), 1.5 * PC.kick_block_chance(33))
        g = game()
        for d, p in ((33, 0.94), (45, 0.83), (55, 0.60)):
            self.assertAlmostEqual(g._unblocked(p, d) * (1 - PC.kick_block_chance(d)), p, places=6)


class Kicks(unittest.TestCase):
    def kick(self, engine="abstract", td=False, back=0, by=True):
        g = game(engine=engine, traces=engine == "2d")
        g.offense, g.yard, g.down, g.dist, g.clock = A, 72, 4, 8, 500
        lb = g.teams[B].players["LB"][0]
        rusher = dict(ST.unit(g.teams[B], "FGB"))["R4"]
        picked = {"blocker": rusher, "by": lb if by else None, "x": 63 if by else 65, "back": 63 if td else back, "td": td, "safety": False}
        with mock.patch.object(g, "_kick_block", side_effect=[dict(picked), None, None]):
            g._field_goal(g.teams[A], g.teams[A].best("K"), 45)
        return g, next(e for e in g.events if e.type == "field_goal"), rusher, lb

    def test_the_defense_takes_over_where_it_recovers(self):
        g, e, rusher, _ = self.kick(by=False)
        self.assertEqual((e.result, e.points, g.offense, g.yard, g.down), ("blocked", 0, B, 35, 1))
        self.assertEqual(g.stats[rusher.id]["kick_blocks"], 1)
        self.assertIn("BLOCKED by", render_text.describe(e))
        g, e, _, _ = self.kick(back=12)
        self.assertEqual((g.offense, g.yard), (B, 49))
        self.assertIn("returns it 12 yards", render_text.describe(e))

    def test_returned_all_the_way(self):
        g, e, _, lb = self.kick(td=True)
        self.assertTrue(e.touchdown)
        self.assertEqual((g.score[A], g._kicking_team), (0, B))
        self.assertGreaterEqual(g.score[B], 6)
        log = [x.to_dict() for x in g.events]
        top = boxscore.scoring_summary(log, A, B)[0]
        self.assertEqual(top["team"], B)
        self.assertIn("blocked field goal return", top["text"])
        self.assertIn("blocks the 45-yard field goal", weekly_report.tell(2030, "G1", {"flags": [], "yards": 45, **log[0]}))
        self.assertEqual(g.stats[lb.id]["def_td"], 1)

    def test_an_extra_point_can_come_back_for_two(self):
        g = game()
        lb = g.teams[B].players["LB"][0]
        picked = {"blocker": lb, "by": lb, "x": 76, "back": 76, "td": True, "safety": False}
        with mock.patch.object(g, "_kick_block", lambda *a: dict(picked)), mock.patch("FootballEngine.ai.two_point_choice", lambda *a: False):
            g._conversion(A)
        e = g.events[-1]
        self.assertEqual((e.type, e.result, e.points, g.score[A], g.score[B]), ("extra_point", "blocked", 2, 0, 2))
        self.assertIn("+2 for the defense", render_text.describe(e))

    def test_the_scene_shows_the_blocker_and_the_return(self):
        for kw, how in (({"by": False}, None), ({"back": 12}, "tackle"), ({"td": True}, "touchdown")):
            _, e, rusher, _ = self.kick("2d", **kw)
            marks = {m["type"]: m for m in e.trace["marks"]}
            self.assertEqual(marks["block"]["player"], rusher.id)
            self.assertNotIn("good", marks)
            self.assertEqual("recovery" in marks, how is not None)
            if how:
                self.assertIn(how, marks)
            v = view2d.play_view(e)
            self.assertEqual((v["hl"], v.get("six", 0)), ("td", 1) if how == "touchdown" else ("", 0))
            self.assertTrue(rerun.supported(e.to_dict()))


if __name__ == "__main__":
    unittest.main()
