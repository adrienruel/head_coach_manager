"""
Assignations partagées : ce qu'un joueur sait faire quel que soit le jeu appelé.

Un linemen offensif n'apprend pas 145 jeux : il apprend une dizaine de schémas de bloc (zone intérieure, zone extérieure, gap/power, counter...) et cinq
types de protection (dropback, jeu rapide, play-action, poche mobile, écran) qui reviennent dans des dizaines de jeux. De même un lineman défensif
apprend sa tâche de ligne (une gap, deux gaps, contain, stunt), pas chaque front. La maîtrise d'un joueur sur un jeu se compose donc de deux parties :

    maîtrise du jeu = poids du poste x moyenne de ses assignations  +  (1 - poids) x maîtrise propre au jeu

Les assignations se stockent dans Players/playbook_mastery.csv avec les autres maîtrises, sous la clé « skill:<nom> ». Aucune ligne = maîtrise par défaut,
donc sans données le comportement est celui d'avant. Le moteur de match ne change pas : il lit toujours une maîtrise par jeu (knowledge.mastery_of).
Étendre à d'autres postes = ajouter une entrée dans WEIGHTS (et leurs assignations dans skills_for).
"""
from typing import Dict, List

from FootballEngine.playbook import PASS_CONCEPTS, RUN_PLAYS

PREFIX = "skill:"

# poids de la partie « assignations » dans la maîtrise d'un jeu, par poste
WEIGHTS: Dict[str, float] = {"OL": 0.85, "DL": 0.80, "WR": 0.50, "TE": 0.50, "RB": 0.50}      # WR / TE / RB : seulement le timing des motions (« motion:<id> »)
MOTION_SKILL = PREFIX + "motion:timing"
MOTION_POSITIONS = ("WR", "TE", "RB")

RUN_BLOCKS = ("inside_zone", "outside_zone", "gap_power", "counter_pull", "gap_lead", "draw", "dive_sneak", "option_read", "rpo_zone", "reverse_crack")
PASS_PROTECTIONS = ("dropback", "quick_game", "play_action", "moving_pocket", "screen")
DL_TASKS = ("one_gap", "two_gap", "edge", "stunt")

SKILL_LABELS: Dict[str, str] = {
    "block:inside_zone": "Inside zone blocking", "block:outside_zone": "Outside zone blocking", "block:gap_power": "Gap / power blocking",
    "block:counter_pull": "Counter (pulling guard)", "block:gap_lead": "Lead blocking (fullback)", "block:draw": "Draw blocking",
    "block:dive_sneak": "Dive / sneak blocking", "block:option_read": "Option blocking", "block:rpo_zone": "RPO blocking", "block:reverse_crack": "Reverse / crack blocking",
    "pro:dropback": "Dropback protection", "pro:quick_game": "Quick-game protection", "pro:play_action": "Play-action protection",
    "pro:moving_pocket": "Moving pocket protection", "pro:screen": "Screen blocking",
    "motion:timing": "Pre-snap motion timing", "dl:one_gap": "One-gap penetration", "dl:two_gap": "Two-gap (hold the point)", "dl:edge": "Edge rush / contain", "dl:stunt": "Stunts and twists",
}

_MOVING_POCKET = frozenset({"waggle", "pa_boot", "sprint_out", "pa_sprint", "pa_wheel", "pa_drive", "pa_leak"})
_SCREENS = frozenset({"screen", "bubble_screen", "swing", "tunnel_screen", "slip_screen", "middle_screen", "rb_delay"})

DL_FRONT_TASK = {
    "base": "one_gap", "over": "one_gap", "under": "one_gap", "wide_9": "edge", "bear": "two_gap", "stack_46": "one_gap", "tite": "two_gap", "okie": "two_gap",
    "odd_stack": "two_gap", "double_edge": "edge", "goal_line": "two_gap", "mug": "one_gap", "amoeba": "edge", "eagle": "two_gap", "quarter_fill": "one_gap",
}
STUNT_BLITZES = frozenset({"double_a", "cross", "zone", "all_out"})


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


def skills_for(position: str, key: str) -> List[str]:
    """Clés d'assignation d'un joueur de ce poste pour un jeu (offense) ou un élément d'appel défensif (« front:x », « blitz:z »). [] si le poste n'en a pas."""
    if position not in WEIGHTS:
        return []
    if position in MOTION_POSITIONS:
        return [MOTION_SKILL] if key.startswith("motion:") else []
    if position == "OL":
        if key in RUN_PLAYS:
            return [f"{PREFIX}block:{run_block(key)}"]
        if key in PASS_CONCEPTS:
            return [f"{PREFIX}pro:{pass_protection(key)}"]
    elif position == "DL":
        if key.startswith("front:"):
            return [f"{PREFIX}dl:{DL_FRONT_TASK.get(key[6:], 'one_gap')}"]
        if key.startswith("blitz:") and key[6:] in STUNT_BLITZES:
            return [f"{PREFIX}dl:stunt"]
    return []


def skills_of_keys(position: str, keys) -> set:
    """Toutes les assignations d'un poste mobilisées par un ensemble de jeux / éléments."""
    out = set()
    for k in keys:
        out.update(skills_for(position, k))
    return out


def all_skills(position: str) -> List[str]:
    """Toutes les assignations qu'un poste peut apprendre."""
    if position in MOTION_POSITIONS:
        return [MOTION_SKILL]
    if position == "OL":
        return [f"{PREFIX}block:{b}" for b in RUN_BLOCKS] + [f"{PREFIX}pro:{p}" for p in PASS_PROTECTIONS]
    if position == "DL":
        return [f"{PREFIX}dl:{t}" for t in DL_TASKS]
    return []


def label(key: str) -> str:
    return SKILL_LABELS.get(key[len(PREFIX):] if key.startswith(PREFIX) else key, key)
