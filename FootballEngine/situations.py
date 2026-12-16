"""
Football de situation : 3e essai, courte distance / ligne de but, zone rouge, 2 minutes.

Chaque action est rangée dans une situation (au plus une, par priorité). Dans cette situation, chaque côté du ballon a une préparation :
    - la préparation de l'équipe (Teams/situational_readiness.csv, 0-100, par équipe et par côté), qui monte avec la part du temps
      d'entraînement donnée au football de situation (Game/training.py : sit_share, 0 / 10 / 20 %) et le coordinateur du côté ;
    - la maîtrise des joueurs sur le terrain (clé « sit:<situation> » du fichier de maîtrise, comme les jeux du playbook) : elle monte à
      l'entraînement et avec les actions jouées dans la situation, s'oublie en partie à l'intersaison et en changeant d'équipe ;
    - l'exécution du coordinateur (play-calling de l'OC, gameplanning du DC).
Les points de préparation de l'attaque s'ajoutent à son contexte, ceux de la défense au sien : à préparation égale, rien ne change ; une équipe
mieux préparée prend l'avantage dans la situation. La mentalité de 3e essai de toutes les défenses reste à part (gameplan.third_down_points).
"""
from typing import Iterable, Optional

from FootballEngine import knowledge as KN

SITUATIONS = ("short_yardage", "third_down", "red_zone", "two_minute")       # ordre de priorité quand une action relève de plusieurs situations
LABELS = {"short_yardage": "Short yardage / goal line", "third_down": "Third down", "red_zone": "Red zone", "two_minute": "Two-minute"}
SIDES = ("offense", "defense")

READY_REF = 75.0              # préparation d'une équipe IA qui donne 10 % de son temps (comme les équipes spéciales) : aucun effet
READY_SLOPE = 1.0             # points par tranche de 10 points de préparation de l'équipe au-dessus de READY_REF
MASTERY_REF = 45.0            # maîtrise de référence des joueurs dans une situation (maîtrise par défaut d'un joueur de quelques saisons)
MASTERY_SLOPE = 1.0           # points par tranche de 10 points de maîtrise moyenne des joueurs sur le terrain
COACH_SLOPE = 0.5             # points par tranche de 10 points du coordinateur au-dessus de 70
MAX_POINTS = 4.0
WEIGHT = {"short_yardage": 1.0, "third_down": 1.0, "red_zone": 1.0, "two_minute": 0.8}
# priorité de la semaine : la situation travaillée en premier (les autres un peu moins) ; effet sur ce match, et sur l'apprentissage des joueurs
FOCUS_BONUS, FOCUS_COST = 1.5, 0.5
# réussite d'une action (1er essai ou touchdown) dans chaque situation, moyenne de la ligue (moteur abstrait) : référence du conseil du staff
LEAGUE_SUCCESS = {"short_yardage": 0.65, "third_down": 0.37, "red_zone": 0.335, "two_minute": 0.32}


def classify(down: int, distance: int, yard_line: int, quarter: int, clock: int) -> Optional[str]:
    """Situation d'une action (None : jeu courant). yard_line : yards parcourus depuis son en-but ; clock : secondes restantes dans le quart."""
    if (down >= 3 and distance <= 2) or yard_line >= 98:
        return "short_yardage"
    if down >= 3:
        return "third_down"
    if yard_line >= 80:
        return "red_zone"
    if quarter in (2, 4) and clock <= 120:
        return "two_minute"
    return None


def key(situation: str) -> str:
    """Clé de maîtrise d'un joueur dans le fichier du playbook (Players/playbook_mastery.csv)."""
    return f"sit:{situation}"


def team_readiness(team, side: str) -> float:
    return float((getattr(team, "sit_ready", None) or {}).get(side, READY_REF))


def mastery_on_field(players: Iterable, situation: str) -> float:
    k = key(situation)
    vals = [KN.own_mastery(p, k) for p in players]
    return sum(vals) / len(vals) if vals else MASTERY_REF


def points(team, side: str, situation: Optional[str], players: Iterable, coordinator: float) -> float:
    """Points de préparation d'un côté du ballon dans la situation (0 hors situation)."""
    if situation is None:
        return 0.0
    raw = (READY_SLOPE * (team_readiness(team, side) - READY_REF) / 10.0
           + MASTERY_SLOPE * (mastery_on_field(players, situation) - MASTERY_REF) / 10.0
           + COACH_SLOPE * (coordinator - 70.0) / 10.0
           + focus_points(team, situation))
    return max(-MAX_POINTS, min(MAX_POINTS, WEIGHT.get(situation, 1.0) * raw))


def focus_points(team, situation: str) -> float:
    """Priorité de la semaine (TeamSheet.sit_focus) : bonus dans la situation travaillée, léger manque dans les autres ; rien sans priorité."""
    focus = getattr(team, "sit_focus", None)
    if not focus:
        return 0.0
    return FOCUS_BONUS if focus == situation else -FOCUS_COST


def learning_weight(focus: Optional[str], situation: str) -> float:
    """Part du temps de situation donnée à chaque situation à l'entraînement : x2 pour la priorité, x2/3 pour les trois autres (même total)."""
    if not focus or focus not in SITUATIONS:
        return 1.0
    return 2.0 if focus == situation else 2.0 / 3.0
