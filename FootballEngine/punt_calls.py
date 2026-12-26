"""
Appels d'un punt, des deux côtés, choisis avant le snap (vous ou le coach IA).

  Équipe qui dégage : balanced ; max_protect (la ligne tient plus longtemps : presque aucun punt bloqué, mais la couverture part tard) ;
                      max_cover (tout le monde descend tôt : peu de yards de retour, mais le punter est plus exposé).
  Équipe qui reçoit : balanced ; block (huit hommes vers le punter : punt bloqué ou précipité, mais personne pour ouvrir la route au retourneur) ;
                      max_return (deux hommes sur chaque gunner, un mur devant le retourneur : plus de yards, aucune pression).

L'effet sur le retour se joue dans l'espace en 2D (returns2d) ; le moteur abstrait prend les écarts mesurés là (ABSTRACT_ROLL).
"""
PUNT = ("balanced", "max_protect", "max_cover")
RETURN = ("balanced", "block", "max_return")
LABELS = {"balanced": "Balanced", "max_protect": "Max protect", "max_cover": "Max cover", "block": "Punt block", "max_return": "Max return"}
TEXT = {"punt": {"balanced": "Protect, then cover", "max_protect": "Almost no risk of a block, but your men go down late", "max_cover": "Your men go down early: short return, more risk of a block"},
        "return": {"balanced": "A little pressure, a few blockers", "block": "Eight men after the punter: a block or a rushed kick, but no help for your returner",
                   "max_return": "Two men on each gunner and a wall in front of your returner, no pressure"}}

BLOCK_BASE = 0.0034                                            # punt bloqué par la charge, deux appels équilibrés et deux équipes moyennes (s'y ajoutent les mauvais snaps)
BLOCK_RUSH = {"balanced": 1.0, "block": 5.0, "max_return": 0.15}
BLOCK_PROTECT = {"balanced": 1.0, "max_protect": 0.3, "max_cover": 1.9}
GROSS = {"balanced": 0.0, "block": -1.5, "max_return": 1.0}      # frappe précipitée, ou punter tranquille
RELEASE = {"balanced": 0.8, "max_protect": 1.35, "max_cover": 0.4}      # 2D : secondes avant que la ligne parte couvrir
UNITS = {"balanced": (6, 2), "block": (8, 2), "max_return": (4, 4)}      # 2D : joueurs sur la ligne, joueurs sur les gunners (le reste devant le retourneur)
CTX = {"balanced": 0.0, "block": 0.0, "max_return": 11.0}         # 2D : points donnés aux bloqueurs qui n'ont que ça à faire
DOWNING = {"balanced": 0.0, "max_protect": -0.12, "max_cover": 0.10}      # ballon laissé par le retourneur : chance en plus de l'arrêter avant l'en-but
ABSTRACT_ROLL = {"balanced": 0.0, "max_protect": 0.8, "max_cover": -1.2, "block": -2.0, "max_return": 3.0}      # moteur abstrait : yards de retour en plus ou en moins


FG_BLOCK_AT_30, FG_BLOCK_YARD = 0.010, 0.0006                  # field goal ou extra point bloqué par la charge : à 30 yards, puis par yard de plus (la balle part plus bas)


def block_chance(punt: str, ret: str, factor: float = 1.0) -> float:
    """`factor` : charge contre protection (special_teams.block_factor), 1 pour deux équipes moyennes."""
    return max(0.0, min(0.15, BLOCK_BASE * BLOCK_RUSH[ret] * BLOCK_PROTECT[punt] * factor))


def kick_block_chance(distance: float, factor: float = 1.0) -> float:
    """Chance qu'un field goal (ou un extra point) de `distance` yards soit bloqué."""
    return max(0.0, min(0.15, (FG_BLOCK_AT_30 + FG_BLOCK_YARD * (min(distance, 65.0) - 30.0)) * factor))


def advise_punt(yard: float) -> str:
    """Conseil du staff ; `yard` : position de l'équipe qui dégage (0 = sa propre ligne)."""
    return "max_protect" if yard <= 12 else "max_cover" if yard >= 48 else "balanced"


def advise_return(yard: float, diff: int, quarter: int, clock: int) -> str:
    """`diff` : score de l'équipe qui reçoit moins celui de l'autre."""
    if quarter >= 4 and -16 <= diff < 0 and clock <= 300 or yard <= 8:
        return "block"
    return "max_return" if yard <= 32 else "balanced"


def ai_punt(yard: float, rng) -> str:
    """Le coach suit le plus souvent le conseil ; sinon il équilibre."""
    best = advise_punt(yard)
    return best if rng.random() < 0.6 else "balanced"


def ai_return(yard: float, diff: int, quarter: int, clock: int, aggressiveness: float, rng) -> str:
    best = advise_return(yard, diff, quarter, clock)
    if best == "block":
        return best if rng.random() < 0.5 else "balanced"
    if rng.random() < 0.04 + 0.0012 * aggressiveness:                # de temps en temps, une surprise
        return "block"
    return best if rng.random() < 0.45 else "balanced"
