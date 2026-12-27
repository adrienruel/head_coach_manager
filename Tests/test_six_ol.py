"""Six linemen : le sixième inéligible (« j ») ou éligible à la place d'un tight end (« t »), par défaut le tackle de rotation."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from FootballEngine import geometry as G, playbook as PB, resolve as R, roster, substitutions as SUB  # noqa: E402
from FootballEngine.game import simulate_game  # noqa: E402


class SixLinemen(unittest.TestCase):
    def setUp(self):
        self.t = roster.load_team("Bears").fresh()

    def test_counts_and_swing_tackle(self):
        for code in PB.HEAVY_PERSONNEL:
            u = R.build_off_unit(self.t, PB.OFF_PERSONNEL[code], "run")
            self.assertEqual(len({p.id for p in u.everyone()}), 11, code)
            if code.endswith("j"):
                self.assertEqual(len(u.ol), 6)
                self.assertEqual(u.ol[5].position, "OL")
                self.assertEqual(len(u.tes) + len(u.wrs) + len(u.rbs), 4)
            else:
                self.assertEqual(len(u.ol), 5)
                self.assertEqual(u.tes[-1].position, "OL")               # le tackle éligible compte comme TE
        u = R.build_off_unit(self.t, PB.OFF_PERSONNEL["12j"], "run")
        spare = [p.role for p in self.t.players["OL"] if p not in u.ol[:5]]
        self.assertEqual(u.ol[5].role, "OT" if "OT" in spare else spare[0])      # par défaut le tackle de rotation, sinon le meilleur lineman restant

    def test_sixth_lineman_is_legal_and_separate(self):
        u = R.build_off_unit(self.t, PB.OFF_PERSONNEL["22j"], "run")
        for form in PB.FORMATIONS:
            if not PB.formation_allowed(form, "22j", "run"):
                continue
            sl = G.offense_alignment(u, form, 30.0, G.MID)
            self.assertEqual(G.alignment_problems(sl, 30.0), [], form)
            self.assertIn("OL6", [s.label for s in sl])

    def test_substitution_slot_and_designers_stay_standard(self):
        self.assertIn("OL6", SUB.slots("offense", "p:12j"))
        self.assertNotIn("OL6", SUB.slots("offense", "p:12"))
        self.assertNotIn("12j", PB.STANDARD_PERSONNEL)

    def test_a_game_with_six_linemen_plays(self):
        from FootballEngine import ai as AI
        old = AI.HEAVY_SHORT
        AI.HEAVY_SHORT = {k: 5.0 for k in old}
        try:
            a = roster.load_team("Bears")
            a.oc.scheme = "Power Run"                                    # le sixième lineman est dans le playbook du Power Run, pas dans celui des autres
            r = simulate_game(a, roster.load_team("Lions"), seed=5, engine="2d", keep_traces=False)
        finally:
            AI.HEAVY_SHORT = old
        self.assertTrue(any(e.offense_call and str(e.offense_call.get("personnel", "")).endswith(("j", "t")) for e in r.events))

    def test_other_systems_do_not_use_six_linemen_by_default(self):
        from FootballEngine import ai as AI
        old = AI.HEAVY_SHORT
        AI.HEAVY_SHORT = {k: 5.0 for k in old}
        try:
            a, b = roster.load_team("Bears"), roster.load_team("Lions")
            a.oc.scheme = b.oc.scheme = "West Coast"
            r = simulate_game(a, b, seed=5, engine="abstract", keep_traces=False)
        finally:
            AI.HEAVY_SHORT = old
        used = [str(e.offense_call.get("personnel")) for e in r.events if e.offense_call]
        self.assertTrue(used)
        self.assertFalse(any(p.endswith(("j", "t")) for p in used))


if __name__ == "__main__":
    unittest.main()
