"""
Techniques : ce qu'un joueur sait faire quel que soit le jeu appelé.

Personne n'apprend 145 jeux un par un. Un receveur apprend ses tracés (slant, out, post...), un lineman ses blocs (reach, zone, gap...) et ses
protections, un back sa façon de courir chaque schéma, un quarterback ses drops et ses remises, un lineman défensif sa tâche de ligne. Un jeu
jamais travaillé part de 0 ; ce que le joueur en sait se compose de deux parties :

    maîtrise du jeu = poids du poste x moyenne des techniques du jeu  +  (1 - poids) x connaissance propre du jeu

Les techniques se stockent dans Players/playbook_mastery.csv avec les autres maîtrises, sous la clé « skill:<nom> ». Aucune ligne = niveau d'un
joueur de son expérience (knowledge.technique_default). Étendre à d'autres postes = une entrée dans WEIGHTS et dans skills_for.
"""
import math
from typing import Dict, List

from FootballEngine.playbook import PASS_CONCEPTS, RUN_PLAYS

PREFIX = "skill:"

# poids de la partie « assignations » dans la maîtrise d'un jeu, par poste
WEIGHTS: Dict[str, float] = {"OL": 0.85, "DL": 0.80, "QB": 0.65, "WR": 0.75, "TE": 0.75, "RB": 0.75, "FB": 0.75, "LB": 0.5, "CB": 0.5, "S": 0.5}
MOTION_SKILL = PREFIX + "motion:timing"
MOTION_POSITIONS = ("WR", "TE", "RB", "FB")

RUN_BLOCKS = ("inside_zone", "outside_zone", "gap_power", "counter_pull", "gap_lead", "draw", "dive_sneak", "option_read", "rpo_zone", "reverse_crack")
PASS_PROTECTIONS = ("dropback", "quick_game", "play_action", "moving_pocket", "screen")
SCHEME_PROTECTIONS = ("slide", "half_slide", "man", "max", "boot")     # protections choisies par le joueur (protections.SCHEMES) ; le naked boot se bloque comme une course de zone
DL_TASKS = ("one_gap", "two_gap", "edge", "stunt")
# techniques des défenseurs de deuxième et troisième ligne : peu nombreuses (3 ou 4 par poste), donc maîtrisées vite par rapport aux 28 tracés d'un receveur
DB_SKILLS = {"LB": ("run_fit", "zone", "man", "blitz"), "CB": ("man", "zone", "blitz"), "S": ("deep", "man", "box", "blitz")}
MAN_COVERAGES = frozenset({"man", "two_man", "cover_1"})


def _def_skills(position: str, key: str) -> List[str]:
    """Technique d'un LB / CB / S pour un élément d'appel défensif : couverture homme ou zone, rôle contre la course (front), blitz."""
    if key.startswith("front:"):
        return [f"{PREFIX}lb:run_fit"] if position == "LB" else [f"{PREFIX}s:box"] if position == "S" else []
    if key.startswith("blitz:"):
        return [f"{PREFIX}{position.lower()}:blitz"]
    if key.startswith("cov:"):
        man = key[4:] in MAN_COVERAGES
        if position == "S":
            return [f"{PREFIX}s:man" if man else f"{PREFIX}s:deep"]
        return [f"{PREFIX}{position.lower()}:{'man' if man else 'zone'}"]
    return []

SKILL_LABELS: Dict[str, str] = {
    "block:inside_zone": "Inside zone blocking", "block:outside_zone": "Outside zone (reach) blocking", "block:gap_power": "Gap / power blocking",
    "block:counter_pull": "Counter (pulling guard)", "block:gap_lead": "Lead blocking (fullback)", "block:draw": "Draw blocking",
    "block:dive_sneak": "Dive / sneak blocking", "block:option_read": "Option blocking", "block:rpo_zone": "RPO blocking", "block:reverse_crack": "Reverse / crack blocking",
    "pro:dropback": "Dropback protection", "pro:quick_game": "Quick-game protection", "pro:play_action": "Play-action protection",
    "pro:moving_pocket": "Moving pocket protection", "pro:screen": "Screen blocking",
    "pro:slide": "Slide protection", "pro:half_slide": "Half-slide protection", "pro:man": "Man protection (big on big)", "pro:max": "Max protection",
    "pro:boot": "Boot protection (pulling guard)",
    "block:stalk": "Stalk blocking", "block:pass": "Pass blocking",
    "qb:quick_game": "Quick-game drop", "qb:dropback": "Dropback", "qb:play_action": "Play-action fake", "qb:moving_pocket": "Throwing on the move",
    "qb:screen": "Screen timing", "qb:handoff": "Handoff", "qb:option": "Option reads", "qb:keep": "Quarterback runs",
    "motion:timing": "Pre-snap motion timing", "lb:run_fit": "Run fits (linebacker)", "lb:zone": "Zone drops (linebacker)", "lb:man": "Man coverage (linebacker)", "lb:blitz": "Blitz timing (linebacker)",
    "cb:man": "Man coverage (corner)", "cb:zone": "Zone technique (corner)", "cb:blitz": "Corner blitz", "s:deep": "Deep zone (safety)", "s:man": "Man coverage (safety)",
    "s:box": "Run support (safety)", "s:blitz": "Safety blitz", "dl:one_gap": "One-gap penetration", "dl:two_gap": "Two-gap (hold the point)", "dl:edge": "Edge rush / contain", "dl:stunt": "Stunts and twists",
}

