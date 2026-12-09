"""
Séquelles durables d'une blessure grave : un genou ou une jambe qui lâche coûte de la vitesse et de l'agilité POUR TOUJOURS (les séquelles de
Game/body.py, elles, guérissent en partie chaque intersaison). Une grosse blessure aux bras, à la tête ou au torse coûte aussi quelques points
d'attributs liés. Les blessures légères ne laissent rien ; les complications laissent presque toujours une trace.
"""
import numpy as np
import pandas as pd

MIN_WEEKS = 6                    # en dessous : blessure sans séquelle durable (sauf complication)
CHANCE_SERIOUS = 0.6             # probabilité d'une perte durable pour une blessure grave sans complication
COMPLICATION_BONUS = 2           # points de perte en plus si la blessure a eu des complications
AGE_SLOPE = 0.05                 # +5 % de perte par année après 27 ans
# attributs touchés selon la zone ; la perte est répartie au hasard entre eux. Seuls les attributs présents (> 10) pour le poste sont touchés.
AFFECTED = {
    "knees": ["speed", "agility"],
    "legs": ["speed", "agility", "stamina"],
    "arms": {"QB": ["accuracy", "arm_talent"], "default": ["catching", "carrying", "strength"]},
    "head": ["awareness", "vision"],
    "torso": ["strength", "stamina"],
}
SEVERITY = ((17, (3, 6)), (12, (2, 4)), (MIN_WEEKS, (1, 3)))      # (semaines mini, (perte mini, perte maxi))


def loss_points(weeks, complication, age, rng):
    """Points perdus au total pour cette blessure (0 si aucune séquelle durable)."""
    if weeks < MIN_WEEKS and not complication:
        return 0
    if not complication and rng.random() >= CHANCE_SERIOUS:
        return 0
    low, high = next((rng_ for w, rng_ in SEVERITY if weeks >= w), (1, 2))
    points = int(rng.integers(low, high + 1)) + (COMPLICATION_BONUS if complication else 0)
    return int(round(points * (1.0 + AGE_SLOPE * max(0, int(age) - 27))))


def attributes_for(part, position):
    options = AFFECTED.get(part, [])
    if isinstance(options, dict):
        options = options.get(position, options["default"])
    return options


def apply(injuries, rng, path="Players/all_players_ratings.csv"):
    """
    Applique les pertes durables des blessures de la semaine au fichier des notes et recalcule la note globale.
    Ajoute `lost` ({attribut: points}) à chaque blessure concernée. Retourne le nombre de joueurs touchés.
    """
    candidates = [i for i in injuries if i.get("part") and (i["weeks"] >= MIN_WEEKS or i.get("complication"))]
    if not candidates:
        return 0
    from Players.players_progression import compute_grades, _weights_by_position
    ratings = pd.read_csv(path)
    index = {pid: n for n, pid in reversed(list(enumerate(ratings["player_id"])))}
    touched = 0
    for inj in candidates:
        n = index.get(inj["player_id"])
        if n is None:
            continue
        row = ratings.iloc[n]
        points = loss_points(int(inj["weeks"]), bool(inj.get("complication")), row["age"], rng)
        names = [a for a in attributes_for(inj["part"], row["position"]) if a in ratings.columns and row[a] > 10]
        if not points or not names:
            continue
        lost = {}
        for _ in range(points):
            a = names[int(rng.integers(len(names)))]
            lost[a] = lost.get(a, 0) + 1
        for a, k in lost.items():
            ratings.loc[ratings.index[n], a] = max(11, int(row[a]) - k)
        inj["lost"] = lost
        touched += 1
    if touched:
        weights = _weights_by_position(pd.read_csv("Players/Players_weights.csv", sep=";"))
        ratings["grade"] = compute_grades(ratings, weights)
        ratings.to_csv(path, index=False)
    return touched
