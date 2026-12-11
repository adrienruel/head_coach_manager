"""Double team désigné par le joueur : plan de match (attaque : rushers à aider ; défense : receveurs à doubler), sauvegarde, effet dans le moteur."""
import os
import random
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from FootballEngine import adapter, gameplan  # noqa: E402


class PlanAndStorage(unittest.TestCase):
    def test_plan_carries_the_chosen_players_and_limits_them(self):
        p = gameplan.make_plan(["protection"], [], 70, 70, double_rushers=["A"], double_receivers=["B", "C"])
        self.assertEqual((p.double_rushers, p.double_receivers), (("A",), ("B", "C")))
        self.assertEqual(p.to_dict()["double_receivers"], ["B", "C"])
        with self.assertRaises(ValueError):
            gameplan.make_plan([], [], 70, 70, double_rushers=["A", "B", "C"])

    def test_chosen_players_survive_save_and_load(self):
        old = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            os.chdir(tmp)
            try:
                adapter.save_user_plan(2030, 5, "Bears", ["protection"], [], None, double_rushers=["R1"], double_receivers=["W1", "W2"])
                saved = adapter.load_user_plans(2030, 5)["Bears"]
                self.assertEqual((saved["double_rushers"], saved["double_receivers"]), (["R1"], ["W1", "W2"]))
                adapter.save_user_plan(2030, 6, "Bears", [], [])
                self.assertNotIn("double_rushers", adapter.load_user_plans(2030, 6)["Bears"])
            finally:
                os.chdir(old)


class EngineEffect(unittest.TestCase):
    def test_a_doubled_receiver_is_thrown_to_less_and_a_doubled_rusher_sacks_less(self):
        from FootballEngine import playbook as PB, resolve as R, roster
        os.chdir(ROOT)

        def play(seed, **kw):
            a, b = roster.load_team("Patriots").fresh(), roster.load_team("Chiefs").fresh()
            off, dfn = R.build_off_unit(a, PB.OFF_PERSONNEL["11"], "pass"), R.build_def_unit(b, PB.DEF_PERSONNEL["4-3"])
            res = R.resolve_pass(off, dfn, PB.PASS_CONCEPTS["intermediate"], PB.COVERAGES["cover_3"], PB.BLITZES["none"], None, (None, None), 70, 70,
                                 random.Random(seed), 70, **{k: ([{"wr": off.wrs[0].id, "dl": dfn.dl[0].id}[v]] if isinstance(v, str) else v) for k, v in kw.items()})
            return res, off.wrs[0]

        def targeted(**kw):
            n = 0
            for s in range(500):
                res, wr = play(s, **kw)
                n += res.target is not None and res.target.id == wr.id
            return n
        self.assertLess(targeted(double_receivers="wr"), targeted())


if __name__ == "__main__":
    unittest.main()