_MOVING_POCKET = frozenset({"waggle", "pa_boot", "sprint_out", "pa_sprint", "pa_wheel", "pa_drive", "pa_leak"})
_SCREENS = frozenset({"screen", "bubble_screen", "swing", "tunnel_screen", "slip_screen", "middle_screen", "rb_delay"})

DL_FRONT_TASK = {
    "base": "one_gap", "over": "one_gap", "under": "one_gap", "wide_9": "edge", "bear": "two_gap", "stack_46": "one_gap", "tite": "two_gap", "okie": "two_gap",
    "odd_stack": "two_gap", "double_edge": "edge", "goal_line": "two_gap", "mug": "one_gap", "amoeba": "edge", "eagle": "two_gap", "quarter_fill": "one_gap", "stack_33": "two_gap",
}
STUNT_BLITZES = frozenset({"double_a", "cross", "zone", "all_out"})
CUSTOM_DL_TASK: dict = {}                               # pressions du joueur : technique de la ligne


def run_block(play_id: str) -> str:
    """Schéma de bloc d'une course."""
    b = play_id.replace("_left", "").replace("_right", "")
    if b in ("inside", "inside_center"):
        return "inside_zone"
    if b in ("stretch", "outside", "zone_slice", "lead_stretch", "toss", "crack_toss", "jet_sweep"):
        return "outside_zone"
    if b in ("power", "power_1b", "power_read", "qb_power", "buck", "duo", "trap", "wham", "pin_pull"):
        return "gap_power"
    if b in ("counter", "counter_lead", "counter_read", "gt_counter"):
        return "counter_pull"
    if b == "iso":
        return "gap_lead"
    if b in ("draw", "qb_draw"):
        return "draw"
    if b in ("dive", "qb_sneak"):
        return "dive_sneak"
    if b in ("read_option", "speed_option", "triple_option", "load_option", "inside_veer", "midline"):
        return "option_read"
    if b.startswith("rpo_"):
        return "rpo_zone"
    if b == "reverse":
        return "reverse_crack"
    return "inside_zone"


def pass_protection(concept_id: str) -> str:
    """Type de protection d'un concept de passe."""
    c = PASS_CONCEPTS[concept_id]
    if concept_id in _MOVING_POCKET:
        return "moving_pocket"
    if c.play_action:
        return "play_action"
    if concept_id in _SCREENS:
        return "screen"
    return "quick_game" if c.depth == "short" else "dropback"


# concepts créés par le joueur : clé de maîtrise -> (tracés, play action). Rempli par custom_concept.concept_id.
_CONCEPTS: Dict[str, tuple] = {}
_POSITION_LABELS = {"WR": ("X", "Z", "SL", "SR", "SL2"), "TE": ("Y", "Y2", "H"), "RB": ("RB",), "FB": ("FB",)}


def register_concept(key: str, routes, play_action: bool, run: str = "", qb: str = "", protection: str = ""):
    """`run` : schéma de bloc d'un concept de course ; `qb` : technique du QB sur ce concept ; `protection` : protection choisie (protections.SCHEMES)."""
    from FootballEngine import protections as PROT
    spec = PROT.parse(protection)                                         # personnalisée : les linemen apprennent le schéma de sa ligne
    _CONCEPTS[key] = (tuple(routes), bool(play_action), run, qb, spec.base if spec else "")


def is_play(key: str) -> bool:
    """Un jeu d'attaque (course, passe ou concept créé) : sa connaissance propre part de 0."""
    return key in RUN_PLAYS or key in PASS_CONCEPTS or key.startswith(("custom:", "prot:"))


