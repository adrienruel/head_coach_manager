"""
Résolution des actions. Tout se calcule en « points de notes » (échelle ~0-100) : écarts entre joueurs, adéquation jeu / couverture,
tags, coachs, puis un aléatoire. Les constantes d'équilibrage sont dans Tuning (réglées par FootballEngine.balance).
"""
import json
import math
import os
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from FootballEngine import knowledge as KN
from FootballEngine import playbook as PB
from FootballEngine import rotation
from FootballEngine import target_share as TS
from Players import roles
from FootballEngine.playbook import (FORMATIONS, PRESS_DEPTH, Blitz, Coverage, DefPersonnel,
                                     OffPersonnel, PassConcept, RunPlay,
                                     defense_tag_points, formation_cover_points, run_bonus)
from FootballEngine.roster import Player, TeamSheet


BLITZ_PROTECT_BONUS, BLITZ_PROTECT_OPENNESS_COST = 9.0, 2.5          # protection maximale : points gagnés à la protection, points d'ouverture perdus (calés sur le 2D : elle vaut le coup contre un blitz, presque rien sinon)


class Tuning:
    # --- course
    RUN_CENTER = 1.0          # recentrage de l'écart moyen d'une course (compense RUNNER_WEIGHT : le porteur moyen est 2 points sous le tackling moyen)
    QB_RUN_BASE, QB_RUN_SLOPE, QB_RUN_REF = 50.75, 2.0, 62.0      # le QB qui court : valeur d'un QB moyen, pente sur ses jambes, jambes d'un QB moyen (voir qb_runner)
    RUNNER_WEIGHT = 0.47       # poids du porteur contre le tackling dans l'écart d'une course (aligné sur le 2D : +10 au RB = +0,5 yard par course)
    RUN_MEAN, RUN_SLOPE, RUN_SD = 4.68, 0.130, 2.85
    STUFF_BASE, STUFF_SLOPE = 0.074, -0.0089
    EXPLOSIVE_BASE, EXPLOSIVE_OUTSIDE = 0.016, 1.83      # part des courses qui passent le deuxième rideau (dehors : plus souvent) ; recalé sur le 2D le 24 déc. (0,076 : 1,8 % de courses de 20 yards et plus, le 2D 1,0 %) ; baissé le 29 déc. avec le recalage des courses
    FUMBLE_RATE = 0.013                      # ballon lâché par course ; la défense en récupère 6 sur 10 (KEPT_SHARE), soit 0,8 % de ballons perdus
    CATCH_FUMBLE_RATE = 0.0051               # ... par un receveur plaqué (0,5 % de perdus)
    RETURN_FUMBLE_RATE = 0.0098              # ... par un retourneur (0,8 % de perdus)
    SACK_FUMBLE_RATE = 0.144                 # ... par un QB sacké (6,5 % de perdus), pour les deux moteurs
    # --- protection / pression : chaque rusher affronte un bloqueur ; la pression arrive dès qu'un duel est perdu à temps
    PRESS_CENTER = 0.0
    PAIR_BASE, PAIR_SLOPE = 0.0856, 0.0025
    UNBLOCKED_VALUE = 74.0             # valeur de blocage face à un rusher que personne ne prend (blitz)
    PICKED_UP_VALUE = 100.0            # RB / TE restés bloquer (blitz_beater)
    DEPTH_TIME = {"short": 0.7, "intermediate": 1.38, "deep": 1.65}
    SACK_BASE, SACK_SLOPE = 0.22, 0.002    # chance qu'une pression devienne un sack : la pente sur l'avantage du rusher est faible, sinon les vedettes les concentrent
    AWAY_BASE, AWAY_AWARE, AWAY_DOMINANT, AWAY_FROM, AWAY_MAX = 0.015, 0.005, 0.002, 8.0, 0.35       # jeter le ballon sous pression : de base, par point d'awareness au-dessus de 75, par point d'avantage du rusher au-dessus de AWAY_FROM, plafond
    BLITZER_SHARE = 2.0          # un blitzer arrive libre (non bloqué ou aidé) : il finit plus souvent le sack qu'un rusher de la ligne ; mesuré : 85 % DL / 15 % LB (NFL ~80-85 / 12-15)
    SPRINT_PRESS, SPRINT_OPEN = 0.35, 9.0     # sprint out : part de la pression qui reste, points d'ouverture perdus (calé sur le 2D)
    SACKER_SPREAD = 0.0          # exposant sur la chance de gagner son duel pour désigner le sacker (0 : le sack revient à un rusher au hasard parmi ceux qui rushent ; mesuré : leader ~21 sacks, 10e ~15,5 par saison, NFL 15-22)
    # --- plan contre un rusher dominant : l'attaque aide son bloqueur (double team) ou protège au maximum (RB et TE restent bloquer)
    STAR_HELP_EDGE, STAR_MAX_EDGE = 15.0, 35.0    # avantage du meilleur rusher sur son bloqueur (points) qui déclenche l'aide / la protection maximale
    STAR_HELP_BONUS, STAR_MAX_BONUS = 7.0, 13.0   # points de blocage ajoutés face à lui
    STAR_RECOGNITION = (0.60, 0.02, 0.25, 0.95)   # probabilité de réagir : base, par point de qualité du coordinateur, plancher, plafond
    SCRAMBLE_BASE, SCRAMBLE_SPEED, SCRAMBLE_MAX = 0.08, 0.0127, 0.55     # pression sans sack : le QB part en courant ; base (vitesse 75), par point de vitesse, plafond. Calé sur le 2D : 0 / 1 / 6 / 8 % des passes (QB lent / moyen / rapide / d'élite)
    SCRAMBLE_YDS, SCRAMBLE_LEGS = 1.9, 0.215      # yards d'un scramble (jambes 70), par point de jambes : 4 / 6 / 7 (moyen / rapide / d'élite), comme le 2D
    QB_LEGS = 2.25             # ... et de ses jambes : sacks évités, départs en scramble
    QB_SHIFT = -1.5            # recentrage : le titulaire moyen des effectifs de départ est sous QB_REF ; un poids plus faible améliorait toute la ligue (70 % de passes complétées en 2D)
    QB_LEVERAGE = 2.0          # ... de sa précision, de son bras et de sa lecture ; à 1,0 la note du QB n'expliquait presque plus son rating (corrélation 0,41 contre 0,56)
    SAFE_MIN, SAFE_AWAY = -6.0, 0.04
    NO_TARGET_AWAY = 0.08       # sous pression et personne d'ouvert : part des passes jetées dans le vide (0,22 : 9,8 % des tentatives, contre 7 % dans le 2D et 3 à 4 % en NFL)
    # --- passe
    COMP_BASE = {"short": 0.86, "intermediate": 0.90, "deep": 0.70}      # alignés sur le 2D (étape 2 de todo_3D.md : 2D = référence ; complétion par profondeur du 2D : 79 / 67 / 46 %)      # recalé : ~66 % de passes complétées (NFL ~65 %)
    COMP_OPEN_SLOPE, COMP_ACC_SLOPE, COMP_PRESSURE = 0.0061, 0.0052, 0.10       # précision du QB : 0,009 donnait 80 % et plus aux meilleurs
    COMP_AWARE_SLOPE, COMP_AWARE_CENTER = 0.0028, 83.5      # il lance au bon moment dans la fenêtre qu'il a vue : part de l'awareness dans la réussite, recalée sur le 2D
    COMP_ACC_CENTER = 86.9          # précision moyenne de référence : recentrée quand la pente a monté (0,006 -> 0,009, le QB pèse ~2,5), pour que la complétion moyenne de la ligue ne bouge pas
    AIR = {"short": (3.6, 2.4, -2, 11), "intermediate": (10.8, 3.2, 5, 20), "deep": (18.5, 6.0, 10, 45)}
    YAC = {"short": 6.0, "intermediate": 1.75, "deep": 5.5}          # couverture à égalité (0 d'ouverture) ; voir YAC_OPEN
    INT_BASE, INT_OPEN_SLOPE, INT_PRESSURE = 0.055, 0.0004, 0.02    # recalé (23 déc., health check : 0,49 interception par équipe et par match sur les 5 dernières saisons, NFL ~0,75) ; le reste vient de la conscience tactique et de la précision du QB
    COMP_CONTEXT = 0.5          # part des points de contexte qui compte pour la complétion
    INT_CONTEXT = 0.0           # part des points de contexte qui compte pour les interceptions (le 2D n'en montre presque pas)
    INT_OPEN_FLOOR = -12.0      # au-delà, un receveur encore mieux fermé n'augmente plus le risque : les corners d'élite finissaient à 15-20 interceptions
    READ_SLOPE = 0.0145         # chance de bien lire la défense par point de lecture (awareness + maîtrise du jeu) ; 0,588 pour une lecture de 78 (la moyenne des QB titulaires)
    READ_EDGE, READ_P_REF = 1.5, 0.62     # lecture de la défense : un QB qui a bien lu le jeu trouve une fenêtre plus ouverte que celle qu'il a, un QB qui s'est trompé lance dans une défense qu'il n'a pas vue ; écart en points d'ouverture, centré sur la lecture moyenne de la ligue (READ_P_REF : part des jeux bien lus) pour que la moyenne ne bouge pas
    INT_FLOOR = 0.05             # chance minimale d'interception d'un ballon non capté (0,004 : un QB au jeu court finissait à 1 interception en 587 passes)
    INT_FLOOR_OPEN = 8.0        # ... qui disparaît quand le receveur est largement démarqué
    INT_FLOOR_AWARE = 0.04       # ... et selon la lucidité du QB : moins pour un bon, plus pour un faible
    INT_AWARE, INT_ACC = 0.00003, 0.0004      # par point de conscience tactique sous 80 / de précision sous 85
    INT_DEPTH = {"short": 0.55, "intermediate": 0.8, "deep": 1.05}     # une passe profonde ratée est plus souvent interceptée
    DPI_RATE = {"short": 0.01, "intermediate": 0.03, "deep": 0.07}
    OPEN_NOISE = 5.0
    # --- profil du receveur : la distance de la passe dépend de qui la reçoit (WR). Un sprinteur, surtout plus rapide que précis dans ses tracés, va chercher
    # le ballon plus loin ; un technicien reste plus court et plus sûr. RB : après réception, ils gagnaient autant que des receveurs.
    WR_AIR, WR_AIR_SPEED, WR_AIR_STYLE, WR_AIR_CATCH = 0.23, 0.016, 0.006, 0.08      # de base, par point de vitesse, par point de (vitesse - tracé), complétion perdue pour +100 %
    RR_COMP = 0.0015                         # route running : la séparation à la cassure, en complétion par point (mesurée sur le 2D, où elle se joue sur le terrain)
    WR_SPEED_REF, WR_STYLE_REF = 89.5, 12.0
    YAC_SHAPE = 0.75           # forme de la loi gamma des yards après réception (1 : exponentielle ; plus petit : plus de petits gains et une queue plus lourde)
    RB_YAC = 0.45
    # --- option : le QB lit le défenseur de l'ailier ; bonne lecture / mauvaise lecture (points d'écart de la course)
    OPTION_RIGHT, OPTION_WRONG = 8.0, -14.0
    # --- accord avec le moteur 2D (référence) quand les effectifs s'écartent de la moyenne : réglés par FootballEngine/fit_abstract.py, moteur abstrait seulement
    RUSH_SCALE, BLOCK_SCALE, BLOCK_REF = 0.83, 1.41, 85.0      # poids du rusher et du bloqueur dans leur duel
    REC_SCALE, COV_SCALE = 0.95, 1.17           # poids du receveur et du défenseur sur l'ouverture
    COMP_OPEN_HIGH = 0.37                      # au-dessus de 0 d'ouverture, chaque point compte moins pour la complétion (le ballon est déjà attrapé)...
    YAC_OPEN, YAC_OPEN_MAX = 0.0765, 12.0        # ... mais de plus en plus pour les yards après réception : une couverture battue, c'est un long gain
    RUN_DB, RUN_BIG_EDGE, RUN_BIG_MEAN = 0.12, 0.06, 4.2      # longues courses (longueur moyenne au-delà de 6 yards : 5,4 donnait trop de courses de 20+ face au 2D) : la dernière ligne (CB, S) les arrête, un front dominé les ouvre
    PASS_FIT: Dict[str, Tuple[float, ...]] = {}               # rempli par abstract_fit.json ; concept -> (complétion en plus, multiplicateur des yards après réception, sensibilité de ces yards à la couverture battue, multiplicateurs des interceptions et de la pression)
    # en match (tags, motions, formations, situation), le 2D gagne plus sur les passes courtes et moins sur les écrans qu'au banc d'essai qui sert au calage : yards après réception
    MATCH_COMP, MATCH_SACK, MATCH_INT = 0.025, 0.07, 0.88         # écart entre le banc de calage et un vrai match : passes complétées, sacks sous pression, interceptions (réglés sur le 2D, 144 matchs du preset, 31 déc.)
    MATCH_YAC = {"short": 1.26, "intermediate": 1.22, "deep": 1.12, "screen": 1.02}          # yards après la prise en match, par profondeur : 2D = référence (mesuré sur 250 matchs, yards par passe complétée)
    MATCH_BLITZ = 6.0           # le blitz coûtait 0,65 yard par passe à la défense en rapide et lui en rapportait 0,3 en 2D : les coachs qui blitzent perdaient toutes leurs saisons (31 déc.)
    MATCH_COV: Dict[str, float] = {"cover_3": 1.0, "cover_4": 2.5, "cover_6": -2.5, "cover_2": -0.5, "man": -3.0, "two_man": -0.5}      # idem par couverture (points de duel pour la défense), même mesure
    MATCH_RUN_DEF = 0.7         # écart entre le banc de calage et un vrai match, en points de défense pour l'abstrait : réglé pour qu'il donne les yards par course du 2D en match (4,4 ; 29 déc.)
    SCREEN_BLITZ_YAC = 0.30          # écran contre un gros blitz : yards après la prise en plus, par rusher au-delà du premier (2D = référence : +2,2 yards contre « Everyone »)
    RUN_FIT: Dict[str, Tuple[float, float]] = {}              # course -> (yards en plus quand elle passe la ligne, multiplicateur des longues courses)
    # --- coachs : points par écart de 10 pts de qualité (par rapport à 70)
    COACH_POINTS = 0.42
    # --- zone rouge : moins de terrain à défendre, la défense se resserre (points perdus sur la ligne de but, dégressif jusqu'au 20 adverse)
    RZ_START = 20
    RZ_PASS, RZ_RUN = 22.0, 10.0
    RZ_MATCH = 1.50              # moteur rapide : la défense s'y resserre un peu plus, pour les mêmes touchdowns à la passe qu'en 2D


