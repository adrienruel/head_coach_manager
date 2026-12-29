"""
Schémas de blocage des courses du livre : qui tire, qui sort l'ailier (kick-out), qui entre dans le trou, quel défenseur est laissé libre parce que le QB le lit.
Une seule table pour le moteur 2D (plays2d) et pour le schéma du playbook (Game/playbook_view) : ce qui est dessiné est ce qui est joué.

Rôles (côté du jeu = playside, l'autre = backside) : pg / pt = guard et tackle du côté du jeu, bg / bt = ceux du côté opposé, c = centre, fb = fullback (à défaut un TE
en retrait), fbte = fullback, sinon le TE du côté du jeu (sans eux le tackle bloque l'ailier sur place) ; te = TE le plus large du côté du jeu ; rb = le back quand le QB porte ; terb = le TE du côté du jeu,
sinon ce back ; edge / far / bts = pt, bg, bt seulement si l'alignement le permet (voir cast).
"""
from dataclasses import dataclass, replace
from typing import Dict, List, Optional, Tuple


@dataclass(frozen=True)
class Scheme:
    front: str = "zone"                  # gap (down blocks) / zone (chacun l'homme de sa zone)
    kick: str = ""                       # rôle qui va chercher un défenseur précis...
    on: str = "emol"                     # ... : emol (dernier homme de la ligne), dt (tackle intérieur), back_emol (ailier opposé), force (l'homme le plus large du second rideau), corner
    wraps: Tuple[str, ...] = ()          # rôles qui tirent et entrent dans le trou (le premier devant)
    seal: str = ""                       # rôle qui ferme l'ailier opposé quand le tackle est parti
    read: str = ""                       # défenseur laissé libre, lu par le QB : emol / dt / back_emol / force
    crack: bool = False                  # le receveur du côté du jeu bloque vers l'intérieur (crack)
    keep_aim: Optional[float] = None     # option : point visé (yards vers le côté du jeu) si le QB garde...
    give_aim: Optional[float] = None     # ... et s'il donne ou pitche
    reach: bool = False                  # zone extérieure : chacun accroche l'épaule extérieure de son homme, le back lit et peut recouper
    iso: str = ""                        # rôle qui prend, seul, le linebacker du trou ; la ligne bloque homme sur homme (tackle sur l'ailier, guard sur le tackle), le TE monte
    sweep: bool = False                  # buck sweep : le premier guard chasse la force dehors, le second tourne à l'intérieur du TE, le back court entre les deux
    rules: Tuple[Tuple[str, str], ...] = ()      # (rôle, règle) : ces joueurs lisent le front (block_rules) au lieu de suivre le schéma
    duo: bool = False                    # deux prises à deux (guard + centre, tackle + TE), puis un bloqueur de chaque monte au linebacker
    quick: bool = False                  # remise immédiate, sans bloqueur de tête : le fullback ferme le bord
    passet: bool = False                 # draw : la ligne montre la passe avant de bloquer
    dive: bool = False                   # triple option : un back plonge d'abord à l'intérieur (le fullback ; seul dans le champ arrière, c'est lui qui reçoit le ballon)
    closes: bool = True                  # le TE opposé fait un hinge de lui-même quand son voisin tire (jeux du livre) ; dans un jeu dessiné, il faut lui donner la tâche
    pitch: bool = False                  # le back court en position de pitch, à l'extérieur du QB


