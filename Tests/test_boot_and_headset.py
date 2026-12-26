"""Bootleg : le QB sort du côté des routes, formation miroir comprise. Casque coupé à 15 secondes : le banc ne change plus le jeu, le QB décide."""
import glob
import os
import random
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import gameclock, geometry as G, playbook as PB, plays2d as P, resolve as R, roster  # noqa: E402
from Game import live_match as LM  # noqa: E402


class BootSide(unittest.TestCase):
    def test_the_quarterback_throws_to_the_side_he_rolls_to(self):
        th, ta = roster.load_team("Bears").fresh(), roster.load_team("Chiefs").fresh()
        off, dfn = R.build_off_unit(th, PB.OFF_PERSONNEL["11"], "pass"), R.build_def_unit(ta, PB.DEF_PERSONNEL["nickel"])
        for cid in ("pa_boot", "waggle", "pa_drive"):
            same = n = 0
            for i in range(160):
                t = P.pass_2d(off, dfn, PB.PASS_CONCEPTS[cid], PB.COVERAGES["cover_3"], PB.BLITZES["none"], None, (), 75.0, 75.0, random.Random(i), yards_to_goal=70 - i / 10.0).trace
                throw = next((m for m in t["marks"] if m["type"] == "throw"), None)
                if throw is None:
                    continue
                q = next(k for k, p in enumerate(t["players"]) if p["group"] == "QB")
                y = t["frames"][min(18, len(t["frames"]) - 1)][2 * q + 1] / t["scale"]
                n += 1
                same += (y - t["ball_y"]) * (throw["y"] - t["ball_y"]) > 0
            self.assertGreater(same / n, 0.7, cid)

    def test_a_mirrored_formation_keeps_the_boot_with_its_routes(self):
        th = roster.load_team("Bears").fresh()
        off = R.build_off_unit(th, PB.OFF_PERSONNEL["11"], "pass")
        for flip in (False, True):
            slots = G.offense_alignment(off, "under_center", 30.0, G.MID, flip=flip)
            te = next(s for s in slots if s.label == "Y")
            side, routes = P._boot_side(slots, G.CONCEPT_ROUTES["waggle"], G.MID)
            self.assertEqual(side, -1)                                           # Z « out » et SR « corner » : la droite
            self.assertEqual(routes["Y"], "leak" if (te.y > G.MID) == (side > 0) else "drag")


class Headset(unittest.TestCase):
    def setUp(self):
        self.m = LM.LiveMatch({"year": 2026, "team": "Bears", "mode": "hc", "phase": "season", "week": 1}, {"week": 1, "game_id": "HEADSET", "home": "Bears", "away": "Chiefs"}, real=True)
        with self.m.cond:
            self.m.cond.wait_for(lambda: self.m.pending is not None, timeout=30)
        for _ in range(200):
            if self.m.pending["kind"] == "presnap":
                break
            self.m.decide({"action": "auto", "elapsed": 5.0} if self.m.pending["kind"] == "offense" else {"action": "auto"})
        self.assertEqual(self.m.pending["kind"], "presnap")
        self.pc = self.m.pending["clk"]["pc"]
        self.new = {"kind": "run", "play": "inside_center" if self.m.pending["call"]["play"] != "inside_center" else "outside_left"}

    def tearDown(self):
        self.m.decide({"action": "auto_rest"})
        self.m.thread.join(timeout=60)
        for f in glob.glob("Games/2026/GameLogs/HEADSET_*"):                      # le match fini écrit ses fichiers : le test n'en laisse aucun
            os.remove(f)

    def test_a_change_is_refused_once_the_headset_is_off(self):
        with self.assertRaises(ValueError):
            self.m.decide({"action": "call", "call": self.new, "elapsed": self.pc - 9.0})
        self.assertEqual(self.m.pending["kind"], "presnap")                      # la décision reste ouverte
        self.m.decide({"action": "call", "keep": True, "elapsed": self.pc - 9.0})
        self.assertTrue(self.m.headset_off or self.m.pending["kind"] == "presnap")

    def test_a_change_is_accepted_before(self):
        self.m.decide({"action": "call", "call": self.new, "elapsed": self.pc - gameclock.HEADSET_CUT - 1.0})
        self.assertFalse(self.m.headset_off)


class LeavingTheGame(unittest.TestCase):
    def test_a_live_game_left_for_another_save_writes_nothing(self):
        """Partie quittée en plein match : ni résultat déposé dans l'autre partie, ni simulation bloquée."""
        from unittest import mock
        with mock.patch.object(LM.adapter, "write_game_files") as written:
            LM.CURRENT = m = LM.LiveMatch({"year": 2026, "team": "Bears", "mode": "hc", "phase": "season", "week": 1},
                                          {"week": 1, "game_id": "LEFT", "home": "Bears", "away": "Chiefs"})
            with m.cond:
                m.cond.wait_for(lambda: m.pending is not None, timeout=60)
            with self.assertRaises(ValueError):
                LM.guard()
            LM.abandon()
            self.assertIsNone(LM.CURRENT)
            self.assertFalse(m.thread.is_alive())
            self.assertIsNone(m.error)
            LM.guard()
            LM.abandon()                                                     # rien en cours : rien à faire
            written.assert_not_called()


if __name__ == "__main__":
    unittest.main()
