"""
Règles de bloc, lineman par lineman. Une règle ne nomme pas un défenseur : elle dit comment lire le front, et le front décide de ce qu'elle donne (couvert ou non couvert,
pin ou pull). Les courses du livre (run_schemes) et celles dessinées par le joueur (custom_run) passent par la même fonction ; l'éditeur s'en sert pour montrer qui fait quoi
contre chaque front, donc ce qu'il montre est ce que le moteur joue.

Repère : `side` mesure en yards depuis le ballon vers le côté du jeu (> 0 : côté du jeu). Un lineman est « couvert » quand un joueur de ligne adverse est aligné sur lui.
"""
from dataclasses import dataclass
from typing import Dict, List, Optional

COVER = 1.15              # écart (yards) sous lequel un joueur de ligne adverse est « sur » un lineman
GAP = (0.35, 3.4)         # un défenseur à cette distance vers l'intérieur : le lineman a l'angle pour le bloquer vers le bas (down, pin)
NOSE = 0.2                # au-delà, le nose est du côté du jeu : c'est au guard de l'épingler ; en deçà, il est au centre
PLAYSIDE = 0.3            # à cet écart près (yards), un lineman non couvert aide du côté du jeu ; sinon il aide sur l'homme le plus près de lui
HELP = 2.9                # il aide sur un homme aligné à moins de cette distance
BACKER = 6.0              # il monte sur un linebacker aligné à moins de cette distance de côté

RULES: Dict[str, str] = {
    "auto": "Follow the blocking scheme", "zone": "Zone: covered / uncovered", "base": "Base block", "down": "Down block", "out": "Fan block (block out)", "reach": "Reach block",
    "combo_in": "Double with the man inside him, then climb", "combo_out": "Double with the man outside him, then climb", "climb": "Climb to a linebacker",
    "pin_pull": "Pin or pull, the front decides", "pull": "Pull and lead through the hole", "kick_end": "Kick out the end man", "kick_dt": "Pull and trap the tackle",
    "kick_force": "Pull and kick out the force player", "kick_back": "Cross and kick out the backside end", "hinge": "Hinge step (close the back side)"}
# ce que chaque règle demande et pourquoi : montré dans l'éditeur
WHY: Dict[str, str] = {
    "auto": "He does what the blocking scheme asks of his spot.",
    "zone": "Covered (a lineman on him): he blocks that man. Uncovered: he helps his neighbor toward the play, then climbs to a linebacker.",
    "base": "He blocks the lineman on him, straight ahead. Nobody on him: he climbs to a linebacker.",
    "down": "He blocks the first man toward the center. The angle does the work: the defender is already on the wrong side. Nobody inside: he blocks the man on him, or climbs to a linebacker.",
    "out": "The mirror of a down block: he blocks the first man toward the sideline and turns him out. It widens the hole inside him. Nobody outside: he blocks the man on him, or climbs to a linebacker.",
    "reach": "He runs sideways to hook the outside shoulder of the next man toward the play. Hard block, but it opens the edge.",
    "combo_in": "Two on one with his inside neighbor to move a big man, then one of them leaves for the linebacker who shows.",
    "combo_out": "Two on one with his outside neighbor to move a big man, then one of them leaves for the linebacker who shows.",
    "climb": "He goes straight to a linebacker. Fast, but the lineman in front of him is somebody else's job.",
    "pin_pull": "A defender in his inside gap: he pins him down. A center with a man on him keeps that man. Nobody to pin: he pulls around and leads outside. A backside guard pulls when the center is held and nobody lines up on him. The answer changes with every front.",
    "pull": "He runs behind the line and goes through the hole onto a linebacker.",
    "kick_end": "He drives the first man outside the down blocks toward the sideline: the end, or the force player when the tight end already has the end. The hole opens between the two.",
    "kick_dt": "The tackle is let through on purpose, then hit from the side. It punishes a tackle who shoots upfield.",
    "kick_force": "He gets outside the line and kicks out the first defender who comes to turn the run back in.",
    "kick_back": "He crosses behind the line against the flow and kicks out the end on the far side. The line slides one way, the ball can cut back the other.",
    "hinge": "His neighbor pulls away: he steps inside to shut that gap, then swings back between the end and the ball."}
LEAVES = ("down", "climb", "pull", "kick_end", "kick_dt", "kick_force", "kick_back", "combo_in")          # il laisse l'homme qui est sur lui ou dehors
PULLS = ("pull", "kick_end", "kick_dt", "kick_force", "kick_back")          # il quitte sa place à coup sûr (« pin_pull » : cela dépend du front)


