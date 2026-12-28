"""Run fits : contre la course, la pression assigne à chaque joueur un ou deux trous (fort / faible) et une technique, ou roam."""
import os
import tempfile
import unittest

from FootballEngine import assignments as AS, custom_pressure as CP, front_lab as LAB, playbook, plays2d, roster, run_fit as RF, team_settings as TS
from FootballEngine.playbook import DEF_PERSONNEL
from Game import pressure_designer as PD


def design(run=None, rushers=None, personnel="4-3"):
    return CP.clean({"name": "Fit", "personnel": personnel, "rushers": rushers if rushers is not None else [], "run": run or {}})


class Model(unittest.TestCase):
    def test_gaps_are_strong_or_weak(self):
        self.assertTrue(all(g.endswith(("_strong", "_weak")) for g in RF.GAPS))
        for bad in ("a_left", "a_right", "z_strong"):
            with self.assertRaises(ValueError):
                RF.clean({"dl1": {"gaps": [bad], "tech": "penetrate"}}, "4-3")

    def test_one_or_two_gaps(self):
        RF.clean({"dl2": {"gaps": ["a_strong", "b_strong"], "tech": "control"}, "lb1": {"gaps": ["b_weak"], "tech": "fold"}}, "4-3")
        for row in ({"gaps": ["a_strong", "b_strong"], "tech": "penetrate"}, {"gaps": ["a_strong", "a_strong"], "tech": "control"},
                    {"gaps": ["a_strong", "b_strong", "c_strong"], "tech": "control"}, {"gaps": [], "tech": "control"}, {"gaps": ["a_strong"], "tech": "nope"}):
            with self.assertRaises(ValueError):
                RF.clean({"dl1": row}, "4-3")

    def test_roam_has_no_gap(self):
        self.assertEqual(RF.clean({"lb2": {"gaps": [], "tech": "roam"}}, "4-3")["lb2"], {"gaps": [], "tech": "roam"})
        with self.assertRaises(ValueError):
            RF.clean({"lb2": {"gaps": ["a_weak"], "tech": "roam"}}, "4-3")

    def test_unknown_player_and_rusher(self):
        with self.assertRaises(ValueError):
            RF.clean({"dl9": {"gaps": ["a_weak"], "tech": "penetrate"}}, "4-3")
        with self.assertRaises(ValueError):                    # un rusher qui passe par un trou tient ce trou
            design({"lb1": {"gaps": ["a_weak"], "tech": "penetrate"}}, [{"who": "lb1", "path": "b_left", "timing": "snap"}])
        design({"lb1": {"gaps": ["a_weak"], "tech": "scrape"}}, [{"who": "lb1", "path": "free", "timing": "snap"}])

    def test_every_preset_is_valid_for_every_personnel(self):
        for personnel in DEF_PERSONNEL:
            spots = CP.positions(personnel)
            for name in RF.PRESETS:
                fit = RF.clean(RF.preset(name, spots), personnel)
                self.assertTrue(fit, (personnel, name))
        self.assertIsNone(RF.preset("nope", CP.positions("4-3")))

    def test_slant_moves_the_line_toward_or_away_from_the_strength(self):
        spots = CP.positions("4-3")
        strong, weak = RF.preset("slant_strong", spots), RF.preset("slant_weak", spots)
        self.assertEqual(strong["dl3"]["gaps"], ["b_strong"])
        self.assertEqual(weak["dl3"]["gaps"], ["a_weak"])
        self.assertTrue(all(r["tech"] == "slant" for k, r in strong.items() if k.startswith("dl")))

    def test_two_gap_preset_has_roaming_backers(self):
        fit = RF.preset("two_gap", CP.positions("4-3"))
        self.assertTrue(all(len(fit[f"dl{i}"]["gaps"]) == 2 and fit[f"dl{i}"]["tech"] == "control" for i in range(1, 5)))
        self.assertTrue(all(fit[f"lb{i}"]["tech"] == "roam" for i in range(1, 4)))

    def test_holes_by_side(self):
        run = RF.clean({"dl2": {"gaps": ["a_weak"], "tech": "penetrate"}}, "4-3")
        miss = {(h["run"], h["gap"]) for h in RF.holes(run, [], [])}
        self.assertNotIn(("weak", "a"), miss)
        self.assertIn(("strong", "a"), miss)
        self.assertEqual(RF.holes({}, [], []), [])

    def test_line_task(self):
        self.assertEqual(RF.line_task(RF.preset("two_gap", CP.positions("4-3"))), "two_gap")
        self.assertEqual(RF.line_task(RF.preset("base", CP.positions("4-3"))), "one_gap")
        self.assertIsNone(RF.line_task({"lb1": {"gaps": ["a_weak"], "tech": "fold"}}))


