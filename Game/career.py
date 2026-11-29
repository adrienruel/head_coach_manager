"""
Propriétaire et carrière (logique pure) : objectif de victoires, patience, verdict de fin de saison, historique.

Chaque saison le propriétaire attend un nombre de victoires lié à la force de l'effectif. À la fin de la saison la patience
monte ou baisse selon l'écart à l'objectif et le parcours en playoffs. Sous le seuil de licenciement, le GM est renvoyé et
peut reprendre une autre équipe.
"""
import numpy as np

START_PATIENCE = 70.0
FIRING_THRESHOLD = 20.0
VERDICTS = [(75, "Confiance totale"), (50, "Confiance"), (35, "Sous surveillance"), (FIRING_THRESHOLD, "Sur la sellette"), (-1e9, "Licencié")]
PLAYOFF_STAGES = ["Non qualifié", "Éliminé au Wild Card", "Éliminé en Divisional", "Éliminé en finale de conférence",
                  "Finaliste du Super Bowl", "Champion"]
STAGE_BONUS = {"Non qualifié": 0, "Éliminé au Wild Card": 6, "Éliminé en Divisional": 11, "Éliminé en finale de conférence": 16,
               "Finaliste du Super Bowl": 22, "Champion": 40}


def expected_wins(strength_percentile):
    """Objectif de victoires (saison de 16 matchs) selon la force de l'effectif parmi la ligue (0 = le plus faible, 1 = le plus fort)."""
    return float(np.clip(5.0 + 8.0 * float(strength_percentile), 4.0, 13.0))


def season_delta(wins, expected, stage):
    """Variation de patience : 3 points par victoire d'écart à l'objectif (+ bonus de parcours en playoffs)."""
    return 3.0 * (float(wins) - float(expected)) + STAGE_BONUS.get(stage, 0)


def update_patience(patience, wins, expected, stage):
    """Nouvelle patience (0-100) : la patience excessive ou la colère retombent d'un cinquième vers 50 chaque saison."""
    value = float(patience) + season_delta(wins, expected, stage)
    value += (50.0 - value) * 0.10
    return float(np.clip(value, 0.0, 100.0))


def verdict(patience):
    for threshold, label in VERDICTS:
        if patience >= threshold:
            return label
    return VERDICTS[-1][1]


def is_fired(patience):
    return patience < FIRING_THRESHOLD


def playoff_stage(made_playoffs, rounds_won, lost_final=False, champion=False):
    """Parcours en playoffs : rounds gagnés (0 à 3) puis finale perdue ou gagnée."""
    if champion:
        return "Champion"
    if not made_playoffs:
        return PLAYOFF_STAGES[0]
    if lost_final:
        return PLAYOFF_STAGES[4]
    return PLAYOFF_STAGES[1 + min(int(rounds_won), 2)]


def job_offers(last_wins, current_team, rng, n=3):
    """Équipes qui proposent un poste après un licenciement : de préférence celles qui ont le moins gagné. {équipe: victoires}."""
    pool = sorted((t for t in last_wins if t != current_team), key=lambda t: last_wins[t])[:12]
    n = min(n, len(pool))
    return [str(t) for t in rng.choice(pool, size=n, replace=False)] if n else []


def career_summary(history):
    """Titres, meilleure saison, bilan cumulé à partir de l'historique (liste de dicts avec year, team, wins, losses, stage)."""
    if not history:
        return {"seasons": 0, "titles": 0, "wins": 0, "losses": 0, "best": None}
    best = max(history, key=lambda h: (h["wins"], STAGE_BONUS.get(h["stage"], 0)))
    return {"seasons": len(history), "titles": sum(1 for h in history if h["stage"] == "Champion"),
            "wins": sum(h["wins"] for h in history), "losses": sum(h["losses"] for h in history),
            "best": {"year": best["year"], "team": best["team"], "wins": best["wins"], "stage": best["stage"]}}
