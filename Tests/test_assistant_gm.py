"""GM adjoint : recruté parmi les GM libres, complète la fiche du joueur, salaire, contrat et indemnité."""
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from Game import assistant_gm as AG, gm as gm_mod  # noqa: E402


class Assistant(unittest.TestCase):
    def setUp(self):
        self.old = os.getcwd()
        self.tmp = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.tmp, "Teams"))
        shutil.copy(os.path.join(ROOT, "Teams", "gms.csv"), os.path.join(self.tmp, "Teams", "gms.csv"))
        os.chdir(self.tmp)
        self.save = {"team": "A", "year": 2030, "mode": "gm", "user_gm": {"negotiation": 52, "trading": 70, "seasons": 0}}
        for target, ret in (("Game.core.write_save", None), ):
            p = mock.patch(target, lambda s: None)
            p.start()
            self.addCleanup(p.stop)
        for target in ("Game.modes.controls_gm", "Game.staff.staff_open"):
            p = mock.patch(target, lambda s: True)
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(os.chdir, self.old)

    def test_pool_lists_free_gms_best_first(self):
        pool = AG.pool()
        self.assertTrue(pool)
        avgs = [(g["negotiation"] + g["trading"]) / 2 for g in pool]
        self.assertEqual(avgs, sorted(avgs, reverse=True))
        self.assertTrue(all(g["salary"] >= AG.SALARY_MIN for g in pool))

    def test_hire_removes_him_from_the_league_pool_and_lifts_the_weak_skill_only(self):
        best = AG.pool()[0]
        AG.hire(self.save, best["gm_id"], 3)
        self.assertNotIn(best["gm_id"], set(pd.read_csv("Teams/gms.csv")["gm_id"]))
        self.assertEqual(self.save["assistant_gm"]["years_left"], 3)
        eff_neg, eff_trade = AG.effective(self.save, "negotiation"), AG.effective(self.save, "trading")
        a = self.save["assistant_gm"]
        if a["negotiation"] > 52:
            self.assertAlmostEqual(eff_neg, 52 + AG.ASSISTANT_SHARE * (a["negotiation"] - 52))
        self.assertGreaterEqual(eff_trade, 70)
        if a["trading"] <= 70:
            self.assertEqual(eff_trade, 70)                              # il ne tire jamais votre fiche vers le bas
        self.assertLess(gm_mod.user_negotiation_factor(self.save), gm_mod.G.price_factor(52) + 1e-9)

    def test_only_one_assistant_and_contract_ends(self):
        pool = AG.pool()
        AG.hire(self.save, pool[0]["gm_id"], 1)
        with self.assertRaises(ValueError):
            AG.hire(self.save, pool[1]["gm_id"], 1)
        self.assertGreater(AG.payroll(self.save), 0)
        AG.advance_year(self.save)
        self.assertIsNone(self.save["assistant_gm"])
        self.assertEqual(AG.payroll(self.save), 0.0)

    def test_release_costs_half_the_remaining_years(self):
        AG.hire(self.save, AG.pool()[0]["gm_id"], 3)
        salary = self.save["assistant_gm"]["salary"]
        AG.release(self.save)
        self.assertAlmostEqual(self.save["staff_severance"], 0.5 * salary * 2)

    def test_not_allowed_without_the_gm_role(self):
        with mock.patch("Game.modes.controls_gm", lambda s: False):
            with self.assertRaises(ValueError):
                AG.hire(self.save, AG.pool()[0]["gm_id"], 2)


if __name__ == "__main__":
    unittest.main()
