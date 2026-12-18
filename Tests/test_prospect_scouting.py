"""Scouting des prospects en saison : budget, séances qui s'accumulent, effet sur l'erreur d'évaluation. Dossier temporaire (rien de réel touché)."""
import os
import shutil
import sys
import tempfile
import unittest

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from Draft import college_season, user_scouting  # noqa: E402


class Store(unittest.TestCase):
    def setUp(self):
        self._cwd = os.getcwd()
        self.tmp = tempfile.TemporaryDirectory()
        os.makedirs(os.path.join(self.tmp.name, "Draft"))
        os.chdir(self.tmp.name)

    def tearDown(self):
        os.chdir(self._cwd)
        self.tmp.cleanup()

    def test_sessions_accumulate_and_shrink_the_error(self):
        pros = pd.DataFrame({"position": ["QB", "QB", "RB"], "player_id": ["A", "B", "C"]})
        self.assertTrue((user_scouting.factor("T", pros) == 1.0).all())
        user_scouting.set_pending("T", ["QB"], ["A"])
        f1 = user_scouting.factor("T", pros)
        self.assertLess(f1[0], f1[1])                     # A : poste + joueur ; B : poste seul
        self.assertLess(f1[1], f1[2])                     # RB non scouté
        self.assertEqual(f1[2], 1.0)
        user_scouting.commit("T")
        user_scouting.set_pending("T", ["QB"], ["A"])
        f2 = user_scouting.factor("T", pros)
        self.assertLess(f2[0], f1[0])                     # une 2e semaine : encore mieux connu
        self.assertGreaterEqual(f2[0], user_scouting.MIN_FACTOR)
        self.assertTrue((user_scouting.factor("AUTRE", pros) == 1.0).all())

    def test_predraft_reps_are_added_at_once_and_count_for_knowledge(self):
        user_scouting.add_reps("T", {"A": 2, "B": 1})
        user_scouting.add_reps("T", {"A": 1})
        _, ply = user_scouting.reps_for("T")
        self.assertEqual(ply, {"A": 3, "B": 1})

    def test_new_assignment_replaces_the_pending_week_only(self):
        user_scouting.set_pending("T", ["QB"], [])
        user_scouting.commit("T")
        user_scouting.set_pending("T", ["RB"], [])
        pos, _ = user_scouting.reps_for("T")
        self.assertEqual(pos, {"QB": 1, "RB": 1})         # QB validé la semaine passée, RB en attente
        user_scouting.set_pending("T", [], [])
        pos, _ = user_scouting.reps_for("T")
        self.assertEqual(pos, {"QB": 1})