def _load_fit(path=os.path.join(os.path.dirname(os.path.abspath(__file__)), "abstract_fit.json")):
    """Réglages par jeu du moteur abstrait, écrits par fit_abstract.py (fichier absent : aucun réglage par jeu)."""
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        Tuning.PASS_FIT = {k: tuple(v) for k, v in d["pass"].items()}
        Tuning.RUN_FIT = {k: tuple(v) for k, v in d["run"].items()}


_load_fit()


def red_zone_squeeze(yards_to_goal) -> float:
    """0 hors de la zone rouge, 1 sur la ligne de but."""
    if yards_to_goal is None:
        return 0.0
    return clip((Tuning.RZ_START - yards_to_goal) / Tuning.RZ_START, 0.0, 1.0)


def clip(x, lo, hi):
    return lo if x < lo else hi if x > hi else x


def coach_points(quality: float) -> float:
    return Tuning.COACH_POINTS * (quality - 70.0) / 10.0


DC_COACH_MULT = 1.0               # le coordinateur défensif pesait environ 2,6 fois moins que l'offensif (qui choisit aussi ses concepts contre la couverture attendue) : multiplicateur de son poids


def dc_points(quality: float) -> float:
    return DC_COACH_MULT * coach_points(quality)


RECEIVER_WEIGHT = 0.6              # poids de la qualité d'un WR ou d'un TE sur l'ouverture, autour du titulaire moyen (2,0 : de bons receveurs donnaient 130 de rating à un QB moyen)
RECEIVER_REF, RECEIVER_LEVEL = 87.3, 88.0      # titulaire moyen de la ligue (WR 1 à 3, TE 1) et sa valeur face aux défenseurs : la moyenne de la ligue ne dépend pas du poids
BACK_WEIGHT = 2.0                  # RB et autres : loin sous les receveurs, ils gardent leur poids autour de COVERAGE_REF
COVERAGE_WEIGHT, COVERAGE_REF = 1.5, 85.0     # poids de la qualité du défenseur sur l'ouverture d'un receveur, autour du niveau moyen de la ligue (CB et S pesaient trop peu : +5 de note = +1 point par match)
DL_RUSH_WEIGHT, RUSH_REF = 1.3, 85.0       # poids de la qualité du rusher dans le duel contre son bloqueur (autour du niveau moyen d'un DL de la ligue : 85)
DL_ELITE_FROM, DL_ELITE_SLOPE = 86.0, 1.5               # au-dessus de ce niveau (le top 10 % des rushers) le poids remonte : les vedettes gardent leur impact, l'écart entre équipes ordinaires est réduit (sacks par équipe : écart-type 0,9 -> 0,65)


def receiver_value(player, skill: float) -> float:
    """Valeur d'un receveur face à celui qui le couvre (partagée avec le moteur 2D)."""
    if player is not None and player.position in ("WR", "TE"):
        return RECEIVER_LEVEL + RECEIVER_WEIGHT * (skill - RECEIVER_REF)
    return COVERAGE_REF + BACK_WEIGHT * (skill - COVERAGE_REF)


def rush_value(x):
    """Valeur de rush d'un défenseur dans son duel contre un bloqueur (partagée avec le moteur 2D)."""
    return RUSH_REF + DL_RUSH_WEIGHT * (x - RUSH_REF) + DL_ELITE_SLOPE * max(0.0, x - DL_ELITE_FROM)

CB_COVERAGE_MULT = 2.0            # le corner est le défenseur dont c'est le métier : sa qualité pèse plus que celle d'un safety ou d'un linebacker (multiplicateur de COVERAGE_WEIGHT)


def coverage_value(defender, skill):
    """Qualité de couverture d'un défenseur recentrée sur COVERAGE_REF et pondérée (COVERAGE_WEIGHT, x CB_COVERAGE_MULT pour un corner)."""
    weight = COVERAGE_WEIGHT * (CB_COVERAGE_MULT if defender is not None and defender.position == "CB" else 1.0)
    return COVERAGE_REF + weight * (skill - COVERAGE_REF)


READ_MASTERY_WEIGHT = 0.35        # part de la « lecture de la défense » qui vient de la connaissance du jeu appelé (le reste : l'awareness du QB)
READ_MASTERY_REF = 26.0           # réglé sur le niveau moyen des QB sur les jeux appelés (suit knowledge.NEUTRAL_OFFENSE) : à ce niveau la lecture ne dépend que de l'awareness
READ_DISGUISE_WEIGHT = 0.28       # le pendant pour la défense : un appel que les onze connaissent se déguise (tout le monde attend au même endroit jusqu'au snap) ; sans lui, une ligue où les DEUX côtés apprennent leur playbook devenait plus facile à lire
READ_DISGUISE_REF = 47.0          # maîtrise d'appel défensive qui annule en moyenne ce que la maîtrise du jeu apporte aux QB : la part de bonnes lectures reste proche de READ_P_REF quand la ligue apprend (mesuré : 57 % en début de ligue, 76 % après deux saisons sans ce déguisement)
READ_OC_SLOPE = 0.02              # le coordinateur offensif prépare les lectures (comme le coordinateur défensif les brouille)


# Le poids du QB : à la passe, son écart à un titulaire moyen est amplifié dans TOUT ce qu'il fait (lecture, précision, bras, interceptions, sacks évités,
# scramble). Un QB moyen ne change rien : les moyennes de la ligue restent. Références : moyenne des QB titulaires de la ligue.
QB_REF = {"accuracy": 89.0, "arm_talent": 84.5, "awareness": 83.0, "agility": 55.0, "speed": 75.0}


QB_GAP = 10.0


class QBView:
    """Le QB tel qu'il pèse sur une passe : attributs de jeu éloignés de la référence d'un facteur Tuning.QB_LEVERAGE (QB_LEGS pour ses jambes) ; le reste est le joueur lui-même."""
    __slots__ = ("player",)

    def __init__(self, player):
        self.player = player

    def __getattr__(self, name):
        return getattr(self.player, name)

    def __getitem__(self, attr):
        v, ref = self.player[attr], QB_REF.get(attr)
        if ref is None:
            return v
        gap = v - ref
        near = clip(gap, -QB_GAP, QB_GAP)                      # au-delà de QB_GAP points d'écart, plus d'amplification : un QB très faible reste jouable
        if attr in ("speed", "agility"):
            return ref + Tuning.QB_LEGS * near + (gap - near)
        return ref + Tuning.QB_SHIFT + Tuning.QB_LEVERAGE * near + (gap - near)

    def mix(self, **weights):
        return sum(self[k.replace("__", " ")] * w for k, w in weights.items()) / sum(weights.values())


def disguise(dfn) -> float:
    """Points de lecture que la défense enlève au QB (ou lui donne) selon sa maîtrise de l'appel joué. Sans maîtrise connue (bancs d'essai) : 0."""
    known = getattr(dfn, "known", None)
    return 0.0 if known is None else READ_DISGUISE_WEIGHT * (known - READ_DISGUISE_REF)


def read_skill(qb: Player, play: str) -> float:
    """
    Qualité de lecture d'un QB sur un jeu : son awareness mêlée à sa maîtrise du jeu (une maîtrise moyenne de la ligue ne change rien).
    Un QB très lucide qui ne connaît pas le jeu lit moins bien ; un QB moyen qui le connaît parfaitement lit mieux que ses attributs.
    """
    return (1.0 - READ_MASTERY_WEIGHT) * qb["awareness"] + READ_MASTERY_WEIGHT * (70.0 + KN.mastery_of(qb, play) - READ_MASTERY_REF)


def read_edge(read_ok: bool, edge: float, p_ref: float) -> float:
    """Points d'ouverture gagnés (bonne lecture) ou perdus (mauvaise lecture) : leur moyenne est nulle quand la lecture réussit p_ref du temps."""
    return edge * ((1.0 - p_ref) if read_ok else -p_ref)