def _along(points, n=8):
    """Le tracé en n points également espacés depuis le départ : deux tracés se comparent sur toute leur course, pas sur leurs seules cassures."""
    path = [(0.0, 0.0), *points]
    legs = [math.dist(a, b) for a, b in zip(path, path[1:])]
    out = []
    for k in range(1, n + 1):
        left = sum(legs) * k / n
        for a, b, leg in zip(path, path[1:], legs):
            if left <= leg + 1e-9:
                f = left / max(leg, 1e-9)
                out.append((a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f))
                break
            left -= leg
    return out


def nearest_route(route: str) -> str:
    """Route préréglée la plus proche d'un tracé dessiné : c'est sa technique qui sert."""
    from FootballEngine import geometry as G
    if route in G.ROUTES:
        return G.CHIP_ROUTES.get(route, route)                            # bloquer puis sortir : la technique du tracé qu'il court ensuite
    target = _along(G.route_shape(route)[0])
    return min((n for n in G.ROUTES if n != "block" and n not in G.OPTION_ROUTES and n not in G.CHIP_ROUTES and n not in ("rb_screen", "bubble", "tunnel", "slip", "rb_mid")),
               key=lambda n: sum(math.dist(u, v) for u, v in zip(_along(G.ROUTES[n][0]), target)))


# Familles de tracés : travailler un tracé fait progresser ceux de sa famille (même pied d'appui, même lecture du défenseur) ; Game/playbook_learning.py : ROUTE_TRANSFER
ROUTE_FAMILIES = (
    ("slant", "quick_in", "quick_out", "hitch", "flat", "spot", "stick", "bubble", "tunnel", "drag", "whip", "swing",
     "quick_hitch", "return", "pivot", "middle_leak"),                    # jeu rapide
    ("out", "curl", "comeback", "dig", "deep_out", "deep_cross", "choice", "fade_stop",
     "option", "y_opt", "fade_option", "choice_read", "in", "drift", "sail", "middle_sit", "back_shoulder", "deep_curl", "glance"),                                # intermédiaire : cassures
    ("go", "post", "corner", "fade", "seam", "double_move", "stick_go", "slant_go", "switch_in", "switch_out",
     "seam_option", "switch_read_in", "switch_read_out", "skinny_post", "deep_post", "deep_corner", "bender", "post_corner", "corner_post",
     "dig_and_go", "whip_and_go", "rail"),                                                # vertical
)


def route_mates(skill: str) -> List[str]:
    """Techniques de tracé de la même famille que `skill` (clé « skill:route:x ») ; [] si ce n'en est pas une."""
    name = skill[len(PREFIX) + 6:] if skill.startswith(PREFIX + "route:") else ""
    for fam in ROUTE_FAMILIES:
        if name in fam:
            return [f"{PREFIX}route:{r}" for r in fam if r != name]
    return []


def _route_skill(route: str) -> str:
    return f"{PREFIX}block:pass" if route == "block" else f"{PREFIX}route:{nearest_route(route)}"


def _play_routes(position: str, key: str) -> List[str]:
    """Techniques d'un receveur sur une passe : les tracés que son poste y court."""
    from FootballEngine import geometry as G
    if key in _CONCEPTS:
        routes = _CONCEPTS[key][0]
    else:
        table = G.CONCEPT_ROUTES.get(key, G.CONCEPT_ROUTES["short"])
        routes = [table[lab] for lab in _POSITION_LABELS[position] if lab in table]
    return sorted({_route_skill(r) for r in routes} | ({_route_skill("block")} if any(r in G.CHIP_ROUTES for r in routes) else set()))


def _scheme(key: str) -> str:
    """Schéma de bloc d'une course du livre ou d'un concept de course ; "" pour une passe."""
    if key in RUN_PLAYS:
        return run_block(key)
    return _CONCEPTS[key][2] if key in _CONCEPTS else ""


def _qb_skill(key: str) -> str:
    if key in _CONCEPTS and _CONCEPTS[key][3]:
        kind = _CONCEPTS[key][3]
    elif key in RUN_PLAYS:
        play = RUN_PLAYS[key]
        kind = "option" if play.option or play.rpo else "keep" if play.carrier == "QB" else "handoff"
    elif key in _CONCEPTS:
        kind = "play_action" if _CONCEPTS[key][1] else "dropback"
    else:
        kind = pass_protection(key)
    return f"{PREFIX}qb:{kind}"


_KNOWN_SKILLS: Dict[tuple, tuple] = {}


