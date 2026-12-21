"""
Football de situation : ligne de but, courte distance, 3e essai (long ou moyen), zone rouge, 2-minute offense, 5-minute offense.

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

SITUATIONS = ("goal_line", "short_yardage", "third_long", "third_down", "red_zone", "two_minute", "five_minute")       # ordre de priorité quand une action relève de plusieurs situations
LABELS = {"goal_line": "Goal line", "short_yardage": "Short yardage", "third_long": "3rd/4th and long", "third_down": "3rd/4th and medium", "red_zone": "Red zone",
          "two_minute": "2-minute offense", "five_minute": "5-minute offense"}
GOAL_LINE_FROM = 97           # à 3 yards de l'en-but ou moins
LONG_FROM = 7                 # 3e essai (ou plus) à 7 yards ou plus : « long »
SHORT_TO = 2
SIDES = ("offense", "defense")

READY_REF = 75.0              # préparation d'une équipe IA qui donne 10 % de son temps (comme les équipes spéciales) : aucun effet
READY_SLOPE = 1.0             # points par tranche de 10 points de préparation de l'équipe au-dessus de READY_REF
MASTERY_REF = 45.0            # maîtrise de référence des joueurs dans une situation (maîtrise par défaut d'un joueur de quelques saisons)
MASTERY_SLOPE = 1.0           # points par tranche de 10 points de maîtrise moyenne des joueurs sur le terrain
COACH_SLOPE = 0.5             # points par tranche de 10 points du coordinateur au-dessus de 70
MAX_POINTS = 4.0
WEIGHT = {"goal_line": 1.0, "short_yardage": 1.0, "third_long": 1.0, "third_down": 1.0, "red_zone": 1.0, "two_minute": 0.8, "five_minute": 0.8}
# priorité de la semaine : la situation travaillée en premier (les autres un peu moins) ; effet sur ce match, et sur l'apprentissage des joueurs
FOCUS_BONUS, FOCUS_COST = 1.5, 0.5
# réussite d'une action (1er essai ou touchdown) dans chaque situation, moyenne de la ligue (moteur abstrait) : référence du conseil du staff, mesurée sur 19 saisons
# simulées par le health check (22/12) ; « third_long » et « third_down » comptent aussi les 4es essais tentés à 7 yards et plus / 3 à 6 yards, d'où un taux plus haut qu'un
# 3e essai seul. Repère NFL (Football Perspective, passes au 3e essai, 1997-2017) : 36 % de premiers downs à 5-10 yards, 44 % à 4 yards, 40 % à 5 yards ; le moteur en passe donne
# 48 % / 38 % / environ 34 % (300 matchs), et 40,4 % de 3es essais convertis au total (NFL 38-42 %) : le moteur est dans la fourchette, donc la moyenne de la ligue simulée sert de référence.
# Sans source NFL pour goal_line, short_yardage, red_zone, two_minute et five_minute (le 5-minute offense cherche l'horloge, pas le premier down) : mesure du moteur seulement.
LEAGUE_SUCCESS = {"goal_line": 0.55, "short_yardage": 0.68, "third_long": 0.22, "third_down": 0.51, "red_zone": 0.30, "two_minute": 0.29, "five_minute": 0.25}


def classify(down: int, distance: int, yard_line: int, quarter: int, clock: int, mode: Optional[str] = None) -> Optional[str]:
    """
    Situation d'une action (None : jeu courant). yard_line : yards parcourus depuis son en-but ; clock : secondes restantes dans le quart ; mode : mode d'horloge de
    l'attaque (« hurry » = 2-minute offense, « milk » = 5-minute offense : des appellations, pas l'horloge ; voir ai.clock_mode). Sans mode, la 2-minute offense est
    la fin de mi-temps (2 dernières minutes des 2e et 4e quarts).
    """
    if yard_line >= GOAL_LINE_FROM:
        return "goal_line"
    if down >= 3 and distance <= SHORT_TO:
        return "short_yardage"
    if down >= 3 and distance >= LONG_FROM:
        return "third_long"
    if down >= 3:
        return "third_down"
    if yard_line >= 80:
        return "red_zone"
    if mode == "hurry" or (mode is None and quarter in (2, 4) and clock <= 120):
        return "two_minute"
    if mode == "milk":
        return "five_minute"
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
    """Part du temps de situation donnée à chaque situation à l'entraînement : x2 pour la priorité, un peu moins pour les autres (même total)."""
    if not focus or focus not in SITUATIONS:
        return 1.0
    n = len(SITUATIONS)
    return 2.0 if focus == situation else (n - 2.0) / (n - 1.0)