SCHEMES: Dict[str, Scheme] = {
    "power": Scheme("gap", "fbte", "emol", ("bg",)),
    "power_1b": Scheme("gap", "fbte", "emol", ("bg",)),
    "qb_power": Scheme("gap", "terb", "emol", ("bg", "rb")),
    "counter": Scheme("gap", "bg", "emol", seal="fb"),
    "counter_lead": Scheme("gap", "bg", "emol", ("fb",)),
    "gt_counter": Scheme("gap", "bg", "emol", ("bts",), seal="fb"),
    "trap": Scheme("gap", "bg", "dt"),
    "wham": Scheme("gap", "fbte", "dt"),
    "duo": Scheme("gap", duo=True),
    "iso": Scheme("zone", iso="fb"),
    "dive": Scheme("zone", quick=True),
    "stretch": Scheme("zone", reach=True),
    "jet_sweep": Scheme("zone", reach=True),
    "lead_stretch": Scheme("zone", "fb", "force", reach=True),
    "draw": Scheme("zone", passet=True),
    "qb_draw": Scheme("zone", iso="rb"),
    "buck": Scheme("gap", wraps=("pg", "bg"), sweep=True),
    "pin_pull": Scheme("zone", reach=True, rules=(("te", "pin_pull"), ("pt", "pin_pull"), ("pg", "pin_pull"), ("c", "pin_pull"), ("bg", "pin_pull"))),
    "zone_slice": Scheme("zone", "fbte", "back_emol"),
    "crack_toss": Scheme("zone", "edge", "corner", crack=True),
    # options : le défenseur lu n'est pas bloqué
    "read_option": Scheme("zone", read="emol", keep_aim=7.5, give_aim=-2.0),
    "inside_veer": Scheme("zone", read="emol", keep_aim=7.0, give_aim=2.2),
    "midline": Scheme("zone", read="dt", keep_aim=3.4, give_aim=-1.4),
    "triple_option": Scheme("zone", read="emol", keep_aim=5.0, give_aim=13.0, pitch=True, dive=True),
    "speed_option": Scheme("zone", read="emol", keep_aim=4.6, give_aim=12.5, pitch=True),
    "load_option": Scheme("zone", "fb", "emol", read="force", keep_aim=4.6, give_aim=12.0, pitch=True),
    "power_read": Scheme("gap", wraps=("bg",), read="emol", keep_aim=1.9, give_aim=9.0),
    "counter_read": Scheme("gap", "bg", "emol", ("bt",), read="back_emol", keep_aim=4.0, give_aim=-8.0),
}


def base(play_id: str) -> str:
    return play_id[:-5] if play_id.endswith("_left") else play_id[:-6] if play_id.endswith("_right") else play_id


def scheme(play_id: str) -> Optional[Scheme]:
    return SCHEMES.get(base(play_id))


def rules_of(sch: Scheme, who: Dict[str, object]) -> Dict[str, str]:
    """Règles de bloc d'une course du livre, par étiquette (`who` : la distribution de cast)."""
    return {who[role].label: rule for role, rule in sch.rules if who.get(role) is not None}


def option_aim(play_id: str, keep: bool) -> Optional[float]:
    """Point visé d'une option (yards depuis le ballon, vers le côté du jeu) selon que le QB garde ou donne."""
    sch = scheme(play_id)
    return None if sch is None else sch.keep_aim if keep else sch.give_aim


@dataclass(frozen=True)
class Option:
    """Une façon de jouer l'option : qui est lu (repère de plays2d._front_men, vu du côté où le QB court), où va le QB s'il garde, et ce que fait le back."""
    label: str
    why: str
    read: str                    # emol, dt, back_emol, force
    keep: float                  # yards depuis le ballon, côté du QB
    away: bool = False           # le back court du côté opposé à celui du QB
    sweep: bool = False          # le back court large devant le QB : c'est l'inverse, on donne quand le défenseur lu rentre
    pitch: bool = False          # le back suit le QB en position de pitch
    dive: bool = False           # un premier back plonge d'abord


OPTIONS: Dict[str, Option] = {
    "zone_read": Option("Zone read", "He reads the end away from the run. The end chases the back: he keeps and runs around him. The end stays home: he gives.", "emol", 7.5, away=True),
    "veer": Option("Veer", "The back hits inside the playside end, who is left alone. The end takes the back: the quarterback goes around him.", "emol", 7.0),
    "midline": Option("Midline", "He reads a defensive tackle. The tackle takes the back: the quarterback runs right where the tackle was.", "dt", 3.4, away=True),
    "power_read": Option("Power read", "The back runs wide in front of him, the quarterback has the inside. The end comes in: he gives. The end widens: he keeps behind the puller.", "emol", 1.9, sweep=True),
    "counter_read": Option("Counter read", "The line pulls one way, the back runs wide the other way. He reads the end the pullers leave behind.", "back_emol", 4.0, away=True, sweep=True),
    "speed": Option("Speed option (pitch)", "No mesh: he runs right at the end and makes him choose. The end takes him: he pitches to the back.", "emol", 4.6, pitch=True),
    "load": Option("Load option (pitch)", "A blocker takes the end, he runs at the force player: he keeps inside of him or pitches.", "force", 4.6, pitch=True),
    "triple": Option("Triple option (pitch)", "A back dives first, then he runs at the end: he keeps, or he pitches to the other back.", "emol", 5.0, pitch=True, dive=True),
}