@dataclass
class Block:
    """Ce qu'une règle a donné contre ce front : la façon de bloquer (`how`) et l'homme visé, s'il y en a un."""
    how: str                       # base, down, out, reach, combo, climb, lead, kick, sweep_kick, sweep_wall, hinge
    man: Optional[object] = None
    covered: bool = False          # un joueur de ligne adverse était aligné sur lui


def resolve(rules: Dict[str, str], men: List, defense: List, s: float, ball_y: float, los: float, hole_y: float, skip=(), busy=()) -> Dict[str, Block]:
    """
    Qui bloque qui. `rules` : étiquette -> règle ; `men` et `defense` : objets avec label, group, x, y (corps du moteur ou places d'un alignement) ; `skip` : défenseurs qu'on
    laisse libres exprès (l'homme lu) ; `busy` : joueurs qui ont déjà une autre mission (ils n'aident personne). Les joueurs sans règle (« auto ») ne sont pas dans la réponse : le schéma s'en occupe avec les défenseurs qui restent.
    """
    side = lambda b: s * (b.y - ball_y)                                    # noqa: E731
    out: Dict[str, Block] = {}
    line = sorted((m for m in men if m.group in ("OL", "TE")), key=side)
    todo = {m.label: m for m in men if rules.get(m.label, "auto") != "auto"}
    if not todo:
        return out
    free = [d for d in defense if not any(d is k for k in skip)]
    front = sorted((d for d in free if d.x < los + 2.2 and abs(d.y - ball_y) < 10.5), key=side)
    second = [d for d in free if d.x >= los + 2.2 and d.x < los + 9.0 and d.group in ("LB", "S") and abs(d.y - ball_y) < 9.0]
    taken: Dict[int, List[str]] = {}
    wide = abs(hole_y - ball_y) > 6.0

    def on(o):
        near = min((d for d in front if d.group in ("DL", "LB")), key=lambda d: abs(d.y - o.y), default=None)
        return near if near is not None and abs(near.y - o.y) <= COVER else None

    def give(o, how, man=None):
        out[o.label] = Block(how, man, on(o) is not None)
        if man is not None:
            taken.setdefault(id(man), []).append(o.label)

    def open_(pool, ok=lambda d: True):
        return [d for d in pool if id(d) not in taken and ok(d)]

    def inside_of(o, d):                                                   # l'homme est dans le trou intérieur : vers le centre pour un lineman
        inn = 1.0 if side(o) > 0.5 else -1.0 if side(o) < -0.5 else 1.0
        return GAP[0] <= inn * (side(o) - side(d)) <= GAP[1]

    def outside_of(o, d):                                                  # ... et le trou extérieur : vers la touche (un centre : vers le côté du jeu)
        out_ = 1.0 if side(o) > -0.5 else -1.0
        far = min((out_ * (side(m) - side(o)) - GAP[0] for m in line if out_ * (side(m) - side(o)) > 0.5 and rules.get(m.label, "auto") not in LEAVES), default=GAP[1])          # au-delà, c'est l'homme de son voisin, sauf si celui-ci part ailleurs
        return GAP[0] <= out_ * (side(d) - side(o)) <= min(far, GAP[1])

    def climb(o):
        men_ = open_(second, lambda d: abs(d.y - o.y) <= BACKER) or [d for d in second if abs(d.y - o.y) <= BACKER]
        give(o, "climb", min(men_, key=lambda d: abs(d.y - o.y) + 0.35 * abs(d.y - hole_y), default=None))

    def who(rule):
        return sorted((m for lab, m in todo.items() if rules[lab] == rule and lab not in out), key=lambda m: -side(m))

    # 1. les kick-outs : leur homme est laissé libre par les autres
    tackle = min((d for d in front if d.group == "DL" and 0.6 <= side(d) <= 2.5), key=lambda d: abs(side(d) - 1.2), default=None)
    back = min((d for d in front if -9.0 < side(d) < -2.5), key=side, default=None)
    for rule, man in (("kick_dt", tackle), ("kick_back", back)):
        for o in who(rule):
            give(o, "kick" if man is not None and id(man) not in taken else "lead", man if man is not None and id(man) not in taken else None)
    for o in who("down"):                                                  # le mur d'abord : le kick-out prend le premier homme que les down blocks n'ont pas
        man = min(open_(front, lambda d: inside_of(o, d)), key=lambda d: abs(d.y - o.y), default=None)
        if man is not None:
            give(o, "down", man)
    for o in sorted(who("out"), key=lambda m: -abs(side(m))):              # fan : du plus large au plus près du centre, chacun l'homme de son trou extérieur
        man = min(open_(front, lambda d: outside_of(o, d)), key=lambda d: abs(d.y - o.y), default=None)
        if man is not None:
            give(o, "out", man)
    wall = max((side(b.man) for b in out.values() if b.how == "down" and b.man is not None), default=0.0)
    for o in who("kick_end"):
        ends = open_(front, lambda d: max(2.5, wall) < side(d) < 9.0)
        alone = [d for d in ends if not any(m.label not in rules and abs(m.y - d.y) < 1.6 for m in line)]          # personne d'autre ne le bloquera : le plus près du trou d'abord
        man = min(alone, key=side) if alone else max(ends, key=side, default=None)
        if man is None:                                                    # toute la ligne adverse est prise : il sort l'homme qui vient fermer le trou
            man = min(open_(second, lambda d: wall - 0.5 < side(d) < wall + 6.0), key=lambda d: d.x - los + abs(side(d) - wall - 1.5), default=None)
        give(o, "kick" if man is not None else "lead", man)
    for k, o in enumerate(who("kick_force")):
        give(o, "sweep_kick" if k == 0 else "sweep_wall")
    for o in who("pull"):
        give(o, "sweep_wall" if wide and any(b.how == "sweep_kick" for b in out.values()) else "lead")
    # 2. pin and pull : de l'extérieur vers l'intérieur, chaque défenseur du côté du jeu est pour l'homme qui a l'angle ; un centre couvert garde son homme ; ceux qui n'ont personne tirent
    group = who("pin_pull")
    if group:
        near_side = [o for o in group if side(o) >= -0.5]                  # le guard opposé n'épingle personne : il tire si le centre est pris, sinon il suit le schéma
        for d in sorted((d for d in open_(front) if side(d) > NOSE), key=side, reverse=True):
            pin = min((o for o in near_side if o.label not in out and GAP[0] <= side(o) - side(d) <= GAP[1]), key=lambda o: side(o) - side(d), default=None)
            if pin is not None:
                give(pin, "down", d)
        for d in open_(front, lambda d: side(d) > NOSE):                   # personne n'a l'angle (l'ailier est le plus large) : le plus proche l'accroche
            near = min((o for o in near_side if o.label not in out and abs(side(o) - side(d)) <= 2.4), key=lambda o: abs(side(o) - side(d)), default=None)
            if near is not None:
                give(near, "reach", d)
        for o in near_side:                                                # nose sur le centre ou décalé à l'opposé : le centre est couvert, il le bloque lui-même
            if o.label not in out and abs(side(o)) < 0.5 and on(o) is not None and id(on(o)) not in taken:
                give(o, "down", on(o))
        lone = [d for d in open_(front) if side(d) <= NOSE]
        keep = [o for o in line if o.label not in out and side(o) < 0.5 and o.label not in {g.label for g in near_side}]
        gone = 0
        for o in [g for g in group if g.label not in out]:
            if side(o) < -0.5:                                             # guard opposé : non couvert, avec un tackle qui suffit derrière lui
                if gone < 2 and on(o) is None and len(lone) < len(keep):
                    give(o, ("sweep_kick", "sweep_wall")[gone])
                    gone += 1
                continue
            if abs(side(o)) < 0.5 and len(lone) > len(keep):               # le centre reste s'il manque un bloqueur derrière lui
                give(o, "base", max(lone, key=side))
                continue
            if gone < 2:
                give(o, ("sweep_kick", "sweep_wall")[gone])
                gone += 1
            else:
                climb(o)
    # 3. un homme chacun
    for o in who("hinge"):
        far = [d for d in open_(front) if (d.y - o.y) * (1.0 if o.y > ball_y else -1.0) > -1.0 and abs(d.y - o.y) < 5.0]
        give(o, "hinge", max(far, key=lambda d: abs(d.y - ball_y), default=None))
    for o in who("down"):                                                  # personne à l'intérieur : couvert, il ne laisse pas son homme (seul, ou à deux avec le voisin qui descend dessus) ; sinon il monte
        man = on(o)
        mate = next((b for b in out.values() if b.man is man and b.how == "down"), None) if man is not None else None
        if man is not None and id(man) not in taken:
            give(o, "base", man)
        elif mate is not None and len(taken[id(man)]) < 2:
            mate.how = "combo"
            give(o, "combo", man)
        else:
            climb(o)
    for o in who("out"):                                                   # personne dehors : son homme s'il est couvert, sinon il monte
        man = on(o)
        if man is None or id(man) in taken:
            climb(o)
        else:                                                              # sur lui ou sur son épaule extérieure : il le tourne dehors ; sur son épaule intérieure : bloc droit devant
            give(o, "out" if (side(man) - side(o)) * (1.0 if side(o) > -0.5 else -1.0) > -0.3 else "base", man)
    for o in who("base"):
        man = min(open_(front, lambda d: abs(d.y - o.y) <= 2.2), key=lambda d: abs(d.y - o.y), default=None)
        give(o, "base", man) if man is not None else climb(o)
    for o in who("reach"):
        man = min(open_(front, lambda d: -0.6 <= side(d) - side(o) <= GAP[1]), key=lambda d: abs(side(d) - side(o)), default=None)
        give(o, "reach", man) if man is not None else climb(o)
    zone = who("zone")
    for o in zone:                                                         # couvert : son homme
        man = on(o)
        if man is None or id(man) in taken:
            man = min(open_(front, lambda d: 0.0 <= side(d) - side(o) <= 1.6), key=lambda d: side(d) - side(o), default=None)
        if man is not None:
            give(o, "reach" if wide else "base", man)
    for d in open_(front, lambda d: d.group == "DL"):                      # personne sur lui : le lineman non couvert le plus proche le prend avant d'aller aider
        near = min((o for o in zone if o.label not in out and abs(o.y - d.y) <= 2.4), key=lambda o: abs(o.y - d.y), default=None)
        if near is not None:
            give(near, "reach" if wide else "base", d)
    # 4. ceux qui aident : l'homme de leur voisin, puis le second rideau
    i_of = {m.label: i for i, m in enumerate(line)}

    def partner(o, step):
        i = i_of[o.label] + step
        return line[i] if 0 <= i < len(line) else None

    def assist(o, mates):
        for m in mates:
            if m is None or m.label in busy:
                continue
            mine = out.get(m.label)
            man = mine.man if mine is not None and mine.how in ("base", "down", "out", "reach") else on(m) if mine is None else None
            if mine is None and man is not None and id(man) in taken:
                man = None
            if man is None and mine is None:                               # personne sur l'un ni sur l'autre, mais un homme entre les deux : il est pour eux
                man = min(open_(front, lambda d: d.group == "DL" and min(o.y, m.y) - 0.5 <= d.y <= max(o.y, m.y) + 0.5), key=lambda d: abs(d.y - m.y), default=None)
            if man is not None and man.x < los + 2.2 and abs(man.y - o.y) <= HELP and len(taken.get(id(man), ())) < 2:
                if mine is not None:
                    mine.how = "combo"
                else:                                                      # son voisin suit le schéma : cette prise à deux lui donne son homme
                    give(m, "combo", man)
                give(o, "combo", man)
                return True
        return False
    for o in zone:
        far = lambda m: 9.0 if m is None else min((abs(d.y - o.y) for d in (out[m.label].man if m.label in out else None, on(m)) if d is not None), default=9.0)      # noqa: E731
        if o.label not in out and not assist(o, sorted((partner(o, 1), partner(o, -1)), key=lambda m: far(m) - (PLAYSIDE if m is partner(o, 1) else 0.0))):
            climb(o)
    for rule, step in (("combo_in", -1), ("combo_out", 1)):
        for o in who(rule):
            inward = step if side(o) > 0.5 or abs(side(o)) <= 0.5 else -step          # « dedans » : vers le centre, de chaque côté
            if not assist(o, (partner(o, inward),)):
                man = on(o)
                give(o, "base", man) if man is not None and id(man) not in taken else climb(o)
    for o in who("climb"):
        climb(o)
    return out


