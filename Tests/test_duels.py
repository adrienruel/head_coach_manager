"""Les notes qui ne se voyaient pas : rush d'un linebacker lancé, protection et tenue de balle du back, presse du corner (moteur 2D)."""
import random
import unittest

from FootballEngine import ai, attribute_lab as AL, play_lab as L, plays2d as P, resolve as R, roster

RUSH, BLOCK = ("pass_rush_technique", "pass_rush_strength"), ("pass_block_footwork", "pass_block_strenght")


def play(position, attrs, level, call, n=12, plays=AL.PASSES, press=False):
    """Les actions jouées quand tous les joueurs de ce poste ont `level` sur ces notes."""
    seen, builds, finish, passing = [], (R.build_off_unit, R.build_def_unit), P._finish, P.pass_2d

    def rated(build):
        def unit(*a, **k):
            u = build(*a, **k)
            for p in {id(p): p for p in u.everyone()}.values():
                if p.position == position:
                    p.a = {**p.a, **{x: float(level) for x in attrs}}
            return u
        return unit
    R.build_off_unit, R.build_def_unit = map(rated, builds)
    P._finish = lambda res, w, *a, **k: (seen.append(w), finish(res, w, *a, **k))[1]
    P.pass_2d = lambda *a, **k: passing(*a, **{**k, "press": press})
    try:
        for i, c in enumerate(plays):
            L.sample(c, call, n, seed=1000 * i, drill=L.READY)
    finally:
        (R.build_off_unit, R.build_def_unit), P._finish, P.pass_2d = builds, finish, passing
    return seen


def beaten(seen, who):
    """Part des duels de protection gagnés par le défenseur, parmi ceux que `who` retient."""
    got = [q for w in seen for q in w.duels if q.kind == "pass" and who(q)]
    return sum(q.won == "d" for q in got) / len(got), got


class Duels(unittest.TestCase):
    def test_a_blitzing_linebacker_wins_with_his_rush(self):
        (good, got), (bad, _) = (beaten(play("LB", RUSH, v, ("cover_3", "double_a")), lambda q: q.d.group == "LB" and q.b.group == "OL") for v in (90, 50))
        self.assertGreater(good, bad + 0.2)
        self.assertGreater(sum(q.clash is not None for q in got) / len(got), 0.6)          # il arrive lancé

    def test_a_lineman_has_no_run_up(self):
        _, got = beaten(play("LB", RUSH, 70, ("cover_3", "none"), n=4), lambda q: q.d.group == "DL")
        self.assertTrue(all(q.clash is None for q in got))

    def test_an_alert_back_sees_the_blitzer(self):
        late = [sum(bool(b.info.get("unseen")) for w in play("RB", ("awareness",), v, ("cover_3", "double_a")) for b in w.off) for v in (92, 50)]
        self.assertLess(3 * late[0], late[1])

    def test_a_back_who_blocks_holds_him(self):
        good, bad = (beaten(play("RB", BLOCK, v, ("cover_3", "double_a")), lambda q: q.b.group == "RB")[0] for v in (85, 30))
        self.assertLess(good + 0.15, bad)

    def test_a_strong_corner_holds_the_receiver_at_the_line(self):
        held = []
        for v in (92, 45):
            out = [b.info.get("release", 0.0) for w in play("CB", ("strength",), v, ("cover_1", "none"), n=6, press=True) for b in w.off if b.group == "WR" and b.info.get("jam")]
            held.append((sum(out) / len(out), len(out)))
        self.assertGreater(held[0][0], held[1][0] + 0.2)          # il le retient plus longtemps
        self.assertGreater(held[0][1], held[1][1])                # et plus souvent


class Ball(unittest.TestCase):
    def test_ball_security_halves_the_risk(self):
        p = roster.load_team("Patriots").fresh().players["RB"][0]
        risk = []
        for v in (95.0, 65.0, 10.0):
            p.a = {**p.a, "carrying": v}
            risk.append(R.fumble_chance(R.Tuning.FUMBLE_RATE, p) / p.slip)
        self.assertAlmostEqual(risk[0], 0.010, delta=0.001)
        self.assertAlmostEqual(risk[1], 0.021, delta=0.001)
        self.assertLess(risk[2], 0.025)                            # ce n'est pas son métier : plafonné


class Press(unittest.TestCase):
    def test_a_coordinator_presses_with_corners_who_can(self):
        team = roster.load_team("Patriots").fresh()
        for p in team.players["CB"]:
            p.a = {**p.a, "strength": 95.0, "man_coverage": 92.0}
        self.assertGreater(R.press_corners(team), 10.0)
        called = []
        for corners in (15.0, -15.0):
            d = ai.DefenseAI(roster.Coach(), roster.Coach(), random.Random(5))
            d.press_corners = corners
            called.append(sum(d.call(ai.State(1, 10, 60, 1, 700, 0, 0), "11", ai.Tendencies(), "X", roster.Coach()).press for _ in range(400)))
        self.assertGreater(called[0], 1.5 * called[1])


if __name__ == "__main__":
    unittest.main()