def read_probability(skill: float, dc_quality: float, oc_quality: float, read_bonus: float) -> float:
    """Chance que le QB lise correctement la défense : sa lecture du jeu, les coordinateurs (offensif qui prépare, défensif qui brouille), le coach des QB."""
    return clip(0.588 + Tuning.READ_SLOPE * (skill - 78.0) - dc_points(dc_quality) * 0.02 + coach_points(oc_quality) * READ_OC_SLOPE + read_bonus, 0.25, 0.97)


def star_rusher_plan(edge: float, oc_quality: float, rng) -> Optional[str]:
    """Réponse de l'attaque à un rusher dominant (edge = son avantage sur son bloqueur, en points) : None, « help » (double team : un OL, un TE ou un RB l'aide)
    ou « max » (protection maximale : RB et TE restent bloquer, au prix de receveurs en moins). Un bon coordinateur la repère plus souvent."""
    if edge < Tuning.STAR_HELP_EDGE:
        return None
    base, slope, lo, hi = Tuning.STAR_RECOGNITION
    if rng.random() >= clip(base + slope * (oc_quality - 70.0), lo, hi):
        return None
    return "max" if edge >= Tuning.STAR_MAX_EDGE else "help"


# ----------------------------------------------------------------------------- unités sur le terrain
@dataclass
class OffUnit:
    personnel: OffPersonnel
    qb: Player
    rbs: List[Player]
    wrs: List[Player]
    tes: List[Player]
    ol: List[Player]
    star: Optional[str] = None       # identifiant du premier receveur (tête du depth chart) : le jeu et le QB vont plus souvent vers lui
    fb: Optional[Player] = None      # le joueur de l'emplacement fullback (dernier de `rbs`) : un FB, ou Ã  dÃ©faut un RB ou un TE, sans pÃ©nalitÃ© de poste

    def everyone(self):
        return [self.qb] + self.rbs + self.wrs + self.tes + self.ol


@dataclass
class DefUnit:
    personnel: DefPersonnel
    dl: List[Player]
    lb: List[Player]
    cb: List[Player]
    s: List[Player]
    front: Optional[str] = None      # front défensif choisi (playbook.DEF_FRONTS) : décale l'alignement de la ligne et des linebackers
    known: Optional[float] = None    # maîtrise moyenne de l'appel par les onze (posée par Game._play_adjust) : voir `disguise`

    def everyone(self):
        return self.dl + self.lb + self.cb + self.s


def _place(players: List[Player], position: str) -> None:
    """Le joueur à l'emplacement n (LT, LG, C, RG, RT / LE, DT, DT, RE) joue à son rôle ou perd quelques points (Players/roles.misfit)."""
    for i, p in enumerate(players):
        p.misfit = roles.misfit(position, i, p.role) if p.position == position else 0.0


def _swing_tackle(team: TeamSheet, used: set) -> List[Player]:
    """Le meilleur tackle encore disponible (rôle OT), à défaut le meilleur lineman restant."""
    pool = [p for p in rotation.candidates(team, "OL", used) if not p.resting]
    pick = next((p for p in pool if p.role == "OT"), None) or next(iter(pool), None)
    if pick is None:
        return rotation.select(team, "OL", 1, used, ("TE", "DL"))
    used.add(pick.id)
    return [pick]


def lead_block(p: Player) -> float:
    """Ce que vaut un joueur à l'emplacement fullback : blocage de tête sur la course, masse et hargne (un RB lent ou un TE costaud s'y défendent, sans pénalité de poste)."""
    return p.mix(run_block_strength=.4, run_block_footwork=.25, trucking=.2, size=.15)


def _pick_fullback(team: TeamSheet, used: set, spare_tes: int = 1) -> Optional[Player]:
    """L'emplacement fullback : le fullback de la composition (s'il est frais), sinon le meilleur bloqueur de tête parmi les autres backs et les tight ends de réserve."""
    chosen = []
    if team.fb_order:                                                 # la composition du joueur : un FB, ou un RB / TE qu'il y a placÃ©
        by_id = {p.id: p for pos in ("FB", "RB", "TE") for p in team.players.get(pos, [])}
        chosen = [by_id[i] for i in team.fb_order if i in by_id and not by_id[i].out and not by_id[i].resting and i not in used]
    fresh = chosen or [p for p in rotation.candidates(team, "FB", used) if not p.resting]
    if fresh:
        pick = fresh[0]
    else:
        pool = [p for p in rotation.candidates(team, "RB", used) if not p.resting] + [p for p in rotation.candidates(team, "TE", used) if not p.resting][spare_tes - 1:]
        pick = max(pool, key=lead_block, default=None)
        if pick is None:
            tired = rotation.candidates(team, "FB", used) or rotation.candidates(team, "RB", used)
            pick = tired[0] if tired else None
    if pick is not None:
        used.add(pick.id)
    return pick


RB_COMMITTEE = 0.40           # part des actions à un seul back où le deuxième back entre (la charge de travail d'un titulaire reste réaliste)


def build_off_unit(team: TeamSheet, personnel: OffPersonnel, kind: Optional[str] = None, distance: int = 10, rng=None) -> OffUnit:
    """Les 11 joueurs de l'attaque : titulaires reposés d'abord ; le RB s'adapte à la situation (3e option à la passe, puissance au sneak)."""
    used: set = set()
    qb = rotation.select(team, "QB", 1, used, ("RB", "WR", "TE"))            # plus aucun QB valide : un joueur de champ prend le ballon
    ol = rotation.select(team, "OL", 5, used, ("TE", "DL"))
    _place(ol, "OL")
    if personnel.ol > 5:                                                          # sixième lineman : par défaut le deuxième tackle droit (le tackle de rotation)
        ol = ol + _swing_tackle(team, used)
    back_key = None
    if kind == "pass" and distance >= 6:
        back_key = lambda p: p.mix(catching=.4, route__running=.3, pass_block_footwork=.3)          # noqa: E731
    elif kind == "run" and distance <= 2:
        back_key = lambda p: p.mix(trucking=.5, strength=.2, carrying=.3)                           # noqa: E731
    rbs = rotation.select(team, "RB", personnel.rb - 1 if personnel.rb >= 2 else 1, used, ("WR", "TE"), back_key)          # les porteurs ; l'emplacement fullback se tire plus bas
    if rng is not None and personnel.rb == 1 and rbs and rng.random() < RB_COMMITTEE and not (kind == "run" and distance <= 2):
        spare = next((p for p in rotation.candidates(team, "RB", used) if not p.resting), None)       # le back suivant prend la série
        if spare is not None:
            used.discard(rbs[0].id)
            used.add(spare.id)
            rbs = [spare]
    if kind == "run" and personnel.rb == 1 and rbs and rbs[0].resting:          # seul back, épuisé : un receveur prend la série (pas de 35 courses de suite)
        wr = max((p for p in rotation.candidates(team, "WR", used) if not p.resting), key=lambda p: p.mix(speed=.4, agility=.3, carrying=.3), default=None)
        if wr is not None:
            used.add(wr.id)
            rbs = [wr]
    tes = rotation.select(team, "TE", personnel.te - personnel.tackle, used, ("OL", "WR"))
    if personnel.tackle:                                                          # le tackle éligible : le meilleur OL qui reste (il ne court presque jamais de route, mais peut recevoir)
        tes = tes + _swing_tackle(team, used)
    fb = _pick_fullback(team, used, 1) if personnel.rb >= 2 else None
    if fb is not None:
        rbs = rbs + [fb]
    wrs = rotation.select(team, "WR", personnel.wr, used, ("TE", "RB"))
    if not qb:                                                                    # équipe décimée : le meilleur joueur blessé reste en jeu
        qb = [next(iter(team.players.get("QB") or team.players.get("WR") or team.players[next(iter(team.players))]))]
    return OffUnit(personnel, qb[0], rbs, wrs, tes, ol, star=wrs[0].id if wrs else None, fb=fb)


def build_def_unit(team: TeamSheet, personnel: DefPersonnel, p_pass: float = 0.5) -> DefUnit:
    """Défense : la rotation de la ligne dépend de la probabilité de passe estimée (rushers à la passe, bouchons à la course)."""
    used: set = set()
    if p_pass >= 0.65:
        dl_key = lambda p: p.mix(pass_rush_technique=.55, pass_rush_strength=.45)                  # noqa: E731
    elif p_pass <= 0.35:
        dl_key = lambda p: p.mix(block_shedding=.5, strength=.3, tackle=.2)                        # noqa: E731
    else:
        dl_key = None
    dl = rotation.select(team, "DL", personnel.dl, used, ("LB",), dl_key)
    _place(dl, "DL")
    lb = rotation.select(team, "LB", personnel.lb, used, ("DL", "S"))
    _place(lb, "LB")
    cb = rotation.select(team, "CB", personnel.cb, used, ("S",))
    s = rotation.select(team, "S", personnel.s, used, ("CB", "LB"))
    _place(s, "S")
    return DefUnit(personnel, dl, lb, cb, s)


def _avg(values) -> float:
    values = list(values)
    return sum(values) / len(values) if values else 60.0


def _duel(off_p: Optional[Player], def_p: Optional[Player], edge: float) -> Dict:
    return {"offense": off_p.name if off_p else None, "defense": def_p.name if def_p else None, "edge": round(edge, 1)}


# ----------------------------------------------------------------------------- course
# --- ballon perdu : où il est ramassé, par qui, et le retour (NFL : une fois sur deux environ, le défenseur se couche dessus)
FUMBLE_FALL_ON = 0.52                 # part des ballons perdus sur lesquels la défense se couche : pas de retour
FUMBLE_BACK_MEAN = 9.0                # retour moyen quand il est ramassé en course
FUMBLE_OPEN_FIELD = 0.17              # ... et part de ces retours où personne n'est devant : 20 à 100 yards


KEPT_SHARE = {"run": 0.39, "pass": 0.21, "sack": 0.55, "return": 0.33}       # part des ballons lâchés que l'attaque récupère, mesurée en 2D


@dataclass
class Fumble:
    by: Player                        # celui qui le récupère
    x: int                            # yard du ramassage (repère de l'attaque : 0 = son en-but)
    back: int                         # yards de retour ; back >= x : touchdown de la défense
    kept: bool = False                # récupéré par l'équipe qui l'avait : elle se couche dessus et garde la balle à cet endroit
    spot: float = 0.0                 # là où le ballon a été lâché (repère de l'attaque)
    y: Optional[float] = None         # moteur 2D : où il s'arrête, en largeur


PRESS_REF = 77.0          # force et couverture homme moyennes des corners titulaires de la ligue


def press_corners(team) -> float:
    """Ce que valent les deux premiers corners à la presse, au-dessus (+) ou au-dessous (-) de la ligue : le coordinateur presse avec ceux qui savent retenir un receveur."""
    cbs = team.players.get("CB", [])[:2]
    return sum(p.mix(man_coverage=.5, strength=.5) for p in cbs) / len(cbs) - PRESS_REF if cbs else 0.0


CARRY_REF, CARRY_SLOPE, CARRY_FLOOR = 84.0, 0.025, 60.0          # tenue de balle d'un porteur moyen de la ligue ; 30 points de moins doublent le risque ; en dessous du plancher il ne monte plus


def fumble_chance(rate: float, carrier: Player) -> float:
    """Chance de lâcher le ballon au plaquage, selon la tenue de balle du porteur : 1,0 % par course à 95, 2,1 % à 65."""
    return rate * math.exp(CARRY_SLOPE * (CARRY_REF - max(CARRY_FLOOR, carrier["carrying"]))) * carrier.slip