HOLE_MAX = 7.2            # au-delà, ce n'est plus un kick-out mais une course large


def opened(plan: Dict[str, Block], s: float, ball_y: float, los: float, hole_y: float) -> float:
    """
    Où s'ouvre le trou quand un homme vient sortir le premier défenseur que les down blocks laissent dehors : entre le dernier homme bloqué vers l'intérieur et lui. Si le
    tight end a déjà pris l'ailier, le mur va jusqu'à lui : le ballon passe dehors. Le front décide, le point choisi à l'éditeur vaut quand il n'y a pas ce couple.
    """
    side = lambda b: s * (b.y - ball_y)                                    # noqa: E731
    wall = max((side(b.man) for b in plan.values() if b.how in ("down", "combo") and b.man is not None), default=None)
    kicks = [side(b.man) for b in plan.values() if b.how == "kick" and side(b.man) > 2.5]
    if wall is None or wall < -0.6 or not kicks and wall < 2.5:
        return hole_y
    out = min((k for k in kicks if k > wall), default=None)
    return ball_y + s * min(HOLE_MAX, wall + (1.4 if out is None else max(1.2, 0.5 * (out - wall))))


# ----------------------------------------------------------------------------- dessin : ce qu'une règle donne, en traits et en mots
SAID = {"base": "blocks the man on him", "down": "blocks down on the man inside him", "out": "turns the man outside him toward the sideline", "reach": "hooks the outside shoulder", "combo": "double team, then one of them climbs to a linebacker",
        "climb": "climbs to a linebacker", "lead": "pulls through the hole onto a linebacker", "sweep_kick": "pulls outside and kicks out the first man who shows",
        "sweep_wall": "pulls and turns up inside the kick-out onto a linebacker", "hinge": "steps inside, then swings back to close the back side"}


