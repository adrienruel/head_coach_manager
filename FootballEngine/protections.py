"""
Protections de passe : qui bloque qui.

Les cinq types d'assignations.py (dropback, quick_game, play_action, moving_pocket, screen) disent ce que fait le quarterback. Une protection dit
ce que font les linemen : quel rusher chacun prend, et lequel est laissé aux backs et aux tight ends, ou à personne.

    slide       toute la ligne glisse du même côté, le back garde le côté opposé
    half_slide  trois linemen glissent, les deux autres prennent un homme
    man         chaque lineman prend un lineman défensif, le back ou le TE le linebacker qui blitze
    max         comme man, mais le back et le TE restent tous deux bloquer (peu de receveurs)
    boot        bootleg : la ligne glisse à l'opposé du QB, un guard tire fermer le côté du bootleg
    naked       bootleg sans protection : la ligne glisse à l'opposé, le défenseur du côté du bootleg n'est bloqué par personne,
                seule la fausse course le retient

Une protection personnalisée (« custom:ligne:back:te ») compose la sienne : la ligne (glisse à gauche ou à droite, demi-glisse, ou homme sur homme),
et ce que fait le back et le tight end : rester bloquer, sortir en route, bloquer puis sortir, ou laisser faire le moteur.

Les linemen restent à moins d'un yard au-delà de la ligne : ils ne montent pas au deuxième rideau (faute d'« ineligible downfield »).
`assign` ne touche pas au moteur : il rend des paires (bloqueur, rusher) et les rushers laissés libres.
"""
import itertools
from dataclasses import dataclass, field
from typing import Dict, List, Tuple

# id -> (nom, idée centrale, demande un rollout, demande une fausse remise)
SCHEMES: Dict[str, Tuple[str, str, bool, bool]] = {
    "slide": ("Slide", "The whole line slides one way, the back takes the other side.", False, False),
    "half_slide": ("Half slide", "Three linemen slide, the other two take a man.", False, False),
    "man": ("Man (big on big)", "Each lineman takes a defensive lineman, the back or tight end takes the blitzing linebacker.", False, False),
    "max": ("Max protect", "Man protection with the back and the tight end both staying in: fewer receivers.", False, False),
    "boot": ("Boot (guard pulls)", "The line slides away from the quarterback, a guard pulls to close the bootleg side.", True, False),
    "naked": ("Naked boot", "The line slides away, nobody blocks the defender on the bootleg side: the play fake has to hold him.", True, True),
}


# protection personnalisée : ligne -> (schéma de base, côté du glissement : +1 gauche = y croissants, -1 droite, 0 sans côté)
LINES: Dict[str, Tuple[str, str, int]] = {
    "slide_left": ("slide", "Slide left", 1), "slide_right": ("slide", "Slide right", -1),
    "half_left": ("half_slide", "Half slide left", 1), "half_right": ("half_slide", "Half slide right", -1),
    "man": ("man", "Man (big on big)", 0),
}
STAYS = {"auto": "Automatic", "stay": "Stays in to block", "release": "Releases into his route",
         "chip": "Blocks first, then releases into his route"}
CUSTOM = "custom"


@dataclass(frozen=True)
class Spec:
    base: str          # schéma d'assign (SCHEMES) : celui que les linemen ont appris
    side: int          # côté du glissement imposé (0 : celui du plus grand nombre de rushers)
    back: str          # auto | stay | release | chip (bloque puis sort : ce qui bat un green dog)
    te: str
    custom: bool


def custom(line: str, back: str = "auto", te: str = "auto") -> str:
    if line not in LINES or back not in STAYS or te not in STAYS:
        raise ValueError(f"Unknown custom protection: {line}/{back}/{te}")
    return f"{CUSTOM}:{line}:{back}:{te}"


def parse(protection: str) -> "Spec | None":
    """Lit une protection du concept : schéma classique, personnalisée ou rien (automatique)."""
    if not protection or protection == "auto":
        return None
    if protection in SCHEMES:
        return Spec(protection, 0, "auto", "auto", False)
    parts = protection.split(":")
    if len(parts) == 4 and parts[0] == CUSTOM:
        custom(*parts[1:])                                                 # valide
        base, _label, side = LINES[parts[1]]
        return Spec(base, side, parts[2], parts[3], True)
    raise ValueError(f"Unknown protection: {protection}")


