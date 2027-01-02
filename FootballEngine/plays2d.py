"""
Jeux joués en 2D (phase 2D-C, premier lot) : les positions et les trajectoires DÉCIDENT du résultat.

Lot actuel (volontairement réduit) :
    courses   inside gauche / centre / droite, outside gauche / droite ;
    passes    courte, intermédiaire, longue (concepts génériques) ;
    play action  post et bootleg.
Les autres jeux (draw, counter, sneak, slant, mesh, écran, curl...) restent résolus par le moteur abstrait (resolve.py) : Game(engine="2d")
choisit le moteur action par action avec `supports()`.

Contrat : mêmes entrées que resolve.resolve_run / resolve_pass (+ ligne de mêlée et position du ballon en largeur), même sortie
(RunResult / PassResult) + une `trace` optionnelle (positions par pas de 0,1 s) que la simulation ne relit jamais.

Ce qui vient du moteur abstrait (pour garder les mêmes équilibres) :
    - les mêmes mélanges d'attributs pour les duels (bloqueur / défenseur, rusher / protecteur) et les mêmes points de contexte
      (coachs, tags, plans de match, adéquation formation / couverture) ;
    - la même progression de cibles du QB (resolve._targets, calibrée sur les parts de cibles NFL) et la même lecture (awareness).
Ce que l'espace décide : qui bloque qui et quand un duel est perdu, le couloir choisi par le porteur, qui arrive au contact et quand,
la séparation réelle du receveur au moment de la lecture, la balle en vol et la zone de contestation, les yards après la réception.
"""
import itertools
import math
import random
from dataclasses import replace
from typing import Dict, List, Optional, Tuple

from FootballEngine import pass_reads as PR
from FootballEngine import custom_coverage as CC, custom_pressure as CPR
from FootballEngine import block_rules as BR, protections as PROT, run_fit as RF
from FootballEngine import route_spacing as RS
from FootballEngine import run_schemes as RSC
from FootballEngine.playbook import CUSTOM_FRONT_SPOTS, CUSTOM_PRESSURES
from FootballEngine import geometry as G
from FootballEngine import knowledge as KN
from FootballEngine import motions as MOT
from FootballEngine import playbook as PB
from FootballEngine import presnap2d as PRE
from FootballEngine import resolve as R
from FootballEngine import show_blitz as SHOW
from FootballEngine import target_share as TS
from FootballEngine.playbook import (BLITZ_PROTECT_BONUS, BLITZ_PROTECT_OPENNESS_COST, FORMATIONS, Blitz, Coverage, PassConcept, RunPlay,
                                     defense_tag_points, formation_cover_points, run_bonus)
from FootballEngine.sim2d import BACK_LINE, CONTACT, DT, SCALE_TRACE, Body, Recorder, closest_approach, intercept_point, logistic

RUN_PLAYS_2D = frozenset({"inside_left", "inside_center", "inside_right", "outside_left", "outside_right", "draw", "counter_left",
                          "counter_right", "qb_sneak", "power_left", "power_right", "toss_left", "toss_right", "read_option_left",
                          "read_option_right", "reverse", "jet_sweep_left", "jet_sweep_right", "dive", "trap_left", "trap_right", "iso_left", "iso_right", "stretch_left", "stretch_right",
                          "buck_left", "buck_right", "triple_option_left", "triple_option_right", "qb_power_left", "qb_power_right",
                          "speed_option_left", "speed_option_right", "counter_read_left", "counter_read_right", "power_read_left", "power_read_right", "rpo_bubble_left", "rpo_bubble_right", "rpo_slant_left", "rpo_slant_right", "rpo_stick_left", "rpo_stick_right", "zone_slice_left", "zone_slice_right", "lead_stretch_left", "lead_stretch_right", "duo_left", "duo_right", "crack_toss_left", "crack_toss_right", "pin_pull_left", "pin_pull_right", "wham_left", "wham_right", "gt_counter_left", "gt_counter_right", "power_1b_left", "power_1b_right", "counter_lead_left", "counter_lead_right", "inside_veer_left", "inside_veer_right", "midline_left", "midline_right", "load_option_left", "load_option_right", "rpo_glance_left", "rpo_glance_right", "rpo_pop_left", "rpo_pop_right", "qb_draw"})
PASS_CONCEPTS_2D = frozenset({"short", "intermediate", "deep", "pa_post", "pa_boot", "screen",
                              "slant", "mesh", "hitch", "curl", "dig", "out", "flood", "post", "verticals", "corner",
                              "stick", "smash", "drive", "y_cross", "comeback", "double_move", "pa_leak",
                              "spacing", "shallow", "bubble_screen", "swing", "choice", "levels", "dagger", "angle", "mills", "wheel", "fade",
                              "deep_out", "pa_cross", "pa_dig",
                              "switch", "mesh_wheel", "mesh_dig", "snag", "double_smash", "stick_nod", "fade_stop", "tunnel_screen", "slip_screen", "middle_screen", "pa_shot",
                              "texas", "y_option", "hi_lo", "sprint_out", "waggle", "sail", "bang8", "pa_texas",
                              "yankee", "deep_cross", "pa_wheel", "all_curls", "pa_drive",
                              "pa_power_cross", "pa_te_corner", "pa_sprint", "rub_pick", "rb_delay", "te_whip",
                              "glance", "pop_pass", "dino", "twin_post", "sluggo", "flea_flicker",
                              "rns_go", "rns_streak", "rns_switch", "rns_choice", "rns_slide"})


BOOT_CONCEPTS = frozenset({"pa_boot", "waggle", "sprint_out", "pa_wheel", "pa_drive", "pa_sprint"})      # le QB sort de la poche


def supports(kind: str, play: str) -> bool:
    """Le jeu est-il joué en 2D (sinon : moteur abstrait) ?"""
    return play in (RUN_PLAYS_2D if kind == "run" else PASS_CONCEPTS_2D)


DEEPEST = 108.0                             # un défenseur ne s'aligne pas et ne recule pas derrière la ligne de fond
SCREEN_ROUTES = ("rb_screen", "bubble", "tunnel", "slip", "rb_mid")
RB_OUTLETS = ("checkdown", "flat", "angle")


class T2:
    """Constantes du moteur 2D (réglées par FootballEngine.compare2d contre le moteur abstrait et les cibles NFL)."""
    # --- course : duels de blocage
    RUN_SHED, RUN_SCALE = 0.040, 9.0          # taux de dégagement par seconde à écart nul ; un écart de RUN_SCALE points le divise par e
    RUN_PUSH = 0.07                          # yd/s de recul (ou de pénétration) par point d'écart
    ST_CONTACT = 1.7                         # retours : distance à laquelle un bloqueur prend son homme en terrain ouvert (1,35 en ligne)
    ST_SHED = 0.15                           # retours de coups de pied : taux de dégagement des blocs en terrain ouvert
    NEAR_SHED = 1.6                          # un défenseur bloqué se dégage plus facilement quand le porteur passe à côté de lui
    RUN_CTX_W = 1.0                          # poids des points de contexte (coachs, tags, plans) dans chaque duel
    LB_FILL = 3.5                            # profondeur (yards au-delà de la ligne) où le linebacker attend le porteur
    LEVER = 4.0                              # points par yard de levier (bloqueur aligné du bon ou du mauvais côté de son homme)
    TURN = 1.6                               # vitesse (rad/s) à laquelle un bloqueur tourne un joueur de ligne hors de son trou, à duel égal
    FLOW, FLOW_EDGE, FLOW_MIN, FLOW_MAX = 1.8, 0.06, 0.6, 3.0          # course large : vitesse de côté du front (yards par seconde), ce qu'en retire un point d'avantage du bloqueur, minimum et maximum
    DRIVE_UP = 0.6                           # ... et recule (yards par seconde) : c'est le but de la prise à deux
    DRIVE2 = 1.5                             # double-team : un joueur de ligne pris à deux tourne et se déplace d'autant plus vite
    HINGE_HOLD, HINGE_LATE = 10.0, 2.0                        # hinge bien placé : avantage de l'opposition, où l'écart de force ne compte plus que pour un tiers
    PULL_HIT = 5.0                           # guard qui tire et sort son homme : il arrive lancé
    HELD_R, TWO_GAP_R = 0.85, 1.4            # portée du plaquage d'un défenseur encore bloqué ; en two-gap il tient son bloqueur à distance
    CRACK_HIT = 14.0                         # receveur qui craque un joueur de la boîte par surprise
    S_FILL = 1.5                             # ... et celle où vient le safety qui a un trou
    SPACE = -0.5                             # course : plaquage seul en espace libre, sans personne à moins de 4 yards pour aider
    PILE = 0.7                               # course : ce que chaque défenseur tout proche enlève aux yards après contact
    DOUBLE_TEAM = 6.0                        # points en plus pour un double-team
    TAG_RUN_SCALE, TAG_PASS_SCALE = 0.42, 1.0          # poids des tags défensifs (playbook) sur la course et sur la passe en 2D : la géométrie ajoute déjà un effet sur la course
    LB_REACT, DB_REACT = 0.42, 0.40          # secondes avant de lire la course (moins avec de l'awareness / le bon tag)
    # --- plaquage
    RUN_TACKLE = -0.42                        # course : écart au plaquage moyen
    TACKLE_BIAS, TACKLE_SCALE = 2.5, 16.0   # 1,5 puis 1,65 : trop de plaquages cassés (courses et réceptions) quand la ligue connaît son playbook ; 2,0 : 4,8 yards par course
    TACKLE_BEHIND = -0.7                     # plaquage par derrière
    TACKLE_ARM = -1.7                        # défenseur encore bloqué qui tend le bras
    TACKLE_CTX = 14.0                        # points de contexte pour 1 point de logit
    GANG = 0.6                               # un second défenseur au contact
    MISS_STUN = 0.7
    PURSUIT_LEAD, PURSUIT_AWARE = 0.85, 0.004 # angle de poursuite en terrain ouvert (part de l'avance prise sur le porteur) selon l'awareness
    EVADE_R, EVADE = 6.5, 1.1                # le porteur s'écarte des défenseurs libres à moins de 6,5 yards devant lui
    DIVE_R, DIVE = 2.1, -1.0
    FALL_FRONT, FALL_SIDE = 1.08, 1.1        # yards gagnés en tombant (face au plaqueur / plaqué de côté)
    RUN_DRIVE = 2.9                         # course : yards de plus en poussant sur le plaqueur avant de tomber
    DRIVE_TRUCK = 0.035                      # ... selon trucking contre tackle
    # --- protection
    RUSH_RATE, RUSH_SCALE = 0.172, 11.0        # taux de victoire d'un rusher par seconde à écart nul
    POCKET_PUSH = 0.05                       # recul de la poche par point d'écart en faveur du rusher
    PASS_DOUBLE = 12.0                       # un rusher pris à deux dès le départ gagne deux fois moins souvent
    PRESS_R = 2.7                            # un rusher libre à moins de 2,7 yards : le QB est sous pression
    SACK_BIAS, SACK_SCALE = 1.1, 40.0        # 2.2 avant que le QB rattrapé derrière la ligne compte comme un sack (27/12) ; recalé sur le moteur abstrait (~2,45 sacks par équipe et par match sur l état 2050 ; 320 matchs : 1,4 -> 1,84, 2,05 -> 2,34)
    SACK_PA, SACK_BOOT = -1.0, -2.2             # play action : le QB qui sort de la fausse remise / en bootleg échappe plus souvent
    AWAY_BASE, AWAY_AWARE, AWAY_DOMINANT, AWAY_FROM = 0.005, 0.006, 0.004, 10.0      # un QB intelligent jette le ballon plutôt que d'encaisser le sack (awareness, rusher dominant) : même idée que le moteur abstrait
    SACK_REACH, SACK_LUNGE = 1.72, -1.2       # le rusher peut tenter le sack d'un peu plus loin (bras tendu), moins sûr 
    # --- profondeur des routes (profil du receveur, sortie des backs)
    WR_DEPTH = 1.0                           # profondeur moyenne des routes des WR (le profil du receveur s'y ajoute : resolve.air_profile)
    RB_SHIFT = 9.0                           # yards ajoutés aux routes de sortie des backs (partis du backfield, ils finissaient derrière la ligne)
    SCREEN_SHIFT = 3.0                       # idem pour l'écran du back (toujours derrière la ligne)
    RB_SLOW = 1.0                            # part de sa vitesse qu'un back garde en attrapant (réception face au jeu, sans extension)
    RB_REACT, RB_REACT_R = 0.1, 7.0          # secondes avant que les défenseurs à moins de RB_REACT_R yards réagissent à la passe de soupape
    RB_YAC = 8.0                             # points de contexte en moins contre un back après la réception (face à des linebackers, en espace)
    DEEP_FROM, THR_DEEP = 20.0, 1.0          # au-delà de DEEP_FROM yards, le QB exige THR_DEEP yards de fenêtre en plus
    # --- correspondance avec le moteur de ligue (mesurée joueur par joueur et équipe par équipe)
    SKILL_CTX = 0.7                          # poids du terme « receveur contre défenseur » du moteur de ligue dans le contexte (l'espace seul pesait trop peu le talent)
    ERR_ACC, ERR_QB, ERR_BASE = 0.040, 87.0, 0.79          # imprécision du lancer : par point de précision, autour d'un titulaire moyen, et la sienne
    FATIGUE = 2.0                            # receveur déjà très visé dans le match : la défense le surveille (x resolve.TARGET_FATIGUE)
    MAX_AIR, FAR_PENALTY = 28.0, 7.0         # au-delà de MAX_AIR yards en l'air, le QB hésite (FAR_PENALTY yards de fenêtre en moins)
    RUSH_SHUFFLE = 0.0                       # chance que les valeurs de rush soient redistribuées entre les rushers à chaque action : le front garde son niveau, sans que le même joueur fasse tous les sacks
    RUSH_NOISE = 10.0                        # aléa de chaque duel de protection (points)
    SHOW_DELAY = 0.65                        # blitz montré : le blitzeur est déjà à la ligne, il part presque au snap
    SHOW_BAIL = 0.45                         # blitz montré puis abandonné : temps de retard du défenseur qui recule
    HOT_TIME = 1.4                          # attaque ajustée au blitz montré : la route chaude est regardée dès ce moment
    SHOW_LATE = 0.50                         # ... et il reste en retard sur sa zone ou son homme
    HOT_PICKUP = 8.5                         # protection annoncée à la ligne : chacun sait qui il prend (contre un bluff, elle est annoncée sur des joueurs qui reculent : elle ne sert à rien)
    HOT_THR = 4.5                            # la route chaude part même dans une petite fenêtre : gain court mais sûr contre le blitz, dans les pieds de la défense contre un bluff
    BLITZ_DELAY = 0.8                        # un blitzeur (LB, CB, S) part de plus loin : il déclenche après le snap
    INT_CB, INT_S = 1.0, 0.9                 # répartition des interceptions entre corners et safeties
    # --- lecture et lancer
    READ_DT = 0.50
    KEY_FOOLED = 9.0                         # clé mal lue : yards de fenêtre qu'il croit voir en plus
    WINDUP = 0.2                             # secondes entre la décision et le ballon qui part
    WAIT_ROUTE, WAIT_MAX = 1.3, 3.0          # le QB attend la cassure d'une route au plus ce temps, et jamais au-delà de WAIT_MAX secondes après le snap
    EARLY, EARLY_AWARE = 1.4, 0.04           # yards avant la cassure où il sait déjà lancer (plus avec de l'awareness)
    THR_BASE, THR_ACC, THR_STEP = -2.0, 0.04, 0.55   # séparation (yards) que le QB exige, selon sa précision et le rang de la lecture
    OPEN_NOISE, MISREAD_NOISE = 0.8, 6.0
    CTX_WIN = 0.12                           # yards de fenêtre par point de contexte (concept contre couverture, tags, plans)
    CTX_LAG = 0.022                          # secondes de retard du défenseur par point de contexte
    MAN_LAG, MAN_SLOPE = 0.22, 0.012         # retard en couverture individuelle (route running contre man coverage)
    ZONE_REACT = 0.20
    BALL_REACT = 0.10                        # temps de réaction des défenseurs quand la balle part
    ERR_DIST, ERR_DIST_FROM = 0.18, 18.0                  # l'imprécision grandit avec la distance réelle du lancer (+18 % par 10 yards au-delà de 18)
    ERR_SHORT, ERR_MID, ERR_DEEP = 0.83, 1.40, 1.75          # imprécision du lancer (yards) par profondeur (calé sur ~65 % de réussite, comme le moteur de ligue)
    ERR_PRESSURE = 2.0                       # lancer sous pression : imprécision multipliée (1,45 : 53 % de réussite et presque autant de yards que dans une poche propre)
    CATCH_R, PLAY_R = 1.35, 1.45
    CATCH_BASE, CATCH_SKILL, CATCH_DIST = 0.985, 0.004, 0.09
    CONTEST_BIAS, CONTEST_DIST, CONTEST_SCALE = -1.0, 1.3, 14.0       # -1,5 : réussite du 2D trop loin sous le moteur de ligue
    READ_EDGE, READ_P_REF = 0.0, 0.62        # (20 -> 24 avec les plaquages plus sûrs : +10 d awareness rapporte toujours ~0,28 yard par dropback, 39 % de la précision) voir Tuning.READ_EDGE : points de contexte gagnés / perdus selon la lecture du QB ; le 2D lit un peu moins souvent (mouvement, fenêtres)
    QB_CTX, SACK_MOB = 0.4, 0.02             # poids du QB propre au 2D : anticipation (fenêtres), mobilité face au sack
    INT_SHARE = 0.107
    INT_STRAY = 0.16                        # ballon hors de portée du receveur : chance qu'un défenseur proche l'intercepte (avant sa qualité de mains)
    CATCH_SHORT = 0.0            # passes courtes : part des ballons bien lances que le recepteur lache en plus (neutre depuis le recalage de la passe)
    INT_DEPTH = {"short": 0.45, "intermediate": 1.5, "deep": 1.05}     # interceptions selon la profondeur : x3 du court au profond (NFL : ~1,2 % / 2,2 % / 4,5 % des passes) ; calé sur le moteur de ligue : ~0,73 par équipe et par match
    DPI_MULT = 12.0                          # interférence sifflée sur un ballon disputé que le défenseur casse (x taux abstrait par profondeur)
    SCRAMBLE_BASE, SCRAMBLE_SPEED = 0.12, 0.012     # le QB sort de la poche et court quand un couloir s'ouvre (NFL : ~5 % des dropbacks)
    SCRAMBLE_SEEN_MAN, SCRAMBLE_SEEN_ZONE = 1.4, 0.8      # le QB part : temps avant qu'un défenseur en couverture lâche son homme / sa zone (awareness 75) ; à 0, un QB rapide gagnait 2,5 yards (NFL ~7)
    SCRAMBLE_SLIDE = 6.0                     # il ne glisse qu'à partir de tant de yards au-delà de la ligne
    SCRAMBLE_CLEAR = 3.2                     # pas de défenseur libre à moins de cette distance pour sortir de la poche en courant
    SCRAMBLE_WIN = -5.0                       # sans pression : il ne court que si sa meilleure fenêtre est négative
    SACK_FUMBLE = R.Tuning.SACK_FUMBLE_RATE  # ballon lâché sur un sack
    THROWAWAY = 0.12
    FORCE_MIN, SAFE_AWAY = -7.0, 0.10          # fin de progression sans pression : sous -3,5 yards de fenêtre, ballon jeté dehors (selon l'awareness ; -2,2 / 0,30 : ~10 % de passes jetées)
    SIDELINE = 4.0                           # à moins de 4 yards de la touche, un porteur rattrapé sort du terrain
    # points de contexte par concept / par course (réglés automatiquement : compare2d.calibrate_concepts / calibrate_runs)
    # recalés le 25 décembre 2026 sur la valeur de chaque concept EN MATCH (900 matchs, corrigée de l'attaque, de la défense et de la situation) : le curl donnait 11,7 yards par passe
    # et une équipe qui en faisait son jeu de base dépassait 40 points par match ; chaque concept garde environ un tiers de son écart à la moyenne de sa profondeur
    # 27 décembre 2026, après la revue des tracés : sail, shallow, levels, pa_drive, waggle, pop_pass et sprint_out recalés sur leur valeur d'avant (play_lab) ;
    # shallow et pop_pass gardent une partie de leur gain : le ramener entièrement doublait presque les pertes de balle
    CONCEPT_ADJ: Dict[str, float] = {}        # vide : un concept vaut ce que valent ses routes et ses lectures (décembre 2026), comme les courses ; un jeu du joueur est jugé pareil
    RUN_ADJ: Dict[str, float] = {}            # recalage par jeu : vide depuis que les blocs, les lectures et les feintes sont joués sur le terrain (décembre 2026) ; un jeu trop fort ou trop faible se corrige dans son schéma, pas ici
    SLOW_SHORT, SLOW_MID, SLOW_DEEP = 0.80, 0.59, 0.49        # vitesse gardée à la réception
    YAC_CTX = -20.0                          # points de contexte du receveur après la réception (négatif : pris de face, plaquages plus sûrs) ; à 0, 3 % des passes faisaient 40 yards et plus
    YAC_SHORT = 6.0                          # passes courtes : le receveur attrape en mouvement, plus de yards après la réception
    PA_EXTRA = 0.05
    # sprint out (le QB sort sans fausse remise) : il contourne le blitz et ne lit qu'un côté ; en échange il lance en courant, un blitz de ce côté n'est pas pris
    # par la protection automatique, et les zones tournent avec lui (la défense n'a que la moitié du terrain à défendre)
    SPRINT_READ = 0.10                       # un seul côté à lire : probabilité de bonne lecture en plus
    SPRINT_ERR, SPRINT_ERR_AGILITY = 1.15, 0.008       # dispersion du lancer en courant, réduite par l'agilité du QB (par point au-dessus de 75)
    SPRINT_FREE = 9.0                        # yards dont le safety seul au fond glisse de ce côté
    SPRINT_ROTATE = 6.0                      # yards dont chaque zone glisse vers le côté où sort le QB
    BACKWARD, BACKWARD_PENALTY = 0.8, 200.0  # un receveur à moins de 0,8 yard devant le QB n'est pas une cible : il attend qu'il avance, ou lit le suivant
    SCREEN_AHEAD, SCREEN_WAIT = 2.5, 2.6     # écran : le receveur est au moins 2,5 yards devant le QB et presque arrivé ; au-delà de 2,6 s, le QB n'attend plus
    SCREEN_CONVOY, SCREEN_READ = 3, 0.35     # OL qui sortent ; temps moyen avant que la défense lise l'écran
    SCREEN_YAC = {"rb_mid": 26.0, "slip": 16.0}       # au milieu, on plaque de tous les côtés : casser un plaquage y est plus rare
    SCREEN_TOUCH = 0.82                      # vitesse d'une passe d'écran
    SCREEN_DROP = 2.0                        # écran du back : le QB recule plus loin pour attirer les rushers
    SCREEN_RELEASE_BACK = 0.9                # ... au même moment pour un écran du back : à 1,15 s ses bloqueurs partaient trop tard pour être devant lui à la réception
    SCREEN_RELEASE = 0.9                     # écran : les OL lâchent leurs blocs
    UNLEARNED_FROM = 47.0                    # jeu mal su : sous cette maîtrise (moyenne de la ligue : knowledge.NEUTRAL_OFFENSE)
    UNLEARNED_DEPTH = 0.005                  # ... profondeur perdue par point de maîtrise manquant
    UNLEARNED_DELAY = 0.008                  # ... et retard au départ (s) par point
    PA_DL_BITE = 0.9                        # la ligne défensive joue la course pendant la fausse remise
    MAX_T = 12.0
    # --- 3e essai : routes converties à la ligne du 1er essai, lecture du QB
    STICKS_MAX = 12.0                        # au-delà de 3e & 12, pas de conversion (on prend ce qui vient)
    STICKS_DEPTH = 1.0                       # la route se pose 1 yard au-delà de la ligne
    RZ_GOAL = 12                             # à 12 yards ou moins de l'en-but : routes et lecture visent l'en-but
    STICKS_READ = 2.5                        # yards de fenêtre perçue en plus (ou en moins) selon que le receveur est au-delà de la ligne


def _ctx_coach(oc_quality, dc_quality):
    return R.coach_points(oc_quality) - R.dc_points(dc_quality)


def _rushers(dfn, blitz: Optional[Blitz]):
    groups = {"dl": dfn.dl, "lb": dfn.lb, "cb": dfn.cb, "s": dfn.s}
    mine = CUSTOM_PRESSURES.get(blitz.id) if blitz is not None else None
    if mine:                                                    # pression du joueur : exactement ceux qu'il envoie, de 0 à 11
        out = []
        for r in mine["rushers"]:
            group, i = r["who"].rstrip("0123456789"), int(r["who"].lstrip("dlbcs")) - 1
            if i < len(groups[group]):
                out.append(groups[group][i])
        return out
    rushers = list(dfn.dl)
    if blitz is not None and blitz.extra_rushers:
        rushers += PB.blitzers(blitz, dfn)
    return rushers


HOT_EXEMPT = frozenset({"screen", "bubble_screen", "tunnel_screen", "slip_screen", "middle_screen", "swing"})     # déjà une réponse au blitz
STICK_ROUTES = frozenset({"hitch", "stick", "curl", "out", "quick_out", "quick_in", "dig"})


READ_CUSHION = 5.5    # yards que le safety garde au-dessus du #2 pendant sa lecture
READ_DEPTH = 8.0      # yards : au-delà, le #2 est « vertical »


def _show(dfn, rushers, def_slots, los: float, ball_y: float) -> list:
    """Blitz montré : joueurs montés à la ligne avant le snap (retourne ces joueurs)."""
    shown = SHOW.shown_players(dfn, rushers, ball_y, def_slots)
    SHOW.walk_up(def_slots, shown, los, ball_y)
    return shown


def _mark_show(w: "World", shown):
    """Au snap : le vrai blitzeur est déjà lancé, celui qui recule part en retard."""
    for p in shown:
        d = w.body(p)
        if d is None:
            continue
        if d.job is not None and d.job.kind == "rush":
            d.info["shown"] = True
        else:
            d.info["bail"] = T2.SHOW_BAIL * (1.0 - 0.012 * (d.attr("awareness") - 75.0))


def _escape_lane(w: "World", qb: Body) -> Optional[int]:
    """Couloir de sortie du QB (0 tout droit, +1 / -1 vers une touche) : aucun rusher libre dedans, les rushers bloqués ne le ferment qu'au contact."""
    for side in (0, 1, -1):
        ux, uy = _unit(1.0, 0.9 * side)
        closed = False
        for d in w.dfn:
            if d.state == "down" or d.stun > 0:
                continue
            ahead = (d.x - qb.x) * ux + (d.y - qb.y) * uy
            off = abs(-(d.x - qb.x) * uy + (d.y - qb.y) * ux)
            if 0.0 < ahead < 6.0 and off < (0.9 if d.pair is not None else 2.0) or d.pair is None and qb.dist(d) < T2.SCRAMBLE_CLEAR:      # un homme libre à portée : il serait plaqué avant d'avoir démarré
                closed = True
                break
        if not closed:
            return side
    return None


KEEP_WIN, KEEP_FROM, KEEP_RUN, KEEP_LEGS = 1.0, 6.5, 0.45, 0.012          # sprint out : fenêtre (yards) sous laquelle il préfère courir, distance à la ligne, chance de garder le ballon et part des jambes


def _edge_clear(w: "World", qb: Body) -> bool:
    """Le QB sorti de la poche a-t-il le champ libre devant lui ? Personne de dégagé dans les six yards, du côté où il court."""
    ux, uy = _unit(1.0, 0.5 if qb.vy > 0 else -0.5)
    return not any(d.pair is None and d.state != "down" and 0.0 < (d.x - qb.x) * ux + (d.y - qb.y) * uy < 6.0 and abs((d.y - qb.y) * ux - (d.x - qb.x) * uy) < 2.5 for d in w.dfn)


def _hot_route(w: "World", routes: dict, order_of) -> Optional[Body]:
    """Receveur chaud face à un blitz montré : le slot, sinon le TE, sinon le premier receveur de la progression."""
    pool = [b for b in w.off if b.group in ("WR", "TE") and routes.get(b.label, "hitch") != "block"]
    if not pool:
        return None
    slot = {"SL": 0, "SR": 0, "SL2": 1, "Y": 2}
    return min(pool, key=lambda b: (slot.get(b.label, 3), order_of(b)))


def _send(w: "World", dfn, blitz: Optional[Blitz]):
    """Pression du joueur : chemin (trou visé) et départ de chaque rusher."""
    mine = CUSTOM_PRESSURES.get(blitz.id) if blitz is not None else None
    if not mine:
        return
    for r, p in zip(mine["rushers"], _rushers(dfn, blitz)):
        d = w.body(p)
        if r["path"] != "free":
            gap, side = r["path"].rsplit("_", 1)
            d.info["gap_y"] = w.ball_y + CPR.GAPS[gap] * (1 if side == "left" else -1)
        if r["timing"] == "delayed":
            d.info["hold"] = CPR.DELAY


def _rush_path(w: "World", d: "Body", t: float, los: float) -> bool:
    """Vrai tant que le rusher attend son départ ou vise son trou ; ensuite il va sur sa cible comme les autres."""
    if t < d.info.get("hold", 0.0):
        d.hold(0.2)
        return True
    if "gap_y" in d.info and d.x > los - 0.5:
        d.steer(los - 1.2, d.info["gap_y"], arrive=False)
        return True
    return False


def _unlearned(p, play_id: str) -> Tuple[float, float]:
    """
    Maîtrise du jeu visible dans l'espace (en plus des points d'attributs) : un jeu mal su (sous T2.UNLEARNED_FROM, typiquement un rookie ou
    un joueur qui arrive sur un jeu hors de la base offense), le receveur coupe sa route un peu trop court et part avec un temps de retard
    (jusqu'à -15 % de profondeur et +0,25 s). Aucun tirage.
    Retourne (facteur de profondeur, retard au départ en secondes).
    """
    if p is None:
        return 1.0, 0.0
    gap = T2.UNLEARNED_FROM - KN.mastery_of(p, play_id)
    if gap <= 0:
        return 1.0, 0.0
    return 1.0 - min(0.15, gap * T2.UNLEARNED_DEPTH), min(0.25, gap * T2.UNLEARNED_DELAY)


FEATURE_WORTH = 0.05        # part des ballons à gagner pour que l'échange en vaille la peine
FEATURE, FEATURE_GAP, FEATURE_MAX = 0.65, 0.03, 0.90          # le coordinateur place son meilleur receveur là où va la première lecture (dans le slot s'il le faut) : souvent, et plus encore s'il est nettement au-dessus


def feature_star(off, concept: PassConcept, formation: str, oc_quality: float, rng) -> bool:
    """
    Le premier receveur ne reste pas toujours à l'extérieur : quand le jeu envoie surtout le ballon au slot (ou de l'autre côté), le coordinateur échange les deux
    receveurs avant de s'aligner (parts mesurées : target_share). Change l'ordre de off.wrs (donc l'alignement que la défense voit). Rend True si les places ont changé.
    """
    if len(off.wrs) < 2 or concept.read_labels or concept.id not in PR.READS:
        return False
    shares = TS.table().get(concept.id) or {}
    best = max(range(len(off.wrs)), key=lambda k: shares.get(f"WR{k}", 0.0))
    star = next((p for p in off.wrs if p.id == off.star), off.wrs[0])          # la tête du depth chart : c'est le coach qui dit qui est son premier receveur
    mine = off.wrs.index(star)
    if mine == best or shares.get(f"WR{best}", 0.0) < shares.get(f"WR{mine}", 0.0) + FEATURE_WORTH:
        return False
    first_player = off.wrs[best]
    gap = R._receiver_skill(star, concept.depth) - R._receiver_skill(first_player, concept.depth)
    if rng.random() >= R.clip(FEATURE + FEATURE_GAP * gap + 0.004 * (oc_quality - 60.0), 0.0, FEATURE_MAX):
        return False
    off.wrs[mine], off.wrs[best] = off.wrs[best], off.wrs[mine]
    return True


SIDE_NOISE = 5.0           # points : le QB choisit son côté sur ce qu'il voit avant le snap, pas à coup sûr


def _best_side(w, off, concept: PassConcept, rng):
    """
    Deux receveurs courent la même route (mesh, quatre verticales, hitch des deux côtés) : le QB ne regarde pas toujours le même. Avant le snap il choisit le meilleur
    duel : son receveur, le défenseur en face, l'espace qu'il lui laisse.
    """
    def edge(p):
        b = w.body(p)
        if b is None:
            return -99.0
        near = min((d for d in w.dfn if d.job is None or d.job.kind != "rush"), key=lambda d: d.dist(b), default=None)
        cover = near.p.mix(man_coverage=.4, zone_coverage=.3, speed=.3) if near is not None else 60.0
        room = min(8.0, near.dist(b)) if near is not None else 8.0
        return R._receiver_skill(p, concept.depth) - 0.7 * cover + 0.8 * room + (STAR_ROLE if p.id == off.star else 0.0) + rng.gauss(0.0, SIDE_NOISE)
    return sorted(R._targets(off, concept), key=lambda p: -edge(p))


HUNT_FROM, HUNT_SLOPE, HUNT_COACH, HUNT_MAX = 8.0, 0.03, 0.004, 0.60          # avance (points) d'un duel qui vaut d'être cherché, chance par point au-delà, par point de coordinateur, au plus


def _hunted_end(w, order, oc_quality: float, rng):
    """
    Un tight end plus rapide ou plus adroit que le linebacker ou le safety placé face à lui : c'est un duel qu'un coordinateur va chercher, et la progression commence par lui.
    Plus l'écart est grand et le coordinateur bon, plus c'est fréquent. Rend le joueur, ou None.
    """
    best, by = None, HUNT_FROM
    for p in order:
        b = w.body(p)
        if b.group != "TE" or not b.route or b.info.get("chip") or b.info.get("route") in ("checkdown", "block"):
            continue
        near = min((d for d in w.dfn if d.group in ("LB", "S") and (d.job is None or d.job.kind != "rush") and not (d.job is not None and d.job.deep)), key=lambda d: d.dist(b), default=None)
        if near is None or near.dist(b) > 9.0:
            continue
        gap = p.mix(speed=.4, route__running=.25, catching=.2, size=.15) - near.p.mix(speed=.4, man_coverage=.3, zone_coverage=.2, awareness=.1)
        if gap > by:
            best, by = p, gap
    if best is None or rng.random() >= R.clip(HUNT_SLOPE * (by - HUNT_FROM) + HUNT_COACH * (oc_quality - 60.0), 0.0, HUNT_MAX):
        return None
    return best


def _progression(w, off, concept: PassConcept, rng, roll: float = 0.0):
    """Ordre de lecture du QB. Concept du joueur : le sien ; concept du livre : celui de ses routes (pass_reads)."""
    if not concept.read_labels:
        if concept.id in PR.READS:
            return PR.order(concept.id, [b for b in w.off if b.group in ("WR", "TE", "RB")], _best_side(w, off, concept, rng), roll, w.ball_y)
        return R._targets_2d(off, concept, rng)
    by_label = {b.label: b.p for b in w.off if b.group in ("WR", "TE", "RB")}
    out = [by_label[lab] for lab in concept.read_labels if lab in by_label]
    return out


def _shift(w, dfn, coverage_id: str, rushers, off_slots, press: bool, matchups, start: Optional[dict], then_motion: bool) -> None:
    """Shift d'un jeu du joueur (`start` : étiquette -> place avant le shift) : la défense s'aligne d'abord sur ce premier alignement, puis se remet en place (presnap2d.shift)."""
    if not start:
        return
    first = [replace(s, x=w.los + start[s.label][0], y=G.clamp(w.ball_y + start[s.label][1], 2.0, G.FIELD_W - 2.0), side=(start[s.label][1] > 0) - (start[s.label][1] < 0))
             if s.label in start else s for s in off_slots]
    seen, _ = G.defense_alignment(dfn, coverage_id, rushers, first, w.los, w.ball_y, press, matchups)
    PRE.shift(w, {s.label: (s.x, s.y) for s in first if s.label in start}, seen, then_motion, 70.0 if dfn.known is None else dfn.known)


def presnap_look(off, dfn, formation: str, coverage_id: str, blitz: Optional[Blitz], press: bool, los: float, ball_y: float = G.MID,
                 motion: Optional[str] = None, motion_key: str = "", dc_quality: float = 60.0, show: bool = False, strength: Optional[str] = None, matchups: Optional[dict] = None,
                 spots: Optional[dict] = None, start: Optional[dict] = None) -> dict:
    """
    Alignement des deux équipes juste avant le snap (même géométrie que l'action jouée), au format d'une trace d'une seule frame : ce que
    l'attaque voit en arrivant sur la ligne (coquille à 1 ou 2 safeties, joueurs qui montent pour blitzer, press). Ne tire aucun nombre au
    hasard : regarder l'alignement ne change jamais le résultat. Avec une motion, la trace compte plusieurs images (le mouvement) et `look["motion"]` décrit ce que
    l'attaque en lit (suivi du défenseur, indice homme / zone) ; la même clé donne la même réponse que le jeu lui-même.
    """
    off_slots = G.offense_alignment(off, formation or "shotgun", los, ball_y, spots, flip=G.formation_flip(los, ball_y), strength=strength)
    rushers = _rushers(dfn, blitz)
    def_slots, jobs = G.defense_alignment(dfn, coverage_id, rushers, off_slots, los, ball_y, press, matchups)
    if motion_key:
        G.stance(def_slots, los, motion_key)
    shown = _show(dfn, rushers, def_slots, los, ball_y) if show else []
    sc = SCALE_TRACE
    slots = [(sl, "O") for sl in off_slots] + [(sl, "D") for sl in def_slots]
    frames, info = [[v for sl, _ in slots for v in (int(round(sl.x * sc)), int(round(sl.y * sc)))]], None
    if motion or start:
        w = World(random.Random(0), los, ball_y, off_slots, def_slots, jobs, False)
        _shift(w, dfn, coverage_id, rushers, off_slots, press, matchups, start, bool(motion))
        info = PRE.apply(w, motion, dc_quality, motion_key) if motion else None
        frames = getattr(w.rec, "presnap", None) or frames
    return {"dt": DT if len(frames) == 1 else round(PRE.FRAME_EVERY * DT, 2), "scale": sc, "los": los, "ball_y": round(ball_y, 2),
            "players": [{"id": sl.player.id if sl.player is not None else None, "name": sl.player.name if sl.player is not None else "",
                         "team": t, "label": sl.label, "group": sl.group} for sl, t in slots],
            "frames": frames, "ball": [[int(round(los * sc)), int(round(ball_y * sc)), 0]] * len(frames), "marks": [], "motion": info, "shown": [p.id for p in shown]}


# ----------------------------------------------------------------------------- monde d'une action
class Pair:
    """Duel de blocage en cours : edge > 0 = le bloqueur gagne."""
    __slots__ = ("b", "d", "edge", "kind", "t0", "help", "t1", "won", "face", "past", "grab", "clash")

    def chip(self, t: float, value: float):
        """Un back ou un tight end cogne le rusher en sortant : il perd son élan, d'autant plus que le choc est bon."""
        keep = 1.0 - min(0.95, CHIP_STALL * value)
        self.edge += CHIP_SET * value                                     # le choc donne aussi au tackle le temps de se placer
        if self.clash is None:
            self.t0 = t + CHIP_KNOCK * value - keep * max(0.0, t - self.t0)
        else:
            self.clash = (t + CHIP_KNOCK * value - keep * max(0.0, t - self.clash[0]), self.clash[1])

    def __init__(self, b: Body, d: Body, edge: float, kind: str, t0: float):
        self.b, self.d, self.edge, self.kind, self.t0 = b, d, edge, kind, t0
        self.help = 0
        self.clash = None                                       # blitzeur arrivé lancé : jusqu'à quand dure le choc, et la poussée de sa force
        self.past, self.grab = False, None                      # le défenseur est passé entre son bloqueur et le ballon ; jusqu'à quand le bloqueur s'accroche à lui
        self.t1, self.won, self.face = None, None, None         # quand et par qui le duel a été rompu (trace seulement)


def _arc(T: float) -> float:
    """Hauteur gagnée au sommet par un ballon qui vole T secondes (la pesanteur) : une slant est tendue, une bombe monte."""
    return 0.25 + 1.4 * T * T


class World:
    def __init__(self, rng, los: float, ball_y: float, off_slots, def_slots, jobs, record: bool):
        self.rng, self.los, self.ball_y = rng, los, ball_y
        self.edge = "squeeze"                   # ce que fait un ailier qui voit le down block : squeeze ou spill (schemes.edge_of)
        self.flow: List[float] = []             # course : déplacement moyen de la ligne, l'autre clé des linebackers
        self.trail = {}                         # course : positions du back pas à pas (ce que les linebackers voient, en retard)
        self.banjos: set = set()               # paires de défenseurs qui ont déjà vu leurs receveurs se croiser
        self.long_down = False                 # 3e ou 4e et long : tout le monde s'attend à la passe
        self.play = ""                          # le jeu de passe appelé : sa maîtrise compte dans les routes à lecture
        self.green_dog = False                  # un défenseur en individuelle dont l'homme reste bloquer part sur le QB (_green_dogs)
        self.protect = False                    # le back et le TE restent bloquer : moins de receveurs, donc des défenseurs libres pour aider
        self.off = [Body(s.player, "O", s.label, s.group, s.x, s.y, s.side) for s in off_slots]
        self.dfn = [Body(s.player, "D", s.label, s.group, min(s.x, DEEPEST), s.y, s.side) for s in def_slots]
        for b, s in zip(self.dfn, def_slots):
            if s.book is not None:
                b.info["book"] = s.book
            b.job = jobs.get(id(b.p))
        self.bodies = self.off + self.dfn
        self.by = {id(b.p): b for b in self.bodies}
        self.t = 0.0
        self.pairs: List[Pair] = []
        self.holder: Optional[Body] = None
        self.flight = None                     # (x0, y0, x1, y1, t0, t1)
        self.loose = None                      # ballon perdu : (x, y, hauteur), trace seulement
        self.rest = (los, ball_y)              # où le ballon est posé quand personne ne le tient (après une passe incomplète)
        self.rec = Recorder(self.bodies, los, ball_y, record)
        self.duels: List[Pair] = []            # tous les duels engagés (pour le résumé)
        self.helps: List[list] = []            # seconds bloqueurs des prises à deux : [bloqueur, défenseur, début, fin, duel] (trace)
        self.rec.helps = self.helps
        self.rec.duels = self.duels            # ... et pour la trace : la 3D montre qui tient, qui recule, qui se dégage
        self.holds: List[dict] = []            # bloqueurs dépassés qui se sont accrochés (fouls2d : c'est là que l'arbitre peut siffler un holding)
        self.flags_screen = False
        self.cov_id = ""
        self.threat = None                     # le rusher arrivé sur le QB (FootballEngine/credit.py)
        self.known = self.baited = 0.0          # la défense reconnaît la course, ou s'attend à une autre (resolve.run_familiarity)
        self.aim_y, self.toward = None, 1.0
        self.run_play = False                  # course (et non passe) : yards après contact (T2.RUN_DRIVE)
        self.contact = None                    # plaquage réussi : (x du porteur au contact, plaqueur) ; les yards poussés ensuite sont montrés par _show_fall
        self.aim = None                        # course : hauteur du trou visé (levier des blocs)
        self.zone_side = 0.0                   # inside zone : +1 / -1, le côté vers lequel toute la ligne marche
        self.wide_run = 0.0                    # course large : +1 / -1 selon le côté, 0 à l'intérieur (run fits : les trous glissent avec elle)
        self.st = False                        # retour de coup de pied (FootballEngine/returns2d.py) : duels de blocage génériques

    def body(self, p) -> Optional[Body]:
        return self.by.get(id(p)) if p is not None else None

    def engage(self, b: Body, d: Body, edge: float, kind: str):
        if d.pair is not None:                 # double-team
            d.pair.edge += (T2.DOUBLE_TEAM * (WIDE_DOUBLE if self.wide_run else 1.0) if kind == "run" else T2.PASS_DOUBLE * (1.0 if b.group == "OL" else _chip_value(b))) / (1 + d.pair.help)
            d.pair.help += 1
            b.pair, b.state = d.pair, "help"
            self.helps.append([b, d, self.t, None, d.pair])
            return
        p = Pair(b, d, edge, kind, self.t)
        b.pair = d.pair = p
        b.state, d.state = "engaged", "engaged"
        self.pairs.append(p)
        self.duels.append(p)

    def release(self, p: Pair, winner: str, goal: Optional[Tuple[float, float]] = None):
        if p in self.pairs:
            self.pairs.remove(p)
        p.t1, p.won = self.t, winner
        for h in self.helps:
            if h[4] is p and h[3] is None:
                h[3] = self.t
        for o in self.off:
            if o.pair is p:
                o.pair, o.state = None, "screen" if o.group == "WR" and "screen_from" in o.info else "block"
                if winner == "d":
                    o.stun = 0.3
                    o.info["beaten"] = (p.d, self.t + 1.2)     # le défenseur est passé : son bloqueur ne le reprend pas tout de suite
        p.d.pair = None
        p.d.state = "free"
        if winner == "d" and goal is not None:                  # le défenseur gagnant passe à côté de son bloqueur
            ux, uy = _unit(goal[0] - p.b.x, goal[1] - p.b.y)
            px_, py_ = -uy, ux
            if py_ * (p.d.y - p.b.y) < 0:
                px_, py_ = -px_, -py_
            if not self.st:                  # il passe à côté de lui en courant (_slip), il n'apparaît pas derrière
                p.d.info["slip"] = (p.b, ux * 0.4 + px_ * 0.9, uy * 0.4 + py_ * 0.9, self.t + 0.6, ux, uy)
                p.d.vx, p.d.vy = p.d.vx * 0.5, p.d.vy * 0.5
            else:
                p.d.place(p.b.x + ux * 0.4 + px_ * 0.9, p.b.y + uy * 0.4 + py_ * 0.9)

    def ball(self) -> Tuple[float, float, float]:
        if self.flight is not None:
            x0, y0, x1, y1, t0, t1 = self.flight
            s = 1.0 if t1 <= t0 else min(1.0, max(0.0, (self.t - t0) / (t1 - t0)))
            peak = _arc(t1 - t0)
            return x0 + (x1 - x0) * s, y0 + (y1 - y0) * s, 1.8 + 4 * peak * s * (1 - s)
        if self.loose is not None:
            return self.loose
        h = self.holder
        return (h.x, h.y, 1.0) if h is not None else (self.rest[0], self.rest[1], 0.0)

    def frame(self):
        if self.rec.on:
            if not self.rec.frames and self.t > 1e-9:           # la première image est celle du snap : sans elle, tous les moments clés auraient un pas de retard sur les positions
                self.rec.first()
            bx, by, bz = self.ball()
            self.rec.frame(bx, by, bz)

    def mark(self, kind: str, **kw):
        self.rec.mark(kind, self.t, **kw)


def _unit(dx, dy):
    d = math.hypot(dx, dy)
    return (dx / d, dy / d) if d > 1e-6 else (1.0, 0.0)


# ----------------------------------------------------------------------------- duels de blocage
HALF_MAN, HALF_WIN = 0.1, 35.0          # reach : vitesse de rotation d'un défenseur qui tient sa moitié extérieure, et avantage de duel qui la fait céder
SHED_MIN, SHED_TIME = 0.1, 0.6          # premier instant d'un bloc : part de ses chances de se dégager, et temps (s) pour les avoir toutes
TURN_FREE = 2.5          # un linebacker ou un safety, lancé, se laisse tourner plus vite qu'un joueur de ligne ancré


BALL_SHED = 1.8           # un défenseur bloqué se dégage d'autant plus vite quand le porteur est à moins de 2,5 yards
PAST_COS = -0.25          # il est passé : bloqueur et porteur sont de part et d'autre de lui
RECOVER = 2.0            # avantage de duel (points) avec lequel un bloqueur dépassé se replace une fois sur deux
PAST_R = 4.0              # ... et le porteur est à moins de cette distance
HOLD_FOR, PASS_HOLD_FOR = (0.4, 0.9), (0.25, 0.6)          # durée (s) pendant laquelle un bloqueur battu arrive à retenir son homme
PASS_HOLD = 0.2           # passe : part des bloqueurs battus en position de s'accrocher


def _got_past(p: Pair, c: Body) -> bool:
    """Le défenseur est-il entre son bloqueur et le porteur ? Le bloqueur n'a alors plus de position : il ne lui reste que les mains."""
    d = p.d
    if d.dist(c) > PAST_R:
        return False
    ux, uy = _unit(c.x - d.x, c.y - d.y)
    vx, vy = _unit(p.b.x - d.x, p.b.y - d.y)
    return ux * vx + uy * vy < PAST_COS


def _recovers(p: Pair) -> float:
    """Chance qu'il se replace avec ses pieds, sans tenir : il domine son duel et il a du footwork."""
    return logistic((p.edge - RECOVER + 0.25 * (p.b.attr("run_block_footwork") - 75.0)) / 5.0)


def _clutches(b: Body) -> float:
    """Battu, s'accroche-t-il au lieu de lâcher ? Plus souvent s'il a peu de métier."""
    return max(0.25, min(0.85, 0.55 - 0.01 * (b.attr("awareness") - 75.0)))


def _hold(w: World, p: Pair, length: float):
    p.grab, p.past = w.t + length, True
    w.holds.append({"by": p.b.p, "on": p.d.p, "t": round(w.t, 2), "for": round(length, 2), "kind": p.kind})
    w.mark("clutch", player=p.b.p.id if p.b.p is not None else None, on=p.d.p.id if p.d.p is not None else None, to=round(w.t + length, 1))


FAN_PUSH = 0.9            # fan block : vitesse de côté (yards par seconde) à laquelle il emmène son homme vers la touche, à duel égal
ZONE_WASH = 1.2           # inside zone : vitesse de côté (yards par seconde) à laquelle un lineman emmène son homme, à duel égal
LINE_PULL = 4.0           # inside zone : de combien un linebacker moyen se décale par yard de marche de la ligne
OVERRUN, OVERRUN_AT = 0.7, 0.25          # linebacker qui se trompe de trou : part des fois où c'est en débordant avec la ligne, et déplacement moyen de la ligne (yards) qui l'emporte
HELD_PACE = 6.0           # vitesse maximale (yards par seconde) d'un défenseur tenu dans un bloc
SLIP_OUT = 6.0            # ... et l'élan (yards par seconde) avec lequel il en sort
RUSH_FIRST, RUSH_LAST, RUSH_TIME = 0.08, 1.7, 1.15      # part du taux de victoire au contact, au plus, et secondes pour atteindre le taux plein
RUN_UP = 3.5              # yards par seconde : au-dessus, un blitzeur arrive lancé sur son bloqueur
CLASH, CLASH_RATE, CLASH_SCALE, CLASH_PUSH = 0.4, 0.22, 9.0, 0.03          # durée du choc ; chance par seconde de déborder à duel égal et sa pente (technique) ; recul du bloqueur par point de force
POCKET_GIVE = 0.75        # yards par seconde que cède un bloqueur à égalité : la poche se creuse de 2 yards environ
RUSH_OUT = 4.0            # ... face à une passe : le bloqueur le gêne encore
SLIP_PACE = 7.0           # yards par seconde auxquels un défenseur qui s'est dégagé passe à côté de son bloqueur
QB_GRAB = 2.5             # QB qui tend le ballon, un défenseur sur lui : il ne se défend pas


def _caught_early(w: World, qb: Body, los: float) -> Optional[Body]:
    """Un défenseur que personne ne bloque arrive sur le QB avant la remise : il le met au sol, presque toujours."""
    for d in w.dfn:
        if d.pair is None and d.state != "down" and d.stun <= 0 and not d.info.get("slip") and d.x < los - 0.6 and qb.x < los - 1.2 and closest_approach(qb, d) < CONTACT:
            if w.rng.random() < logistic(QB_GRAB + (d.attr("tackle") - _break_skill(qb)) / T2.TACKLE_SCALE):
                w.contact = (qb.x, d)
                qb.x -= 0.4
                return d
            d.stun = T2.MISS_STUN
            w.mark("missed_tackle", player=d.p.id)
    return None


def _slip(d: Body, t: float):
    """Il vient de battre son bloqueur : il fait le tour de lui en courant, puis il est libre."""
    b, ox, oy, until, ux, uy = d.info["slip"]
    x, y = b.x + ox, b.y + oy
    far = math.hypot(x - d.x, y - d.y)
    step = SLIP_PACE * DT
    if far <= step or t > until or d.state == "down" or d.pair is not None:
        d.info["slip"] = None
        if d.pair is None and d.state != "down":
            out = SLIP_OUT if d.job is None or d.job.kind != "rush" or d.info.get("rv") is None else RUSH_OUT
            d.vx, d.vy = ux * out, uy * out            # dégagé, il a son élan vers le ballon
        return
    d.x, d.y = d.px, d.py                                       # le pas qu'il vient de faire est remplacé par celui-ci
    far = math.hypot(x - d.x, y - d.y) or 1e-6
    d.place(d.x + (x - d.x) / far * min(step, far), d.y + (y - d.y) / far * min(step, far))


def _update_pairs(w: World, goal: Tuple[float, float], carrier: Optional[Body], aim_y: float):
    """Chaque duel avance d'un pas : dégagement (taux par seconde), recul ou pénétration, défenseur tenu devant son bloqueur."""
    rng = w.rng
    for d in w.dfn:
        if d.info.get("slip"):
            _slip(d, w.t)
    for p in list(w.pairs):
        b, d = p.b, p.d
        if p.grab is not None and w.t >= p.grab:                 # il ne peut pas s'accrocher plus longtemps
            w.release(p, "d")
            continue
        if p.kind == "run" and not w.st and carrier is not None and not p.past and w.t > p.t0 + 0.15 and _got_past(p, carrier):
            p.past = True
            if rng.random() >= _recovers(p):                     # il est battu : il lâche, ou il s'accroche
                if rng.random() < _clutches(b):
                    _hold(w, p, rng.uniform(*HOLD_FOR))
                else:
                    w.release(p, "d")
                    continue
        if p.kind == "run":
            lam = (T2.ST_SHED if w.st else T2.RUN_SHED) * math.exp(-p.edge / T2.RUN_SCALE)
            if carrier is not None and math.hypot(carrier.x - d.x, carrier.y - d.y) < 2.5:
                lam *= T2.NEAR_SHED if w.st else BALL_SHED       # le ballon passe à côté : il ne lutte plus contre son bloqueur, il se dégage vers le porteur
            if b.group == "RB" and d.group in ("LB", "S") and not w.st:          # un back n'a pas la base d'un lineman : il cogne le linebacker, il ne le tient pas longtemps
                lam *= LEAD_SHED
            if not w.st:                                         # se défaire d'un bloc prend du temps : lire, mettre les mains, dégager
                lam *= min(1.0, SHED_MIN + (w.t - p.t0) / SHED_TIME)
        else:
            lam = T2.RUSH_RATE * math.exp(-p.edge / T2.RUSH_SCALE)
            struck = p.clash is not None and w.t < p.clash[0]
            if struck:                                           # lancé, il joue son va-tout au contact : déborder d'un geste, ou enfoncer
                lam = CLASH_RATE * math.exp(-(p.edge - p.clash[1]) / CLASH_SCALE)
            since = p.t0 if p.clash is None else p.clash[0]      # s'il est arrêté, il a perdu son élan : le duel repart de zéro
            lam *= 1.0 if struck else max(RUSH_FIRST, min(RUSH_LAST, (w.t - since + (EARS_BACK if w.long_down else 0.0)) / RUSH_TIME))          # mains, épaule, contre-mouvement : un duel se gagne avec le temps, pas au premier contact
            if w.t < d.info.get("bite", 0.0):                    # play action : le rusher joue d'abord la course, il ne cherche pas à passer
                lam = 0.0
        if p.grab is not None:
            lam = 0.0
        if rng.random() < 1.0 - math.exp(-lam * DT):
            if p.kind == "pass" and not w.st and rng.random() < PASS_HOLD * _clutches(b):          # il a passé l'épaule de son bloqueur, qui le retient par le maillot
                _hold(w, p, rng.uniform(*PASS_HOLD_FOR))
                continue
            w.release(p, "d", goal if carrier is None else (carrier.x, carrier.y))
            continue
        gx, gy = goal if carrier is None else (carrier.x, carrier.y)
        ux, uy = _unit(gx - d.x, gy - d.y)                    # le défenseur veut aller vers le ballon
        if p.kind == "run":
            v = max(-1.6 - (T2.DRIVE_UP if p.help else 0.0), min(1.6, -p.edge * T2.RUN_PUSH - (T2.DRIVE_UP if p.help and not w.st and not w.wide_run and d.group == "DL" else 0.0)))          # course large : tout se joue de côté, personne ne recule     # > 0 : le défenseur pénètre ; < 0 : il recule
            lat = 0.0
            if p.edge > 0:                                      # le bloqueur gagnant écarte son homme du couloir
                lat = (1.0 if d.y > aim_y else -1.0) * min(p.edge, 15.0) * 0.03 * (1.0 + (T2.DRIVE2 if p.help else 0.0))          # à deux, ils le déplacent vraiment
        else:
            shove = CLASH_PUSH * (-p.edge - p.clash[1]) if p.clash is not None and w.t < p.clash[0] else 0.0          # la force de son élan
            v = max(0.12, min(1.9 + max(0.0, shove), POCKET_GIVE - p.edge * T2.POCKET_PUSH + shove))          # la poche recule toujours un peu, plus vite quand le rusher domine
            lat = 0.0
        if w.wide_run and p.kind == "run" and not w.st and d.group == "DL" and (carrier is None or carrier.x < w.los):          # course large : tout le front court de côté ; un défenseur accroché suit moins, un défenseur qui s'élargit emmène son bloqueur vers la touche
            lat = w.wide_run * max(T2.FLOW_MIN, min(T2.FLOW_MAX, T2.FLOW - T2.FLOW_EDGE * p.edge))
        if w.zone_side and p.kind == "run" and not w.st and d.group == "DL" and (carrier is None or carrier.x < w.los + 0.5):          # inside zone : les cinq marchent ensemble vers le côté du jeu et emmènent leur homme ; derrière eux, le côté faible s'ouvre
            wash = ZONE_WASH * max(0.0, min(2.0, 1.0 + p.edge / 12.0))
            lat = w.zone_side * max(wash, w.zone_side * lat)
        if b.info.get("fan") and p.kind == "run" and (carrier is None or carrier.x < w.los + 0.5):          # fan block : il tourne son homme vers la touche et élargit le trou
            way = math.copysign(1.0, b.y0 - w.ball_y) if abs(b.y0 - w.ball_y) > 0.5 else math.copysign(1.0, d.y0 - b.y0)
            lat = way * max(FAN_PUSH * max(0.0, min(2.0, 1.0 + p.edge / 12.0)), way * lat)
        nbx = b.x + ux * v * DT
        nby = b.y + uy * v * DT + lat * DT
        b.place(nbx, nby)
        if p.kind == "run" and not w.st and T2.TURN < 90:
            _turn(p, -ux, -uy, TURN_FREE if d.group != "DL" else max(HALF_MAN, min(1.0, HALF_MAN + p.edge / HALF_WIN)) if w.wide_run and w.wide_run * (d.y0 - b.y0) > -0.4 else 1.0)          # course large : aligné sur le bloqueur ou dehors, il tient la moitié extérieure ; il faut nettement le dominer pour l'enfermer
            tx, ty = nbx + p.face[0] * 0.95, nby + p.face[1] * 0.95
            far = math.hypot(tx - d.x, ty - d.y)
            k = min(1.0, HELD_PACE * DT / far) if far > 1e-6 else 1.0            # changé de bloqueur (l'autre est monté) : il glisse vers lui, il n'y saute pas
            d.place(d.x + (tx - d.x) * k, d.y + (ty - d.y) * k)
        else:
            d.place(nbx - ux * 0.95, nby - uy * 0.95)        # le défenseur reste devant son bloqueur (côté opposé au ballon)
        if p.help and p.kind == "run" and not w.st:
            _combo(w, p, ux, uy)
        if w.st and p.help:                                       # retours : celui qui double accompagne le duel au lieu de rester planté
            for o in w.off:
                if o.pair is p and o is not b:
                    sd = 1.0 if (o.x - d.x) * -uy + (o.y - d.y) * ux >= 0 else -1.0
                    tx, ty = d.x + ux * 0.45 - uy * sd * 0.9, d.y + uy * 0.45 + ux * sd * 0.9
                    o.steer(tx, ty)


def _turn(p: Pair, x: float, y: float, k: float = 1.0):
    """
    Le bloqueur cherche à tourner son homme pour se mettre entre lui et le ballon (direction x, y). Un joueur de ligne ancré garde son trou : il ne tourne que peu à peu,
    d'autant plus lentement qu'il domine son duel.
    """
    if p.face is None:
        p.face = _unit(p.d.x - p.b.x, p.d.y - p.b.y)
    now, want = math.atan2(p.face[1], p.face[0]), math.atan2(y, x)
    gap = (want - now + math.pi) % (2.0 * math.pi) - math.pi
    step = T2.TURN * max(0.15, min(2.0, 1.0 + p.edge / 14.0)) * (1.0 + (T2.DRIVE2 if p.help else 0.0)) * k * DT
    now += max(-step, min(step, gap))
    p.face = (math.cos(now), math.sin(now))


def _combo(w: World, p: Pair, ux: float, uy: float):
    """
    Prise à deux (combo block) : ils poussent ensemble, puis celui qui est le mieux placé lâche pour prendre un linebacker, l'autre finit seul. Si le défenseur est en train de
    gagner malgré eux (il pénètre), ils restent à deux dessus et le linebacker est libre.
    """
    mate = next((o for o in w.off if o.pair is p and o is not p.b), None)
    if mate is None:
        return
    sd = 1.0 if (mate.x - p.d.x) * -uy + (mate.y - p.d.y) * ux >= 0 else -1.0
    mate.steer(p.d.x + ux * 0.45 - uy * sd * 0.8, p.d.y + uy * 0.45 + ux * sd * 0.8)          # épaule contre épaule
    if not (mate.info.get("combo") or p.b.info.get("combo")):
        return
    lbs = [d for d in w.dfn if d.pair is None and d.state != "down" and d.group in ("LB", "S") and w.los - 1.0 < d.x < w.los + 8.0
           and not any(o.info.get("target") is d and o.group != "RB" and o is not mate and o is not p.b for o in w.off) and abs(d.y - p.d.y) < 6.5]
    if not lbs:
        return
    near = min(lbs, key=lambda d: d.dist(p.d))
    if w.t < (WIDE_TIME if w.wide_run else ZONE_TIME if mate.info.get("zone") else COMBO_TIME) and near.dist(p.d) > COMBO_NEAR:
        return
    if p.edge < COMBO_LOSING or p.d.x < w.los - COMBO_DEEP:                    # il les bouscule : personne ne peut partir
        mate.info["combo_stay"] = True
        return
    p.edge -= T2.DOUBLE_TEAM * (WIDE_DOUBLE if w.wide_run else 1.0) / p.help
    p.help -= 1
    goes = min((mate, p.b), key=lambda o: o.dist(near))
    if mate.info.get("zone") or p.b.info.get("zone"):                          # par-dessus le bloc : le bloqueur extérieur monte ; par-dessous : l'intérieur
        over = near.y + 0.35 * near.vy - p.d.y
        goes = max((mate, p.b), key=lambda o: o.y * (1.0 if over >= 0 else -1.0))
    if goes is p.b:                                                            # le premier arrivé monte, l'autre reprend le duel
        p.edge += _block_value_run(mate, True) - _block_value_run(p.b, True)
        p.b, mate.state = mate, "engaged"
    for o in w.off:                                                            # le bloqueur de tête qui le visait prend le suivant
        if o.group == "RB" and o.pair is None and o.info.get("target") is near and near.info.get("kept") is not o:
            o.info["target"] = None
    for h in w.helps:                                                          # trace : celui qui monte lâche le défenseur
        if h[4] is p and h[3] is None:
            h[3] = w.t
    if goes is not mate:
        w.helps.append([goes, p.d, p.t0, w.t, p])
    goes.pair, goes.state = None, "block"
    goes.info.update(target=near, climb=False, combo=False, combo_left=round(w.t, 2))
    p.b.info["combo"] = False


def _summarize_duels(w: World, kind: str):
    out = []
    for p in w.duels:
        if p.b.p is None or p.d.p is None:
            continue
        out.append({"offense": p.b.p.name, "defense": p.d.p.name, "edge": round(p.edge if kind == "run" else -p.edge, 1)})
    return out


# ----------------------------------------------------------------------------- porteur de balle et plaquages
SEE_FIELD = 0.03


def _open_field(w: World, c: Body, side_pref: float):
    """Porteur en terrain ouvert : vers l'en-but en s'écartant des défenseurs libres devant lui, loin des lignes de touche."""
    fx, fy = 1.0, 0.0
    sees = T2.EVADE_R * (R.clip(1.0 + SEE_FIELD * (c.p["vision"] - 82.0), 0.6, 1.4) if c.group == "RB" and c.p is not None else 1.0)          # un back avec de la vision voit venir le défenseur de plus loin et commence à l'éviter plus tôt
    for d in w.dfn:
        if d.pair is not None or d.state == "down":
            continue
        dx, dy = d.x - c.x, d.y - c.y
        dist = math.hypot(dx, dy)
        if dist > sees or dx < -2.0:
            continue
        wt = (sees - dist) / sees
        lateral = dy / (abs(dy) + 0.6) if abs(dy) > 0.15 else -side_pref
        fy -= lateral * wt * T2.EVADE * (sees / T2.EVADE_R)
        if dx > 0:
            fx -= 0.22 * wt * dx / (dist + 0.1)
    if c.y < 2.5:
        fy += (2.5 - c.y) * 0.7
    elif c.y > G.FIELD_W - 2.5:
        fy -= (c.y - (G.FIELD_W - 2.5)) * 0.7
    fx = max(fx, 0.35)
    elus = c.attr("agility")
    c.steer(c.x + 4.0 * fx, c.y + 4.0 * fy, factor=0.97 * carry_speed_factor(c.vmax), arrive=False, acc_mult=max(0.7, 1.0 + (elus - 75.0) / 110.0))


CARRY_V_CAP, CARRY_V_SLOPE = 9.0, 0.2       # yd/s : le ballon et les défenseurs en poursuite limitent le sprint d'un porteur au-delà de ~9,2 yd/s


def carry_speed_factor(vmax: float) -> float:
    return 1.0 if vmax <= CARRY_V_CAP else (CARRY_V_CAP + CARRY_V_SLOPE * (vmax - CARRY_V_CAP)) / vmax


HEFT = {"QB": 220.0, "RB": 215.0, "FB": 245.0, "WR": 200.0, "TE": 250.0, "OL": 312.0, "DL": 295.0, "LB": 238.0, "CB": 193.0, "S": 205.0}          # poids moyen d'un titulaire à son poste (livres)
HEFT_SIZE = 0.8            # ... et ce qu'y ajoute chaque point de gabarit, noté par rapport à son poste
BIG_CATCH, BIG_FALL, BIG_BODY = 0.011, 0.018, 0.011          # par livre d'avance : plaquage manqué après réception (logit), yards en tombant, ballon disputé (logit)


def _heft_edge(a: Body, d: Body) -> float:
    """Avance de poids du receveur sur le défenseur, en livres : un tight end sur un safety en a quarante-cinq, sur un linebacker douze ; un receveur sur un corner, presque rien."""
    lbs = lambda b: HEFT.get(b.p.position, 215.0) + HEFT_SIZE * (b.p["size"] - 76.0)      # noqa: E731
    return lbs(a) - lbs(d)


BREAK_CAP, BREAK_SLOPE = 80.0, 0.5          # rendements décroissants : un 99 en trucking / agility ne rend pas le porteur intouchable
BACK_BREAK_CAP, BACK_BREAK_SLOPE = 68.0, 0.25     # running backs : un RB pesait autant que le QB (2,9 contre 2,8 points par match pour +5 d'attributs) ; seul le porteur de course est touché, pas les receveurs


def _break_skill(c: Body) -> float:
    if c.group == "TE":                                       # il ne danse pas : il passe à travers
        v = c.p.mix(trucking=.45, size=.25, speed=.15, agility=.15)
    elif c.group in ("WR", "QB"):
        v = c.p.mix(agility=.45, trucking=.25, size=.15, speed=.15)
    else:
        v = c.p.mix(trucking=.4, agility=.4, size=.2)
    back = c.group == "RB" and not c.info.get("returner")         # le retourneur est placé comme un RB, mais le plafond des running backs ne le concerne pas
    cap, slope = (BACK_BREAK_CAP, BACK_BREAK_SLOPE) if back else (BREAK_CAP, BREAK_SLOPE)
    return v if v <= cap else cap + slope * (v - cap)


def _walled(w: World, c: Body, d: Body) -> bool:
    """Un bloqueur debout est entre ce défenseur et le porteur, encore derrière sa ligne : on ne plaque pas à travers lui."""
    dx, dy = d.x - c.x, d.y - c.y
    n = dx * dx + dy * dy
    for o in w.off:
        if o is c or o.stun > 0 or o.state == "down" or o.group not in ("OL", "TE", "RB") or n < 1e-6:
            continue
        u = ((o.x - c.x) * dx + (o.y - c.y) * dy) / n
        if 0.15 < u < 0.95 and math.hypot(c.x + u * dx - o.x, c.y + u * dy - o.y) < 0.55:
            return True
    return False


ARM_FAR = 1.4             # malus de plus quand il ne le touche que du bout du bras
ARM_R = 1.5               # course : portée du bras d'un défenseur encore bloqué
DRAG_POWER = 0.011        # ... et ce que change chaque point de puissance du porteur
DRAG, DRAG_FOR = 0.7, 0.4          # part de sa vitesse que garde un porteur moyen accroché d'un bras, et durée (s)


def _through_arm(c: Body, d: Body) -> float:
    """
    Part de sa vitesse que garde un porteur accroché d'un bras : sa puissance (trucking, gabarit) contre la prise du défenseur (force, plaquage). Ensuite il repart avec sa
    propre accélération (sim2d.acceleration : vitesse, agilité, moins le gabarit) : un back puissant perd peu, un back vif perd plus mais relance plus vite.
    """
    grip = d.p.mix(strength=.5, tackle=.5) if d.group == "DL" else d.attr("tackle")
    return max(0.35, min(0.95, DRAG + DRAG_POWER * (c.p.mix(trucking=.75, size=.25) - 76.0) - 0.5 * DRAG_POWER * (grip - 80.0)))


HIT, HIT_EVEN = 0.3, -0.6         # choc : ce que change chaque yard par seconde d'élan de plus que le plaqueur, et l'écart d'élan d'un choc moyen
DRAG_MAX = 5.5            # personne ne traîne un plaqueur plus loin (yards)
PILE_NEAR = 2.7            # un défenseur libre à cette distance finit le plaquage avec les autres
BROKE = 0.55              # part de sa vitesse que garde un coureur qui casse un plaquage
HIT_MIN, HIT_MAX = 0.1, 2.4       # un choc perdu : il tombe sur place ; un choc gagné : il emmène le plaqueur


def _collision(c: Body, d: Body, ux: float, uy: float) -> float:
    """Élan du porteur contre élan du plaqueur, le long du choc, chacun selon son gabarit : part des yards poussés après contact (1 = choc moyen)."""
    mine = max(0.0, c.vx * ux + c.vy * uy) * (1.0 + 0.004 * (c.attr("size") - 75.0))
    his = max(0.0, -(d.vx * ux + d.vy * uy)) * (1.0 + 0.004 * (d.attr("size") - 75.0))
    return max(HIT_MIN, min(HIT_MAX, 1.0 + HIT * (mine - his - HIT_EVEN)))


JUKE_FROM, JUKE_TO, JUKE_ALONE = 1.5, 2.6, 3.5          # le crochet se tente à cette distance (yards) d'un défenseur qui arrive de face, seul
JUKE, JUKE_SLOPE = 0.24, 0.018      # chance qu'il passe, et ce que change un point d'agilité du porteur contre les appuis du défenseur
JUKE_STUN, JUKE_COST = 0.45, 0.80          # le défenseur battu met ce temps à revenir ; un crochet raté casse l'élan du porteur


def _juke(w: World, c: Body) -> None:
    """Un contre un en espace : le porteur change d'appuis juste avant le contact. Vif, il laisse le défenseur derrière lui ; lent, il perd son élan et se fait plaquer sur place."""
    if c.x < w.los + 0.5 or c.speed < 3.0:
        return
    hx, hy = c.vx / c.speed, c.vy / c.speed
    for d in w.dfn:
        gap = d.dist(c)
        if not JUKE_FROM < gap < JUKE_TO or d.pair is not None or d.stun > 0 or d.state == "down" or id(d) in c.info.setdefault("juked", set()):
            continue
        if ((d.x - c.x) * hx + (d.y - c.y) * hy) / gap < 0.6 or any(b is not d and b.state != "down" and b.pair is None and b.dist(c) < JUKE_ALONE for b in w.dfn):
            continue
        c.info["juked"].add(id(d))
        if w.rng.random() < R.clip(JUKE + JUKE_SLOPE * (c.attr("agility") - d.p.mix(agility=.4, awareness=.3, speed=.3)), 0.05, 0.75):
            d.stun = max(d.stun, JUKE_STUN)
            side = -1.0 if hx * (d.y - c.y) - hy * (d.x - c.x) > 0.0 else 1.0
            c.vx, c.vy = c.vx - 0.35 * c.speed * hy * side, c.vy + 0.35 * c.speed * hx * side
            w.mark("juke", player=c.p.id, on=d.p.id)
        else:
            c.vx, c.vy = c.vx * JUKE_COST, c.vy * JUKE_COST
        return


def _tackles(w: World, c: Body, ctx: float, flags: List[str]) -> Optional[Body]:
    """Plaquages tentés par les défenseurs au contact du porteur ; retourne le plaqueur (None si le porteur reste debout)."""
    rng = w.rng
    if c.drag > 0.0 and c.info.get("arm") is not None and c.info["arm"].dist(c) > ARM_R:          # sorti de ses bras : plus rien ne le retient, il repart de la vitesse qu'il lui reste
        c.drag = 0.0
    _juke(w, c)
    contacts = []
    for d in w.dfn:
        if d.stun > 0 or d.state == "down" or d.info.get("fooled", 0.0) > w.t:          # parti sur le mauvais joueur : il ne voit pas passer le porteur
            continue
        reach = closest_approach(c, d)
        if d.pair is None and w.run_play and c.x < w.los and reach < T2.DIVE_R and _walled(w, c, d):
            continue
        if d.pair is not None:
            two = d.info.get("fit", ("",))[0] == "control" and w.run_play          # two-gap : il tient son bloqueur à bout de bras et peut se jeter des deux côtés
            if w.run_play and SCREEN < 1.0 and d.pair.b.dist(d) < 1.6:                  # son bloqueur est entre lui et le porteur : il ne peut pas passer le bras à travers
                ax, ay = _unit(c.x - d.x, c.y - d.y)
                bx, by = _unit(d.pair.b.x - d.x, d.pair.b.y - d.y)
                if ax * bx + ay * by > SCREEN:
                    continue
            if d.pair.grab is not None or d.info.get("tried", 0.0) > w.t:          # tenu par le maillot, ou il vient d'essayer
                continue
            if reach < (T2.TWO_GAP_R if two else T2.HELD_R if w.st or not w.run_play else ARM_R):
                contacts.append((d, T2.TACKLE_ARM * (0.5 if two else 1.0) - (ARM_FAR if reach > T2.TWO_GAP_R or not two and reach > T2.HELD_R else 0.0)))
        elif reach < CONTACT:
            contacts.append((d, 0.0))
        elif reach < T2.DIVE_R and d.info.get("dive", 0.0) <= w.t:      # plongeon : plaquage tenté de plus loin, moins sûr
            contacts.append((d, T2.DIVE))
            d.info["dive"] = w.t + 1.0
    if not contacts:
        return None
    br = _break_skill(c)
    sp = c.speed
    hx, hy = (c.vx / sp, c.vy / sp) if sp > 0.5 else (1.0, 0.0)
    gang = T2.GANG if len(contacts) > 1 or c.drag > 0.0 else 0.0          # à plusieurs, ou sur un porteur déjà accroché
    big = (lambda d: _heft_edge(c, d)) if c.group in ("WR", "TE") and not w.run_play and not w.st else (lambda d: 0.0)          # les courses sont déjà réglées sur le duel back contre front
    for d, extra in sorted(contacts, key=lambda de: -de[0].p.mix(tackle=.8, awareness=.2)):
        tk = d.p.mix(tackle=.75, awareness=.1, speed=.15)
        ux, uy = _unit(d.x - c.x, d.y - c.y)
        front = hx * ux + hy * uy
        z = T2.TACKLE_BIAS + (T2.RUN_TACKLE + (T2.SPACE if c.x > w.los + 1.0 and not any(b is not d and b.state != "down" and b.dist(c) < 4.0 for b in w.dfn) else 0.0) if w.run_play else 0.0) + (tk - br) / T2.TACKLE_SCALE + extra + gang - BIG_CATCH * big(d) - ctx / T2.TACKLE_CTX + (T2.TACKLE_BEHIND if front < -0.3 else 0.0)
        if rng.random() < logistic(z):
            drive = 0.0
            if w.run_play:                                     # course : le porteur continue de pousser sur le plaqueur (yards après contact),
                drive = T2.RUN_DRIVE * (0.25 if c.x < w.los else 1.0) * (0.5 if gang else 1.0)   # peu dans le champ arrière ou à deux
                crowd = sum(1 for b in w.dfn if b is not d and b.state != "down" and b.dist(c) < (PILE_NEAR if b.pair is None else 2.0))          # ceux qui sont là, et ceux qui arrivent avant qu'il tombe
                drive /= 1.0 + T2.PILE * crowd                 # dans la mêlée, il pousse un tas, pas un homme
                drive *= _collision(c, d, ux, uy)              # lancé contre un homme à plat, il le traîne ; un homme lancé l'arrête net
            if front > 0.3:                                    # yards après contact : le porteur tombe en avant (trucking contre plaquage)
                fall = rng.gauss(T2.FALL_FRONT + drive + T2.DRIVE_TRUCK * (c.attr("trucking") - tk) + 0.08 * sp, 0.8 + 0.4 * drive)
            else:
                fall = rng.gauss(T2.FALL_SIDE + 0.5 * drive + 0.08 * sp, 0.7)
            fall += BIG_FALL * big(d)
            if "extra_yard" in c.p.traits:
                fall += 0.5
            if "out_of_bounds" in c.p.traits:
                fall -= 0.5
            if "peanut" in d.p.traits and rng.random() < R.PEANUT_SLIP:           # coup de poing manqué : le porteur avance encore
                fall += R.PEANUT_YARDS
            w.contact = (c.x, d)
            c.x += max(-1.0, min(DRAG_MAX, 3.5 + 1.5 * drive, fall))
            return d
        if d.pair is not None and w.run_play and not w.st:       # encore bloqué, il l'a accroché d'un bras : le porteur s'en sort, mais ralenti, et les autres se referment sur lui
            d.info["tried"] = w.t + 0.8
            c.info["arm"] = d
            c.drag, c.slow = DRAG_FOR, _through_arm(c, d)
            if "broken_tackle" not in flags:
                flags.append("broken_tackle")
            w.mark("arm", player=d.p.id, on=c.p.id)
            continue
        d.stun = T2.MISS_STUN
        keep = BROKE if w.run_play and not w.st else 0.8             # casser un plaquage lui coûte de la vitesse : les autres reviennent
        c.vx *= keep
        c.vy *= keep
        if "broken_tackle" not in flags:
            flags.append("broken_tackle")
        w.mark("missed_tackle", player=d.p.id)
    return None


def _step_out(w: World, c: Body, y1: float):
    """Le porteur sort du terrain à cette hauteur. Trace : ses derniers pas vers la touche sont montrés image par image (il sautait 3 à 4 yards d'un coup)."""
    y0, steps = c.y, max(1, int(math.ceil(abs(y1 - c.y) / 0.75))) if w.rec.on else 1
    for i in range(1, steps + 1):
        if i > 1:
            w.t += DT
            for b in w.bodies:
                if b is not c:
                    b.hold(0.85)
        c.y = y0 + (y1 - y0) * i / steps
        w.frame()


DRIVE_STEP = 0.34             # yards poussés par image (0,1 s) : le porteur avance encore, mais il porte quelqu'un
WRESTLE = 3                   # images de lutte au moins, même quand personne n'avance
HELP_R, HELP_N = 5.0, 3       # ceux qui viennent finir le plaquage : à moins de 5 yards, trois au plus


def _tackle_kind(c: Body, d: Body, push: float) -> str:
    """Comment il l'a eu, d'après l'angle, la vitesse et les yards poussés : hit (stoppé net), wrap (de face), side, legs (plongeon dans les jambes), back (rattrapé)."""
    sp = math.hypot(c.vx, c.vy)
    hx, hy = (c.vx / sp, c.vy / sp) if sp > 0.5 else (1.0, 0.0)
    ux, uy = _unit(d.x - c.x, d.y - c.y)
    front = hx * ux + hy * uy
    closing = (c.vx - d.vx) * ux + (c.vy - d.vy) * uy
    if front < -0.25:
        return "legs" if d.dist(c) > 1.25 and push < 3.0 else "back"
    if front > 0.45:
        return "hit" if push < 0.9 and closing > 8.0 else "wrap"
    return "legs" if d.dist(c) > 1.25 and push < 3.0 else "side"


FINISH_PACE = 0.8         # allure de ceux qui rejoignent le tas pendant le plaquage
FINISH_R = {"D": 2.0, "O": 2.8}          # ... et distance (yards) à laquelle ils s'arrêtent


def _show_fall(w: World, c: Body):
    """
    Trace seulement : les yards gagnés en poussant sur le plaqueur sont ajoutés d'un coup par _tackles ; on les montre image par image (le plaqueur accroché au
    porteur, les défenseurs proches qui arrivent finir le travail, un coéquipier qui pousse derrière) au lieu de laisser le porteur sauter de plusieurs yards.
    Aucun tirage, position finale du porteur inchangée. La marque « contact » dit comment il a été pris (_tackle_kind), les yards poussés et qui vient aider.
    """
    if not w.rec.on or w.contact is None:
        return
    x0, d = w.contact
    w.contact = None
    x1, y0 = c.x, c.y
    c.x = x0
    if d.pair is not None and d.pair.t1 is None:                      # il plaque : à l'image, son bloc est fini
        d.pair.t1 = w.t
    kind = _tackle_kind(c, d, x1 - x0)
    steps = max(WRESTLE, min(16, int(math.ceil(abs(x1 - x0) / DRIVE_STEP))))
    reach = 0.95 + 0.62 * steps                                       # ceux qui ont le temps d'arriver
    near = sorted((b for b in w.dfn if b is not d and b.p is not None and b.pair is None and b.stun <= 0 and b.state != "down" and b.dist_to(x1, y0) < min(HELP_R, reach)),
                  key=lambda b: b.dist_to(x1, y0))[:HELP_N]
    pusher = min((b for b in w.off if b is not c and b.p is not None and b.pair is None and b.state != "down" and b.x < x0 and b.dist_to(x0, y0) < 2.6), key=lambda b: b.dist(c), default=None) \
        if x1 - x0 > 1.2 and kind in ("wrap", "side") else None
    w.mark("contact", player=d.p.id if d.p is not None else None, how=kind, push=round(x1 - x0, 1), help=[b.p.id for b in near], pusher=pusher.p.id if pusher is not None else None)
    ux, uy = _unit(d.x - x0, d.y - y0)
    dx, dy = d.x - x0, d.y - y0
    hold = 1.15 if kind == "legs" else 0.8
    base, slots = math.atan2(uy, ux), {}                              # places autour du porteur, chacun de son côté, loin de celles déjà prises
    taken = [base] + ([math.pi] if pusher is not None else [])
    for b in near:
        a0 = math.atan2(b.y - y0, b.x - x1)
        gap = lambda v: min(abs(math.remainder(v - o, 2 * math.pi)) for o in taken)      # noqa: E731
        a = min((a0 + k * 0.2 * s for k in range(16) for s in (1, -1)), key=lambda v: (gap(v) < 1.0, abs(v - a0)))
        taken.append(a)
        slots[id(b)] = (math.cos(a), math.sin(a))
    if pusher is not None:
        slots[id(pusher)] = (-1.0, 0.0)
    for i in range(1, steps + 1):
        w.t += DT
        s = i / steps
        was = {id(b): (b.x, b.y) for b in w.bodies}
        c.x = x0 + (x1 - x0) * s * (1.5 - 0.5 * s)                    # il ralentit en poussant
        k = min(1.0, 2.0 * s)
        d.place(c.x + dx + (hold * ux - dx) * k, y0 + dy + (hold * uy - dy) * k)
        for b in w.bodies:
            if b is c or b is d:
                continue
            if id(b) in slots:
                sx, sy = slots[id(b)]
                tx, ty = c.x + sx * 1.0, y0 + sy * 1.0
                far, most = b.dist_to(tx, ty), 0.78
                u = 1.0 if far <= most else most / far
                b.place(b.x + (tx - b.x) * u, b.y + (ty - b.y) * u)
            elif b.pair is None and b.state != "down" and b.stun <= 0:       # les autres ne se figent pas : jusqu'au sifflet, ils courent vers le tas et s'arrêtent autour
                far = b.dist_to(c.x, y0)
                ring = FINISH_R[b.team]
                if far > ring:
                    b.steer(c.x + (b.x - c.x) * ring / far, y0 + (b.y - y0) * ring / far, factor=FINISH_PACE)
                else:
                    b.hold(0.6)
            else:
                b.hold(0.85)
        _apart(w, {id(c), id(d)} | set(slots))                       # les autres s'écartent du tas
        for b in w.bodies:                                              # ... sans jamais bouger plus vite qu'un vrai sprint
            bx, by = was[id(b)]
            far = math.hypot(b.x - bx, b.y - by)
            if far > 0.95 and b is not c:
                b.x, b.y = bx + (b.x - bx) * 0.95 / far, by + (b.y - by) * 0.95 / far
        w.frame()
    c.x = x1


def _pursue(w: World, d: Body, c: Body, factor: float = 1.0):
    dist = d.dist(c)
    if dist < 1.5:                                            # au contact : on attaque le porteur lui-même
        d.steer(c.x + c.vx * 0.1, c.y + c.vy * 0.1, factor=factor, arrive=False)
        return
    # loin : angle de poursuite selon l'awareness ; près : on se place sur sa trajectoire (point d'interception exact)
    lead = 1.0 if dist < 6.0 else max(0.5, min(1.0, T2.PURSUIT_LEAD + T2.PURSUIT_AWARE * (d.attr("awareness") - 60.0)))
    px, py = intercept_point(d, c.x, c.y, c.vx, c.vy, lead=lead)
    d.steer(px, py, factor=factor, arrive=False)


LAST_BACK = 0.5           # dernier défenseur : part de la vitesse du porteur à laquelle il recule devant lui
LAST_FROM, LAST_TO = 11.0, 2.4          # ... tant que le porteur est entre ces deux distances devant lui (yards)
LAST_HELP = 2.5           # ... et que l'aide n'est pas revenue à cette distance du porteur
LAST_MAX = 9.0            # yards qu'il accepte de céder


def _last_man(w: World, d: Body, c: Body) -> bool:
    """
    Dernier défenseur entre le porteur et l'en-but : il ne charge pas, un plaquage manqué donne le touchdown. Il recule en restant en face du porteur, cède des yards
    et attend que les autres reviennent. Vrai s'il joue ainsi à cet instant.
    """
    gap = d.x - c.x
    if not w.run_play or w.st or d.stun > 0 or c.x < w.los + 3.0 or not LAST_TO < gap < LAST_FROM or abs(d.y - c.y) > gap + 2.0:
        return False
    others = [b for b in w.dfn if b is not d and b.state != "down" and b.stun <= 0 and b.pair is None]
    if any(b.x > c.x + 1.0 and abs(b.y - c.y) < 14.0 for b in others) or any(b.dist(c) < LAST_HELP and b.speed > 0.9 * c.speed for b in others):
        return False
    from_x = d.info.setdefault("stand", d.x)
    if d.x - from_x > LAST_MAX or d.x > 98.0:
        return False
    d.steer(d.x + 3.0, c.y + c.vy * 0.5, factor=max(0.25, min(0.75, LAST_BACK * c.speed / max(4.0, d.vmax))), arrive=False)
    return True


TURN_TO_BLOCK = 0.5


def _carry(w: World, c: Body, ctx: float, flags: List[str], max_t: float, slide_after: Optional[float] = None):
    """Le porteur court jusqu'au plaquage, à la sortie du terrain ou à l'en-but ; tous les défenseurs libres le poursuivent."""
    side_pref = 1.0 if w.rng.random() < 0.5 else -1.0
    start_x = c.x
    for b in w.bodies:
        b.inside = False
    for o in w.off:
        if o is not c and o.state in ("route", "ball"):
            o.state, o.stun = "block", max(o.stun, 0.0 if c.info.get("route") in SCREEN_ROUTES else TURN_TO_BLOCK)          # il courait sa route : le temps de voir la réception et de se retourner avant de bloquer
    while w.t < max_t:
        w.t += DT
        _open_field(w, c, side_pref)
        for d in w.dfn:
            if d.pair is not None or d.state == "down":
                continue
            if w.t < d.info.get("late", 0.0):                    # il couvre encore : il n'a pas vu le QB partir
                d.hold(0.9)
                continue
            if not _last_man(w, d, c):
                _pursue(w, d, c)
        for o in w.off:
            if o is not c and o.pair is None:
                if o.info.get("pull_to") is not None and o.stun <= 0 and c.x < w.los + 5.0:          # le guard qui tire finit de traverser le trou
                    _blocker_move(w, o, c, w.t, None, o.info["hole"], w.los)
                elif o.state == "screen" and c.x < w.los + 9.0:
                    _screen_lead(w, o, c, skip=[d for d in w.dfn if d.x < c.x - 1.0])
                else:
                    _escort(w, o, c)
        _update_pairs(w, (c.x, c.y), c, c.y)
        _new_blocks(w, c, "run", 0.0)
        w.frame()
        if c.x >= 100.0:
            return None, "touchdown"
        if c.y <= 0.0 or c.y >= G.FIELD_W:
            return None, "out_of_bounds"
        if slide_after is not None and c.x - start_x >= slide_after and c.x >= w.los + 1.0 and any(d.pair is None and c.dist(d) < 2.2 for d in w.dfn):
            return None, "slide"
        edge = min(c.y, G.FIELD_W - c.y)
        if edge < T2.SIDELINE and c.x < 95.0 and any(d.pair is None and d.stun <= 0 and c.dist(d) < 3.0 for d in w.dfn):
            _step_out(w, c, -0.5 if c.y < G.MID else G.FIELD_W + 0.5)          # près de la touche et rattrapé : il sort du terrain plutôt que d'être plaqué
            return None, "out_of_bounds"
        t = _tackles(w, c, ctx, flags)
        if t is not None:
            if edge < T2.SIDELINE + 1.0:                            # plaqué contre la ligne de touche : poussé dehors, l'horloge s'arrête
                return t, "out_of_bounds"
            return t, "tackled"
    return None, "timeout"


def _escort(w: World, o: Body, c: Body, skip=()):
    """Bloqueur sans adversaire : va bloquer le défenseur libre le plus menaçant près du porteur."""
    if o.group in ("QB",) or o.stun > 0:
        o.hold(0.6)
        return
    if o.info.get("escort"):                                  # deuxième retourneur : il court devant le porteur et prend le premier homme libre qui se présente
        _lead_block(w, o, c)
        return
    tgt = o.info.get("target") if w.st else None
    if tgt is not None and tgt.pair is None and tgt.state != "down" and tgt not in skip and o.info.get("lane_block") and tgt.dist(c) < 30.0:
        ux, uy = _unit(c.x - tgt.x, c.y - tgt.y)              # kickoff dynamique : chaque bloqueur attaque l'homme de son couloir, sur sa route vers le porteur
        lead = min(3.0, o.dist(tgt) / 3.0)
        o.steer(tgt.x + ux * lead, tgt.y + uy * lead, arrive=False)
        return
    if tgt is not None and tgt.pair is None and tgt.state != "down" and tgt not in skip and o.dist(tgt) < 12.0 and tgt.dist(c) < 25.0:
        ux, uy = _unit(c.x - tgt.x, c.y - tgt.y)              # retour : chaque bloqueur garde son homme et se place entre lui et le porteur
        o.steer(tgt.x + ux * 0.8, tgt.y + uy * 0.8, arrive=False)
        return
    threat, best = None, 9.0
    for d in w.dfn:
        if d.pair is not None or d.state == "down" or d in skip:
            continue
        dd = d.dist(c)
        if dd < best and o.dist(d) < 6.0:
            threat, best = d, dd
    if threat is None:
        o.steer(c.x + 1.5, c.y + (o.y - c.y) * 0.5, factor=0.8)
        return
    ux, uy = _unit(c.x - threat.x, c.y - threat.y)
    o.steer(threat.x + ux * 0.8, threat.y + uy * 0.8, arrive=False)
    o.info["target"] = threat


def _screen_help(ctx, b: Body) -> float:
    """Points de contexte de l'action (plan, préparation, réglage du concept) : plus l'attaque a l'avantage, plus la défense lit tard."""
    return -max(-20.0, min(20.0, ctx.get(id(b.p), 0.0)))


def _screen_lead(w: World, o: Body, c: Body, skip=()):
    """
    Bloqueur d'un écran : il sort devant le receveur et prend un homme du deuxième rideau, chacun le sien. Personne à prendre : il court vers sa place dans le
    convoi (étagé devant le receveur) au lieu de l'attendre.
    """
    if o.stun > 0:
        o.hold(0.6)
        return
    mates = [b for b in w.off if b.state == "screen" and b is not o]
    claimed = {id(b.info.get("screen_on")) for b in mates if b.pair is None and (b.group == "WR" or o.group != "WR")}          # le receveur écarté est déjà devant son homme : un lineman ne le lui prend pas
    bubble = o.group == "WR" and c.info.get("route") == "bubble"
    spot = c.route[min(len(c.route), 3) - 1] if bubble and c.state != "carrier" else c.route[-1] if c.state == "route" and c.route else (c.x, c.y)          # bulle : là où le ballon arrive, pas où la route finit
    best, who = 99.0, None
    near = 0.3 if bubble else 1.0          # bulle : chaque receveur écarté bloque celui qu'il a devant lui, il n'ira pas chercher plus loin à temps
    for d in w.dfn:
        if d.pair is not None or d.state == "down" or d in skip or id(d) in claimed or d.x < min(o.x, w.los) - 1.0:
            continue
        reach, danger = o.dist(d), d.dist_to(*spot)
        if reach < 9.0 and danger < 11.0 / near and near * danger + 0.8 * reach < best:
            best, who = near * danger + 0.8 * reach, d
    o.info["screen_on"] = who
    if who is None:
        rank = sorted(mates + [o], key=lambda b: abs(b.y - spot[1])).index(o)
        o.steer(max(spot[0], w.los) + 2.5 + 1.2 * rank, spot[1] + (o.y - spot[1]) * 0.35, factor=0.95, arrive=False)
        return
    ahead = min(0.6, o.dist(who) / 9.0) if bubble else 0.0        # il va où son homme sera, pas où il est
    wx, wy = who.x + who.vx * ahead, who.y + who.vy * ahead
    ux, uy = _unit(spot[0] - wx, spot[1] - wy)                    # entre l'homme et le receveur
    lead = min(1.6, 0.25 * o.dist(who))
    o.info["target"] = who
    o.steer(wx + ux * lead, wy + uy * lead, arrive=False)


def _lead_block(w: World, o: Body, c: Body):
    """
    Deuxième retourneur : il ouvre la route. Il choisit l'homme libre qui menace le plus le porteur, va à sa rencontre et s'y tient ; si tous sont déjà pris, il double le
    bloqueur le plus proche de la route au lieu de courir pour rien.
    """
    def ok(d):
        return d.state != "down" and d.label not in ("K", "P") and d.x > c.x - 0.5 and (d.pair is None or d.pair.help < 1)
    tgt = o.info.get("target")
    if tgt is None or not ok(tgt) or tgt.pair is not None or tgt.dist(c) + 1.5 < o.dist(tgt):          # pris par un autre, ou passé : on change d'homme
        free = [d for d in w.dfn if ok(d) and d.pair is None and d.dist(c) < 34.0]
        if free:
            tgt = min(free, key=lambda d: d.dist(c) + 0.7 * abs(d.y - c.y) + 0.8 * max(0.0, o.dist(d) - d.dist(c)))
        else:
            held = [d for d in w.dfn if ok(d) and d.pair is not None and d.dist(c) < 14.0]
            tgt = min(held, key=lambda d: d.dist(c) + 0.6 * o.dist(d), default=None)
        o.info["target"] = tgt
    if tgt is None:
        o.steer(c.x + 6.0, c.y + (o.y - c.y) * 0.3, arrive=False)
        return
    ux, uy = _unit(c.x - tgt.x, c.y - tgt.y)
    lead = min(6.0, 0.45 * o.dist(tgt))                                    # point de rencontre sur sa course vers le porteur, pas là où il est
    o.steer(tgt.x + ux * lead, tgt.y + uy * lead, arrive=False)


ANCHOR, MASS = 0.12, 0.12            # points de duel par point d'écart de gabarit : bloc de passe, bloc de course
SEE_LB, OL_AWARE = 0.25, 75.0        # points de duel par point d'awareness d'un lineman qui monte sur un linebacker


STALK, STALK_BLOCK, STALK_AVG = -18.0, 0.8, 45.0          # duel moyen d'un receveur contre un DB, ce que pèse son bloc, bloc moyen d'un receveur
DB_SHED, DB_SHED_AVG = 0.6, 64.0                          # dégagement d'un DB : poids de plus face à un lineman ou un tight end, note moyenne


def _stalk_edge(o: Body, d: Body) -> float:
    """Receveur (ou back) qui bloque un corner ou un safety : son bloc contre le block shedding, puis le plaquage et la vitesse du DB."""
    mine = o.p.mix(run_block_strength=.45, run_block_footwork=.55) - STALK_AVG
    his = 0.75 * (d.p["block_shedding"] - DB_SHED_AVG) + 0.15 * (d.p["tackle"] - 72.0) + 0.1 * (d.p["speed"] - 82.0)
    return STALK + STALK_BLOCK * mine - 1.3 * his


def _block_value_run(b: Body, inside: bool) -> float:
    p = b.p
    return p.mix(run_block_strength=.55, run_block_footwork=.45) if inside else p.mix(run_block_footwork=.6, run_block_strength=.4)


def _shed_value(d: Body, inside: bool) -> float:
    p = d.p
    return p.mix(block_shedding=.5, strength=.3, tackle=.2) if inside else p.mix(block_shedding=.4, tackle=.25, speed=.35)


def st_block_value(b: Body) -> float:
    """Équipes spéciales : les mêmes qualités de base des deux côtés (les remplaçants de tous les postes s'y affrontent)."""
    return b.p.mix(strength=.4, awareness=.3, size=.2, run_block_strength=.1)


def st_shed_value(d: Body) -> float:
    return d.p.mix(strength=.4, awareness=.3, size=.2, block_shedding=.1)


REACH_FOOT = 1.5                            # poids de l'écart footwork / dégagement sur un reach block
REACH_COST = 18.0                           # points perdus par le bloqueur qui doit passer à l'extérieur d'un joueur de bord (la moitié s'il est presque en face)


def _is_reach(w: World, o: Body, d: Body) -> bool:
    """Reach block : course large, un OL ou un TE parti à l'intérieur d'un défenseur de bord posé sur la ligne doit passer à l'extérieur de lui."""
    return bool(w.wide_run) and not getattr(o, "info", {}).get("fan") and o.group in ("OL", "TE") and d.x0 < w.los + 2.6 and w.wide_run * (d.y0 - w.ball_y) > 2.5 and w.wide_run * (d.y0 - o.y0) > 0.2


MOMENTUM = 2.0           # points de bloc par yard/s d'élan au-delà d'une allure de trot


def _leverage(w: World, o: Body, d: Body) -> float:
    """
    Levier sur la ligne : un bloqueur aligné entre son homme et le trou l'a déjà enfermé (down block, sortie de l'ailier) ; aligné de l'autre côté, il doit le contourner
    (cut-off du côté opposé, zone). Un guard qui tire arrive lancé sur un homme qui ne le voit pas venir.
    """
    if o.info.get("crack") and d is o.info.get("target"):                       # crack : il arrive de l'extérieur, dans son angle mort
        return T2.CRACK_HIT
    if o.group == "OL" and o.info.get("turned") and d.x0 >= w.los + 2.6:          # un guard qui a tiré arrive lancé sur un joueur plus léger : plus il va vite vers lui, plus il le déplace
        ux, uy = _unit(d.x - o.x, d.y - o.y)
        return MOMENTUM * max(0.0, o.vx * ux + o.vy * uy - 1.5)
    if w.aim is None or o.group not in ("OL", "TE") or d.x0 >= w.los + 2.6:
        return 0.0
    if o.info.get("kick") and (o.group == "OL" or d.info.get("wise")):
        return -8.0 if d.info.get("wise") else T2.PULL_HIT
    s = 1.0 if w.aim > d.y0 else -1.0
    return T2.LEVER * max(-1.5, min(1.5, s * (o.y0 - d.y0)))


def _hinge_edge(w: World, o: Body, d: Body, edge: float) -> float:
    """
    Hinge : il ne pousse pas, il fait écran, donc l'écart de force compte peu. Arrivé à l'intérieur de son homme, entre lui et le ballon, il a l'opposition ; arrivé trop
    tard, il le heurte de côté et le retarde seulement.
    """
    inside = (o.info.get("inward") or (1.0 if w.ball_y > d.y0 else -1.0)) * (o.y - d.y) > 0.1
    return (T2.HINGE_HOLD if inside else T2.HINGE_LATE) + 0.3 * edge


def _reach_edge(w: World, o: Body, d: Body) -> float:
    """Le footwork du bloqueur (et un peu sa vitesse) contre le dégagement, la vitesse et la force du joueur de bord, qui a le levier."""
    gap = o.p.mix(run_block_footwork=.8, speed=.2) - d.p.mix(block_shedding=.45, speed=.35, strength=.2)
    return REACH_FOOT * gap - REACH_COST * min(1.0, 0.5 + 0.5 * w.wide_run * (d.y0 - o.y0))


DUEL_SD = 7.0             # course : variation d'un duel de bloc d'une action à l'autre (points)
MISFIT, MISFIT_BY, MISFIT_FOR = 0.42, 3.5, 0.9          # linebacker moyen : part des actions où il se trompe de trou, de combien (yards), et combien de temps après la remise (s)
READ_SD = 0.3             # ... et du temps de lecture d'un linebacker (écart relatif)


def _new_blocks(w: World, carrier: Optional[Body], kind: str, ctx: float, inside: bool = True, states=None, skip=()):
    """Engagements : un bloqueur au contact de sa cible (ou d'un défenseur libre qui passe devant lui) commence un duel."""
    for o in w.off:
        if o.pair is not None or o.group in ("QB",) or o is carrier or o.stun > 0 or o.state in ("route", "carrier") or o.info.get("runoff") or o.info.get("returner") and carrier is None:      # le retourneur attend le ballon : il ne bloque personne
            continue
        if o.info.get("pull_to") is not None and not o.info.get("turned"):     # il tire : il passe derrière ses coéquipiers sans s'arrêter
            continue
        if states is not None and o.state not in states:
            continue
        tgt = o.info.get("target")
        cands = [tgt] if tgt is not None else []
        if not o.info.get("kick"):                                             # le kick-out garde son homme, sans s'arrêter en route
            cands += [d for d in w.dfn if d is not tgt and d.pair is None and d.dist(o) < (LEAD_CONTACT if o.info.get("sweep") and d.group != "DL" and d.x > o.x - 0.5 else BRUSH if kind == "run" and not w.st else 1.1) and not (w.t < 1.6 and d.info.get("kept"))]      # laissé au kick-out
        beaten = o.info.get("beaten")
        for d in cands:
            if d is not None and d.info.get("kept") is d and w.t < READ_TIME and kind == "run":          # le défenseur que le QB lit : personne ne le touche
                continue
            if d is None or d.state == "down" or d.dist(o) > (T2.ST_CONTACT if w.st else LEAD_CONTACT if o.info.get("turned") and d.group in ("LB", "S", "CB") else REACH_HIM if kind == "run" and d is tgt else BRUSH if kind == "run" else 1.35) or d in skip:
                continue
            if d.pair is not None and d.pair.help >= 1:
                continue
            if beaten is not None and beaten[0] is d and w.t < beaten[1]:
                continue
            if kind == "run" and w.st:                          # équipes spéciales : n'importe quel poste bloque et se dégage
                edge = st_block_value(o) - st_shed_value(d) + T2.RUN_CTX_W * ctx
            elif kind == "run":
                edge = (_block_value_run(o, inside) - _shed_value(d, inside) + _leverage(w, o, d) if not _is_reach(w, o, d) else _reach_edge(w, o, d)) + T2.RUN_CTX_W * ctx
                if o.group in ("WR", "RB") and d.group in ("CB", "S"):          # bloc de receveur : il se place devant le DB et le tient à distance, le DB se dégage ou non
                    edge = _stalk_edge(o, d) + T2.RUN_CTX_W * ctx
                elif d.group in ("CB", "S"):
                    edge -= DB_SHED * (d.p["block_shedding"] - DB_SHED_AVG)
                if o.group in ("OL", "TE") and d.group == "DL":              # la masse contre la masse, surtout droit devant
                    edge += (MASS if inside else 0.5 * MASS) * (o.p["size"] - d.p["size"])
                elif o.group == "OL" and d.group == "LB":            # au deuxième rideau, c'est l'angle : il voit où le linebacker va passer
                    edge += SEE_LB * (o.attr("awareness") - OL_AWARE)
                if DUEL_SD > 0.0:                                 # le même duel ne se joue jamais deux fois pareil : départ, placement des mains, appuis
                    edge += w.rng.gauss(0.0, DUEL_SD)
                if o.info.get("hinge") and d is tgt:
                    edge = _hinge_edge(w, o, d, edge)
            else:
                edge = o.p.mix(pass_block_footwork=.5, pass_block_strenght=.5) - d.p.mix(pass_rush_technique=.55, pass_rush_strength=.45) - ctx
            w.engage(o, d, edge, kind)
            break


# ----------------------------------------------------------------------------- COURSE
def run_2d(off, dfn, play: RunPlay, cov: Coverage, def_tags, oc_quality: float, dc_quality: float, rng, plan_off: float = 0.0,
           plan_def: float = 0.0, formation: Optional[str] = None, blitz: Optional[Blitz] = None, los: float = 25.0,
           ball_y: float = G.MID, record: bool = True, press: bool = False, motion: Optional[str] = None, motion_key: str = "",
           spots: Optional[dict] = None, start: Optional[dict] = None, show: bool = False, strength: Optional[str] = None, matchups: Optional[dict] = None,
           plan_only: bool = False, rpo: Optional[dict] = None, known: float = 0.0, baited: float = 0.0) -> R.RunResult:
    formation = formation or "under_center"
    inside = play.gap == "inside"
    snap_key = "" if plan_only else motion_key or f"{rng.random()}"          # l'alignement réel de la défense sur ce snap (geometry.stance) ; l'aperçu montre le front tel qu'il est dessiné
    # Ni le jeu, ni le front adverse, ni la formation ne donnent de points ici : c'est le terrain qui dit ce qu'ils valent (les points de play.fit et play.bonus ne servent qu'au moteur rapide)
    ctx = (_ctx_coach(oc_quality, dc_quality)
           - T2.TAG_RUN_SCALE * defense_tag_points(def_tags, "run", play.gap) + plan_off - plan_def)
    ctx += T2.RUN_ADJ.get(play.id, play.ctx_adj)
    ctx -= R.Tuning.RZ_RUN * R.red_zone_squeeze(100.0 - los)              # zone rouge : la défense se resserre (comme le moteur de ligue)
    option = None
    if play.option:                                          # le QB lit l'ailier : il garde (style « sneak » : le QB porte) ou il donne (le back porte) ; rien n'est ajouté aux blocs, la bonne lecture paie sur le terrain
        lined = G.offense_alignment(off, formation, los, ball_y, spots, flip=G.formation_flip(los, ball_y), strength=strength)
        front, _ = G.defense_alignment(dfn, cov.id, _rushers(dfn, blitz), lined, los, ball_y, press, matchups)
        if snap_key:
            G.stance(front, los, snap_key)
        option = R.option_decision(off, dfn, def_tags[0] if def_tags else None, blitz is not None and bool(blitz.extra_rushers), rng, play.read or "end",
                                   _option_man(play, dfn, front, ball_y, los), _sweeps(play))
    keeps = option["keep"] if option is not None else play.carrier == "QB"
    style = "sneak" if keeps and option is not None else play.style or ("draw" if play.id == "draw" else "counter" if play.id.startswith("counter") else "sneak" if keeps else "base")
    if style == "counter" and option is not None and _sweeps(play):          # counter read donné : le back part large à l'opposé des guards, sans faux départ ni appui planté
        style = "base"
    tag1 = def_tags[0] if def_tags else None
    react_shift = (-0.15 if tag1 == "run" else 0.25 if tag1 == "pass" else 0.0) + {"draw": 0.35}.get(style, 0.0)
    if style == "draw":
        formation = "shotgun"
    off_slots = G.offense_alignment(off, formation, los, ball_y, spots, flip=G.formation_flip(los, ball_y), strength=strength)
    rushers = _rushers(dfn, blitz)
    def_slots, jobs = G.defense_alignment(dfn, cov.id, rushers, off_slots, los, ball_y, press, matchups)
    if snap_key:
        G.stance(def_slots, los, snap_key)
    shown = _show(dfn, rushers, def_slots, los, ball_y) if show else []
    w = World(rng, los, ball_y, off_slots, def_slots, jobs, record)
    _mark_show(w, shown)
    w.run_play, w.known, w.baited = True, known, baited
    w.edge = getattr(dfn, "edge", None) or "squeeze"
    _send(w, dfn, blitz)
    _shift(w, dfn, cov.id, rushers, off_slots, press, matchups, start, bool(motion))
    w.motion = PRE.apply(w, motion, dc_quality, motion_key) if motion else None
    if w.motion and w.motion.get("applied"):
        ctx += MOT.points(w.motion["id"], cov.family, "run", w.motion["late"], True)
    qb = w.body(off.qb)
    custom = play.aim is not None                                  # concept de course du joueur
    aim_y, width = (ball_y + play.aim, play.width) if custom else G.run_aim(play.id, ball_y)
    sch = RSC.custom(play.front, play.kick, play.pullers, next((lab for lab, job in play.jobs.items() if job == "lead"), ""), quick=play.give == "quick") if custom else RSC.scheme(play.id)
    if custom and play.opt:
        sch = RSC.optioned(sch, play)
    toward = 1.0 if aim_y >= ball_y else -1.0                       # côté du jeu
    w.aim_y, w.toward = aim_y, toward
    keep_y = give_y = aim_y
    if sch is not None and option is not None and sch.keep_aim is not None:      # option : le QB et le back n'attaquent pas le même endroit
        keep_y, give_y = ball_y + toward * sch.keep_aim, ball_y + toward * sch.give_aim
        aim_y = keep_y if option["keep"] else give_y
        inside = abs(aim_y - ball_y) < 6.0
        width = 1.6 if inside else 2.4
    pitch = sch is not None and sch.pitch and option is not None
    if pitch and sch.dive and len(off.rbs) < 2:                    # triple option avec un seul back : c'est lui qui plonge, il n'y a plus de pitch
        pitch, give_y = False, ball_y + toward * 1.8
        if not option["keep"]:
            aim_y, inside, width = give_y, True, 1.6
    named = next((b for b in w.off if play.runner and b.label == play.runner), None)          # porteur choisi par le joueur : n'importe qui peut avoir le ballon
    give = play.give or ("reverse" if play.id == "reverse" else "jet" if play.id.startswith("jet_") else "toss" if play.id.startswith(("toss_", "crack_toss_")) else "")
    wr_carry = (play.carrier == "WR" or give in ("jet", "reverse")) and style != "sneak" and (named is not None or bool(off.wrs))
    if named is not None and style != "sneak":
        runner_p = named.p
    elif wr_carry:                                                   # jet sweep : le receveur du côté du jeu en motion ; reverse : le receveur de l'autre côté
        side = -1.0 if aim_y >= ball_y else 1.0               # le receveur vient de l'autre côté du jeu, en motion derrière le QB
        loose = [p for p in off.wrs if w.body(p).x0 < los - 0.9] or off.wrs          # un joueur aligné sur la ligne n'a pas le droit de partir en motion
        runner_p = max(loose, key=lambda p: side * (w.body(p).y - ball_y))
    else:
        runner_p = off.qb if style == "sneak" else off.rbs[0] if off.rbs else (off.wrs[0] if off.wrs else off.qb)
    c = w.body(runner_p)
    gun = qb.x0 < los - 3.0                                         # d'après sa place réelle : doubles, trips... sont aussi des formations shotgun, la pistol aussi place le QB en retrait
    shotgun = gun and abs(c.y0 - qb.y0) >= 1.0 and not wr_carry      # le back est à côté du QB
    t_hand = 0.45 if shotgun else 0.6
    ran = wr_carry and named is not None and (c.x0 < los - 2.0 or bool(w.motion) and w.motion.get("applied") and w.motion["mover"] == c.label)          # il est déjà en motion, ou dans le champ arrière : il prend le ballon lancé, d'où il est au snap
    if ran:
        t_hand = max(0.2, min(1.2, (abs(c.y - qb.y0) - 0.5) / 7.5)) + (0.25 if give == "reverse" else 0.0)
        react_shift += 0.3 if give == "reverse" else 0.1
    elif wr_carry:                                             # le receveur arrive en motion juste derrière le QB (jet) ou après une fausse remise au back (reverse)
        sd = 1.0 if aim_y >= ball_y else -1.0
        lined = (c.x0, c.y0)
        c.x = c.x0 = qb.x0 + 0.9 if gun else los - 2.2          # shotgun : il passe devant le QB ; sous le centre : derrière lui
        c.y = c.y0 = ball_y - sd * (JET_FROM if give == "jet" else 7.0)
        c.vy = sd * (JET_PACE if give == "jet" else 6.0)                                      # déjà lancé vers le côté du jeu à la remise
        t_hand = 0.6 if give == "reverse" else 0.3
        react_shift += 0.3 if give == "reverse" else 0.1
        if record:                                           # trace : sa course d'avant-snap, depuis sa place dans l'alignement (sinon il apparaîtrait d'un coup derrière le QB)
            w.rec.presnap = w.rec.run_up(c, lined, PRE.FRAME_EVERY * DT, 6.0)          # vitesse moyenne de la motion
    # la remise se fait au contact : contre le QB s'il est en retrait, sinon là où il va porter le ballon en reculant
    wide_mesh = max(-MESH_SIDE, min(MESH_SIDE, 0.3 * (aim_y - ball_y))) * (1.0 if gun else 1.8 if inside else MESH_OPEN)          # course large sous le centre : le QB ouvre et court à la rencontre du back
    mesh = ((min(los - 1.9, max(qb.x0 + 0.9, c.x - 0.7)) if gun else los - 2.2) if ran else c.x0 if wr_carry else qb.x0 + 0.6 if shotgun else qb.x0 - 0.2 if gun else los - (MESH_QUICK if sch is not None and (sch.quick or play.id.startswith("dive")) else MESH_DEEP if inside else MESH_WIDE), qb.y0 + (0.0 if wr_carry else wide_mesh))
    if sch is not None and sch.quick:
        t_hand -= 0.15
    if style == "draw":                                      # le QB montre la passe, le RB attend : remise tardive
        t_hand, mesh = 1.0, (los - 5.6, ball_y)
    elif style == "counter":                                 # pas de leurre du côté opposé, puis retour vers le point d'attaque
        near = toward * (c.y0 - ball_y) > 1.0                # parti du côté du jeu (shotgun, split back) : son faux départ va vers le QB, il prend le ballon là et repart
        mesh = (min(mesh[0], los - MESH_COUNTER), ball_y + (0.5 if near else COUNTER_MESH[0] if shotgun else COUNTER_MESH[1]) * (1 if aim_y >= ball_y else -1))          # en shotgun, l'échange se fait contre le QB, il ne le dépasse pas
        t_hand += 0.05 if near and shotgun else 0.3
    if pitch and not option["keep"]:                         # pitch : le back court large, à l'extérieur du QB
        mesh = (los - 4.6, ball_y + toward * 5.5)
        t_hand = max(t_hand, 0.6) + 0.15
    if option is not None and _sweeps(play) and not option["keep"]:          # power read, counter read : le back passe devant le QB à plat, déjà lancé vers le large
        mesh = (max(qb.x0 + 0.6, los - 4.6) if shotgun else los - 4.2, ball_y + (0.8 if aim_y >= ball_y else -0.8))
    toss = option is None and give == "toss" and not wr_carry     # toss : le QB lance le ballon en arrière au back parti au large, pas de remise main à main
    side_pitch = shotgun and option is None and not inside and not toss and c.group == "RB" and toward * (c.y0 - qb.y0) > 0.0 and style not in ("draw", "counter")      # shotgun, course large du côté du back : il est déjà devant le QB, un échange l'arrêterait ; il part au large et le QB lui pitche
    if side_pitch:
        mesh = (los - 5.0, ball_y + toward * 4.5)
    lat = None                                                                 # ballon en l'air : (départ, arrivée, x, y du lâcher)
    if toss:
        mesh = (los - 5.0, ball_y + toward * 3.5)
    jab = None
    if style == "counter" and c.group == "RB":                                    # counter : pas de côté franc à l'opposé du jeu, il plante, puis il coupe
        away = toward * (ball_y - c.y0)                                           # déjà décalé à l'opposé (shotgun) : le pas est plus court
        jab = (c.x0 + 0.5, c.y0 - toward * (1.2 if away < -1.0 else max(1.2, min(COUNTER_STEP, COUNTER_STEP - away))))
    if jab is not None:
        w.mark("jab", player=c.p.id, side=-toward, plant=round(JAB_T, 2))
    # --- assignations de blocage : les défenseurs les plus proches du point d'attaque d'abord, chacun pris par le bloqueur libre le
    # plus proche en largeur (ligne, TE) ; les linebackers sont pris par un bloqueur qui monte au second rideau
    jobs_of = play.jobs
    fb = next((w.body(p) for p in off.rbs[::-1] if p is not runner_p), None) if len(off.rbs) > 1 else None                   # bloqueur de tête : le fullback, ou à défaut un TE / H-back en retrait (le « sniffer »)
    if fb is not None and w.motion and w.motion.get("applied") and abs(fb.y0 - ball_y) > 5.0 and fb.label == w.motion["mover"]:
        fb = None                                                            # il a quitté le champ arrière en motion (Harry, Hotel) : il bloque dehors, il ne mène plus
    sniffer = fb is None
    if sniffer:
        fb = next((b for b in w.off if b.group == "TE" and b.x0 <= los - 1.2 and RSC.attached(b, w.off) and b.label not in play.jobs), None)      # un TE écarté ne mène pas
    if fb is not None and (fb.label in jobs_of or fb.label in play.rules):
        fb = None
    if sniffer and fb is not None and len(off.rbs) < play.min_rb <= len(off.rbs) + 1:     # un jeu qui demande un fullback n'est pas mal exécuté avec un sniffer
        ctx += 1.5
    line = [b for b in w.off if ((b.group == "OL" and b.label not in play.pullers and jobs_of.get(b.label) != "hinge") or (b.group == "TE" and b.label not in jobs_of)
                                 or (b is not c and jobs_of.get(b.label) == "block")) and b is not fb]
    box = [d for d in w.dfn if (d.job and d.job.kind == "rush") or d.group in ("DL", "LB") or (d.group == "S" and d.x < los + 8.5)]
    read_d = _front_men(box, toward, ball_y, los).get(sch.read) if custom and play.opt else w.body(R.read_defender(dfn, play.read)) if custom and play.option and play.read else None      # concept du joueur : le défenseur lu n'a pas de bloqueur
    if read_d is not None and not play.opt:                          # (option complète : _scheme_front le met de côté lui-même)
        box = [d for d in box if d is not read_d]
    rules = dict(play.rules) if custom else RSC.rules_of(sch, RSC.cast(sch, [b for b in w.off if b is not c], toward, ball_y, los)) if sch is not None and sch.rules else {}
    if rules:                                                      # règles lineman par lineman (block_rules) : le front dit ce qu'elles donnent, le schéma s'occupe des autres
        hole = keep_y if sch is not None and sch.front == "gap" else aim_y
        busy = {b.label for b in w.off if b is c or b is fb or b.group in ("OL", "TE") and (b.label in play.pullers or b.label in jobs_of) and b.label not in rules}
        plan = BR.resolve({lab: r for lab, r in rules.items() if lab not in busy}, [b for b in w.off if b is not c], box, toward, ball_y, los, hole, [read_d] if read_d is not None else (), busy)
        if custom and inside and "kick_end" in rules.values():     # tout le monde ferme vers l'intérieur, un homme est sorti : le trou est entre les deux
            hole = aim_y = keep_y = give_y = BR.opened(plan, toward, ball_y, los, aim_y)
        got = _apply_rules(w, plan, box, hole, toward, ball_y, los)
        line = [o for o in line if o.label not in plan]
        box = [d for d in box if id(d) not in got]
    hinges = [b for b in w.off if b is not c and jobs_of.get(b.label) == "hinge"]
    for b in sorted(hinges, key=lambda b: toward * (b.y - ball_y) if b.group == "OL" else -99.0):      # consigne du joueur : pas intérieur, puis il ferme le côté opposé. Du plus large au centre, un homme chacun
        front = [d for d in box if d.x < los + 2.6]
        if b.group == "OL":                                              # un lineman prend l'homme en face de lui ou à l'extérieur, vers le côté opposé
            far = min((d for d in front if -4.0 < toward * (d.y - b.y) < 0.9), key=lambda d: abs(d.y - b.y), default=None)
        else:
            far = _front_men(box, toward, ball_y, los)["back_emol"] if toward * (b.y - ball_y) < 2.0 else None
        if far is None:                                                  # personne à fermer : il bloque comme les autres
            if b.group in ("OL", "TE"):
                line.append(b)
            continue
        b.info.update(target=far, hinge=True, inward=toward)
        box = [d for d in box if d is not far]
    taken = set()
    hole_y = keep_y if sch is not None and sch.front == "gap" else aim_y          # les bloqueurs ouvrent toujours le même trou, que le QB garde ou donne
    if sch is not None:
        taken, used, lu = _scheme_front(w, sch, line, box, c, hole_y, toward, ball_y, los)
        read_d = read_d if custom and not play.opt else lu
        line = [o for o in line if id(o) not in used]
        box = [d for d in box if id(d) not in taken]
    w.aim = hole_y
    w.wide_run = (1.0 if aim_y > ball_y else -1.0) if abs(aim_y - ball_y) > 5.0 else 0.0
    gap_front = sch is not None and sch.front == "gap"
    if not gap_front:                                                              # la ligne adverse d'abord, un homme chacun ; ceux qui restent montent aux linebackers
        for o, d in _cover_front([o for o in line if o.info.get("target") is None], [d for d in box if d.x < los + 2.5], toward, ball_y):
            o.info.update(target=d, climb=False)
            taken.add(id(d))
        box = [d for d in box if id(d) not in taken]
        if style not in ("draw", "sneak") and not (sch is not None and (sch.passet or sch.iso)) or option is not None:
            _zone_combos(line, taken, toward, ball_y, los, reach=not inside)
    for d in [] if gap_front else sorted(box, key=lambda d: abs(d.y - aim_y) + 0.35 * max(0.0, d.x - los - 1.0)):
        reach = 3.4 if d.x < los + 2.5 else 5.0
        free = [o for o in line if o.info.get("target") is None and abs(o.y - d.y) <= reach]
        if not free:
            continue
        o = min(free, key=lambda o: abs(o.y - d.y) + (0.5 if (o.y - d.y) * (aim_y - d.y) < 0 else 0.0))
        o.info["target"] = d
        o.info["climb"] = d.x >= los + 2.5
        taken.add(id(d))
    if fb is not None and (style != "sneak" or sch is not None) and fb.info.get("target") is None and not fb.info.get("lead"):
        fb.info["lead"] = True
    for pull in (b for b in w.off if b.label in play.pullers and b.info.get("kick") is None and b.info.get("pull_to") is None):
        pull.info["lead"], pull.info["climb"] = True, False
        pull.info["pull_to"] = pull.info["hole"] = aim_y
    for b in (b for b in w.off if b is not c and b.label in jobs_of):
        job = jobs_of[b.label]
        if job in ("lead", "kick") and b.info.get("kick") is None and b.info.get("target") is None:          # personne à sortir : il entre dans le trou
            b.info["lead"] = True
            if not inside and b.group == "RB":                      # course large : il file vers le bord devant le porteur et prend le premier homme qui se présente
                b.info["pull_to"] = b.info["hole"] = aim_y - toward * LEAD_IN
        elif job == "runoff":
            b.info["runoff"] = True
        elif job == "crack":                                    # le défenseur de la boîte le plus proche, vers l'intérieur
            inner = [d for d in box if id(d) not in taken and (d.y - b.y) * (ball_y - b.y) >= 0 and d.dist(b) < 12.0]
            if inner:
                b.info["target"] = min(inner, key=lambda d: d.dist(b))
                taken.add(id(b.info["target"]))
    for wr in (b for b in w.off if b is not c and ((b.group == "WR" and b.label not in jobs_of) or jobs_of.get(b.label) == "stalk")):
        cands = [d for d in w.dfn if d.group in ("CB", "S") and id(d) not in taken and d.dist(wr) < 10.0]
        if not cands and wr.info.get("target") is None:                             # personne devant lui : il monte au second rideau sur l'homme libre le plus proche, il ne revient pas vers le porteur
            cands = [d for d in w.dfn if d.group in ("LB", "CB", "S") and id(d) not in taken and d.x > los + 2.6 and (d.job is None or d.job.kind != "rush")]
        if cands and wr.info.get("target") is None:
            d = min(cands, key=lambda d: d.dist(wr))
            wr.info["target"] = d
            taken.add(id(d))
    for d in w.dfn:
        aw = d.attr("awareness")
        if d.group == "LB" or (d.group == "S" and d.x < los + 8.5):
            d.react = max(0.1, T2.LB_REACT - 0.006 * (aw - 75.0) + react_shift)
            d.info["fill"] = (T2.LB_FILL if d.group == "LB" else T2.S_FILL) - (1.2 if tag1 == "run" else 0.0)          # le safety descendu dans la boîte n'a que la course : il vient la chercher
        else:
            d.react = max(0.2, T2.DB_REACT + (0.15 if d.job and d.job.deep else 0.0) - 0.008 * (aw - 75.0) + react_shift)
    if rpo is not None:                                                         # RPO donnée : le défenseur lu est parti couvrir la passe (bonne lecture), ou il est déjà sur la course (mauvaise)
        reader = R.read_defender(dfn, play.read or "linebacker")
        d = w.body(reader) if reader is not None else None
        if d is not None and not (d.job is not None and d.job.kind == "rush"):
            d.info["dropped"] = not rpo["commit"]
            d.react = d.react + RPO_DROP if d.info["dropped"] else max(0.1, d.react - RPO_COMMIT)
            w.mark("read", player=d.p.id, how="crash" if rpo["commit"] else "contain")
    if plan_only:                                                               # aperçu de l'éditeur (run_look) : les blocs sont posés, on ne joue pas l'action
        w.runner = c
        return w
    real = [(d, d.x0, d.y0) for d in w.dfn]                                     # les trous sont ceux du front appelé, pas ceux du pas de côté de ce snap
    for d in w.dfn:
        d.x0, d.y0 = d.info.get("book", (d.x0, d.y0))
    _assign_fits(w, dfn, blitz, aim_y)                                          # run fit de la pression appelée : trous, techniques, roam
    for d, x, y in real:
        d.x0, d.y0 = x, y
    flags: List[str] = []
    w.holder = qb
    if style == "sneak":
        w.holder = c
        if play.max_yards:                                   # sneak : couloir étroit ; le QB qui garde sur une option court dans la largeur du jeu
            width = 0.8
    lane = aim_y
    cuts, planted = 0, False
    next_lane_t = t_hand
    vision = runner_p["vision"] if runner_p is not off.qb else 60.0
    tackler, how = None, "timeout"
    decoy = w.body(off.rbs[0]) if style == "sneak" and not play.max_yards and off.rbs and (option is not None or play.id == "qb_draw") else None      # le QB garde : le back joue quand même la course
    diver = w.body(off.rbs[1]) if pitch and sch.dive and len(off.rbs) > 1 else None          # triple option : le fullback plonge le premier, ballon ou pas
    if diver is not None:
        diver.info["lead"], diver.info["target"] = True, None
    if option is None and c is not qb and style != "sneak":                # ailier opposé que personne ne bloque : la contain d'abord (boot, reverse, cutback), la poursuite ensuite
        aimed = {id(b.info.get("target")) for b in w.off}
        for d in w.dfn:
            if d.job is not None and d.job.kind == "rush" and d.x < los + 2.2 and toward * (d.y - ball_y) < -BACK_EDGE and id(d) not in aimed:
                d.info["chase"] = rng.random() < R.crash_chance(d.attr("awareness"))
    if w.wide_run and option is None:                                      # course large : l'ailier du côté du jeu fixe le bord au lieu de monter dans le champ arrière ; un ailier indiscipliné monte quand même
        end = max((d for d in w.dfn if d.job is not None and d.job.kind == "rush" and d.x < los + 2.2 and 3.0 < toward * (d.y - ball_y) < 10.0), key=lambda d: toward * d.y, default=None)
        if end is not None and rng.random() >= UPFIELD * R.crash_chance(end.attr("awareness")):
            end.info["sets"] = toward
    decoy_side = -1 if aim_y >= ball_y else 1
    faker = next((b for b in w.off if b is not c and jobs_of.get(b.label) in ("fake", "fake_away")), None) if decoy is None else None          # il joue une fausse course : les linebackers le suivent le temps de voir où est le ballon
    fake_y = 0.0
    if faker is not None:
        decoy, fake_y = faker, ball_y + toward * (1.4 if jobs_of[faker.label] == "fake" else -FAKE_AWAY)
    to_aim = 1.0 if aim_y >= ball_y else -1.0
    guides = [b for b in w.off if b.info.get("pull_to") is not None and abs(b.info["hole"] - aim_y) < 3.5]
    guide = guides[-1] if guides else None                                 # le porteur suit celui qui entre dans le trou
    ahead = guide or next((b for b in w.off if b.group == "OL" and b.info.get("kick") == 1.0 and sch.on == "emol"), None) if sch is not None else guide      # ... et attend le guard, même s'il ne fait que sortir l'ailier
    ahead = ahead or next((b for b in w.off if b.group in ("WR", "TE") and b.info.get("kick") == 1.0 and w.motion and w.motion.get("mover") == b.label), None)      # ... ou le joueur en motion qui vient le faire
    trapped = next((b.info["target"] for b in w.off if b.info.get("kick") and b.info.get("target") is not None and b.info["target"].info.get("trapped")), None) if inside and option is None else None
    zone_in = inside and not gap_front and style == "base" and not (sch is not None and (sch.quick or sch.iso))          # inside zone : le back lit
    w.zone_side = toward if zone_in and not (sch is not None and sch.duo) else 0.0
    crash = option is not None and option["crash"]
    # jeu à lecture, back derrière le QB (pistol, sous le centre) : le QB s'écarte du côté opposé au défenseur lu et laisse le back passer entre eux ; il a les deux devant la poitrine
    open_y, ride_man = None, decoy if c is qb else c
    if option is not None and read_d is not None and not shotgun and not pitch and not _sweeps(play) and ride_man is not None and abs(ride_man.y0 - ball_y) < 1.2:
        look = 1.0 if read_d.y >= ball_y else -1.0
        across = look * (give_y - ball_y) < 0.0              # zone à l'opposé du défenseur lu (read option) ; sinon le back plonge droit devant lui (veer, midline)
        open_y = ball_y - (OPEN_STEP if across else 0.75) * look
        mesh = (mesh[0] + (0.5 if across else 0.0), ball_y + (-0.35 if across else 0.1) * look)          # il prend le ballon en passant devant le QB, déjà tourné vers son trou
    if option is not None and read_d is not None:
        w.mark("read", player=read_d.p.id, how="crash" if crash else "contain")
    sweep = option is not None and _sweeps(play)
    met = False                                                               # le back est arrivé au point de remise
    # --- avant que le porteur ne passe la ligne
    while w.t < 3.5:
        w.t += DT
        t = w.t
        has_ball = w.holder is c
        # attaque
        if jab is not None and not planted and t >= JAB_T:                      # il plante le pied : l'élan du faux départ est perdu, il ne dérive pas
            planted = True
            c.vx, c.vy = c.vx * 0.6, c.vy * PLANT
        if not has_ball and (toss or side_pitch):
            qb.steer(qb.x - 0.5, qb.y + toward * 0.6, factor=0.45)              # il pivote sur place vers le côté du jeu
            if lat is None:
                c.steer(mesh[0], mesh[1], factor=carry_speed_factor(c.vmax), arrive=False)
                if t >= (PITCH_AT if side_pitch else TOSS_AT):
                    lat = (t, t + min(0.55, max(0.25, qb.dist(c) / TOSS_SPEED)), qb.x, qb.y)
                    w.mark("pitch", player=qb.p.id, to=c.p.id)
            else:
                c.steer(los - 3.0, aim_y, factor=carry_speed_factor(c.vmax), arrive=False)
                u = min(1.0, (t - lat[0]) / (lat[1] - lat[0]))
                w.loose = (lat[2] + (c.x - lat[2]) * u, lat[3] + (c.y - lat[3]) * u, 1.1 + 2.8 * u * (1.0 - u))
                if u >= 1.0:
                    w.loose, w.holder = None, c
                    w.mark("handoff", player=c.p.id)
        elif not has_ball:
            if style == "draw":
                qb.steer(los - 5.6, ball_y, factor=0.75)
                if t > t_hand - 0.1 and qb.dist(c) < ARM:                         # le QB arrive à sa hauteur : il avance déjà quand il prend le ballon
                    c.steer(los - 2.0, c.y, factor=0.55, arrive=False)
                else:
                    c.steer(mesh[0] - 0.3, mesh[1] - 0.8, factor=0.5)
            else:
                if style == "draw":
                    pass
                elif wr_carry:
                    qb.steer((mesh[0] - 0.8 if ran else qb.x0) if gun else los - 1.5, qb.y0, factor=0.7 if ran else 0.6)          # il s'avance jusqu'à la course du receveur, qui prend le ballon sans changer de direction
                elif pitch:                                                     # option : il court sur l'ailier lu et l'oblige à le prendre avant de pitcher
                    qb.steer(los - 3.0, read_d.y - 1.0 * toward if read_d is not None else ball_y + 4.0 * toward, factor=0.9, arrive=False)
                elif open_y is not None:
                    qb.steer(qb.x0 - 0.3 if gun and abs(open_y - ball_y) > 0.9 else qb.x0 - 0.1 if gun else mesh[0], open_y, factor=0.9)
                elif gun and not sweep:                                         # en retrait, il pivote sur place et tend le ballon
                    qb.steer(qb.x0, qb.y0 + 0.4 * (1 if mesh[1] >= qb.y0 else -1), factor=0.5)
                elif sweep:                                                       # il présente le ballon sur place, le back passe devant lui
                    qb.steer(mesh[0] - 0.6, ball_y, factor=0.6)
                else:
                    qb.steer(mesh[0] - 0.4, mesh[1] + 0.6 * (1 if aim_y >= ball_y else -1), factor=0.7 if inside and style != "counter" else QB_OPEN)
                if jab is not None and t < JAB_T:
                    c.steer(jab[0], jab[1], factor=0.9, arrive=False, acc_mult=1.6)
                    tx = None
                else:
                    tx, ty = mesh
                    met = met or c.dist_to(*mesh) < 0.7 or c.x > mesh[0] + 0.2
                    if met and qb.dist(c) > ARM * 0.8:                          # au point de remise avant le QB : il va vers le ballon, il ne part pas sans lui
                        tx, ty = qb.x + 0.5 * (1 if c.x > qb.x else -1), qb.y + 0.5 * (1 if c.y >= qb.y else -1)
                if tx is not None:
                    c.steer(tx, ty, factor=(0.85 if t < t_hand else 1.0) * carry_speed_factor(c.vmax), arrive=False, acc_mult=1.8 if jab is not None and t < JAB_T + 0.4 else 1.0)
            gap = qb.dist(c)
            if lat is None and t >= t_hand and gap > ARM and (pitch or t >= t_hand + 0.5):          # trop loin pour une remise main à main (option, back pas encore là) : un pitch, le ballon vole
                lat = (t, t + min(0.55, max(0.15, gap / TOSS_SPEED)), qb.x, qb.y)
                w.mark("pitch", player=qb.p.id, to=c.p.id)
            if lat is not None:
                u = min(1.0, (t - lat[0]) / (lat[1] - lat[0]))
                w.loose = (lat[2] + (c.x - lat[2]) * u, lat[3] + (c.y - lat[3]) * u, 1.1 + 1.6 * u * (1.0 - u))
            if lat is not None and t >= lat[1] or lat is None and t >= t_hand and gap <= ARM:
                w.loose = None
                w.holder = c
                if style == "counter" and c.vy * toward < 0.0:                  # il coupe au ballon, il ne continue pas dans le mauvais sens
                    c.vy *= PLANT
                w.mark("handoff", player=c.p.id)
        else:
            if c is not qb:
                if keep_y != give_y and t < 1.6 and not pitch:                    # option donnée : le QB joue quand même sa course
                    qb.steer(min(qb.x + 1.0, los - 2.0), keep_y, factor=0.75, arrive=False)
                else:
                    qb.steer(qb.x - 1.0, qb.y - (1.0 if aim_y >= ball_y else -1.0), factor=0.5)
            if t >= next_lane_t:
                follow = guide is not None and inside and guide.info.get("turned")          # il suit son guard dans le trou que celui-ci a choisi
                if (zone_in or not inside and not gap_front and c.group == "RB" and option is None and not toss and not any(g.info.get("sweep") for g in guides)):
                    if cuts < 1 and c.x < los - R.clip(CUT_BY - 0.03 * (vision - 82.0), 0.4, 2.2):               # une lecture en approchant, une seule coupe, puis il fonce
                        new = _zone_read(w, c, aim_y, vision, los, toward, inside)
                        if abs(new - lane) > 1.0 and abs(new - aim_y) > 1.0:
                            cuts += 1
                        lane = new
                elif gap_front and inside and option is None:                # jeu en gap : le trou est connu (entre le mur des down blocks et le kick-out), il y va et ne corrige que d'un pas
                    lane = _zone_read(w, c, guide.info["pull_to"] if follow else aim_y, vision, los, toward, inside, gap=True)
                else:
                    lead_g = next((g for g in guides if g.info.get("sweep") == "kick"), None) if t > 0.8 else None          # buck sweep : il lit le premier guard ; bloc pris, il coupe à l'intérieur de lui
                    at = aim_y if lead_g is None else lead_g.y - 1.3 * toward if lead_g.pair is not None else lead_g.info["pull_to"] - 0.3 * toward
                    lane = _choose_lane(w, c, guide.info["pull_to"] if follow else at, 0.7 if follow else width, vision, los, cutback=inside or sch is not None and sch.reach and not (wr_carry and give == "jet"))          # un jet va chercher le bord : il est lancé, il ne recoupe pas dans la course des linebackers
                if trapped is not None and c.x < los - 0.4:                            # trap : il passe dans le dos de celui qui trappe, jamais du côté du tackle, qui peut se dégager et l'attraper. Tackle rentré à l'intérieur : le trou est fermé, il en fait le tour
                    shut = trapped.info.get("wise") and toward * (trapped.y0 - trapped.y) > 0.5 and c.x < los - 1.5
                    lane = trapped.y + toward * TRAP_ROUND if shut else ball_y + toward * max(-0.9, min(toward * (aim_y - ball_y), toward * (min(trapped.y * toward, trapped.y0 * toward) * toward - ball_y) - TRAP_INSIDE))
                if inside and read_d is None and c.x < los - 0.6:                     # l'ailier a passé sous le kick-out : le trou est bouché, le ballon rebondit dehors
                    under = next((d for d in w.dfn if d.info.get("edge") == "spill" and toward * (d.y0 - ball_y) > 0 and toward * (d.y0 - d.y) > 0.9), None)
                    if under is not None:
                        lane = under.y0 + toward * SPILL_OUT
                next_lane_t = t + LOOK * R.clip(1.0 + 0.03 * (VISION_AVG - vision), 0.6, 2.0)          # une bonne vision relit la ligne plus souvent
            ride = 0.4 if decoy is not None and faker is None and t < RIDE_QB else 1.0
            if zone_in and c is not qb and c.x < los - 1.3:                       # « lentement vers le trou, vite dedans » : il laisse les prises à deux se faire
                ride *= ZONE_PACE
            if ahead is not None and inside and c.x < los - 0.8 and t < 1.9 and ahead.pair is None and ahead.stun <= 0 and (ahead.x < max(c.x + 0.6, los - 0.6) if ahead is guide else True):      # patience : son guard passe devant
                ride *= _patience(w, c, ahead, los)
            elif not inside and guides and not wr_carry and c.x < los - 0.5 and t < 2.2:           # course large : il reste derrière le guard de tête, sans s'arrêter
                front = max(guides, key=lambda g: toward * g.y)
                if sch is not None and sch.sweep and front.pair is None and front.stun <= 0 and front.x < c.x + SWEEP_AHEAD:          # buck sweep : patient tant que son premier guard n'est pas devant lui
                    ride *= SWEEP_RIDE
                elif front.pair is None and front.stun <= 0 and toward * (front.y - c.y) < 1.5:
                    ride *= WIDE_RIDE
            if c.group == "RB" and c.x < los + 1.0:                                 # il sait où il va et fonce, ou il cherche, piétine et laisse le trou se refermer
                ride *= R.clip(1.0 + DECISIVE * (vision - VISION_AVG), 0.70, 1.06)
            if c is qb and sch is not None and sch.iso == "rb" and t < 0.35:                 # QB draw : il recule comme pour passer
                c.steer(c.x0 - 1.2, c.y0, factor=0.6)
            elif c is qb and open_y is not None and t < (OPEN_GUN if gun else OPEN_UNDER) and not (decoy is not None and decoy.info.get("faked")):          # il regarde le défenseur pendant que le back passe devant lui
                c.steer(c.x0 - 0.1 if gun else los - 3.3, open_y, factor=0.8)
            elif c is qb and option is not None and t < 0.35 and qb.x0 > los - 2.0:           # sous le centre : il s'écarte de la ligne avant de longer
                c.steer(los - 3.4, c.y0 + 1.4 * toward, arrive=False)
            elif crash and (c is not qb if sweep else c is qb and not pitch) and read_d is not None and read_d.pair is None and t < 1.8 and to_aim * (c.y - read_d.y) < 1.5 and c.x < los - 0.8:      # l'ailier a plongé : il passe derrière lui, puis dehors
                c.steer(los - 3.2, read_d.y + 3.5 * to_aim, factor=carry_speed_factor(c.vmax), arrive=False)
            elif c is qb and guide is not None and t < (0.15 if option is not None else QB_WAIT) and not guide.info.get("turned"):     # QB power : il laisse son guard passer devant (un pas de recul sous le centre), puis il le suit
                c.steer(min(c.x0, los - 3.2), c.y0 + 0.6 * toward, factor=0.6)
            elif gap_front and inside and c.x < los - 1.2 and abs(c.y - lane) > max(1.0, BEND * abs(c.vy)):          # jeu en gap : il court d'abord vers son trou, le long de la ligne, et ne remonte qu'en face
                c.steer(los - 1.2, lane, factor=carry_speed_factor(c.vmax) * ride, arrive=False)
            elif not inside and c.x < los - 0.8 and abs(c.y - aim_y) > 1.5:
                c.steer(los - 0.6, lane, factor=carry_speed_factor(c.vmax) * ride, arrive=False)
            else:
                c.steer(los + 1.5, lane, factor=carry_speed_factor(c.vmax) * ride, arrive=False)
        for o in w.off:
            if o is c or o is qb or o.pair is not None:
                continue
            if o is diver and t < DIVE_TIME:
                if not o.info.get("faked") and _passing(o, qb):
                    o.info["faked"] = True
                    w.mark("fake", player=o.p.id)
                o.steer(los - 0.3, ball_y + 1.8 * toward, arrive=False)
                continue
            if o is decoy and (t < DECOY_TIME or pitch):
                if pitch:                                        # il garde sa distance de pitch, à l'extérieur et un peu derrière le QB
                    o.steer(min(c.x - 1.5, los - 2.0), c.y + toward * 4.0, arrive=False)
                    continue
                if not o.info.get("faked") and (t >= 0.5 or t >= 0.2 and _passing(o, c)):
                    o.info["faked"] = True
                    w.mark("fake", player=o.p.id)
                o.steer(los - 0.5, fake_y if faker is not None else give_y if give_y != keep_y else ball_y + 1.2 * decoy_side, factor=0.85, arrive=False)
                continue
            _blocker_move(w, o, c, t, fb, aim_y, los)
        # défense
        w.flow.append(sum(b.y - b.y0 for b in w.off if b.group == "OL" and b.info.get("pull_to") is None and not b.info.get("kick")) / 5.0)
        for b in (c, decoy):
            if b is not None:
                w.trail.setdefault(id(b), []).append((b.x, b.y, b.vx, b.vy))
        for d in w.dfn:
            if d.pair is not None:
                continue
            if style == "draw" and d.job is not None and d.job.kind == "rush" and t < t_hand + _recognize(d):     # la ligne monte vers le QB, et n'y renonce qu'après avoir reconnu la course
                d.steer(qb.x, qb.y, arrive=False)
                continue
            if style == "draw" and d.group in ("LB", "S", "CB") and (d.job is None or d.job.kind != "rush") and t < t_hand - 0.35 + _recognize(d):          # ... et le second rideau recule en couverture tant qu'il croit à la passe
                if d.group == "LB" or d.x < los + 9.0:
                    d.steer(los + 7.5, d.y0 * 0.6 + d.y * 0.4, factor=DRAW_DROP)
                else:
                    d.steer(d.x + 1.5, d.y, factor=0.5, arrive=False)
                continue
            if d is read_d and option is not None and _read_step(w, d, c, qb, decoy if c is qb else c, crash, sweep, sch.read if sch is not None else "", t, t_hand, los, ball_y):
                continue
            if d.info.get("chase") is False and t < t_hand + _recognize(d) and d.dist(c) > 2.0:         # il serre le long de la ligne en surveillant le QB, tant qu'il n'a pas vu qui a le ballon
                d.steer(los + 0.1, d.y0 + 1.6 * toward, factor=0.6)
                continue
            if d.group in ("LB", "S") and d is not read_d and (d.job is None or d.job.kind != "rush") and d.x < los + (13.0 if style == "draw" and d.group == "LB" else 9.0):      # il joue ce qu'il voit : le back, avec un temps de retard, et les linemen qui tirent
                seen = _keys(w, d, c, decoy, t, t_hand, los)
                if t > max(d.react, t_hand + 0.1) and (decoy is None or c is decoy or t > t_hand + _recognize(d)) and _shoots(w, d, c, t, los):
                    _pursue(w, d, c)
                    continue
                _run_defender(w, d, seen, t, los, aim_y, has_ball)
                continue
            if not has_ball and w.holder is qb and c is not qb and d.pair is None and d.group in ("DL", "LB") and d.x < los + 0.5 and d.dist(qb) < min(3.0, d.dist(c)):          # déjà dans le champ arrière : il va au ballon, et c'est le QB qui l'a
                _pursue(w, d, qb)
                continue
            _run_defender(w, d, c, t, los, aim_y, has_ball)
        _update_pairs(w, (los - 2.0, aim_y), c if has_ball else None, aim_y)
        _new_blocks(w, c, "run", ctx, inside)
        w.frame()
        if c.y <= 0.0 or c.y >= G.FIELD_W:
            how = "out_of_bounds"
            break
        if not has_ball and w.holder is qb and c is not qb:       # pas encore de remise : on ne plaque que celui qui a le ballon
            tk = _caught_early(w, qb, los)
            if tk is not None:
                c, runner_p = qb, off.qb
        else:
            tk = _tackles(w, c, ctx, flags)
        if tk is not None:
            if w.holder is not c:
                w.holder = c
            tackler, how = tk, "tackled"
            break
        if has_ball and c.x >= los + 0.3:
            how = "past_los"
            break
    if how == "past_los":
        tackler, how = _carry(w, c, ctx, flags, T2.MAX_T)
    spot = los + play.max_yards if play.max_yards and c.x - los > play.max_yards else c.x
    lost = how != "touchdown" and rng.random() < R.fumble_chance(R.Tuning.FUMBLE_RATE, runner_p) * R.punch(tackler.p if tackler is not None else None)
    lost = lost and how != "out_of_bounds" and round(spot) < 100
    dropped = _lost_ball(w, c, tackler, spot) if lost else None
    lost = dropped is not None and not dropped.kept
    _show_fall(w, c)
    fin = (c.x, c.y)                                         # le reste n'est que de l'image : le porteur se relève et bouge encore pendant un retour
    if dropped is not None and w.rec.on:
        _show_fumble(w, c, tackler, dropped)
    w.mark("end", how=how)
    w.frame()                                                # position finale (après la chute en avant du porteur)
    end_x = min(fin[0], 100.0)
    yards = int(round(end_x - los))
    if how == "touchdown":
        yards = int(100 - los)
    if play.max_yards and yards > play.max_yards:            # sneak : quelques yards au plus
        yards = play.max_yards
    if dropped is not None and dropped.kept:                 # l'attaque garde la balle là où elle l'a reprise
        yards = min(dropped.x - int(los), play.max_yards or 99)
    if yards >= 15:
        flags.append("explosive")
    if yards < 0 and tackler is not None and tackler.group == "DL" and any(p.d is tackler for p in w.duels):
        flags.append("blocker_beaten")
    if how == "out_of_bounds":
        flags.append("out_of_bounds")
    duels = sorted(_summarize_duels(w, "run"), key=lambda x: -x["edge"])
    duels = [duels[0], duels[-1]] if len(duels) >= 2 else (duels * 2 if duels else [{"offense": None, "defense": None, "edge": 0.0}] * 2)
    meta = {"engine": "2d", "edge": round(ctx, 2), "duels": duels, "end": how, "lane": round(lane - ball_y, 1)}
    wise = next((d for d in w.dfn if d.info.get("wise")), None)
    if wise is not None:
        flags.append("trap_read" if sch.on == "dt" else "kick_read")
    if option is not None:
        flags.append("option_keep" if option["keep"] else "option_give")
        if not option["correct"]:
            flags.append("bad_read")
        meta["option"] = option
        flags.append("edge_crash" if crash else "edge_contain")
    res = R.RunResult(yards, runner_p, tackler.p if tackler is not None else None, lost, flags, meta, fumble=dropped, helper=_helper(w, c, tackler))
    res.work = {"blocks": _run_blocks(w)}
    res.motion = w.motion
    res.holds = w.holds
    res.trace = w.rec.export(slow=not w.st)
    res.end_y = fin[1]
    return res


def _zone_read(w: World, c: Body, aim_y: float, vision: float, los: float, s: float, inside: bool, gap: bool = False) -> float:
    """
    Lecture du back sur une zone : d'abord la ligne, de son point visé vers l'intérieur. Un couloir est ouvert s'il n'y a ni défenseur ni bloc dedans ; un joueur libre
    sur la ligne compte plus que les linebackers, qu'il laisse à ses bloqueurs. Rien d'ouvert devant : il recoupe. Inside : bang, cutback ou bounce ; outside : bounce,
    bang ou bend. Une bonne vision voit mieux où le défenseur sera quand il arrivera.
    """
    best, best_v = aim_y, -1e9
    ahead = max(0.0, min(0.7, (los - c.x) / max(3.0, c.vmax * 0.8))) * max(0.0, min(1.0, (vision - 45.0) / 45.0))
    ks = range(-1, 2) if gap else range(*LANES_IN) if inside else range(*LANES_OUT)
    for k in ks:
        y = aim_y + s * k * LANE_STEP
        if not 2.0 < y < G.FIELD_W - 2.0:
            continue
        closed = 0.0
        for d in w.dfn:
            if d.state == "down":
                continue
            dx, dy = d.x + d.vx * ahead - (los + 0.3), d.y + d.vy * ahead - y
            if d.x < los + 2.6:
                room = LANE_FREE if d.pair is None else LANE_HELD
                closed += (1.6 if d.pair is None else 1.0) * max(0.0, 1.0 - abs(dy) / room) * max(0.0, 1.0 - max(0.0, abs(dx) - 1.0) / 3.0)
            elif d.pair is None:
                closed += LANE_LB * max(0.0, 1.0 - math.hypot(max(0.0, d.x - los - 2.0), dy) / 3.5)
        for o in w.off:
            if o is not c and o.pair is not None and o.group in ("OL", "TE") and o.pair.b is o and o.x < los + 2.0:
                closed += 0.5 * max(0.0, 1.0 - abs(o.y - y) / 0.9)
        v = -closed - LANE_FAR * abs(y - aim_y) - (0.0 if gap else LANE_MOVE) * abs(y - c.y) + w.rng.gauss(0.0, 0.05 + SEE_HOLE * max(0.0, 100.0 - vision))
        if v > best_v:
            best, best_v = y, v
    return best


COUNTER_MESH = (-0.3, 0.4)          # counter : côté de l'échange (yards vers le jeu), en shotgun et sous le centre : il a déjà planté, il prend le ballon tourné vers le trou
PLANT = 0.2               # counter : part de son élan de côté qu'il garde après avoir planté
SPILL_OUT = 1.0           # le back contourne le tas à cette distance de la place de départ de l'ailier
SEE_HOLE = 0.035          # flou de sa lecture par point de vision sous 100
DECISIVE, VISION_AVG = 0.016, 88.0          # allure vers le trou par point de vision autour d'un titulaire moyen
LOOK = 0.15               # temps entre deux regards du back sur la ligne et les linebackers
LANES_IN, LANES_OUT = (-4, 3), (-6, 2)      # couloirs que le back compare sur une zone, du plus loin derrière au plus loin devant
LANE_STEP = 1.1           # écart entre deux couloirs que le back compare
LANE_FREE, LANE_HELD = 2.2, 1.5          # place que ferme un joueur de ligne libre, ou tenu par son bloqueur
LANE_FAR, LANE_MOVE = 0.05, 0.07          # ce que coûte chaque yard d'écart au point visé, et à l'endroit où il est
LANE_LB = 1.6             # poids d'un linebacker libre dans la lecture : la ligne d'abord
CUT_BY = 1.2              # passé cette distance de la ligne, il ne change plus d'avis


def _choose_lane(w: World, c: Body, aim_y: float, width: float, vision: float, los: float, cutback: bool = True) -> float:
    """Vision du porteur : il compare quelques couloirs autour du point visé (défenseurs libres proches = danger) et prend le meilleur."""
    best, best_s = aim_y, -1e9
    outward = 1.0 if aim_y >= w.ball_y else -1.0
    for k in (-2, -1, 0, 1, 2):
        if not cutback and k == -2:                          # course au bord sans lecture : il ne recoupe pas à l'intérieur
            continue
        if width > 2.0 and k == 2:                           # outside : un seul rebond vers l'extérieur, sinon le retour intérieur
            continue
        ly = aim_y + k * width * outward
        if ly < 2.0 or ly > G.FIELD_W - 2.0:
            continue
        px, py = los + 1.0, ly
        danger = 0.0
        for d in w.dfn:
            dist = math.hypot(d.x - px, d.y - py)
            if d.pair is None:
                danger += max(0.0, 4.5 - dist) ** 2
            else:
                danger += 0.5 * max(0.0, 1.8 - dist) ** 2
        s = -danger - 0.35 * abs(ly - aim_y) - 0.25 * abs(ly - c.y) + w.rng.gauss(0.0, 0.5 + 0.17 * max(0.0, 100.0 - vision))
        if s > best_s:
            best, best_s = ly, s
    return best


def _patience(w: World, c: Body, guard: Body, los: float) -> float:
    """Le porteur règle sa course sur le guard qui ouvre : il ralentit juste assez pour arriver au trou derrière lui, jamais plus (s'arrêter laisse le temps aux linebackers)."""
    hole = guard.info.get("pull_to")
    man = guard.info.get("target")
    if hole is None and guard.group != "OL" and man is not None:              # kick-out venu de motion : le temps d'arriver sur son homme
        return max(LET_HIM_BY, min(1.0, (los - c.x) / max(3.0, 0.9 * c.vmax) / max(0.05, (guard.dist(man) - 0.8) / max(3.0, 0.8 * guard.vmax))))
    gone = math.hypot(los + 0.5 - guard.x, (hole if hole is not None else guard.y) - guard.y) / max(3.0, 0.75 * guard.vmax)
    mine = (los - c.x) / max(3.0, 0.9 * c.vmax)
    return max(PATIENCE, min(1.0, mine / max(0.05, gone)))


OPEN_STEP = 1.05          # yards : le pas de côté du QB sur une option quand le back part derrière lui
OPEN_GUN, OPEN_UNDER = 0.25, 0.25          # secondes qu'il passe à lire avant de garder le ballon, en pistol et sous le centre
ARM = 1.1                 # distance à laquelle le QB met le ballon dans le ventre du back
QB_OPEN, MESH_OPEN, MESH_WIDE = 0.95, 2.4, 4.0
MESH_COUNTER = 4.0
MESH_DEEP, MESH_QUICK, MESH_SIDE = 3.8, 3.2, 0.9          # sous le centre, profondeur de l'échange, et sur un dive ; écart de côté au plus (en retrait ; un peu moins du double sous le centre)
SCREEN = 0.5              # cosinus de l'angle sous lequel un bloqueur fait écran entre son homme et le porteur
UPFIELD = 0.6             # course large : part des ailiers indisciplinés (crash_chance) qui montent au lieu de fixer le bord
EDGE_OUT = 0.8            # largeur qu'il garde à l'extérieur du back
BACK_EDGE = 3.0            # à partir de cette largeur (yards), un défenseur de la ligne à l'opposé du jeu a la contain
CLIMB_LOOK = 0.7           # instant (s) à partir duquel il regarde où va vraiment son linebacker
CLIMB_LEAD = 1.0           # allure (part de sa vitesse) sur laquelle un lineman qui monte calcule sa rencontre avec le linebacker...
CLIMB_MAX, CLIMB_STEP = 0.8, 1.2      # ... au plus si loin devant (s), et pas de côté qu'il prend d'avance vers le trou (yards)
DRAW_DROP = 0.65           # draw : allure du recul des linebackers, qui lisent la passe
QB_WAIT = 0.4              # QB power : temps qu'il laisse à son guard avant de partir
WIDE_RIDE = 0.75           # course large : allure du porteur tant qu'il est à la hauteur du guard qui le mène
RIDE_QB = 0.3              # ... et temps que le QB passe à suivre le back avant de partir avec le ballon
DIVE_TIME = 1.0           # triple option : durée du plongeon du fullback avant qu'il ne bloque un linebacker
DECOY_TIME = 0.95         # option gardée par le QB : temps pendant lequel le back court dans la ligne sans le ballon


def _sweeps(play: RunPlay) -> bool:
    """Le back court large devant le QB (power read, counter read) : la lecture s'inverse."""
    return play.id.startswith(R.SWEEP_READS) or bool(play.opt) and RSC.OPTIONS[play.opt].sweep


def _option_man(play: RunPlay, dfn, slots, ball_y: float, los: float):
    """Le joueur que le QB va lire sur cet alignement (le même que _scheme_front laisse libre) ; None : pas de repère, le poste lu par défaut."""
    sch = RSC.optioned(RSC.Scheme(), play) if play.opt else None if play.aim is not None else RSC.scheme(play.id)
    if sch is None or not sch.read:
        return None
    men = [d for d in slots if d.group in ("DL", "LB") or d.group == "S" and d.x < los + 8.5]
    man = _front_men(men, 1.0 if (play.aim if play.opt else G.run_aim(play.id, ball_y)[0] - ball_y) >= 0.0 else -1.0, ball_y, los).get(sch.read)
    return man.player if man is not None else None


def _front_men(box, s: float, ball_y: float, los: float):
    """Repères du front : dernier homme de la ligne de chaque côté et tackle intérieur du côté du jeu."""
    side = lambda b: s * (b.y - ball_y)                                    # > 0 : côté du jeu
    front = [d for d in box if d.x < los + 2.2]
    return {"emol": max((d for d in front if 2.5 < side(d) < 9.0), key=side, default=None),
            "back_emol": min((d for d in front if -9.0 < side(d) < -2.5), key=side, default=None),
            "force": max((d for d in box if d.x >= los + 2.2 and side(d) > 1.0), key=side, default=None),
            "dt": min((d for d in front if -0.6 <= side(d) <= 2.5), key=lambda d: abs(side(d) - 1.2), default=None)}


def _cover_front(line, front, s: float, ball_y: float, gap: bool = False) -> List[Tuple[Body, Body]]:
    """
    Qui bloque la ligne adverse : chaque défenseur du front a un bloqueur avant qu'un lineman double ou monte. L'ordre de gauche à droite est gardé (deux linemen ne se
    croisent pas) ; à couverture égale, le moins de chemin. Schéma « gap » : un lineman du côté du jeu descend vers l'intérieur, sortir de sa place lui coûte plus cher.
    """
    side = lambda b: s * (b.y - ball_y)                                    # noqa: E731
    line, front = sorted(line, key=side), sorted(front, key=side)

    def cost(o, d):
        dy = side(d) - side(o)
        far = 4.5 if gap and side(o) < 0.5 or o is line[-1] else 3.4       # la ligne ferme derrière le guard parti ; le plus large va chercher un ailier très écarté
        if abs(dy) > far:
            return None
        return abs(dy) * (1.8 if gap and side(o) > 0.5 and dy > 0.7 else 1.0) - (0.25 if not gap and dy > 0 else 0.0)
    alone = lambda d: 12.0 if side(d) > -3.5 else max(5.0, 14.0 + 1.3 * side(d))         # noqa: E731   (côté opposé, le plus large coûte le moins cher : il a la contain et le chemin le plus long)
    best = {(0, 0): (0.0, ())}
    for i in range(len(line) + 1):
        for j in range(len(front) + 1):
            if (i, j) not in best:
                continue
            v, picks = best[i, j]
            steps = []
            if i < len(line):
                steps.append(((i + 1, j), v, picks))
            if j < len(front):
                steps.append(((i, j + 1), v + alone(front[j]), picks))
            if i < len(line) and j < len(front) and cost(line[i], front[j]) is not None:
                steps.append(((i + 1, j + 1), v + cost(line[i], front[j]), picks + ((line[i], front[j]),)))
            for key, val, got in steps:
                if key not in best or val < best[key][0]:
                    best[key] = (val, got)
    return list(best[len(line), len(front)][1])


def _zone_combos(line, taken, s: float, ball_y: float, los: float, reach: bool = False):
    """
    Zone : un lineman qui n'a personne en face fait une prise à deux avec son voisin couvert, d'abord celui du côté du jeu, puis celui de l'autre côté ; il ne monte pas
    tout de suite. Qui montera, et quand, dépend du linebacker (_combo).
    """
    side = lambda b: s * (b.y0 - ball_y)                                   # noqa: E731
    free = sorted((o for o in line if o.info.get("target") is None and o.group == "OL"), key=side)
    doubled = set()
    for o in free:
        near = [m for m in line if m is not o and m.info.get("target") is not None and m.info["target"].group == "DL" and not m.info.get("climb")
                and id(m.info["target"]) not in doubled and abs(m.y0 - o.y0) < 2.6 and abs(m.info["target"].y0 - o.y0) < COMBO_REACH]
        if not near:
            continue
        mate = min(near, key=lambda m: abs(m.info["target"].y0 - o.y0) - (BR.PLAYSIDE if side(m) > side(o) else 0.0))          # l'homme le plus près de lui ; à distance presque égale, celui du côté du jeu
        man = mate.info["target"]
        doubled.add(id(man))
        o.info.update(target=man, climb=False, combo=True, zone=True)
        mate.info.update(combo=True, zone=True)


def _apply_rules(w: World, plan, box, hole_y: float, s: float, ball_y: float, los: float) -> set:
    """Pose sur le terrain ce que block_rules a décidé contre ce front, avec les mêmes gestes que les courses du livre. Rend les défenseurs pris."""
    got = set()
    at = {b.label: b for b in w.off}
    edge = max((b for b in w.off if b.group in ("OL", "TE") and b.x0 > los - 1.6 and s * (b.y0 - ball_y) > 0 and RSC.attached(b, w.off)), key=lambda b: s * b.y0, default=None)
    first = True
    for lab, r in plan.items():
        o, man, how = at[lab], r.man, r.how
        if how in ("sweep_kick", "sweep_wall") and edge is not None and abs(hole_y - ball_y) > 5.0:          # il sort de la ligne et mène dehors : il lit le bloc du bord (_sweep_guard)
            hole = edge.y0 + s * (SWEEP_KICK if how == "sweep_kick" else -SWEEP_WALL)
            o.info.update(sweep="kick" if how == "sweep_kick" else "wall", lead=True, climb=False, pull_to=hole, hole=hole)
            continue
        if how in ("lead", "sweep_kick", "sweep_wall"):
            hole = hole_y - s * (WRAP_IN if first else -0.6)
            first = False
            o.info.update(lead=True, climb=False, pull_to=hole, hole=hole)
            continue
        if man is None:                                              # personne à sa portée : il part vers le second rideau et prend ce qui vient
            o.info["climb"] = True
            continue
        o.info["target"], o.info["climb"] = man, how == "climb"
        got.add(id(man))
        if how == "kick":
            _sent_to_kick(w, o, man, "back_emol" if s * (man.y - ball_y) < -2.5 else "force" if man.x > los + 2.2 else "dt" if man.group == "DL" and s * (man.y - ball_y) < 2.6 else "emol")
        elif how == "combo":
            o.info["combo"] = o.info["zone"] = True
        elif how == "reach":
            o.info["reach"] = s
        elif how == "out":
            o.info["fan"] = True
        elif how == "hinge":
            o.info.update(hinge=True, inward=1.0 if o.y0 < ball_y else -1.0)
    pulls = any(r.how in ("lead", "sweep_kick", "sweep_wall", "kick") for r in plan.values())
    for lab, r in plan.items():                                      # son voisin est parti : il coupe la route de son homme
        if pulls and r.how == "down" and r.man is not None and abs(r.man.y - at[lab].y) > 0.7:
            at[lab].info["back"] = True
    return got


def _sent_to_kick(w: World, kicker: Body, man: Body, on: str):
    """Un bloqueur va sortir cet homme. Laissé libre exprès, un joueur qui a du métier s'en méfie : il ne pénètre pas, puis il ferme (squeeze) ou passe dessous (spill)."""
    kicker.info["kick"] = -1.0 if on == "back_emol" else 1.0
    man.info["kept"] = kicker
    man.info["trapped"] = on == "dt"
    man.info["upfield"] = on == "emol"
    if on in ("dt", "emol") and w.rng.random() < (smells_trap if on == "dt" else sees_down)(man.attr("awareness")):
        man.info["wise"] = True
        man.info["edge"] = w.edge if on == "emol" else "squeeze"


def _scheme_front(w: World, sch: RSC.Scheme, o_line, box, c: Body, aim_y: float, s: float, ball_y: float, los: float):
    """
    Assignations d'une course du livre (run_schemes.SCHEMES) : le défenseur lu reste libre, le kick-out va chercher son homme, les linemen qui tirent quittent la ligne.
    Schéma « gap » : côté du jeu chacun bloque vers l'intérieur (down block) avec une prise à deux sur le tackle intérieur, le centre reprend la place du guard parti et
    le tackle opposé ferme. Schéma « zone » : le reste est réparti par run_2d comme les autres courses. Rend (défenseurs pris, bloqueurs servis, défenseur lu).
    """
    side = lambda b: s * (b.y - ball_y)
    who = RSC.cast(sch, [b for b in w.off if b is not c], s, ball_y, los)
    marks = _front_men(box, s, ball_y, los)
    front = [d for d in box if d.x < los + 2.2]
    second = [d for d in box if d.x >= los + 2.2]
    taken, used = set(), set()
    read_d = marks.get(sch.read) if sch.read else None
    if read_d is not None:
        taken.add(id(read_d))
        read_d.info["kept"] = read_d

    def give(o, d, climb=False):
        o.info["target"], o.info["climb"] = d, climb
        taken.add(id(d))
        used.add(id(o))

    def free(pool, where=lambda d: True):
        return [d for d in pool if id(d) not in taken and where(d)]

    kicker = who.get(sch.kick) if sch.kick else None
    if kicker is not None and (kicker.info.get("kick") or kicker.info.get("lead")):          # déjà servi par sa règle de bloc
        used.add(id(kicker))
        kicker = None
    end = marks["emol"]
    if kicker is not None and kicker.group == "TE" and sch.on == "emol" and end is not None and side(kicker) > side(end) + 0.3 and who["pt"] is not None and abs(side(end) - side(who["pt"])) < 2.0:
        force = free(second, lambda d: side(d) > s * (aim_y - ball_y) - 0.5 and abs(d.y - kicker.y) <= 5.0)          # le TE est déjà dehors, l'ailier en face du tackle : le tackle le sort, le TE monte sur l'homme qui ferme le trou
        if force:
            give(who["pt"], end)
            give(kicker, min(force, key=lambda d: d.dist_to(los + 4.0, aim_y)), True)
            kicker = None
    if kicker is not None:
        if sch.on == "corner":
            cbs = [d for d in w.dfn if d.group in ("CB", "S") and side(d) > 4.0]
            man = min(cbs, key=lambda d: d.dist_to(los + 2.0, aim_y), default=None)
        else:
            man = marks[sch.on]
            if sch.on == "dt" and man is not None and abs(side(man)) < 0.6:         # nose sur le centre : on ne le piège pas, le centre l'a déjà ; le guard entre dans le trou
                man = None
        if man is not None and id(man) not in taken:
            give(kicker, man)
            if not (kicker.group == "TE" and sch.on == "emol" and side(kicker) > side(man) - 0.3):          # TE déjà à l'extérieur de l'ailier : il le bloque de sa place, il n'en fait pas le tour
                kicker.info["kick"] = -1.0 if sch.on == "back_emol" else 1.0
            man.info["kept"] = kicker
            man.info["trapped"] = sch.on == "dt"
            man.info["upfield"] = sch.on == "emol"
            if sch.on in ("dt", "emol") and w.rng.random() < (smells_trap if sch.on == "dt" else sees_down)(man.attr("awareness")):          # laissé libre exprès : un joueur qui a du métier s'en méfie, ne pénètre pas et attend le bloqueur
                man.info["wise"] = True
                man.info["edge"] = w.edge if sch.on == "emol" else "squeeze"          # le bloqueur devant lui descend : il le suit vers l'intérieur, puis il ferme (squeeze) ou passe dessous (spill), selon la philosophie
        elif kicker.group != "OL":
            kicker.info["lead"] = True
            used.add(id(kicker))
        else:                                                              # personne à sortir : il entre dans le trou
            kicker.info.update(lead=True, pull_to=aim_y, hole=aim_y)
            used.add(id(kicker))
    for k, role in enumerate(sch.wraps):
        o = who.get(role)
        if o is None or id(o) in used:
            continue
        spread = 0.9 * s * (1 if k == 0 else -1) if len(sch.wraps) > 1 and abs(aim_y - ball_y) > 6.0 else 0.0      # deux guards qui tirent : l'un dehors, l'autre dedans
        o.info["lead"] = True
        if o.group == "OL":
            hole = aim_y + spread - s * ((2.0 if k == 0 else WALL_IN) if abs(aim_y - ball_y) > 6.0 else WRAP_IN)
            if sch.sweep:                                                  # buck sweep : le premier guard sort et chasse la force dehors, le second tourne juste à l'intérieur du TE et ferme la porte aux linebackers ; le back passe entre les deux
                edge = who["te"] or who["pt"]
                hole = edge.y0 + s * (SWEEP_KICK if k == 0 else -SWEEP_WALL)
                o.info["sweep"] = "kick" if k == 0 else "wall"
            o.info.update(climb=False, pull_to=hole, hole=hole)
        used.add(id(o))
    if sch.seal and who.get(sch.seal) is not None and id(who[sch.seal]) not in used:
        man = marks["back_emol"]
        if man is not None and id(man) not in taken:
            give(who[sch.seal], man)
            who[sch.seal].info["kick"] = -1.0
    if sch.iso and who.get(sch.iso) is not None and id(who[sch.iso]) not in used:          # iso : le bloqueur de tête a son linebacker, la ligne le lui laisse
        lbs = free(second, lambda d: d.group == "LB")
        if lbs:
            give(who[sch.iso], min(lbs, key=lambda d: d.dist_to(los + 4.0, aim_y)))
            who[sch.iso].info["target"].info["kept"] = who[sch.iso]
    if sch.iso and (sch.iso.lower() != "rb" or sch.front == "gap"):                  # iso / lead : homme sur homme devant (tackle sur l'ailier, guard sur le tackle), le TE et le centre sont libérés vers le second rideau
        ours = {id(o) for o in o_line}
        over = who["c"] is not None and any(d.group == "DL" and abs(d.y - who["c"].y) < 0.6 for d in front)          # nose sur le centre : il est pour lui, les guards montent
        for role in ("pt", "bt") + (("c", "pg", "bg") if over else ("pg", "bg", "c")) + ("te",):
            o = who[role]
            if o is None or id(o) in used or id(o) not in ours:
                continue
            near = free(front, lambda d: abs(d.y - o.y) <= (3.4 if role == "te" else 2.4 if d.group == "DL" else 1.6))
            if near:                                                       # à distance égale, le tackle prend celui qui est dehors : l'autre est pour le guard
                give(o, min(near, key=lambda d: abs(d.y - o.y) - (0.8 if role == "pt" and side(d) > side(o) else 0.0)))
            elif role == "te":
                out = free(second, lambda d: side(d) > s * (aim_y - ball_y) - 1.0 and abs(d.y - o.y) <= 5.0)
                if out:
                    give(o, max(out, key=side), True)
            elif role in ("pg", "bg", "c"):
                lbs = free(second, lambda d: d.group == "LB" and abs(d.y - o.y) <= 5.0)
                mate = who["pg"]
                if role == "c" and mate is not None and mate.info.get("target") in front:      # il aide d'abord le guard du côté du jeu sur son tackle, puis l'un des deux monte
                    give(o, mate.info["target"])
                    o.info["combo"] = mate.info["combo"] = True
                elif lbs:
                    give(o, min(lbs, key=lambda d: d.dist_to(los + 4.0, aim_y)), True)
    if sch.quick and who["fb"] is not None and marks["back_emol"] is not None:
        give(who["fb"], marks["back_emol"])
    if sch.reach:
        for o in o_line:
            o.info["reach"] = s
    if sch.passet:
        for o in o_line:
            o.info["passet"] = True
    if sch.crack:                                                          # le receveur le plus proche de la ligne, côté du jeu, vient sur le premier homme du second rideau
        wrs = [b for b in w.off if b.group == "WR" and b is not c and side(b) > 0]
        near = min(wrs, key=side, default=None)
        edge, tackle = marks["emol"], who["pt"]
        if near is not None and who["te"] is None and edge is not None and id(edge) not in taken and side(near) < 10.5:          # pas de TE de ce côté : le slot craque l'ailier, le tackle est libéré et mène dehors
            give(near, edge)
            near.info["crack"] = True
            if tackle is not None and id(tackle) not in used:
                hole = aim_y - 3.0 * s
                tackle.info.update(lead=True, climb=False, pull_to=hole, hole=hole)
                used.add(id(tackle))
            wrs = []
        men = [d for d in w.dfn if d.group in ("LB", "S") and side(d) > -1.0 and d.x < los + 9.0 and id(d) not in taken]
        if wrs and men:
            wr = min(wrs, key=side)
            give(wr, max(men, key=side))
            wr.info["crack"] = True
    if sch.front != "gap":
        return taken, used, read_d
    line = [o for o in o_line if id(o) not in used]
    play = sorted((o for o in line if side(o) > 0.5), key=side)            # côté du jeu, de l'intérieur vers l'extérieur
    if sch.duo:                                                            # duo : le guard prend le tackle, le centre l'aide ; le TE prend l'ailier, le tackle l'aide
        mates = {b.label: b for b in line}
        for first, helper, man in ((who["pg"], who["c"], marks["dt"]), (who["te"], who["pt"], marks["emol"])):
            if first is not None and helper is not None and man is not None and mates.get(first.label) is first and id(man) not in taken:
                give(first, man)
                give(helper, man)
                first.info["combo"] = helper.info["combo"] = True
    for o, d in _cover_front([o for o in line if id(o) not in used], free(front), s, ball_y, gap=True):       # personne n'est oublié : un homme chacun, puis les prises à deux
        give(o, d)
        if (sch.closes or o.group == "OL") and o is not who["c"] and side(o) < -2.5 and side(d) < -2.5 and any(b.info.get("pull_to") is not None or b.info.get("kick") for b in o_line if b.group == "OL" and side(o) < side(b) < 0.0):          # hinge : son voisin intérieur est parti, il ferme d'abord ce trou, puis pivote
            o.info["hinge"] = True
        elif side(d) < side(o) - 0.7 and (side(o) < 0.5 or any(b.info.get("pull_to") is not None and b.group == "OL" and max(0.0, side(d) - 1.0) < side(b) < side(o) for b in w.off)):          # back block : le centre (ou le tackle) prend la place de celui qui a tiré ; côté du jeu, le tackle descend couper la route de son homme
            o.info["back"] = True
    emol = marks["emol"]
    left_free = next((b.info["target"] for b in w.off if b.info.get("kick") and b.info.get("target") is not None and b.info["target"].group == "DL" and abs(b.info["target"].y - ball_y) < 2.6), None)
    for o in play:
        if id(o) in used:
            continue
        if left_free is not None and abs(left_free.y - o.y) < 1.4 and side(left_free) <= side(o) + 0.5:          # trap : le tackle laissé libre est sur lui. Il ne le touche pas et ne lui passe pas devant pour aller aider le centre : il l'évite (par l'extérieur s'il est à l'intérieur de lui, par l'intérieur sinon) et monte
            lbs = free(second, lambda d: d.group == "LB" and abs(d.y - o.y) <= 5.0)
            if lbs:
                give(o, min(lbs, key=lambda d: d.dist_to(los + 4.0, aim_y)), True)
                o.info["around"] = left_free
                continue
        double = [d for d in front if id(d) in taken and d is not emol and d is not read_d and (kicker is None or d is not kicker.info.get("target")) and -3.4 <= s * (d.y - o.y) <= 0.7]
        if double:                                                         # prise à deux, puis montée au second rideau
            man = min(double, key=lambda d: abs(d.y - o.y))
            for b in o_line:                                               # son voisin l'attend : le premier au contact ne chasse pas l'autre
                if b.info.get("target") is man:
                    b.info["combo"] = True
            give(o, man)
            o.info["combo"] = True
        elif second:
            lbs = free(second, lambda d: s * (d.y - o.y) <= 1.0) or free(second)
            if lbs:
                give(o, min(lbs, key=o.dist), True)
    for o in line:                                                         # les autres (TE opposé...) : l'homme libre le plus proche
        if id(o) in used:
            continue
        near = free(second, lambda d: d.group == "LB" and abs(d.y - o.y) <= 5.0)
        if near:
            give(o, min(near, key=lambda d: abs(d.y - o.y)), True)
    return taken, used, read_d


def sees_down(awareness: float) -> float:
    """Chance qu'un ailier lise le down block (« block down, step down ») au lieu de monter dans le champ arrière : 1 sur 4 à 60 d'awareness, 1 sur 2 à 80, 7 sur 10 à 100."""
    return max(0.1, min(0.8, 0.5 + 0.0115 * (awareness - 80.0)))


def smells_trap(awareness: float) -> float:
    """Chance qu'un tackle intérieur laissé libre reconnaisse le trap ou le wham : 1 sur 10 à 60 d'awareness, 3 sur 10 à 80, 1 sur 2 à 100."""
    return max(0.05, min(0.6, 0.01 * (awareness - 50.0)))


WALL_IN = 3.6             # buck, pin and pull : le second lineman qui tire monte plus à l'intérieur que le premier et ferme la porte au linebacker qui arrive
HOLE_REACH = 1.6          # le guard qui tire peut entrer jusqu'à cette distance du trou prévu
HOLE_DRIFT = 0.4          # ce que coûte chaque yard d'écart au trou prévu
CLOGGED = 0.8             # un joueur au bloc à moins de cette distance de sa ligne : le guard bute dedans...
PULL_SLOW = 0.6            # il n'a pas lu le trou : il cherche où entrer et le traverse au ralenti
CLOG_SPEED = 0.35         # ... et n'avance plus qu'à cette part de sa vitesse
HOLE_CLEAR = 1.5          # espace de chaque côté au-delà duquel un trou est grand ouvert


def pull_read(awareness: float) -> float:
    """Probabilité qu'un guard qui tire lise le trou ouvert : 1 sur 5 à 50 d'awareness, 3 sur 4 à 77 (guard moyen de la ligue), toujours à partir de 90."""
    return max(0.1, min(1.0, (awareness - 40.0) / 50.0))


def _open_hole(w: World, o: Body, c: Body, want: float, los: float) -> float:
    """
    Trou où entrer : autour du trou prévu, l'endroit de la ligne qui a le plus d'espace libre (défenseurs et coéquipiers au bloc comptent autant). À espace égal, le trou
    prévu gagne. Le guard relit pendant sa course, donc il s'adapte si le kick-out ou le down block déplace le trou.
    """
    ends = lambda b: b.info["target"].y if b.team == "O" and b.pair is None and b.info.get("target") is not None and b.x < los + 1.0 else b.y      # noqa: E731   (un coéquipier qui descend sur son homme : le guard sait où il finira)
    wall = [ends(b) for b in w.bodies if b is not o and b is not c and b.state != "down" and los - 1.3 < b.x < los + 2.2 and b.group != "QB" and not (b.info.get("hole") is not None and b.pair is None)]
    best, best_v = want, -1e9
    for k in range(-4, 5):
        y = want + k * HOLE_REACH / 4.0
        v = min([HOLE_CLEAR] + [abs(y - b) for b in wall]) - HOLE_DRIFT * abs(y - want)
        if v > best_v:
            best, best_v = y, v
    return best


PITCH_AT = 0.3          # shotgun, course large du côté du back : le QB pitche dès qu'il a le ballon en main
TOSS_AT, TOSS_SPEED = 0.5, 12.0         # toss : instant du lâcher (s) et vitesse du ballon (yards/s)
COUNTER_STEP = 2.2       # counter : largeur du pas de côté du back (yards) à l'opposé du jeu...
JAB_T = 0.5              # ... et moment où il plante pour repartir
PASS_SET = 0.6           # draw : temps pendant lequel la ligne montre la passe
PULL_ACC = 2.4           # un guard qui tire part lancé : il a pris son appui avant le snap, et il vire sur un pas
LET_HIM_BY = 0.5         # ... et celle qu'il garde quand le kick-out vient d'une motion : le bloqueur doit lui passer devant
PATIENCE = 0.8           # part de sa vitesse que le porteur garde au moins en attendant le guard qui ouvre
READ_TIME = 1.0           # option : temps pendant lequel le défenseur lu joue l'homme qu'il a choisi
COMBO_TIME = 0.8          # prise à deux : durée avant qu'un des deux bloqueurs monte sur un linebacker...
HINGE_TIME = 1.1          # hinge : durée pendant laquelle le bloqueur opposé reste en opposition, entre son homme et le ballon
WIDE_STEP = 0.25         # course large : durée du premier pas de côté de la ligne
WIDE_DOUBLE = 0.5         # ... et son poids : ils courent de côté, ils ne poussent pas ensemble
WIDE_TIME = 0.8           # course large : durée de la même prise à deux
ZONE_TIME = 0.65           # zone : durée de la prise à deux avant que l'un des deux monte
COMBO_REACH = 2.8         # un lineman libre va aider sur un homme aligné à moins de cette largeur
COMBO_NEAR = 2.4          # ... ou plus tôt, si le linebacker arrive à cette distance
COMBO_LOSING = -4.0       # avantage de la prise à deux sous lequel le défenseur gagne : ils restent à deux...
COMBO_DEEP = 0.8          # ... comme s'il a déjà pénétré d'autant derrière la ligne


TURN_IN = 1.6            # il plante son pied assez tôt pour entrer dans le trou, pas à côté (1,0 = freinage pur)


PAST_HIM = 1.8           # un ailier monté plus profond que ça s'est sorti tout seul du jeu : le lineman qui tire le laisse et mène le porteur


def _meets(w: World, o: Body, c: Body, hole: float, los: float, out: float = 0.0) -> Optional[Body]:
    """Le premier défenseur libre du second rideau qui se présente devant le trou du guard, s'il est déjà près de lui. `out` : course large, vers ce côté (n'importe quel poste, sur sa route)."""
    mates = {id(b.info.get("target")) for b in w.off if b is not o and b.pair is None and (b.info.get("pull_to") is not None or b.info.get("lead"))}
    if out:
        men = [d for d in w.dfn if d.pair is None and d.x > los - PAST_HIM and d.state != "down" and id(d) not in mates and d.info.get("kept") is None and los - 4.0 < d.x < los + 4.0
               and -0.5 < out * (d.y - o.y) and -4.5 < out * (d.y - hole) < 5.0 and d.dist(o) < MEET_R]
        return min(men, key=lambda d: d.dist(o) + 0.5 * d.dist(c), default=None)
    men = [d for d in w.dfn if d.pair is None and d.state != "down" and d.group in ("LB", "S") and id(d) not in mates and los - 1.5 < d.x < los + 4.5
           and -MEET_IN < (1.0 if hole >= w.ball_y else -1.0) * (d.y - hole) < 2.8 and d.x > o.x and d.dist(o) < MEET_R]          # il a les yeux vers l'intérieur : c'est de là que le linebacker arrive
    return min(men, key=lambda d: d.dist(o) + 0.5 * d.dist(c), default=None)


SWEEP_RIDE, SWEEP_AHEAD = 0.88, 1.5          # allure du back tant que le premier guard n'est pas passé devant lui, et de combien (yards)
UNDER_CONTROL = 0.75       # allure du guard à l'approche de son homme, en terrain ouvert
SWEEP_BEND = 3.0          # à cette distance du trou, le guard quitte sa course le long de la ligne et plonge dedans (yards)
SWEEP_KICK, SWEEP_WALL = 1.0, 1.4          # buck sweep : le premier guard tourne à cette distance hors du TE, le second à celle-ci à l'intérieur (yards)


def _sweep_edge(w: World, s: float) -> Tuple[float, bool]:
    """Le bloc du bord, celui que les guards lisent : où il se trouve, et si l'ailier est enfermé (True : on passe dehors) ou se bat dehors (False : on tourne dedans)."""
    p = max((p for p in w.pairs if p.d.group in ("DL", "LB") and p.d.x0 < w.los + 2.6 and s * (p.d.y0 - w.ball_y) > 2.5 and p.b.group in ("OL", "TE")), key=lambda p: s * p.d.y0, default=None)
    if p is None:
        return 0.0, True
    return p.b.y, s * (p.d.y - p.b.y) < 0.25


def _sweep_guard(w: World, o: Body, c: Body, t: float, los: float, s: float):
    """
    Un guard du buck sweep. Il serre les down blocks et lit le bloc du bord. « kick » : ailier enfermé, il passe dehors et chasse le premier homme vers la touche ; ailier
    qui se bat dehors, il tourne juste à l'intérieur. « wall » : il suit le premier guard dans l'allée et prend le premier linebacker qui arrive de l'intérieur.
    """
    kick = o.info["sweep"] == "kick"
    if not o.info.get("turned"):
        if t > 0.5:
            y, pinned = _sweep_edge(w, s)
            if y:
                o.info["pull_to"] = y + s * ((SWEEP_KICK if kick else -0.9) if pinned else (-1.2 if kick else -2.2))
        mark = o.info["pull_to"]
        left = s * (mark - o.y)
        if left > 0.3 and t < 2.4:
            up = left < SWEEP_BEND                                               # il ne tire pas à plat : dès qu'il approche du trou, il plonge dedans
            o.steer(los + 0.6 if up else los - (1.4 if kick else SECOND_DEEP), mark + (0.0 if up else 0.5 * s), arrive=False, acc_mult=PULL_ACC)
            return
        o.info["turned"] = True
    mark = o.info["pull_to"]
    mates = {id(b.info.get("target")) for b in w.off if b is not o and b.pair is None and b.info.get("sweep")}
    ok = lambda d: d is not None and d.pair is None and d.state != "down" and id(d) not in mates and los - 1.2 < d.x < los + 9.0 and (s * (d.y - mark) > -1.5 if kick else s * (d.y - mark) < 1.5)          # noqa: E731
    tgt = o.info.get("target")
    if not ok(tgt) or t > o.info.get("look", 0.0):                              # il garde les yeux ouverts : un homme plus dangereux peut se présenter
        o.info["look"] = t + 0.3
        tgt = o.info["target"] = min((d for d in w.dfn if ok(d) and (d.group != "DL" or d.x > los - 0.5)), key=lambda d: d.dist(o) + 0.6 * d.dist(c), default=None)
    if tgt is None or o.x < los - 0.4 and tgt.x > los + 2.5:                     # il passe d'abord la ligne dans le trou
        o.steer(max(los + 2.5, o.x + 2.5), mark, arrive=False, acc_mult=PULL_ACC)
        return
    k = min(1.5, 0.3 * o.dist(tgt))
    ux, uy = _unit(c.x - tgt.x, c.y - tgt.y)
    o.steer(tgt.x + ux * k, tgt.y + uy * k - (0.5 * s if kick else 0.0), factor=UNDER_CONTROL if o.dist(tgt) < 4.0 and o.x > los else 1.0, arrive=False, acc_mult=PULL_ACC)          # près de son homme il se maîtrise, sinon il le dépasse


LEAD_IN = 2.5             # back qui mène une course large : il vise ce qu'il faut à l'intérieur du point où va le ballon
FAKE_AWAY = 6.0           # fausse course à l'opposé : largeur du trou qu'il attaque
JET_FROM, JET_PACE = 4.5, 7.2          # jet sans motion dessinée : au snap, il est à cette distance du ballon et court déjà à cette vitesse (yards/s)
BEND = 0.28               # jeu en gap : le back commence à remonter à cette distance du trou (yards par yard/s de vitesse de côté), il tourne en courbe au lieu de freiner en face
END_BITE = 0.65          # temps pendant lequel un ailier laissé libre monte avant de comprendre
TRAP_BITE = 0.95         # temps pendant lequel un tackle laissé libre pénètre avant de comprendre
TRAP_INSIDE = 1.7        # le back passe à cette distance du tackle trappé, à l'intérieur, dans le dos du bloqueur
TRAP_ROUND = 1.6         # ... et à cette distance dehors quand le tackle a fermé le trou
SECOND_DEEP = 1.7        # le second lineman qui sort prend plus de profondeur que le premier : il court derrière lui, pas dans ses pieds
AROUND = 1.3             # largeur à laquelle un guard contourne le tackle laissé libre pour le trap
WRAP_IN = 1.0            # il entre par le côté intérieur du trou, entre le linebacker et le back (yards en dedans du point visé)
MEET_IN = 3.8            # ... et jusqu'où il regarde à l'intérieur de son trou
LEAD_CONTACT = 1.75      # un bloqueur de tête qui arrive lancé prend son homme à cette distance (1,35 sur la ligne)
MEET_IN_FRONT = 0.7      # il vise ce point entre le linebacker et le porteur (yards devant le linebacker)
MEET_R = 4.0             # distance (yards) à laquelle il voit arriver son linebacker


BRUSH, REACH_HIM = 1.35, 1.55          # course : à cette distance un bloqueur accroche un défenseur libre qui passe, et l'homme qu'il visait
FIRST_COLOR = 2.2         # un bloqueur qui croise un défenseur libre à cette distance le prend, plutôt que de courir après un homme plus loin


def _first_color(w: World, o: Body, c: Body) -> Optional[Body]:
    """« Bloque le premier maillot adverse sur ton chemin » : le défenseur libre qu'il est en train de croiser, s'il menace le porteur et que personne d'autre ne va dessus."""
    tgt = o.info.get("target")
    if o.info.get("kick") or o.info.get("crack") or o.info.get("hinge") or o.info.get("back") or o.info.get("around") is not None or tgt is not None and o.dist(tgt) < FIRST_COLOR:
        return None
    beaten = o.info.get("beaten")
    best = None
    for d in w.dfn:
        if d is tgt or d.pair is not None or d.state == "down" or d.stun > 0 or d.info.get("kept") is not None or d.x < min(o.x, c.x) - 0.5:
            continue
        far = o.dist(d)
        if far > FIRST_COLOR or d.dist(c) > 9.0 or beaten is not None and beaten[0] is d and w.t < beaten[1]:
            continue
        if any(b is not o and b.pair is None and b.info.get("target") is d and b.dist(d) < far + 1.0 for b in w.off):
            continue
        if best is None or far < o.dist(best):
            best = d
    return best


def _blocker_move(w: World, o: Body, c: Body, t: float, fb: Optional[Body], aim_y: float, los: float):
    if o.stun > 0:
        o.hold(0.6)
        return
    if t > 0.5 and not w.st and (o.info.get("pull_to") is None or o.info.get("turned")) and not o.info.get("runoff"):
        met = _first_color(w, o, c)
        if met is not None:
            o.info["target"] = met
    if o.info.get("runoff"):                                       # leurre : il emmène son défenseur vers le fond
        o.steer(o.x + 8.0, o.y, arrive=False)
        return
    pull_to = o.info.get("pull_to")
    if pull_to is not None:                                        # il tire : derrière la ligne jusqu'au trou ouvert, il le traverse, puis il bloque au second rideau
        s = 1.0 if pull_to >= o.y0 else -1.0
        if o.info.get("sweep"):
            _sweep_guard(w, o, c, t, los, s)
            return
        wide = abs(o.info["hole"] - w.ball_y) > 6.0
        if wide:                                                   # course large : il mène dehors et prend le premier homme de couleur qui se présente, sans attendre d'avoir tourné
            meet = _meets(w, o, c, pull_to, los, out=s)
            if meet is not None:
                o.info["target"], o.info["turned"] = meet, True
                ux, uy = _unit(c.x - meet.x, c.y - meet.y)
                o.steer(meet.x + 0.7 * ux, meet.y + 0.7 * uy, arrive=False, acc_mult=PULL_ACC)
                return
        if not o.info.get("turned"):
            if not wide:
                if o.info.get("reads") is None:                         # une fois par action : il lit, ou il court au trou prévu les yeux fermés
                    o.info["reads"] = w.rng.random() < pull_read(o.attr("awareness"))
                if o.info["reads"]:
                    pull_to = o.info["pull_to"] = _open_hole(w, o, c, o.info["hole"], los)
            left = s * (pull_to - o.y)
            if left > 0.2 + (0.85 if wide else TURN_IN) * o.vy * o.vy / (2.0 * o.acc * PULL_ACC) and t < 2.4:                # il anticipe son virage : lancé, il tourne avant d'être en face du trou
                o.steer(los - (2.2 if wide else 1.7), pull_to, arrive=False, acc_mult=PULL_ACC)
                return
            o.info["turned"] = True
        meet = None if wide else _meets(w, o, c, pull_to, los)
        if meet is not None:                                        # un linebacker monte dans son trou : il le prend tout de suite, sans attendre d'avoir passé la ligne
            o.info["target"] = meet
            ux, uy = _unit(c.x - meet.x, c.y - meet.y)
            o.steer(meet.x + MEET_IN_FRONT * ux, meet.y + MEET_IN_FRONT * uy, arrive=False, acc_mult=PULL_ACC)
            return
        if o.x < los + 0.4 and not wide:                            # il traverse la ligne dans le trou
            stuck = any(b is not o and b is not c and b.pair is not None and abs(b.y - pull_to) < CLOGGED and los - 1.0 < b.x < los + 2.2 for b in w.bodies)
            o.steer(max(o.x + 1.2, los - 0.4), pull_to, factor=(CLOG_SPEED if stuck else 1.0) * (1.0 if o.info.get("reads") or wide else PULL_SLOW), arrive=False, acc_mult=PULL_ACC)          # trou bouché : il bute dans le tas
            return
        tgt = o.info.get("target")
        if tgt is None or tgt.state == "down" or tgt.pair is not None:
            mates = {id(b.info.get("target")) for b in w.off if b is not o and b.info.get("pull_to") is not None}
            lbs = [d for d in w.dfn if d.pair is None and d.state != "down" and id(d) not in mates and los - 1.5 < d.x < los + 8.0 and abs(d.y - pull_to) < 5.0]
            sees = o.info.get("reads") or wide                              # il lit : le défenseur qui arrive sur le porteur ; sinon le premier devant lui
            tgt = o.info["target"] = min(lbs, key=lambda d: d.dist(o) + (0.8 * d.dist(c) if sees else 0.0), default=None)
            if not lbs:
                o.steer(max(los + 3.0, o.x + 2.0), pull_to, arrive=False)
                return
        ux, uy = _unit(c.x - tgt.x, c.y - tgt.y)                    # il va à la rencontre du linebacker, sur sa route vers le porteur
        k = min(2.0, 0.35 * o.dist(tgt))
        o.steer(tgt.x + ux * k, tgt.y + uy * k, arrive=False, acc_mult=PULL_ACC)
        return
    if o.info.get("combo"):
        tgt = o.info.get("target")
        if t < COMBO_TIME and tgt is not None and tgt.state != "down":          # il va aider son voisin
            o.steer(tgt.x, tgt.y, arrive=False)
            return
        o.info["combo"] = False
        lbs = [d for d in w.dfn if d.pair is None and d.group in ("LB", "S") and d.x < los + 8.0]
        o.info["target"] = min(lbs, key=o.dist) if lbs else None
    if o.info.get("lead") and o.group == "OL" and t <= 0.45:      # guard qui tire : longe la ligne derrière ses coéquipiers
        o.steer(los - 1.6, o.y + 0.6 * (aim_y - o.y), arrive=False)
        return
    if o.info.get("lead") and o.info.get("target") is None and t > (0.45 if o.group == "OL" else 0.3):     # bloqueur de tête : le premier défenseur libre devant le couloir
        cands = [d for d in w.dfn if d.pair is None and d.x > los - 1 and abs(d.y - aim_y) < 5.0 and not any(b.info.get("combo_left") and b.info.get("target") is d for b in w.off)]
        if cands:
            o.info["target"] = min(cands, key=lambda d: d.dist_to(los + 1.0, aim_y))
        else:
            o.steer(los + 1.0, aim_y, arrive=False)
            return
    tgt = o.info.get("target")
    if o.group == "WR" and c.x < los + 2.0 and (tgt is None or tgt.state == "down" or tgt.pair is not None and tgt.pair.b is not o):          # receveur sans homme : sa place est au second rideau, pas dans le champ arrière
        tgt = o.info["target"] = min((d for d in w.dfn if d.pair is None and d.state != "down" and d.x > los + 2.6 and d.dist(o) < 12.0), key=o.dist, default=None)
        if tgt is None:
            o.steer(max(o.x + 2.0, los + 5.0), o.y, arrive=False)
            return
    if tgt is None or tgt.state == "down":
        _escort(w, o, c)
        return
    if tgt.pair is not None and tgt.pair.b is not o:
        o.info["target"] = None
        _escort(w, o, c)
        return
    if w.wide_run and tgt.group == "DL" and o.group in ("OL", "TE") and tgt.x < los - PAST_HIM and o.dist(tgt) > 1.4 and w.wide_run * (tgt.y0 - w.ball_y) > 0 and c.x < los + 1.0:          # son ailier est monté trop haut : il est hors du jeu, il ne le poursuit pas, il va bloquer devant
        o.info["target"] = min((d for d in w.dfn if d.pair is None and d.state != "down" and d.x > los - 0.5 and d.dist(o) < 9.0), key=lambda d: d.dist(o) + 0.4 * d.dist(c), default=None)
        o.info["climb"] = True
        if o.info["target"] is None:
            o.steer(los + 3.0, o.y, arrive=False)
            return
        tgt = o.info["target"]
    if o.info.get("passet") and t < PASS_SET and tgt.x < los + 2.2 and o.dist(tgt) > 1.35:          # draw : il recule comme sur une passe et laisse venir
        qx = los - 7.0                                                           # il se place entre lui et le QB
        ux, uy = _unit(qx - tgt.x, w.ball_y - tgt.y)
        o.steer(min(los - 0.6, tgt.x + ux * 1.0), tgt.y + uy * 1.0, factor=0.8)
        return
    if w.wide_run and o.group in ("OL", "TE") and t < WIDE_STEP and not o.info.get("lead") and not o.info.get("kick") and tgt.group == "DL" and w.wide_run * (tgt.y - o.y) > -0.7:          # zone extérieure : toute la ligne part de côté ensemble (pas celui qui descend sur un homme à l'intérieur)
        o.steer(o.x + 0.25, o.y + 1.5 * w.wide_run, arrive=False)
        return
    if o.info.get("reach") and tgt.x > o.x - 0.6:                                # zone extérieure : il va chercher l'épaule extérieure de son homme
        o.steer(tgt.x - 0.2, tgt.y + 0.8 * o.info["reach"], arrive=False)
        return
    if o.info.get("around") is not None:                       # trap : pas extérieur, il laisse passer le tackle qu'un autre vient chercher, puis il monte
        past = o.info["around"]
        if o.x < los + 1.2 and past.pair is None:
            way = 1.0 if o.y0 > past.y0 else -1.0                              # du côté où il est déjà
            y = past.y + way * AROUND
            o.steer(o.x + (0.6 if way * (y - o.y) > 0.3 else 1.5), max(way * y, way * o.y) * way, arrive=False)
            return
        o.info["around"] = None
    if o.info.get("climb") and t < 0.25:                     # aide sur la ligne avant de monter au 2e rideau
        o.steer(o.x + 0.6, o.y + (0.4 if aim_y > o.y else -0.4), factor=0.6)
        return
    if o.group == "WR" and t < 0.5 and not o.info.get("crack") and not o.info.get("kick") and not (o.info.get("lead") and o.x0 < los - 1.5):          # (arrivé en motion derrière la ligne, il garde son élan)
        o.steer(o.x + 1.0, o.y, factor=0.7)
        return
    if o.info.get("kick"):                                                       # kick-out : il arrive par l'intérieur et chasse son homme vers la touche
        out = 1.0 if tgt.y >= o.y0 else -1.0
        turn = 2.2 + (0.35 * max(0.0, abs(o.vy) - 4.0) if o.group == "WR" else 0.0)          # lancé par sa motion, il tourne plus tôt pour ne pas passer devant son homme
        if o.x < los - 0.2 and out * (tgt.y - o.y) > turn and (o.group == "OL" or o.info["kick"] < 0 or o.group == "WR" and out * (w.ball_y - o.y0) > 0):          # il longe d'abord la ligne, derrière ses coéquipiers
            o.steer(los - 1.7, tgt.y, arrive=False, acc_mult=PULL_ACC if o.group == "OL" else 1.0)
            return
        o.steer(tgt.x - 0.3, tgt.y - 0.6 * out, factor=0.8 if o.group == "WR" and o.dist(tgt) < 2.4 else 1.0, arrive=False, acc_mult=PULL_ACC if o.group != "TE" else 1.0)
        return
    if o.info.get("hinge") and t < HINGE_TIME:                                   # pas glissés vers l'intérieur et en retrait : il s'oppose, entre son homme et le ballon, au lieu d'aller le chercher dehors
        inn = o.info.get("inward") or (1.0 if w.ball_y > tgt.y0 else -1.0)
        if not o.info.get("hinged"):                                             # trace : la 3D montre le pas intérieur puis les hanches qui s'ouvrent vers le côté opposé
            o.info["hinged"] = True
            w.mark("hinge", player=o.p.id, side=-inn, until=HINGE_TIME)
        y = inn * tgt.y + 0.7
        if inn * o.y0 < y:                                                       # parti de l'extérieur : le pas intérieur d'abord
            y = max(y, inn * o.y0 + 0.6)
        y *= inn
        o.steer(min(los - 0.9, tgt.x - 0.6), y, factor=0.9, arrive=True, acc_mult=PULL_ACC)
        return
    if o.info.get("back") and o.dist(tgt) > 1.3 and t < 0.8:                     # il ferme derrière un lineman parti : pas chassé à plat vers l'endroit où l'homme va percer, pas vers où il est
        gone = min(0.35, o.dist(tgt) / 6.0)
        o.steer(min(tgt.x + tgt.vx * gone, los - 0.2), tgt.y + tgt.vy * gone, arrive=False, acc_mult=PULL_ACC)
        return
    if o.group in ("OL", "TE") and tgt.group in ("LB", "S") and tgt.x0 >= los + 2.6 and c.x < los + 1.0 and o.dist(tgt) > 1.2:          # il monte : il connaît le trou, donc il vise l'endroit où le linebacker va passer, pas celui où il est
        if t > CLIMB_LOOK:                                                       # arrivé au second rideau : il prend le danger le plus proche, il ne poursuit pas un homme parti ailleurs
            near = [d for d in w.dfn if d.pair is None and d.state != "down" and d.group in ("LB", "S") and d.dist(o) < 4.5
                    and (d is tgt or not any(b is not o and b.pair is None and b.info.get("target") is d for b in w.off))]
            pick = min(near, key=lambda d: d.dist(o) + 0.5 * d.dist(c), default=tgt)
            if pick is not tgt and pick.dist(o) + 0.5 * pick.dist(c) < tgt.dist(o) + 0.5 * tgt.dist(c) - 1.0:
                tgt = o.info["target"] = pick
        eta = min(CLIMB_MAX, o.dist(tgt) / max(3.0, CLIMB_LEAD * o.vmax))
        flow = max(-CLIMB_STEP, min(CLIMB_STEP, (aim_y - tgt.y) * 0.4))          # et il part du bon côté avant même que l'autre ne bouge
        gx, gy = _unit(c.x - tgt.x, aim_y - tgt.y)
        o.steer(max(los + 0.8, tgt.x + tgt.vx * eta + 0.4 * gx), tgt.y + tgt.vy * eta + (flow if abs(tgt.vy) < 1.0 and t < CLIMB_LOOK else 0.4 * gy), arrive=False)
        return
    ux, uy = _unit(c.x - tgt.x, c.y - tgt.y)
    lead = min(2.0, 0.35 * o.dist(tgt)) if o.info.get("combo_left") else 0.7          # après une prise à deux : il va à la rencontre du linebacker
    o.steer(tgt.x + ux * lead, tgt.y + uy * lead, arrive=False)


HIP_SEE = 0.4             # il voit partir l'homme devant lui bien plus vite qu'il ne lit le ballon : part de son temps de reconnaissance
HIP_REACH = 2.6           # un tackle défensif suit le lineman qui tire s'il était aligné à moins de cette distance de lui (yards)
FIT_FLOW = 3.0                             # course large : distance au trou à partir de laquelle son défenseur suit le porteur au lieu de l'attendre
GAP_PLAY = 2.0          # marge (yards) autour de son trou dans laquelle un défenseur suit le porteur


def _assign_fits(w: World, dfn, blitz: Optional[Blitz], aim_y: float):
    """
    Run fit de la pression appelée. Chaque joueur reçoit (technique, y de ses trous, sens vers l'extérieur) dans d.info["fit"].
    - Un rusher qui passe par un trou (chemin) tient ce trou contre la course avec « penetrate » : c'est déjà ce que fait son chemin.
    - Les autres suivent leur run fit ; sans run fit ils jouent comme avant.
    Le côté fort (strong_side) retourne l'alignement : la place dl1 est le lineman le plus faible si le fort est du côté des y croissants.
    """
    mine = CUSTOM_PRESSURES.get(blitz.id) if blitz is not None else None
    strong = RF.strong_side([(b.group, b.y0) for b in w.off], w.ball_y)
    if not mine or not mine.get("run"):
        _default_fits(w, strong, getattr(dfn, "front", None))
        return
    groups = {"dl": dfn.dl, "lb": dfn.lb, "cb": dfn.cb, "s": dfn.s}
    for slot, row in mine["run"].items():
        group, i = slot.rstrip("0123456789"), int(slot.lstrip("dlbcs")) - 1
        players = groups[group]
        if i >= len(players):
            continue
        d = w.body(players[i if strong == 1 else len(players) - 1 - i])
        if d is None:
            continue
        ys, outward = [], []
        for g in row["gaps"]:
            name, side = g.rsplit("_", 1)
            sign = strong if side == "strong" else -strong
            ys.append(w.ball_y + sign * RF.GAP_Y[name])
            outward.append(sign)
        d.info["fit"] = (row["tech"], ys, outward[0] if outward else (1.0 if d.y0 >= w.ball_y else -1.0))


def _default_fits(w: World, strong: int, front: Optional[str] = None) -> None:
    """Aucun run fit dessiné : chaque défenseur de la boîte qui ne blitze pas prend un trou (run_fit.default_fits) ; les rushers tiennent celui où ils sont."""
    bodies = {str(i): d for i, d in enumerate(w.dfn)}
    spot = lambda d: (d.y0 - w.ball_y) * strong
    held = [RF.gap_id(spot(d)) for d in w.dfn if d.group != "DL" and d.job is not None and d.job.kind == "rush"]
    spots = [[k, d.group, d.x0 - w.los, spot(d)] for k, d in bodies.items() if d.group == "DL" or d.job is None or d.job.kind != "rush"]
    fits = RF.default_fits(spots, held, RF.two_gap_front(front, spots))
    backs = [[k, d.x0 - w.los, spot(d), d.job is not None and d.job.deep, d.job is not None and d.job.kind == "man"]
             for k, d in bodies.items() if d.group in ("CB", "S") and k not in fits and (d.job is None or d.job.kind != "rush")]
    fits.update(RF.support_fits(backs, fits, held))
    for k, row in fits.items():
        ys, signs = [], []
        for g in row["gaps"]:
            name, side = g.rsplit("_", 1)
            signs.append(strong if side == "strong" else -strong)
            ys.append(w.ball_y + signs[-1] * RF.GAP_Y[name])
        bodies[k].info["fit"] = (row["tech"], ys, signs[0])


def _fit_step(w: World, d: Body, c: Body, t: float, los: float) -> bool:
    """Un défenseur avec run fit va à son poste tant que le porteur n'est pas sur lui ; ensuite il poursuit comme les autres. Rend True s'il a bougé."""
    tech, ys, own = d.info["fit"]
    if d.dist(c) < 2.5 or c.x > los + (2.5 if tech in ("control", "contain", "cutback", "roam") else 0.8):
        return False
    if tech == "roam":                                                       # sans trou : lit et flotte derrière la ligne avec le ballon
        d.steer(los + 4.0, c.y, factor=0.9, arrive=False)
        return True
    near = min(ys, key=lambda y: abs(c.y - y))
    away = abs(c.y - near) > RF.RELEASE and t > 0.5                          # le porteur est clairement hors de son trou
    if tech == "gap":                                                        # trou par défaut : il reste dedans tant que la course peut y passer, puis il poursuit
        if away or d.group == "DL":                                        # le lineman tient son trou en jouant son bloc : sa course ne change pas (foncer dans le trou ouvrait le bord)
            return False
        if w.wide_run and (c.y - near) * w.wide_run > -FIT_FLOW:             # course large : les trous glissent avec elle, il coule avec le porteur
            return False
        px, py = intercept_point(d, c.x, c.y, c.vx, c.vy, lead=0.8)
        d.steer(max(px, los + _fill(d)), min(near + GAP_PLAY, max(near - GAP_PLAY, py)), factor=d.info.get("pace", 1.0), arrive=False)
        return True
    if tech == "scrape":                                                     # tient son trou, puis passe par-dessus quand la course s'éloigne
        if away:
            d.steer(los + 3.5, c.y, factor=0.9, arrive=False)
        else:
            d.steer(los + 0.5, near, factor=0.6, arrive=False)
        return True
    if tech == "support":                                                    # force player venu de l'arrière : il ferme l'extérieur de son côté ; course de l'autre côté : il poursuit
        if (c.y - w.ball_y) * own < -2.0:
            return False
        d.steer(los + 1.5, c.y + own * 1.6, factor=0.9, arrive=False)
        return True
    if tech == "force":                                                      # reste à l'extérieur du porteur
        d.steer(los + 1.5, c.y + own * 1.6, factor=0.9, arrive=False)
    elif tech == "contain":
        d.steer(los + 1.0, c.y + own * 2.6, factor=0.9, arrive=False)
    elif tech == "cutback":                                                  # côté opposé, en profondeur : garde le repli
        d.steer(los + 4.5, d.y0, factor=0.6, arrive=False)
    elif away:                                                               # ne tient plus rien : il poursuit
        return False
    elif tech in ("penetrate", "slant"):
        d.steer(los - 0.8, near, arrive=False)
    elif tech == "control":                                                  # tient le point (un ou deux trous), glisse un peu avec le ballon
        lo, hi = min(ys), max(ys)
        d.steer(los + 0.3, min(hi, max(lo, d.y0 + 0.35 * (c.y - d.y0))), factor=0.5, arrive=False)
    elif tech == "squeeze":                                                  # ferme le bord : un peu vers l'intérieur
        d.steer(los + 0.2, d.y0 - own * 0.8, factor=0.7, arrive=False)
    elif tech == "spill":                                                    # se jette vers l'intérieur : l'extérieur s'ouvre
        d.steer(los - 0.6, d.y0 - own * 2.0, arrive=False)
    else:                                                                    # fold : se place derrière, sur le trou
        d.steer(los + 1.8, near, factor=0.9, arrive=False)
    return True


CONTAIN_OUT = 1.6          # largeur (yards) que l'ailier garde à l'extérieur du QB


CRASH_FOR, CRASH_ACC = 1.3, 1.3          # option : durée pendant laquelle l'ailier qui plonge vise le mesh (s), et son démarrage (il n'attend pas de lire)


def _read_step(w: World, d: Body, c: Body, qb: Body, back: Optional[Body], crash: bool, sweep: bool, read: str, t: float, t_hand: float, los: float, ball_y: float) -> bool:
    """
    Le défenseur lu sur une option. Il plonge : il fonce au mesh sur celui qu'il croit porteur, et si le ballon est ailleurs il lui faut le temps de s'en rendre compte.
    Il garde la contain : il reste à la ligne, à l'extérieur du QB, le laisse donner, vérifie qu'il n'a plus le ballon, puis seulement poursuit le back. Sur un `sweep`
    (power read, counter read) la contain, c'est rester à l'extérieur du back qui court large. Rend True s'il a bougé.
    """
    out = 1.0 if d.y0 >= ball_y else -1.0
    see = t_hand + 0.1 + _recognize(d)                                         # quand il voit où est vraiment le ballon
    if crash:
        prey = qb if sweep else back
        if prey is not None and not sweep and read != "dt" and t < CRASH_FOR and prey.x < los + 0.5 and (prey is not qb):          # il plonge dès le snap et coupe la route du back au mesh, il ne court pas derrière lui
            if t < 0.35 or d.dist(prey) > 1.6:
                eta = min(0.7, d.dist(prey) / max(4.0, d.vmax))
                d.steer(min(los - 0.3, prey.x + prey.vx * eta), prey.y + prey.vy * eta, arrive=False, acc_mult=CRASH_ACC)
                if prey is not c:
                    d.info["fooled"] = see
                return True
        if prey is None or prey is c or t > see:                                 # il a choisi le bon : il le poursuit normalement
            return False
        d.info["fooled"] = see
        if sweep:                                                               # il rentre le long de la ligne, dans le trou du QB : l'extérieur s'ouvre
            d.steer(los - 0.6, ball_y + 0.35 * (d.y0 - ball_y), arrive=False)
        else:
            _pursue(w, d, prey)
        return True
    if t < 0.35 or read == "dt" and t < see:                                   # le tackle lu tient son trou
        d.steer(los + 0.2, d.y0, factor=0.6)
        return True
    if sweep:
        if back is None or back is c or t > see:
            return False
        d.steer(los + 0.1, out * max(out * d.y0, out * back.y + 0.8), factor=0.8)
        return True
    if c is qb or t > see - 0.5 * _recognize(d):                                # le QB garde contre un ailier en place : il le ferme ; ballon donné : il descend sur le back
        return False
    d.steer(los + 0.1, out * max(out * d.y0 - 1.2, out * ball_y + CONTAIN_OUT, out * qb.y + CONTAIN_OUT), factor=0.6)          # le pas de côté du QB ne le fait pas rentrer
    return True


def _recognize(d: Body) -> float:
    """Temps (s) qu'il faut à un défenseur parti sur une fausse piste pour voir où est le ballon : 0,7 s à 50 d'awareness, 0,45 s à 75, 0,2 s à 100."""
    return max(0.15, min(0.9, 0.45 - 0.01 * (d.attr("awareness") - 75.0)))


class Seen:
    """Le porteur tel qu'un linebacker le voit : là où il était il y a un instant."""
    __slots__ = ("x", "y", "vx", "vy")

    def __init__(self, x: float, y: float, vx: float, vy: float):
        self.x, self.y, self.vx, self.vy = x, y, vx, vy


SURE_FOR, SURE_SIDE = 0.35, 1.5          # course reconnue : le linebacker file au point d'attaque sans attendre de lire (jusqu'à tant de secondes après la remise) ; trompé, il file de l'autre côté
SEE_LAG = 0.52            # retard (s) d'un linebacker moyen sur ce que fait le back
RPO_DROP, RPO_COMMIT = 0.45, 0.2          # RPO : temps que perd le défenseur lu parti sur la passe, et ce que gagne celui qui a déjà choisi la course
LEAD_SHED = 6.0           # bloc d'un back sur un linebacker : il s'en défait tant de fois plus vite que d'un lineman
LEAD_WIDE, LEAD_READ = 4.5, 0.6          # un back qui mène vers lui : à quelle largeur il le concerne, et part de son temps de lecture qu'il lui faut
PULL_AVG = 0.12           # part de ce décalage pour un linebacker à 75 d'awareness
PULL_SEE = 2.2            # un lineman qui tire vu à temps : de combien il se décale vers là où il va (yards)
ZONE_PACE = 1.0           # inside zone : allure du back avant sa coupe
ROCK, TORN = 0.8, 0.35     # contre-pied : part du temps de reconnaissance perdue à reprendre ses appuis ; allure quand ses clés se contredisent
READ_STEP = (0.15, 0.3)   # premier pas d'un linebacker : instant où il le fait, et allure (part de sa vitesse)
SHUFFLE = 0.6             # allure tant qu'il lit : pas chassés, épaules carrées
SQUARE = 0.5
TIGHT_LAG = 0.5
TIGHT, TIGHT_AT = 0.25, 4.5          # flux direct : le back court droit devant (part de côté), et distance à laquelle il part à sa rencontre
FAST_FILL = 1.6           # flux rapide : il court à hauteur du back, un peu en retrait, jusqu'à ce que celui-ci remonte
PRESS_AT = 2.4            # le back arrive à cette distance de la ligne : il attaque...
PRESS_FILL = 1.3          # ... jusqu'à cette profondeur
LINE_FLOW = 0.6           # déplacement moyen de la ligne (yards) à partir duquel il lit une course large
FAST_LAG, FAST_PRESS = 0.3, 5.0           # ... il le voit plus tôt, et monte tout de suite à sa rencontre
FAST_FLOW = 1.3           # le back court nettement plus de côté que vers l'avant : flux rapide, il ouvre les épaules et court


KICK_READ = 0.6           # temps pour lire un kick-out, en part du temps de reconnaissance
SHOOT = 0.5               # chance qu'un linebacker moyen tire dans la fenêtre qu'il voit ouverte (un peu plus avec de l'awareness)
WINDOW = 0.85             # un joueur à moins de cette distance de sa course ferme la fenêtre


def _shoots(w: World, d: Body, c: Body, t: float, los: float) -> bool:
    """
    Le linebacker tire dans le trou : la course monte vers lui, personne ne vient le bloquer et la voie est libre jusqu'au back. Il n'attend plus derrière la ligne, il
    traverse pour le plaquer dans le champ arrière. S'il se trompe, il est passé et il n'y a plus personne derrière lui.
    """
    if d.info.get("shoot") is not None or d.group != "LB":
        return bool(d.info.get("shoot"))
    if c.x > los - 0.8 or c.x < los - 5.5 or abs(d.y - c.y) > 5.0 or not c.vx > max(1.5, 0.8 * abs(c.vy)):          # il court au large : il n'y a pas de trou où tirer, il le suit
        return False
    if any(o.info.get("target") is d and o.pair is None and o.dist(d) < 4.5 for o in w.off):          # un bloqueur arrive sur lui : il doit d'abord s'en occuper
        return False
    ux, uy = _unit(c.x + 0.35 * c.vx - d.x, c.y + 0.35 * c.vy - d.y)
    for b in w.bodies:
        if b is d or b is c or b.group == "QB":
            continue
        along = (b.x - d.x) * ux + (b.y - d.y) * uy
        if 0.5 < along < d.dist(c) and abs((b.x - d.x) * uy - (b.y - d.y) * ux) < WINDOW:
            return False
    d.info["shoot"] = w.rng.random() < max(0.1, min(0.9, SHOOT + 0.012 * (d.attr("awareness") - 75.0)))
    return d.info["shoot"]


def _keys(w: World, d: Body, c: Body, decoy: Optional[Body], t: float, t_hand: float, los: float):
    """
    Les clés d'un linebacker (et du safety de la boîte) : il ne connaît pas le jeu. Il suit le back avec un temps de retard, donc un faux départ l'emmène du mauvais
    côté ; s'il voit un lineman tirer (awareness), il se décale avec lui, à raison ou à tort. Le flux règle son allure : il glisse tant qu'il lit, il court si le back
    part au large, il attaque quand le back arrive à la ligne. Rend le porteur tel qu'il le voit.
    """
    d.info["pace"], d.info["press"] = 1.0, True
    aw = d.attr("awareness")
    prey = decoy if decoy is not None and c is not decoy and t < t_hand + _recognize(d) else c
    if prey is c and (c.x > los - 0.3 or d.dist(c) < 2.5):
        return c
    past = w.trail.get(id(prey)) or [(prey.x, prey.y, prey.vx, prey.vy)]
    if "beat" not in d.info:                                                   # une action il lit vite, la suivante il reste sur ses talons
        d.info["beat"] = math.exp(w.rng.gauss(0.0, READ_SD)) if READ_SD > 0.0 else 1.0
        wrong = w.rng.random() < max(0.05, min(0.5, MISFIT - 0.008 * (aw - 75.0)))      # il se trompe de trou : il part d'un côté, puis doit revenir
        d.info["wrong"] = w.rng.choice((-1.0, 1.0)) * MISFIT_BY if wrong else 0.0
    lag = SEE_LAG * max(0.4, min(1.7, 1.0 - 0.025 * (aw - 75.0))) * d.info["beat"]
    if "sure" not in d.info:                                                   # il a déjà vu cette course dans la journée (ou à la vidéo) : aux premiers pas il sait où elle va, à raison, ou à tort si l'attaque lui joue la contre-attaque
        known, baited = getattr(w, "known", 0.0), getattr(w, "baited", 0.0)
        r = w.rng.random() if known or baited else 1.0
        sees = 1.0 + 0.02 * (aw - 75.0)
        d.info["sure"] = -1.0 if r < baited else 1.0 if r < baited + (1.0 - baited) * known * sees else 0.0
        if d.info["sure"]:
            d.info["wrong"] = 0.0
    if d.info["sure"] and w.aim_y is not None and t < t_hand + SURE_FOR * d.info["beat"] and c.x < los:
        spot = w.aim_y if d.info["sure"] > 0.0 else 2.0 * w.ball_y - w.aim_y - SURE_SIDE * w.toward
        return Seen(los - 0.5, spot, 0.0, 0.0)
    x, y, vx, vy = past[max(0, len(past) - 1 - int(round(lag / DT)))]
    pull = next((b for b in w.off if b.group == "OL" and (b.info.get("pull_to") is not None or b.info.get("kick")) and abs(b.y - b.y0) > 0.8), None)
    if pull is not None and t < t_hand + 0.4 and x < los - 1.0:
        y += (1.0 if pull.y > pull.y0 else -1.0) * PULL_SEE * max(0.05, min(1.0, PULL_AVG + 0.03 * (aw - 75.0)))
    astray = d.info["wrong"] != 0.0 and t < t_hand + MISFIT_FOR * d.info["beat"]
    if astray:                                                                 # il s'est engagé dans le mauvais trou : il y court, il ne glisse pas
        drawn = w.flow[max(0, len(w.flow) - 1 - int(round(lag / DT)))] if w.flow else 0.0
        if abs(drawn) > OVERRUN_AT and "over" not in d.info:                     # emporté par le mouvement de la ligne, il déborde le plus souvent du côté où elle va : le côté faible s'ouvre
            d.info["over"] = w.rng.random() < OVERRUN
            if d.info["over"]:
                d.info["wrong"] = math.copysign(d.info["wrong"], drawn)
        y += d.info["wrong"]
    fast = abs(vy) > 2.0 and abs(vy) > FAST_FLOW * max(0.0, vx)
    line = w.flow[max(0, len(w.flow) - 1 - int(round(lag / DT)))] if w.flow else 0.0
    if getattr(w, "zone_side", 0.0) and x < los - 0.5:                                           # il lit son guard autant que le back : la ligne marche d'un côté, il marche avec elle, parfois trop loin
        y += LINE_PULL * line * max(0.4, min(1.6, 1.0 - 0.025 * (aw - 75.0)))
    if abs(line) > LINE_FLOW and prey is c:                                    # toute la ligne part de côté : il court avec elle
        fast = True
    if fast:                                                                   # flux rapide : le plus facile à lire
        x, y, vx, vy = past[max(0, len(past) - 1 - int(round(FAST_LAG * lag / DT)))]
    press = x > los - (FAST_PRESS if fast else PRESS_AT) and (fast or vx > SQUARE * abs(vy))          # il attaque quand le back remonte vers lui, pas tant qu'il longe la ligne
    tight = not fast and vx > 2.5 and abs(vy) < TIGHT * vx                       # flux direct : il descend tout de suite remplir le trou
    if tight:
        x, y, vx, vy = past[max(0, len(past) - 1 - int(round(TIGHT_LAG * lag / DT)))]
        press = press or x > los - TIGHT_AT
    d.info["deep"] = FAST_FILL if fast and not vx > SQUARE * abs(vy) else PRESS_FILL
    way = 1.0 if vy > 1.5 else -1.0 if vy < -1.5 else 0.0
    if way and d.info.get("way", way) != way:                                  # le back est reparti de l'autre côté : pas de reprise d'appuis (rock step)
        d.info["rock"] = t + ROCK * _recognize(d)
    d.info["way"] = way or d.info.get("way", 0.0)
    torn = pull is not None and way and (pull.y - pull.y0) * way < 0.0 and t < t_hand + _recognize(d)          # le back d'un côté, le lineman qui tire de l'autre : il hésite
    kick = next((b for b in w.off if b.info.get("kick") == 1.0 and b.dist_to(b.x0, b.y0) > 1.0), None)          # la ligne bloque vers l'intérieur et un homme va sortir l'ailier : le trou est entre les deux, il monte sans attendre le back
    if kick is not None and not torn and way * (kick.y - kick.y0) >= 0.0 and t > d.react + KICK_READ * _recognize(d) * d.info["beat"]:
        press = True
    lead = next((b for b in w.off if b is not c and b.group in ("RB", "TE") and (b.info.get("lead") or b.info.get("target") is not None and b.info["target"].group == "LB") and b.x0 < los - 1.5 and b.pair is None and b.vx > 2.0 and b.x < los + 1.0 and abs(b.y + b.vy * 0.4 - d.y) < LEAD_WIDE), None)
    if lead is not None and not torn and t > d.react + LEAD_READ * _recognize(d) * d.info["beat"]:          # le fullback lui fonce dessus : il montre le trou, le linebacker descend le prendre là
        press = True
    d.info["press"] = press and not torn
    d.info["pace"] = TORN if torn or t < d.info.get("rock", 0.0) else 1.0 if fast or press or astray else SHUFFLE
    return Seen(x, y, vx, vy)


def _fill(d: Body) -> float:
    """Profondeur où un linebacker attend ; il monte plus haut quand il attaque."""
    deep = d.info.get("fill", T2.LB_FILL)
    return min(deep, d.info.get("deep", PRESS_FILL)) if d.info.get("press") and "pace" in d.info else deep


def _run_defender(w: World, d: Body, c: Body, t: float, los: float, aim_y: float, has_ball: bool):
    d.inside = True
    if d.state == "down":
        d.hold(0.3)
        return
    job = d.job
    if job is not None and job.kind == "rush":
        if d.group == "DL" and d.info.get("kept") is None and t > 0.15 + HIP_SEE * _recognize(d):          # « le guard part, je pars avec lui » : personne sur lui et le lineman d'à côté tire, il le suit dans sa poche et arrive sur le porteur
            gone = min((b for b in w.off if b.group == "OL" and b.info.get("pull_to") is not None and abs(b.y0 - d.y0) < HIP_REACH and abs(b.y - b.y0) > 1.0), key=lambda b: abs(b.y0 - d.y0), default=None)
            if gone is not None:
                if has_ball:
                    _pursue(w, d, c)
                else:
                    way = 1.0 if gone.y > gone.y0 else -1.0
                    d.steer(max(los - 1.2, min(los - 0.3, d.x - 0.5)), gone.y - 0.3 * way, arrive=False)
                return
        if d.info.get("trapped") and not d.info.get("wise") and d.pair is None and t < TRAP_BITE and d.dist(c) > 1.8:          # trap : personne ne le bloque, le guard devant lui s'écarte. Il croit avoir gagné et monte droit dans son trou
            d.steer(los - 1.6, d.y0 + (0.3 if d.y0 > w.ball_y else -0.3), factor=0.85, arrive=True)
            return
        if d.info.get("upfield") and not d.info.get("wise") and d.pair is None and t < END_BITE and d.dist(c) > 2.0:          # kick-out : l'ailier que personne ne bloque n'a pas lu le down block, il monte droit dans le champ arrière
            d.steer(los - 1.4, d.y0, factor=0.8, arrive=True)
            return
        if d.info.get("fit") and not has_ball and t >= d.info.get("hold", 0.0) and _fit_step(w, d, c, t, los):
            return
        if not has_ball and _rush_path(w, d, t, los):
            return
        if d.info.get("sets") and c.x < los + 0.3 and d.dist(c) > 1.8:        # il reste à la ligne, à l'extérieur du back, et l'oblige à couper devant lui
            out = d.info["sets"]
            d.steer(los + 0.1, out * max(out * d.y0, out * c.y + EDGE_OUT), factor=0.85, arrive=True)
            return
        if d.info.get("wise") and t < 1.1 and d.dist(c) > 2.0:                 # il a lu le bloc : il ne monte pas
            inn = -1.0 if d.y0 > w.ball_y else 1.0
            if d.info.get("edge") == "spill" and t > 0.25:                     # spill : il passe sous le kick-out et fait un tas dans le trou, le ballon doit rebondir dehors
                d.steer(los - 0.5, d.y0 + inn * 2.0, factor=0.9, arrive=True)
                kicker = d.info.get("kept")
                if kicker is not None and d.dist(kicker) < 2.4 and not d.info.get("ripped"):          # trace : il passe l'épaule extérieure sous le bloc (wrong arm)
                    d.info["ripped"] = True
                    w.mark("wrong_arm", player=d.p.id, on=kicker.p.id, side=-inn)
            else:                                                              # squeeze : un pas vers l'intérieur derrière le down block, il ferme le trou et garde l'extérieur
                d.steer(los + 0.1, d.y0 + inn * (1.0 if d.info.get("edge") else 0.3), factor=0.6)
            return
        if d.state == "free" or t > 0.5:
            _pursue(w, d, c)
        else:
            d.steer(los - 1.0, d.y0 + 0.3 * (c.y - d.y0), arrive=False)
        return
    if t < d.react:                                          # lecture : petit pas, ou repli si on pense passe
        if d.info.get("dropped"):                            # RPO : il a mordu sur la passe, il recule vers la route
            d.steer(d.x0 + 3.5, d.y0 + (1.5 if d.y0 > w.ball_y else -1.5), factor=0.7)
            return
        if d.group in ("CB", "S") and job is not None and job.kind != "man":
            d.steer(d.x + 1.0, d.y, factor=0.5)
        elif job is not None and job.kind == "man" and job.target is not None:
            r = w.body(job.target)
            if r is not None:
                d.steer(r.x + 2.0, r.y, factor=0.8)
        elif d.group in ("LB", "S") and t > READ_STEP[0]:          # pas de lecture : jamais planté, il glisse d'un demi-pas avec le back pendant qu'il lit
            d.steer(max(d.x0 - 0.8, d.x - 0.6), d.y + (1.0 if c.y - d.y0 > 1.0 and c.vy > 0.8 else -1.0 if c.y - d.y0 < -1.0 and c.vy < -0.8 else 0.0), factor=READ_STEP[1], arrive=False)
        else:
            d.hold(0.5)
        return
    lead = d.info.get("kept")
    if lead is not None and lead is not d and lead.group == "RB" and not lead.info.get("kick") and lead.pair is None and lead.stun <= 0 and c.x < los + 0.5:
        d.steer(max(lead.x + 0.6, los + 0.4), lead.y, arrive=False)              # iso : il monte sur le bloqueur de tête et le rencontre dans le trou
        return
    if d.info.get("fit") and _fit_step(w, d, c, t, los):
        return
    if d.group == "LB" and c.x < los + 0.5 and not d.info.get("shoot"):     # flotte vers le ballon et attaque le couloir à 2-3 yards
        px, py = intercept_point(d, c.x, c.y, c.vx, c.vy, lead=0.8)
        d.steer(max(px, los + _fill(d)), py, factor=d.info.get("pace", 1.0), arrive=False)
        return
    _pursue(w, d, c)


# ----------------------------------------------------------------------------- PASSE
def _open_skill(p, depth: str) -> float:
    """Qualité d'un receveur hors route running : le reste se voit dans le contexte, le route running se joue à la cassure (_sold)."""
    return R._receiver_skill(p, depth) - RR_SHARE[depth] * (p["route running"] - SELL_RR)


def _receiver_ctx(off, dfn, concept: PassConcept, cov: Coverage, blitz: Blitz, off_tag, def_tags, oc_q, dc_q, plan_off, plan_def,
                  protect: bool, formation: Optional[str] = None) -> Dict[int, float]:
    """Points de contexte par receveur (mêmes termes que resolve_pass, sans les écarts de joueurs que l'espace mesure déjà)."""
    depth = concept.depth
    trick = "play_action" if concept.play_action else "screen" if concept.id == "screen" else None      # comme resolve_pass : deviner « passe » face à l'écran, c'est tomber dans le piège
    common = (-T2.TAG_PASS_SCALE * defense_tag_points(def_tags, "pass", depth, trick)
              - (BLITZ_PROTECT_OPENNESS_COST if protect else 0.0) + plan_off - plan_def + _ctx_coach(oc_q, dc_q)
              )
    skills = {id(t): _open_skill(t, depth) for t in off.wrs + off.tes + off.rbs}          # le route running se joue à la cassure (_sold), pas ici : sinon le QB croit le bon route runner ouvert avant qu'il ait cassé
    mean = sum(skills.values()) / max(1, len(skills))
    out = {}
    for i, t in enumerate(off.wrs + off.tes + off.rbs):
        if cov.family == "man":
            d = R._man_defender(dfn, t, off)
            ds = R.coverage_value(d, d.mix(man_coverage=.5, speed=.3, awareness=.2)) if d else 60.0
        else:
            unit = R._zone_unit(dfn, depth)
            d = R._zone_defender(dfn, t, off, depth)
            ds = (0.5 * (R.coverage_value(d, d.mix(zone_coverage=.55, awareness=.2, speed=.25)) if d else 60.0)
                  + 0.5 * R._avg(R.coverage_value(p, p.mix(zone_coverage=.55, awareness=.2, speed=.25)) for p in unit))
        v = skills[id(t)]
        players = R.receiver_value(t, v) - ds
        out[id(t)] = common - R.STAR_ATTENTION * max(0.0, v - mean) + T2.SKILL_CTX * players
    return out


def _project(r: Body, T: float, t_now: float) -> Tuple[float, float]:
    """Où sera le receveur dans T secondes : on rejoue sa route sur une copie (mêmes règles de mouvement, aucun aléatoire)."""
    if r.state != "route":
        return r.x, r.y
    g = Body.__new__(Body)
    for k in Body.__slots__:
        setattr(g, k, getattr(r, k))
    g.info = dict(r.info)
    steps = int(round(T / DT))
    t = t_now
    for _ in range(steps):
        t += DT
        _route_step(g, t)
    return g.x, g.y


BALL_BASE = 20.5           # yards par seconde, bras moyen
ARM_SPEED, ARM_SPEED_REF = 0.07, 84.0      # vitesse du ballon (yards/s) par point de bras autour d'un bras moyen de titulaire : le bras compte surtout en profondeur (_arm_strain), la précision partout


def _ball_speed(qb, depth: str) -> float:
    v = BALL_BASE + 0.11 * (ARM_SPEED_REF - 70.0) + ARM_SPEED * (qb["arm_talent"] - ARM_SPEED_REF)      # même vitesse qu'avant pour un bras moyen de titulaire
    return v * (1.05 if depth == "deep" else 1.0)


# écran du back : (instant du lancer, départ après la fausse protection, points de passage depuis la ligne et le ballon ; le deuxième est l'endroit où il se retourne)
BACK_SCREENS = {"rb_screen": (1.45, 0.45, ((-3.6, 4.0), (-1.4, 8.0))), "slip": (1.45, 0.50, ((-3.4, 2.6), (-1.0, 5.6))), "rb_mid": (1.40, 0.45, ((-3.6, 1.8), (-1.2, 1.0)))}


def _back_screen(b: Body, name: str, los: float, ball_y: float, set_x: float, rng) -> Tuple[float, float]:
    """
    Écran du back : il fait semblant de protéger, se glisse derrière sa ligne et se retourne face au QB un yard derrière la ligne, où qu'il soit parti (les points ne
    dépendent plus de sa place au snap : en I ou en pistol, il recevait à côté ou derrière le QB). Retourne (instant du lancer, recul du QB).
    """
    when, release, pts = BACK_SCREENS.get(name, BACK_SCREENS["rb_screen"])
    if abs(b.y - ball_y) > 7.0 or b.x > los - 2.5:                      # back écarté (empty) : il reçoit de sa place, comme un receveur sur une bulle
        side = 1.0 if b.y >= ball_y else -1.0
        b.route = [(los - 1.4, b.y - side * 1.5), (los - 1.0, b.y - side * 3.0)]
        b.wp, b.settle, b.info["release"], b.info["check"] = 0, True, 0.2, False
        return 1.15, set_x
    if b.x < los - 6.0:                                                  # parti de loin derrière (I, pistol) : il sort plus tôt
        release = max(0.1, release - 0.35)
        if name == "rb_mid":                                             # il arrive lancé, plein axe : on l'arrête plus tôt, sinon il dépasse ses bloqueurs
            pts = tuple((dx - 1.6, dy) for dx, dy in pts)
    side = 1.0 if b.y > ball_y + 0.4 else -1.0 if b.y < ball_y - 0.4 else 1.0 if rng.random() < 0.5 else -1.0
    b.route = [(los + dx, G.clamp(ball_y + side * dy, 2.0, G.FIELD_W - 2.0)) for dx, dy in pts]
    b.wp, b.settle, b.info["release"], b.info["check"] = 0, True, release, True
    return when, set_x - T2.SCREEN_DROP


def _aim(w: World, qb: Body, r: Body, vb: float) -> Tuple[float, float, float]:
    T = r.dist(qb) / vb + 0.15
    px, py = r.x, r.y
    route, settle, seen = r.route, r.settle, _guess(w, qb, r)
    if seen is not None:                                    # sa route n'est pas encore écrite : le QB vise la fin qu'il croit voir
        r.route, r.settle = route + seen[0], settle or seen[1]
    for _ in range(3):
        px, py = _project(r, T, w.t)
        T = math.hypot(px - qb.x, py - qb.y) / vb + 0.15
    r.route, r.settle = route, settle
    return px, G.clamp(py, min(AIM_IN, r.y), max(G.FIELD_W - AIM_IN, r.y)), T


def _hidden(d: Body, r: Body) -> bool:
    """Un défenseur que le QB n'a pas vu (World.unseen), sauf s'il est collé au receveur : celui-là, tout le monde le voit."""
    return bool(d.info.get("unseen")) and d.dist(r) > UNSEEN_FAR


def _window(w: World, qb: Body, r: Body, vb: float, ctx: float, seen: bool = False) -> Tuple[float, float, float, float, Optional[Body]]:
    """Fenêtre de passe (yards) : marge du receveur sur le défenseur qui peut arriver le premier au point de réception. `seen` : telle que le QB la voit."""
    px, py, T = _aim(w, qb, r, vb)
    best, who = 99.0, None
    for d in w.dfn:
        if d.job is not None and d.job.kind == "rush" or seen and _hidden(d, r):
            continue
        react = min(T, max(0.05, d.react + T2.CTX_LAG * ctx))
        fx, fy = d.x + d.vx * react, d.y + d.vy * react
        margin = math.hypot(fx - px, fy - py) - d.vmax * 0.9 * max(0.0, T - react)
        if margin < best:
            best, who = margin, d
    if px < w.los - 3 or py < 0.5 or py > G.FIELD_W - 0.5:
        best -= 3.0
    return best + T2.CTX_WIN * ctx, px, py, T, who


def _space_routes(w: "World", off, concept: PassConcept):
    """Décale les tracés qui mènent deux receveurs au même endroit (route_spacing) ; le premier lu de la progression garde le sien."""
    pools = {"WR": off.wrs, "TE": off.tes, "RB": off.rbs}
    order = [id(pools[pos][i]) for pos, i in concept.reads if i < len(pools.get(pos, ()))]
    bodies = [b for b in w.off if b.state == "route" and b.info.get("route") not in SCREEN_ROUTES]
    bodies.sort(key=lambda b: order.index(id(b.p)) if id(b.p) in order else len(order))
    runners = [{"start": (b.x, b.y), "pts": b.route, "settle": b.settle, "back": b.group == "RB", "route": b.info.get("route", ""),
                "release": b.info.get("release", 0.0)} for b in bodies]
    for b, r in zip(bodies, RS.adjust(runners, w.ball_y, concept.play_action, concept.id in RS.MESH_CONCEPTS)):
        b.route = r["pts"]
        if r.get("mesh"):
            b.info["mesh"] = r["mesh"]


def _boot_side(slots, routes: dict, ball_y: float):
    """
    Côté où le QB sort sur un bootleg ou un sprint out (+1 : vers les y positifs) : celui où finissent le plus de routes de receveurs et de TE ; à égalité,
    à l'opposé du TE (la fausse course va vers lui). Le TE qui part de l'autre côté traverse derrière la ligne vers le QB, celui qui est déjà du bon côté sort
    vers le flat. Vaut aussi en formation miroir. Retourne (côté, routes).
    """
    vote, te = 0, next((s for s in slots if s.label == "Y"), None)
    for s in slots:
        if s.group in ("WR", "TE") and s.label != "Y":
            pts, _ = G.route_points(routes.get(s.label, "hitch"), s.x, s.y, s.side or (1 if s.y >= ball_y else -1))
            if pts and abs(pts[-1][1] - ball_y) > 3.0:
                vote += 1 if pts[-1][1] > ball_y else -1
    te_side = 0 if te is None else 1 if te.y >= ball_y else -1
    side = (1 if vote > 0 else -1) if vote else -te_side or G.BOOT_SIDE
    if te is not None and routes.get("Y") in ("drag", "leak"):
        routes = {**routes, "Y": "leak" if te_side == side else "drag"}
    for s in slots:                                            # le slot resté à l'arrière traverse vers le QB au lieu de s'éloigner de lui
        if s.label in ("SL", "SR", "SL2") and routes.get(s.label) in ("out", "flat") and (1 if s.y >= ball_y else -1) != side:
            routes = {**routes, s.label: "drag"}
    return side, routes


RIDE_ON, RIDE_LAST = 0.45, 1.15        # fausse remise : temps pendant lequel le back court encore vers la ligne sans le ballon, et moment où elle est faite au plus tard


def _passing(rb: Body, qb: Body) -> bool:
    """Le back est-il au contact du QB, ou en train de s'en éloigner ? (l'instant de la fausse remise)"""
    d, last = rb.dist(qb), rb.info.get("ride_gap", 99.0)
    rb.info["ride_gap"] = d
    return d < 1.25 or (d > last and d < 2.6)


def pass_2d(off, dfn, concept: PassConcept, cov: Coverage, blitz: Blitz, off_tag, def_tags, oc_quality: float, dc_quality: float, rng,
            yards_to_goal: int, plan_off: float = 0.0, plan_def: float = 0.0, plan_pressure: float = 0.0, formation: Optional[str] = None,
            press: bool = False, read_bonus: float = 0.0, ball_y: float = G.MID, record: bool = True, down: int = 1,
            to_go: Optional[float] = None, double_rushers=(), double_receivers=(), run_threat: float = 1.0, workload: Optional[dict] = None,
            motion: Optional[str] = None, motion_key: str = "", spots: Optional[dict] = None, start: Optional[dict] = None, routes: Optional[dict] = None,
            show: bool = False, hot: bool = False, rpo: bool = False, strength: Optional[str] = None, matchups: Optional[dict] = None,
            boot_side: Optional[int] = None, known: float = 0.0, baited: float = 0.0, leak: str = "") -> R.PassResult:
    """down / to_go (situation) : sur 3e et 4e essai, les routes qui s'arrêtent se convertissent au-delà de la ligne du 1er essai et le QB
    cherche d'abord un receveur derrière cette ligne (laissés de côté par les bancs d'essai : aucun effet sans to_go)."""
    los = 100.0 - yards_to_goal
    sticks = to_go if (to_go is not None and down >= 3 and to_go <= T2.STICKS_MAX) else None
    if to_go is not None and yards_to_goal <= T2.RZ_GOAL:                 # zone rouge : on vise l'en-but sur tous les essais
        sticks = float(yards_to_goal) if sticks is None else min(sticks, float(yards_to_goal))
    formation = formation or "shotgun"
    depth = concept.depth
    qbp = off.qb
    q = R.QBView(qbp)            # le QB tel qu'il pèse sur la passe (stats et résultat : le joueur lui-même)
    aware = R.read_skill(q, concept.id) - R.disguise(dfn)            # une défense qui maîtrise son appel le déguise mieux
    protect = off_tag == "blitz_beater" or concept.protection == "max"
    pa = concept.play_action
    boot = concept.id in BOOT_CONCEPTS or concept.rollout
    off_slots = G.offense_alignment(off, formation, los, ball_y, spots, flip=G.formation_flip(los, ball_y), strength=strength)
    rushers = _rushers(dfn, blitz)
    # rusher dominant : l'attaque l'aide (double team par un OL libre) ou protège au maximum (RB et TE restent bloquer), comme dans le moteur de ligue (resolve.star_rusher_plan)
    star_plan, star_p = None, None
    chosen = [r for r in rushers if r.id in set(double_rushers or ())]
    if chosen:                                                       # désignés par le joueur : double team (sans OL de reste, RB et TE restent bloquer)
        star_p, star_plan = chosen[0], "help"
        if len(chosen) > max(0, len(off.ol) - len(rushers)):
            protect = True
    elif rushers and off.ol:
        rv_of = lambda p: p.mix(pass_rush_technique=.55, pass_rush_strength=.45)      # noqa: E731
        star_p = max(rushers, key=rv_of)
        ol_avg = sum(o.mix(pass_block_footwork=.5, pass_block_strenght=.5) for o in off.ol) / len(off.ol)
        star_rv = R.rush_value(rv_of(star_p))      # même échelle que le moteur de ligue (resolve.make_pairs)
        star_plan = R.star_rusher_plan(star_rv - ol_avg + cov.pressure + R.dc_points(dc_quality) - R.coach_points(oc_quality)
                                       + plan_pressure - R.Tuning.PRESS_CENTER + FORMATIONS[formation]["pressure"], oc_quality, rng)
        if star_plan == "max":
            protect = True
    def_slots, jobs = G.defense_alignment(dfn, cov.id, rushers, off_slots, los, ball_y, press, matchups)
    G.stance(def_slots, los, motion_key or f"{rng.random()}")
    shown = _show(dfn, rushers, def_slots, los, ball_y) if show else []
    spec = PROT.parse(concept.protection)
    rb_stays = (protect and not (spec and spec.back == "release")) or bool(spec and spec.back == "stay")       # protection personnalisée : le joueur décide du back et du TE
    te_stays = (protect and not (spec and spec.te == "release")) or bool(spec and spec.te == "stay")
    chips = {g for g, job in (("RB", spec.back), ("TE", spec.te)) if job == "chip"} if spec and not boot else set(leak.split()) if not boot else set()          # il bloque d'abord, puis sort dans sa route
    told = {"RB": bool(spec) and (spec.back == "stay" or spec.base == "max"), "TE": bool(spec) and (spec.te == "stay" or spec.base == "max")}          # ordre de rester : il ne sort jamais
    hot = hot and not (spec and spec.base == "custom") and concept.id not in HOT_EXEMPT and not boot
    if hot and not (spec and spec.back == "release"):
        rb_stays = True                                              # blitz montré : le back reste
    protect = rb_stays and te_stays
    w = World(rng, los, ball_y, off_slots, def_slots, jobs, record)
    _mark_show(w, shown)
    _shift(w, dfn, cov.id, rushers, off_slots, press, matchups, start, bool(motion))
    w.motion = PRE.apply(w, motion, dc_quality, motion_key) if motion else None
    _send(w, dfn, blitz)
    w.cov_id = cov.id
    w.protect = protect or rb_stays or te_stays
    w.play = concept.id
    w.green_dog = blitz.id == "green_dog"
    qb = w.body(qbp)
    w.holder = qb
    common = (cov.pressure + R.dc_points(dc_quality) - R.coach_points(oc_quality) + plan_pressure - R.Tuning.PRESS_CENTER
              + FORMATIONS[formation]["pressure"] + (1.5 if def_tags and def_tags[0] == "pass" else 0.0) - (BLITZ_PROTECT_BONUS if protect else 0.0) - (T2.HOT_PICKUP if hot and blitz.id != "none" else 0.0))
    ctx = _receiver_ctx(off, dfn, concept, cov, blitz, off_tag, def_tags, oc_quality, dc_quality, plan_off, plan_def, protect, formation)
    if w.motion and w.motion.get("applied"):                          # la motion : points d'attaque selon le timing, lecture de la couverture par le QB
        mp = MOT.points(w.motion["id"], cov.family, "pass", w.motion["late"], True)
        ctx = {k: v + mp for k, v in ctx.items()}
        read_bonus += MOT.read_effect(w.motion["man_prob"], cov.family, aware)
    if T2.QB_CTX:                                                    # anticipation : un bon QB place le ballon avant que la fenêtre ne s'ouvre (et l'inverse)
        lead = T2.QB_CTX * (0.2 * (q["accuracy"] - R.QB_REF["accuracy"]) + 0.8 * (aware - R.QB_REF["awareness"]))
        ctx = {k: v + lead for k, v in ctx.items()}
    rz = R.Tuning.RZ_PASS * R.red_zone_squeeze(yards_to_goal)          # zone rouge : la défense se resserre (comme le moteur de ligue)
    if rz:
        ctx = {k: v - rz for k, v in ctx.items()}
    if workload and T2.FATIGUE:                                      # receveur déjà très visé : la défense le surveille (même règle que le moteur de ligue)
        for t in off.wrs + off.tes + off.rbs:
            ctx[id(t)] = ctx.get(id(t), 0.0) - T2.FATIGUE * R.TARGET_FATIGUE * max(0.0, workload.get(t.id, 0) - R.TARGET_COMFORT)
    if double_receivers:                                             # receveurs désignés par la défense : bracket (ouverture en moins), les autres un peu plus libres
        qd = max(0.6, min(1.0, 0.6 + 0.4 * (dc_quality - 40.0) / 60.0))
        for t in off.wrs + off.tes + off.rbs:
            ctx[id(t)] = ctx.get(id(t), 0.0) - (R.DOUBLE_BRACKET * qd if t.id in set(double_receivers) else -R.DOUBLE_SPILL * qd)
    given = routes is not None
    called = PRE.called_slots(off_slots, motion, los, ball_y)          # le concept se lit sur l'alignement d'après la motion
    routes = routes or G.concept_routes(concept.id, called)
    boot_side = boot_side or G.BOOT_SIDE                    # un jeu du joueur retourné (côté fort) sort de l'autre côté
    if boot and not given and spots is None and not concept.rollout:          # jeu du playbook : le QB sort du côté où vont les routes (un jeu du joueur est dessiné pour G.BOOT_SIDE)
        boot_side, routes = _boot_side(called, routes, ball_y)
    # --- QB : drop, fausse remise, bootleg
    drop_depth, drop_time = G.DROP[depth]
    set_x = los + (drop_depth if formation == "under_center" else min(drop_depth + 0.5, -5.8 - (0.0 if depth == "short" else 1.0)))
    set_y = ball_y
    fake_until = 0.0
    if pa:
        fake_until = 1.05 if concept.id == "flea_flicker" else 0.65          # flea flicker : la remise au back, puis le ballon revient au QB
        drop_time = max(drop_time, fake_until + 1.0) + T2.PA_EXTRA       # le drop se fait pendant la fausse remise
        set_x = los - 7.0
        if boot:
            set_x, set_y = los - 6.0, ball_y + 7.5 * boot_side
    elif boot:                                                          # sprint out : pas de fausse remise, le QB sort directement vers le côté du bootleg
        set_x, set_y = los - 5.5, ball_y + 7.0 * boot_side
    # --- receveurs et protection
    rb_main = w.body(off.rbs[0]) if off.rbs else None
    book = not given and concept.id in G.CONCEPT_ROUTES                  # jeu du livre : on y applique la règle de l'espacement
    if book and concept.id in RS.MESH_CONCEPTS:
        routes = RS.one_crosser_per_side(routes, [(b.label, b.y, ball_y) for b in w.off if b.group in ("WR", "TE", "RB")])
    hot_b = _hot_route(w, routes, lambda b: next((k for k, t in enumerate(off.wrs + off.tes) if t is b.p), 9)) if hot else None
    for b in w.off:
        if b.group in ("WR", "TE", "RB"):
            name = routes.get(b.label, "hitch")
            if b is hot_b:
                name = "slant" if b.group == "WR" else "stick"
            if ((rb_stays and b is rb_main) or (te_stays and b.group == "TE" and b.label == "Y")) and name not in SCREEN_ROUTES and not (concept.id == "screen" and b is rb_main):          # l'écran est pour lui : il ne reste pas bloquer
                name = "block"
            side = b.side or (1 if b.y >= ball_y else -1)
            if b.label == "FB" and not b.side and rb_main is not None and rb_main.route:          # deux backs : ils ne sortent pas du même côté
                side = -1 if rb_main.route[-1][1] >= b.y else 1
            elif b.group == "RB" and not b.side:
                side = -boot_side if pa else boot_side if boot else (1 if rng.random() < 0.5 else -1)
            chip = G.CHIP_ROUTES.get(name)
            pts, settle = G.route_points(name, b.x, b.y, side, los)
            name = chip or name                                                # une fois sorti, c'est une flat, un hook ou une drag comme les autres
            if sticks is not None and name in STICK_ROUTES and pts:            # 3e essai : la route se pose au-delà de la ligne du 1er essai
                need = los + sticks + T2.STICKS_DEPTH - pts[0][0]
                if 0.0 < need <= 9.0:
                    pts = [(x + need, y) for x, y in pts]
            if b.group == "WR" and name not in SCREEN_ROUTES:                  # profil : le menaceur vertical descend plus loin, le technicien coupe plus court
                deep = T2.WR_DEPTH * R.air_profile(b.p) / (1.0 + R.Tuning.WR_AIR)
                pts = [(b.x + (x - b.x) * deep, y) for x, y in pts]
            elif b.group == "RB" and name == "flat":                          # il sort de côté, sous les linebackers, et ne prend de la profondeur qu'en arrivant dans le flat
                way = 1.0 if side > 0 else -1.0
                pts = [(los + dx, G.clamp(b.y + dy * way, 1.0, G.FIELD_W - 1.0)) for dx, dy in BACK_FLAT]
            elif b.group == "RB" and name == "swing":                          # il s'écarte à plat et prend le ballon lancé, juste derrière la ligne, d'où qu'il soit parti
                way = 1.0 if side > 0 else -1.0
                pts = [(max(b.x, los - 5.5) + dx, G.clamp(b.y + dy * way, 4.0, G.FIELD_W - 4.0)) for dx, dy in BACK_SWING]
            elif b.group == "RB" and name in RB_OUTLETS and not chip:
                pts = [(x + (T2.RB_SHIFT if name != "angle" else ANGLE_SHIFT), y) for x, y in pts]
            if name == "flat" and pts:                                         # il s'arrête avant la touche, tourné vers le QB, qui garde la place de lui lancer le ballon
                settle = True
                pts = [(x, G.clamp(y, min(b.y, FLAT_IN), max(b.y, G.FIELD_W - FLAT_IN))) for x, y in pts]
            pts = [(min(x, 109.0), y) for x, y in pts]                         # zone rouge : les routes s'arrêtent au fond de l'en-but
            short, late = _unlearned(b.p, concept.id) if name != "block" else (1.0, 0.0)
            if short < 1.0:                                       # jeu mal su : route coupée trop court, départ hésitant
                pts = [(b.x + (x - b.x) * short, y) for x, y in pts]
            b.route, b.settle, b.wp = pts, settle, 0
            b.state = "block" if name == "block" else "route"
            b.info["route"] = name
            b.info["release"] = late
            lead = b is rb_main or b.label == "Y"
            if (chip and b.group in ("RB", "TE") and not (pa and b is rb_main) or lead and b.group in chips) and name != "block" and name not in SCREEN_ROUTES and (b.group == "RB" or RSC.attached(b, w.off)):          # écarté de la ligne, un tight end n'a personne à cogner : il part en route
                b.state, b.info["leaves"], b.info["then"] = "block", CHIP_T + late, name
                continue
            if lead and name == "block" and not boot and not pa and not told.get(b.group) and concept.id not in HOT_EXEMPT:          # il reste par prudence : si son défenseur l'a lâché et qu'un autre le bloque, il sort donner une solution courte
                b.info["leaves"], b.info["then"], b.info["if_idle"] = CHIP_T, "checkdown" if b.group == "RB" else "flat", True
            if chip and b.group == "WR":                                     # écarté, il n'a personne à bloquer : il en fait seulement le geste, puis part
                b.info["release"] = CHIP_T + late
            if b.group == "RB" and name != "block":
                b.info["release"] = (0.95 if pa else 0.8) + late           # vérifie la protection (ou fait la fausse course) avant de sortir
                b.info["check"] = True
                if not pa and PR.READS.get(concept.id, ("",))[0] == name:          # le jeu est pour lui : il part au snap, un autre protège
                    b.info["release"], b.info["check"] = 0.15 + late, False
    if book:
        _space_routes(w, off, concept)
    ol = [b for b in w.off if b.group == "OL"]
    rush_b = [d for d in w.dfn if d.job and d.job.kind == "rush"]
    for d in rush_b:
        d.info["rv"] = d.p.mix(pass_rush_technique=.55, pass_rush_strength=.45)
    if T2.RUSH_SHUFFLE and rng.random() < T2.RUSH_SHUFFLE:          # d'une action à l'autre ce n'est pas toujours le même qui gagne : le niveau du front reste, pas son porteur
        values = [d.info["rv"] for d in rush_b]
        rng.shuffle(values)
        for d, v in zip(rush_b, values):
            d.info["rv"] = v
    taken = set()
    slid = []
    base = spec.base if spec else None if boot or dfn.front in CUSTOM_FRONT_SPOTS else DEFAULT_PROTECTION          # sans choix du joueur : trois glissent, deux prennent un homme, le back complète
    plan = PROT.assign(base, ol, rush_b, ball_y, boot_side, spec.side if spec else 0) if base else None
    stunt = None if boot or blitz.extra_rushers else _stunt(w, rush_b, ol, down, to_go)
    if plan is not None:                                    # protection choisie : chaque lineman a son rusher, les autres restent libres (back, TE ou personne)
        for o, d in plan.targets:
            o.info["target"] = d
            taken.add(id(d))
        slid = list(rush_b)
    if plan is None and dfn.front in CUSTOM_FRONT_SPOTS:                     # front du joueur : la ligne coulisse, chacun prend son rusher dans l'ordre (pas de croisement)
        line = sorted((d for d in rush_b if d.group == "DL"), key=lambda d: d.y)[:len(ol)]
        if line:
            picks = min(itertools.combinations(sorted(ol, key=lambda o: o.y), len(line)), key=lambda c: sum(abs(o.y - d.y) for o, d in zip(c, line)))
            for o, d in zip(picks, line):
                o.info["target"] = d
                taken.add(id(d))
            slid = line
    for d in sorted((d for d in rush_b if d not in slid), key=lambda d: (d.group != "DL", abs(d.y - ball_y))):
        free = [o for o in ol if o.info.get("target") is None]
        if not free:
            break
        o = min(free, key=lambda o: abs(o.y - d.y))
        if abs(o.y - d.y) < 4.5 or d.group == "DL":
            o.info["target"] = d
            taken.add(id(d))
    sprint = boot and not pa
    ambush = []                                             # sprint out : le blitz du côté où court le QB, que la protection automatique ne va pas chercher
    if sprint and spec is None and blitz.extra_rushers:
        ambush = [d for d in rush_b if d.group != "DL" and (d.y - ball_y) * boot_side > 1.0]
        for d in ambush:
            for o in ol:
                if o.info.get("target") is d:
                    o.info["target"] = None
                    o.info["blind"] = True
            taken.add(id(d))                                # ni le lineman ni le back : il arrive libre
    if blitz.extra_rushers and not hot:                     # un linebacker ou un défensive back qui vient : le lineman qui doit le prendre ne le voit pas toujours arriver
        for o in ol:
            d = o.info.get("target")
            if d is not None and d.group != "DL" and rng.random() < R.clip((MISS_SHOWN if show else MISS_BLITZ) - MISS_AWARE * (o.attr("awareness") - OL_AWARE), 0.02, 0.85):
                o.info["target"] = None
                o.info["blind"] = True
                w.mark("missed_blitz", player=o.p.id, on=d.p.id)
    for b in [] if boot else [b for b in w.off if b.group == "TE" and b.state == "block" and b.x0 > los - 1.6 and RSC.attached(b, w.off) and (b.info.get("leaves") is None or b.info.get("if_idle"))]:
        if not any(id(d) not in taken and d.dist(b) < EDGE_FREE for d in rush_b):          # personne de libre près de lui : il ne reste pas à regarder
            _edge_block(w, b, ol, common, [w.body(p) for p in (chosen or ([star_p] if star_plan and star_p is not None else []))], oc_quality)
    extra_ol = [o for o in ol if o.info.get("target") is None and not o.info.get("blind")]
    star_ds = [w.body(p) for p in (chosen or ([star_p] if star_plan and star_p is not None else []))]
    star_ds = [d for d in star_ds if d is not None and id(d) in taken]
    star_d = star_ds[0] if star_ds else None
    if star_ds and extra_ol:                                # la ligne glisse vers lui : celui qui reste sans homme est son voisin, pas le lineman du côté opposé
        _slide_to(ol, star_ds)
        extra_ol = [o for o in ol if o.info.get("target") is None]
    for k, o in enumerate(extra_ol):                        # OL sans rusher : aide le duel le plus proche (double-team), ou celui du rusher dominant / désigné
        near = [x for x in ol if x.info.get("target") is not None]
        if star_ds:
            o.info["help"] = min(star_ds, key=lambda x: (sum(e.info.get("help") is x for e in extra_ol), abs(x.y - o.y)))
        elif near:
            o.info["help"] = min(near, key=lambda x: abs(x.y - o.y)).info["target"]
    blockers_extra = [b for b in w.off if b.state == "block" and b.group in ("RB", "TE")]
    unblocked = [d for d in rush_b if id(d) not in taken]
    for b in blockers_extra:
        if b.info.get("edge"):                                  # le tight end a déjà son travail au bord (_edge_block)
            continue
        if unblocked:
            d = min(unblocked, key=lambda d: d.dist(b))
            unblocked.remove(d)
            b.info["target"] = d
            taken.add(id(d))
        elif b.info.get("leaves") is not None and not b.info.get("if_idle"):          # il sort ensuite : en partant, il cogne le rusher du bord, de son côté
            side = b.side or (1.0 if b.route and b.route[-1][1] >= ball_y else -1.0)
            b.info["chips"] = max((d for d in rush_b if d.group == "DL" and (d.y - ball_y) * side > 0.0), key=lambda d: side * d.y, default=None)
        elif star_ds:                                           # personne d'autre à prendre : le RB / TE aide contre le rusher dominant / désigné
            b.info["help"] = star_ds[len(star_ds) - 1]
    surprised = show and blitz.extra_rushers and not hot and rng.random() < R.clip(SURPRISE - 0.015 * (rb_main.attr("awareness") - 75.0), 0.1, 0.9) if rb_main is not None else False
    if surprised:                                           # l'attaque a cru au bluff : le back sort en route sans vérifier la protection
        rb_main.info["check"] = False
    if rb_main is not None and rb_main.info.get("check") and unblocked:      # le RB ramasse le blitzeur libre au lieu de sortir
        d = min(unblocked, key=lambda d: d.dist(rb_main))
        if rng.random() < R.clip(BACK_MISS - BACK_AWARE * (rb_main.attr("awareness") - 75.0), 0.02, 0.5):
            rb_main.info["unseen"] = True                                    # il regarde du mauvais côté : il ne le verra qu'une fois passé, s'il est encore là (_picks_up)
            w.mark("back_missed_blitz", player=rb_main.p.id, on=d.p.id)
        else:
            rb_main.state, rb_main.info["target"] = "block", d
            unblocked.remove(d)
            taken.add(id(d))
    if (unblocked or len(rush_b) >= 7 and len(rush_b) >= len(ol) + len(blockers_extra)) and hot_b is None and not boot and not pa and concept.id not in HOT_EXEMPT and concept.id != "screen":          # ils viennent à plus que l'attaque ne peut en bloquer : derrière, il manque quelqu'un
        cand = _hot_route(w, routes, lambda b: next((k for k, t in enumerate(off.wrs + off.tes) if t is b.p), 9))
        if cand is not None and cand.state == "route" and rng.random() < R.clip(OVERLOAD + 0.015 * (0.6 * aware + 0.4 * cand.attr("awareness") - 75.0), 0.1, 0.95):
            hot_b, name = cand, "slant" if cand.group == "WR" else "stick"
            hot_b.route, hot_b.settle = G.route_points(name, hot_b.x, hot_b.y, hot_b.side or (1 if hot_b.y >= ball_y else -1))
            hot_b.info["route"] = name
            w.mark("hot", player=hot_b.p.id)
    # --- couverture : temps de réaction et retards
    w.long_down = long_down = to_go is not None and down >= 3 and to_go >= LONG_DOWN
    if pa and to_go is not None:                                     # la situation parle aussi : personne ne croit à la course sur 3e et 9
        run_threat *= PA_LONG_3RD if long_down else PA_LONG_2ND if down == 2 and to_go >= 8 else 1.0
    for d in w.dfn:
        job = d.job
        aw = d.attr("awareness")
        d.react = max(0.1, T2.BALL_REACT - 0.005 * (aw - 75.0) + (0.12 if job is not None and job.kind == "man" else 0.0))
        if pa and job is not None and job.kind == "rush" and d.group == "DL":
            d.info["bite"] = (T2.PA_DL_BITE + (0.2 if def_tags and def_tags[0] == "run" else 0.0)) * run_threat       # la défense ne croit à la fausse remise que si la course est une menace
        if job is None or job.kind == "rush":
            continue
        if sprint and job.kind == "zone" and not job.deep:               # rotation naturelle : les zones sous la profondeur glissent vers le côté du sprint
            d.job = job = replace(job, y=G.clamp(job.y + T2.SPRINT_ROTATE * boot_side, 3.0, G.FIELD_W - 3.0))
        if sprint and job.kind == "deep_free" and sum(x.job is not None and x.job.kind == "deep_free" for x in w.dfn) == 1:          # le seul safety du fond suit le QB qui sort : personne d'autre n'aide derrière
            d.job = job = replace(job, y=G.clamp(job.y + T2.SPRINT_FREE * boot_side, 3.0, G.FIELD_W - 3.0))
        if long_down and job.kind == "zone" and not job.deep and not job.match:          # 3e et long : il laisse la passe courte et se pose à la ligne du 1er essai, d'autant mieux qu'il connaît la situation
            line = los + min(float(to_go), ZONE_STICKS_MAX) - ZONE_STICKS_UNDER
            if line > job.x:
                d.job = job = replace(job, x=job.x + (line - job.x) * R.clip(ZONE_STICKS + 0.012 * (aw - 75.0), 0.3, 1.0))
        if job.kind == "man":
            r = w.body(job.target)
            rr = 0.6 * SELL_RR + r.p.mix(speed=.25, agility=.15) * 0.4 if r is not None else 70.0          # coller à lui en ligne droite : la vitesse ; le route running se paie à la cassure (_sold)
            rr = R.receiver_value(r.p if r is not None else None, rr)
            ms = R.coverage_value(d.p, d.p.mix(man_coverage=.6, speed=.2, awareness=.2))         # même poids de la qualité du défenseur que le moteur abstrait
            lag = T2.MAN_LAG + T2.MAN_SLOPE * (rr - ms) + T2.CTX_LAG * ctx.get(id(job.target), 0.0)
            if (press and d.group == "CB" or job.press) and r is not None:            # jam à la ligne : le receveur perd du temps... ou passe et laisse son homme derrière
                jam = d.p.mix(man_coverage=.4, strength=.4, speed=.2) - r.p.mix(route__running=.5, speed=.3, size=.2)
                if rng.random() < logistic((jam + JAM_EDGE) / 10.0):
                    r.info["release"] = max(r.info["release"], R.clip(JAM_WON + JAM_HOLD * (d.attr("strength") - r.p["size"] - JAM_EVEN), *JAM_SPAN) + 0.2 * rng.random())          # fort face à un petit gabarit, il le retient
                    r.info["jam"] = 1.0 if rng.random() < 0.6 else -1.0          # dévié vers la touche le plus souvent
                    lag -= 0.15
                else:
                    r.info["release"] = max(r.info["release"], 0.12)
                    lag += JAM_LOST
                    d.info["beaten"] = True
            d.info["lag"] = max(0.05, min(0.95, lag))
        else:
            zs = d.p.mix(zone_coverage=.55, awareness=.25, speed=.2)
            d.info["zreact"] = max(0.1, T2.ZONE_REACT - 0.006 * (zs - 75.0) - 0.006 * (R.coverage_value(d.p, zs) - zs))
        if pa and d.group in ("LB",) or (pa and d.group == "S" and d.x < los + 8.5):     # les linebackers mordent à la fausse course
            carrier = off.rbs[0] if off.rbs else None
            pa_pts = 0.9 + 0.1 * ((carrier.mix(speed=.3, vision=.4, trucking=.3) if carrier else 70.0) - 80.0) + FORMATIONS[formation]["play_action"]
            tag_run = def_tags and def_tags[0] == "run"
            d.info["bite"] = max(0.0, min(BITE_MAX, BITE + 0.05 * pa_pts - 0.012 * (aw - 75.0) + (0.35 if tag_run else 0.0))) * run_threat
    _recognized(w, known, baited)
    if plan is not None and plan.edge is not None and concept.protection == "naked":     # naked boot : personne ne le bloque, la fausse course le retient
        plan.edge.info["bite"] = max(plan.edge.info.get("bite", 0.0), (T2.PA_DL_BITE + (0.2 if def_tags and def_tags[0] == "run" else 0.0)) * run_threat)
    # --- progression
    p_read = R.clip(R.read_probability(aware, dc_quality, oc_quality, read_bonus) + READ_AWARE * (aware - 78.0), 0.2, 0.98)
    if sprint:
        p_read = min(0.98, p_read + T2.SPRINT_READ)
    read_ok = rng.random() < p_read
    key_ok = read_ok or rng.random() < KEY_SEEN                            # lire un seul défenseur est plus simple que reconnaître la couverture
    flags: List[str] = []
    noise_sd = (T2.OPEN_NOISE if read_ok else T2.MISREAD_NOISE) + SEES * max(0.0, 90.0 - aware)          # ce qu'il voit de la fenêtre, plus ou moins juste
    blind = R.clip(UNSEEN * (UNSEEN_FROM - aware), 0.0, UNSEEN_MAX)                  # la mauvaise décision : un défenseur de zone qu'il n'a pas vu glisser dans la fenêtre
    if blind > 0.0:
        for d in w.dfn:
            if d.group in ("LB", "S") and d.job is not None and d.job.kind in ("zone", "deep_free") and rng.random() < blind:
                d.info["unseen"] = True
    skill_mean = sum(_open_skill(t, depth) for t in off.wrs + off.tes + off.rbs) / max(1, len(off.wrs + off.tes + off.rbs))
    max_reads = 1 + (aware >= 60) + (aware >= 75) + (aware >= 88)
    if protect:
        max_reads = min(max_reads, 2)
    bumps = [b for b in w.off if b.group == "TE" and b.state == "block" and b.info.get("chips") is not None]          # le tight end cogne et sort tout de suite : il garde sa place dans la progression
    for b in bumps:
        b.state = "route"
    plan_order = _progression(w, off, concept, rng, boot_side if boot else 0.0)
    order = [t for t in plan_order if w.body(t) is not None and w.body(t).state == "route"]
    if sprint:                                                       # il ne lit que son côté : les tracés qui finissent de l'autre ne sont plus des cibles
        order = [t for t in order if not w.body(t).route or (w.body(t).route[-1][1] - ball_y) * boot_side > -2.0] or order
    feared, fear = R.shutdown_corner(dfn)                            # le corner qu'on évite : le coordinateur commence la progression ailleurs, le QB exige plus face à lui
    lock = w.body(feared) if fear > 0.0 else None
    locked = _shadowed(w, lock) if lock is not None else None
    if locked is not None and R.coach_avoids(fear, oc_quality, rng):
        far = [t for t in order if t is not locked.p]
        k = next((n for n, t in enumerate(far) if w.body(t).info.get("route") == "checkdown"), len(far))
        order = far[:k] + [t for t in order if t is locked.p] + far[k:]
    hunted = _hunted_end(w, order, oc_quality, rng) if not sprint and not concept.id.endswith("screen") and not concept.read_labels else None
    if hunted is not None:                                            # le duel que le coordinateur est allé chercher : le QB commence par lui
        order = [hunted] + [t for t in order if t is not hunted]
    if sticks is not None:                                            # 3e essai : d'abord les routes qui passent la ligne du 1er essai, les autres servent de sortie
        order.sort(key=lambda t: max([x for x, _ in w.body(t).route] or [0.0]) < los + sticks - 0.5)
    if hot_b is not None and hot_b.state == "route":                  # la route chaude se lit d'abord, puis la progression normale
        order = [hot_b.p] + [t for t in order if t is not hot_b.p]          # elle coûte une lecture
    _jumpers(w, order, known)
    order = order[:max(1, max_reads)] or [t for t in off.wrs + off.tes + off.rbs][:1]
    for b in bumps:
        b.state = "block"
    outlet = [b.p for b in w.off if b is rb_main and b.state == "block" and b.info.get("leaves") is not None and not b.info.get("if_idle")]
    if outlet:                                   # celui qui bloque puis sort est sa sortie : le QB y revient en dernier
        order = order[:max(1, max_reads - 1)] + outlet[-1:]
    if "happy_feet" in q.traits and len(order) > 1:
        order = order[:-1]
    fav = R.favorite_of(off) if "favorite" in q.traits else None
    w.fav = fav
    screen_own = [bd for bd in w.off if bd.info.get("route") in SCREEN_ROUTES and bd.state == "route"]
    screen_name = next((n for n in routes.values() if n in SCREEN_ROUTES), None)
    if screen_name and not screen_own and concept.id != "screen":     # personnel sans le receveur prévu (pas de slot) : le receveur disponible prend la route d'écran
        cand = next((w.body(t) for t in R._targets(off, concept) if w.body(t) is not None and w.body(t).state == "route"), None)
        if cand is not None:
            side = cand.side or (1 if cand.y >= ball_y else -1)
            cand.route, cand.settle = G.route_points(screen_name, cand.x, cand.y, side)
            cand.wp, cand.info["route"], cand.info["release"], cand.info["check"] = 0, screen_name, 0.35, False
            screen_own = [cand]
    screen = concept.id == "screen" or bool(screen_own)     # tout écran (bulle, tunnel, slip, milieu) se joue comme un écran : un seul receveur visé
    screen_b = None
    if screen_own and concept.id != "screen":                # la géométrie du concept donne déjà la route d'écran : les autres routes sont des leurres
        tg = [t for t in R._targets(off, concept) if w.body(t) in screen_own]
        screen_b = w.body(tg[0]) if tg else screen_own[0]
        order = [screen_b.p]
        drop_time = 1.3 if screen_name == "tunnel" else 0.6                  # tunnel : le temps que la ligne sorte devant lui
        if screen_b.group == "RB":
            drop_time, set_x = _back_screen(screen_b, screen_name, los, ball_y, set_x, rng)
        for b in w.off:
            if b.group == "WR" and b is not screen_b and b not in screen_own and abs(b.y - screen_b.y) < 14:     # receveurs du côté de l'écran : ils bloquent
                b.state, b.info["screen_from"] = "screen", 0.15 if screen_name == "bubble" else 0.4
    elif screen:                                               # écran : un seul receveur (RB, sinon bulle d'un receveur), les OL lâchent leurs blocs
        first = next((t for t in R._targets(off, concept) if w.body(t) is not None and w.body(t).group != "OL"), None) or (off.rbs or off.wrs)[0]
        screen_b = w.body(first)
        side = screen_b.side or (1 if screen_b.y >= ball_y else -1)
        name = "rb_screen" if screen_b.group == "RB" else "bubble"
        screen_b.route, screen_b.settle = G.route_points(name, screen_b.x, screen_b.y, side)
        screen_b.wp, screen_b.state, screen_b.info["release"], screen_b.info["check"] = 0, "route", 0.35, False
        screen_b.info["route"] = name
        order = [first]
        drop_time = 1.15
        if name == "rb_screen":
            drop_time, set_x = _back_screen(screen_b, name, los, ball_y, set_x, rng)
        for b in w.off:
            if b.group == "WR" and b is not screen_b and abs(b.y - screen_b.y) < 14:     # receveurs du côté de l'écran : ils bloquent
                b.state, b.info["screen_from"] = "screen", 0.4
    vb = _ball_speed(q, depth)
    if screen:
        vb *= 1.0 if screen_b.info.get("route") == "bubble" else T2.SCREEN_TOUCH                                   # une balle posée, pas une flèche : le receveur l'attend déjà (sauf la bulle, tendue : elle doit arriver avant les défenseurs)
    release_at = T2.SCREEN_RELEASE_BACK if screen and screen_b.group == "RB" else (0.7 if formation != "under_center" else 0.95) if screen_name == "tunnel" else T2.SCREEN_RELEASE
    acc_mix = R.throw_skill(q, depth)
    pressured = False
    reads: List[Dict] = []
    i_read, next_read = 0, None
    best = None                                              # (perceived, target body, window, px, py, T, defender, index)
    outcome = None
    target_b = None
    sacker = None
    rush_matchups = []
    for o in ol + blockers_extra:
        t = o.info.get("target")
        if t is not None:
            rv = t.p.mix(pass_rush_technique=.55, pass_rush_strength=.45)
            bv = o.p.mix(pass_block_footwork=.5, pass_block_strenght=.5) if o.group == "OL" else R.help_block_value(o.p)
            rush_matchups.append((o, t, rv - bv + common))
    for d in unblocked:
        rush_matchups.append((None, d, d.p.mix(pass_rush_technique=.55, pass_rush_strength=.45) - R.Tuning.UNBLOCKED_VALUE + common))
    for d in w.dfn:                                              # blitz montré puis abandonné : encore un peu en retard une fois en couverture
        if "bail" in d.info:
            d.info["zreact"] = d.info.get("zreact", 0.3) + T2.SHOW_LATE
            d.info["lag"] = min(0.95, d.info.get("lag", 0.3) + T2.SHOW_LATE)
    for d in rush_b:
        if d.group != "DL":
            d.info["bite"] = max(d.info.get("bite", 0.0), T2.SHOW_DELAY if d.info.get("shown") else T2.BLITZ_DELAY)        # un blitzeur part de plus loin : il déclenche après le snap
    # ------------------------------------------------------------------ boucle avant le lancer
    rides = rb_main is not None and (pa and concept.id != "flea_flicker" or rpo)      # le back fait vraiment la course : il passe au contact du QB, puis continue vers la ligne comme s'il avait le ballon
    ride_side = -boot_side if pa else (1 if rb_main is not None and rb_main.y <= ball_y else -1)
    first_read, hot_done = drop_time - (0.25 if formation != "under_center" and not pa else 0.0), False
    faked = False
    away_at = 0.0
    keyed, sold, held, trusted = False, None, None, None
    slow = R.clip(1.0 + 0.02 * (80.0 - aware), 0.6, 1.5)          # il passe d'un receveur à l'autre plus ou moins vite
    looked = None                                            # moment où il a posé les yeux sur le receveur qu'il regarde
    early = max(0.0, min(2.5, T2.EARLY + T2.EARLY_AWARE * (aware - 75.0)))
    while w.t < 7.0:
        w.t += DT
        t = w.t
        # QB
        if pa and t < fake_until:
            qb.steer(los - 3.0, ball_y - 0.8 * boot_side, factor=0.6)
            if rb_main is not None and not rides:
                rb_main.steer(los - 1.5, ball_y - 2.0 * boot_side, factor=0.8, arrive=False)
                if t >= fake_until - 0.2 and not faked:                  # trace : l'instant de la fausse remise (animation)
                    faked = True
                    w.mark("fake", player=rb_main.p.id)
        else:
            threat = _nearest_free_rusher(w, qb)
            if threat is not None and qb.dist(threat) < 4.0 and next_read is not None:
                ux, uy = _unit(qb.x - threat.x, qb.y - threat.y)
                qb.steer(min(qb.x + ux * 2.0, los - 1.5), G.clamp(qb.y + uy * 2.0, 2.0, G.FIELD_W - 2.0), factor=0.55)
            else:
                qb.steer(set_x, set_y, factor=0.9 if not boot else 1.0)
        if rides and rb_main.pair is None:
            if not faked and (t >= RIDE_LAST or t >= 0.35 and _passing(rb_main, qb)):
                faked = True
                w.mark("fake", player=rb_main.p.id)
                rb_main.info["ride_until"] = t + RIDE_ON
            if not faked or t < rb_main.info["ride_until"]:
                near = max(0.0, min(1.0, (los - 1.5 - rb_main.x) / 4.0))                     # avant le QB : sur lui ; après : dans le trou
                aim = (los - 1.0, ball_y + 1.6 * ride_side) if faked else (min(los - 1.5, max(rb_main.x + 1.5, qb.x + 0.6)), qb.y + 0.75 * ride_side)
                rb_main.steer(*aim, factor=0.75 + 0.1 * near, arrive=False)
            else:
                rides = False
        if next_read is None and t >= drop_time - (0.25 if formation != "under_center" and not pa else 0.0):
            next_read = t
        if hot_b is not None and not hot_done and t >= T2.HOT_TIME:     # route chaude : un coup d'oeil rapide, puis retour à la progression
            hot_done, next_read = True, t
        if rb_main is not None and rb_main.info.get("check") and not screen and not rides and _picks_up(w, rb_main, qb, t) and any(x is not rb_main.p for x in order[i_read:]):
            order = [x for k, x in enumerate(order) if k < i_read or x is not rb_main.p]          # il bloque : ce n'est plus une cible
        if stunt is not None and t >= stunt[2]:                           # les deux rushers se sont croisés : les linemen échangent leurs hommes, ou suivent les leurs et se gênent
            a, b2, _ = stunt
            stunt = None
            if len(a) == 2 and rng.random() < R.clip(0.62 + 0.012 * ((a[0].p["awareness"] + a[1].p["awareness"]) / 2.0 - 78.0), 0.25, 0.92):
                for o, d in zip(a, reversed(b2)):
                    if o.pair is None and d.pair is None:
                        o.info["target"] = d
        for b in blockers_extra:
            if b.info.get("leaves") is not None and t >= b.info["leaves"] and not screen and _slips_out(w, b, t):
                rank = {id(x): k for k, x in enumerate(plan_order)}          # il reprend sa place dans la progression, parmi les lectures qui restent
                if any(d.info.get("dog") is b for d in w.dfn) and rng.random() < R.clip(VACATED + 0.015 * (aware - 75.0), 0.1, 0.95):          # son défenseur l'a lâché pour rusher : le QB qui l'a vu partir regarde tout de suite derrière lui
                    order = order[:i_read] + [b.p] + [x for x in order[i_read:] if x is not b.p]
                    b.info["vacated"] = True                                     # il n'attend pas la fin de sa route : personne ne le couvre
                    if next_read is not None:
                        next_read = min(next_read, t + 0.1)
                    continue
                if b.p in order[i_read:] or b in bumps:                          # le tight end est déjà à sa place, ou hors des lectures de ce QB
                    continue
                left = [x for x in order[i_read:] if x is not b.p]
                at = next((k for k, x in enumerate(left) if rank.get(id(b.p), 99) < rank.get(id(x), 99)), len(left))
                order = order[:i_read] + left[:at] + [b.p] + left[at:]
        # receveurs et bloqueurs
        for b in w.off:
            if b is qb or b.pair is not None:
                continue
            if b.state == "route":
                if b is rb_main and (rides or pa and t < fake_until):
                    continue
                _option_read(w, b); _route_step(b, t)
            elif b.state == "screen":
                if t >= b.info.get("screen_from", 0.0):
                    _screen_lead(w, b, screen_b, skip=rush_b)              # les rushers sont laissés passer : on bloque devant l'écran
                else:
                    b.hold(0.5)
            elif b.group == "OL" or b.state == "block" and not (b is rb_main and rides):
                _pass_block_move(w, b, qb, los)
        if screen and t >= release_at and not w.flags_screen:      # trois OL laissent passer les rushers et sortent bloquer devant ; les autres tiennent encore
            w.flags_screen = True
            spot = screen_b.route[-1]
            inner = screen_b.info.get("route") in ("slip", "rb_mid")      # écran court, au milieu des linebackers : un bloqueur de moins, et ils le voient plus vite
            for o in sorted(ol, key=lambda o: abs(o.y - spot[1]))[:T2.SCREEN_CONVOY - inner]:
                if o.pair is not None and o.pair.b is o:
                    w.release(o.pair, "d", (qb.x, qb.y))
                elif o.pair is not None:
                    o.pair.help = max(0, o.pair.help - 1)
                    o.pair = None
                o.state, o.stun, o.info["screen_from"] = "screen", 0.0, t + 0.2
                o.info.pop("beaten", None)
                o.info.pop("help", None)
            for d in w.dfn:                                       # la défense lit la ligne qui sort : ceux qui étaient en couverture près de là y courent
                if d.job is not None and d.job.kind != "rush" and d.dist_to(*spot) < 13.0 and d.group in ("LB", "S", "CB"):
                    d.info["screen_read"] = t + max(0.1, T2.SCREEN_READ - 0.2 * inner - 0.012 * (d.attr("awareness") - 75.0) - 0.012 * _screen_help(ctx, screen_b) + rng.gauss(0.0, 0.12))
        # défense
        for d in w.dfn:
            if d.pair is not None:
                continue
            if t >= d.info.get("screen_read", 99.0):
                d.steer(screen_b.route[-1][0] + 1.0, screen_b.route[-1][1], factor=0.85, arrive=False)
                continue
            _cover_step(w, d, qb, t, los)
        if 0.4 < t < 2.2:
            _banjo(w, los)
        _update_pairs(w, (qb.x, qb.y), None, ball_y)
        _new_pass_blocks(w, common)
        if screen:                                           # les bloqueurs de l'écran ne reprennent pas les rushers laissés passer
            _new_blocks(w, screen_b, "run", 0.0, False, states=("screen",), skip=rush_b)
        for b in w.off:
            if b.state == "route":
                b.hist.append((b.x, b.y))
        w.frame()
        # pression, sack
        threat = _nearest_free_rusher(w, qb)
        if threat is not None and qb.dist(threat) < T2.PRESS_R and not pressured:
            pressured, w.threat = True, threat
            flags.append("pressure")
            max_after = 1 + (aware >= 88)
            left = threat.info.get("dog")                                    # celui qui arrive a lâché son homme : le QB qui le voit regarde là d'où il vient
            if left is not None and left.state == "route" and left.p in order[i_read + 1:] and rng.random() < R.clip(VACATED + 0.015 * (aware - 75.0), 0.1, 0.95):
                order = order[:i_read] + [left.p] + [x for x in order[i_read:] if x is not left.p]
            if boot:                                                         # sur le bootleg, pressé, il ne cherche plus que ce qui est devant lui, du côté où il court, le plus proche d'abord
                rest = [p for p in order[i_read:] if (w.body(p).y - ball_y) * boot_side > 0.0]
                order = order[:i_read] + (sorted(rest, key=lambda p: w.body(p).dist(qb)) or order[i_read:])
            order = order[:min(len(order), i_read + max_after)]
            if next_read is not None:
                next_read = min(next_read, t + 0.2)
        reach = closest_approach(threat, qb) if threat is not None else 99.0
        if reach < T2.SACK_REACH and (reach < CONTACT or threat.info.get("lunge", 0.0) <= t):
            mob = q.mix(agility=.6, speed=.4)
            hit = threat.p.mix(tackle=.4, speed=.3, pass_rush_technique=.3)
            lunge = 0.0 if reach < CONTACT else T2.SACK_LUNGE                # bras tendu / plongeon : moins sûr
            threat.info["lunge"] = t + 0.6
            on_move = T2.SACK_BOOT if boot else T2.SACK_PA if pa else 0.0     # QB en mouvement (bootleg) / drop après la fausse remise
            if rng.random() < logistic(T2.SACK_BIAS + lunge + on_move + (hit - mob) / T2.SACK_SCALE - T2.SACK_MOB * (mob - 65.0)) * (R.CHECK_SACK if "checkdown" in q.traits else 1.0):
                away = R.clip(T2.AWAY_BASE + T2.AWAY_AWARE * (aware - 75.0) + T2.AWAY_DOMINANT * max(0.0, hit - mob - T2.AWAY_FROM), 0.0, 0.5)
                if rng.random() < away:
                    outcome = "throwaway"
                    break
                outcome, sacker = "sack", threat
                w.threat = threat
                break
            threat.stun = 0.9
            w.mark("escape", player=qbp.id)
        if outcome == "throw":
            if t >= away_at:
                break
            continue
        # lectures
        if next_read is not None and looked is None:
            looked = t
        if next_read is not None and t >= next_read and i_read < len(order):
            r = w.body(order[i_read])
            if r.state in ("block", "help"):                                    # sa sortie n'est pas encore partie : il l'attend un instant, pas sous la pression
                if pressured or t > CHIP_LATE + 0.4:
                    i_read += 1
                else:
                    next_read = t + DT
                continue
            win, px, py, T, d_near = _window(w, qb, r, vb, ctx.get(id(order[i_read]), 0.0), seen=True)
            chased = threat is not None and qb.dist(threat) < 3.2
            bubble = screen and r.info.get("route") == "bubble" and t >= BUBBLE_AT and px > qb.x + 2.2                    # une bulle part tout de suite : c'est la vitesse du ballon qui bat les défenseurs
            if screen and not bubble and t < T2.SCREEN_WAIT and (px < qb.x + T2.BACKWARD or not chased) and (px < qb.x + T2.SCREEN_AHEAD or r.dist_to(*r.route[-1]) > 3.5):      # l'écran n'est pas encore en place : il recule encore un peu et attend
                next_read = t + DT
            elif not screen and r is not hot_b and not r.info.get("vacated") and not pressured and t < T2.WAIT_MAX and (t - looked < T2.WAIT_ROUTE + (FAKE_WAIT if r.info.get("route") in FAKES else 0.0) or r.info.get("mesh") is not None) and (not PR.ready(r, t, early) or r.group == "RB" and px < qb.x + T2.BACKWARD + 0.5 or boot and (py - ball_y) * boot_side < 0.0):       # sa route n'a pas encore cassé : il garde les yeux sur lui et attend
                next_read = t + DT
        if next_read is not None and t >= next_read and i_read == 0 and not keyed and not screen and not pressured:       # la clé : un défenseur pris entre deux routes
            keyed = True
            pair = PR.key_pair(concept.id, w.off, r)
            seen = _key_defender(w, qb, pair, vb, concept.id, off.star) if pair is not None else None
            if seen is not None:
                key, goes = seen                                                # goes : 0 il prend la première route, 1 la seconde
                pick = pair[1 - goes] if key_ok else pair[goes]
                trusted = pick                                                  # il a vu la clé partir : il lance au rythme du jeu sans attendre une fenêtre grande ouverte
                sold, held = (None, pair[goes].p) if key_ok else (pick, None)
                w.mark("key", player=key.p.id, on=pair[goes].p.id, to=pick.p.id, ok=key_ok)
                order = [pick.p] + [x.p for x in pair if x is not pick] + [x for x in order if x is not pair[0].p and x is not pair[1].p]
                if pick is not r:                                              # il change de receveur dans le même mouvement
                    r = pick
                    if not PR.ready(r, t, early) and t < T2.WAIT_MAX:
                        next_read = t + DT
                        continue
                    win, px, py, T, d_near = _window(w, qb, r, vb, ctx.get(id(r.p), 0.0), seen=True)
        if next_read is not None and t >= next_read and i_read < len(order):
            looked = t
            perceived = win + rng.gauss(0.0, noise_sd)
            if not screen:                                                      # un linebacker sur la trajectoire : il le voit s'il lit bien
                perceived -= LANE_COST * max(0.0, LANE_R - _lane(w, qb, px, py, T, r)) * (1.0 if read_ok else 0.0)
            if boot and (py - ball_y) * boot_side < 0.0:                          # à travers son corps, en courant de l'autre côté : le lancer qu'on n'apprend à personne
                perceived -= 8.0
            if r.info.get("route") in FAKES and not PR.ready(r, t, early) and not (r is hot_b):          # il n'a pas fini sa feinte : on ne lance pas sur la fausse cassure
                perceived -= FAKE_EARLY
            if r.p is held:                                                     # la clé est sur lui : il l'a vu, il ne lance pas là
                perceived -= KEY_HELD
            if r is sold:                                                       # il a mal lu sa clé : il croit cette route ouverte
                perceived += T2.KEY_FOOLED
            if r.p is fav:
                perceived += R.FAV_READ
            if not screen:                                                      # il fait plus confiance à ses meilleurs receveurs, moins aux autres
                perceived += R.clip(STAR_TRUST * (_open_skill(r.p, depth) - skill_mean + (STAR_ROLE if r.p.id == off.star else 0.0)), -STAR_TRUST_MAX, STAR_TRUST_MAX)
            if pressured and "checkdown" in q.traits and px - los > T2.DEEP_FROM:
                perceived -= 3.0
            if sticks is not None and not screen:                               # 3e essai : derrière la ligne du 1er essai d'abord
                perceived += T2.STICKS_READ if px - los >= sticks else -T2.STICKS_READ
            if px < qb.x + T2.BACKWARD:                                       # le receveur est à côté ou derrière lui : on ne lance pas vers l'arrière
                perceived -= T2.BACKWARD_PENALTY
            if px - los > T2.MAX_AIR + ARM_RANGE * (q["arm_talent"] - R.QB_REF["arm_talent"]):                                         # trop loin pour ce lancer : il attend ou regarde ailleurs
                perceived -= T2.FAR_PENALTY
            thr = T2.THR_BASE - T2.THR_ACC * (q["accuracy"] - 80.0) - T2.THR_STEP * i_read - (99.0 if screen else 0.0)
            if px - los > T2.DEEP_FROM:                                        # le long ballon ne part que sur un receveur nettement détaché
                thr += T2.THR_DEEP
            if r is hot_b:
                thr -= T2.HOT_THR
            if lock is not None and (r is locked or d_near is lock):
                thr += FEAR_THR * R.respect(fear, aware)
            if r is trusted and win > -KEY_DARE:
                thr -= KEY_TRUST
            if "gunslinger" in q.traits:
                thr -= R.GUN_THRESHOLD
            if pressured and "checkdown" in q.traits and px - los < 8.0:          # sous pression : la sortie courte, tout de suite
                thr -= 1.5
            reads.append({"read": i_read + 1, "target": r.p.id, "name": r.p.name, "position": r.p.position, "open": round(perceived, 1)})
            if best is None or perceived > best[0]:
                best = (perceived, r, win, px, py, T, d_near, len(reads) - 1)
            if perceived >= thr:
                reads[-1]["thrown"] = True
                target_b, outcome = r, "throw"
                if screen:
                    break
                away_at = t + T2.WINDUP + (0.0 if read_ok else HESITATE) * (0.4 if pressured else 1.0)          # il a décidé : le temps d'armer le bras, il est encore à la merci du rush
                continue
            i_read += 1
            next_read = t + slow * T2.READ_DT * (0.7 if pressured else 1.0)
            if hot_b is not None and r is hot_b and not pressured:
                next_read = max(next_read, first_read)
        imminent = threat is not None and qb.dist(threat) < 1.8
        if (next_read is not None and i_read >= len(order)) or (imminent and next_read is not None):
            if pressured and rng.random() < T2.THROWAWAY:
                outcome = "throwaway"
                break
            escape = _escape_lane(w, qb) if not boot or pressured else None
            run_p = T2.SCRAMBLE_BASE + T2.SCRAMBLE_SPEED * (q["speed"] - 75)
            if "happy_feet" in q.traits:
                run_p += R.HAPPY_SCRAMBLE
            if any("spin" in d.p.traits for d in w.dfn if d.job is not None and d.job.kind == "rush"):
                run_p += R.SPIN_SCRAMBLE
            if not pressured:                                     # poche propre mais personne d'ouvert : seuls les QB mobiles y pensent
                run_p = (run_p - 0.10) * 0.5 if best is not None and best[0] < T2.SCRAMBLE_WIN else 0.0
            if escape is not None and rng.random() < R.clip(run_p, 0.0, 0.75):
                qb.y += 0.4 * escape
                outcome = "scramble"
                break
            if sprint and best is not None and best[0] < KEEP_WIN and qb.x > los - KEEP_FROM and _edge_clear(w, qb) and rng.random() < R.clip(KEEP_RUN + KEEP_LEGS * (q.mix(speed=.6, agility=.4) - 70.0), 0.1, 0.9):
                outcome = "scramble"                                            # il est déjà dehors, en course, et le couloir est vide : il garde le ballon
                break
            if best is not None and not pressured and best[0] < T2.FORCE_MIN and \
                    rng.random() < R.clip(T2.SAFE_AWAY + 0.01 * (aware - 75.0), 0.05, 0.9):
                outcome = "throwaway"                                           # poche propre, personne d'ouvert : il ne force pas
                break
            if best is not None and boot and pressured and (best[4] - ball_y) * boot_side < 0.0:
                outcome = "throwaway"                                           # personne de son côté : il jette le ballon en touche plutôt que de lancer à travers le terrain
                break
            if best is not None and (not imminent or best[0] > -2.5):
                target_b, outcome = best[1], "throw"
                reads[best[7]]["thrown"] = True
                reads[best[7]]["forced"] = True
                flags.append("forced_throw")
                if screen or imminent:
                    break
                away_at = t + T2.WINDUP
                continue
            if not imminent:
                i_read = len(order)
    if outcome is None:
        outcome = "throwaway"
    duels = sorted(({"offense": o.p.name if o is not None else None, "defense": d.p.name, "edge": round(e, 1)} for o, d, e in rush_matchups),
                   key=lambda x: -x["edge"])
    matchups = {"engine": "2d", "protection": round(R._avg(o.p.mix(pass_block_footwork=.5, pass_block_strenght=.5) for o in ol), 1),
                "rush": round(R._avg(d.p.mix(pass_rush_technique=.55, pass_rush_strength=.45) for d in rush_b), 1),
                "duels": (duels + [{"offense": None, "defense": None, "edge": 0.0}] * 2)[:2], "time_to_decision": round(w.t, 1)}
    if outcome == "sack":
        w.mark("sack", player=sacker.p.id)
        yards = int(round(min(qb.x, los) - los)) or -1
        res = R.PassResult("sack", min(-1, yards), qbp, defender=sacker.p, flags=flags, matchups=matchups, reads=reads,
                           fumble_lost=rng.random() < T2.SACK_FUMBLE)
        end_y = qb.y
        if res.fumble_lost:
            at = los + res.yards
            res.fumble = _lost_ball(w, qb, sacker, at)
            if res.fumble.kept:
                res.fumble_lost = False
                if at > 0:                                   # dans son en-but : safety de toute façon
                    res.yards = min(-1, int(res.fumble.x - los))
            if w.rec.on and at > 0:
                _show_fall(w, qb)
                _show_fumble(w, qb, sacker, res.fumble)
        return _finish(res, w, qb, end_y)
    if outcome == "throwaway":
        w.mark("throwaway", player=qbp.id)
        side = 1 if qb.y > G.MID else -1
        _fly(w, qb, qb.x + 8.0, G.FIELD_W + 2.0 if side > 0 else -2.0, vb, None)
        res = R.PassResult("throwaway", 0, qbp, flags=flags + ["throw_away"], reads=reads, matchups=matchups)
        return _finish(res, w, qb)
    if outcome == "scramble":
        flags.append("scramble")
        w.mark("scramble", player=qbp.id)
        qb.state = "carrier"
        for d in w.dfn:
            if d.job is not None and d.job.kind != "rush" and d.pair is None:
                d.info["late"] = w.t + (T2.SCRAMBLE_SEEN_MAN if d.job.kind == "man" else T2.SCRAMBLE_SEEN_ZONE) * R.clip(1.0 - 0.012 * (d.attr("awareness") - 75.0), 0.6, 1.4)
        tackler, how = _carry(w, qb, 0.0, flags, w.t + 8.0, slide_after=max(4.0, w.los + T2.SCRAMBLE_SLIDE - qb.x))
        yards = int(round(min(qb.x, 100.0) - los)) if how != "touchdown" else int(100 - los)
        if yards < 0:                                                 # rattrapé derrière la ligne : c'est un sack, comme en NFL (sorti en touche : au défenseur le plus proche)
            by = tackler or min(w.dfn, key=lambda d: d.dist(qb))
            w.mark("sack", player=by.p.id)
            res = R.PassResult("sack", yards, qbp, defender=by.p, flags=flags, matchups=matchups, reads=reads)
            return _finish(res, w, qb, qb.y)
        res = R.PassResult("scramble", yards, qbp, flags=flags + (["out_of_bounds"] if how == "out_of_bounds" else []), reads=reads,
                           matchups=matchups)
        res.tackler = tackler.p if tackler is not None else None
        return _finish(res, w, qb)
    if target_b is sold or not read_ok and reads and next((x["open"] for x in reads if x.get("thrown")), 0.0) - _window(w, qb, target_b, vb, ctx.get(id(target_b.p), 0.0))[0] > MISREAD_BY:
        flags.append("qb_misread")                                       # il a lancé vers un receveur qu'il voyait bien plus ouvert qu'il ne l'était
    if T2.READ_EDGE:                                                  # bonne lecture : la fenêtre est plus ouverte que celle qu'il voyait ; mauvaise lecture : il lance dans une défense qu'il n'a pas vue
        ctx = dict(ctx)
        ctx[id(target_b.p)] = ctx.get(id(target_b.p), 0.0) + R.read_edge(read_ok, T2.READ_EDGE, T2.READ_P_REF)
    return _throw_and_catch(w, qb, target_b, qbp, depth, vb, acc_mix, pressured, ctx, flags, reads, matchups, los, boot, concept)


def _run_blocks(w: World) -> list:
    """[(bloqueur, a tenu)] : ceux qui ont engagé quelqu'un ; battu s'il a laissé passer son homme au moins une fois."""
    out = {}
    for p in w.duels:
        if p.b.p is not None and p.b.group not in ("QB", "WR"):
            out[id(p.b)] = (p.b.p, out.get(id(p.b), (None, True))[1] and p.won != "d")
    return list(out.values())


def _protection(w: World, broken: bool) -> Dict:
    """Le rusher arrivé sur le QB et le bloqueur qu'il a battu (None : personne ne le bloquait)."""
    d = w.threat
    if d is None:
        return {"broken": broken}
    lost = [p.b for p in w.duels if p.d is d and p.won == "d"]
    b = lost[-1] if lost else next((o for o in w.off if o.group == "OL" and o.info.get("target") is d), None)
    return {"broken": broken, "by": d.p, "blame": b.p if b is not None else None}


def _finish(res, w: World, qb: Body, end_y: Optional[float] = None, broken: bool = False):
    res.work = _protection(w, broken)
    _show_fall(w, qb)
    w.mark("end")
    for _ in range(4):
        w.t += DT
        for b in w.bodies:
            b.hold(0.5)
        w.frame()
    res.motion = getattr(w, "motion", None)
    res.holds = w.holds
    res.trace = w.rec.export(slow=not w.st)
    res.end_y = qb.y if end_y is None else end_y
    return res


def _nearest_free_rusher(w: World, qb: Body) -> Optional[Body]:
    best, who = 99.0, None
    for d in w.dfn:
        if d.pair is None and d.job is not None and d.job.kind == "rush" and d.stun <= 0 and d.x < w.los - 0.3:   # passé la ligne
            dd = d.dist(qb)
            if dd < best:
                best, who = dd, d
    return who


DEFAULT_PROTECTION = "half_slide"
STUNT, STUNT_PASSING = 0.10, 0.25          # part des rushs à quatre où un end et un tackle se croisent ; ... sur 3e essai et long


def _stunt(w: World, rush, ol, down: int, to_go):
    """
    Croisement (T-E) : le tackle fonce dehors dans l'épaule de l'offensive tackle, l'end attend puis passe derrière lui à l'intérieur.
    Retourne ([les deux linemen en face], [tackle, end], l'instant où ils se croisent) ou None.
    """
    dl = [d for d in rush if d.group == "DL" and "gap_y" not in d.info]
    if len(dl) < 4 or w.rng.random() >= (STUNT_PASSING if down >= 3 and (to_go or 0) >= 5 else STUNT):
        return None
    side = 1.0 if w.rng.random() < 0.5 else -1.0
    mine = sorted((d for d in dl if (d.y - w.ball_y) * side > 0.3), key=lambda d: (d.y - w.ball_y) * side)
    if len(mine) < 2:
        return None
    tackle, end = mine[-2], mine[-1]
    tackle.info["gap_y"], end.info["gap_y"] = end.y - 0.8 * side, tackle.y - 0.4 * side
    end.info["hold"] = 0.45
    facing = [next((o for o in ol if o.info.get("target") is d), None) for d in (tackle, end)]
    w.mark("stunt", player=end.p.id, on=tackle.p.id)
    return ([o for o in facing if o is not None], [tackle, end], 0.55)


LONG_DOWN = 6                       # 3e ou 4e essai et au moins 6 : la défense joue la ligne du 1er essai
ZONE_STICKS, ZONE_STICKS_UNDER, ZONE_STICKS_MAX = 0.85, 0.0, 13.0          # part du chemin que fait un défenseur moyen vers cette ligne, yards qu'il garde devant elle, profondeur maximale
EARS_BACK = 0.25                    # 3e et long : le rusher n'a plus la course à lire, son attaque part plus tôt (secondes)
PA_LONG_3RD, PA_LONG_2ND = 0.35, 0.8        # crédit donné à la fausse remise sur une situation de passe
BITE, BITE_MAX = 0.20, 0.8            # fausse remise : temps qu'un linebacker moyen passe à venir vers la ligne avant de voir que c'est une passe (deux pas, pas une course entière)
KEY_SEEN, KEY_HELD = 0.60, 3.0           # il lit mal la couverture mais voit quand même où va sa clé ; yards de fenêtre en moins sur le receveur que la clé a pris
HESITATE = 0.0             # il n'a pas reconnu la couverture : il se fait confirmer la fenêtre avant de lâcher le ballon (secondes)
READ_AWARE, SEES = 0.010, 0.25           # awareness : chance de lire juste en plus par point, et flou de ce qu'il voit (yards) par point sous 90
MISREAD_BY = 5.0           # yards de fenêtre d'écart entre ce qu'il voyait et la réalité, à partir desquels on parle d'erreur de lecture


LANE_R, LANE_COST = 1.4, 3.0            # un défenseur à moins de 1,4 yard de la trajectoire, ballon à sa portée : yards de fenêtre en moins par yard
TIP_R, TIP_Z = 0.75, 2.8                 # il peut taper le ballon : distance et hauteur (yards), bras levés
TIP, TIP_LINE, TIP_INT = 0.45, 0.07, 0.18           # chance de le toucher (en couverture ; au bloc, bras levés à la ligne), puis de l'intercepter


def _lane(w: World, qb: Body, px: float, py: float, T: float, r: Optional[Body] = None) -> float:
    """Distance entre la trajectoire et le défenseur en couverture le plus proche, là où le ballon passe à hauteur de bras (99 : personne)."""
    best, peak = 99.0, _arc(T)
    for k in range(3, 9):
        f = k / 10.0
        if 1.8 + 4 * peak * f * (1 - f) > TIP_Z:
            continue
        x, y = qb.x + (px - qb.x) * f, qb.y + (py - qb.y) * f
        for d in w.dfn:
            if d.pair is None and d.state != "down" and (d.job is None or d.job.kind != "rush") and not (r is not None and _hidden(d, r)):
                m = min(T * f, 0.4)
                best = min(best, math.hypot(d.x + d.vx * m - x, d.y + d.vy * m - y))
    return best


def _tipped(w: World, qb: Body, tried: set, bx: float, by: float) -> Optional[Body]:
    """Le défenseur qui tape le ballon en vol, s'il y en a un : linebacker dans la fenêtre, ou rusher qui lève les bras à la ligne."""
    x, y, z = w.ball()
    if z > TIP_Z or math.hypot(x - bx, y - by) < 2.5 or math.hypot(x - qb.x, y - qb.y) < 1.0:
        return None
    for d in w.dfn:
        if id(d) in tried or d.state == "down" or d.dist_to(x, y) > TIP_R:
            continue
        tried.add(id(d))
        line = d.job is not None and d.job.kind == "rush"
        if w.rng.random() < (TIP_LINE if line else TIP * R.clip(d.p.mix(awareness=.5, agility=.3, size=.2) / 80.0, 0.6, 1.3)):
            return d
    return None


def _key_defender(w: World, qb: Body, pair, vb: float, concept_id: str = "", star=None):
    """(défenseur lu, indice de la route qu'il prend) : le plus proche du milieu des deux routes, et vers laquelle il va ; None s'il n'y a personne à lire."""
    a, b = (_aim(w, qb, x, vb)[:2] for x in pair)
    mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
    near = [d for d in w.dfn if d.pair is None and d.state != "down" and (d.job is None or d.job.kind != "rush") and d.dist_to(mx, my) < PR.KEY_R]
    side = 1.0 if my >= w.ball_y else -1.0
    if concept_id in PR.READ_CORNER:                         # le corner de ce côté, court ou profond
        cbs = [d for d in w.dfn if d.group == "CB" and d.pair is None and d.state != "down" and (d.job is None or d.job.kind != "rush") and (d.y - w.ball_y) * side > 6.0]
        near = sorted(cbs, key=lambda d: -(d.y - w.ball_y) * side)[:1] or near
    elif concept_id in PR.READ_FLAT:                         # le défenseur le plus large qui ne soit pas profond
        low = [d for d in near if not (d.job is not None and d.job.deep)]
        near = sorted(low, key=lambda d: -(d.y - w.ball_y) * side)[:1] or near
    if not near:
        return None
    key = min(near, key=lambda d: d.dist_to(mx, my))
    x, y = key.x + 0.4 * key.vx, key.y + 0.4 * key.vy
    role = lambda b: STAR_ROLE if b.p.id == star else 0.0                      # noqa: E731
    trust = KEY_STAR * (R._receiver_skill(pair[0].p, "short") + role(pair[0]) - R._receiver_skill(pair[1].p, "short") - role(pair[1]))          # clé indécise : il va vers celui en qui il a confiance
    trust = R.clip(trust, -KEY_STAR_MAX, KEY_STAR_MAX)
    lean = (KEY_DEEP if a[0] > b[0] + 2.0 else 0.0) + trust            # entre les deux, il prend la route qui rapporte : on ne lui donne le flat que si le défenseur s'enfonce vraiment
    return key, 0 if math.hypot(x - a[0], y - a[1]) + lean <= math.hypot(x - b[0], y - b[1]) else 1


KEY_TRUST, KEY_DARE = 4.0, 7.0          # ce que la clé retire à son hésitation, sauf si le receveur est franchement couvert
KEY_DEEP = 4.0             # yards
KEY_STAR, KEY_STAR_MAX = 0.20, 3.0          # yards par point d'écart entre les deux receveurs
STAR_ROLE = 8.0            # points de plus aux yeux du QB pour le premier receveur du depth chart
STAR_TRUST, STAR_TRUST_MAX = 0.15, 2.0      # fenêtre (yards) que le QB accorde en plus à un receveur au-dessus de ses coéquipiers


BACK_MISS, BACK_AWARE = 0.14, 0.010          # chance que le back chargé du blitzeur libre ne le voie pas partir (awareness 75), et par point
HELP_COST = 30.0           # un back ou un TE tient moins bien un rusher qu'un lineman : sa note de blocage de passe décide
PICK_R, PICK_LATE = 3.5, 0.35         # le back ramasse un rusher libre à moins de 3,5 yards ; encore 0,35 s après être parti en route


def _picks_up(w: World, rb: Body, qb: Body, t: float) -> bool:
    """Le back vérifie la protection avant de sortir : un rusher a battu son bloqueur et file vers le QB devant lui, il le prend."""
    if rb.state != "route" or rb.pair is not None or t > rb.info.get("release", 0.0) + PICK_LATE:
        return False
    free = [d for d in w.dfn if d.pair is None and d.job is not None and d.job.kind == "rush" and d.stun <= 0 and d.x < w.los - 0.3 and d.dist(rb) < PICK_R + 0.05 * (rb.attr("awareness") - 75.0) and rb.dist(qb) < d.dist(qb) + 0.5]
    if not free:
        return False
    rb.state, rb.info["target"] = "block", min(free, key=lambda d: d.dist(qb))
    return True


CHIP_REACH, CHIP_TIME, CHIP_LATE = 1.5, 0.2, 1.4          # il cogne en passant : distance du contact, temps passé sur le rusher, instant où il renonce
CHIP_STALL = 0.7                                  # part de son élan que le rusher cogné perd (bloqueur moyen) : son geste repart presque de zéro
CHIP_KNOCK = 0.3                                  # secondes qu'il lui faut en plus pour se remettre d'aplomb
CHIP_SET = 4.0                                    # points de duel que gagne le tackle (bloqueur moyen)
CHIP_T = 1.0                                      # bloque puis sort : instant où il part
DOG_READ, DOG_SLOPE = 0.60, 0.010                 # green dog : temps pour être sûr que son homme bloque, et ce qu'en retire chaque point de lecture au-dessus de 75
DOG_FOOLED = 0.45                                 # ... chance de partir sur un back qui ne fait que vérifier la protection avant de sortir
OVERLOAD = 0.55                                   # plus de rushers que de bloqueurs : chance que le QB et son receveur chaud le voient tous les deux et coupent court
VACATED = 0.55                                    # le QB pressé par un défenseur qui a lâché son homme : chance de le voir


def _loose_rusher(w: World, b: Body, qb: Body) -> Optional[Body]:
    """Un rusher que personne ne tient et qui file vers le QB, assez près pour que ce bloqueur le voie et l'arrête (pas celui qui a lâché un homme : on sort dans son dos)."""
    see = PICK_R + 0.05 * (b.attr("awareness") - 75.0)
    free = [d for d in w.dfn if d.pair is None and d.job is not None and d.job.kind == "rush" and d.stun <= 0 and "dog" not in d.info and d.x < w.los - 0.3 and d.dist(b) < see]
    return min(free, key=lambda d: d.dist(qb), default=None)


def _slips_out(w: World, b: Body, t: float) -> bool:
    """Le back ou le tight end qui bloquait sort en route. Il ne laisse pas passer le rusher qui est à lui ; celui qui n'est resté que par prudence ne sort que si son défenseur l'a lâché pour rusher et qu'un autre le bloque."""
    if b.state not in ("block", "help") or b.stun > 0 or b.info.get("chips") is not None and t < CHIP_LATE:          # encore en chemin vers le rusher qu'il va cogner
        return False
    mine = b.info.get("target")
    if mine is not None and mine.state != "down" and mine.job is not None and mine.job.kind == "rush" and (mine.pair is None or mine.pair.b is b) and "dog" not in mine.info:
        return False
    if b.group == "RB" and not b.info.get("if_idle"):
        loose = _loose_rusher(w, b, w.holder) if w.holder is not None else None
        if loose is not None:
            b.info["target"] = loose
            return False
    if b.info.get("if_idle"):
        if b.pair is not None or not any(d.info.get("dog") is b and d.pair is not None for d in w.dfn):
            return False
        side = b.side or (1 if b.y >= w.ball_y else -1)
        b.route, b.settle = G.route_points(b.info["then"], min(b.x, w.los - 0.5), b.y, side)
    if b.pair is not None:                                   # il aidait sur un duel : il le laisse à son voisin
        b.pair.help = max(0, b.pair.help - 1)
        for h in w.helps:
            if h[0] is b and h[3] is None:
                h[3] = t
        b.pair = None
    b.state, b.wp = "route", 0
    b.info.update(route=b.info["then"], release=0.0, check=False, slipped=t, leaves=None)
    for k in ("target", "help"):
        b.info.pop(k, None)
    b.hist = [(b.x, b.y)] * max(len(b.hist), int(round(t / DT)))
    w.mark("slips_out", player=b.p.id)
    return True


def _green_dogs(w: World, d: Body, r: Body, t: float) -> bool:
    """
    Individuelle « green dog » : il lit son homme. S'il le voit bloquer, il n'a plus personne à couvrir et part sur le QB. Un back ou un tight end qui bloque puis sort lui passe
    dans le dos : plus personne ne le couvre. Un défenseur lucide, qui connaît l'appel, décide plus vite et reconnaît mieux celui qui ne fait que vérifier.
    """
    eye = 0.5 * d.attr("awareness") + 0.5 * KN.mastery_of(d.p, "blitz:green_dog")
    if t < DOG_READ - DOG_SLOPE * (eye - 75.0) or d.info.get("dog_no"):
        return False
    waits = r.state == "route" and t < r.info.get("release", 0.0) and r.group == "RB"
    if not (waits or r.state in ("block", "engaged", "help")) or r.x > w.los + 1.0:
        return False
    if waits and w.rng.random() >= R.clip(DOG_FOOLED - 0.015 * (eye - 75.0), 0.05, 0.95):
        d.info["dog_no"] = True                              # il a reconnu le faux bloc : il reste sur lui
        return False
    d.job = G.Job("rush")
    d.info.update(dog=r, rv=d.p.mix(pass_rush_technique=.55, pass_rush_strength=.45))
    w.mark("green_dog", player=d.p.id, on=r.p.id)
    return True


HOLE_R, HOLE_MOVE = 5.0, 2.5            # receveur arrêté face à une zone : il s'écarte du défenseur à moins de cette distance, au plus de HOLE_MOVE yards
HOLE_SEE, HOLE_AHEAD = 9.0, 0.25          # les défenseurs dont il tient compte, et l'instant d'avance avec lequel il les regarde
HOLE_WAYS = ((0.0, 1.0), (0.0, -1.0), (-0.5, 0.87), (-0.5, -0.87), (0.5, 0.87), (0.5, -0.87))          # de côté, en revenant vers le QB, ou un peu plus loin


def _find_hole(w: World, b: Body):
    """
    Arrêté face à une zone, il cherche l'espace : parmi les points à sa portée, celui qui est le plus loin de tous les défenseurs autour (là où ils seront dans un instant). Trouver le
    bon trou et y aller vite, c'est le route running : un bon route runner voit et couvre plus de terrain, un mauvais reste là où sa route l'a posé.
    """
    near = [d for d in w.dfn if d.pair is None and d.state != "down" and (d.job is None or d.job.kind != "rush") and d.dist(b) < HOLE_SEE]
    x0, y0 = b.route[-1]
    if not any(d.dist(b) < HOLE_R for d in near):
        b.info["hole"] = None
        return
    reach = HOLE_MOVE * R.clip(0.6 + (b.p.mix(route__running=.7, awareness=.3) - 75.0) / 25.0, 0.0, 1.5)
    spots = [(d.x + HOLE_AHEAD * d.vx, d.y + HOLE_AHEAD * d.vy) for d in near]

    def room(x, y):
        return min(math.hypot(x - dx, y - dy) for dx, dy in spots) - 0.25 * math.hypot(x - x0, y - y0)
    points = [(x0 + reach * k * ux, G.clamp(y0 + reach * k * uy, 1.5, G.FIELD_W - 1.5)) for k in (0.5, 1.0) for ux, uy in HOLE_WAYS]
    b.info["hole"] = max([(x0, y0)] + [(x, y) for x, y in points if x > w.los + 1.0], key=lambda q: room(*q))


OPT_READ, OPT_SLOPE, OPT_REF = 0.80, 0.012, 81.0          # chance qu'un receveur moyen lise juste, par point, et ce niveau moyen


def _option_way(w: World, kind: str, x: float, y: float, good: bool, lead: float = 0.0):
    """
    La suite d'une route à lecture depuis (x, y), selon le défenseur que lit celui qui regarde : (nom, points de passage, se pose). `good` : il lit juste. Le receveur et le QB
    passent tous les deux par ici : s'ils voient la même chose, le ballon arrive où le receveur va. `lead` : secondes avant que le receveur y soit (le QB anticipe).
    """
    inward = 1.0 if w.ball_y >= y else -1.0
    dfn = [(d.group, d.x + lead * getattr(d, "vx", 0.0) - x, d.y + lead * getattr(d, "vy", 0.0) - y) for d in w.dfn if d.group != "DL"]
    near = [q for q in dfn if abs(q[2]) < 7.0 and 0.0 <= q[1] < 7.0]
    close = lambda q: math.hypot(q[1], q[2])      # noqa: E731
    ways = G.option_branches(kind, x, y, w.ball_y)
    if kind == "leverage":                                  # défenseur à l'intérieur : sortie ; à l'extérieur : intérieur ; personne : il s'assoit
        d = min(near, key=close, default=None)
        lat = (d[2] * inward if d is not None else 0.0) * (1.0 if good else -1.0)
        way = "sit" if d is None or abs(lat) < 0.8 else "out" if lat > 0 else "in"
    elif kind in ("cushion", "choice"):
        d = min([q for q in dfn if q[0] in ("CB", "S") and abs(q[2]) < 6.0 and -2.0 <= q[1] < 9.0], key=close, default=None)
        if kind == "cushion":                               # corner devant ou à distance : comeback vers la ligne de touche ; collé derrière lui : fade
            way = "comeback" if (d is not None and d[1] > 1.5 or d is None) == good else "fade"
        else:                                               # corner à distance : out devant lui ; collé : post si le milieu est vide, go si un safety seul le ferme
            middle = any(q[0] == "S" and abs(q[2] + y - w.ball_y) < 7.0 and q[1] > 1.0 for q in dfn)
            way = "out" if d is None or d[1] > 1.5 else "go" if middle else "post"
            if not good:
                way = {"out": "go", "go": "post", "post": "out"}[way]
    else:                                                   # personne au-dessus : il part dans la couture ; un safety le couvre : il s'assoit dans le trou, loin du linebacker
        over = [q for q in dfn if q[0] in ("S", "CB") and 3.0 < q[1] < 14.0 and abs(q[2]) < 6.0]
        way = "seam" if (not over) == good else "sit"
        under = [q for q in near if q[0] == "LB"]
        if way == "sit" and under and (under[0][2] > 0.0) == (inward > 0):
            ways["sit"] = ([(x + 1.5, y - 2.5 * inward)], True)
    return (way, *ways[way])


READ_KNOWN = 0.30                # lire pareil s'apprend à force de répétitions : ce que 100 points de maîtrise du jeu ajoutent à la chance de bien lire, pour le QB comme pour le receveur


def route_read(p, play: str) -> float:
    """Chance qu'un receveur lise le bon défenseur et choisisse l'espace : son route running, son awareness, et sa maîtrise de ce jeu."""
    return R.clip(OPT_READ + OPT_SLOPE * (p.mix(route__running=.7, awareness=.3) - OPT_REF) + READ_KNOWN * (KN.mastery_of(p, play) - KN.NEUTRAL_OFFENSE) / 100.0, 0.35, 0.98)


def qb_read(p, play: str) -> float:
    """Chance que le QB voie la même lecture que son receveur : son awareness et sa maîtrise de ce jeu."""
    return R.clip(QB_SEES + QB_SEES_SLOPE * (p["awareness"] - QB_SEES_REF) + READ_KNOWN * (KN.mastery_of(p, play) - KN.NEUTRAL_OFFENSE) / 100.0, 0.35, 0.99)


def same_page(qb, receiver, play: str) -> float:
    """Chance que le QB et ce receveur choisissent la même fin de route (tous les deux justes, ou trompés de la même façon)."""
    a, b = qb_read(qb, play), route_read(receiver, play)
    return a * b + (1.0 - a) * (1.0 - b)


QB_SEES, QB_SEES_SLOPE, QB_SEES_REF = 0.85, 0.010, 80.0          # chance que le QB lise le même défenseur que le receveur, par point d'awareness


def _guess(w: World, qb: Body, r: Body):
    """
    Lancer une route à lecture avant que le receveur ait choisi, c'est deviner sa fin : le QB lit le défenseur lui aussi. D'accord, le ballon est là quand le receveur tourne ; en désaccord,
    il part dans le vide. Retourne (points de passage, se pose) tels que le QB les voit ; None si la route n'a pas de lecture à venir.
    """
    kind = G.OPTION_ROUTES.get(r.info.get("route", ""))
    if not kind or r.info.get("read_done") or not r.route:
        return None
    if "qb_sees" not in r.info:
        r.info["qb_sees"] = w.rng.random() < qb_read(qb.p, w.play)
    x, y = r.route[-1]
    r.info["qb_way"], pts, settle = _option_way(w, kind, x, y, r.info["qb_sees"], min(1.0, r.dist_to(x, y) / max(r.vmax, 1.0)))
    return pts, settle


LATE_EYES, LATE_SLOPE = 0.40, 0.012          # parti ailleurs que le ballon : secondes avant de le voir, et ce qu'en retire chaque point d'awareness au-dessus de 80


def _blind_to_ball(w: World, r: Body, bet: Optional[str]) -> bool:
    """
    Le QB a lancé une route à lecture avant la lecture (`bet` : la fin qu'il a cru voir). Le receveur ne sait rien du ballon tant qu'il n'a pas lu ; s'il lit comme le QB, le ballon est
    là quand il tourne. S'il part ailleurs, il court sa route, cherche le ballon des yeux, puis doit freiner et se retourner : ses appuis et sa vitesse décident s'il revient à temps.
    """
    if bet is None:
        return False
    if not r.info.get("read_done"):
        return True
    if r.info.get("way") == bet:
        return False
    if "finds_ball" not in r.info:
        r.info["finds_ball"] = r.info["read_at"] + max(0.15, LATE_EYES - LATE_SLOPE * (r.attr("awareness") - 80.0))
        w.mark("crossed", player=r.p.id, thrown=bet, ran=r.info.get("way"))
    return w.t < r.info["finds_ball"]


def _option_read(w: World, b: Body):
    """Route à lecture : arrivé au bout de la première partie, le receveur regarde un défenseur et choisit la suite (une seule fois)."""
    if b.settle and b.wp >= len(b.route) and b.route and b.group in ("WR", "TE") and b.info.get("route") not in SCREEN_ROUTES:
        _find_hole(w, b)
    kind = G.OPTION_ROUTES.get(b.info.get("route", ""))
    if not kind or b.info.get("read_done") or b.state not in ("route", "ball") or b.wp < len(b.route):          # le ballon peut déjà être en l'air : il lit quand même
        return
    b.info["read_done"], b.info["read_at"] = True, w.t
    b.info["broke"], b.info["stem"] = w.t, (1.0, 0.0)          # sa lecture est sa cassure : même duel que sur les autres routes (_sold)
    good = w.rng.random() < route_read(b.p, w.play)          # lire le bon défenseur et choisir l'espace
    w.mark("option_read", player=b.p.id, ok=good)
    b.info["way"], pts, settle = _option_way(w, kind, b.x, b.y, good)
    b.route += pts
    b.settle = b.settle or settle


JAM_EDGE = 17.0             # le corner choisit le moment du contact
JAM_HOLD, JAM_EVEN, JAM_SPAN = 0.012, -6.0, (0.25, 1.05)          # secondes de plus par point de force du corner au-dessus du gabarit du receveur ; écart moyen de la ligue ; bornes
JAM_WON, JAM_LOST = 0.60, 0.30          # press : temps que perd un receveur bien bousculé (secondes) ; retard d'un corner qui rate son jam


SELL, SELL_SLOPE, SELL_MIN, SELL_MAX = 0.0, 0.03, -0.5, 0.8      # secondes de retard du défenseur à la cassure : duel moyen, par point d'écart, bornes (< 0 : il l'a lue et la devance)
SELL_COS, SELL_FADE = 0.94, 0.90             # angle à partir duquel un changement de direction est une cassure ; temps pour que le défenseur se recolle
RR_SHARE = {"short": .35, "intermediate": .40, "deep": .25}          # part du route running dans resolve._receiver_skill
LEVEL_BACK = 0.5
CUT_PLANT, CUT_TIME = 1.0, 0.6                 # il plante son pied à la cassure : il freine et repart plus fort que sur sa tige
HIPS = 30.0                                  # points de route running qui doublent cet avantage d appuis
CUT_ACC = 1.09                               # accélération d'un receveur sur sa route (celle d'un route running moyen)
SELL_RR, SELL_COVER = 84.0, 81.0             # route running et lecture d'un duel moyen de la ligue


def _cut_edge(r: Body, d: Body) -> float:
    """Le duel de la cassure, en points : le route running contre la couverture et l'awareness de celui qui le suit (0 : duel moyen de la ligue)."""
    man = d.job is not None and d.job.kind == "man"
    sees = d.p.mix(man_coverage=.6, awareness=.4) if man else d.p.mix(zone_coverage=.6, awareness=.4)
    return (r.attr("route running") - SELL_RR) - 0.5 * (sees - SELL_COVER)


def _sold(r: Body, d: Body, t: float) -> float:
    """
    La cassure : le route runner vend sa route jusqu'au bout et change d'appuis sans ralentir, le défenseur continue une fraction de seconde vers l'ancienne route (> 0) ;
    un mauvais route runner s'annonce, le défenseur lit la cassure et part avec lui (< 0). L'avantage fond en SELL_FADE secondes.
    """
    at = r.info.get("broke")
    if at is None or t - at >= SELL_FADE:
        return 0.0
    return R.clip(SELL + SELL_SLOPE * _cut_edge(r, d), SELL_MIN, SELL_MAX) * min(1.0, 2.0 * (1.0 - (t - at) / SELL_FADE))


def _trail(r: Body, d: Body, t: float, lag: float) -> float:
    """Retard (secondes) de celui qui suit ce receveur : son retard habituel, la feinte de la cassure, puis il revient dans la hanche et la fenêtre se referme, moins vite face à un bon route runner."""
    at = r.info.get("broke")
    if at is None:
        return max(0.0, lag)
    close = R.clip(CLOSE - CLOSE_SLOPE * _cut_edge(r, d), 0.0, 1.0) * R.clip((t - at - CLOSE_FROM) / CLOSE_TIME, 0.0, 1.0)
    return max(-LEAD_MAX, lag + _sold(r, d, t) - CLOSE_GAIN * close)


def _ghost(r: Body, lag: float, start: Tuple[float, float]) -> Tuple[float, float]:
    """Là où le défenseur voit son receveur : sa trace d'il y a `lag` secondes ; négatif, il a pris l'angle et joue là où le receveur va."""
    if lag < 0.0:
        return r.x - lag * r.vx, r.y - lag * r.vy
    k = int(round(lag / DT))
    return r.hist[-1 - k] if len(r.hist) > k else start


CLOSE_GAIN, LEAD_MAX = 0.8, 0.4          # secondes regagnées une fois la fenêtre refermée ; avance au plus


CLOSE, CLOSE_SLOPE, CLOSE_FROM, CLOSE_TIME = 0.55, 0.05, 0.4, 0.8          # part du retard qu'un défenseur moyen rattrape, par point de duel, quand il commence et en combien de temps


def _bites_cut(d: Body, r: Body, t: float) -> bool:
    """Le défenseur battu par la cassure continue sur l'ancienne route tant que dure la feinte (_sold) ; True : son pas est joué."""
    s, at = _sold(r, d, t), r.info.get("broke")
    if s <= 0.0 or t - at >= s + SELL_REACT:
        return False
    ux, uy = r.info.get("stem", (1.0, 0.0))
    d.steer(d.x + 3.0 * ux, G.clamp(d.y + 3.0 * uy, 1.0, G.FIELD_W - 1.0), arrive=False, factor=0.9)
    return True


def _still_sold(d: Body, r: Body, t: float) -> bool:
    """Ballon en l'air : le défenseur en individuelle est-il encore sur l'ancienne route ? (son pas est joué)"""
    return r.info.get("broke") is not None and _bites_cut(d, r, t)


def _cut_acc(r: Body, t: float) -> float:
    """Accélération sur la route : la tige, tout le monde la court au même rythme ; à la cassure, un bon route runner change d'appuis et repart plus vite."""
    return CUT_ACC * (R.clip(CUT_PLANT + (r.attr("route running") - SELL_RR) / HIPS, 0.6, 1.8) if t - r.info.get("broke", -9.0) < CUT_TIME else 1.0)


def _break_to_ball(r: Body, bx: float, by: float, t: float) -> None:
    """Le ballon est parti avant la cassure : le receveur casse vers lui, et c'est le même duel que sur une cassure de sa route."""
    if r.info.get("broke") is None and r.speed > 2.0 and r.wp < len(r.route):
        ux, uy = r.vx / r.speed, r.vy / r.speed
        qx, qy = _unit(bx - r.x, by - r.y)
        if ux * qx + uy * qy < SELL_COS:
            r.info["broke"], r.info["stem"] = t, (ux, uy)


SELL_NEAR = 10.0            # yards : en zone, à quelle distance d'un receveur un défenseur joue sa route plutôt que son espace
SELL_REACT = 0.10          # le temps, pour lui aussi, de changer d'appuis


def _route_step(b: Body, t: float):
    b.inside = True                                          # un receveur ne sort pas du terrain en courant sa route
    if t < b.info.get("release", 0.0):
        if b.info.get("check"):
            b.steer(b.x0 + 0.3, b.y0, factor=0.3)
        elif b.info.get("jam"):                                # pressé : il se bat pour se dégager, le corner dans ses épaules, et sort décalé
            out = b.info["jam"] * (1.0 if b.y0 >= G.FIELD_W / 2 else -1.0)
            b.steer(b.x0 + 3.0, G.clamp(b.y0 + 1.6 * out, 1.0, G.FIELD_W - 1.0), factor=0.35, arrive=False)
        else:
            b.hold(0.3)
        return
    rr = b.attr("route running")
    if b.wp < len(b.route):
        tx, ty = b.route[b.wp]
        cut = 0.5 + max(0.0, 100.0 - rr) / 90.0
        last = b.wp == len(b.route) - 1
        fx, fy = b.route[b.wp - 1] if b.wp else (b.x0, b.y0)
        ux, uy = _unit(tx - fx, ty - fy)
        beyond = not last and b.dist_to(tx, ty) < 3.0 and (b.x - tx) * ux + (b.y - ty) * uy > 0.0          # emporté par sa vitesse, il a dépassé la cassure : il repart d'où il est, il ne revient pas la toucher
        level = b.wp > 0 and not (last and b.settle) and b.info.get("broke") is not None          # sorti de sa cassure : il court parallèle au tracé, d'où ses appuis l'ont laissé, au lieu de revenir en arrière le chercher
        if level:
            beyond = (b.x - tx) * ux + (b.y - ty) * uy > -0.3
        if beyond or b.dist_to(tx, ty) < (0.35 if last and b.settle else cut):
            b.info["stem"] = (ux, uy)
            if not last:
                nx, ny = b.route[b.wp + 1]
                qx, qy = _unit(nx - tx, ny - ty)
                if ux * qx + uy * qy < SELL_COS:              # une vraie cassure : c'est là que se joue la séparation (_sold)
                    b.info["broke"] = t
            elif b.settle:                                    # il s'arrête net (curl, hitch) : même duel
                b.info["broke"] = t
            b.wp += 1
            if b.wp < len(b.route):
                fx, fy, level = tx, ty, False
                tx, ty = b.route[b.wp]
                ux, uy = _unit(tx - fx, ty - fy)
                last = b.wp == len(b.route) - 1
        if level:
            side = (b.x - fx) * uy - (b.y - fy) * ux          # écart au tracé : il le resserre doucement
            tx, ty = b.x + 4.0 * ux - LEVEL_BACK * side * uy, b.y + 4.0 * uy + LEVEL_BACK * side * ux
        v_end = None
        if not last and not level:                            # freine avant la cassure selon l'angle (un bon route runner garde plus de vitesse)
            nx, ny = b.route[b.wp + 1]
            ax, ay = _unit(tx - b.x, ty - b.y)
            bx_, by_ = _unit(nx - tx, ny - ty)
            cos_t = ax * bx_ + ay * by_
            v_end = b.vmax * max(0.25, min(1.0, 0.55 + 0.45 * cos_t + 0.004 * (rr - 75.0)))
        b.steer(tx, ty, factor=carry_speed_factor(b.vmax), arrive=last and b.settle, acc_mult=_cut_acc(b, t), v_end=v_end)
    elif b.settle:
        if b.info.get("hole"):
            b.steer(*b.info["hole"], factor=0.45)
        else:
            b.hold(0.4)
    else:
        sp = b.speed
        ux, uy = (b.vx / sp, b.vy / sp) if sp > 0.3 else (1.0, 0.0)
        if len(b.route) >= 2:                                # il finit dans l'axe de sa route : emporté par sa vitesse à la cassure, il ne dérive pas vers sa ligne
            (ax, ay), (cx, cy) = b.route[-2], b.route[-1]
            ex, ey = _unit(cx - ax, cy - ay)
            if ex * ux + ey * uy > 0.0 and abs(ey) > 0.3:
                ux, uy = ex, ey
        ty = b.y + uy * 3.0
        room = TOUCH_ROOM if abs(uy) > 0.5 and b.x < BACK_LINE - 3.0 else 1.5          # une route vers la touche remonte avant la ligne : elle laisse au QB la place de lancer
        wall = ty < room or ty > G.FIELD_W - room
        if b.x > BACK_LINE - 3.0:                            # au fond de l'en-but : il glisse le long de la ligne de fond, puis revient vers l'intérieur s'il est aussi contre la touche
            turn = b.info.get("back_line")
            if turn is None:
                turn = b.info["back_line"] = (1.0 if uy > 0 else -1.0) if abs(uy) > 0.35 and not wall else 1.0 if b.y < G.MID else -1.0
            ux, uy = (-0.3 if b.x > BACK_LINE - 0.8 else 0.1), turn
            if wall:
                uy = b.info["back_line"] = 1.0 if b.y < G.MID else -1.0
        elif wall:                                           # le long de la ligne de touche
            uy = 0.0
            ux = 1.0
        b.steer(b.x + ux * 3.0, G.clamp(b.y + uy * 3.0, 1.0, G.FIELD_W - 1.0), factor=carry_speed_factor(b.vmax), arrive=False)


SEE_FREE = 0.06
TOUCH_ROOM = 5.0           # yards devant la touche (à trois yards de course) où un receveur redresse sa route
FLAT_IN = 9.0             # yards de la touche où une route flat arrête de s'écarter
AIM_IN = 2.0              # le QB vise toujours à l'intérieur du terrain, à cette distance de la touche


EDGE_FREE, EDGE_SIDE = 6.0, 3.2          # un rusher libre à moins de cette distance est pour lui ; largeur à laquelle l'homme du tackle est aussi devant le tight end
EDGE_GAIN = 5.0            # ce que rapporte à la ligne un tackle rendu à l'intérieur (points de duel) : au-delà, le tight end prend l'ailier seul


def _edge_block(w: World, b: Body, ol, common: float, stars, oc_quality: float):
    """
    Tight end resté bloquer sur la ligne : bon bloqueur, il prend l'ailier seul et le tackle redevient disponible pour aider à l'intérieur ; sinon il double l'ailier avec le tackle.
    C'est le staff qui en juge, avec plus ou moins de justesse. Le rusher vedette n'est jamais laissé au tight end seul.
    """
    s = 1.0 if b.y0 > w.ball_y else -1.0
    o = max((o for o in ol if o.info.get("target") is not None), key=lambda o: s * o.y0, default=None)
    if o is None or s * (o.y0 - w.ball_y) <= 0.0:
        return
    d = o.info["target"]
    if s * (d.y0 - b.y0) < -EDGE_SIDE:
        return
    b.info["edge"] = True
    alone = R.help_block_value(b.p) - HELP_COST - o.p.mix(pass_block_footwork=.5, pass_block_strenght=.5) + EDGE_GAIN
    if d not in stars and alone + w.rng.gauss(0.0, 2.0 + 0.08 * max(0.0, 100.0 - oc_quality)) > 0.0:
        b.info["target"], o.info["target"] = d, None
    else:
        b.info.update(help=d, doubles=True)


def _chip_value(b: Body) -> float:
    """Ce que vaut son aide dans une prise à deux, à côté de celle d'un lineman : sa note de blocage de passe la double ou la vide."""
    return CHIP * R.clip(1.0 + (b.p.mix(pass_block_footwork=.5, pass_block_strenght=.5) - R.HELP_BLOCK_AVG) / 35.0, 0.2, 2.0)


MISS_BLITZ, MISS_SHOWN, MISS_AWARE = 0.15, 0.60, 0.020          # chance qu'un lineman rate le blitzeur qui vient sur lui : d'ordinaire, quand l'attaque a cru à un bluff, et par point d'awareness
CHIP = 0.4                 # ce que vaut l'aide d'un back ou d'un tight end dans une prise à deux, à côté de celle d'un lineman
ROB = 3.5                  # yards : où se place, sous le receveur, le défenseur dont l'homme est resté bloquer
SURPRISE = 0.7             # blitz montré que l'attaque n'a pas cru : chance que le back parte en route sans le ramasser (awareness 75)
HELP_AT = 2.0              # distance d'où l'aideur entre dans la prise à deux


def _slide_to(ol, stars):
    """Décale les assignations d'un cran, de proche en proche, pour que chaque lineman libre soit à côté d'un rusher à prendre à deux."""
    row = sorted(ol, key=lambda o: o.y)
    todo = list(stars)
    for o in [x for x in row if x.info.get("target") is None]:
        f = row.index(o)
        spots = [(abs(f - i), i, d) for d in todo for i, b in enumerate(row) if b.info.get("target") is d]
        if not spots:
            return
        gap, s, d = min(spots, key=lambda x: x[:2])
        step = 1 if f > s else -1
        while abs(f - s) > 1:
            row[f].info["target"], row[f - step].info["target"] = row[f - step].info.get("target"), None
            f -= step
        row[f].info["doubles"] = True
        todo.remove(d)


def _pass_block_move(w: World, o: Body, qb: Body, los: float):
    if o.stun > 0:
        o.hold(0.6)
        return
    tgt = o.info.get("target")
    hit = o.info.get("chips")
    if hit is not None and tgt is None:
        loose = _loose_rusher(w, o, qb)
        if loose is not None:                                    # un rusher est passé : il oublie le choc et le prend
            o.info.update(chips=None, target=loose)
            hit, tgt = None, loose
    if hit is not None and tgt is None:                          # il va cogner le rusher du bord que son tackle tient déjà
        if hit.pair is not None and hit.dist(o) < CHIP_REACH:
            hit.pair.chip(w.t, _chip_value(o) / CHIP)
            w.mark("chip", player=o.p.id, on=hit.p.id)
            o.info.update(chips=None, leaves=w.t + CHIP_TIME)
        elif hit.x < o.x - 1.0 or hit.state == "down" or hit.pair is None and hit.x < los - 1.0:          # il est déjà passé
            o.info["chips"] = None
        else:
            o.steer(hit.x - 0.6, hit.y + (0.6 if hit.y >= w.ball_y else -0.6), factor=0.95, arrive=False)
            return
    if tgt is None or tgt.pair is not None and tgt.pair.b is not o:
        help_t = o.info.get("help")
        loose = [d for d in w.dfn if d.pair is None and d.job is not None and d.job.kind == "rush" and d.state != "down" and (d.x < o.x - 0.3 or not any(b.info.get("target") is d for b in w.off if b is not o))]
        if help_t is not None and help_t.pair is not None and help_t.dist(o) < (HELP_AT if o.info.get("doubles") else 3.0):
            w.engage(o, help_t, 0.0, "pass")
            return
        if help_t is not None and o.info.get("doubles") and help_t.state != "down" and o.dist(help_t) < 6.0 and not any(d is not help_t and d.dist(o) < 4.0 for d in loose):
            o.steer(min(help_t.x - 0.4, o.x0), help_t.y, factor=0.85)              # il va fermer sur l'épaule libre du rusher désigné
            return
        free = [d for d in w.dfn if d.pair is None and d.job is not None and d.job.kind == "rush" and d.dist(o) < R.clip(4.0 + SEE_FREE * (o.attr("awareness") - OL_AWARE), 2.5, 5.5)]          # il voit de plus ou moins loin celui que personne n'a pris
        if free:
            o.info["target"] = tgt = min(free, key=lambda d: d.dist(qb))
        else:
            o.steer(min(o.x0 - 1.2, qb.x + 4.5), o.y0 + 0.3 * (qb.y - o.y0), factor=0.6)
            return
    ux, uy = _unit(tgt.x - qb.x, tgt.y - qb.y)
    sx, sy = tgt.x - ux * 0.9, tgt.y - uy * 0.9                  # se placer entre le rusher et le QB
    sx = min(sx, o.x0 + 0.3)
    o.steer(sx, sy, factor=0.85, arrive=True)


def _new_pass_blocks(w: World, common: float):
    for o in w.off:
        if o.pair is not None or o.state not in ("block", "idle") or o.group in ("QB", "WR") or o.stun > 0:
            continue
        tgt = o.info.get("target")
        cands = [tgt] if tgt is not None else []
        if o.info.get("chips") is not None:                       # il ne fait que le cogner : son tackle le prend
            continue
        cands += [d for d in w.dfn if d is not tgt and d.pair is None and d.job is not None and d.job.kind == "rush" and d.dist(o) < 1.0]
        beaten = o.info.get("beaten")
        for d in cands:
            if d is None or d.pair is not None or d.dist(o) > 1.35:
                continue
            if beaten is not None and beaten[0] is d and w.t < beaten[1]:
                continue
            rv = d.info.get("rv", 70.0)
            bv = o.p.mix(pass_block_footwork=.5, pass_block_strenght=.5)
            if o.group in ("RB", "TE"):
                bv = R.help_block_value(o.p) - HELP_COST
            bv += ANCHOR * (o.p["size"] - d.p["size"])                    # le poids : l'un s'ancre, l'autre pousse
            lead = (d.p["pass_rush_technique"] - d.p["pass_rush_strength"]) * 0.5
            charge = d.group != "DL" and d.speed > RUN_UP
            w.engage(o, d, bv - rv - common + (w.rng.gauss(0.0, T2.RUSH_NOISE) if T2.RUSH_NOISE else 0.0), "pass")
            if charge and d.pair is not None:
                d.pair.clash = (w.t + CLASH, lead)
            break


def _misread_odds(p, cov_id: str) -> float:
    """Chance de se tromper de cas : une règle mal connue ou un défenseur peu lucide laisse un receveur seul."""
    known = KN.mastery_of(p, f"cov:{cov_id}")
    return max(0.02, min(0.35, 0.04 + 0.22 * (1.0 - known / 100.0) - 0.002 * (p.mix(awareness=1.0) - 75.0)))


def _backpedal(w: World, d: Body, role: int, one, key, t: float):
    """Avant de trancher : l'extérieur et l'intérieur reculent au-dessus du #1 et du #2 sans se laisser déposer ; le lecteur du #3 reste devant."""
    if role == 2:
        d.steer(d.x0, d.y0 if key is None else (d.y0 + key.y) / 2.0, factor=0.6)
        return
    if role == 3:                                            # poach : il reste haut, entre les deux côtés
        d.steer(max(d.x0, (key.x if key is not None else d.x0) + 3.0), d.y0, factor=0.6)
        return
    r = w.body(one) if role == 0 and one is not None else key
    if r is None:
        d.steer(d.x0 + 3.0, d.y0, factor=0.45)
        return
    cushion = max(2.5, (d.x0 - r.x0) - 1.5 * t)
    tx = max(r.x + cushion + 0.35 * max(0.0, r.vx), d.x0)
    if role == 1:                                            # le safety reste presque à plat en lisant le #2 : il ne recule que quand celui-ci arrive sur lui
        tx = max(d.x0 + min(2.0, 1.5 * t), r.x + READ_CUSHION + 0.35 * max(0.0, r.vx))
    d.steer(tx, r.y if role == 0 else d.y0, arrive=tx - d.x < 0.5, v_end=max(r.speed, 1.0))


def _numbers(w: World, d: Body, side: str) -> list:
    """#1, #2, #3 du côté tels qu'ils sont au snap, motion comprise (le plus large d'abord, le back en dernier) ; None s'il n'y a personne."""
    if "numbers" not in d.info:
        mine = sorted((r for r in w.off if r.group in ("WR", "TE", "RB") and (r.y0 > w.ball_y) == (side == "left")),
                      key=lambda r: (r.group == "RB", -abs(r.y0 - w.ball_y)))
        d.info["numbers"] = ([r.p for r in mine] + [None] * 3)[:3]
    return d.info["numbers"]


def _read_two(w: World, d: Body, t: float, los: float):
    """Règle de lecture : le défenseur regarde le #2 ou le #3 (vertical, dehors, dedans) puis prend un receveur, sa zone, ou aide en profondeur."""
    job = d.job
    role, cases, side = job.read
    one, two, three = _numbers(w, d, side)
    watched = two if role < 2 else three
    r2 = w.body(watched) if watched is not None else None
    seen = d.info.get("case")
    if seen is None:
        if r2 is None:
            seen = "in"
        else:
            out = (r2.y - r2.y0) * (1.0 if r2.y0 > w.ball_y else -1.0)
            if r2.x - los >= READ_DEPTH:
                seen = "vertical"
            elif out > 2.0:
                seen = "out"
            elif out < -2.5 or t > 1.7:
                seen = "in"
        if seen is None:                                     # rien de clair : il garde son coussin en regardant
            _backpedal(w, d, role, one, r2, t)
            return
        d.info["case"], d.info["decide"] = seen, t + d.info.get("zreact", 0.3)
    if t < d.info["decide"]:
        _backpedal(w, d, role, one, r2, t)
        return
    if w.rng.random() < _misread_odds(d.p, w.cov_id):
        seen = w.rng.choice([c for c in ("vertical", "out", "in") if c != seen])
    if role == 2:
        take = (cases.get("three") or CC.THREE)[seen]
    elif role == 3:
        take = "3" if seen == "vertical" else "help"
    else:
        take = cases[seen][role]
    rcv = {"1": one, "2": two, "3": three}.get(take)
    if rcv is not None and w.body(rcv) is not None:
        d.job = G.Job("man", rcv)
        d.info["matched"] = True
        d.info["lag"] = max(0.05, min(0.95, T2.MAN_LAG + T2.MAN_SLOPE * (70.0 - d.p.mix(man_coverage=.6, speed=.2, awareness=.2))))
        return
    if role == 2:                                            # zone courte devant le ballon
        d.job = G.Job("zone", x=job.x, y=job.y)
        return
    if role == 3:                                            # pas de vertical : il reste le dernier homme de son côté
        d.job = G.Job("zone", x=job.x, y=job.y, deep=True)
        return
    r1 = w.body(one) if one is not None else None            # aide : au-dessus du #1, à l'intérieur
    y = job.y if r1 is None else r1.y + (-2.0 if r1.y > w.ball_y else 2.0)
    d.job = G.Job("zone", x=job.x, y=y, deep=True)
    d.info["over"] = r1


def _double_team_target(w: World, d: Body, max_dist: float = 40.0) -> Optional[Body]:
    """Le receveur en route que ce défenseur sans mission vient aider : le plus proche, les plus profonds d'abord à distance égale."""
    routes = [r for r in w.off if r.state == "route" and r.group in ("WR", "TE", "RB") and math.hypot(r.x - d.x, r.y - d.y) <= max_dist]
    return min(routes, key=lambda r: math.hypot(r.x - d.x, r.y - d.y) - 0.15 * (r.x - w.los)) if routes else None


LANE_KEEP = 0.25           # zone profonde de côté : part du chemin faite vers une menace à l'intérieur
CARRY = 13.0               # zone courte : jusqu'où il accompagne une route verticale (yards depuis sa place)
DEEP_OVER, DEEP_RUN = 5.0, 0.35      # dernier défenseur : yards gardés au-dessus du receveur, et ce qu'il y ajoute selon sa vitesse
MAN_STEM, MAN_TOP, MAN_LEAD = 3.0, 1.5, 0.2      # individuelle : profondeur sous laquelle une cassure n'est peut-être qu'un départ ; yards gardés au-dessus de lui ensuite ; anticipation
SPLIT = 0.42               # ... part du chemin qu'il fait vers le deuxième
CARRY_LEAD = 0.35          # ... ce qu'il anticipe de la vitesse du receveur qu'il accompagne
SAT_DOWN, SAT_CUSHION = 3.0, 2.5          # zone profonde : vitesse sous laquelle un receveur est « posé », et yards que le corner garde derrière lui
SLIDE, SLIDE_SEE = 4.5, 13.0          # zone courte vide : yards qu'il s'autorise à glisser, et jusqu'où il regarde
HOOK_REACH = 5.0           # zone courte : un receveur qui monte à cette distance de lui est à lui, il se retourne et court avec
CB_OVER = 1.5              # le corner, seul sur son côté, reste assez près pour jouer aussi la route qui s'arrête
CB_OUT = 0.5              # corner en zone profonde : un demi-yard à l'extérieur du #1


MAN_DRIVE = True
RUB_R, RUB_SLOW, RUB_FACTOR, RUB_X = 1.6, 0.45, 0.35, 7.0          # croisement : distance du corps gênant, temps perdu (secondes), vitesse pendant ce temps, profondeur où ça se joue


def _belongs_outside(w: World, d: Body, r: Body) -> bool:
    """Le receveur le plus large de son côté est au corner : un défenseur intérieur ne quitte pas sa zone pour l'accompagner."""
    side = 1.0 if r.y0 > w.ball_y else -1.0
    if any(o is not r and o.group in ("WR", "TE") and (o.y0 - r.y0) * side > 0.0 for o in w.off):
        return False
    return any(c is not d and c.group == "CB" and (c.y0 - d.y0) * side > 2.0 for c in w.dfn)


def _banjo(w: World, los: float) -> None:
    """
    Individuelle : deux receveurs du même côté se croisent au départ (switch, rub, stack). Les deux défenseurs qui se parlent s'échangent leurs hommes : celui de dehors
    prend celui qui sort, celui de dedans prend celui qui rentre. Il faut l'avoir vu tous les deux : c'est l'awareness du moins attentif qui compte. Sinon chacun suit
    le sien au milieu du trafic.
    """
    men = [(d, w.body(d.job.target)) for d in w.dfn if d.job is not None and d.job.kind == "man" and not d.info.get("matched") and d.group in ("CB", "S") and d.state != "down"]
    men = [(d, r) for d, r in men if r is not None and r.group in ("WR", "TE") and r.state == "route"]
    for i, (d, r) in enumerate(men):
        for e, q in men[i + 1:]:
            pair = frozenset((id(d), id(e)))
            if pair in w.banjos or (r.y0 - w.ball_y) * (q.y0 - w.ball_y) <= 0.0 or abs(r.y0 - q.y0) > BANJO_SPLIT or min(r.x, q.x) > los + BANJO_X:
                continue
            if (r.y - q.y) * (r.y0 - q.y0) >= 0.0 or abs(r.vy - q.vy) < 4.0:          # ils ne se sont pas encore croisés, ou pas franchement
                continue
            w.banjos.add(pair)
            if (d.y - e.y) * (r.y - q.y) >= 0.0:                                       # déjà chacun devant le bon homme
                continue
            seen = min(d.attr("awareness"), e.attr("awareness"))
            if w.rng.random() < R.clip(BANJO + 0.015 * (seen - 75.0), 0.1, 0.9):
                d.job, e.job = G.Job("man", q.p), G.Job("man", r.p)
                for b, m in ((d, q), (e, r)):
                    b.info["rubbed"], b.info["lag"] = 0.0, min(b.info.get("lag", 0.3), BANJO_LAG)
                w.mark("banjo", player=d.p.id, on=e.p.id)


BANJO, BANJO_LAG = 0.55, 0.15          # échange réussi pour deux défenseurs moyens, et retard au plus sur le nouveau receveur (il le voit venir)
BANJO_SPLIT, BANJO_X = 9.0, 7.0        # receveurs assez proches au départ, et profondeur au-delà de laquelle c'est trop tard


def _traffic(w: World, d: Body, r: Body) -> bool:
    """
    Couverture individuelle : son receveur traverse le terrain et il doit passer au milieu des autres (croisées, rub). Un corps sur son chemin l'oblige à le
    contourner : il perd un pas ou deux. Un défenseur agile qui lit bien passe mieux. Vrai s'il est en train de contourner quelqu'un.
    """
    if w.t < d.info.get("rubbed", 0.0):
        d.steer(r.x, r.y, factor=RUB_FACTOR, arrive=False)
        return True
    if r.x > w.los + RUB_X or abs(r.vy) < 3.0 or abs(r.vy) < abs(r.vx):
        return False
    for b in w.off + w.dfn:
        if b in (d, r) or b.pair is not None or b.state in ("down", "block") or b.group in ("OL", "DL", "QB") or id(b) in d.info.setdefault("rubs", set()):
            continue
        ahead = (b.x - d.x) * d.vx + (b.y - d.y) * d.vy
        if ahead > 0.0 and d.dist(b) < RUB_R:
            d.info["rubs"].add(id(b))
            d.info["rubbed"] = w.t + RUB_SLOW * R.clip(1.0 - 0.02 * (d.p.mix(agility=.5, awareness=.5) - 75.0), 0.5, 1.5)
            w.mark("rub", player=d.p.id, on=b.p.id)
            return True
    return False


def _cover_step(w: World, d: Body, qb: Body, t: float, los: float):
    job = d.job
    d.inside = True
    if d.state == "down":
        d.hold(0.3)
        return
    if job is None:
        d.hold(0.5)
        return
    if t < d.info.get("bail", 0.0):                         # il montrait le blitz : le temps de se retourner et de reculer
        d.hold(0.5)
        return
    if job.kind == "rush":
        if _rush_path(w, d, t, los):
            return
        if t < d.info.get("bite", 0.0):                     # la ligne joue d'abord la fausse course
            d.steer(los + 0.3, d.y, factor=0.5)
            return
        side = 1.0 if d.y > qb.y else -1.0
        edge = abs(d.y0 - G.MID) > 4.5 and d.x > qb.x + 2.5
        d.steer(qb.x, qb.y + (1.6 * side if edge else 0.0), arrive=False)
        return
    jump = d.info.get("jump")
    if jump is not None and t > jump[1] and jump[0].state in ("route", "ball"):          # il a reconnu le jeu : il quitte sa place et coupe la route du receveur
        x, y = _cut_off(d, jump[0], los)
        cut = jump[0].wp > _last_cut(jump[0])                    # avant la cassure il s'installe et l'attend ; après, il court avec lui
        d.steer(x, G.clamp(y, 1.0, G.FIELD_W - 1.0), arrive=not cut or jump[0].speed < 2.0, v_end=max(jump[0].speed, 1.0) if cut else None)
        return
    bite = d.info.get("bite", 0.0)
    if bite and t < bite and t > 0.35 and job.kind != "rush" and any(r.state == "route" and r.group in ("WR", "TE") and r.x > d.x - 1.0 and r.x > los + 1.0 and r.dist(d) < 5.0 for r in w.off):
        bite = d.info["bite"] = t                              # un receveur le dépasse : ce n'est pas une course, il se retourne
    if bite and t < bite:                                    # mord à la fausse course : avance vers la ligne
        d.steer(los + 1.0, d.y + 0.3 * (w.ball_y - d.y), factor=0.7)
        return
    fake = d.info.get("fake")
    if fake is not None:                                         # il a déjà vu la route de base : il saute la première cassure, et le receveur repart derrière lui
        if fake.state == "route" and fake.wp <= 1 and len(fake.route) > 2:
            (ax, ay), (bx, by) = fake.route[0], fake.route[1]
            ux, uy = _unit(bx - ax, by - ay)
            d.steer(bx + FAKE_STEP * ux, G.clamp(by + FAKE_STEP * uy, 1.0, G.FIELD_W - 1.0), arrive=False, v_end=5.0)
            return
        d.info.pop("fake")
        d.stun = max(d.stun, FAKE_STUN)
    rob = d.info.get("rob")
    if rob is not None and job.kind == "man":                    # son homme a fini par sortir : il l'a vu, il revient à lui
        mine = w.body(job.target)
        if mine is not None and mine.state == "route" and t > mine.info.get("slipped", 99.0) + d.info.get("zreact", 0.3):
            d.info.pop("rob")
            rob = None
    if rob is not None and rob.state in ("route", "ball"):       # son receveur est resté bloquer : il vole la passe, entre le QB et le receveur qu'il aide
        ux, uy = _unit(qb.x - rob.x, qb.y - rob.y)
        d.steer(max(los + 4.0, rob.x + ROB * ux + 0.3 * rob.vx), G.clamp(rob.y + ROB * uy + 0.3 * rob.vy, 1.0, G.FIELD_W - 1.0), arrive=False, v_end=max(rob.speed, 1.0))
        return
    if job.kind == "man":
        r = w.body(job.target)
        if w.green_dog and r is not None and r.group in ("RB", "TE") and not d.info.get("matched") and _green_dogs(w, d, r, t):
            return
        if d.info.get("rob") is None and w.protect and not w.green_dog and r is not None and r.state != "route" and not d.info.get("matched") and t >= d.info.get("zreact", 0.3):
            help_on = _double_team_target(w, d)                      # son receveur reste bloquer : il vient doubler le receveur le plus dangereux
            if help_on is not None:
                d.info["rob"] = help_on
        if r is not None and d.info.get("matched"):          # zone « match » ou règle : il suit le receveur qu'il a pris
            hx, hy = _ghost(r, _trail(r, d, t, d.info.get("lag", 0.3)), (r.x, r.y))
            lead = 1.5 + 0.35 * max(0.0, r.vx) if hx - los > READ_DEPTH else 0.3
            d.steer(hx + lead, hy, arrive=False, v_end=max(r.speed, 1.0))
            return
        if r is None:
            d.hold(0.5)
            return
        hx, hy = _ghost(r, _trail(r, d, t, d.info.get("lag", 0.3)), (r.x0, r.y0))
        # coussin de départ qui se referme (le défenseur recule en miroir au lieu de foncer sur son receveur), puis il colle à la trace
        if _bites_cut(d, r, t):
            return
        cushion = max(0.6, (d.x0 - r.x0) - 1.5 * t)
        if r.info.get("broke") is not None:                   # il a cassé : plus de profondeur à garder, il vient dans la hanche
            cushion = max(0.3, cushion * (1.0 - R.clip((t - r.info["broke"] - CLOSE_FROM) / CLOSE_TIME, 0.0, 1.0)))
        tx = max(hx + cushion + 0.35 * max(0.0, r.vx), d.x0 - 1.0)   # recule en anticipant la vitesse du receveur, ne redescend jamais
        if _traffic(w, d, r):
            return
        if r.group == "RB" and r.x < los + 1.0 and not d.info.get("green"):          # le back est encore derrière la ligne : le défenseur le suit de côté sans entrer dans le champ arrière, il l'attend à la sortie
            d.steer(max(los + 2.5, min(d.x0, los + 5.0)), G.clamp(hy + 0.45 * r.vy, 1.0, G.FIELD_W - 1.0), arrive=False, v_end=max(r.speed, 1.0))
            return
        if MAN_DRIVE and abs(r.vy) > 3.0 and abs(r.vy) > abs(r.vx):          # il a cassé vers l'intérieur ou l'extérieur : le défenseur quitte son coussin et vient dans sa hanche
            low = d.x0 - 1.0 if r.x < los + MAN_STEM else hx + MAN_TOP          # il casse au départ : ça peut encore monter, il glisse de côté sans perdre sa profondeur
            d.steer(max(hx + 0.4 + MAN_LEAD * max(0.0, r.vx), min(d.x, low)), hy, arrive=False, v_end=max(r.speed, 1.0))
            return
        d.steer(tx, hy, arrive=False, v_end=max(r.speed, 1.0))
        return
    # zone (et safety libre) : on recule vers le landmark, puis on se place sur le receveur le plus menaçant de la zone
    if job.read:
        _read_two(w, d, t, los)
        return
    lx, ly = min(job.x, DEEPEST), job.y
    if job.deep and d.group == "CB" and abs(ly - w.ball_y) > 8.0:          # corner en tiers ou en quart : il recule au-dessus du #1, pas le long de la touche
        side = 1.0 if ly > w.ball_y else -1.0
        one = max((r for r in w.off if r.group in ("WR", "TE") and r.state in ("route", "ball") and (r.y - w.ball_y) * side > 2.0 and (t < 1.0 or r.x > los + 5.0)), key=lambda r: (r.y - w.ball_y) * side, default=None)          # celui qui file dans le flat n'est plus à lui
        if one is not None:
            ly = G.clamp(one.y + CB_OUT * side, min(ly, w.ball_y + 8.0 * side), max(ly, w.ball_y + 8.0 * side))
            if one.x > los + 7.0:                                    # deux verticales dans son tiers : il se place entre les deux et partira sur le ballon
                two = max((r for r in w.off if r is not one and r.state == "route" and r.x > los + 7.0 and r.vx > 4.0 and 4.0 < (r.y - w.ball_y) * side < (one.y - w.ball_y) * side), key=lambda r: r.x, default=None)
                if two is not None:
                    ly += SPLIT * (two.y - ly)
    if t < d.info.get("zreact", 0.3) + 0.4:
        d.steer(lx, ly, factor=0.85)
        return
    radius = 11.0 if job.deep else 7.5
    threat, tscore = None, -1e9
    for r in w.off:
        if r.state != "route" and not (r.state == "ball" and r.info.get("route") not in SCREEN_ROUTES):          # le ballon est parti mais il ne l'a pas encore vu : il garde son receveur
            continue
        if job.deep:                                         # zone profonde : les receveurs qui montent dans son couloir
            if r.x < los + 6.0 or abs(r.y - ly) > radius or lx - r.x > 14.0:
                continue
            score = r.x + 0.5 * max(0.0, r.vx) - 0.3 * abs(r.y - ly)
        else:
            if id(r) in d.info.get("let", ()):
                continue
            dist = math.hypot(r.x - lx, r.y - ly)
            if dist > (CARRY if r.vx > 5.5 and (abs(r.y - ly) < 6.0 and d.x > r.x - 2.0 or r is d.info.get("carry")) else radius):
                continue
            score = -dist - 0.3 * max(0.0, r.x - lx) + (4.0 if r is d.info.get("carry") and r.vx > 4.0 else 0.0)
        if score > tscore:
            threat, tscore = r, score
    if threat is None:
        help_on = _double_team_target(w, d, max_dist=radius * 1.8) if w.protect and not job.deep else None     # protection max, personne dans sa zone (hors zones profondes : elles gardent le fond) : il glisse vers le receveur le plus proche
        if help_on is not None:
            ux, uy = _unit(qb.x - help_on.x, qb.y - help_on.y)          # dans la trajectoire, sous le receveur
            d.steer(max(los + 4.0, lx + 0.75 * (help_on.x + ROB * ux - lx)), ly + 0.75 * (help_on.y + ROB * uy - ly), factor=0.9)
        else:
            near = None if job.deep else min((r for r in w.off if r.state in ("route", "ball") and r.group in ("WR", "TE") and r.x > los + 2.5 and id(r) not in d.info.get("let", ()) and abs(r.y - ly) < SLIDE_SEE), key=lambda r: abs(r.y - ly), default=None)
            if near is not None:                                     # personne chez lui : il ne garde pas de l'herbe, il glisse vers le receveur le plus proche sans quitter sa zone
                d.steer(max(lx, min(near.x - 1.0, lx + 4.0)), ly + R.clip(near.y - ly, -SLIDE, SLIDE), factor=0.8)
            else:
                d.steer(lx, ly, factor=0.8)
        return
    if not job.deep and threat.group != "RB" and threat.vx > 5.0 and abs(threat.y - d.y) < HOOK_REACH and -1.0 < threat.x - los < 14.0 and d.x > threat.x - 3.5 and not _belongs_outside(w, d, threat):
        d.info["carry"] = threat
    if job.match:
        d.job = G.Job("man", threat.p)
        d.info["matched"], d.info["lag"] = True, T2.MAN_LAG
    if threat.dist(d) < SELL_NEAR and _bites_cut(d, threat, t):          # en zone aussi, celui qui a les yeux sur lui suit la feinte
        return
    if job.deep:                                             # reste au-dessus du receveur (coussin) et dans son couloir
        tx = min(DEEPEST, max(lx - 1.0, threat.x + (CB_OVER if d.group == "CB" else DEEP_OVER) + DEEP_RUN * max(0.0, threat.vx)))          # plus profond que le plus profond : il se retourne et court avant d'être dépassé
        also = [r.y for r in w.off if r is not threat and r.state == "route" and r.x > threat.x - 6.0 and r.x > los + 8.0 and abs(r.y - ly) <= radius]
        aim = threat.y if not also else (threat.y + min(also, key=lambda y: abs(y - w.ball_y))) / 2.0          # deux routes profondes chez lui : il se place entre les deux, prêt à partir sur le ballon
        if threat is not d.info.get("over") and (aim - ly) * (w.ball_y - ly) > 0.0 and abs(ly - w.ball_y) > 4.0:          # la menace est à l'intérieur de son couloir : il glisse un peu, mais garde le levier extérieur ; il partira sur le ballon
            aim = ly + LANE_KEEP * (aim - ly)
        ty = G.clamp(aim, ly - radius, ly + radius)
        if d.group == "CB" and threat.speed < SAT_DOWN and threat.x < d.x and not also and threat.x > los + 6.0:          # son receveur s'est arrêté devant lui et personne ne monte : il plante et revient dessus
            d.steer(threat.x + SAT_CUSHION, threat.y, arrive=True)
            return
        d.steer(tx, ty, arrive=False, v_end=max(threat.vx, 0.0) if threat.vx > 3.0 else 0.0 if tx - d.x < 0.5 else None)
        return
    hx, hy = _ghost(threat, _trail(threat, d, t, d.info.get("zreact", 0.3)), (threat.x, threat.y))
    if threat is d.info.get("carry") and abs(threat.vy) > 0.7 * threat.vx and threat.x > los + 8.0:          # il casse au-dessus de lui (corner, post) : c'est aux safeties, il revient dans sa zone
        d.info["carry"] = None
        d.info["let"] = d.info.get("let", ()) + (id(threat),)
        d.steer(lx, ly, factor=0.8)
        return
    if threat is d.info.get("carry") and threat.vx > 4.0 and threat.x < lx + CARRY:          # il monte vers lui : il ne descend pas à sa rencontre, il se met sur sa route, se retourne et court avec
        d.steer(max(d.x, threat.x + 1.0 + CARRY_LEAD * threat.vx), threat.y + 0.2 * threat.vy, arrive=False, v_end=threat.speed)
        return
    ux, uy = _unit(qb.x - hx, qb.y - hy)
    tx, ty = hx + ux * 1.2, hy + uy * 1.2
    tx = max(tx, los + 3.0)                                      # un défenseur de zone n'entre pas dans le champ arrière : il attend la route devant la ligne
    far = CARRY if threat.vx > 5.5 and (abs(threat.y - ly) < 6.0 or threat is d.info.get("carry")) else radius * 1.25          # une route verticale dans sa zone : il l'accompagne jusqu'aux safeties au lieu de la laisser filer
    if math.hypot(tx - lx, ty - ly) > far:
        ux, uy = _unit(tx - lx, ty - ly)
        tx, ty = lx + ux * far, ly + uy * far
    d.steer(tx, ty, arrive=far != CARRY, v_end=threat.speed if far == CARRY else None)


def _fly(w: World, qb: Body, bx: float, by: float, vb: float, receiver: Optional[Body]):
    T = math.hypot(bx - qb.x, by - qb.y) / vb
    w.flight = (qb.x, qb.y, bx, by, w.t, w.t + T)
    w.holder = None
    w.mark("throw", x=round(bx, 1), y=round(by, 1))
    return T


def _spread_sd(air: float) -> float:
    """Imprécision (yards) d'une passe selon sa profondeur."""
    pts = ((5.0, T2.ERR_SHORT), (13.0, T2.ERR_MID), (24.0, T2.ERR_DEEP))
    if air <= pts[0][0]:
        return pts[0][1]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if air <= x1:
            return y0 + (y1 - y0) * (air - x0) / (x1 - x0)
    return pts[-1][1]


ARM_RANGE = 0.4            # yards de portée en plus par point de bras
ARM_EASY, ARM_LOSS = 0.12, 0.010        # par point de bras au-dessus de la moyenne : yards de plus qu'il lance sans forcer, et précision perdue en moins au-delà


def _arm_strain(dist: float, arm: float) -> float:
    """Le lancer long se paie en précision, dès qu'il faut forcer : un gros bras force plus tard et moins, il est donc plus précis en profondeur (1 : il ne force pas)."""
    more = arm - R.QB_REF["arm_talent"]
    return 1.0 + T2.ERR_DIST * R.clip(1.0 - ARM_LOSS * more, 0.5, 1.8) * max(0.0, dist - T2.ERR_DIST_FROM - ARM_EASY * more) / 10.0


CROWD_R = 2.4               # défenseur assez près du point de chute pour se mêler au ballon, en plus du premier (yards)
CROWD_ARMS, CROWD_HIT = 0.9, 0.86          # chaque défenseur de plus : des bras en plus pour casser la passe ; et la part des ballons gardés malgré le choc


ANGLE_SHIFT = 5.5          # texas : le back coupe à 5 yards, juste derrière les linebackers, pas au niveau des safeties
DROP_SPAN = 9.0           # recul moyen du QB : une passe droit devant de 10 yards après la ligne fait 19 yards
BACK_SWING = ((0.0, 4.0), (1.5, 9.0), (4.5, 13.0), (9.0, 14.5))          # swing : en arc derrière la ligne, puis il remonte le long de la touche
BACK_FLAT = ((-1.5, 4.0), (0.5, 9.0), (2.5, 14.0))


def _throw_and_catch(w: World, qb: Body, r: Body, qbp, depth: str, vb: float, acc_mix: float, pressured: bool, ctx: Dict[int, float],
                     flags: List[str], reads, matchups, los: float, boot: bool, concept: PassConcept):
    rng = w.rng
    cx = ctx.get(id(r.p), 0.0)
    px, py, T = _aim(w, qb, r, vb)
    depth = "short" if px - los < 8.0 else "intermediate" if px - los < 18.0 else "deep"          # la vraie profondeur du lancer, pas celle du jeu : un checkdown sur un jeu long reste une passe courte
    span = math.hypot(px - qb.x, py - qb.y)                      # la vraie longueur du lancer : une out de 10 yards côté opposé est un ballon de 30 yards
    sd = _spread_sd(max(px - los, span - DROP_SPAN)) * max(0.4, T2.ERR_BASE + T2.ERR_ACC * (T2.ERR_QB - acc_mix)) * (T2.ERR_PRESSURE if pressured else 1.0) * (max(1.0, T2.SPRINT_ERR - T2.SPRINT_ERR_AGILITY * (qb.p["agility"] - 75.0)) if boot and not concept.play_action else 1.0) * _arm_strain(span, qb.p["arm_talent"])
    bx, by = px + rng.gauss(0.0, sd * 1.15), py + rng.gauss(0.0, sd)
    bet = r.info.get("qb_way") if r.info.get("route") in G.OPTION_ROUTES and not r.info.get("read_done") else None          # lancé avant sa lecture : la fin sur laquelle le QB parie
    T = _fly(w, qb, bx, by, vb, r)
    t_land = w.t + T
    r.state, r.inside = "ball", False
    passed = [d for d in w.dfn if d.job is not None and d.job.kind == "rush"] if r.info.get("route") in SCREEN_ROUTES else None      # rushers laissés passer
    react_extra = T2.CTX_LAG * cx
    for d in w.dfn:
        d.info["ball_t"] = w.t + max(0.05, d.react + react_extra - (UNSEEN_JUMP if d.info.get("unseen") else 0.0))          # celui que le QB n'a pas vu lisait ses yeux : il part plus tôt
    cuts = r.wp <= _last_cut(r)                                       # la cassure est encore à venir
    # vol du ballon
    tried: set = set()
    while w.t < t_land - 1e-6:
        w.t += DT
        if (w.t >= t_land - 0.75 * T or r.dist_to(bx, by) < 6.0) and not _blind_to_ball(w, r, bet):
            left = max(DT, t_land - w.t)
            pace = r.dist_to(bx, by) / left                                   # il règle sa course pour arriver en même temps que le ballon, sans s'arrêter pour l'attendre
            _break_to_ball(r, bx, by, w.t)
            r.steer(bx, by, factor=G.clamp(pace / max(r.vmax, 1.0), 0.25, 1.0), arrive=False, acc_mult=1.0 if "finds_ball" in r.info else _cut_acc(r, w.t))          # les mêmes appuis que sur sa route : le QB a lancé là où ils le mènent
        else:
            _option_read(w, r); _route_step(r, w.t)
        for b in w.off:
            if b is r or b is qb or b.pair is not None:
                continue
            if b.state == "route":
                _option_read(w, b); _route_step(b, w.t)
            elif b.state == "screen":                                       # le convoi continue d'avancer pendant que le ballon vole
                _screen_lead(w, b, r, skip=passed)
            else:
                b.hold(0.6)
        if passed is not None:
            _new_blocks(w, r, "run", 0.0, False, states=("screen",), skip=passed)
        qb.hold(0.5)
        for d in w.dfn:
            if d.pair is not None:
                continue
            if d.job is not None and d.job.kind == "man" and d.job.target is r.p:          # il regarde son receveur, pas le QB
                if _still_sold(d, r, w.t):                            # il croit encore à l'ancienne route : le ballon est parti sans lui
                    continue
                if r.info.get("broke") is None and cuts and w.t < t_land - 0.35 * T:          # lancé avant la cassure : rien ne lui dit encore où va la route
                    _cover_step(w, d, qb, w.t, los)
                    continue
            if w.t >= d.info["ball_t"] and d.job is not None and d.job.kind != "rush":
                reach = d.vmax * max(0.0, t_land - w.t) + 3.0
                if d.dist_to(bx, by) < reach:                    # fond sur le point de réception (sans s'arrêter : il veut plaquer)
                    d.steer(bx, by, arrive=False, v_end=4.0)
                else:
                    _pursue(w, d, r, factor=0.9)
            else:
                _cover_step(w, d, qb, w.t, los)
        _update_pairs(w, (qb.x, qb.y), None, w.ball_y)
        for b in w.off:                                              # tant qu'un défenseur n'a pas vu partir le ballon, il suit encore son receveur
            if b.state in ("route", "ball"):
                b.hist.append((b.x, b.y))
        w.frame()
        tip = _tipped(w, qb, tried, bx, by) if passed is None else None
        if tip is not None:
            tx, ty, _ = w.ball()
            w.flight, w.rest = None, (tx, ty)
            matchups.update(open=round(reads[-1]["open"] if reads else 0.0, 1), sep_at_catch=0.0, air=int(round(bx - los)))
            if tip.job is None or tip.job.kind != "rush":
                if rng.random() < TIP_INT * R.clip((tip.p.mix(catching=.6, awareness=.4) - 40) / 45, 0.2, 1.4):
                    return _interception(w, qb, r.p, tip, flags, reads, matchups, int(round(tx - los)), tx, ty, los)
            w.mark("breakup", player=tip.p.id, how="tip")
            return _finish(R.PassResult("incomplete", 0, qbp, r.p, tip.p, flags + ["tipped"], reads, matchups, air_yards=int(round(bx - los))), w, qb, w.ball_y)
    w.flight = None
    w.rest = (bx, by)
    air = int(round(bx - los))
    rp = r.p
    dr = r.dist_to(bx, by)
    best_d, dd = None, 99.0
    for d in w.dfn:
        if d.job is not None and d.job.kind == "rush" and d.pair is not None:
            continue
        dist = d.dist_to(bx, by)
        if dist < dd:
            best_d, dd = d, dist
    matchups.update(open=round(reads[-1]["open"] if reads else 0.0, 1), sep_at_catch=round(dd - dr, 1), air=air)
    defender = best_d.p if best_d is not None else None
    bold, fav = 1.0, getattr(w, "fav", None)
    if "gunslinger" in qbp.traits:
        bold *= R.GUN_INT
    if pressured and "checkdown" in qbp.traits:
        bold *= R.CHECK_INT
    if defender is not None and "gambler" in defender.traits:
        bold *= R.GAMBLE_INT
    if rp is fav and dd < T2.PLAY_R:
        bold *= R.FAV_FORCED_INT
    out_of_field = by < 0.0 or by > G.FIELD_W or bx > 110.0
    d_catch = best_d.p.mix(catching=.6, awareness=.4) if best_d is not None else 50.0
    # 1. balle hors de portée du receveur
    if dr > T2.CATCH_R + 0.6 or out_of_field:
        if best_d is not None and dd < T2.PLAY_R and not out_of_field and rng.random() < bold * T2.INT_STRAY * T2.INT_DEPTH.get(depth, 1.0) * R.clip((d_catch - 40) / 50, 0.2, 1.2) * _int_pos(best_d):
            return _interception(w, qb, rp, best_d, flags, reads, matchups, air, bx, by, los)
        behind = None if out_of_field else _sails(w, qb, bx, by, best_d)          # le ballon continue sa course au-delà du point visé : le défenseur placé derrière
        if behind is not None and rng.random() < bold * SAIL_INT * R.clip((behind.p.mix(catching=.6, awareness=.4) - 40) / 45, 0.2, 1.2) * _int_pos(behind):
            flags.append("sailed")
            return _interception(w, qb, rp, behind, flags, reads, matchups, int(round(behind.x - los)), behind.x, behind.y, los)
        w.mark("incomplete")
        res = R.PassResult("incomplete", 0, qbp, rp, defender, flags, reads, matchups, air_yards=air)
        return _finish(res, w, qb, w.ball_y)
    contested = best_d is not None and dd < T2.PLAY_R + 0.7
    crowd = [d for d in w.dfn if contested and d is not best_d and d.state != "down" and not (d.job is not None and d.job.kind == "rush" and d.pair is not None) and d.dist_to(bx, by) < CROWD_R]
    matchups["defenders"] = int(contested) + len(crowd)
    if crowd:
        w.mark("crowd", player=rp.id, n=1 + len(crowd))
    p_c = R.clip(T2.CATCH_BASE + T2.CATCH_SKILL * (rp["catching"] - 85.0) - T2.CATCH_DIST * max(0.0, dr - 0.8), 0.05, 0.98)
    if contested:
        d_skill = best_d.p.mix(man_coverage=.35, zone_coverage=.25, catching=.2, size=.2)
        d_skill = R.coverage_value(best_d.p, d_skill)
        r_skill = R.receiver_value(rp, rp.mix(catching=.45, size=.3, route__running=.1, awareness=.15))
        z = T2.CONTEST_BIAS + (dr - dd) * T2.CONTEST_DIST + (d_skill - r_skill) / T2.CONTEST_SCALE - BIG_BODY * _heft_edge(r, best_d) * (r.group in ("WR", "TE")) - 0.05 * cx + CROWD_ARMS * sum(1.0 - 0.5 * d.dist_to(bx, by) / CROWD_R for d in crowd)
        if rng.random() < logistic(z):
            p_int = T2.INT_SHARE * T2.INT_DEPTH.get(depth, 1.0) * R.clip((d_catch - 40.0) / 45.0, 0.2, 1.3) * (1.3 if dd < dr else 0.75) * _int_pos(best_d)
            if rng.random() < p_int * bold:
                return _interception(w, qb, rp, best_d, flags, reads, matchups, air, bx, by, los)
            lucky = _ricochet(w, bx, by, best_d)                      # dévié à la réception, il reste en l'air : il est à celui qui traîne à côté
            if lucky is not None and rng.random() < bold * POP_INT * R.clip((lucky.p.mix(catching=.6, awareness=.4) - 40) / 45, 0.2, 1.2):
                flags.append("tipped")
                return _interception(w, qb, rp, lucky, flags, reads, matchups, air, bx, by, los)
            w.mark("breakup", player=best_d.p.id)
            dpi = rng.random() < R.Tuning.DPI_RATE[depth] * T2.DPI_MULT
            res = R.PassResult("incomplete", 0, qbp, rp, defender, flags + (["dpi"] if dpi else []), reads, matchups, dpi=dpi, air_yards=air)
            return _finish(res, w, qb, w.ball_y, broken=True)
        p_c *= 0.88 * (CROWD_HIT + 0.002 * (rp.mix(size=.5, trucking=.5) - 75.0)) ** len(crowd)          # il voit venir le choc : un receveur costaud garde mieux le ballon
    if rp is fav:
        p_c += R.FAV_COMP
    if contested and "big_hitter" in best_d.p.traits:
        p_c -= R.HIT_BREAK_2D
    if rng.random() >= p_c:
        lucky = _ricochet(w, bx, by, None)                         # échappé dans les mains : il rebondit, parfois vers un défenseur
        if lucky is not None and rng.random() < DROP_INT * R.clip((lucky.p.mix(catching=.6, awareness=.4) - 40) / 45, 0.2, 1.2):
            flags.append("tipped")
            return _interception(w, qb, rp, lucky, flags, reads, matchups, air, bx, by, los)
        w.mark("drop", player=rp.id)
        res = R.PassResult("incomplete", 0, qbp, rp, defender, flags, reads, matchups, air_yards=air)
        return _finish(res, w, qb, w.ball_y)
    # 2. réception puis yards après la réception
    w.mark("catch", player=rp.id)
    r.x, r.y = bx + (r.x - bx) * 0.3, by + (r.y - by) * 0.3
    slow = {"short": T2.SLOW_SHORT, "intermediate": T2.SLOW_MID, "deep": T2.SLOW_DEEP}[depth]                               # la réception coûte de la vitesse (surtout en extension sur une passe longue)
    if r.group == "RB":
        slow = T2.RB_SLOW
        for d in w.dfn:                                       # leur attention était sur les receveurs plus loin : un temps de retard (sauf ceux qui ont lu l'écran)
            if d.dist(r) < T2.RB_REACT_R and "screen_read" not in d.info:
                d.stun = max(d.stun, T2.RB_REACT)
    r.vx, r.vy = r.vx * slow, r.vy * slow
    w.holder = r
    r.state = "carrier"
    for d in w.dfn:
        if d.job is not None and d.job.kind == "rush" and d.pair is not None:
            w.release(d.pair, "o")
    if contested and "gambler" in best_d.p.traits and rng.random() < R.GAMBLE_BEATEN * 2:      # il a sauté sur la route et l'a ratée : il est battu
        best_d.stun = 1.6
    screen_catch = r.info.get("route") in SCREEN_ROUTES                      # sur un écran le back n'est pas seul face aux linebackers : ses blocs sont devant lui
    yac_ctx = 0.4 * cx + T2.YAC_CTX + (T2.YAC_SHORT if depth == "short" else 0.0) - (T2.RB_YAC if r.group == "RB" and not screen_catch else 0.0) - T2.SCREEN_YAC.get(r.info.get("route"), 0.0)
    tackler, how = _carry(w, r, yac_ctx, flags, w.t + 10.0)
    if how == "touchdown":
        yards = int(100 - los)
    else:
        yards = int(round(min(r.x, 100.0) - los))
    if yards - air >= 12:
        flags.append("explosive")
    if how == "out_of_bounds":
        flags.append("out_of_bounds")
    res = R.PassResult("complete", min(yards, int(100 - los)), qbp, rp, defender, flags, reads, matchups, air_yards=air)
    res.tackler, res.helper = tackler.p if tackler is not None else None, _helper(w, r, tackler)
    if how == "tackled" and los + yards < 100 and rng.random() < R.fumble_chance(R.Tuning.CATCH_FUMBLE_RATE, rp) * R.punch(tackler.p if tackler is not None else None):
        res.fumble = _lost_ball(w, r, tackler, los + yards)
        res.fumble_lost = not res.fumble.kept
        if res.fumble.kept:
            res.yards = int(res.fumble.x - los)
    _show_fall(w, r)
    end_y = r.y                                              # le reste n'est que de l'image
    if res.fumble is not None and w.rec.on:
        _show_fumble(w, r, tackler, res.fumble)
    w.mark("end", how=how)
    w.frame()
    res.motion = getattr(w, "motion", None)
    res.holds = w.holds
    res.trace = w.rec.export(slow=not w.st)
    res.end_y = end_y
    return res


FEAR_THR = 3.5             # yards de fenêtre qu'un QB lucide exige en plus face au corner qu'on évite


def _shadowed(w: World, d: Body) -> Optional[Body]:
    """Le receveur que ce corner a en face de lui : son homme, ou en zone le receveur le plus large aligné devant lui."""
    if d.job is not None and d.job.kind == "man":
        return w.body(d.job.target)
    near = [r for r in w.off if r.group in ("WR", "TE") and r.state == "route" and abs(r.y0 - d.y0) < 6.0]
    return min(near, key=lambda r: abs(r.y0 - d.y0)) if near else None


KNOWN_REACT, KNOWN_LAG, BAITED = 0.12, 0.14, 0.35          # un défenseur qui reconnaît le concept : secondes gagnées sur le ballon et sur la route ; celui qui saute la route et tombe sur la feinte : secondes perdues


def _recognized(w: World, known: float, baited: float) -> None:
    """
    La défense a déjà vu ce concept dans le match (`known`, 0 à 1 : resolve.familiarity) : chaque défenseur en couverture le reconnaît ou non selon son awareness, et part plus
    tôt sur la route et sur le ballon. C'est aussi sa faiblesse : sur la contre-attaque du même concept (`baited` : double move après l'out, sluggo après la slant), celui qui
    croit reconnaître saute la route et se fait dépasser.
    """
    if known <= 0.0 and baited <= 0.0:
        return
    for d in w.dfn:
        if d.job is None or d.job.kind == "rush" or w.rng.random() >= R.clip(max(known, baited) * (0.6 + 0.02 * (d.attr("awareness") - 75.0)), 0.0, 0.95):
            continue
        if baited > known:
            d.info["duped"] = True
            d.info["lag"], d.info["zreact"] = min(0.95, d.info.get("lag", 0.3) + BAITED), d.info.get("zreact", 0.3) + BAITED
            continue
        d.info["knows"] = True
        d.react = max(0.05, d.react - KNOWN_REACT)
        d.info["lag"], d.info["zreact"] = max(0.05, d.info.get("lag", 0.3) - KNOWN_LAG), max(0.05, d.info.get("zreact", 0.3) - KNOWN_LAG)


JUMP_AT, JUMP_FAR = 0.9, 11.0           # instant où il part vers la route qu'il a reconnue, et distance d'où il peut y aller
JUMP_SHORT, JUMP_SIT = 8.0, 0.35        # route courte : il ne recule pas dans sa zone, il l'attend devant (sinon son élan l'emporte derrière elle)


FAKES = PR.FAKES          # routes qui vendent une première cassure avant de repartir en profondeur
FAKE_EARLY, FAKE_WAIT = 12.0, 0.5
FAKE_STEP, FAKE_STUN = 3.0, 0.50           # yards qu'il fait au-delà de la fausse cassure ; le temps de se retourner


def _jumpers(w: World, order, known: float) -> None:
    """Parmi ceux qui ont reconnu le concept, le mieux placé (deux si toute la défense le connaît) saute la première lecture du QB, là où la route casse."""
    for r in [b for b in w.off if b.state == "route" and b.info.get("route") in FAKES]:          # la feinte : celui qui attend l'ancienne route la saute
        near = [d for d in w.dfn if d.info.get("duped") and "fake" not in d.info and not (d.job.deep and d.group == "S") and d.dist_to(*r.route[0]) < JUMP_FAR]
        if near:
            d = min(near, key=lambda d: d.dist_to(*r.route[0]))
            d.info["fake"] = r
            w.mark("jump", player=d.p.id, on=r.p.id, fake=True)
    if known <= 0.0 or not order:
        return
    r = w.body(order[0])
    if r is None or not r.route:
        return
    x, y = r.route[-1]
    near = sorted((d for d in w.dfn if d.info.get("knows") and not (d.job.deep and d.group == "S") and min(d.dist_to(*q) for q in r.route) < JUMP_FAR), key=lambda d: min(d.dist_to(*q) for q in r.route))
    for d in near[:2 if known > 0.6 else 1]:
        d.info["jump"] = (r, JUMP_AT if x - w.los > JUMP_SHORT else JUMP_SIT)
        w.mark("jump", player=d.p.id, on=r.p.id)


BUBBLE_AT = .45             # instant où le QB lance une bulle
CUT_WAIT, CUT_LEAD, CUT_DRIFT = 2.0, 0.50, 0.20          # il attend juste après la dernière cassure (yards), puis se colle devant le receveur (secondes d'avance)


def _last_cut(r: Body) -> int:
    """Indice du dernier vrai changement de direction de la route (les points de passage d'une même course n'en sont pas) ; -1 = course droite."""
    pts = [(r.x0, r.y0)] + r.route
    for k in range(len(pts) - 2, 0, -1):
        ax, ay = _unit(pts[k][0] - pts[k - 1][0], pts[k][1] - pts[k - 1][1])
        bx, by = _unit(pts[k + 1][0] - pts[k][0], pts[k + 1][1] - pts[k][1])
        if ax * bx + ay * by < 0.75:
            return k - 1
    return -1


def _cut_off(d: Body, r: Body, los: float):
    """Il connaît la route : il se place dans le couloir de la dernière branche avant que le receveur casse, puis il vient à sa rencontre et reste devant lui."""
    last = _last_cut(r) + 1
    ex, ey = r.route[min(r.wp, len(r.route) - 1) if r.wp > last else last]
    if r.wp >= last:
        x, y = r.x, r.y
        ux, uy = _unit(ex - x, ey - y)
        step = min(CUT_LEAD * max(r.speed, 3.0), math.hypot(ex - x, ey - y))
    else:
        x, y = r.route[last - 1]
        ix, iy = _unit(x - r.x, y - r.y)
        ux, uy = _unit(ex - x, ey - y)
        x, y = x + CUT_DRIFT * r.speed * ix, y + CUT_DRIFT * r.speed * iy          # lancé, il ne casse pas sur place : il déborde le point de cassure
        step = CUT_WAIT
    return max(los + 3.5, x + step * ux), y + step * uy


UNSEEN, UNSEEN_FROM, UNSEEN_MAX = 0.014, 86.0, 0.45          # chance par défenseur de zone et par point d'awareness sous UNSEEN_FROM que le QB ne le voie pas
UNSEEN_FAR, UNSEEN_JUMP = 4.0, 0.10
SAIL, SAIL_R, SAIL_INT = 7.0, 1.8, 0.16          # ballon trop long : yards où il reste à hauteur de mains après le point visé, portée d'un défenseur, chance qu'il le garde
POP_INT, DROP_INT, POP_R = 0.10, 0.10, 3.0


def _sails(w: World, qb: Body, bx: float, by: float, near: Optional[Body]) -> Optional[Body]:
    """Le défenseur sur la trajectoire d'un ballon passé au-dessus ou derrière le receveur."""
    ux, uy = _unit(bx - qb.x, by - qb.y)
    best, who = SAIL_R, None
    for d in w.dfn:
        if d is near and d.dist_to(bx, by) < T2.PLAY_R or d.state == "down" or d.job is not None and d.job.kind == "rush":
            continue
        along = (d.x - bx) * ux + (d.y - by) * uy
        if 0.0 < along < SAIL:
            off = abs((d.x - bx) * uy - (d.y - by) * ux)
            if off < best:
                best, who = off, d
    return who


def _ricochet(w: World, bx: float, by: float, but: Optional[Body]) -> Optional[Body]:
    """Le défenseur le plus proche d'un ballon qui retombe (autre que celui qui vient de le toucher)."""
    near = [d for d in w.dfn if d is not but and d.state != "down" and d.dist_to(bx, by) < POP_R and not (d.job is not None and d.job.kind == "rush" and d.pair is not None)]
    return min(near, key=lambda d: d.dist_to(bx, by)) if near else None


ASSIST_R = 2.6               # yards : le deuxième défenseur est sur le plaquage


def _helper(w: World, c: Body, tackler: Optional[Body]):
    """Le défenseur le plus proche du porteur quand il tombe, en plus de celui qui l'a plaqué."""
    if tackler is None:
        return None
    near = [d for d in w.dfn if d is not tackler and d.p is not None and d.state != "down" and d.dist(c) < ASSIST_R]
    return min(near, key=lambda d: d.dist(c)).p if near else None


def _int_pos(d: Body) -> float:
    """Répartition des interceptions entre corners et safeties (calée sur le moteur de ligue)."""
    return T2.INT_CB if d.group == "CB" else T2.INT_S if d.group == "S" else 1.0


def _lost_ball(w: World, c: Body, hitter: Optional[Body], spot: float) -> "R.Fumble":
    """
    Ballon lâché : il roule jusqu'à un point du terrain, et le premier qui arrive dessus l'a, des deux équipes (ni le porteur ni le plaqueur : ils sont au sol). Comptent la
    distance, la vitesse, la réaction (awareness), un bloc en cours ; ceux qui y sont avant que le ballon s'arrête de rebondir se le disputent (LOOSE_LUCK).
    """
    rng, script = w.rng, getattr(w.rng, "script", None)      # action remontrée (rerun.py) : on sait qui le ramasse
    x = R.loose_x(rng, spot)
    y = G.clamp(c.y + rng.choice((-1.0, 1.0)) * rng.uniform(1.5, 5.0), 2.0, G.FIELD_W - 2.0)
    free = [b for b in w.bodies if b.p is not None and b is not c and b is not hitter]

    def arrival(b):
        run = b.dist_to(x, y) / max(4.0, b.vmax) + b.stun + LOOSE_SEE * (75.0 - b.p["awareness"]) + (0.5 if b.pair is not None else 0.0) + (3.0 if b.state == "down" else 0.0)
        run += LOOSE_BACK if b.team == c.team and b.group in ("OL", "RB", "TE") and c.x < b.x else 0.0      # un bloqueur tourne le dos au ballon lâché derrière lui
        return max(LOOSE_SETTLE, run) + rng.gauss(0.0, LOOSE_LUCK)
    when = [(arrival(b), i) for i, b in enumerate(free)]
    d = next((b for b in free if script and str(b.p.id) == script["by"]), None) or free[min(when)[1]]
    f = R.Fumble(d.p, x, 0, True, spot) if d.team == c.team else R.lost_fumble(rng, d.p, spot, x)
    f.spot, f.y = spot, y
    return f


LOOSE_SETTLE, LOOSE_LUCK, LOOSE_SEE, LOOSE_BACK = 0.7, 0.3, 0.008, 0.35      # secondes : avant que le ballon se laisse attraper, hasard des rebonds, réaction par point d'awareness, et retard de qui lui tourne le dos


GROUNDED = 1.5                # temps passé au sol par le porteur, le plaqueur et ceux qui plongent sur le ballon


def _show_fumble(w: World, c: Body, hitter: Optional[Body], f):
    """
    Trace seulement : le ballon jaillit, rebondit de travers et roule ; ceux qui sont autour se jettent dessus ; `f.by` se couche dessus, ou le ramasse et repart
    (retour déjà tiré, montré par _show_return). Aucun tirage du match : les rebonds viennent d'un tirage à part, propre à l'action.
    """
    rnd = random.Random(int(c.x * 1000) * 7919 + int(c.y * 1000))
    d = w.body(f.by)
    x0, y0, t0 = c.x, c.y, w.t
    x1 = float(f.x)
    y1 = f.y                                                                                  # là où la course au ballon s'est jouée (_lost_ball)
    # rebonds : [instant, x, y, hauteur du sommet de l'arc qui commence là]
    hops, t = [], 0.0
    for part, dur, top in ((0.0, 0.52, 1.0), (0.46, 0.38, 0.85), (0.74, 0.27, 0.38), (0.91, 0.18, 0.14), (1.0, 0.0, 0.0)):
        k = 0.0 if part in (0.0, 1.0) else 0.55
        hops.append([round(t, 2), x0 + (x1 - x0) * part + k * rnd.uniform(-1, 1), y0 + (y1 - y0) * part + k * rnd.uniform(-1, 1), top])
        t += dur
    reach = max(hops[-1][0] - 0.25, 0.35 + math.hypot(d.x - x1, d.y - y1) / 6.6)               # il arrive en courant, sans se téléporter
    crowd = sorted((b for b in w.bodies if b not in (c, hitter, d) and b.p is not None), key=lambda b: b.dist_to(x1, y1) / max(4.0, b.vmax) - (0.35 if b.team == "O" else 0.0))
    divers = [b for b in crowd[:3] if 0.3 + b.dist_to(x1, y1) / 6.6 < reach + 0.35]
    for b in w.bodies:
        b.stun = 0.0
    w.pairs.clear()
    for b in w.bodies:
        b.pair = None
    down = {id(b): t0 + GROUNDED for b in (c, hitter) if b is not None}
    w.mark("fumble", player=c.p.id, by=hitter.p.id if hitter is not None else None,
           hops=[[round(t0 + h, 2), round(x, 2), round(y, 2), z] for h, x, y, z in hops])
    w.holder = None
    start = {id(b): (b.x, b.y) for b in [d] + divers}
    aim = {}
    angles = [math.atan2(d.y - y1, d.x - x1)]
    aim[id(d)] = (x1 + math.cos(angles[0]) * 0.35, y1 + math.sin(angles[0]) * 0.35)
    for b in divers:                                                   # les autres plongent aussi, chacun de son côté du ballon : au moins 75 degrés entre deux corps
        a0 = math.atan2(b.y - y1, b.x - x1)
        gap = lambda v: min(abs(math.remainder(v - o, 2 * math.pi)) for o in angles)      # noqa: E731
        a = min((a0 + k * 0.2 * s for k in range(16) for s in (1, -1)), key=lambda v: (gap(v) < 1.3, abs(v - a0)))
        angles.append(a)
        aim[id(b)] = (x1 + math.cos(a) * 1.05, y1 + math.sin(a) * 1.05)
    steps = max(4, int(math.ceil(reach / DT)))
    for i in range(1, steps + 1):
        w.t += DT
        s, now = i / steps, w.t - t0
        w.loose = _hop_at(hops, now)
        for b in w.bodies:
            if id(b) in aim:
                (sx, sy), (ax, ay) = start[id(b)], aim[id(b)]
                u = s * s * (3 - 2 * s) * 0.5 + s * 0.5
                b.place(sx + (ax - sx) * u, sy + (ay - sy) * u)
            elif id(b) in down:
                b.hold(0.35)
            else:
                _gather(w, b, x1, y1, 0.7)
        _apart(w, set(aim) | set(down))
        w.frame()
    w.loose, w.holder = None, d
    w.mark("fumble_recovery", player=d.p.id)
    for b in divers:
        w.mark("loose_dive", player=b.p.id)
        down[id(b)] = w.t + GROUNDED * 0.8
    if f.back <= 0:                                                    # il se couche dessus, tout le monde s'entasse autour : le tas
        _pile_up(w, d, c, hitter, divers, x1, y1)
        return
    _show_return(w, d, f.x, f.back, down)


PILE_MEMBERS = 9               # joueurs dans le tas (celui qui a le ballon compris) : les plus proches, des deux équipes
PILE_RADIUS = 1.25             # yards entre le ballon et ceux qui s'entassent autour
PILE_SPEED = 9.0               # yards par seconde au plus pour rejoindre le tas
PILE_HOLD = 2.4                # secondes de suspense : le tas reste au sol, l'arbitre cherche qui a le ballon ; puis il le désigne


def _pile_up(w: World, d: Body, c: Body, hitter: Optional[Body], divers, x1: float, y1: float):
    """
    Trace seulement : le ballon est sous `d` ; les plus proches, des deux équipes, se jettent par-dessus en cercle (le porteur et le plaqueur déjà au sol en font partie), le tas
    reste immobile `PILE_HOLD` secondes, puis la marque « pile » (fin de l'action) dit qui a le ballon. `pile_up` donne les membres et l'instant où chacun arrive.
    """
    rnd = random.Random(int(x1 * 1000) * 104729 + int(y1 * 1000))
    near = sorted((b for b in w.bodies if b is not d and b.p is not None and b.state != "down"), key=lambda b: b.dist_to(x1, y1))
    members = [b for b in [c, hitter, *divers] if b is not None and b is not d]
    for b in near:
        if len(members) >= PILE_MEMBERS - 1:
            break
        if b not in members and b.dist_to(x1, y1) < 13.0:
            members.append(b)
    members = members[:PILE_MEMBERS - 1]
    # cases en cercle, attribuées dans l'ordre des angles pour que personne ne se croise
    base = rnd.uniform(0.0, 2 * math.pi)
    slots = [base + 2 * math.pi * k / len(members) for k in range(len(members))]
    members.sort(key=lambda b: math.atan2(b.y - y1, b.x - x1) % (2 * math.pi))
    start = {id(b): (b.x, b.y) for b in members}
    angle = {id(b): slots[k] for k, b in enumerate(members)}
    aim = {id(b): (x1 + math.cos(angle[id(b)]) * (PILE_RADIUS + 0.1 * rnd.random()), y1 + math.sin(angle[id(b)]) * (PILE_RADIUS + 0.1 * rnd.random())) for b in members}
    arrive = {id(b): 0.45 + math.hypot(b.x - aim[id(b)][0], b.y - aim[id(b)][1]) / 6.5 + 0.12 * k for k, b in enumerate(members)}
    t0 = w.t
    w.mark("pile_up", player=d.p.id, players=[b.p.id for b in members], at=[round(t0 + arrive[id(b)], 2) for b in members])
    fixed = {id(d)} | set(aim)
    last = max(arrive.values())
    steps = int(math.ceil((last + PILE_HOLD) / DT))
    for i in range(1, steps + 1):
        w.t += DT
        now = w.t - t0
        want = {}
        for b in members:
            u = min(1.0, now / arrive[id(b)])
            u = u * u * (3 - 2 * u)
            (sx, sy), (ax, ay) = start[id(b)], aim[id(b)]
            want[id(b)] = [sx + (ax - sx) * u, sy + (ay - sy) * u]
        for _ in range(3):                                         # en route, deux corps ne passent pas l'un à travers l'autre (le tas, lui, a déjà ses cases à distance)
            for n, a in enumerate(members):
                pa = want[id(a)]
                for o in members[n + 1:]:
                    po = want[id(o)]
                    gap = math.hypot(po[0] - pa[0], po[1] - pa[1])
                    if gap < 0.62:
                        ux, uy = _unit(po[0] - pa[0], po[1] - pa[1]) if gap > 0.02 else (0.0, 1.0)
                        push = (0.62 - gap) / 2
                        pa[0], pa[1], po[0], po[1] = pa[0] - ux * push, pa[1] - uy * push, po[0] + ux * push, po[1] + uy * push
                gap = math.hypot(pa[0] - d.x, pa[1] - d.y)
                if gap < 0.7:
                    ux, uy = _unit(pa[0] - d.x, pa[1] - d.y) if gap > 0.02 else (1.0, 0.0)
                    pa[0], pa[1] = d.x + ux * 0.7, d.y + uy * 0.7
        for b in w.bodies:
            if id(b) in aim:
                wx, wy = want[id(b)]
                step = math.hypot(wx - b.x, wy - b.y)
                if step > PILE_SPEED * DT:                         # les poussées ne font jamais téléporter quelqu'un
                    wx, wy = b.x + (wx - b.x) * PILE_SPEED * DT / step, b.y + (wy - b.y) * PILE_SPEED * DT / step
                b.place(wx, wy)
            elif b is d:
                b.hold(0.4)
            else:
                _gather(w, b, x1, y1, 0.45)
        _apart(w, fixed)
        w.frame()
    w.mark("pile", player=d.p.id, players=[b.p.id for b in members])


def _apart(w: World, fixed):
    """Trace seulement : deux joueurs debout ne se marchent pas dessus (`fixed` : identités de ceux dont la place est imposée)."""
    was = [(b.x, b.y) for b in w.bodies]
    for i, a in enumerate(w.bodies):
        for b in w.bodies[i + 1:]:
            dx, dy = b.x - a.x, b.y - a.y
            gap = math.hypot(dx, dy)
            if gap >= 0.95 or id(a) in fixed and id(b) in fixed:
                continue
            ux, uy = _unit(dx, dy) if gap > 0.02 else (0.0, 1.0)
            push = min(0.22, 0.95 - gap)
            ka = 0.0 if id(a) in fixed else 1.0 if id(b) in fixed else 0.5
            a.x, a.y = a.x - ux * push * ka, a.y - uy * push * ka
            b.x, b.y = b.x + ux * push * (1 - ka), b.y + uy * push * (1 - ka)
    for b, (x, y) in zip(w.bodies, was):                       # bousculé par plusieurs à la fois : pas plus de 0,18 yard par image
        far = math.hypot(b.x - x, b.y - y)
        if far > 0.18:
            b.x, b.y = x + (b.x - x) * 0.18 / far, y + (b.y - y) * 0.18 / far


def _gather(w: World, b: Body, x: float, y: float, factor: float):
    """Ceux qui n'arriveront pas à temps accourent et s'arrêtent en cercle, plus loin du côté de la caméra (derrière l'attaque) pour laisser voir le ballon."""
    ux, uy = _unit(b.x - x, b.y - y)
    ring = 3.4 + 2.6 * max(0.0, -ux)
    far = b.dist_to(x, y)
    if far > ring + 0.4:
        b.steer(x + ux * ring, y + uy * ring, factor=factor)
    elif far < ring - 0.6:
        b.steer(x + ux * ring, y + uy * ring, factor=0.35)
    else:
        b.hold(0.6)


def _hop_at(hops, t: float, height: float = 1.1) -> Tuple[float, float, float]:
    """Position du ballon qui rebondit, `t` secondes après avoir jailli de `height` yards (même calcul que Game/ui/js/replay3d.js)."""
    for a, b in zip(hops, hops[1:]):
        if t < b[0]:
            u = (t - a[0]) / (b[0] - a[0])
            base = height * (1 - u) if a is hops[0] else 0.0
            return a[1] + (b[1] - a[1]) * u, a[2] + (b[2] - a[2]) * u, base + 4 * a[3] * u * (1 - u)
    return hops[-1][1], hops[-1][2], 0.0


INT_TOUCHBACK = 20            # même règle que game.INT_TOUCHBACK : dans l'en-but, un retour plus court reste un touchback


def _show_return(w: World, d: Body, spot: float, back: int, down: Optional[Dict[int, float]] = None):
    """
    Trace seulement : le retour d'une interception. Sa longueur est déjà tirée (`back`) ; on montre le défenseur courir jusqu'à ce point (vers x = 0), ses
    coéquipiers bloquer et l'attaque le poursuivre. `down` : ceux qui sont au sol (id -> instant où ils se relèvent). Aucun tirage : le résultat du match ne change pas. Dans l'en-but sans vrai retour : genou, touchback.
    """
    down = down or {}
    if spot >= 100 and back < INT_TOUCHBACK:
        for _ in range(6):
            w.t += DT
            for b in w.bodies:
                b.hold(0.55)
            w.frame()
        w.mark("kneel", player=d.p.id)
        return
    x1 = R.clip(spot, 1.0, 99.0) - back
    td = x1 <= 0.0
    if td:
        x1 = -3.0
    x0, y0 = d.x, d.y
    run = max(0.0, x0 - x1)
    chase = [o for o in w.off if o.p is not None and id(o) not in down] or [o for o in w.off if o.p is not None]
    crowd = sum(o.y for o in chase if o.x < x0 + 2.0) / max(1, sum(1 for o in chase if o.x < x0 + 2.0)) if any(o.x < x0 + 2.0 for o in chase) else G.MID
    y1 = G.clamp(y0 + (1.0 if y0 >= crowd else -1.0) * min(9.0, 0.4 * run), 3.0, G.FIELD_W - 3.0)       # il s'écarte de la foule, sans sortir
    tackler = None if td else min(chase, key=lambda o: math.hypot(o.x - x1, o.y - y1) / max(4.0, o.vmax), default=None)
    need = math.hypot(tackler.x - x1, tackler.y - y1) / 7.6 if tackler is not None else 0.0
    total = max(0.5, 0.45 + run / 7.6, need)
    steps = max(3, int(round(total / DT)))
    ease = lambda u: (1.25 * u * u if u < 0.4 else 0.2 + (u - 0.4) * 4.0 / 3.0)              # noqa: E731   il s'arrête, puis accélère
    if tackler is not None:
        tx0, ty0 = tackler.x, tackler.y
        side = 1.0 if ty0 >= y1 else -1.0
    for b in w.bodies:
        b.stun = 0.0
    for i in range(1, steps + 1):
        w.t += DT
        u = ease(i / steps)
        d.place(x0 + (x1 - x0) * u, y0 + (y1 - y0) * (u * u * (3.0 - 2.0 * u)))
        for o in w.off:
            if o is not tackler and w.t < down.get(id(o), 0.0):
                o.hold(0.3)
            elif o is tackler:
                v = i / steps
                o.place(tx0 + (x1 - 0.55 - tx0) * v, ty0 + (y1 + 0.45 * side - ty0) * v)
            else:
                ox, oy = o.x, o.y
                o.steer(d.x - 1.5, d.y, factor=0.55 if o.pair is not None and i < 8 else 0.82, arrive=False)
                gap = o.dist(d)
                if gap < 1.6:                                          # seul le plaqueur arrive au contact
                    ux, uy = _unit(o.x - d.x, o.y - d.y)
                    o.x, o.y = d.x + ux * 1.6, d.y + uy * 1.6
                    far = math.hypot(o.x - ox, o.y - oy)
                    if far > PILE_SPEED * DT:                          # celui qui se relève juste à côté du porteur s'écarte en courant, pas d'un bond
                        o.x, o.y = ox + (o.x - ox) * PILE_SPEED * DT / far, oy + (o.y - oy) * PILE_SPEED * DT / far
        for e in w.dfn:
            if e is d:
                continue
            if w.t < down.get(id(e), 0.0):
                e.hold(0.3)
                continue
            foe = min(w.off, key=lambda o: o.dist(e))                   # il bloque l'adversaire le plus proche, du côté du porteur
            ux, uy = _unit(d.x - foe.x, d.y - foe.y)
            e.steer(foe.x + ux * 0.95, foe.y + uy * 0.95, factor=0.85)
        _apart(w, {id(d), id(tackler)} | {k for k, v in down.items() if w.t < v})
        w.frame()
    w.mark("tackle", player=tackler.p.id) if tackler is not None else w.mark("return_td", player=d.p.id)


def _interception(w: World, qb: Body, rp, d: Body, flags, reads, matchups, air, bx, by, los):
    w.mark("interception", player=d.p.id)
    w.holder = d
    back = int(R.clip(w.rng.gauss(7, 9), 0, 45))
    script = getattr(w.rng, "script", None)                  # action remontrée (rerun.py) : le retour est déjà écrit
    if script is not None:
        back = int(R.clip(los + air, 1, 99)) if script["td"] else script["back"]
    res = R.PassResult("interception", 0, qb.p, rp, d.p, flags, reads, matchups, return_yards=back, air_yards=air)
    if w.rec.on:
        _show_return(w, d, los + (air if air else bx - los), back)
    return _finish(res, w, qb, by)