def known_skills(position: str, key: str) -> tuple:
    """`skills_for`, gardé en mémoire pour les jeux et appels du livre (demandé des milliers de fois par match) ; ceux créés par le joueur sont relus à chaque fois."""
    if "custom" in key:
        return tuple(skills_for(position, key))
    hit = _KNOWN_SKILLS.get((position, key))
    if hit is None:
        hit = _KNOWN_SKILLS[(position, key)] = tuple(skills_for(position, key))
    return hit


def skills_for(position: str, key: str) -> List[str]:
    """Clés de technique d'un joueur de ce poste pour un jeu (offense) ou un élément d'appel défensif (« front:x », « blitz:z »). [] si aucune."""
    if position not in WEIGHTS:
        return []
    if position == "DL":
        if key.startswith("front:"):
            return [f"{PREFIX}dl:{DL_FRONT_TASK.get(key[6:], 'one_gap')}"]
        if key.startswith("blitz:") and key[6:] in CUSTOM_DL_TASK:
            return [f"{PREFIX}dl:{CUSTOM_DL_TASK[key[6:]]}"]
        if key.startswith("blitz:") and key[6:] in STUNT_BLITZES:
            return [f"{PREFIX}dl:stunt"]
        return []
    if position in DB_SKILLS:
        return _def_skills(position, key)
    if position in MOTION_POSITIONS and key.startswith("motion:"):
        return [MOTION_SKILL]
    if not is_play(key):
        return []
    if key.startswith("prot:"):                                           # une protection : la ligne apprend son schéma, le back et le TE à bloquer
        if position == "OL":
            return [f"{PREFIX}block:outside_zone" if key == "prot:naked" else f"{PREFIX}pro:{key[5:]}"]
        return [f"{PREFIX}block:pass"] if position in ("RB", "FB", "TE") else []
    run = _scheme(key)
    if position == "QB":
        return [_qb_skill(key)]
    if position == "OL":
        if run:
            return [f"{PREFIX}block:{run}"]
        if key in _CONCEPTS and _CONCEPTS[key][4] == "naked":              # la ligne bloque comme sur une course de zone : c'est ce qui vend la fausse course
            return [f"{PREFIX}block:outside_zone"]
        if key in _CONCEPTS and _CONCEPTS[key][4]:
            return [f"{PREFIX}pro:{_CONCEPTS[key][4]}"]
        kind = pass_protection(key) if key in PASS_CONCEPTS else "play_action" if key in _CONCEPTS and _CONCEPTS[key][1] else "dropback"
        return [f"{PREFIX}pro:{kind}"]
    if run:
        if position == "RB":
            return [f"{PREFIX}run:{run}"]
        return [f"{PREFIX}block:{run}" if position in ("TE", "FB") else f"{PREFIX}block:stalk"]
    return _play_routes(position, key)


def skills_of_keys(position: str, keys) -> set:
    """Toutes les assignations d'un poste mobilisées par un ensemble de jeux / éléments."""
    out = set()
    for k in keys:
        out.update(skills_for(position, k))
    return out


def all_skills(position: str) -> List[str]:
    """Toutes les techniques qu'un poste peut apprendre."""
    if position == "OL":
        return [f"{PREFIX}block:{b}" for b in RUN_BLOCKS] + [f"{PREFIX}pro:{p}" for p in PASS_PROTECTIONS + SCHEME_PROTECTIONS]
    if position == "DL":
        return [f"{PREFIX}dl:{t}" for t in DL_TASKS]
    if position in DB_SKILLS:
        return [f"{PREFIX}{position.lower()}:{k}" for k in DB_SKILLS[position]]
    if position == "QB":
        return [f"{PREFIX}qb:{k}" for k in PASS_PROTECTIONS + ("handoff", "option", "keep")]
    if position not in MOTION_POSITIONS:
        return []
    routes = sorted({s for k in PASS_CONCEPTS for s in _play_routes(position, k) if ":route:" in s})
    if position == "WR":
        return routes + [f"{PREFIX}block:stalk", f"{PREFIX}block:pass", MOTION_SKILL]
    kind = "run" if position == "RB" else "block"                    # le fullback bloque : sa technique est celle de la course qu'il ouvre
    return routes + [f"{PREFIX}{kind}:{b}" for b in RUN_BLOCKS] + [f"{PREFIX}block:pass", MOTION_SKILL]


def label(key: str) -> str:
    name = key[len(PREFIX):] if key.startswith(PREFIX) else key
    if name.startswith("route:"):
        return name[6:].replace("_", " ").capitalize() + " route"
    if name.startswith("run:"):
        return name[4:].replace("_", " ").capitalize() + " running"
    return SKILL_LABELS.get(name, name)