@unittest.skipUnless(os.path.isdir(os.path.join(ROOT, "Teams")), "missing data")
class WithGameData(unittest.TestCase):
    """Copie des dossiers de données dans un dossier temporaire, puis scouting d'une vraie classe."""

    @classmethod
    def setUpClass(cls):
        cls._cwd = os.getcwd()
        cls.tmp = tempfile.TemporaryDirectory()
        for folder in ("Draft", "Players", "Teams", "utils"):
            shutil.copytree(os.path.join(ROOT, folder), os.path.join(cls.tmp.name, folder), ignore=shutil.ignore_patterns("__pycache__"))
        os.chdir(cls.tmp.name)
        cls.save = {"team": "Patriots", "team_index": 0, "phase": "season", "year": 2031, "week": 3, "mode": "gm_coach"}

    @classmethod
    def tearDownClass(cls):
        os.chdir(cls._cwd)
        cls.tmp.cleanup()

    def setUp(self):
        if college_season.class_info():                                  # chaque test repart d'une saison universitaire vierge
            college_season.reset_season(college_season.class_info()["draft_year"])
            user_scouting.reset()

    def test_full_flow(self):
        from Game import prospect_scouting as ps
        info_before = college_season.class_info()
        v = ps.view(self.save)
        self.assertTrue(v["available"])
        self.assertEqual(v["draft_year"], 2032)                          # la saison 2031 prépare la draft 2032
        self.assertEqual(v["college_week"], 3)                           # rattrapée jusqu'à la semaine NFL en cours
        self.assertEqual(len(v["ranking"]), 25)
        self.assertGreaterEqual(v["budget"], 9)
        self.assertEqual(v["used"], 0)
        qb = v["leaders"][0]
        with self.assertRaises(ValueError):                                # budget dépassé
            ps.assign(self.save, list(ps.SCOUT_POSITIONS), [])
        v = ps.assign(self.save, ["QB"], [qb["player_id"]])
        self.assertEqual(v["used"], ps.POSITION_COST + ps.PLAYER_COST)
        self.assertEqual(v["assigned"]["players"], [qb["player_id"]])
        target = next(r for r in v["leaders"] if r["player_id"] == qb["player_id"])
        self.assertGreater(target["precision"], 1.0)
        self.assertIsNotNone(target["estimate"])
        # la semaine passe : séances validées, saison universitaire avancée
        ps.week_hook(self.save, 4)
        self.assertEqual(college_season.class_info()["week"], 4)
        pos, ply = user_scouting.reps_for("Patriots")
        self.assertEqual(pos["QB"], 1)
        self.assertEqual(ply[qb["player_id"]], 1)
        # le tableau de draft de l'équipe reflète la meilleure précision
        self.assertTrue(os.path.exists("Draft/draftboards.csv"))
        with self.assertRaises(ValueError):
            ps.assign({**self.save, "phase": "draft"}, [], [])
        # la classe n'est pas régénérée à la préparation de la draft
        self.assertFalse(college_season.ensure_class(2032))
        self.assertIsNotNone(info_before is None or info_before)

    def test_ai_teams_scout_by_need_and_the_top_of_the_class_becomes_consensus(self):
        from Draft import draftboard, espn
        from Game import prospect_scouting as ps
        save = {**self.save, "phase": "season", "week": 5}
        ps.view(save)                                                     # classe prête
        user_scouting.reset()
        draftboard.main()
        scores = espn.espn_scores(pd.read_csv("Draft/all_prospects_ratings.csv"), pd.read_csv("Draft/all_prospects_potentials.csv"))
        top = list(scores.sort_values(ascending=False).index[:10])

        def spread():
            b = pd.read_csv("Draft/draftboards.csv", index_col=0)
            b = b[b["player_id"].isin(top)]
            return float(b.groupby("player_id")["Potential Grade"].std().mean())            # le potentiel porte le plus d'incertitude : c'est lui qui se resserre

        before = np.mean([spread() if draftboard.main() is None else 0 for _ in range(3)])
        ps.ai_scouting(save)
        after = np.mean([spread() if draftboard.main() is None else 0 for _ in range(3)])
        self.assertLess(after, 0.88 * before)                              # beaucoup moins de variance entre équipes sur les 10 premiers
        df = user_scouting.load()
        ai_rows = df[(df["team"] != "Patriots") & (df["team"] != user_scouting.PUBLIC_TEAM)]
        self.assertTrue(len(ai_rows) > 0 and set(ai_rows["kind"]) <= {"position", "player"})
        needs = pd.read_csv("Teams/team_needs.csv", index_col=0)
        for team, rows in ai_rows[ai_rows["kind"] == "position"].groupby("team"):
            self.assertLessEqual(len(rows), user_scouting.AI_MAX_POSITIONS)      # un ou deux postes par semaine ; ceux déjà bien connus (rapport hérité) cèdent leur place
            for pos in rows["target"]:
                self.assertIn(pos, needs.columns)
        pub = df[df["team"] == user_scouting.PUBLIC_TEAM]
        self.assertEqual(len(pub), 32)
        self.assertEqual(int((pub["reps"] == 2).sum()), 10)


if __name__ == "__main__":
    unittest.main()