def punch(by: Optional[Player]) -> float:
    """Multiplicateur de ballons arrachés au plaquage (trait Peanut Punch)."""
    return PEANUT_FUMBLE if by is not None and "peanut" in by.traits else 1.0


def favorite_of(off) -> Optional[Player]:
    """Cible favorite d'un QB au trait « Favorite target » : son meilleur receveur sur le terrain."""
    pool = off.wrs + off.tes
    return max(pool, key=lambda p: (p.grade, p.id)) if pool else None


# effets des traits (Game/traits.py), communs aux deux moteurs
PEANUT_FUMBLE, PEANUT_SLIP, PEANUT_YARDS = 1.8, 0.15, 2
GUN_THRESHOLD, GUN_INT = 1.3, 1.25
CHECK_SACK, CHECK_INT, CHECK_AIR = 0.7, 0.75, 0.75
HAPPY_SCRAMBLE, SPIN_SCRAMBLE = 0.16, 0.05
FAV_READ, FAV_COMP, FAV_FORCED_INT = 2.0, 0.04, 1.35
GAMBLE_INT, GAMBLE_BEATEN, GAMBLE_YARDS = 1.6, 0.12, 12
OOB_RATE = 0.3
HIT_BREAK, HIT_BREAK_2D = 0.07, 0.15          # passes lâchées sous le choc (Big hitter)


def loose_x(rng, spot: float) -> int:
    """Le ballon jaillit et roule un peu : le yard où il s'arrête."""
    return int(round(clip(spot + rng.gauss(-0.5, 2.0), 1, 99)))


def own_recovery(rng, mates: List[Player], by: Player, spot: float, kind: str) -> Fumble:
    """Moteur rapide : qui arrive le premier sur le ballon ? Un coéquipier (KEPT_SHARE, mesuré sur le 2D où la course au ballon se joue sur le terrain), sinon le défenseur `by`."""
    if mates and rng.random() < KEPT_SHARE[kind]:
        mate = rng.choices(mates, [max(1.0, p["awareness"]) * max(1.0, p["speed"]) for p in mates])[0]
        return Fumble(mate, loose_x(rng, spot), 0, True, spot)
    return lost_fumble(rng, by, spot)


def lost_fumble(rng, by: Player, spot: float, x: Optional[int] = None) -> Fumble:
    """Le ballon roule un peu, `by` (la défense) le récupère, et le ramène ou non."""
    x = loose_x(rng, spot) if x is None else x
    script = getattr(rng, "script", None)                 # action remontrée (FootballEngine/rerun.py) : la suite est déjà écrite
    if script is not None:
        return Fumble(by, x, x if script["td"] else min(script["back"], x - 1))
    if rng.random() < FUMBLE_FALL_ON:
        return Fumble(by, x, 0)
    back = rng.uniform(20, 100) if rng.random() < FUMBLE_OPEN_FIELD else rng.expovariate(1.0 / FUMBLE_BACK_MEAN)
    return Fumble(by, x, int(min(round(back), x)))


@dataclass
class RunResult:
    yards: int
    carrier: Player
    tackler: Optional[Player]
    fumble_lost: bool = False
    flags: List[str] = field(default_factory=list)
    matchups: Dict = field(default_factory=dict)
    trace: Optional[Dict] = None          # moteur 2D : positions par pas (jamais relues par la simulation)
    end_y: Optional[float] = None         # moteur 2D : position du ballon en largeur à la fin de l'action
    work: Optional[Dict] = None           # moteur 2D : qui a gagné ou perdu son bloc (FootballEngine/credit.py)
    fumble: Optional[Fumble] = None       # ballon perdu : ramassage et retour
    helper: Optional[Player] = None       # moteur 2D : le deuxième défenseur arrivé sur le plaquage
    holds: Optional[list] = None          # moteur 2D : les bloqueurs battus qui se sont accrochés (fouls2d)
    called: Optional[dict] = None         # celui que l'arbitre a vu


# Le joueur lu : l'idée centrale d'une option ou d'un RPO. id -> (nom, qui il est, ce que sa lecture a de particulier)
READS: Dict[str, Tuple[str, str]] = {
    "end": ("Defensive end", "The backside end: stays home or crashes on the back."),
    "tackle": ("Defensive tackle", "The first interior defender past the center: he takes the dive or he doesn't."),
    "force": ("Force defender", "The outside linebacker or edge: he takes the quarterback or the pitch."),
    "linebacker": ("Box linebacker", "The linebacker in the box: he steps up on the run or drops into coverage."),
    "overhang": ("Overhang linebacker", "The outside linebacker off the line: he runs with the slot or fills the run."),
    "nickel": ("Nickel / slot defender", "The slot defender: he widens with the receiver or comes down on the run."),
    "safety": ("Safety", "The safety: he is either in the box or deep."),
}


