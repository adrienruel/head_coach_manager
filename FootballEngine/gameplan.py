"""
Plan de match de la semaine : quelques « focus » stratégiques travaillés par le staff. Un focus donne un bonus d'exécution quand le jeu
appelé (ou la défense face à lui) correspond. L'efficacité dépend de la qualité du coordinateur concerné (play_calling / gameplanning).
"""
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

MAX_FOCUS = 2                 # par côté du ballon
FOCUS_POINTS = 2.5            # points de notes à qualité maximale

OFFENSE_FOCUS: Dict[str, str] = {
    "run_inside": "Courses inside", "run_outside": "Courses outside", "pass_short": "Passes courtes", "pass_intermediate": "Passes intermédiaires",
    "pass_deep": "Passes longues", "beat_man": "Battre la man", "beat_zone": "Battre la zone", "protection": "Protection du QB",
}
DEFENSE_FOCUS: Dict[str, str] = {
    "stop_inside": "Stopper les courses inside", "stop_outside": "Stopper les courses outside", "cover_short": "Couvrir le court",
    "cover_intermediate": "Couvrir l'intermédiaire", "cover_deep": "Couvrir le profond", "pass_rush": "Pression sur le QB",
    "press_man": "Man coverage", "zone_discipline": "Discipline en zone",
}


@dataclass(frozen=True)
class Plan:
    offense: Tuple[str, ...] = ()
    defense: Tuple[str, ...] = ()
    quality_off: float = 1.0
    quality_def: float = 1.0
    weights: Dict[str, float] = field(default_factory=dict)      # poids de chaque focus (entraînements accumulés) ; absent = 1,0

    def to_dict(self):
        return {"offense": list(self.offense), "defense": list(self.defense), "weights": dict(self.weights)}

    def w(self, focus: str) -> float:
        return self.weights.get(focus, 1.0)


def quality(coach_value: float) -> float:
    """0,6 (coordinateur faible) à 1,0 (excellent) selon la note du coordinateur."""
    return max(0.6, min(1.0, 0.6 + 0.4 * (coach_value - 40.0) / 60.0))


def validate(offense, defense):
    off, dfn = tuple(offense or ()), tuple(defense or ())
    if len(off) > MAX_FOCUS or len(dfn) > MAX_FOCUS:
        raise ValueError(f"Au plus {MAX_FOCUS} focus par côté du ballon.")
    if len(set(off)) != len(off) or len(set(dfn)) != len(dfn):
        raise ValueError("Focus en double.")
    for f in off:
        if f not in OFFENSE_FOCUS:
            raise ValueError(f"Focus offensif inconnu : {f}")
    for f in dfn:
        if f not in DEFENSE_FOCUS:
            raise ValueError(f"Focus défensif inconnu : {f}")
    return off, dfn


def make_plan(offense, defense, oc_quality: float, dc_quality: float, weights: Optional[Dict[str, float]] = None) -> Plan:
    """`weights` (focus -> poids) vient de la semaine d'entraînement : il autorise plus de 2 focus par côté (voir week_focus)."""
    off, dfn = (tuple(offense or ()), tuple(defense or ())) if weights else validate(offense, defense)
    if weights:
        validate(off[:MAX_FOCUS], dfn[:MAX_FOCUS])
        for f in off + dfn:
            if f not in OFFENSE_FOCUS and f not in DEFENSE_FOCUS:
                raise ValueError(f"Focus inconnu : {f}")
    return Plan(off, dfn, quality(oc_quality), quality(dc_quality), dict(weights or {}))


# --- Semaine d'entraînement : le focus stratégique du lundi + un focus par jour (mercredi, jeudi, vendredi) et par côté s'accumulent
BASE_WEIGHT = 1.0             # un focus choisi (au meeting ou à l'entraînement) vaut un focus plein : multiplicateur x1,0
DAY_WEIGHT = 0.35             # chaque jour d'entraînement sur ce focus ajoute +0,35 au multiplicateur (1 jour : x1,35)
MAX_WEIGHT = 1.6
TRAINING_DAYS = ("wed", "thu", "fri")


