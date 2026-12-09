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
    """Objectif de victoires (saison de 17 matchs) selon la force de l'effectif parmi la ligue (0 = le plus faible, 1 = le plus fort)."""
    return float(np.clip(5.3 + 8.5 * float(strength_percentile), 4.0, 13.5))


def season_delta(wins, expected, stage):
    """Variation de patience : 3 points par victoire d'écart à l'objectif (+ bonus de parcours en playoffs)."""
    return 3.0 * (float(wins) - float(expected)) + STAGE_BONUS.get(stage, 0)


def update_patience(patience, wins, expected, stage):
    """Nouvelle patience (0-100) : la patience excessive ou la colère retombent d'un cinquième vers 50 chaque saison."""
    value = float(patience) + season_delta(wins, expected, stage)
    value += (50.0 - value) * 0.10
    return float(np.clip(value, 0.0, 100.0))


# --- Popularité et finances : deux objectifs supplémentaires du propriétaire
START_POPULARITY = 50.0
REVENUE_BASE = 1.25                 # recettes = REVENUE_BASE x plafond à popularité 50
REVENUE_POPULARITY = 0.30           # +/- 30 % du plafond entre popularité 0 et 100
PLAYOFF_REVENUE = {"Non qualifié": 0.0, "Éliminé au Wild Card": 0.006, "Éliminé en Divisional": 0.012, "Éliminé en finale de conférence": 0.018,
                   "Finaliste du Super Bowl": 0.026, "Champion": 0.035}
OPERATIONS_COST = 0.12              # autres frais d'exploitation, en part du plafond
PROFIT_WEIGHT, POPULARITY_WEIGHT = 1.5, 0.08


def update_popularity(popularity, wins, stage):
    """Popularité (0-100) : monte avec les victoires et les playoffs, revient doucement vers 50."""
    value = float(popularity) + 1.6 * (float(wins) - 8.5) + 0.35 * STAGE_BONUS.get(stage, 0)
    value += (50.0 - value) * 0.08
    return float(np.clip(value, 0.0, 100.0))


def season_finances(cap, popularity, stage, payroll, staff_payroll):
    """Recettes, dépenses et bénéfice de la saison (montants en $, calés sur le plafond)."""
    revenue = cap * (REVENUE_BASE + REVENUE_POPULARITY * (float(popularity) - 50.0) / 50.0 + PLAYOFF_REVENUE.get(stage, 0.0))
    expenses = float(payroll) + float(staff_payroll) + OPERATIONS_COST * cap
    return {"revenue": float(revenue), "expenses": float(expenses), "profit": float(revenue - expenses)}


def finance_delta(profit, cap):
    """Variation de patience due au bénéfice : +1,5 point par 1 % du plafond de bénéfice (borné à +/- 6)."""
    return float(np.clip(PROFIT_WEIGHT * 100.0 * float(profit) / float(cap), -6.0, 6.0))


def popularity_delta(popularity):
    """Variation de patience due à la popularité : positive au-dessus de 50, négative en dessous (au plus +/- 4)."""
    return float(np.clip(POPULARITY_WEIGHT * (float(popularity) - 50.0), -4.0, 4.0))


def staff_budget_multiplier(popularity):
    """Le budget du staff suit les recettes : de 0,9 (popularité 0) à 1,1 (popularité 100)."""
    return 0.9 + 0.2 * float(popularity) / 100.0


# --- Objectifs du propriétaire selon le mode de jeu et le scénario
MODE_WEIGHTS = {
    "gm": {"wins": 0.8, "finance": 1.5, "popularity": 1.0},          # le GM répond des comptes : bénéfice et plafond comptent davantage
    "coach": {"wins": 1.2, "finance": 0.0, "popularity": 1.0},       # le coach répond des résultats sur le terrain
    "gm_coach": {"wins": 1.0, "finance": 1.0, "popularity": 1.0},
    "career": {"wins": 1.0, "finance": 0.0, "popularity": 0.5},      # un coordinateur répond des résultats ; son vrai juge est sa réputation (Game/oc_career.py)
}
MODE_OBJECTIVES = {
    "gm": "Gagner, mais surtout gérer : bénéfice positif, plafond maîtrisé, popularité.",
    "coach": "Gagner : victoires et parcours en playoffs (les finances ne sont pas de votre ressort).",
    "gm_coach": "Gagner et gérer : victoires, parcours en playoffs, bénéfice et popularité.",
    "career": "Gagner : victoires et parcours en playoffs ; votre réputation de coach (écran Carrière) décide des promotions et des offres.",
}
SCENARIO_WON_BONUS = 15.0
SCENARIO_LOST_PENALTY = -12.0


def mode_weights(mode):
    return MODE_WEIGHTS.get(mode, MODE_WEIGHTS["gm_coach"])


def season_patience(before, wins, expected, stage, mode, profit, cap, popularity, scenario_result=None):
    """
    Nouvelle patience du propriétaire en fin de saison : victoires / playoffs, bénéfice, popularité (chacun pondéré selon le mode de jeu)
    et réussite ou échec de l'objectif du scénario (bonus ou malus ponctuel). Retourne (patience, détail des variations).
    """
    w = mode_weights(mode)
    detail = {"wins": w["wins"] * season_delta(wins, expected, stage), "finance": w["finance"] * finance_delta(profit, cap),
              "popularity": w["popularity"] * popularity_delta(popularity),
              "scenario": SCENARIO_WON_BONUS if scenario_result == "won" else (SCENARIO_LOST_PENALTY if scenario_result == "lost" else 0.0)}
    value = float(before) + detail["wins"]
    value += (50.0 - value) * 0.10
    value += detail["finance"] + detail["popularity"] + detail["scenario"]
    return float(np.clip(value, 0.0, 100.0)), {k: round(v, 1) for k, v in detail.items()}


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
