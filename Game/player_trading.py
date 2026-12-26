"""
Valeur d'un joueur pour une équipe lors d'un échange (logique pure, sans fichiers).

Idée centrale : un joueur ne vaut pas la même chose pour tout le monde. Sa valeur pour une équipe est
ce qu'il change à SA ligne à ce poste :
  * pour l'équipe qui le possède : ce qu'elle perd en le cédant, c'est l'écart avec son remplaçant. Un QB 89 avec
    un remplaçant à 87 coûte peu à céder ; avec un remplaçant à 75, beaucoup plus ;
  * pour l'équipe qui le convoite : ce qu'il ajoute à sa ligne. Un QB 89 n'apporte presque rien à une équipe qui
    en a déjà un à 90, et énormément à une équipe dont le titulaire est à 70.

La force d'un poste est la somme pondérée des meilleurs joueurs : les titulaires comptent plein tarif, le premier
remplaçant un quart (blessures), les autres rien. Les places vides (ou tenues par un joueur sous ce niveau) sont comblées par un agent libre.
Les notes utilisées sont celles de l'équipe (son scouting), pas les vraies notes.
"""
import numpy as np

from Game import team_mode

# poids des postes (un QB change beaucoup plus un match qu'un punter) ; nombre de titulaires = roster_minimum.for_ratings
POSITION_IMPORTANCE = {"QB": 3.0, "WR": 1.3, "RB": 0.9, "FB": 0.3, "TE": 1.0, "OL": 1.2, "DL": 1.4, "LB": 1.1, "CB": 1.3,
                       "S": 1.0, "K": 0.4, "P": 0.3}
STARTERS = {"QB": 1, "RB": 2, "WR": 3, "TE": 2, "OL": 5, "DL": 4, "LB": 3, "CB": 3, "S": 2, "K": 1, "P": 1}
BACKUP_WEIGHT = 0.25
UNITS_PER_POINT = 10.0           # 1 point de force de poste (pondéré) = 10 unités de valeur (échelle des picks)
SURPLUS_UNITS_PER_M = 12.0       # 1 M$ d'économie salariale par an = 12 unités
MAX_HORIZON_YEARS = 4
GUARANTEE_WEIGHT = 0.5           # part du risque de garantie comptée dans la qualité d'un contrat
AI_MARGIN = 0.05                 # l'IA exige 5 % de plus que ce qu'elle cède...
AI_MIN_GAIN = 25.0               # ...et au moins 25 unités (environ un pick de 5e tour)
DEFAULT_REPLACEMENT = 60.0
REFUSAL_LOSS_FACTOR = 0.5       # un joueur en dernière année qui refuse de prolonger : son équipe perd moitié moins à le céder


def horizon(age, years):
    """Nombre d'années de service pondéré par le déclin lié à l'âge (jusqu'à 4 ans de contrat)."""
    decay = 0.97 if age <= 27 else (0.90 if age <= 30 else 0.80)
    n = int(max(1, min(MAX_HORIZON_YEARS, years)))
    return sum(decay ** y for y in range(n))


def position_score(grades, position, replacement):
    """Force du poste : titulaires plein tarif + 1er remplaçant à BACKUP_WEIGHT ; les places vides valent `replacement`."""
    starters = STARTERS.get(position, 1)
    slots = starters + 1
    # un agent libre de niveau `replacement` est toujours disponible : personne ne joue sous ce niveau
    top = sorted(list(grades) + [replacement] * slots, reverse=True)[:slots]
    weights = [1.0] * starters + [BACKUP_WEIGHT]
    return float(sum(w * g for w, g in zip(weights, top)))


def surplus_units(ask, salary, years, guarantee=0.0, risk=0.0, age=27):
    """
    Qualité du contrat : écart entre le prix du marché et le salaire (positif = joueur sous-payé), moins le risque lié aux garanties
    (argent garanti x probabilité d'avoir à couper un joueur blessé ou sur le déclin : un contrat très garanti pèse sur celui qui le reprend).
    """
    from Game import guarantees
    value = (ask - salary) / 1e6 * SURPLUS_UNITS_PER_M * max(1, min(3, years))
    at_stake = float(salary) * float(guarantee) * max(1, min(guarantees.DEAD_MAX_YEARS, years))
    return value - GUARANTEE_WEIGHT * at_stake * guarantees.exposure(risk, age) / 1e6 * SURPLUS_UNITS_PER_M


