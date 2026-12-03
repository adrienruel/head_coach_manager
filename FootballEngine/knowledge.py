"""
Ce que le joueur sait et qui il est les jours de match (côté moteur, sans dépendance au reste du jeu) :

  - maîtrise du playbook : chaque joueur offensif a un niveau de maîtrise (0-100) de chaque jeu (courses et concepts de passe). Un jeu bien
    maîtrisé s'exécute mieux (points d'attributs en plus pendant l'action), un jeu mal connu moins bien. Les valeurs apprises sont dans
    Players/playbook_mastery.csv (écrites par Game/playbook_learning.py) ; sans ligne, la maîtrise par défaut dépend de l'expérience
    (concepts génériques vus en carrière) et de l'attribut learning.
  - attributs cachés (jamais affichés) : consistency (régularité d'un match à l'autre) et clutch (rendement dans les fins de match serrées).
    Valeurs stables tirées de l'identifiant du joueur (aucune donnée à migrer) ; Players/hidden_traits.csv peut les surcharger.
"""
import hashlib
import os
import random
from typing import Dict, Optional, Tuple

import pandas as pd

MASTERY_PATH = "Players/playbook_mastery.csv"
TRAITS_PATH = "Players/hidden_traits.csv"
OFFENSE_POSITIONS = ("QB", "RB", "WR", "TE", "OL")

# --- maîtrise du playbook
NEUTRAL = 66.0                # maîtrise « moyenne de la ligue » : aucun effet
EXEC_SLOPE = 0.075            # points d'attributs par point de maîtrise
EXEC_MIN, EXEC_MAX = -3.5, 2.5


def default_mastery(exp: float, learning: float) -> float:
    """Maîtrise d'un jeu jamais travaillé : un vétéran connaît les concepts de base, un rookie peu (learning aide un peu)."""
    return max(38.0, min(74.0, 52.0 + 2.2 * min(max(exp, 0.0), 8.0) + 0.2 * (learning - 70.0)))


def mastery_of(player, play: str) -> float:
    m = getattr(player, "mastery", None) or {}
    if play in m:
        return m[play]
    return default_mastery(getattr(player, "exp", 0.0), player.a.get("learning", 70.0))


def exec_points(mastery: float) -> float:
    """Points d'attributs pendant l'action selon la maîtrise du jeu appelé (environ -3,5 à +2,5)."""
    return max(EXEC_MIN, min(EXEC_MAX, (mastery - NEUTRAL) * EXEC_SLOPE))


def learn_factor(learning: float) -> float:
    """Vitesse d'apprentissage : x0,7 à learning 60, x1 à 75, x1,5 à 99."""
    return (max(learning, 30.0) / 75.0) ** 1.5


def load_mastery(path: str = MASTERY_PATH) -> Dict[str, Dict[str, float]]:
    if not os.path.exists(path):
        return {}
    df = pd.read_csv(path, dtype={"player_id": str})
    out: Dict[str, Dict[str, float]] = {}
    for pid, play, m in zip(df["player_id"], df["play"], df["mastery"]):
        out.setdefault(pid, {})[play] = float(m)
    return out


# --- attributs cachés
CLUTCH_SLOPE = 0.06           # points par point de clutch au-dessus / en dessous de 50 (environ ±3)
FORM_SD_MIN, FORM_SD_SPAN = 0.5, 5.0       # écart type de la forme du jour : 0,5 (consistency 100) à 5,5 (consistency 0)


def hidden_traits(player_id: str, overrides: Optional[Dict[str, Tuple[float, float]]] = None) -> Tuple[float, float]:
    """(consistency, clutch) du joueur : stables d'une saison à l'autre, jamais affichés."""
    if overrides and player_id in overrides:
        return overrides[player_id]
    h = int(hashlib.sha1(f"hidden-{player_id}".encode()).hexdigest()[:12], 16)
    r = random.Random(h)
    consistency = max(20.0, min(99.0, r.gauss(68.0, 13.0)))
    clutch = max(5.0, min(99.0, r.gauss(50.0, 15.0)))
    return round(consistency, 1), round(clutch, 1)


def load_trait_overrides(path: str = TRAITS_PATH) -> Dict[str, Tuple[float, float]]:
    if not os.path.exists(path):
        return {}
    df = pd.read_csv(path, dtype={"player_id": str})
    return {p: (float(c), float(k)) for p, c, k in zip(df["player_id"], df["consistency"], df["clutch"])}


def day_form(consistency: float, rng) -> float:
    """Forme du jour (points sur tous les attributs pour un match) : un joueur régulier varie peu, un irrégulier beaucoup."""
    return rng.gauss(0.0, FORM_SD_MIN + FORM_SD_SPAN * (1.0 - consistency / 100.0))


def clutch_points(clutch: float) -> float:
    return (clutch - 50.0) * CLUTCH_SLOPE


def is_clutch(quarter: int, overtime: bool, score_diff: int) -> bool:
    """Fin de match serrée : 4e quart-temps ou prolongation, écart d'une possession au plus."""
    return (quarter >= 4 or overtime) and abs(score_diff) <= 8
