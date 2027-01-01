"""
Ballons perdus : ramassés, ramenés, parfois jusqu'au touchdown ; stats, textes et trace 2D/3D d'accord entre eux.
    python -m unittest Tests.test_fumbles -v
"""
import math
import os
import random
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import plays2d as P, resolve as R, render_text, roster, view2d  # noqa: E402
from FootballEngine.game import simulate_game  # noqa: E402
from Game import boxscore  # noqa: E402

A, B = "Bears", "Chiefs"


def game(seed, engine="2d", traces=True):
    """Un match où l'on perd le ballon bien plus souvent que dans la réalité."""
    with mock.patch.object(R.Tuning, "FUMBLE_RATE", 0.2), mock.patch.object(P.T2, "SACK_FUMBLE", 0.5):
        return simulate_game(roster.load_team(A).fresh(), roster.load_team(B).fresh(), seed=seed, engine=engine, keep_traces=traces)


def after(events, i):
    return next((e for e in events[i + 1:] if e.type not in ("injury", "timeout")), None)


class Fumbles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.games = [game(s) for s in range(3)] + [game(s, "abstract") for s in range(12)]
        cls.lost = [(g, i, e) for g in cls.games for i, e in enumerate(g.events) if e.result == "fumble"]

    def test_about_half_come_back_and_few_score(self):
        rng, by = random.Random(4), object()
        f = [R.lost_fumble(rng, by, rng.uniform(5, 95)) for _ in range(6000)]
        self.assertAlmostEqual(sum(x.back > 0 for x in f) / len(f), 0.46, delta=0.05)
        self.assertTrue(0.05 < sum(x.back >= x.x for x in f) / len(f) < 0.14)
        self.assertTrue(all(0 <= x.back <= x.x <= 99 for x in f))

    def test_the_defense_starts_where_the_return_ends(self):
        for g, i, e in self.lost:
            n = after(g.events, i)
            if e.touchdown:
                self.assertEqual((e.points, e.score_after[e.situation.defense] - e.situation.score[e.situation.defense]), (6, 6))
            elif n is not None and n.type in ("run", "pass", "sack") and n.situation.quarter == e.situation.quarter:
                self.assertEqual(n.situation.offense, e.situation.defense)

    def test_the_stats_follow(self):
        for g in self.games:
            lost = [e for e in g.events if e.result == "fumble" or "return_fumble" in e.flags]
            total = lambda k: sum(s.get(k, 0) for s in g.stats.values())      # noqa: E731
            self.assertEqual(total("fumbles_lost"), len(lost))
            self.assertEqual(total("fum_rec"), len(lost))
            self.assertEqual(total("def_td"), sum(e.touchdown for e in g.events if e.turnover and e.result in ("fumble", "interception") or e.result == "blocked" or "return_fumble" in e.flags))
            self.assertEqual(total("rush_td"), sum(e.touchdown for e in g.events if e.type == "run" and not e.turnover))

    def test_the_offense_can_fall_on_it_and_keeps_the_ball(self):
        kept = [(g, i, e) for g in self.games for i, e in enumerate(g.events) if "fumble_kept" in e.flags]
        self.assertGreater(len(kept), 15)
        for g, i, e in kept:
            self.assertNotEqual(e.result, "fumble")
            mine = {p["id"] for p in e.to_dict()["players"].values() if p} and {str(p.id) for l in roster.load_team(e.situation.offense).players.values() for p in l}
            self.assertIn(str(e.players["recoverer"]["id"]), mine)
            self.assertIn("fell on it", render_text.describe(e))
            n = after(g.events, i)
            if n is not None and n.type in ("run", "pass", "sack") and n.situation.quarter == e.situation.quarter and not e.turnover and not e.touchdown:
                self.assertEqual(n.situation.offense, e.situation.offense)
                self.assertEqual(n.situation.yard_line, e.situation.yard_line + e.yards)
            if e.trace:
                m = {x["type"]: x for x in e.trace["marks"]}
                self.assertEqual(m["fumble_recovery"]["player"], e.players["recoverer"]["id"])
                self.assertIn("pile", m)

    def test_a_fumble_forward_gains_nothing_on_fourth_down(self):
        from types import SimpleNamespace as NS
        from FootballEngine.game import Game
        for down, want in ((3, 9), (4, 6)):
            res = NS(yards=9, fumble=R.Fumble(None, 39, 0, True, 36.0))
            Game._forward_fumble(NS(down=down, quarter=1, clock=700), res)
            self.assertEqual(res.yards, want)

    def test_the_text_names_who_has_the_ball(self):
        for _, _, e in self.lost:
            text = render_text.describe(e)
            self.assertIn("recovered by", text)
            self.assertEqual("TOUCHDOWN" in text, e.touchdown)
            if e.touchdown:
                self.assertIn("fumble return", boxscore._score_text(e.to_dict()))
        e = self.lost[0][2]
        with mock.patch.dict(e.players, clear=False):
            del e.players["recoverer"]                                        # match joué avant cette règle
            self.assertIn("ball lost", render_text.describe(e).lower())

    def test_showing_the_play_never_changes_its_result(self):
        from FootballEngine import playbook as PB
        a, b = roster.load_team(A).fresh(), roster.load_team(B).fresh()
        off, dfn = R.build_off_unit(a, PB.OFF_PERSONNEL["11"], "run"), R.build_def_unit(b, PB.DEF_PERSONNEL["nickel"])
        found = 0
        with mock.patch.object(R.Tuning, "FUMBLE_RATE", 0.8):
            for seed in range(30):
                r = [P.run_2d(off, dfn, PB.RUN_PLAYS["inside_center"], PB.COVERAGES["cover_3"], (None, None), 70, 70, random.Random(seed), formation="shotgun", record=k) for k in (True, False)]
                self.assertEqual(*[(x.yards, x.fumble_lost, round(x.end_y, 6), x.fumble and (x.fumble.by.id, x.fumble.x, x.fumble.back)) for x in r])
                found += r[0].fumble is not None
        self.assertGreater(found, 15)

    def test_the_trace_tells_the_same_story(self):
        seen = 0
        for g, _, e in self.lost:
            if not e.trace:
                continue
            seen += 1
            t = e.trace
            m = {x["type"]: x for x in t["marks"]}
            self.assertEqual(m["fumble_recovery"]["player"], e.players["recoverer"]["id"])
            self.assertEqual("pile" in m, e.matchups["fumble"]["return"] == 0)
            self.assertEqual("return_td" in m, e.touchdown)
            step, sc = t["dt"], t["scale"]
            k0 = round(m["fumble"]["t"] / step)
            for i in range(len(t["players"])):
                for a, b in zip(t["frames"][k0:], t["frames"][k0 + 1:]):
                    self.assertLess(math.dist(a[2 * i:2 * i + 2], b[2 * i:2 * i + 2]) / sc / step, 13.0)            # personne ne se téléporte
            hops = m["fumble"]["hops"]
            self.assertTrue(all(a[0] < b[0] for a, b in zip(hops, hops[1:])))
            self.assertLess(hops[-1][0], m["fumble_recovery"]["t"] + 0.31)
            self.assertEqual(view2d.highlight(e), "td" if e.touchdown else "turnover")
        self.assertGreater(seen, 15)

    def test_a_ball_under_a_player_becomes_a_pile(self):
        """Le ballon est resté sous le défenseur : les plus proches des deux équipes s'entassent, le tas attend (suspense), puis l'action finit."""
        seen = 0
        for g, _, e in self.lost:
            t = e.trace
            m = {x["type"]: x for x in (t or {}).get("marks", [])}
            if "pile" not in m:
                continue
            seen += 1
            up, ids = m["pile_up"], [p["id"] for p in t["players"]]
            self.assertGreaterEqual(len(up["players"]), 6 if up["t"] < 8.0 else 2)                              # au bout d'une longue course en terrain ouvert, il n'y a que quelques joueurs autour
            self.assertEqual({t["players"][ids.index(i)]["team"] for i in up["players"]}, {"O", "D"})          # les deux équipes sont dans le tas
            self.assertGreaterEqual(m["pile"]["t"] - max(up["at"]), P.PILE_HOLD - 0.2)                          # suspense : le tas reste au sol
            k = round(m["pile"]["t"] / t["dt"]) - 1
            at = lambda i: (t["frames"][k][2 * i] / t["scale"], t["frames"][k][2 * i + 1] / t["scale"])
            near = [ids.index(i) for i in up["players"]]
            self.assertGreater(min(math.dist(at(a), at(b)) for n, a in enumerate(near) for b in near[n + 1:]), 0.7)
        self.assertGreater(seen, 3)


if __name__ == "__main__":
    unittest.main()