def nominal_front(ball_y: float, los: float, off_slots, personnel: str = "4-3", front: str = "over") -> List:
    """Une défense alignée devant ce jeu (mêmes places que dans le moteur), pour montrer ce que donnent les règles."""
    from types import SimpleNamespace as N
    from FootballEngine import geometry as G
    from FootballEngine.playbook import DEF_PERSONNEL
    p = DEF_PERSONNEL[personnel]
    men = lambda n: [N(id=f"{id(p)}{i}", name="") for i in range(n)]       # noqa: E731
    dfn = N(dl=men(p.dl), lb=men(p.lb), cb=men(p.cb), s=men(p.s), front=None if front == "base" else front, personnel=p, known=None)
    return G.defense_alignment(dfn, "cover_3", dfn.dl, off_slots, los, ball_y)[0]


def sketch(o, block: Block, s: float, ball_y: float, los: float, hole_y: float, edge_y: float):
    """(sorte de trait, points (y, profondeur depuis la ligne), phrase) pour un joueur ; `edge_y` : le bloqueur le plus large du côté du jeu."""
    y, man, how = o.y, block.man, block.how
    if how == "kick":
        out = 1.0 if man.y >= y else -1.0
        trap = man.group == "DL" and abs(man.y - ball_y) < 2.6
        far = s * (man.y - ball_y) < -2.5
        if not trap and not far and man.group != "DL" and man.x > los + 2.2:
            return "kick", [(y + out * 0.8, -2.6), (man.y - out * 1.6, -1.6), (man.y - out * 0.4, 2.2)], "kicks out the force player"
        word = ("pulls and " if o.group == "OL" else "crosses and " if far and s * (y - ball_y) > -1.0 else "") + ("kicks out the backside end" if far else "traps the tackle" if trap else "kicks out the end")
        if abs(man.y - y) < 2.4:                                            # il est déjà en face : pas de détour derrière la ligne
            return "kick", [(man.y, 1.2)], word
        return "kick", [(y + out * 0.8, -2.6), (man.y - out * 1.6, -2.6), (man.y, 1.2)], word
    if how in ("sweep_kick", "sweep_wall"):
        to = edge_y + s * (1.4 if how == "sweep_kick" else -1.4)
        deep = -2.8 if how == "sweep_kick" else -3.5
        return ("kick" if how == "sweep_kick" else "pull"), [(y + s * 0.8, deep), (to - s * 1.8, deep), (to, 0.4), (to + s * (2.2 if how == "sweep_kick" else -0.3), 4.6)], SAID[how]
    if how == "lead":
        return "pull", [(y + s * 0.8, -3.2), (hole_y - s * 1.8, -3.2), (hole_y - s * 0.4, 0.2), (hole_y - s * 0.6, 4.6)], SAID[how]
    if how == "hinge":
        inn = 1.0 if y < ball_y else -1.0
        return "block", [(y + inn * 1.2, -0.6), (y + inn * 0.6, -1.1)], SAID[how]
    if man is None:
        return "block", [(y, 1.4), (y + s * 0.4, 4.4)], SAID["climb"]
    side = 0.6 if y > man.y else -0.6 if y < man.y else 0.0
    if how == "combo":
        return "block", [(man.y + side, 1.3)], SAID[how]
    if how == "climb":
        return "block", [(y + 0.3 * (man.y - y), 1.4), (man.y, max(2.0, man.x - los - 0.4))], SAID[how]
    if how == "reach":
        return "block", [(y + s * 1.0, -0.3), (man.y + s * 0.6, 1.0)], SAID[how]
    return "block", [(man.y + (side if how in ("down", "out") else 0.0), man.x - los + 0.6)], SAID[how]
