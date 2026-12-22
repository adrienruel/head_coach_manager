"""
Techniques : ce qu'un joueur sait faire quel que soit le jeu appelé.

Personne n'apprend 145 jeux un par un. Un receveur apprend ses tracés (slant, out, post...), un lineman ses blocs (reach, zone, gap...) et ses
protections, un back sa façon de courir chaque schéma, un quarterback ses drops et ses remises, un lineman défensif sa tâche de ligne. Un jeu
jamais travaillé part de 0 ; ce que le joueur en sait se compose de deux parties :

    maîtrise du jeu = poids du poste x moyenne des techniques du jeu  +  (1 - poids) x connaissance propre du jeu

Les techniques se stockent dans Players/playbook_mastery.csv avec les autres maîtrises, sous la clé « skill:<nom> ». Aucune ligne = niveau d'un
joueur de son expérience (knowledge.technique_default). Étendre à d'autres postes = une entrée dans WEIGHTS et dans skills_for.
"""
from typing import Dict, List

from FootballEngine import run_blocks as BLK
from FootballEngine.playbook import PASS_CONCEPTS, RUN_PLAYS

PREFIX = "skill:"

# poids de la partie « assignations » dans la maîtrise d'un jeu, par poste
WEIGHTS: Dict[str, float] = {"OL": 0.85, "DL": 0.80, "QB": 0.65, "WR": 0.75, "TE": 0.75, "RB": 0.75}
MOTION_SKILL = PREFIX + "motion:timing"
MOTION_POSITIONS = ("WR", "TE", "RB")

RUN_BLOCKS = ("inside_zone", "outside_zone", "gap_power", "counter_pull", "gap_lead", "draw", "dive_sneak", "option_read", "rpo_zone", "reverse_crack")
PASS_PROTECTIONS = ("dropback", "quick_game", "play_action", "moving_pocket", "screen")
DL_TASKS = ("one_gap", "two_gap", "edge", "stunt")

SKILL_LABELS: Dict[str, str] = {
    "block:inside_zone": "Inside zone blocking", "block:outside_zone": "Outside zone (reach) blocking", "block:gap_power": "Gap / power blocking",
    "block:counter_pull": "Counter (pulling guard)", "block:gap_lead": "Lead blocking (fullback)", "block:draw": "Draw blocking",
    "block:dive_sneak": "Dive / sneak blocking", "block:option_read": "Option blocking", "block:rpo_zone": "RPO blocking", "block:reverse_crack": "Reverse / crack blocking",
    "pro:dropback": "Dropback protection", "pro:quick_game": "Quick-game protection", "pro:play_action": "Play-action protection",
    "pro:moving_pocket": "Moving pocket protection", "pro:screen": "Screen blocking",
    "block:stalk": "Stalk blocking", "block:pass": "Pass blocking",
    "qb:quick_game": "Quick-game drop", "qb:dropback": "Dropback", "qb:play_action": "Play-action fake", "qb:moving_pocket": "Throwing on the move",
    "qb:screen": "Screen timing", "qb:handoff": "Handoff", "qb:option": "Option reads", "qb:keep": "Quarterback runs",
    "motion:timing": "Pre-snap motion timing", "dl:one_gap": "One-gap penetration", "dl:two_gap": "Two-gap (hold the point)", "dl:edge": "Edge rush / contain", "dl:stunt": "Stunts and twists",
}

SKILL_LABELS.update({f"block:{j}": BLK.TASKS[j][0] for j in BLK.TECHNIQUES})

_MOVING_POCKET = frozenset({"waggle", "pa_boot", "sprint_out", "pa_sprint", "pa_wheel", "pa_drive", "pa_leak"})
_SCREENS = frozenset({"screen", "bubble_screen", "swing", "tunnel_screen", "slip_screen", "middle_screen", "rb_delay"})

