import unittest
from unittest import mock

from Game import preseason as P
from Game import rookie_reveal as R


def _save(phase="preseason"):
    return {"year": 2026, "phase": phase, "week": 0, "team": "X", "team_index": 1, "mode": "gm",
            "rookie_reveal": {"year": 2026, "players": {"a": {"k": 0.5, "letter": "B", "pot_letter": "A", "year": 2026}}}}


class Preseason(unittest.TestCase):
    def setUp(self):
        for name, val in [("_is_free_agent", lambda pid: False)]:
            p = mock.patch.object(R, name, val); p.start(); self.addCleanup(p.stop)
        p = mock.patch.object(P, "write_save", lambda s: None); p.start(); self.addCleanup(p.stop)
        p = mock.patch.object(R, "write_save", lambda s: None, create=True); p.start(); self.addCleanup(p.stop)

    def test_each_step_reveals_more(self):
        s = _save()
        ks = []
        for _ in P.STEPS:
            ks.append(R.exposure(s))
            P.advance(s)
        self.assertEqual(ks, sorted(ks))
        self.assertEqual(P.step(s), len(P.STEPS))
        with self.assertRaises(ValueError):
            P.advance(s)

    def test_season_continues_from_preseason_exposure(self):
        full = _save(); P.finish(full)
        self.assertAlmostEqual(R.exposure(full), len(P.STEPS) * P.EXPOSURE_PER_STEP)
        season = _save("season")
        self.assertGreaterEqual(R.exposure(season), R.exposure(full))

    def test_finish_runs_remaining_steps_and_is_idempotent(self):
        s = _save(); P.advance(s); P.finish(s); P.finish(s)
        self.assertEqual(P.step(s), len(P.STEPS))

    def test_observation_costs_budget_and_adds_knowledge(self):
        s = _save()
        with mock.patch.object(P, "budget", lambda save: 6), mock.patch.object(P, "candidates", lambda save: [{"player_id": "a", "tier": 1, "mine": True}]), \
             mock.patch.object(P.modes, "controls_gm", lambda save: True):
            r = P.observe(s, "a")
            self.assertEqual(s["rookie_reveal"]["players"]["a"]["k"], 0.5 + P.OBSERVE_GAIN)
            self.assertEqual(r["spent"], P.OBSERVE_COST)
            P.observe(s, "a")
            with self.assertRaises(ValueError):                                  # budget de 6 pts épuisé
                P.observe(s, "a")
            with mock.patch("pandas.read_csv", lambda *a, **k: __import__("pandas").DataFrame({"player_id": ["a"], "name": ["A"], "position": ["QB"]})):
                P.advance(s)
            self.assertEqual(s["preseason"]["spent"], 0)                         # budget remis à zéro à chaque étape

    def test_observation_refused_outside_preseason_or_without_gm_powers(self):
        with self.assertRaises(ValueError):
            P.observe(_save("season"), "a")
        with mock.patch.object(P.modes, "controls_gm", lambda save: False), self.assertRaises(ValueError):
            P.observe(_save(), "a")


if __name__ == "__main__":
    unittest.main()
