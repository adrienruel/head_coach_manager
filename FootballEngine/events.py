"""
Événements structurés produits par le moteur. Le moteur n'importe jamais de renderer : texte, 2D et 3D consomment ces objets.

Un PlayEvent décrit une action complète ; `reads` détaille les lectures du QB (une entrée par cible regardée) et `matchups`
les duels individuels qui ont décidé de l'action, de quoi animer les trajectoires plus tard sans relancer la simulation.
Positions : `yard_line` = yards parcourus depuis son propre en-but (0 à 100), l'en-but adverse est à 100.
"""
from dataclasses import asdict, dataclass, field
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
        return asdict(self)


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
        return asdict(self)
