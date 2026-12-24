"""
Optimisations qui ne doivent rien changer : mêmes fichiers, mêmes titulaires, mêmes valeurs que le calcul direct.
    python -m unittest Tests.test_speed -v
"""
import dataclasses
import os
import sys
import tempfile
import unittest

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Draft import trading  # noqa: E402
from FootballEngine import assignments, gamelog, roster  # noqa: E402
from FootballEngine.events import PlayEvent, _plain  # noqa: E402
from Game import fastcsv  # noqa: E402
from Teams import engine_fit, scouting  # noqa: E402


class SameResults(unittest.TestCase):
    def test_the_fast_csv_is_the_same_file(self):
        df = pd.DataFrame({"name": ['O"NEIL,  Pat', "a\nb", None], "n": [1, 2, 3], "x": [0.1 + 0.2, np.nan, 1e-7], "ok": [True, False, True], "mixed": [1.5, "a", None]})
        with tempfile.TemporaryDirectory() as folder:
            fast, slow = os.path.join(folder, "fast.csv"), os.path.join(folder, "slow.csv")
            self.assertTrue(fastcsv._write_fast(df, fast))
            fastcsv._original_to_csv(df, slow, index=False)
            with open(fast, "rb") as a, open(slow, "rb") as b:
                self.assertEqual(a.read(), b.read())
            self.assertFalse(fastcsv._write_fast(pd.DataFrame({"d": pd.to_datetime(["2030-01-01"])}), fast))      # type inconnu : pandas s'en charge

    def test_philosophy_grade_matches_pandas(self):
        rng = np.random.default_rng(3)
        w = pd.Series(rng.uniform(1, 9, 14), index=[f"a{i}" for i in range(14)])
        g = pd.DataFrame(rng.uniform(40, 99, (9, 14)), columns=w.index)
        for case in (g, g.iloc[:1], g.mask(g > 97)):
            expected = ((case * w).sum(axis=1) / w.sum()).to_numpy()
            np.testing.assert_allclose(roster._Position(case).grade(w, np.arange(len(case))), expected, rtol=1e-12)

    def test_best_first_is_the_order_of_sort_values(self):
        sel = [3.0, 9.0, np.nan, 9.0, 1.0, 5.0]
        self.assertEqual(roster._best_first(sel).tolist(), pd.DataFrame({"s": sel}).sort_values("s", ascending=False).index.tolist())

    def test_known_skills_and_events(self):
        for position, key in (("OL", "power_left"), ("WR", "slant"), ("DL", "front:over"), ("QB", "slant")):
            self.assertEqual(list(assignments.known_skills(position, key)), assignments.skills_for(position, key))
        names = {f.name for f in dataclasses.fields(PlayEvent)}
        self.assertIn("flags", names)
        copy = _plain({"a": [1, {"b": (2, 3)}]})
        self.assertEqual(copy, {"a": [1, {"b": (2, 3)}]})

    def test_board_gaps(self):
        rng = np.random.default_rng(1)
        board = pd.DataFrame({"Team": np.repeat(["B", "A", "C"], [5, 4, 1]), "Grade": rng.uniform(50, 80, 10), "Final Grade": rng.uniform(50, 80, 10)})
        self.assertEqual(trading.board_gaps(board), {t: trading.board_gap(g) for t, g in board.groupby("Team")})

    def test_two_gms_never_share_their_mistakes(self):
        """Le même œil (0,5) avec un autre identifiant donne d'autres poids : la mémoire des pondérations doit les distinguer."""
        if not os.path.exists(engine_fit.PATH):
            self.skipTest("no engine weights")
        table, philo = pd.read_csv("Players/Players_weights.csv", sep=";"), pd.DataFrame({"QB": ["Balanced"]})
        cols = [c for c in table.columns if c not in ("Position", "Philosophy")]
        a, b = (scouting.team_weights("QB", philo, table, cols, engine_fit.Eye(0.5, 0.4, k)) for k in ("GM-A", "GM-B"))
        self.assertFalse(a.equals(b))
        self.assertTrue(a.equals(scouting.team_weights("QB", philo, table, cols, engine_fit.Eye(0.5, 0.4, "GM-A"))))

    def test_a_rewritten_log_is_read_again(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "1_events.json")
            self.assertIsNone(gamelog.events(path))
            for text, n in (("[1]", 1), ("[1, 2]", 2)):
                with open(path, "w", encoding="utf-8") as f:
                    f.write(text)
                self.assertEqual(len(gamelog.events(path)), n)


if __name__ == "__main__":
    unittest.main()