# Une protection choisie (à l'appel ou dans un concept du joueur) s'apprend comme un jeu, à part du concept : la ligne, et le back ou le tight end qui
# restent bloquer, jouent avec la maîtrise de la protection ; le quarterback et les receveurs avec celle du concept.
KEY = "prot:"
BLOCKERS = ("OL", "RB", "FB", "TE")


def key(protection: str) -> "str | None":
    """Clé de maîtrise de la protection (None : automatique, la ligne connaît alors la protection à travers le concept)."""
    spec = parse(protection)
    return KEY + spec.base if spec else None


def name_of(k: str) -> str:
    return SCHEMES[k[len(KEY):]][0] + " protection"


@dataclass
class Plan:
    targets: List[Tuple[object, object]] = field(default_factory=list)      # (bloqueur, rusher)
    free: List[object] = field(default_factory=list)                         # rushers que les linemen ne prennent pas
    edge: object = None                                                      # boot / naked : le défenseur du côté du bootleg


def _match(blockers: List, rushers: List) -> List[Tuple[object, object]]:
    """Chaque bloqueur prend un rusher, au plus près (somme des écarts minimale) ; s'il y a moins de rushers que de bloqueurs, certains n'ont personne."""
    if not blockers or not rushers:
        return []
    if len(blockers) <= len(rushers):
        best = min(itertools.permutations(rushers, len(blockers)), key=lambda c: sum(abs(b.y - d.y) for b, d in zip(blockers, c)))
        return list(zip(blockers, best))
    best = min(itertools.permutations(blockers, len(rushers)), key=lambda c: sum(abs(b.y - d.y) for b, d in zip(c, rushers)))
    return list(zip(best, rushers))


def _slide_side(rushers: List, ball_y: float, boot_side: int) -> int:
    """Le côté vers lequel la ligne glisse : celui qui a le plus de rushers (à égalité, le côté du bootleg ou la gauche)."""
    left = sum(1 for d in rushers if d.y >= ball_y)
    right = len(rushers) - left
    return 1 if left > right else -1 if right > left else (boot_side or 1)


def assign(scheme: str, ol: List, rushers: List, ball_y: float, boot_side: int = 1, side: int = 0) -> Plan:
    """Les paires (lineman, rusher) de la protection et les rushers laissés libres. `boot_side` : +1 le QB sort vers les y positifs ;
    `side` : côté du glissement imposé par le joueur (protection personnalisée)."""
    plan = Plan()
    if scheme in ("man", "max"):
        chosen = sorted(rushers, key=lambda d: (d.group != "DL", abs(d.y - ball_y)))[:len(ol)]       # la ligne défensive d'abord
        plan.targets = _match(sorted(ol, key=lambda o: o.y), sorted(chosen, key=lambda d: d.y))
    elif scheme in ("slide", "half_slide"):
        s = side or _slide_side(rushers, ball_y, boot_side)
        blockers = sorted(ol, key=lambda o: -s * o.y)                       # côté du slide d'abord
        ordered = sorted(rushers, key=lambda d: -s * d.y)
        if scheme == "slide":
            plan.targets = list(zip(blockers, ordered))
        else:
            sliding = list(zip(blockers[:3], ordered[:3]))
            used = {id(d) for _o, d in sliding}
            rest = [d for d in ordered if id(d) not in used]
            plan.targets = sliding + _match(blockers[3:], rest)
    elif scheme in ("boot", "naked"):
        b = boot_side or 1
        edge = max(rushers, key=lambda d: b * d.y) if rushers else None
        plan.edge = edge
        blockers = sorted(ol, key=lambda o: b * o.y)                        # côté opposé au bootleg d'abord
        if scheme == "boot" and edge is not None and len(blockers) >= 2:
            sealer = blockers[-2]                                           # le guard du côté du bootleg tire et ferme le bord
            plan.targets.append((sealer, edge))
            blockers = [o for o in blockers if o is not sealer]
        inside = sorted((d for d in rushers if d is not edge), key=lambda d: b * d.y)
        plan.targets += list(zip(blockers, inside))
    else:
        raise ValueError(f"Unknown protection: {scheme}")
    taken = {id(d) for _o, d in plan.targets}
    plan.free = [d for d in rushers if id(d) not in taken]
    return plan
