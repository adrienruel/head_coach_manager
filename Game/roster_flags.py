"""
Réserve des blessés (IR) et équipe d'entraînement (practice squad) : statuts qui sortent un joueur des 53 de l'effectif actif.

  * IR : un joueur absent au moins IR_MIN_WEEKS semaines peut y être placé ; il ne joue pas et ne compte plus dans les 53.
    Quand il est guéri, il quitte l'IR et redevient un joueur actif (il compte à nouveau dans les 53).
  * Équipe d'entraînement : PS_SLOTS places pour des joueurs de PS_MAX_EXP saisons d'expérience ou moins ; ils ne jouent pas
    et ne comptent pas dans les 53. Leur salaire compte dans le plafond.
Logique pure : les fichiers sont gérés par Game/core.py et Game/views.py.
"""
IR_MIN_WEEKS = 4
PS_SLOTS = 16
PS_MAX_EXP = 2
FLAGS = ("IR", "PS")


def validate(flag, injured_weeks, experience, current_flag, ps_count):
    """Peut-on placer ce joueur dans `flag` ('IR' ou 'PS') ? Retourne (ok, raison)."""
    if flag not in FLAGS:
        return False, "Statut inconnu."
    if current_flag == flag:
        return False, "Le joueur a déjà ce statut."
    if flag == "IR" and injured_weeks < IR_MIN_WEEKS:
        return False, f"Il faut une blessure d'au moins {IR_MIN_WEEKS} semaines pour aller sur la liste des blessés."
    if flag == "PS":
        if experience > PS_MAX_EXP:
            return False, f"L'équipe d'entraînement est réservée aux joueurs de {PS_MAX_EXP} saisons d'expérience ou moins."
        if ps_count >= PS_SLOTS and current_flag != "PS":
            return False, f"L'équipe d'entraînement est pleine ({PS_SLOTS} places)."
    return True, ""


def healed_on_ir(flags, injured_weeks):
    """Joueurs de l'IR guéris (0 semaine restante) : ils redeviennent actifs. flags : {player_id: flag}."""
    return [p for p, f in flags.items() if f == "IR" and injured_weeks.get(p, 0) <= 0]


def active_count(player_ids, flags):
    """Nombre de joueurs qui comptent dans les 53 (ni IR ni équipe d'entraînement)."""
    return sum(1 for p in player_ids if flags.get(p) not in FLAGS)


AI_IR_MAX = 4
AI_PS_MAX = 6


def ai_ir_candidates(rows, flags):
    """
    Joueurs d'équipes IA à placer sur la liste des blessés : absents au moins IR_MIN_WEEKS semaines, les mieux notés d'abord,
    AI_IR_MAX par équipe. rows : liste de dicts (player_id, team, injured_weeks, grade).
    """
    per_team, out = {}, []
    for r in sorted(rows, key=lambda r: -float(r["grade"])):
        if r["injured_weeks"] < IR_MIN_WEEKS or flags.get(r["player_id"]) in FLAGS:
            continue
        if per_team.get(r["team"], 0) >= AI_IR_MAX:
            continue
        per_team[r["team"]] = per_team.get(r["team"], 0) + 1
        out.append(r["player_id"])
    return out


def ai_practice_squad(cut_rows):
    """Parmi les joueurs coupés par une équipe IA, ceux qu'elle garde à l'équipe d'entraînement (jeunes, les mieux notés)."""
    eligible = [r for r in cut_rows if r["exp"] <= PS_MAX_EXP]
    return [r["player_id"] for r in sorted(eligible, key=lambda r: -float(r["grade"]))[:AI_PS_MAX]]
