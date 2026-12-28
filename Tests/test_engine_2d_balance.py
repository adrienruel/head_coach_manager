"""
Équilibrage du moteur 2D : statistiques par équipe et par match sur un échantillon de matchs entre équipes de la ligue, comparées à la NFL (fourchettes larges, l'échantillon est
de 60 matchs) et au moteur abstrait, qui joue les matchs de ligue (les deux doivent raconter le même football).

Les écarts connus (aucun pour l'instant) sont marqués `expectedFailure` : le test devient « succès inattendu » quand l'écart est corrigé, il faut alors retirer la marque.
Les équipes viennent de Rosters/full_roster.csv (comme les autres tests de moteur) ; l'échantillon est fixé (mêmes graines), seul l'effectif change les résultats.
Durée : environ 30 secondes.
"""
import os
import random
import sys
import unittest

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import roster  # noqa: E402
from FootballEngine.game import simulate_game  # noqa: E402

GAMES = 120                  # à 60 matchs, le hasard déplaçait l'écart entre moteurs de 0,2 yard par passe : plus que la marge


def sample(engine, games=GAMES):
    """Moyennes par équipe et par match (et rapports) d'un échantillon de matchs entre équipes de la ligue."""
    teams = sorted(pd.read_csv(os.path.join("Rosters", "full_roster.csv"))["Team"].unique())
    rng = random.Random(11)
    totals, points = {}, 0
    for i in range(games):
        a, b = rng.sample(teams, 2)
        result = simulate_game(roster.load_team(a).fresh(), roster.load_team(b).fresh(), seed=i, keep_traces=False, engine=engine)
        points += sum(result.score.values())
        for line in result.stats.values():
            for key, value in line.items():
                if isinstance(value, (int, float)):
                    totals[key] = totals.get(key, 0) + value
    per = {k: v / (2 * games) for k, v in totals.items()}
    per["points"] = points / (2 * games)
    per["cmp_pct"] = totals["pass_cmp"] / totals["pass_att"]
    per["ypa"] = totals["pass_yds"] / totals["pass_att"]
    per["ypc"] = totals["rush_yds"] / totals["rush_att"]
    return per


class EngineBalance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not os.path.exists(os.path.join("Rosters", "full_roster.csv")):
            raise unittest.SkipTest("no rosters")
        cls.d2 = sample("2d")
        cls.abstract = sample("abstract", 3 * GAMES)               # moteur rapide : plus de matchs, le bruit sur les yards par passe dépassait la tolérance

    def between(self, key, low, high):
        self.assertTrue(low <= self.d2[key] <= high, f"{key} = {self.d2[key]:.2f} outside [{low}, {high}] (NFL range)")

    # ---- ce qui est équilibré (NFL, par équipe et par match)
    def test_sacks_taken(self):
        self.between("sacks", 2.0, 3.2)             # NFL ~2,4

    def test_completion_percentage(self):
        self.between("cmp_pct", 0.57, 0.68)         # NFL ~0,65

    def test_yards_per_attempt(self):
        self.between("ypa", 5.5, 7.5)               # NFL ~6,9

    def test_pass_attempts(self):
        self.between("pass_att", 28, 40)            # NFL ~34

    def test_passing_touchdowns(self):
        self.between("pass_td", 0.9, 1.9)           # NFL ~1,4

    def test_field_goals_attempted(self):
        self.between("fga", 1.2, 2.4)               # NFL ~1,8

    # ---- anciens écarts du moteur 2D (corrigés : interceptions, courses, points)
    def test_interceptions_thrown(self):
        self.between("int_thrown", 0.42, 1.1)       # NFL ~0,75 : le 2D en donnait ~2

    def test_yards_per_carry(self):
        self.between("ypc", 3.9, 4.7)               # NFL ~4,3 : le 2D en donnait ~3,3

    def test_rushing_yards(self):
        self.between("rush_yds", 95, 134)           # NFL ~112 : le 2D en donnait ~70

    def test_points_per_team(self):
        self.between("points", 18, 25)              # NFL ~22 ; effectifs de départ sans playbook appris : le bas de la fourchette (20,9 en 1re saison simulée, 23 à 24 ensuite)

    # ---- cohérence avec le moteur abstrait
    def test_both_engines_agree(self):
        # abstrait aligné sur le 2D : accord demandé à 10 % ou 1 yard près (0,65 yard par passe)
        tolerances = {"sacks": 0.7, "cmp_pct": 0.04, "ypa": 0.65, "pass_att": 4, "pass_td": 0.5, "points": 4.0, "fga": 0.6}
        off = {k: (self.d2[k], self.abstract[k]) for k, tol in tolerances.items() if abs(self.d2[k] - self.abstract[k]) > tol}
        self.assertEqual(off, {}, f"2D vs abstract differ beyond tolerance: {off}")


if __name__ == "__main__":
    unittest.main()