def trade_delta(roster, incoming, outgoing, replacement, pick_in=0.0, pick_out=0.0, mode="balanced"):
    """
    Variation de valeur (en unités) pour une équipe qui reçoit `incoming` et cède `outgoing`.
    roster / incoming / outgoing : listes de dicts {player_id, position, grade, age, years, salary, ask}
    (grade = note du joueur dans l'évaluation de CETTE équipe). `replacement` : {poste: note d'un agent libre}.
    `mode` : "win_now", "rebuild" ou "balanced" (voir Game/team_mode.py).
    Retourne {"delta": gain net, "given": valeur de ce qu'elle perd seule, "received": valeur de ce qu'elle gagne}.
    """
    out_ids = {p["player_id"] for p in outgoing}
    positions = {p["position"] for p in incoming} | {p["position"] for p in outgoing}
    delta_players = 0.0
    lost_alone = 0.0
    for pos in positions:
        repl = replacement.get(pos, DEFAULT_REPLACEMENT)
        base = [p["grade"] for p in roster if p["position"] == pos]
        kept = [p["grade"] for p in roster if p["position"] == pos and p["player_id"] not in out_ids]
        after = kept + [p["grade"] for p in incoming if p["position"] == pos]
        s_before, s_kept, s_after = (position_score(g, pos, repl) for g in (base, kept, after))
        imp = POSITION_IMPORTANCE.get(pos, 1.0) * UNITS_PER_POINT
        inc = [p for p in incoming if p["position"] == pos]
        out = [p for p in outgoing if p["position"] == pos]
        # le mode de l'équipe (win now / reconstruction) change la valeur des joueurs selon leur âge
        h_in = np.mean([horizon(p["age"], p["years"]) * team_mode.age_multiplier(mode, p["age"]) for p in inc]) if inc else 0.0
        h_out = np.mean([horizon(p["age"], p["years"]) * team_mode.age_multiplier(mode, p["age"]) for p in out]) if out else 0.0
        change = s_after - s_before
        h = (h_in or h_out) if change >= 0 else (h_out or h_in)
        # un partant qui refuse de prolonger va quitter l'équipe de toute façon : elle perd moins à le céder
        leave_factor = float(np.mean([REFUSAL_LOSS_FACTOR if p.get("refuses") else 1.0 for p in out])) if out else 1.0
        if change < 0:
            change *= leave_factor
        delta_players += change * imp * h
        lost_alone += (s_before - s_kept) * imp * (h_out or h_in) * leave_factor
    pm = team_mode.pick_multiplier(mode)
    pick_in, pick_out = pick_in * pm, pick_out * pm
    surplus_in = sum(surplus_units(p["ask"], p["salary"], p["years"], p.get("guarantee", 0.0), p.get("risk", 0.0), p.get("age", 27)) for p in incoming)
    surplus_out = sum(surplus_units(p["ask"], p["salary"], p["years"], p.get("guarantee", 0.0), p.get("risk", 0.0), p.get("age", 27)) for p in outgoing)
    delta = delta_players + surplus_in - surplus_out + pick_in - pick_out
    given = max(0.0, lost_alone + surplus_out + pick_out)
    return {"delta": float(delta), "given": float(given), "received": float(delta + given)}


def required_gain(given, trading_skill=50.0, counterpart_skill=50.0):
    """Gain minimal qu'exige une équipe : AI_MIN_GAIN + AI_MARGIN de ce qu'elle cède, x0,5 à x1,5 selon le talent de son GM en échanges."""
    from Teams.gm_model import trade_scale
    scale = trade_scale(trading_skill) / trade_scale(counterpart_skill)      # votre propre talent d'échanges réduit ses exigences
    return scale * (AI_MIN_GAIN + AI_MARGIN * given)


def ai_accepts(result, trading_skill=50.0, counterpart_skill=50.0):
    """L'IA accepte si elle gagne au moins le gain exigé (voir required_gain) : un bon GM négocie mieux."""
    return result["delta"] >= required_gain(result["given"], trading_skill, counterpart_skill)


def replacement_levels(free_agent_grades):
    """Niveau de remplacement par poste : moyenne des 3 meilleurs agents libres selon l'évaluation de l'équipe."""
    out = {}
    for pos, grades in free_agent_grades.items():
        top = sorted(grades, reverse=True)[:3]
        out[pos] = float(np.mean(top)) if top else DEFAULT_REPLACEMENT
    return out


def payable_limit(value_of_asset, pick_multiplier=1.0, trading_skill=50.0):
    """
    Valeur brute maximale de picks qu'une équipe IA peut céder pour un actif qui lui apporte `value_of_asset` (variation
    de valeur sans picks) tout en acceptant l'échange : delta = V - x*pm >= AI_MIN_GAIN + AI_MARGIN * x*pm.
    """
    from Teams.gm_model import trade_scale
    scale = trade_scale(trading_skill)
    x = (value_of_asset - scale * AI_MIN_GAIN) / (1 + scale * AI_MARGIN)
    return max(0.0, x / max(pick_multiplier, 1e-9))


# --- Joueurs rendus disponibles par les équipes IA (trading block de la ligue)
BLOCK_REASONS = {
    "refuses": "Refuses to re-sign",
    "surplus": "Over at position",
    "rebuild": "Rebuilding: sells his veterans",
    "cap": "Payroll too heavy",
    "injured": "Long-term Injured",
    "win_now_young": "Win now: trades a young backup",
}
CAP_PRESSURE = 0.97                 # masse salariale / plafond à partir duquel une équipe veut se délester
OVERPAID_RATIO = 1.25
LONG_INJURY_WEEKS = 6


def block_reasons(player, rank_at_position, mode, payroll_ratio, min_salary):
    """
    Raisons pour lesquelles une équipe IA met ce joueur sur le marché (liste de clés de BLOCK_REASONS, vide = pas disponible).
    player : dict (position, age, years, salary, ask, refuses, injured_weeks, locked) ; rank_at_position : 0 = meilleur de
    l'équipe à son poste ; mode : win_now / rebuild / balanced ; payroll_ratio : masse salariale / plafond.
    """
    if player.get("locked"):
        return []
    starters = STARTERS.get(player["position"], 1)
    starter = rank_at_position < starters
    reasons = []
    if player.get("refuses"):
        reasons.append("refuses")
    if not starter and rank_at_position <= starters and player["ask"] >= 2.5 * min_salary:
        reasons.append("surplus")                       # le premier remplaçant, assez bon pour avoir une vraie valeur de marché
    if mode == "rebuild" and player["age"] >= 29 and player["ask"] >= 2.0 * min_salary:
        reasons.append("rebuild")
    if payroll_ratio >= CAP_PRESSURE and player["salary"] >= OVERPAID_RATIO * player["ask"] and player["salary"] >= 3 * min_salary:
        reasons.append("cap")
    if player.get("injured_weeks", 0) >= LONG_INJURY_WEEKS:
        reasons.append("injured")
    if mode == "win_now" and player["age"] <= 24 and not starter and player["ask"] >= 2.0 * min_salary:
        reasons.append("win_now_young")
    return reasons
