"""Le tight end pèse par ce qui le définit : bloquer au bord, peser dans le milieu, gagner le duel contre un linebacker (moteur 2D)."""
import random
import types
import unittest

from FootballEngine import attribute_lab as AL, play_lab as L, plays2d as P, resolve as R

BLOCK = ("pass_block_footwork", "pass_block_strenght")


def worlds(level=None, call=("cover_3", "double_a"), n=12, tag="blitz_beater", attrs=BLOCK, plays=AL.PASSES):
    """Les actions jouées avec des tight ends à `level` sur ces notes."""
    seen, build, finish = [], R.build_off_unit, P._finish

    def unit(*a, **k):
        u = build(*a, **k)
        for p in u.tes:
            if level is not None:
                p.a = {**p.a, **{x: float(level) for x in attrs}}
        return u
    R.build_off_unit, P._finish = unit, lambda res, w, *a, **k: (seen.append((res, w)), finish(res, w, *a, **k))[1]
    try:
        for i, c in enumerate(plays):
            L.sample(c, call, n, seed=1000 * i, drill=L.READY, off_tag=tag)
    finally:
        R.build_off_unit, P._finish = build, finish
    return seen


def staying(seen):
    return [(w, o) for _, w in seen for o in w.off if o.group == "TE" and o.info.get("edge")]


class Edge(unittest.TestCase):
    def test_a_good_blocker_takes_the_end_alone_and_a_bad_one_gets_help(self):
        alone = []
        for level in (92, 35):
            got = staying(worlds(level))
            self.assertGreater(len(got), 10)
            alone.append(sum(o.info.get("target") is not None for _, o in got) / len(got))
        self.assertGreater(alone[0], 0.5)
        self.assertLess(alone[1], 0.15)

    def test_the_tackle_he_replaces_is_free_to_help(self):
        alone = [(w, o) for w, o in staying(worlds(92)) if o.info.get("target") is not None]
        twice = sum(any(b.group == "OL" and b.info.get("target") is o.info["target"] for b in w.off) for w, o in alone)          # un lineman peut reprendre son homme en cours d'action
        self.assertLess(twice / len(alone), 0.35)

    def test_he_is_never_left_watching(self):
        got = staying(worlds(None, ("cover_3", "none")))
        busy = [any(q.b is o for q in w.duels) or any(h[0] is o for h in w.helps) for w, o in got]
        self.assertGreater(sum(busy) / len(busy), 0.85)

    def test_his_help_is_worth_his_blocking(self):
        man = lambda v: types.SimpleNamespace(p=types.SimpleNamespace(mix=lambda **k: v))      # noqa: E731
        self.assertGreater(P._chip_value(man(85)), P.CHIP)
        self.assertLess(P._chip_value(man(35)), P.CHIP)


class Middle(unittest.TestCase):
    def body(self, pos, size=76.0):
        return types.SimpleNamespace(p=type("P", (), {"position": pos, "__getitem__": lambda s, k: size})())

    def test_he_outweighs_a_safety_more_than_a_linebacker_and_a_receiver_outweighs_nobody(self):
        te, s, lb = self.body("TE"), self.body("S"), self.body("LB")
        self.assertGreater(P._heft_edge(te, s), P._heft_edge(te, lb))
        self.assertGreater(P._heft_edge(te, lb), 0)
        self.assertLess(abs(P._heft_edge(self.body("WR"), self.body("CB"))), 10)
        self.assertGreater(P._heft_edge(self.body("TE", 95.0), s), P._heft_edge(te, s))

    def test_the_coordinator_hunts_the_mismatch(self):
        share = []
        for level in (95, 60):
            seen = worlds(level, ("cover_1", "none"), 20, None, ("speed", "route running", "catching"))
            share.append(sum(r.target is not None and r.target.position == "TE" for r, _ in seen) / len(seen))
        self.assertGreater(share[0], share[1] + 0.08)

    def test_no_hunt_without_an_edge(self):
        w = types.SimpleNamespace(body=lambda p: types.SimpleNamespace(group="WR", route=[(1, 1)], info={}), dfn=[])
        self.assertIsNone(P._hunted_end(w, [object()], 90.0, random.Random(1)))


if __name__ == "__main__":
    unittest.main()
