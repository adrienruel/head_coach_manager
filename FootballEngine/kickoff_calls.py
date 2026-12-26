"""
Coup d'envoi : le choix du coach qui botte (vous ou l'IA).

  full      (full power) : le plus loin possible. Le plus souvent un touchback (ballon au 35), presque jamais un long retour.
  placement (placement kick) : le ballon tombe court de l'en-but, dans la zone de retour. Presque toujours retourné : l'adversaire part en général plus près de son en-but,
              mais un bon retourneur peut s'échapper.

L'IA mélange les deux de façon à garder le taux de touchbacks voulu (`base`, qui dépend du kicker et des équipes spéciales) : la moyenne de la ligue ne bouge pas.
"""
CALLS = ("full", "placement")
LABELS = {"full": "Full power", "placement": "Placement kick"}
TEXT = {"full": "As deep as he can: most often a touchback at the 35, hardly any long return",
        "placement": "Short of the goal line: they have to return it. Usually worse field position for them, but a good returner can break one"}
FULL_BONUS, FULL_MIN, FULL_MAX = 0.45, 0.45, 0.88             # full power : chance de touchback au-dessus du taux de base
PLACEMENT = 0.03                                               # placement kick trop long : touchback quand même
LAND = {"full": -4.0, "placement": 0.6}                        # moteur 2D : point de réception d'un ballon retourné (yards ; négatif : plus près de l'en-but)
ABSTRACT_START = {"full": -1.5, "placement": 0.2}              # moteur abstrait : départ de l'adversaire sur un retour


def touchback_chance(call: str, base: float) -> float:
    return PLACEMENT if call == "placement" else max(FULL_MIN, min(FULL_MAX, base + FULL_BONUS))


def ai_call(base: float, rng) -> str:
    """Part de full power qui redonne exactement `base` touchbacks en moyenne."""
    share = (base - PLACEMENT) / (touchback_chance("full", base) - PLACEMENT)
    return "full" if rng.random() < share else "placement"


def advise(diff: int, quarter: int, clock: int) -> str:
    """Conseil du staff ; `diff` : score de l'équipe qui botte moins celui de l'autre. Devant en fin de match (ou juste avant la mi-temps), on évite le long retour."""
    if quarter >= 4 and 0 < diff <= 16 and clock <= 420 or quarter == 2 and clock <= 40:
        return "full"
    return "placement"
