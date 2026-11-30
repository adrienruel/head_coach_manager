"""
Scouts (logique pure). Chaque équipe a UN scout dans son staff (poste "SCOUT" de Coaches/team_coaches.csv).

Un scout a une note d'évaluation (0-100) pour chacun des 11 postes (eval_QB ... eval_P) et une note d'évaluation du potentiel
(eval_potential). Elles fixent la précision des évaluations de l'équipe (voir Teams/scouting.py : niveau 1 à 6, plus il est haut,
plus l'erreur d'évaluation des joueurs est faible) : le niveau d'un poste vient de eval_<poste>, celui du potentiel de eval_potential.
"""
import numpy as np

POSITIONS = ["QB", "RB", "WR", "TE", "OL", "DL", "LB", "CB", "S", "K", "P"]
EVAL_COLUMNS = ["eval_" + p for p in POSITIONS]
ALL_EVAL = EVAL_COLUMNS + ["eval_potential"]
SCOUTS_PATH = "Coaches/scouts.csv"
DEFAULT_LEVEL = 3.0
ATTRIBUTE_CEILING = 95


def level(evaluation):
    """Note d'évaluation (0-100) -> niveau de scouting (1 = mauvais ... 6 = excellent)."""
    return float(1.0 + 5.0 * np.clip(float(evaluation), 0.0, 100.0) / 100.0)


def overall(scout):
    """Note globale d'un scout : moyenne des postes (70 %) et du potentiel (30 %)."""
    return float(0.7 * np.mean([float(scout[c]) for c in EVAL_COLUMNS]) + 0.3 * float(scout["eval_potential"]))


def team_levels(scout):
    """Ligne de Teams/team_scouts.csv pour un scout : {poste_catégorie: niveau, 'potential': niveau}. None = niveau par défaut."""
    out = {}
    for pos in POSITIONS:
        lv = level(scout[f"eval_{pos}"]) if scout is not None else DEFAULT_LEVEL
        for cat in ("physical", "technical", "mental"):
            out[f"{pos}_{cat}"] = round(lv, 2)
    out["potential"] = round(level(scout["eval_potential"]) if scout is not None else DEFAULT_LEVEL, 2)
    return out


PHYSIO_WEIGHTS = {"recovery": 0.35, "injury_prevention": 0.35, "cardio": 0.15, "team_chemistry": 0.15}
PHYSIOS_PATH = "Coaches/physios.csv"


def physio_overall(physio):
    """Note d'un physio : guérison et prévention des blessures d'abord, puis endurance et moral."""
    return float(sum(float(physio[k]) * w for k, w in PHYSIO_WEIGHTS.items()))


def generate_scout(rng, name, scout_id, motivations=("money", "winning", "fit", "security")):
    """Un scout : talent général, spécialisations par poste, flair pour le potentiel."""
    age = int(rng.integers(28, 70))
    general = float(rng.normal(58, 12)) + 0.1 * (age - 45)
    out = {"coach_id": scout_id, "name": name, "age": age, "position": "SCOUT", "secondary position": "", "scheme": "Scout"}
    for pos in POSITIONS:
        out["eval_" + pos] = int(np.clip(round(general + rng.normal(0, 10)), 25, ATTRIBUTE_CEILING))
    out["eval_potential"] = int(np.clip(round(0.6 * general + 0.4 * 55 + rng.normal(0, 13)), 25, ATTRIBUTE_CEILING))
    out["motivation"] = str(rng.choice(list(motivations), p=[0.30, 0.30, 0.20, 0.20]))
    out["played_pro"] = bool(rng.random() < 0.3)
    out["former_player_id"] = ""
    return out


def progress(scout, rng):
    """Évolution annuelle : l'expérience affine l'évaluation jusqu'à ~55 ans, léger recul après 62 ans."""
    out = dict(scout)
    age = int(scout["age"])
    for col in ALL_EVAL:
        drift = rng.normal(0.6, 1.2) if age < 55 else (rng.normal(0.0, 1.0) if age < 62 else rng.normal(-1.0, 1.0))
        out[col] = int(np.clip(round(float(scout[col]) + drift), 20, ATTRIBUTE_CEILING))
    return out
