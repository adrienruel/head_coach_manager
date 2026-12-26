"""
Événements structurés produits par le moteur. Le moteur n'importe jamais de renderer : texte, 2D et 3D consomment ces objets.

Un PlayEvent décrit une action complète ; `reads` détaille les lectures du QB (une entrée par cible regardée) et `matchups`
les duels individuels qui ont décidé de l'action, de quoi animer les trajectoires plus tard sans relancer la simulation.
Positions : `yard_line` = yards parcourus depuis son propre en-but (0 à 100), l'en-but adverse est à 100.
"""
import copy
from dataclasses import dataclass, field, fields, is_dataclass
from typing import Any, Dict, List, Optional


@dataclass
class Situation:
    quarter: int
    clock: int                  # secondes restantes dans le quart
    down: int
    distance: int
    yard_line: int
    offense: str
    defense: str
    score: Dict[str, int]

    def to_dict(self):
        return _plain(self)


def caught(e) -> bool:
    """Passe attrapée (action ou dict du journal) : complète, suivie d'un ballon perdu par le receveur, ou arrêtée dans son propre en-but (safety)."""
    kind, result = (e["type"], e["result"]) if isinstance(e, dict) else (e.type, e.result)
    return result == "complete" or kind == "pass" and result in ("fumble", "safety")


def fumble_roles(e):
    """(rôle de celui qui a perdu le ballon, rôle de celui qui l'a fait sauter) dans `players` : receveur après une réception, QB sur un sack, sinon le coureur."""
    kind = e["type"] if isinstance(e, dict) else e.type
    return {"pass": ("target", "tackler"), "sack": ("qb", "defender"), "kickoff": ("returner", "tackler"), "punt": ("returner", "tackler")}.get(kind, ("carrier", "tackler"))


def giveaways(events, team) -> int:
    """Ballons perdus par `team` : interceptions, fumbles, et ceux des retours de coup de pied (l'attaque de l'action est alors l'autre équipe)."""
    get = (lambda e, k: e.get(k) or ()) if events and isinstance(events[0], dict) else getattr          # les journaux enregistrés laissent de côté les champs vides
    own = lambda e: get(e, "situation")["offense"] if isinstance(get(e, "situation"), dict) else get(e, "situation").offense      # noqa: E731
    return sum(bool(get(e, "turnover")) and "turnover_on_downs" not in get(e, "flags") and get(e, "type") in ("run", "pass", "sack") and own(e) == team
               or "return_fumble" in get(e, "flags") and (dict(get(e, "matchups") or {}).get("fumble") or {}).get("lost_by") == team for e in events)


@dataclass
class PlayEvent:
    play_id: int
    type: str                                   # run, pass, sack, punt, field_goal, kickoff, kneel, spike, penalty, extra_point, two_point
    situation: Situation                        # situation AVANT l'action
    offense_call: Dict[str, Any] = field(default_factory=dict)      # personnel, play, tag
    defense_call: Dict[str, Any] = field(default_factory=dict)      # personnel, coverage, blitz, tags
    players: Dict[str, Dict[str, str]] = field(default_factory=dict)  # rôle -> {id, name, position}
    result: str = ""                            # complete, incomplete, interception, sack, rush, fumble, good, missed, touchback...
    yards: int = 0
    first_down: bool = False
    touchdown: bool = False
    turnover: bool = False
    points: int = 0
    seconds: int = 0                            # temps écoulé pendant l'action
    flags: List[str] = field(default_factory=list)   # pressure, qb_misread, explosive, broken_tackle, penalty_declined ...
    reads: List[Dict[str, Any]] = field(default_factory=list)
    on_field: Dict[str, List[str]] = field(default_factory=dict)       # identifiants des joueurs sur le terrain (attaque / défense)
    matchups: Dict[str, Any] = field(default_factory=dict)             # écarts clés et « duels » individuels (bloqueur / rusher, receveur / défenseur)
    score_after: Dict[str, int] = field(default_factory=dict)
    next_situation: Optional[Situation] = None
    trace: Optional[Dict[str, Any]] = None      # moteur 2D : positions par pas de 0,1 s (FootballEngine.sim2d.Recorder) ; None sinon
    timing: Optional[Dict[str, Any]] = None     # horloge réelle (FootballEngine.gameclock) : horloges avant l'avant-snap, au snap et à la fin ; None sinon

    def to_dict(self):
        return _plain(self)


_SIMPLE = frozenset((str, int, float, bool, type(None)))
_FIELDS: Dict[type, tuple] = {}


def _plain(x):
    """Comme dataclasses.asdict (copie complète en dicts et listes), sans repasser par le module à chaque valeur : trois fois plus rapide sur un journal de match."""
    t = type(x)
    if t in _SIMPLE:
        return x
    if t is dict:
        return {k: _plain(v) for k, v in x.items()}
    if t is list:
        return [_plain(v) for v in x]
    if t is tuple:
        return tuple([_plain(v) for v in x])
    if is_dataclass(t):
        names = _FIELDS.get(t)
        if names is None:
            names = _FIELDS[t] = tuple(f.name for f in fields(t))
        return {n: _plain(getattr(x, n)) for n in names}
    return copy.deepcopy(x)