class InThePressure(unittest.TestCase):
    def test_run_belongs_to_the_pressure_and_changes_its_identity(self):
        a = design({"lb1": {"gaps": ["a_weak"], "tech": "fold"}})
        b = design({"lb1": {"gaps": ["b_weak"], "tech": "fold"}})
        self.assertEqual(a["run"]["lb1"]["gaps"], ["a_weak"])
        self.assertNotEqual(CP.pressure_id(a), CP.pressure_id(b))
        self.assertNotIn("run", design())

    def test_the_line_task_comes_from_the_run_fit(self):
        key = CP.pressure_id(design(RF.preset("two_gap", CP.positions("4-3"))))
        self.assertEqual(AS.CUSTOM_DL_TASK[key], "two_gap")
        self.assertEqual(AS.CUSTOM_DL_TASK[CP.pressure_id(design())], "one_gap")

    def test_designer_gives_presets_in_the_view(self):
        v = PD.view({"team": "Patriots"})
        self.assertEqual(set(v["run_preset_values"]), set(RF.PRESETS))
        self.assertIn("roam", v["run_techniques"])
        self.assertEqual(v["design"]["run"], {})


class Engine(unittest.TestCase):
    def fits(self, run, rushers=None, runs=3, play="inside_left"):
        """Les assignations posées par le moteur (technique, trous) par joueur sur quelques courses."""
        seen, orig = [], plays2d._assign_fits

        def spy(w, dfn, blitz, aim_y):
            orig(w, dfn, blitz, aim_y)
            seen.append({(d.group, round(d.y0 - w.ball_y, 1)): d.info.get("fit") for d in w.dfn})
            seen[-1]["strong"] = RF.strong_side([(b.group, b.y0) for b in w.off], w.ball_y)
            seen[-1]["ball_y"] = w.ball_y
        plays2d._assign_fits = spy
        try:
            LAB.yards(play, None, "4-3", runs, CP.pressure_id(design(run, rushers)))
        finally:
            plays2d._assign_fits = orig
        return seen

    def test_the_engine_places_the_assignments(self):
        seen = self.fits({"lb2": {"gaps": ["a_strong"], "tech": "fold"}, "dl1": {"gaps": ["b_weak", "c_weak"], "tech": "control"}})
        self.assertTrue(seen)
        for s in seen:
            fits = [v for k, v in s.items() if isinstance(v, tuple)]
            self.assertEqual(sorted(f[0] for f in fits), ["control", "fold"])
            fold = next(f for f in fits if f[0] == "fold")
            self.assertAlmostEqual(fold[1][0], s["ball_y"] + s["strong"] * RF.GAP_Y["a"])         # A strong : du côté fort réel de l'attaque
            ctl = next(f for f in fits if f[0] == "control")
            self.assertEqual(len(ctl[1]), 2)

    def test_strong_and_weak_flip_the_line(self):
        seen = self.fits({"dl4": {"gaps": ["b_strong"], "tech": "penetrate"}}, runs=6)
        for s in seen:
            body = next(k for k, v in s.items() if isinstance(v, tuple))
            self.assertEqual(body[0], "DL")
            self.assertGreater(body[1] * s["strong"], 0)          # dl4 est le lineman le plus fort, quel que soit le côté du terrain

    def test_no_run_fit_drawn_means_the_default_gaps(self):
        seen = [v for s in self.fits(None) for v in s.values() if isinstance(v, tuple)]
        self.assertTrue(seen)
        self.assertLessEqual({v[0] for v in seen}, {"gap", "control", "force", "support"})

    def test_roam_and_every_technique_run(self):
        for tech in RF.TECHNIQUES:
            gaps = [] if tech == "roam" else ["a_strong", "b_strong"][:2 if tech in RF.TWO_GAPS else 1]
            for play in ("inside_left", "outside_left", "power_left"):
                LAB.yards(play, None, "4-3", 2, CP.pressure_id(design({"lb2": {"gaps": gaps, "tech": tech}, "dl2": {"gaps": ["a_weak"], "tech": "penetrate"}})))

    def test_a_free_rusher_can_have_a_run_fit(self):
        rushers = [{"who": "dl2", "path": "free", "timing": "snap"}]
        seen = self.fits({"dl2": {"gaps": ["a_weak", "b_weak"], "tech": "control"}}, rushers)
        self.assertTrue(any(isinstance(v, tuple) for s in seen for v in s.values()))


class Saved(unittest.TestCase):
    def setUp(self):
        self.old, self.dir = TS.PATH, tempfile.TemporaryDirectory()
        TS.PATH = os.path.join(self.dir.name, "team_settings.json")
        TS._cache["mtime"] = None

    def tearDown(self):
        TS.PATH = self.old
        TS._cache["mtime"] = None
        self.dir.cleanup()

    def test_save_open_and_delete(self):
        save = {"team": "Patriots", "year": 2026}
        run = RF.preset("two_gap", CP.positions("4-3"))
        PD.save_pressure(save, {"name": "Two gap", "design": {"personnel": "4-3", "rushers": [], "run": run}})
        saved = PD.view(save)["saved"]
        self.assertEqual(saved[0]["run"], run)
        with self.assertRaises(ValueError):
            PD.save_pressure(save, {"name": "Bad", "design": {"personnel": "4-3", "rushers": [], "run": {"dl1": {"gaps": ["a_left"], "tech": "control"}}}})
        PD.delete_pressure(save, {"name": "Two gap"})
        self.assertEqual(PD.view(save)["saved"], [])


if __name__ == "__main__":
    unittest.main()
