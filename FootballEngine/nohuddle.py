"""
No huddle : des jeux travaillés pour être joués sans huddle (spec : Specs/spec_no_huddle.md).

- Chaque joueur a une maîtrise « en no huddle » de chaque jeu (clé `nh:<jeu>` du fichier de maîtrise, comme les motions).
- L'OC a un paquet limité de jeux no huddle (taille selon son play-calling et son quarterback). Hors du paquet, ou mal travaillé, le jeu s'exécute mal.
- Au match : 2-minute drill (« hurry ») = toujours no huddle ; sinon l'OC y va selon son tempo. Jamais en 5-minute offense (« milk » : on use l'horloge).
  Personnel figé des deux côtés (pas de substitution), pas d'audible défensif, horloge plus rapide.
- Le scouting des jeux appelés en 2-minute / 5-minute offense est dans ai.Tendencies (special) et season_tendencies.
"""
import random
from typing import Dict, List, Optional

from FootballEngine import knowledge as KN
from FootballEngine import schemes as SCH
from FootballEngine.playbook import PASS_CONCEPTS, RUN_PLAYS

PREFIX = "nh:"
SIT_NAMES = {"hurry": "two_minute", "milk": "five_minute"}       # mode d'horloge -> situation de scouting
BASE_SIZE, SIZE_PER_15, MAX_SIZE = 6, 1, 14
PLAY_WEIGHT = 0.4                  # part de la maîtrise du jeu normal ; le reste vient de la maîtrise en no huddle
OFF_PACKAGE_FLOOR = 20.0           # maîtrise « en no huddle » d'un jeu hors paquet : personne ne l'a répété
CAP_ON_PLAY = 8.0                  # la maîtrise en no huddle ne dépasse pas celle du jeu normal de plus de ce nombre de points (on ne signale que ce qu'on sait déjà)
RUNOFF_GAIN = 9                    # secondes gagnées par jeu hors 2-minute drill
BASE_RATE, TEMPO_SLOPE, MAX_RATE = 0.0, 0.0030, 0.30   # part des jeux en no huddle d'une attaque rapide (hors 2-minute drill)
BASIC = ("short", "intermediate", "deep")      # les passes génériques (une profondeur, sans concept nommé) sont toujours dans le paquet
BASE_RUNS = ("inside_left", "inside_center", "inside_right", "outside_left", "outside_right", "draw", "stretch_left", "stretch_right", "counter_left", "counter_right")
SCHEME_NH = {"Air Raid": 1.5, "West Coast": 1.2, "Option / RPO": 1.5, "Wide Zone": 1.0, "Air Coryell": 1.1, "Erhardt-Perkins": 1.0, "Power Run": 0.5, "Run n Shoot": 1.2}


def key(play: str) -> str:
    return f"{PREFIX}{play}"


def package_size(play_calling: float, scheme_name: str = "") -> int:
    mult = SCHEME_NH.get(next((n for n in SCHEME_NH if scheme_name and scheme_name.startswith(n)), ""), 1.0)
    n = BASE_SIZE + SIZE_PER_15 * int(max(0.0, play_calling - 40.0) / 15.0)
    return max(3, min(MAX_SIZE, int(round(n * mult))))


def default_package(team, know=None) -> List[str]:
    """Paquet no huddle de l'attaque : les jeux les plus utiles du schéma (poids du schéma, rapidité, ce que les joueurs maîtrisent). `team.nh_package` l'impose."""
    forced = getattr(team, "nh_package", None)
    if forced:
        return list(forced)
    if getattr(team.oc, "design", None):
        from FootballEngine import coach_book
        scheme = coach_book.offense(team.oc)
    else:
        scheme = SCH.offense_scheme(team.oc.scheme)
    rows = []
    for table, key_, plays in (("concepts", "concepts", PASS_CONCEPTS), ("runs", "runs", RUN_PLAYS)):
        for pid, p in plays.items():
            if getattr(p, "trick", False) or getattr(p, "option", False) or getattr(p, "carrier", "RB") != "RB" or getattr(p, "rpo", "") or getattr(p, "play_action", False) or pid in BASIC:
                continue
            quick = 1.3 if (key_ == "concepts" and p.depth == "short") else 1.0
            m = know(pid) if know else None
            rows.append((key_, SCH.play_weight(scheme, key_, pid) * quick * (3.0 if pid in BASE_RUNS else 1.0) * (0.4 if getattr(p, "air_scale", 1.0) < 1.0 else 1.0) * (1.0 + 0.012 * ((m if m is not None else 66.0) - 66.0)), pid))
    n = package_size(team.oc.play_calling, team.oc.scheme)
    n_pass = (n * 3 + 4) // 5                                           # 60 % de passes, 40 % de courses
    out = list(BASIC)
    for kind, count in (("concepts", n_pass), ("runs", n - n_pass)):
        part = sorted((r for r in rows if r[0] == kind), key=lambda r: (-r[1], r[2]))
        out += [r[2] for r in part[:count]]
    return out


def rate(oc_tempo: float, scheme_name: str = "") -> float:
    """Part des jeux hors 2-minute drill où l'OC passe en no huddle."""
    mult = SCHEME_NH.get(next((n for n in SCHEME_NH if scheme_name and scheme_name.startswith(n)), ""), 1.0)
    return max(0.0, min(MAX_RATE, (BASE_RATE + TEMPO_SLOPE * (oc_tempo - 50.0)) * mult)) if oc_tempo > 50 else 0.0


def wants(key_: str, oc_tempo: float, scheme_name: str, mode: Optional[str], quarter: int) -> bool:
    """Le jeu se joue-t-il en no huddle ? Tirage déterministe (clé du jeu), sans toucher au hasard du match."""
    if mode == "hurry":
        return True
    if mode == "milk":
        return False
    return random.Random(f"{key_}|nohuddle").random() < rate(oc_tempo, scheme_name)


def blended_mastery(play_mastery: float, nh_mastery: Optional[float], in_package: bool) -> float:
    """Maîtrise d'un joueur pour un jeu appelé en no huddle : un peu du jeu normal, surtout ce qu'il a répété en no huddle (plafonné par le jeu normal)."""
    nh = (nh_mastery if nh_mastery is not None else OFF_PACKAGE_FLOOR) if in_package else min(nh_mastery if nh_mastery is not None else OFF_PACKAGE_FLOOR, OFF_PACKAGE_FLOOR)
    nh = min(nh, play_mastery + CAP_ON_PLAY)
    return PLAY_WEIGHT * play_mastery + (1.0 - PLAY_WEIGHT) * nh


def mastery(player, play: str, in_package: bool) -> float:
    return blended_mastery(KN.mastery_of(player, play), KN.own_mastery(player, key(play)), in_package)
