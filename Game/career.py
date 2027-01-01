"""
Propriétaire et carrière (logique pure) : objectif de victoires, patience, verdict de fin de saison, historique.

Chaque saison le propriétaire attend un nombre de victoires lié à la force de l'effectif. À la fin de la saison la patience
monte ou baisse selon l'écart à l'objectif et le parcours en playoffs. Sous le seuil de licenciement, le GM est renvoyé et
peut reprendre une autre équipe.
"""
import numpy as np

START_PATIENCE = 70.0
FIRING_THRESHOLD = 20.0
VERDICTS = [(75, "Total confidence"), (50, "Confidence"), (35, "Under watch"), (FIRING_THRESHOLD, "On the hot seat"), (-1e9, "Fired")]
PLAYOFF_STAGES = ["Did not qualify", "Eliminated in Wild Card", "Eliminated in Divisional", "Eliminated in conference championship",
                  "Super Bowl finalist", "Champion"]
STAGE_BONUS = {"Did not qualify": 0, "Eliminated in Wild Card": 6, "Eliminated in Divisional": 11, "Eliminated in conference championship": 16,
               "Super Bowl finalist": 22, "Champion": 40}


def expected_wins(strength_percentile):
    """Objectif de victoires (saison de 17 matchs) selon la force de l'effectif parmi la ligue (0 = le plus faible, 1 = le plus fort)."""
    return float(np.clip(5.3 + 8.5 * float(strength_percentile), 4.0, 13.5))


def season_delta(wins, expected, stage):
    """Variation de patience : 3 points par victoire d'écart à l'objectif (+ bonus de parcours en playoffs)."""
    return 3.0 * (float(wins) - float(expected)) + STAGE_BONUS.get(stage, 0)


EXPECTATION_STEP = 7.0


def expected_stage_index(strength_percentile, win_now=False):
    """Parcours de playoffs attendu (indice dans PLAYOFF_STAGES) : rien pour un effectif faible, une qualification, un match gagné, une finale de conférence pour les meilleurs."""
    pct = float(strength_percentile)
    idx = 0 if pct < 0.4 else 1 if pct < 0.7 else 2 if pct < 0.9 else 3
    if win_now and pct >= 0.5:
        idx += 1
    return min(idx, 4)


def playoff_expectation_delta(strength_percentile, stage, win_now=False):
    """Malus (jamais de bonus : STAGE_BONUS récompense déjà le parcours) quand le parcours reste en dessous de ce qu'on attendait de l'équipe."""
    gap = PLAYOFF_STAGES.index(stage) - expected_stage_index(strength_percentile, win_now)
    return -EXPECTATION_STEP * max(0, -gap)


def update_patience(patience, wins, expected, stage):
    """Nouvelle patience (0-100) : la patience excessive ou la colère retombent d'un cinquième vers 50 chaque saison."""
    value = float(patience) + season_delta(wins, expected, stage)
    value += (50.0 - value) * 0.10
    return float(np.clip(value, 0.0, 100.0))


# --- Popularité et finances : deux objectifs supplémentaires du propriétaire
START_POPULARITY = 50.0
REVENUE_BASE = 1.25                 # recettes = REVENUE_BASE x plafond à popularité 50
REVENUE_POPULARITY = 0.30           # +/- 30 % du plafond entre popularité 0 et 100
PLAYOFF_REVENUE = {"Did not qualify": 0.0, "Eliminated in Wild Card": 0.006, "Eliminated in Divisional": 0.012, "Eliminated in conference championship": 0.018,
                   "Super Bowl finalist": 0.026, "Champion": 0.035}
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
    "gm": "Win, but especially manage: positive profit, controlled cap, popularity.",
    "coach": "Win: wins and playoff appearances (finances are not your concern).",
    "gm_coach": "Win and manage: wins, playoff run, profit, and popularity.",
    "career": "Winning: wins and playoff runs; your coach reputation (Career screen) determines promotions and offers.",
}
SCENARIO_WON_BONUS = 15.0
SCENARIO_LOST_PENALTY = -12.0


def mode_weights(mode):
    return MODE_WEIGHTS.get(mode, MODE_WEIGHTS["gm_coach"])


# Un coach ne choisit pas ses joueurs : avec un effectif du dernier tiers de la ligue, le propriétaire s'en prend d'abord au GM.
SHIELD_BELOW, SHIELD_MAX = 0.35, 0.70        # sous ce rang d'effectif (0 = le plus faible), les défaites pèsent moins ; jusqu'à 70 % de moins pour le pire effectif
SAFE_BELOW, SAFE_PATIENCE = 0.20, 25.0       # parmi les 6 ou 7 pires effectifs : une seule saison ne suffit pas à être renvoyé
SHIELDED_MODES = ("coach", "career")         # en GM ou en GM + coach, l'effectif, c'est vous


def roster_shield(strength_percentile, mode):
    """Part des reproches (défaites, impopularité) que la faiblesse de l'effectif épargne au coach : 0 à SHIELD_MAX."""
    if mode not in SHIELDED_MODES or strength_percentile is None:
        return 0.0
    return float(SHIELD_MAX * np.clip((SHIELD_BELOW - float(strength_percentile)) / SHIELD_BELOW, 0.0, 1.0))


def keep_job(before, after, strength_percentile, mode):
    """Un des pires effectifs de la ligue : la patience du propriétaire ne tombe pas sous le seuil de renvoi cette saison (sauf si elle y était déjà)."""
    if mode in SHIELDED_MODES and strength_percentile is not None and float(strength_percentile) <= SAFE_BELOW:
        return float(max(after, min(float(before), SAFE_PATIENCE)))
    return float(after)


def season_patience(before, wins, expected, stage, mode, profit, cap, popularity, scenario_result=None, strength=None):
    """
    Nouvelle patience du propriétaire en fin de saison : victoires / playoffs, bénéfice, popularité (chacun pondéré selon le mode de jeu)
    et réussite ou échec de l'objectif du scénario (bonus ou malus ponctuel). `strength` : rang de l'effectif (0 à 1), qui protège un coach mal entouré. Retourne (patience, détail des variations).
    """
    w = mode_weights(mode)
    detail = {"wins": w["wins"] * season_delta(wins, expected, stage), "finance": w["finance"] * finance_delta(profit, cap),
              "popularity": w["popularity"] * popularity_delta(popularity),
              "scenario": SCENARIO_WON_BONUS if scenario_result == "won" else (SCENARIO_LOST_PENALTY if scenario_result == "lost" else 0.0)}
    detail["roster"] = -roster_shield(strength, mode) * (min(0.0, detail["wins"]) + min(0.0, detail["popularity"]))
    value = float(before) + detail["wins"]
    value += (50.0 - value) * 0.10
    value += detail["finance"] + detail["popularity"] + detail["scenario"] + detail["roster"]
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
    history = [h for h in history if "wins" in h]                 # les renvois et les signatures sont aussi dans l'historique ({year, team, event})
    if not history:
        return {"seasons": 0, "titles": 0, "wins": 0, "losses": 0, "best": None}
    best = max(history, key=lambda h: (h["wins"], STAGE_BONUS.get(h["stage"], 0)))
    return {"seasons": len(history), "titles": sum(1 for h in history if h["stage"] == "Champion"),
            "wins": sum(h["wins"] for h in history), "losses": sum(h["losses"] for h in history),
            "best": {"year": best["year"], "team": best["team"], "wins": best["wins"], "stage": best["stage"]}}