DL_FRONT_TASK = {
    "base": "one_gap", "over": "one_gap", "under": "one_gap", "wide_9": "edge", "bear": "two_gap", "stack_46": "one_gap", "tite": "two_gap", "okie": "two_gap",
    "odd_stack": "two_gap", "double_edge": "edge", "goal_line": "two_gap", "mug": "one_gap", "amoeba": "edge", "eagle": "two_gap", "quarter_fill": "one_gap",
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
_TASKS: Dict[str, tuple] = {}
_POSITION_LABELS = {"WR": ("X", "Z", "SL", "SR", "SL2"), "TE": ("Y", "Y2", "H"), "RB": ("RB", "FB")}


def register_concept(key: str, routes, play_action: bool, run: str = "", qb: str = "", line=(), jobs=()):
    """`run` : schéma de bloc d'un concept de course ; `qb` : technique du QB ; `line` / `jobs` : assignations de la ligne et des autres."""
    _CONCEPTS[key] = (tuple(routes), bool(play_action), run, qb)
    _TASKS[key] = (tuple(line), tuple(jobs))


def block_skills(position: str, key: str) -> List[str]:
    """Techniques des assignations de bloc de ce poste sur un concept de course."""
    line, jobs = _TASKS.get(key, ((), ()))
    return [f"{PREFIX}block:{j}" for j in (line if position == "OL" else jobs) if j in BLK.TECHNIQUES and BLK.can(j, position)]


def is_play(key: str) -> bool:
    """Un jeu d'attaque (course, passe ou concept créé) : sa connaissance propre part de 0."""
    return key in RUN_PLAYS or key in PASS_CONCEPTS or key.startswith("custom:")


def nearest_route(route: str) -> str:
    """Route préréglée la plus proche d'un tracé dessiné : c'est sa technique qui sert."""
    from FootballEngine import geometry as G, route_tree as RT
    route = RT.split(route)[0]                                             # les options (break, release...) gardent la note du tracé
    if route in G.ROUTES:
        return route
    pts = G.route_shape(route)[0]
    probe = lambda p: (p[min(1, len(p) - 1)], p[-1])                      # noqa: E731
    target = probe(pts)
    return min((n for n in G.ROUTES if n != "block" and n not in RT.EXTRA and n not in ("rb_screen", "bubble", "tunnel", "slip", "rb_mid")),
               key=lambda n: sum((a - b) ** 2 for u, v in zip(probe(G.ROUTES[n][0]), target) for a, b in zip(u, v)))


def _route_skill(route: str) -> str:
    return f"{PREFIX}block:pass" if route == "block" else f"{PREFIX}route:{nearest_route(route)}"


def _play_routes(position: str, key: str) -> List[str]:
    """Techniques d'un receveur sur une passe : les tracés que son poste y court."""
    if key in _CONCEPTS:
        routes = _CONCEPTS[key][0]
    else:
        from FootballEngine import geometry as G
        table = G.CONCEPT_ROUTES.get(key, G.CONCEPT_ROUTES["short"])
        routes = [table[lab] for lab in _POSITION_LABELS[position] if lab in table]
    return sorted({_route_skill(r) for r in routes})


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
    if position in MOTION_POSITIONS and key.startswith("motion:"):
        return [MOTION_SKILL]
    if not is_play(key):
        return []
    run = _scheme(key)
    if position == "QB":
        return [_qb_skill(key)]
    if position == "OL":
        if run:
            return [f"{PREFIX}block:{run}"] + block_skills(position, key)
        kind = pass_protection(key) if key in PASS_CONCEPTS else "play_action" if key in _CONCEPTS and _CONCEPTS[key][1] else "dropback"
        return [f"{PREFIX}pro:{kind}"]
    if run:
        if position == "RB":
            return [f"{PREFIX}run:{run}"] + block_skills(position, key)
        return [f"{PREFIX}block:{run}" if position == "TE" else f"{PREFIX}block:stalk"] + block_skills(position, key)
    return _play_routes(position, key)


def skills_of_keys(position: str, keys) -> set:
    """Toutes les assignations d'un poste mobilisées par un ensemble de jeux / éléments."""
    out = set()
    for k in keys:
        out.update(skills_for(position, k))
    return out


def _task_skills(position: str) -> List[str]:
    return [f"{PREFIX}block:{j}" for j in BLK.TECHNIQUES if BLK.can(j, position)]


def all_skills(position: str) -> List[str]:
    """Toutes les techniques qu'un poste peut apprendre."""
    if position == "OL":
        return [f"{PREFIX}block:{b}" for b in RUN_BLOCKS] + _task_skills("OL") + [f"{PREFIX}pro:{p}" for p in PASS_PROTECTIONS]
    if position == "DL":
        return [f"{PREFIX}dl:{t}" for t in DL_TASKS]
    if position == "QB":
        return [f"{PREFIX}qb:{k}" for k in PASS_PROTECTIONS + ("handoff", "option", "keep")]
    if position not in MOTION_POSITIONS:
        return []
    routes = sorted({s for k in PASS_CONCEPTS for s in _play_routes(position, k) if ":route:" in s})
    if position == "WR":
        return routes + [f"{PREFIX}block:stalk"] + _task_skills("WR") + [f"{PREFIX}block:pass", MOTION_SKILL]
    kind = "run" if position == "RB" else "block"
    return routes + [f"{PREFIX}{kind}:{b}" for b in RUN_BLOCKS] + _task_skills(position) + [f"{PREFIX}block:pass", MOTION_SKILL]


def label(key: str) -> str:
    name = key[len(PREFIX):] if key.startswith(PREFIX) else key
    if name.startswith("route:"):
        return name[6:].replace("_", " ").capitalize() + " route"
    if name.startswith("run:"):
        return name[4:].replace("_", " ").capitalize() + " running"
    return SKILL_LABELS.get(name, name)
