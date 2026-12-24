"""
Optimisations qui ne doivent rien changer : mêmes fichiers, mêmes titulaires, mêmes valeurs que le calcul direct.
    python -m unittest Tests.test_speed -v
"""
import dataclasses
import os
import sys
import tempfile
import unittest
from unittest import mock

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Draft import trading, user_scouting  # noqa: E402
from FootballEngine import assignments, gamelog, knowledge, roster  # noqa: E402
from FootballEngine.events import PlayEvent, _plain  # noqa: E402
from Game import fastcsv  # noqa: E402
import Rosters.rosters_functions as rf  # noqa: E402
from Players.players_progression import compute_grades  # noqa: E402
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

    def test_mastery_file_is_the_one_pandas_wrote(self):
        """Même fichier qu'avant (trié, au dixième, équipe vide pour un joueur sans équipe), et relu à l'identique depuis la mémoire comme depuis le disque."""
        rng = np.random.default_rng(5)
        players = [f"P_{i}" for i in rng.permutation(40)] + ['odd, "one"']
        levels = {(p, j): float(rng.uniform(0, 100)) for p in players for j in ("slant", "skill:route:post", "cov:cover_2")}
        levels[(players[0], "slant")] = float("nan")
        team_of = {p: ("Bears" if i % 3 else None) for i, p in enumerate(players)}
        df = pd.DataFrame([{"player_id": p, "play": j, "mastery": v, "team": team_of[p]} for (p, j), v in levels.items()])
        df = df[df["mastery"].notna()]
        with tempfile.TemporaryDirectory() as folder:
            new, old = os.path.join(folder, "new.csv"), os.path.join(folder, "old.csv")
            fastcsv._original_to_csv(df.assign(mastery=df["mastery"].round(1)).sort_values(["player_id", "play"]), old, index=False)
            knowledge.write_mastery(levels, team_of, new)
            with open(new, "rb") as a, open(old, "rb") as b:
                self.assertEqual(a.read(), b.read())
            kept = dict(knowledge.mastery_rows(new)[0])
            knowledge._MASTERY["key"] = None
            self.assertEqual(kept, knowledge.mastery_rows(new)[0])
            knowledge.write_mastery({("P_1", "slant"): 12.0}, {}, new)                                 # réécrit : l'ancien contenu n'est plus servi
            self.assertEqual(knowledge.mastery_rows(new)[0], {("P_1", "slant"): 12.0})

    def test_ai_scouting_counts_like_before(self):
        """Les séances des équipes IA : mêmes lignes que l'ajout une équipe après l'autre."""
        teams = ["Bears", "Lions"]
        boards = pd.DataFrame({"Team": np.repeat(teams, 6), "Position": ["QB", "WR", "CB"] * 4, "Final Grade": np.linspace(60, 80, 12), "player_id": [f"X{i % 6}" for i in range(12)]})
        needs = {"Bears": {"QB": "Need"}, "Lions": {"CB": "Heavy Need"}}
        start = pd.DataFrame([["Bears", "position", "QB", 1, 0], ["*", "player", "X1", 2, 0], ["Lions", "player", "X3", 1, 1]], columns=user_scouting.COLUMNS)
        saved = []

        def expected():
            df = start.copy()
            for team in teams:
                pos, ply = user_scouting.reps_for(team, df)
                df = user_scouting._add_rows(df, team, *user_scouting.plan_week(team, 9, needs[team], boards[boards["Team"] == team], pos, ply, 3, 1, "4"))
                hit = (df["team"] == team) & (df["pending"].fillna(0) > 0)
                df.loc[hit, "reps"] = df.loc[hit, "reps"].fillna(0).astype(int) + 1
                df.loc[hit, "pending"] = 0
            return df
        with mock.patch.object(user_scouting, "load", lambda: start.copy()), mock.patch.object(user_scouting, "_save", saved.append):
            user_scouting.ai_round(teams, {}, needs, boards, lambda lvl: 9, 3, 1, "4")
        self.assertEqual(saved[0].values.tolist(), expected().values.tolist())

    def test_cutdown_keeps_the_table_in_memory_and_writes_it_once(self):
        written = []
        frame = pd.DataFrame({"player": ["a"]})
        with mock.patch.object(rf, "_write_csv", lambda df, path: written.append(df)), mock.patch.object(rf.pandas, "read_csv", lambda *a, **k: frame.copy()):
            with rf.held_table():
                rf._HELD["frame"] = frame.assign(n=1)
                read = rf.full_table()
                read["n"] = 5                                                                         # une copie : modifier la lecture ne change pas la table
                self.assertEqual(rf.full_table()["n"].tolist(), [1])
                self.assertEqual(written, [])
        self.assertEqual(len(written), 1)
        self.assertFalse(rf._HELD["on"])

    def test_csv_with_commas_and_unchanged_columns(self):
        """Deuxième écriture d'une grande table : les colonnes inchangées ressortent telles quelles, celle qui a changé est à jour."""
        df = pd.DataFrame({"name": ["Smith, Jr", "Doe"] * 150, "x": np.linspace(0, 1, 300), "n": range(300)})
        with tempfile.TemporaryDirectory() as folder:
            fast, slow = os.path.join(folder, "fast.csv"), os.path.join(folder, "slow.csv")
            for change in (0, 7):
                df["n"] += change
                fastcsv._write_fast(df, fast)
                fastcsv._original_to_csv(df, slow, index=False)
                with open(fast, "rb") as a, open(slow, "rb") as b:
                    self.assertEqual(a.read(), b.read())

    def test_columns_chosen_by_a_function(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "t.csv")
            pd.DataFrame({"a": [1, 2], "b": ["x", None], "c": [0.5, 1.5]}).to_csv(path, index=False)
            os.utime(path, (1, 1))                                                                      # assez ancien pour passer par le cache
            wanted = lambda c: c in ("c", "a")                                                           # noqa: E731
            pd.testing.assert_frame_equal(fastcsv.read_csv(path, usecols=wanted), fastcsv._original_read_csv(path, usecols=wanted))

    def test_match_processes_read_only_their_players(self):
        rng = np.random.default_rng(2)
        levels = {(f"P_{i}", f"play{j}"): float(rng.uniform(0, 100)) for i in range(120) for j in range(5)}
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "m.csv")
            knowledge.write_mastery(levels, {}, path)
            whole, key = knowledge.load_mastery(path), knowledge.written_mastery(path)
            try:
                knowledge._MASTERY["key"] = None
                knowledge.trust_mastery(key)
                found = knowledge.load_mastery(path)
                self.assertIsInstance(found, knowledge._SortedFile)
                for p in whole:
                    self.assertEqual(found.get(p), whole[p])
                self.assertEqual(found.get("P_", "none"), "none")
                with open(path, "a", encoding="utf-8") as f:                                           # fichier changé depuis : plus de raccourci
                    f.write("A_1,play0,50.0,\n")
                self.assertNotIsInstance(knowledge.load_mastery(path), knowledge._SortedFile)
                self.assertIsNone(knowledge.written_mastery(path))
            finally:
                knowledge.trust_mastery(None)

    def test_grades_have_the_same_last_digit_as_pandas(self):
        """Un seul chiffre d'écart à la fin peut inverser deux joueurs à égalité."""
        rng = np.random.default_rng(4)
        for n, hole in ((1, False), (40, False), (40, True)):
            df = pd.DataFrame({f"c{i}": rng.uniform(1, 99, n) if i % 2 else rng.integers(1, 99, n) for i in range(13)}).assign(position="QB")
            if hole:
                df.loc[3, "c1"] = np.nan
            w = pd.Series(rng.uniform(1, 9, 13), index=[f"c{i}" for i in range(13)])
            expected = (df[list(w.index)] * w).sum(axis=1) / w.sum()
            self.assertEqual(compute_grades(df, {"QB": w}).tolist(), expected.tolist())


if __name__ == "__main__":
    unittest.main()
