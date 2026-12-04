"""
Santé par partie du corps : tête, torse, bras, jambes, genoux. Chaque joueur a, pour chaque zone, une note de solidité (base propre au joueur
autour de sa durabilité, FootballEngine/knowledge.body_baseline) moins les séquelles accumulées (colonnes bd_* de Players/player_status.csv).

Une blessure touche une zone (tirée selon le poste, les zones fragiles étant plus exposées) et l'abîme selon sa gravité. Rarement (4 % des
blessures, 12 % des graves), une blessure déclenche des complications : grosse séquelle et absence plus longue, même chez un joueur sans
antécédent. Une zone abîmée rallonge les absences, augmente le risque de blessure (match et usure) et, aux jambes / genoux, ralentit le joueur.
"""
import numpy as np

from FootballEngine import knowledge as KN

PARTS = KN.BODY_PARTS
LABELS = {"head": "Tête", "torso": "Torse", "arms": "Bras", "legs": "Jambes", "knees": "Genoux"}
COLUMNS = KN.BODY_COLUMNS

# exposition de chaque zone selon le poste (somme ~1)
WEIGHTS = {
    "QB": {"head": .10, "torso": .14, "arms": .38, "legs": .18, "knees": .20},
    "RB": {"head": .06, "torso": .10, "arms": .10, "legs": .40, "knees": .34},
    "WR": {"head": .09, "torso": .09, "arms": .12, "legs": .40, "knees": .30},
    "TE": {"head": .08, "torso": .12, "arms": .15, "legs": .35, "knees": .30},
    "OL": {"head": .07, "torso": .12, "arms": .16, "legs": .30, "knees": .35},
    "DL": {"head": .07, "torso": .13, "arms": .17, "legs": .30, "knees": .33},
    "LB": {"head": .09, "torso": .14, "arms": .14, "legs": .33, "knees": .30},
    "CB": {"head": .08, "torso": .08, "arms": .10, "legs": .42, "knees": .32},
    "S": {"head": .10, "torso": .10, "arms": .10, "legs": .38, "knees": .32},
    "K": {"head": .02, "torso": .06, "arms": .02, "legs": .60, "knees": .30},
    "P": {"head": .02, "torso": .06, "arms": .02, "legs": .60, "knees": .30},
}
COMPLICATION = 0.04              # chance qu'une blessure déclenche des complications
COMPLICATION_SEVERE = 0.12       # ... pour une blessure grave (4 semaines ou plus)
HEAL_OFFSEASON = 0.20            # part des séquelles qui guérit pendant l'intersaison


def ensure_columns(status):
    for c in COLUMNS.values():
        if c not in status.columns:
            status[c] = 0.0
        status[c] = status[c].fillna(0.0)
    return status


def ratings_of(player_id, durability, damage_row=None):
    """{zone: note 5-99}. damage_row : {zone: séquelles} ou None."""
    return KN.body_ratings(player_id, durability, damage_row)


def pick_part(position, ratings, rng):
    """Zone touchée par une blessure : poids du poste, majoré pour les zones déjà fragiles."""
    w = WEIGHTS.get(position, WEIGHTS["WR"])
    weights = np.array([w[p] * (1.0 + (100.0 - ratings[p]) / 60.0) for p in PARTS])
    return PARTS[int(rng.choice(len(PARTS), p=weights / weights.sum()))]


def injure(player_id, position, durability, weeks, damage, rng):
    """
    Applique une blessure de `weeks` semaines : choisit la zone, ajoute les séquelles à `damage` ({zone: points}, modifié en place) et retourne
    (zone, semaines d'absence ajustées, complications ?). Une zone abîmée allonge l'absence (x1 à x1,8).
    """
    ratings = ratings_of(player_id, durability, damage)
    part = pick_part(position, ratings, rng)
    weeks = int(max(1, round(weeks * (1.0 + min(0.8, max(0.0, 70.0 - ratings[part]) / 100.0)))))
    if weeks <= 3:
        hit = rng.uniform(0.5, 2.0)
    elif weeks < 17:
        hit = rng.uniform(2.0, 6.0)
    else:
        hit = rng.uniform(6.0, 12.0)
    complication = bool(rng.random() < (COMPLICATION_SEVERE if weeks >= 4 else COMPLICATION))
    if complication:
        hit += rng.uniform(10.0, 20.0)
        weeks += int(rng.integers(2, 5)) if weeks < 17 else 0
    damage[part] = float(damage.get(part, 0.0)) + hit
    return part, weeks, complication


def fragility_excess(ratings):
    """0 si toutes les zones sont saines, jusqu'à 1 pour une zone à 0 (sous 70)."""
    return max(0.0, (70.0 - min(ratings.values())) / 70.0)


def offseason(status):
    """Les séquelles guérissent un peu pendant l'intersaison."""
    for c in COLUMNS.values():
        if c in status.columns:
            status[c] = status[c].fillna(0.0) * (1.0 - HEAL_OFFSEASON)
    return status


def view(player_id, durability, status_row=None):
    """Fiche santé : [{part, label, rating, base, damage}] (la plus faible zone en dernier n'est pas triée : ordre fixe)."""
    damage = {}
    if status_row is not None:
        damage = {p: float(status_row.get(c, 0.0) or 0.0) for p, c in COLUMNS.items()}
    ratings = ratings_of(player_id, durability, damage)
    return [{"part": p, "label": LABELS[p], "rating": int(round(ratings[p])), "damage": round(damage.get(p, 0.0), 1)} for p in PARTS]