def week_focus(monday_off, monday_def, training: List[Dict]) -> Tuple[Tuple[str, ...], Tuple[str, ...], Dict[str, float]]:
    """
    Combine le plan du lundi et les entraînements [{offense: focus|None, defense: focus|None}, ...] :
    renvoie (focus offensifs, focus défensifs, poids de chaque focus). Les jours répétés sur le même focus s'accumulent (plafonné).
    """
    weights: Dict[str, float] = {f: BASE_WEIGHT for f in list(monday_off or ()) + list(monday_def or ())}
    off, dfn = list(monday_off or ()), list(monday_def or ())
    for day in training or ():
        for side, table, bucket in (("offense", OFFENSE_FOCUS, off), ("defense", DEFENSE_FOCUS, dfn)):
            f = day.get(side)
            if not f:
                continue
            if f not in table:
                raise ValueError(f"Focus inconnu : {f}")
            weights[f] = weights.get(f, BASE_WEIGHT) + DAY_WEIGHT          # le premier jour donne x1,35 (base 1,0 + 0,35)
            if f not in bucket:
                bucket.append(f)
    return tuple(off), tuple(dfn), {k: round(min(MAX_WEIGHT, v), 2) for k, v in weights.items()}


def run_points(off: Optional[Plan], dfn: Optional[Plan], gap: str) -> Tuple[float, float]:
    """(points pour l'attaque, points pour la défense) sur une course inside / outside."""
    a = FOCUS_POINTS * off.quality_off * off.w(f"run_{gap}") if off and f"run_{gap}" in off.offense else 0.0
    d = FOCUS_POINTS * dfn.quality_def * dfn.w(f"stop_{gap}") if dfn and f"stop_{gap}" in dfn.defense else 0.0
    return a, d


def pass_points(off: Optional[Plan], dfn: Optional[Plan], depth: str, family: str) -> Tuple[float, float, float]:
    """(points attaque, points défense, points de pression) sur une passe de cette profondeur contre cette famille de couverture."""
    a = d = p = 0.0
    if off:
        q = FOCUS_POINTS * off.quality_off
        a += q * off.w(f"pass_{depth}") if f"pass_{depth}" in off.offense else 0.0
        a += 0.8 * q * off.w(f"beat_{family}") if f"beat_{family}" in off.offense else 0.0
        p -= 0.8 * q * off.w("protection") if "protection" in off.offense else 0.0
    if dfn:
        q = FOCUS_POINTS * dfn.quality_def
        d += q * dfn.w(f"cover_{depth}") if f"cover_{depth}" in dfn.defense else 0.0
        for fam, focus in (("man", "press_man"), ("zone", "zone_discipline")):
            if family == fam and focus in dfn.defense:
                d += 0.8 * q * dfn.w(focus)
        p += 0.8 * q * dfn.w("pass_rush") if "pass_rush" in dfn.defense else 0.0
    return a, d, p


def ai_plan(team, opponent_report: Optional[dict] = None) -> Plan:
    """Plan choisi par le staff IA : fidèle aux philosophies des coordinateurs, ajusté si on a un scouting de l'adversaire."""
    oc, dc = team.oc, team.dc
    off = []
    off.append("run_inside" if oc.run_pass < 45 else "pass_short" if oc.pass_depth < 45 else "pass_deep" if oc.pass_depth > 60 else "pass_intermediate")
    off.append("run_outside" if oc.run_pass < 35 else "protection" if oc.run_pass > 70 else "beat_zone" if oc.man_zone < 50 else "beat_man")
    dfn = ["pass_rush" if dc.blitz > 55 else "stop_inside" if oc.run_pass > 0 and dc.blitz < 35 else "cover_intermediate"]
    dfn.append("press_man" if dc.man_zone > 55 else "zone_discipline")
    rep = (opponent_report or {}).get("offense") if opponent_report else None
    if rep and rep.get("plays", 0) >= 60:
        dfn[0] = "stop_inside" if rep["pass_pct"] < 50 else "cover_short" if rep["pass_pct"] > 62 else dfn[0]
    return make_plan(off, dfn, oc.play_calling, dc.gameplanning)