def read_defender(dfn: DefUnit, key: str) -> Optional[Player]:
    """Le défenseur lu sur ce front (None : personne n'est dans ce rôle, la lecture se fait sur le joueur le plus proche)."""
    dl, lb, cb, s = dfn.dl, dfn.lb, dfn.cb, dfn.s
    pick = {"end": dl[-1:] , "tackle": dl[len(dl) // 2:len(dl) // 2 + 1] if len(dl) > 1 else dl[-1:], "force": lb[-1:] or dl[-1:],
            "linebacker": lb[:1] or s[-1:], "overhang": lb[-1:] or dl[-1:], "nickel": cb[-1:] or lb[-1:], "safety": s[-1:] or lb[:1]}.get(key, dl[-1:])
    return pick[0] if pick else None


def crash_chance(awareness: float, tag1=None, blitz: bool = False) -> float:
    """
    Le défenseur lu sur une option plonge-t-il sur le back (True) ou garde-t-il la contain ? C'est sa discipline : 1 fois sur 5 à 95 d'awareness, 2 sur 5 à 78 (ailier
    moyen de la ligue), 2 sur 3 à 55. Une défense qui attend la course ou qui blitze le lâche plus souvent.
    """
    return clip(0.40 - 0.012 * (awareness - 78.0) + (0.08 if tag1 == "run" else -0.05 if tag1 == "pass" else 0.0) + (0.05 if blitz else 0.0), 0.12, 0.80)


def option_decision(off: OffUnit, dfn: DefUnit, tag1, blitz: bool, rng, read: str = "end", edge: Optional[Player] = None, sweep: bool = False) -> Dict:
    """
    Option : le QB lit le défenseur de l'ailier (`edge` : celui qui est vraiment lu sur l'alignement, moteur 2D). S'il plonge sur le running back, la bonne lecture est de
    garder le ballon ; s'il garde la contain, de le donner (ou de pitcher). La qualité de la lecture mêle la conscience du jeu (awareness) et le maniement du ballon
    (carrying), moins la discipline du défenseur. `sweep` (power read, counter read) : le back court large, à l'extérieur de l'ailier ; c'est l'inverse, on donne quand il
    rentre et le QB garde à l'intérieur quand il reste dehors. Retourne {keep, correct, crash, quality}.
    """
    qb = off.qb
    quality = 0.5 * qb["awareness"] + 0.5 * qb["carrying"]
    edge = edge or read_defender(dfn, read or "end")
    discipline = edge["awareness"] if edge is not None else 70.0
    crash = rng.random() < crash_chance(discipline, tag1, blitz)
    p_right = clip(0.55 + 0.0075 * (quality - 40.0) - 0.003 * (discipline - 70.0), 0.35, 0.97)
    correct = rng.random() < p_right
    return {"keep": (crash != sweep) if correct else (crash == sweep), "correct": correct, "crash": crash, "quality": round(quality, 1)}


SWEEP_READS = ("power_read", "counter_read")


def rpo_decision(off: OffUnit, dfn: DefUnit, tag1, blitz: bool, cov, rng, read: str = "linebacker") -> Dict:
    """
    RPO : le QB lit un défenseur (le linebacker de la boîte). S'il monte sur la course, la bonne lecture est de lancer la passe rapide (la boîte est
    allégée) ; s'il recule en couverture, de donner le ballon. La qualité de la lecture mêle awareness et précision, moins la discipline du défenseur.
    Retourne {throw, correct, commit, quality}.
    """
    qb = off.qb
    quality = 0.6 * qb["awareness"] + 0.4 * qb["accuracy"]
    reader = read_defender(dfn, read or "linebacker")
    discipline = reader["awareness"] if reader is not None else 70.0
    p_commit = clip(0.5 + (0.08 if tag1 == "run" else -0.05 if tag1 == "pass" else 0.0) + (0.05 if blitz else 0.0) + (-0.05 if cov.family == "man" else 0.03), 0.3, 0.7)
    commit = rng.random() < p_commit
    p_right = clip(0.55 + 0.0075 * (quality - 40.0) - 0.003 * (discipline - 70.0), 0.35, 0.97)
    correct = rng.random() < p_right
    return {"throw": commit if correct else not commit, "correct": correct, "commit": commit, "quality": round(quality, 1)}


def qb_runner(qb) -> float:
    """
    Le QB comme porteur du ballon (option gardée, course dessinée pour lui). Sa vision n'est pas notée (10 pour tous) : elle ne compte pas, comme en 2D.
    Pente calée sur le 2D (yards par course gardée, QB lent / moyen / rapide / d'élite : 1,5 / 2,7 / 5,2 / 7,4) ; un QB moyen garde le rendement d'avant.
    """
    return Tuning.QB_RUN_BASE + Tuning.QB_RUN_SLOPE * (qb.mix(speed=.45, agility=.35, trucking=.2) - Tuning.QB_RUN_REF)


def _run_groups(off: OffUnit, dfn: DefUnit, side: str) -> Tuple[List[Player], List[Player]]:
    ol, dl = off.ol, dfn.dl
    blockers = {"left": ol[0:2], "center": ol[1:4], "right": ol[3:5]}[side]
    n = len(dl)
    half = max(1, n // 2)
    front = {"left": dl[:half], "center": dl[max(0, n // 2 - 1):n // 2 + 1], "right": dl[n - half:]}[side]
    return blockers or ol, front or dl


def resolve_run(off: OffUnit, dfn: DefUnit, play: RunPlay, cov: Coverage, def_tags, oc_quality: float, dc_quality: float, rng,
                plan_off: float = 0.0, plan_def: float = 0.0, formation: Optional[str] = None, blitz: bool = False,
                yards_to_goal: Optional[int] = None, known: float = 0.0, baited: float = 0.0) -> RunResult:
    inside = play.gap == "inside"
    blockers, front = _run_groups(off, dfn, play.side)
    block_of = (lambda p: p.mix(run_block_strength=.55, run_block_footwork=.45)) if inside else (lambda p: p.mix(run_block_footwork=.6, run_block_strength=.4))
    shed_of = (lambda p: p.mix(block_shedding=.5, strength=.3, tackle=.2)) if inside else (lambda p: p.mix(block_shedding=.4, tackle=.25, speed=.35))
    pairs = [(b, front[i % len(front)]) for i, b in enumerate(blockers)]          # point d'attaque : chaque bloqueur contre son défenseur
    pair_edges = [block_of(b) - shed_of(d) for b, d in pairs]
    front_edge = _avg(pair_edges)
    block = _avg(block_of(b) for b in blockers)
    lb = _avg(p.mix(tackle=.4, block_shedding=.25, awareness=.2, speed=.15) if inside else p.mix(speed=.3, tackle=.3, awareness=.2, block_shedding=.2)
              for p in dfn.lb) if dfn.lb else _avg(shed_of(d) for d in front)
    back = off.rbs[0] if off.rbs else (off.wrs[0] if off.wrs else off.qb)
    option = option_decision(off, dfn, def_tags[0] if def_tags else None, bool(blitz), rng, play.read or "end", sweep=play.id.startswith(SWEEP_READS)) if play.option else None
    if option is not None:
        carrier = off.qb if option["keep"] else back
    else:
        carrier = off.qb if play.carrier == "QB" else (off.wrs[0] if off.wrs else off.qb) if play.carrier == "WR" else back
    if carrier is off.qb:
        runner = (carrier.mix(trucking=.5, carrying=.3, awareness=.2) if play.max_yards      # sneak : force
                  else qb_runner(carrier))                                                    # option : le QB qui garde court dans l'espace
    else:
        runner = carrier.mix(vision=.3, trucking=.25, agility=.2, speed=.15, carrying=.1) if inside else carrier.mix(speed=.35, agility=.3, vision=.2, trucking=.15)
    tackling = _avg(p.mix(tackle=.6, awareness=.2, speed=.2) for p in dfn.lb + dfn.s)
    box = len(dfn.dl) + len(dfn.lb) + sum(1 for _ in dfn.s) * cov.run_support
    personnel_bonus = 1.5 * (off.personnel.te + off.personnel.rb - 2)
    for fb in ([off.fb] if off.fb is not None else []):                      # le fullback ouvre la voie : surtout sur les courses inside
        lead = fb.mix(run_block_strength=.5, run_block_footwork=.3, trucking=.2)
        personnel_bonus += clip(0.05 * (lead - 60.0), -0.5, 1.5) * (1.0 if inside else 0.5)
    fit = play.fit.get(dfn.personnel.fit_as or dfn.personnel.id, 0.0) + (play.fit.get("blitz", 0.0) if blitz else 0.0) + run_bonus(play, len(off.rbs))
    if formation:
        fit += FORMATIONS[formation]["run"].get("draw" if play.id == "draw" else play.gap, 0.0)
    if option is not None:
        fit += Tuning.OPTION_RIGHT if option["correct"] else Tuning.OPTION_WRONG
    edge = (0.6 * (0.6 * front_edge + 0.4 * (block - lb)) + Tuning.RUNNER_WEIGHT * (runner - tackling) + 1.8 * (8.0 - box) + personnel_bonus
            + coach_points(oc_quality) - dc_points(dc_quality)
            - defense_tag_points(def_tags, "run", play.gap) - Tuning.RUN_CENTER + plan_off - plan_def + fit
            - Tuning.RZ_RUN * red_zone_squeeze(yards_to_goal) - KNOWN_RUN * (known - baited))
    worst = min(pair_edges)
    fit_mean, fit_big = Tuning.RUN_FIT.get(play.id, (0.0, 1.0))
    p_stuff = clip(Tuning.STUFF_BASE + Tuning.STUFF_SLOPE * edge + 0.004 * max(0.0, -worst - 8.0), 0.03, 0.4)     # un bloqueur battu : perte probable
    flags: List[str] = []
    if rng.random() < p_stuff:
        yards = -rng.choice((0, 1, 1, 2, 2, 3))
        if worst < -8:
            flags.append("blocker_beaten")
    else:
        yards = max(0.0, rng.gauss(Tuning.RUN_MEAN + fit_mean + Tuning.RUN_SLOPE * edge, Tuning.RUN_SD))
        last = _avg(p.mix(tackle=.4, speed=.35, awareness=.25) for p in dfn.s + dfn.cb[:2]) - 80.0          # ceux qui restent quand le front est passé
        p_big = clip(Tuning.EXPLOSIVE_BASE * fit_big * (1.0 if inside else Tuning.EXPLOSIVE_OUTSIDE) * math.exp(Tuning.RUN_BIG_EDGE * edge - Tuning.RUN_DB * last) + 0.0008 * (carrier["speed"] - 85), 0.004, 0.6)
        if rng.random() < p_big and not play.max_yards:
            yards += 6 + rng.expovariate(1 / Tuning.RUN_BIG_MEAN)
            flags.append("explosive")
    if play.max_yards:
        yards = min(yards, play.max_yards)
    yards = int(round(yards))
    tackler_pool = dfn.lb + dfn.s + dfn.dl + dfn.cb
    spot = {id(p): w for pool, w in ((dfn.lb, 1.0), (dfn.s, 0.75), (dfn.dl, 0.45), (dfn.cb, 0.30)) for p in pool}          # qui plaque sur une course, comme en 2D : les linebackers d'abord, la ligne un quart du temps
    weights = [max(1.0, p["tackle"]) ** 2 * spot[id(p)] * (1.6 if p in front else 1.0) for p in tackler_pool]        # le défenseur du côté du jeu plaque plus souvent
    tackler = rng.choices(tackler_pool, weights)[0] if tackler_pool else None
    if carrier.traits or (tackler is not None and tackler.traits):
        if "extra_yard" in carrier.traits and yards > 0 and rng.random() < 0.3:
            yards += 1
        if "out_of_bounds" in carrier.traits and yards > 0 and rng.random() < OOB_RATE:
            yards -= 1
    lost = rng.random() < fumble_chance(Tuning.FUMBLE_RATE, carrier) * punch(tackler)
    if not lost and tackler is not None and "peanut" in tackler.traits and rng.random() < PEANUT_SLIP:      # coup de poing manqué : le porteur avance encore
        yards += PEANUT_YARDS
    best, bad = max(zip(pairs, pair_edges), key=lambda x: x[1]), min(zip(pairs, pair_edges), key=lambda x: x[1])
    duels = [_duel(best[0][0], best[0][1], best[1]), _duel(bad[0][0], bad[0][1], bad[1])]
    if option is not None:
        flags.append("option_keep" if option["keep"] else "option_give")
        if not option["correct"]:
            flags.append("bad_read")
    start, dropped = 100 - (yards_to_goal or 60), None
    if lost and tackler_pool:
        dropped = own_recovery(rng, [p for p in [off.qb] + off.rbs + off.wrs + off.tes + off.ol if p is not carrier], rng.choice([p for p in tackler_pool if p is not tackler] or tackler_pool), start + yards, "run")
        if dropped.kept:                                      # l'attaque garde la balle là où elle l'a reprise
            lost, yards = False, min(dropped.x - start, play.max_yards or 99)
    return RunResult(yards, carrier, tackler, lost, flags, fumble=dropped, matchups={"edge": round(edge, 2), "block": round(block, 1), "front": round(front_edge, 1),
                                                          "runner": round(runner, 1), "duels": duels, **({"option": option} if option else {})})


# ----------------------------------------------------------------------------- passe
@dataclass
class PassResult:
    kind: str                      # complete, incomplete, interception, sack, scramble, throwaway
    yards: int
    qb: Player
    target: Optional[Player] = None
    defender: Optional[Player] = None
    flags: List[str] = field(default_factory=list)
    reads: List[Dict] = field(default_factory=list)
    matchups: Dict = field(default_factory=dict)
    fumble_lost: bool = False
    dpi: bool = False
    air_yards: int = 0
    return_yards: int = 0
    fumble: Optional[Fumble] = None       # ballon perdu (sack, ou receveur plaqué) : ramassage et retour
    tackler: Optional[Player] = None      # moteur 2D : qui a plaqué le receveur / le QB qui s'échappe
    helper: Optional[Player] = None       # moteur 2D : le deuxième défenseur arrivé sur le plaquage
    trace: Optional[Dict] = None
    holds: Optional[list] = None          # moteur 2D : les bloqueurs battus qui se sont accrochés (fouls2d)
    called: Optional[dict] = None         # celui que l'arbitre a vu
    end_y: Optional[float] = None
    work: Optional[Dict] = None           # moteur 2D : qui a cédé, qui a pressé, passe défendue ou non (FootballEngine/credit.py)


ARM_MIX = {"short": (0.75, 0.15, 0.10), "intermediate": (0.68, 0.22, 0.10), "deep": (0.50, 0.40, 0.10)}     # (précision, bras, lecture) du lancer par profondeur
ARM_REF, ARM_AIR, ARM_INT = 84.0, 0.004, 0.0007    # bras : yards en l'air en plus par point au-dessus de ARM_REF (passes moyennes et profondes) ; interception de plus par point en dessous (profondes)


def air_profile(receiver: Player) -> float:
    """Multiplicateur de la distance en l'air selon le profil du receveur (1 pour les autres postes)."""
    if receiver.position != "WR":
        return 1.0
    speed = receiver["speed"]
    return clip(1.0 + Tuning.WR_AIR + Tuning.WR_AIR_SPEED * (speed - Tuning.WR_SPEED_REF)
                + Tuning.WR_AIR_STYLE * (speed - receiver["route running"] - Tuning.WR_STYLE_REF), 0.80, 1.70)


HELP_BLOCK_AVG, HELP_BLOCK_W = 56.0, 1.1          # bloc de passe moyen d'un RB ou d'un TE titulaire ; ce que pèse chaque point d'écart


def help_block_value(p: Player) -> float:
    """RB ou TE resté bloquer : il aide, avec un blitzeur qui arrive de loin ; un bon bloqueur le tient, un mauvais se fait traverser."""
    return Tuning.PICKED_UP_VALUE + HELP_BLOCK_W * (p.mix(pass_block_footwork=.5, pass_block_strenght=.5) - HELP_BLOCK_AVG)


def throw_skill(qb: Player, depth: str) -> float:
    """Qualité du lancer : la précision d'abord, le bras compte de plus en plus avec la profondeur (le ballon arrive avant la fermeture de la fenêtre)."""
    a, b, c = ARM_MIX[depth]
    return qb.mix(accuracy=a, arm_talent=b, awareness=c)


def _receiver_skill(p: Player, depth: str) -> float:
    if depth == "short":
        return p.mix(route__running=.35, catching=.25, agility=.2, speed=.2)
    if depth == "intermediate":
        return p.mix(route__running=.4, catching=.25, speed=.2, size=.15)
    return p.mix(speed=.45, route__running=.25, catching=.15, size=.15)


def _man_defender(dfn: DefUnit, target: Player, off: OffUnit) -> Optional[Player]:
    if target in off.wrs:
        i = off.wrs.index(target)
        pool = dfn.cb + dfn.s
        return pool[i] if i < len(pool) else (pool[-1] if pool else None)
    pool = dfn.lb + dfn.s
    if target in off.tes:
        return pool[0] if pool else None
    return pool[-1] if pool else None


def _zone_unit(dfn: DefUnit, depth: str) -> List[Player]:
    if depth == "short":
        unit = dfn.lb + dfn.cb[2:]
    elif depth == "intermediate":
        unit = dfn.lb + dfn.s
    else:
        unit = dfn.s + dfn.cb[:2]
    return unit or dfn.everyone()


def _zone_defender(dfn: DefUnit, target: Player, off: OffUnit, depth: str) -> Optional[Player]:
    """Le défenseur responsable de la zone où se trouve le receveur (court : corners / linebackers ; profond : safeties / corners)."""
    i = off.wrs.index(target) if target in off.wrs else (len(off.wrs) + off.tes.index(target) if target in off.tes else len(off.wrs) + 1)
    pools = {"short": (dfn.cb + dfn.lb) if target in off.wrs else (dfn.lb or dfn.s), "intermediate": (dfn.lb + dfn.s) or dfn.cb,
             "deep": (dfn.s + dfn.cb) or dfn.lb}
    pool = pools[depth]
    return pool[i % len(pool)] if pool else None


# Un corner réputé se respecte : le coordinateur dessine la progression loin de lui, et un bon QB exige une fenêtre plus nette pour le viser (les deux moteurs)
FEAR_FROM, FEAR_SCALE = 85.0, 4.0          # valeur de couverture à partir de laquelle un corner fait changer les plans, et points pour qu'on l'évite tout à fait
FEAR_COACH = (0.20, 0.018, 0.10, 0.92)     # part des actions où le coordinateur s'en écarte : de base (à 50), par point, bornes
FEAR_OPEN = 1.0                            # points d'ouverture qu'un QB lucide exige en plus face à lui (moteur rapide)


# Reconnaître un concept déjà vu dans le match (les deux moteurs ; en 2D ce sont les défenseurs qui partent plus tôt, plays2d._recognized)
KNOWN_FROM, KNOWN_STEP, KNOWN_MAX = 1, 0.16, 0.85          # vu une fois, on ne sait rien ; chaque fois de plus, part des défenseurs qui le reconnaissent
KNOWN_OPEN = 6.5                                            # moteur rapide : points d'ouverture que coûte un concept que tout le monde reconnaît
COUNTERS = {"double_move": ("out", "curl", "hitch", "comeback", "short"), "sluggo": ("slant", "glance"), "stick_nod": ("stick",), "fade_stop": ("fade", "verticals"), "double_smash": ("smash",)}


def familiarity(times: int, dc_quality: float) -> float:
    """À quel point la défense reconnaît un concept vu `times` fois dans le match : un bon coordinateur défensif le montre plus vite à ses joueurs sur le banc."""
    return clip(KNOWN_STEP * (times - KNOWN_FROM) * (0.7 + 0.6 * clip((dc_quality - 40.0) / 50.0, 0.0, 1.0)), 0.0, KNOWN_MAX)


# Courses : la même course (power, iso, duo..., des deux côtés) revient souvent, la défense met plus longtemps à la connaître ; reconnue, ses linebackers filent au point d'attaque
RUN_KNOWN_FROM, RUN_KNOWN_STEP, RUN_KNOWN_MAX = 2.0, 0.08, 0.60
KNOWN_RUN = 6.5                                             # moteur rapide : points de duel que coûte une course que tout le monde reconnaît


def run_familiarity(times: float, dc_quality: float) -> float:
    """À quel point la défense reconnaît une course vue `times` fois."""
    return clip(RUN_KNOWN_STEP * (times - RUN_KNOWN_FROM) * (0.7 + 0.6 * clip((dc_quality - 40.0) / 50.0, 0.0, 1.0)), 0.0, RUN_KNOWN_MAX)


def coverage_familiarity(times: float, oc_quality: float) -> float:
    """À quel point l'attaque reconnaît une couverture vue `times` fois : le quarterback la lit mieux."""
    return clip(0.07 * (times - 3.0) * (0.7 + 0.6 * clip((oc_quality - 40.0) / 50.0, 0.0, 1.0)), 0.0, 0.80)


COVERAGE_READ = 0.08                                        # bonne lecture en plus face à une couverture que l'attaque connaît par cœur


def shutdown_corner(dfn: DefUnit) -> Tuple[Optional[Player], float]:
    """(le meilleur corner sur le terrain, à quel point on l'évite : 0 à 1)."""
    best, value = None, 0.0
    for p in dfn.cb[:3]:
        v = p.mix(man_coverage=.4, zone_coverage=.2, speed=.2, awareness=.2)
        if best is None or v > value:
            best, value = p, v
    return best, clip((value - FEAR_FROM) / FEAR_SCALE, 0.0, 1.0)


def coach_avoids(fear: float, oc_quality: float, rng) -> bool:
    base, slope, lo, hi = FEAR_COACH
    return fear > 0.0 and rng.random() < fear * clip(base + slope * (oc_quality - 50.0), lo, hi)


def respect(fear: float, aware: float) -> float:
    """Ce qu'un QB retient de la réputation : tout à 90 d'awareness, rien à 60."""
    return fear * clip((aware - 60.0) / 30.0, 0.0, 1.0)


STAR_ATTENTION = 1.8          # points d'ouverture perdus par point de talent au-dessus de la moyenne des receveurs : la défense double / surveille la vedette
DOUBLE_BRACKET, DOUBLE_SPILL = 6.0, 1.5     # receveur désigné par la défense : points d'ouverture en moins (x qualité du coordinateur) ; les autres en gagnent un peu (un défenseur est pris par le bracket)
TARGET_COMFORT, TARGET_FATIGUE = 6, 6.0   # cibles dans le match au-delà desquelles la défense double la vedette (points d'ouverture perdus par cible en plus) : 7 / 4,0 ramènent le receveur le plus ciblé de ~175 à ~160 cibles par saison (max ligue < 200)
# La progression suit le jeu appelé : première option du concept, puis les suivantes. READ_TAKEAWAY : part des passes où la défense ferme la 1re option et la progression
# commence à la suivante ; au-delà de SPREAD_FROM cibles dans le match, elle la surveille davantage (SPREAD_STEP par cible, plafond TAKEAWAY_MAX).
READ_TAKEAWAY, TAKEAWAY_MAX = 0.25, 0.85
SPREAD_FROM, SPREAD_STEP = 4, 0.20


SCREEN_ONE_MORE = 0.14        # écran contre un rusher de plus : yards après la prise en plus (2D)
STAR_SHARE = 1.5             # le premier receveur du depth chart est visé d'autant plus souvent
SHARE_FLOOR, SHARE_SKILL = 0.01, 0.05      # part minimale d'un receveur en route, et poids d'un point de plus que ses coéquipiers


def _targets(off: OffUnit, concept: PassConcept, rng=None, workload=None) -> List[Player]:
    pools = {"WR": off.wrs, "TE": off.tes, "RB": off.rbs}
    out: List[Player] = []
    for pos, rank in concept.reads:
        pool = pools.get(pos, [])
        if rank < len(pool) and pool[rank] not in out:
            out.append(pool[rank])
    for pool in (off.wrs, off.tes, off.rbs):                 # complète si la formation n'a pas le joueur prévu
        for p in pool:
            if p not in out:
                out.append(p)
    if rng is not None and concept.id in TS.table() and not concept.read_labels:          # qui reçoit le ballon sur ce jeu, mesuré en 2D (target_share) : tirage pondéré, le meilleur receveur un peu plus souvent
        shares = TS.table()[concept.id]
        mean = sum(_receiver_skill(p, concept.depth) for p in out) / len(out)
        keyed = []
        for pos, pool in pools.items():
            for i, p in enumerate(pool):
                w = (shares.get(f"{pos}{i}", 0.0) + SHARE_FLOOR) * math.exp(SHARE_SKILL * clip(_receiver_skill(p, concept.depth) - mean, -10.0, 10.0))
                w *= STAR_SHARE if p.id == off.star else 1.0
                w /= 1.0 + 0.5 * SPREAD_STEP * max(0, (workload or {}).get(p.id, 0) - SPREAD_FROM)
                keyed.append((rng.random() ** (1.0 / w), p))
        return [p for _, p in sorted(keyed, key=lambda kp: -kp[0])]
    if rng is not None and len(out) >= 2:
        seen = (workload or {}).get(out[0].id, 0)
        if rng.random() < min(TAKEAWAY_MAX, READ_TAKEAWAY + SPREAD_STEP * max(0, seen - SPREAD_FROM)):
            out.append(out.pop(0))                           # la 1re option passe en fin de progression
    return out


# Moteur 2D : la route de la 1re option n'est souvent pas encore développée quand le QB la regarde (il n'y revient pas) : l'ordre de progression y est encore
# tiré au sort selon le rôle, les deux premières options du jeu pesant davantage. À remplacer quand les lectures du 2D suivront le temps des routes.
PRIMARY_WEIGHTS = {("WR", 0): 0.26, ("WR", 1): 0.22, ("WR", 2): 0.17, ("TE", 0): 1.20, ("RB", 0): 0.17}
CONCEPT_BONUS, READ_SHUFFLE_2D = 1.8, 0.7


def _targets_2d(off: OffUnit, concept: PassConcept, rng) -> List[Player]:
    out = _targets(off, concept)
    if len(out) >= 3 and rng.random() < READ_SHUFFLE_2D:     # tirage pondéré sans remise (Efraimidis-Spirakis)
        favored = set(id(p) for p in out[:2])
        keyed = []
        for p in out:
            pos = "WR" if p in off.wrs else "TE" if p in off.tes else "RB"
            rank = (off.wrs if pos == "WR" else off.tes if pos == "TE" else off.rbs).index(p)
            w = PRIMARY_WEIGHTS.get((pos, rank), 0.04) * (CONCEPT_BONUS if id(p) in favored else 1.0)
            keyed.append((rng.random() ** (1.0 / w), p))
        out = [p for _, p in sorted(keyed, key=lambda kp: -kp[0])]
    return out


_USUAL = {}


def _usual_fit(depth: str):
    """Réglages d'un jeu créé (joueur ou coach), jamais calé sur le 2D : ceux d'un jeu du livre ordinaire de même profondeur. Au neutre, il rapportait 3 yards de trop."""
    if _USUAL.get("of") is not Tuning.PASS_FIT:
        from FootballEngine.playbook import PASS_CONCEPTS
        from statistics import median
        _USUAL.clear()
        _USUAL["of"] = Tuning.PASS_FIT
        for d in ("short", "intermediate", "deep"):
            rows = [Tuning.PASS_FIT[c.id] for c in PASS_CONCEPTS.values() if c.depth == d and c.id in Tuning.PASS_FIT]
            _USUAL[d] = tuple(median(x) for x in zip(*rows)) if rows else (0.0, 1.0, 1.0, 1.0, 1.0)
    return _USUAL[depth]


def resolve_pass(off: OffUnit, dfn: DefUnit, concept: PassConcept, cov: Coverage, blitz: Blitz, off_tag, def_tags,
                 oc_quality: float, dc_quality: float, rng, yards_to_goal: int,
                 plan_off: float = 0.0, plan_def: float = 0.0, plan_pressure: float = 0.0,
                 formation: Optional[str] = None, press: bool = False, read_bonus: float = 0.0, workload: Optional[dict] = None,
                 double_rushers=(), double_receivers=(), run_threat: float = 1.0, in_game: bool = False, known: float = 0.0, baited: float = 0.0) -> PassResult:
    qb = off.qb
    q = QBView(qb)            # le QB tel qu'il pèse sur la passe (stats et résultat : le joueur lui-même)
    depth = concept.depth
    aware = read_skill(q, concept.id) - disguise(dfn)
    protect = off_tag == "blitz_beater" or concept.protection == "max"
    # 1. protection : chaque rusher contre son bloqueur (OL dans l'ordre ; les rushers en trop sont libres sauf RB / TE restés bloquer)
    rushers = list(dfn.dl)
    if blitz.extra_rushers:
        rushers += PB.blitzers(blitz, dfn)                                           # les mêmes que dans le moteur 2D
    if blitz.id == "green_dog" and protect and cov.family == "man":                  # le back et le TE restent bloquer : le linebacker qui les couvrait vient aussi
        rushers += sorted(dfn.lb, key=lambda p: -p.mix(pass_rush_technique=.5, pass_rush_strength=.5))[:1]
    common = (cov.pressure + dc_points(dc_quality) - coach_points(oc_quality) + plan_pressure - Tuning.PRESS_CENTER
              + (FORMATIONS[formation]["pressure"] if formation else 0.0) + (1.5 if def_tags and def_tags[0] == "pass" and concept.id != "screen" else 0.0))
    if protect:
        common -= BLITZ_PROTECT_BONUS
    helpers = off.rbs[:1] + off.tes[:1] if protect else []
    block_values = [p.mix(pass_block_footwork=.5, pass_block_strenght=.5) for p in off.ol]

    def make_pairs(common_, helpers_, boosts=None):
        boosts = boosts or {}
        helpers_ = list(helpers_)
        out = []
        for j, r in enumerate(rushers):
            if j < len(off.ol):
                b, bv = off.ol[j], block_values[j]
            elif helpers_:
                b = helpers_.pop(0)
                bv = help_block_value(b)
            else:
                b, bv = None, Tuning.UNBLOCKED_VALUE
            rv = RUSH_REF + Tuning.RUSH_SCALE * (rush_value(r.mix(pass_rush_technique=.55, pass_rush_strength=.45)) - RUSH_REF)
            if b is not None and j < len(off.ol):
                bv = Tuning.BLOCK_REF + Tuning.BLOCK_SCALE * (bv - Tuning.BLOCK_REF)
            out.append((r, b, rv - bv + common_ - boosts.get(j, 0.0)))
        return out

    pairs = make_pairs(common, helpers)
    chosen_i = [j for j, r in enumerate(rushers) if r.id in set(double_rushers or ())]
    star_plan = None
    if chosen_i:                                       # le joueur a désigné les rushers à doubler : l'attaque les double (un OL libre ; sans OL de reste, RB et TE restent bloquer)
        qo = max(0.6, min(1.0, 0.6 + 0.4 * (oc_quality - 40.0) / 60.0))             # exécution selon le coordinateur (comme gameplan.quality)
        if len(chosen_i) > max(0, len(off.ol) - len(rushers)) and not protect:
            protect = True
            common -= BLITZ_PROTECT_BONUS
            helpers = off.rbs[:1] + off.tes[:1]
        pairs = make_pairs(common, helpers, {j: Tuning.STAR_HELP_BONUS * qo for j in chosen_i})
        star_plan = "chosen"
    else:
        star_i = max(range(len(pairs)), key=lambda i: pairs[i][2]) if pairs else None
        star_plan = star_rusher_plan(pairs[star_i][2], oc_quality, rng) if star_i is not None else None
        if star_plan:                                  # l'attaque a repéré le rusher dominant : double team, ou protection maximale
            if star_plan == "max" and not protect:
                protect = True
                common -= BLITZ_PROTECT_BONUS
                helpers = off.rbs[:1] + off.tes[:1]
            pairs = make_pairs(common, helpers, {star_i: Tuning.STAR_MAX_BONUS if star_plan == "max" else Tuning.STAR_HELP_BONUS})
    fit_comp, fit_yac, fit_open, fit_int, fit_press = Tuning.PASS_FIT.get(concept.id) or _usual_fit(concept.depth)
    time_factor = Tuning.DEPTH_TIME[depth] * (0.45 if concept.id == "screen" else 1.0) * concept.time_mult * fit_press
    wins = [clip((Tuning.PAIR_BASE + Tuning.PAIR_SLOPE * d) * time_factor, 0.005, 0.5) for _, _, d in pairs]
    p_press = 1.0
    for w in wins:
        p_press *= 1.0 - w
    p_press = 1.0 - p_press
    sprint = (concept.rollout or concept.id == "sprint_out") and not concept.play_action      # comme le 2D : le QB qui court échappe à la pression...
    if sprint:
        p_press *= Tuning.SPRINT_PRESS
    pressured = rng.random() < p_press
    prot_avg, rush_avg = _avg(block_values), _avg(r.mix(pass_rush_technique=.55, pass_rush_strength=.45) for r in rushers)
    matchups = {"protection": round(prot_avg, 1), "rush": round(rush_avg, 1), "p_pressure": round(p_press, 3)}
    if star_plan:
        matchups["star_plan"] = star_plan
    duels = sorted(({"offense": b.name if b else None, "defense": r.name, "edge": round(d, 1)} for r, b, d in pairs), key=lambda x: -x["edge"])
    matchups["duels"] = duels[:2]
    flags: List[str] = []
    if pressured:
        flags.append("pressure")
        shares = [(w ** Tuning.SACKER_SPREAD) * (Tuning.BLITZER_SHARE if i >= len(dfn.dl) else 1.0) for i, w in enumerate(wins)]
        total = sum(shares)
        pick = rng.random() * total
        acc, winner_i = 0.0, 0
        for i, w in enumerate(shares):
            acc += w
            if pick <= acc:
                winner_i = i
                break
        sacker, _, d_win = pairs[winner_i]
        # un QB intelligent se débarrasse du ballon plutôt que d'encaisser le sack, d'autant plus qu'un rusher domine son bloqueur (il sent que la poche s'effondre)
        p_away = clip(Tuning.AWAY_BASE + Tuning.AWAY_AWARE * (aware - 75.0) + Tuning.AWAY_DOMINANT * max(0.0, d_win - Tuning.AWAY_FROM), 0.0, Tuning.AWAY_MAX)
        if rng.random() < p_away:
            return PassResult("throwaway", 0, qb, flags=flags + ["throw_away", "pressure_throwaway"], matchups=matchups)
        mobility = q.mix(agility=.5, speed=.2, awareness=.3)
        if rng.random() < clip(Tuning.SACK_BASE + (Tuning.MATCH_SACK if in_game else 0.0) + Tuning.SACK_SLOPE * (d_win - 6.0) - 0.004 * (mobility - 80), 0.04, 0.55) * (CHECK_SACK if "checkdown" in q.traits else 1.0):
            res = PassResult("sack", -int(clip(rng.gauss(6.5, 2.5), 1, 15)), qb, defender=sacker, flags=flags, matchups=matchups,
                             fumble_lost=rng.random() < Tuning.SACK_FUMBLE_RATE)
            if res.fumble_lost:
                start = 100 - yards_to_goal
                res.fumble = own_recovery(rng, off.rbs + off.ol, rng.choice([p for p in dfn.dl + dfn.lb if p is not sacker] or [sacker]), start + res.yards, "sack")
                if res.fumble.kept:
                    res.fumble_lost, res.yards = False, min(-1, res.fumble.x - start)
            return res
        itchy = (HAPPY_SCRAMBLE if "happy_feet" in q.traits else 0.0) + (SPIN_SCRAMBLE if any("spin" in r.traits for r in rushers) else 0.0)
        if rng.random() < clip((Tuning.SCRAMBLE_BASE + Tuning.SCRAMBLE_SPEED * (q["speed"] - 75)) * concept.scramble_mult + itchy, 0.0, Tuning.SCRAMBLE_MAX):
            flags.append("scramble")
            run = int(rng.gauss(Tuning.SCRAMBLE_YDS + Tuning.SCRAMBLE_LEGS * (qb.mix(speed=.7, agility=.3) - 70.0), 4.5) + (3 if rng.random() < 0.08 else 0))
            if run < 0:                                       # rattrapé derrière la ligne : c'est un sack, comme en NFL
                return PassResult("sack", run, qb, defender=sacker, flags=flags, matchups=matchups)
            return PassResult("scramble", run, qb, flags=flags, matchups=matchups)
    # 2. lecture de la défense par le QB
    p_read = read_probability(aware, dc_quality, oc_quality, read_bonus)
    read_ok = rng.random() < p_read
    if not read_ok:
        flags.append("qb_misread")
    noise_sd = 3.0 if read_ok else 7.0
    max_reads = (1 + (aware >= 88)) if pressured else (1 + (aware >= 60) + (aware >= 75) + (aware >= 88))
    acc = throw_skill(q, depth)
    threshold = 2.0 - 0.08 * (q["accuracy"] - 80)
    if "gunslinger" in q.traits:
        threshold -= GUN_THRESHOLD
    if "happy_feet" in q.traits:
        max_reads = max(1, max_reads - 1)
    fav = favorite_of(off) if "favorite" in q.traits else None
    pa_bonus = 0.0
    if concept.play_action:                                   # la menace de la course fait mordre les linebackers
        carrier = off.rbs[0] if off.rbs else None
        pa_bonus = (0.9 + 0.1 * ((carrier.mix(speed=.3, vision=.4, trucking=.3) if carrier else 70.0) - 80.0) + (FORMATIONS[formation]["play_action"] if formation else 0.0)) * run_threat
    pressed_man = press and cov.family == "man"
    # 3. progression des lectures
    reads, chosen, chosen_o = [], None, 0.0
    order = _targets(off, concept, rng, workload)
    if protect:                                                # protection renforcée : le RB et le TE restés bloquer ne sortent pas en route (comme le moteur 2D)
        staying = {id(p) for p in off.rbs[:1] + off.tes[:1]}
        order = [t for t in order if id(t) not in staying] or order
    feared, fear = shutdown_corner(dfn)
    guard = lambda t: _man_defender(dfn, t, off) if cov.family == "man" else _zone_defender(dfn, t, off, depth)      # noqa: E731
    if coach_avoids(0.5 * fear, oc_quality, rng):                    # ici la première option prend presque tout : la moitié suffit pour retrouver les cibles du 2D
        order = sorted(order, key=lambda t: guard(t) is feared)
    candidates = order[:max(1, min(int(max_reads), 2) if protect else int(max_reads))]
    best = None
    bracket_ids = set(double_receivers or ())                  # le joueur a désigné des receveurs à doubler : bracket (ouverture en moins), les autres un peu plus libres
    qd = max(0.6, min(1.0, 0.6 + 0.4 * (dc_quality - 40.0) / 60.0))
    skills = {id(t): _receiver_skill(t, depth) for t in off.wrs + off.tes + off.rbs}
    skill_mean = sum(skills.values()) / max(1, len(skills))
    squeeze = red_zone_squeeze(yards_to_goal)
    for i, t in enumerate(candidates):
        if cov.family == "man":
            d = _man_defender(dfn, t, off)
            dskill = coverage_value(d, d.mix(man_coverage=.5, speed=.3, awareness=.2)) if d else 60.0
        else:
            unit = _zone_unit(dfn, depth)
            d = _zone_defender(dfn, t, off, depth)
            dskill = (0.5 * (coverage_value(d, d.mix(zone_coverage=.55, awareness=.2, speed=.25)) if d else 60.0)
                      + 0.5 * _avg(coverage_value(p, p.mix(zone_coverage=.55, awareness=.2, speed=.25)) for p in unit))
        o = (Tuning.REC_SCALE * (receiver_value(t, _receiver_skill(t, depth)) - COVERAGE_REF) - Tuning.COV_SCALE * (dskill - COVERAGE_REF) - cov.depth_strength[depth] + concept.fit.get(cov.id, 0.0)
             + formation_cover_points(formation, cov)
             - defense_tag_points(def_tags, "pass", depth, "play_action" if concept.play_action else ("screen" if concept.id == "screen" else None))
             + blitz.coverage_penalty * 0.6 - (BLITZ_PROTECT_OPENNESS_COST if protect else 0.0)
             + plan_off - plan_def + coach_points(oc_quality) - dc_points(dc_quality) + pa_bonus
             + (concept.fit_blitz if blitz.extra_rushers else 0.0) - (PRESS_DEPTH[depth] if pressed_man else 0.0)
             - STAR_ATTENTION * max(0.0, skills.get(id(t), skill_mean) - skill_mean)
             - TARGET_FATIGUE * max(0.0, (workload or {}).get(t.id, 0) - TARGET_COMFORT)
             - ((DOUBLE_BRACKET * qd if t.id in bracket_ids else -DOUBLE_SPILL * qd) if bracket_ids else 0.0)
             - (Tuning.MATCH_COV.get(cov.id, 0.0) + (Tuning.MATCH_BLITZ if blitz.extra_rushers else 0.0) if in_game else 0.0)
             - (Tuning.SPRINT_OPEN if sprint else 0.0)                       # ... mais lance en courant, sur une moitié de terrain
             - Tuning.RZ_MATCH * Tuning.RZ_PASS * squeeze - KNOWN_OPEN * (known - baited)
             + rng.gauss(0, Tuning.OPEN_NOISE))
        perceived = o + rng.gauss(0, noise_sd) + (FAV_READ if t is fav else 0.0) - (FEAR_OPEN * respect(fear, aware) if d is feared else 0.0)
        reads.append({"read": i + 1, "target": t.id, "name": t.name, "position": t.position, "open": round(perceived, 1)})
        if best is None or perceived > best[1]:
            best = (t, perceived, o, d, i)
        if perceived >= threshold - 1.5 * i:
            chosen, chosen_o, chosen_d = t, o, d
            reads[-1]["thrown"] = True
            break
    if chosen is None:
        if (pressured and rng.random() < Tuning.NO_TARGET_AWAY) or (not pressured and best is not None and best[1] < Tuning.SAFE_MIN and rng.random() < clip(Tuning.SAFE_AWAY + 0.01 * (aware - 75.0), 0.05, 0.9)):
            return PassResult("throwaway", 0, qb, flags=flags + ["throw_away"], reads=reads, matchups=matchups)
        chosen, _, chosen_o, chosen_d, idx = best
        reads[idx]["thrown"] = reads[idx]["forced"] = True
        flags.append("forced_throw")
    chosen_o += read_edge(read_ok, Tuning.READ_EDGE, Tuning.READ_P_REF)
    # 4. lancer
    pressure_penalty = Tuning.COMP_PRESSURE * (0.3 if concept.id == "screen" else 1.0)
    # le contexte (plan de jeu, préparation, tags, zone rouge) ferme les fenêtres, mais moins qu'un corner supérieur : ni les ballons manqués ni les interceptions n'en dépendent autant
    context = plan_off - plan_def - defense_tag_points(def_tags, "pass", depth, None) - Tuning.RZ_MATCH * Tuning.RZ_PASS * squeeze
    seen = chosen_o - (1.0 - Tuning.COMP_CONTEXT) * context
    open_c = seen if seen < 0 else Tuning.COMP_OPEN_HIGH * seen
    p_comp = clip(Tuning.COMP_BASE[depth] + fit_comp + Tuning.COMP_OPEN_SLOPE * open_c + Tuning.COMP_ACC_SLOPE * (acc - Tuning.COMP_ACC_CENTER) + Tuning.COMP_AWARE_SLOPE * (aware - Tuning.COMP_AWARE_CENTER)
                  - (pressure_penalty if pressured else 0.0) + 0.002 * (chosen["catching"] - 85) + (Tuning.RR_COMP * (chosen["route running"] - 84) if chosen.position in ("WR", "TE") else 0.0) + concept.comp_adj + (Tuning.MATCH_COMP if in_game else 0.0), 0.04, 0.95)
    if chosen is fav:
        p_comp = clip(p_comp + FAV_COMP, 0.04, 0.95)
    if chosen_d is not None and "big_hitter" in chosen_d.traits:
        p_comp = clip(p_comp - HIT_BREAK, 0.04, 0.95)
    profile = 1.0 if concept.air_scale < 1.0 else air_profile(chosen)                # un écran reste un écran, quel que soit le receveur
    p_comp = clip(p_comp - Tuning.WR_AIR_CATCH * max(0.0, profile - 1.0), 0.04, 0.95)
    matchups.update(open=round(chosen_o, 1), p_complete=round(p_comp, 3))
    mu, sd, lo, hi = Tuning.AIR[depth]
    from FootballEngine.plays2d import _unlearned                  # import tardif : plays2d importe ce module
    mu *= concept.air_scale * profile * concept.air_mult * _unlearned(chosen, concept.id)[0]       # jeu mal su : route coupée trop court, comme dans le 2D
    hi = int(round(hi * max(1.0, profile)))
    if pressured and depth != "short" and "checkdown" in q.traits:      # sous pression : la sortie courte
        mu *= CHECK_AIR
    if depth != "short":                                       # un bras fort met le ballon plus loin dans la fenêtre
        mu *= 1.0 + ARM_AIR * (q["arm_talent"] - ARM_REF)
    if rng.random() < p_comp:
        short_screen = concept.air_scale < 1.0
        air = int(clip(rng.gauss(mu, sd * min(1.0, concept.air_scale + 0.4)), -3 if short_screen else lo, 6 if short_screen else hi))
        tackle = _avg(p.mix(tackle=.6, speed=.2, awareness=.2) for p in (dfn.lb + dfn.s + dfn.cb)[:5])
        shiftiness = chosen.mix(agility=.4, speed=.3, trucking=.3)
        yac_mean = (Tuning.YAC[depth] + concept.yac) * fit_yac * (Tuning.MATCH_YAC.get("screen" if short_screen else depth, 1.0) if in_game else 1.0) * clip(1 + 0.025 * (shiftiness - tackle), 0.4, 1.9) * clip(math.exp(Tuning.YAC_OPEN * fit_open * chosen_o), 0.2, Tuning.YAC_OPEN_MAX)
        if chosen.position == "RB":
            yac_mean *= Tuning.RB_YAC
        if short_screen and blitz.extra_rushers > 0:       # l'écran part derrière les rushers : plus ils sont nombreux, plus il y a d'espace
            yac_mean *= 1.0 + SCREEN_ONE_MORE + Tuning.SCREEN_BLITZ_YAC * (blitz.extra_rushers - 1)
        yac = rng.gammavariate(Tuning.YAC_SHAPE, max(0.1, yac_mean) / Tuning.YAC_SHAPE)       # médiane bien sous la moyenne, longue queue (comme le 2D : médiane 2, p90 12 yards)
        if yac >= 12.0:
            flags.append("explosive")
        if chosen_d is not None and "gambler" in chosen_d.traits and rng.random() < GAMBLE_BEATEN:      # il a sauté sur la route et l'a ratée
            yac += rng.expovariate(1.0 / GAMBLE_YARDS)
        if "out_of_bounds" in chosen.traits:
            yac *= 0.85
        total = min(int(round(air + yac)), yards_to_goal)
        res = PassResult("complete", total, qb, chosen, chosen_d, flags, reads, matchups, air_yards=air)
        pool = dfn.lb + dfn.s + dfn.cb
        hitter = chosen_d if chosen_d is not None and "peanut" in chosen_d.traits else None
        if in_game and total < yards_to_goal and pool and rng.random() < fumble_chance(Tuning.CATCH_FUMBLE_RATE, chosen) * punch(hitter):
            res.tackler, res.fumble_lost = hitter or rng.choice(pool), True
            start = 100 - yards_to_goal
            res.fumble = own_recovery(rng, [p for p in off.wrs + off.tes + off.rbs + off.ol if p is not chosen], rng.choice([p for p in pool if p is not res.tackler] or pool), start + total, "pass")
            if res.fumble.kept:
                res.fumble_lost, res.yards = False, res.fumble.x - start
        return res
    bold = (GUN_INT if "gunslinger" in q.traits else 1.0) * (CHECK_INT if pressured and "checkdown" in q.traits else 1.0)
    bold *= (GAMBLE_INT if chosen_d is not None and "gambler" in chosen_d.traits else 1.0) * (FAV_FORCED_INT if chosen is fav and chosen_o < 0 else 1.0)
    if rng.random() < bold * fit_int * (Tuning.MATCH_INT if in_game else 1.0) * clip(Tuning.INT_DEPTH[depth] * (Tuning.INT_BASE - Tuning.INT_OPEN_SLOPE * max(chosen_o - (1.0 - Tuning.INT_CONTEXT) * context, Tuning.INT_OPEN_FLOOR) + (Tuning.INT_PRESSURE if pressured else 0.0))
                           + Tuning.INT_AWARE * (80 - aware) - Tuning.INT_ACC * (acc - 85)
                           + (ARM_INT * max(0.0, ARM_REF - q["arm_talent"]) if depth == "deep" else 0.0), Tuning.INT_FLOOR * clip(1.0 - max(0.0, chosen_o) / Tuning.INT_FLOOR_OPEN, 0.1, 1.0) * clip(1.0 - Tuning.INT_FLOOR_AWARE * (aware - 81.0), 0.4, 1.8), 0.30):
        taker = chosen_d if chosen_d else (dfn.s + dfn.cb + dfn.lb)[0]
        back = int(clip(rng.gauss(7, 9), 0, 45))
        return PassResult("interception", 0, qb, chosen, taker, flags, reads, matchups, return_yards=back)
    dpi = rng.random() < Tuning.DPI_RATE[depth] * clip(1 - chosen_o / 25, 0.3, 2.0)
    return PassResult("incomplete", 0, qb, chosen, chosen_d, flags + (["dpi"] if dpi else []), reads, matchups, dpi=dpi)


# ----------------------------------------------------------------------------- coups de pied
def field_goal_probability(distance: int, kicker: Optional[Player], coach_bonus: float = 0.0) -> float:
    pts = [(20, 0.99), (30, 0.96), (40, 0.89), (45, 0.83), (50, 0.75), (55, 0.60), (60, 0.38), (65, 0.15), (70, 0.03)]
    if distance <= pts[0][0]:
        base = pts[0][1]
    elif distance >= pts[-1][0]:
        base = pts[-1][1]
    else:
        base = next(a[1] + (b[1] - a[1]) * (distance - a[0]) / (b[0] - a[0]) for a, b in zip(pts, pts[1:]) if a[0] <= distance <= b[0])
    skill = kicker.mix(kick_accuracy=.6, kick_power=.4) if kicker else 70.0
    p = clip(base + 0.006 * (skill - 82) * (1.4 if distance > 45 else 0.6) + coach_bonus, 0.01, 0.995)
    return p if distance <= 66 else max(0.0, p * (74 - distance) / 8.0)      # au-delà de 66 yards la jambe ne suit plus, même la meilleure (sans quoi un très bon kicker garde 15 % à 97 yards)


def punt_leg(punter: Optional[Player], coach_bonus: float = 0.0) -> float:
    """Distance moyenne d'un punt tapé à fond ; le point de chute se joue dans FootballEngine/punts.py."""
    power = punter.mix(kick_power=.6, kick_accuracy=.4) if punter else 70.0
    return 46 + 0.35 * (power - 80) + coach_bonus