def optioned(sch: Scheme, play) -> Scheme:
    """Le schéma d'un concept du joueur avec son option."""
    o = OPTIONS[play.opt]
    return replace(sch, read=o.read, keep_aim=o.keep, give_aim=play.give_aim, pitch=o.pitch, dive=o.dive)


def custom(front: str, kick: str, pullers: Tuple[str, ...], lead: str = "", quick: bool = False) -> Scheme:
    """
    Schéma d'une course dessinée par le joueur, selon la façon de bloquer choisie (custom_run.SCHEMES) ; ses rôles sont les étiquettes des joueurs, que cast connaît aussi.
    Counter : le premier lineman qui tire sort l'ailier, le suivant entre dans le trou. Power : ils entrent tous dans le trou. Lead : le bloqueur de tête prend le linebacker.
    """
    if front == "counter_pull" and pullers and not kick:
        kick = pullers[0]
    return Scheme("gap" if front in ("gap_power", "counter_pull") else "zone", kick, "emol", tuple(p for p in pullers if p != kick),
                  reach=front == "outside_zone", iso=(lead or "fb") if front == "gap_lead" else "", passet=front == "draw", closes=False, quick=quick)


ATTACHED = 3.5            # écart maximal (yards) avec son voisin : au-delà, un tight end est écarté, il n'a plus de rôle dans la ligne


def attached(m, men) -> bool:
    """Ce tight end est-il relié à la ligne (de proche en proche) ? Un TE écarté au large ou dans le slot bloque comme un receveur."""
    line = [o for o in men if o.group in ("OL", "TE") and o is not m]
    todo, seen = [m], set()
    while todo:
        cur = todo.pop()
        for o in line:
            if id(o) not in seen and abs(o.y - cur.y) <= ATTACHED:
                if o.group == "OL":
                    return True
                seen.add(id(o))
                todo.append(o)
    return False


def cast(sch: Scheme, men: List, s: float, ball_y: float, los: float) -> Dict[str, object]:
    """Distribution des rôles sur un alignement (objets avec label, group, x, y) : rôle -> joueur. `s` = +1 si le jeu va à gauche."""
    man = {m.label: m for m in men}
    out = {**man, "pg": man.get("LG" if s > 0 else "RG"), "pt": man.get("LT" if s > 0 else "RT"), "bg": man.get("RG" if s > 0 else "LG"),
           "bt": man.get("RT" if s > 0 else "LT"), "c": man.get("C"), "rb": man.get("RB")}
    tes = sorted((m for m in men if m.group == "TE" and attached(m, men)), key=lambda m: -s * (m.y - ball_y))
    play_tes = [m for m in tes if s * (m.y - ball_y) > 0]
    out["te"] = play_tes[0] if play_tes else None
    fb = man.get("FB")
    out["fb"] = fb if fb is not None else next((m for m in tes if m.x <= los - 1.2), None)
    out["edge"] = out["pt"] if out["te"] else out["pg"]          # le TE prend l'ailier et libère le tackle ; sans TE le tackle reste, le guard tire
    out["far"] = out["bg"] if out["te"] else None
    out["bts"] = out["bt"] if out["fb"] or len(play_tes) < len(tes) else None          # le tackle opposé ne part que si quelqu'un ferme derrière lui
    out["terb"] = out["te"] or out["rb"]
    if sch.on == "back_emol":                                   # slice : un TE du côté du jeu traverse derrière la ligne
        out["fbte"] = out["fb"] or out["te"]
    elif sch.on == "dt":                                        # wham : il faut un homme en retrait ; sans lui, la ligne prend tout le monde
        out["fbte"] = out["fb"]
    else:
        out["fbte"] = out["fb"] or out["te"]
    return out
