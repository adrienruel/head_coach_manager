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
from typing import Dict, List, Optional, Tuple

from FootballEngine import route_tree as RT, run_blocks as BLK
from FootballEngine import custom_coverage as CC, custom_pressure as CPR
from FootballEngine.playbook import CUSTOM_FRONT_SPOTS, CUSTOM_PRESSURES
from FootballEngine import geometry as G
from FootballEngine import knowledge as KN
from FootballEngine import motions as MOT
from FootballEngine import presnap2d as PRE
from FootballEngine import resolve as R
from FootballEngine.playbook import (BLITZ_PROTECT_BONUS, BLITZ_PROTECT_OPENNESS_COST, FORMATIONS, Blitz, Coverage, PassConcept, RunPlay,
                                     defense_tag_points, formation_cover_points, offense_tag_points, run_bonus)
from FootballEngine.sim2d import CONTACT, DT, SCALE_TRACE, Body, Recorder, closest_approach, intercept_point, logistic

RUN_PLAYS_2D = frozenset({"inside_left", "inside_center", "inside_right", "outside_left", "outside_right", "draw", "counter_left",
                          "counter_right", "qb_sneak", "power_left", "power_right", "toss_left", "toss_right", "read_option_left",
                          "read_option_right", "dive", "trap_left", "trap_right", "iso_left", "iso_right", "stretch_left", "stretch_right",
                          "buck_left", "buck_right", "triple_option_left", "triple_option_right", "qb_power_left", "qb_power_right",
                          "speed_option_left", "speed_option_right", "counter_read_left", "counter_read_right", "power_read_left", "power_read_right", "rpo_bubble_left", "rpo_bubble_right", "rpo_slant_left", "rpo_slant_right", "rpo_stick_left", "rpo_stick_right", "zone_slice_left", "zone_slice_right", "lead_stretch_left", "lead_stretch_right", "duo_left", "duo_right", "crack_toss_left", "crack_toss_right", "pin_pull_left", "pin_pull_right", "wham_left", "wham_right", "gt_counter_left", "gt_counter_right", "power_1b_left", "power_1b_right", "counter_lead_left", "counter_lead_right", "inside_veer_left", "inside_veer_right", "midline_left", "midline_right", "load_option_left", "load_option_right", "rpo_glance_left", "rpo_glance_right", "rpo_pop_left", "rpo_pop_right", "qb_draw"})
# reverse, jet sweep : porteur receveur, moteur abstrait
PASS_CONCEPTS_2D = frozenset({"short", "intermediate", "deep", "pa_post", "pa_boot", "screen",
                              "slant", "mesh", "hitch", "curl", "dig", "out", "flood", "post", "verticals", "corner",
                              "stick", "smash", "drive", "y_cross", "comeback", "double_move", "pa_leak",
                              "spacing", "shallow", "bubble_screen", "swing", "choice", "levels", "dagger", "angle", "mills", "wheel", "fade",
                              "deep_out", "pa_cross", "pa_dig",
                              "switch", "mesh_wheel", "mesh_dig", "snag", "double_smash", "stick_nod", "fade_stop", "tunnel_screen", "slip_screen", "middle_screen", "pa_shot",
                              "texas", "y_option", "hi_lo", "sprint_out", "waggle", "sail", "bang8", "pa_texas",
                              "yankee", "deep_cross", "pa_wheel", "all_curls", "pa_drive",
                              "pa_power_cross", "pa_te_corner", "pa_sprint", "rub_pick", "rb_delay", "te_whip",
                              "glance", "pop_pass", "dino", "twin_post", "sluggo"})     # flea flicker : moteur abstrait


BOOT_CONCEPTS = frozenset({"pa_boot", "waggle", "sprint_out", "pa_wheel", "pa_drive", "pa_sprint"})      # le QB sort de la poche


def supports(kind: str, play: str) -> bool:
    """Le jeu est-il joué en 2D (sinon : moteur abstrait) ?"""
    return play in (RUN_PLAYS_2D if kind == "run" else PASS_CONCEPTS_2D)


# options de tracé (FootballEngine/route_tree.py)
SPEED_RADIUS, SPEED_KEEP = 2.2, 0.9          # speed cut : virage plus large, vitesse gardée
HARD_RADIUS, HARD_BRAKE, HARD_FROM, HARD_DIV = 0.6, 1.0, 62.0, 70.0        # hard cut : plus sec, relance selon le route running (payant sur les tracés cassés : comeback)
STUTTER_LATE, STUTTER_JAM = 0.3, 9.0
CHIP_TIME, CHIP_REACH, CHIP_STUN = 0.7, 2.6, 0.5
DELAY_TIME, CHECK_TIME = 1.3, 0.9            # secondes de protection avant de sortir
LOOK_DELAY = 0.5                             # le temps qu'il se montre au QB
SCREEN_ROUTES = ("rb_screen", "bubble", "tunnel", "slip", "rb_mid")
RB_OUTLETS = ("checkdown", "flat", "angle")


class T2:
    """Constantes du moteur 2D (réglées par FootballEngine.compare2d contre le moteur abstrait et les cibles NFL)."""
    # --- course : duels de blocage
    RUN_SHED, RUN_SCALE = 0.045, 9.0          # taux de dégagement par seconde à écart nul ; un écart de RUN_SCALE points le divise par e
    RUN_PUSH = 0.07                          # yd/s de recul (ou de pénétration) par point d'écart
    ST_CONTACT = 1.7                         # retours : distance à laquelle un bloqueur prend son homme en terrain ouvert (1,35 en ligne)
    ST_SHED = 0.15                           # retours de coups de pied : taux de dégagement des blocs en terrain ouvert
    NEAR_SHED = 1.6                          # un défenseur bloqué se dégage plus facilement quand le porteur passe à côté de lui
    RUN_CTX_W = 1.0                          # poids des points de contexte (coachs, tags, plans) dans chaque duel
    LB_FILL = 3.5                            # profondeur (yards au-delà de la ligne) où le linebacker attend le porteur
    DOUBLE_TEAM = 6.0                        # points en plus pour un double-team
    # assignations de bloc des courses du joueur (FootballEngine/run_blocks.py) : points d'angle
    ANGLE_DOWN, ANGLE_REACH, REACH_FAR, ANGLE_KICK, ANGLE_TRAP, ANGLE_HINGE = 4.0, 2.0, 2.5, 3.0, 4.0, 2.0
    COMBO_TIME, CUT_BASE, CUT_STUN, INVITE = 0.7, 0.45, 0.9, 1.1
    LB_REACT, DB_REACT = 0.42, 0.40          # secondes avant de lire la course (moins avec de l'awareness / le bon tag)
    # --- plaquage
    TACKLE_BIAS, TACKLE_SCALE = 1.5, 16.0
    TACKLE_BEHIND = -0.7                     # plaquage par derrière
    TACKLE_ARM = -1.7                        # défenseur encore bloqué qui tend le bras
    TACKLE_CTX = 14.0                        # points de contexte pour 1 point de logit
    GANG = 0.6                               # un second défenseur au contact
    MISS_STUN = 0.7
    PURSUIT_LEAD, PURSUIT_AWARE = 0.85, 0.004 # angle de poursuite en terrain ouvert (part de l'avance prise sur le porteur) selon l'awareness
    EVADE_R, EVADE = 6.5, 1.1                # le porteur s'écarte des défenseurs libres à moins de 6,5 yards devant lui
    DIVE_R, DIVE = 2.1, -1.0
    FALL_FRONT, FALL_SIDE = 1.08, 1.1        # yards gagnés en tombant (face au plaqueur / plaqué de côté)
    RUN_DRIVE = 2.5                         # course : yards de plus en poussant sur le plaqueur avant de tomber
    DRIVE_TRUCK = 0.035                      # ... selon trucking contre tackle
    # --- protection
    RUSH_RATE, RUSH_SCALE = 0.16, 11.0        # taux de victoire d'un rusher par seconde à écart nul
    POCKET_PUSH = 0.05                       # recul de la poche par point d'écart en faveur du rusher
    PASS_DOUBLE = 5.0
    PRESS_R = 2.7                            # un rusher libre à moins de 2,7 yards : le QB est sous pression
    SACK_BIAS, SACK_SCALE = 2.2, 40.0        # recalé sur le moteur abstrait (~2,45 sacks par équipe et par match sur l état 2050 ; 320 matchs : 1,4 -> 1,84, 2,05 -> 2,34)
    SACK_PA, SACK_BOOT = -1.0, -2.2             # play action : le QB qui sort de la fausse remise / en bootleg échappe plus souvent
    AWAY_BASE, AWAY_AWARE, AWAY_DOMINANT, AWAY_FROM = 0.005, 0.006, 0.004, 10.0      # un QB intelligent jette le ballon plutôt que d'encaisser le sack (awareness, rusher dominant) : même idée que le moteur abstrait
    SACK_REACH, SACK_LUNGE = 1.72, -1.2       # le rusher peut tenter le sack d'un peu plus loin (bras tendu), moins sûr 
    # --- profondeur des routes (profil du receveur, sortie des backs)
    WR_DEPTH = 0.75                          # profondeur moyenne des routes des WR (le profil du receveur s'y ajoute : resolve.air_profile)
    RB_SHIFT = 9.0                           # yards ajoutés aux routes de sortie des backs (partis du backfield, ils finissaient derrière la ligne)
    SCREEN_SHIFT = 3.0                       # idem pour l'écran du back (toujours derrière la ligne)
    RB_SLOW = 1.0                            # part de sa vitesse qu'un back garde en attrapant (réception face au jeu, sans extension)
    RB_REACT, RB_REACT_R = 0.4, 7.0          # secondes avant que les défenseurs à moins de RB_REACT_R yards réagissent à la passe de soupape
    RB_YAC = 16.0                            # points de contexte en moins contre un back après la réception (face à des linebackers, en espace)
    DEEP_FROM, THR_DEEP = 20.0, 1.0          # au-delà de DEEP_FROM yards, le QB exige THR_DEEP yards de fenêtre en plus
    # --- correspondance avec le moteur de ligue (mesurée joueur par joueur et équipe par équipe)
    SKILL_CTX = 0.7                          # poids du terme « receveur contre défenseur » du moteur de ligue dans le contexte (l'espace seul pesait trop peu le talent)
    ERR_ACC = 0.06                           # imprécision du lancer par point de précision sous 85
    FATIGUE = 2.0                            # receveur déjà très visé dans le match : la défense le surveille (x resolve.TARGET_FATIGUE)
    MAX_AIR, FAR_PENALTY = 28.0, 7.0         # au-delà de MAX_AIR yards en l'air, le QB hésite (FAR_PENALTY yards de fenêtre en moins)
    RUSH_SHUFFLE = 1.0                       # chance que les valeurs de rush soient redistribuées entre les rushers à chaque action : le front garde son niveau, sans que le même joueur fasse tous les sacks
    RUSH_NOISE = 10.0                        # aléa de chaque duel de protection (points)
    BLITZ_DELAY = 0.8                        # un blitzeur (LB, CB, S) part de plus loin : il déclenche après le snap
    INT_CB, INT_S = 0.7, 1.5                 # répartition des interceptions entre corners et safeties
    # --- lecture et lancer
    READ_DT = 0.55
    THR_BASE, THR_ACC, THR_STEP = 1.92, 0.04, 0.55   # séparation (yards) que le QB exige, selon sa précision et le rang de la lecture
    OPEN_NOISE, MISREAD_NOISE = 0.8, 3.2
    CTX_WIN = 0.12                           # yards de fenêtre par point de contexte (concept contre couverture, tags, plans)
    CTX_LAG = 0.022                          # secondes de retard du défenseur par point de contexte
    MAN_LAG, MAN_SLOPE = 0.30, 0.012         # retard en couverture individuelle (route running contre man coverage)
    ZONE_REACT = 0.32
    BALL_REACT = 0.30                        # temps de réaction des défenseurs quand la balle part
    ERR_SHORT, ERR_MID, ERR_DEEP = 0.47, 0.52, 1.42          # imprécision du lancer (yards) par profondeur (calé sur ~65 % de réussite, comme le moteur de ligue)
    CATCH_R, PLAY_R = 1.35, 1.05
    CATCH_BASE, CATCH_SKILL, CATCH_DIST = 0.93, 0.004, 0.14
    CONTEST_BIAS, CONTEST_DIST, CONTEST_SCALE = -2.2, 1.3, 14.0       # -1,5 : réussite du 2D trop loin sous le moteur de ligue
    QB_CTX, SACK_MOB = 0.2, 0.02             # poids du QB propre au 2D : anticipation (fenêtres), mobilité face au sack
    INT_SHARE = 0.45
    INT_STRAY = 0.22                         # ballon hors de portée du receveur : chance qu'un défenseur proche l'intercepte (avant sa qualité de mains)
    INT_DEPTH = {"short": 0.45, "intermediate": 1.5, "deep": 1.05}     # interceptions selon la profondeur : x3 du court au profond (NFL : ~1,2 % / 2,2 % / 4,5 % des passes) ; calé sur le moteur de ligue : ~0,73 par équipe et par match
    DPI_MULT = 12.0                          # interférence sifflée sur un ballon disputé que le défenseur casse (x taux abstrait par profondeur)
    SCRAMBLE_BASE = 0.30
    THROWAWAY = 0.12
    FORCE_MIN, SAFE_AWAY = -3.5, 0.10          # fin de progression sans pression : sous -3,5 yards de fenêtre, ballon jeté dehors (selon l'awareness ; -2,2 / 0,30 : ~10 % de passes jetées)
    OPTION_SCALE = 3.0                       # le moteur 2D réagit moins aux points de contexte : la lecture de l'option pèse plus
    SIDELINE = 4.0                           # à moins de 4 yards de la touche, un porteur rattrapé sort du terrain
    # points de contexte par concept / par course (réglés automatiquement : compare2d.calibrate_concepts / calibrate_runs)
    CONCEPT_ADJ: Dict[str, float] = {"short": -4.8, "intermediate": 6.1, "deep": -17.4, "pa_post": 1.5, "pa_boot": 6.0, "slant": -8.3, "mesh": -28.6, "hitch": -7.6,
                                     "curl": 9.1, "dig": 10.3, "out": 12.4, "flood": 11.3, "post": 1.2, "verticals": -26.0, "corner": 6.5, "screen": 18.2,
                                     # concepts ajoutés (décembre 2026), recalés sur les yards par dropback en match (3 itérations, 500 matchs)
                                     "stick": -5.5, "smash": -16.5, "drive": 7.4, "y_cross": -5.8, "comeback": -1.0, "double_move": 5.0, "pa_leak": -22.5,
                                     # deuxième série (décembre 2026) : moyenne des deux dernières itérations d'un recalage de 4 x 500 matchs
                                     "spacing": -5.3, "shallow": -29.2, "bubble_screen": -17.1, "swing": 0.3, "choice": -9.9, "levels": -1.9,
                                     "dagger": -20.0, "angle": 17.3, "mills": 7.4, "wheel": 5.0, "fade": -17.7, "deep_out": -1.9, "pa_cross": 10.7,
                                     "pa_dig": 2.1,
                                     # spread / Air Raid (décembre 2026) : recalés (compare2d / calib_new3, 2 itérations)
                                     "switch": -20.0, "mesh_wheel": -0.9, "mesh_dig": 4.5, "snag": -5.4, "double_smash": -8.8, "stick_nod": -19.0, "fade_stop": 2.5,
                                     "tunnel_screen": -9.5, "slip_screen": 0.3, "middle_screen": -3.7, "pa_shot": 1.3,
                                     # West Coast (décembre 2026) : recalés (4 itérations ; pa_texas reste ~3 yds trop haut, bang8 ~1 yd trop bas)
                                     "texas": -9.7, "y_option": 5.3, "hi_lo": 2.3, "sprint_out": -3.6, "waggle": 20.7, "sail": 3.5, "bang8": 11.2, "pa_texas": -32.0,
                                     # Wide Zone (décembre 2026)
                                     "yankee": 14.2, "deep_cross": 11.2, "pa_wheel": 1.5, "all_curls": -17.0, "pa_drive": 2.0,
                                     # Power Run (décembre 2026)
                                     "pa_power_cross": 0.3, "pa_te_corner": 18.7, "pa_sprint": 2.7,
                                     # Erhardt-Perkins (décembre 2026)
                                     "rub_pick": -7.5, "rb_delay": -9.1, "te_whip": -8.7,
                                     # Option / RPO, Air Coryell (décembre 2026)
                                     "glance": -8.6, "pop_pass": -23.5, "dino": 3.9, "twin_post": -6.0, "sluggo": -6.8}
    RUN_ADJ: Dict[str, float] = {"inside_left": 2.8, "inside_center": -4.7, "inside_right": -2.8, "outside_left": -0.8, "outside_right": -0.8, "draw": 3.7, "counter_left": 0.0, "counter_right": -1.0, "qb_sneak": 29.2,
                                 # courses ajoutées (décembre 2026), calées sur le moteur abstrait au niveau du jeu (compare2d.calibrate_runs)
                                 "power_left": -2.9, "power_right": -1.4, "toss_left": 9.6, "toss_right": 11.1, "read_option_left": -2.0, "read_option_right": -0.4,
                                 # deuxième série (décembre 2026), 700 courses par jeu
                                 "dive": -3.5, "trap_left": 0.4, "trap_right": -1.2, "iso_left": -2.1, "iso_right": 1.0, "stretch_left": 5.9,
                                 "stretch_right": 8.2, "buck_left": 8.2, "buck_right": 9.8, "triple_option_left": 1.2, "triple_option_right": 6.6,
                                 "qb_power_left": -1.2, "qb_power_right": -0.4,
                                 # spread (décembre 2026) : recalés (calib_runs3)
                                 "speed_option_left": 0.4, "speed_option_right": 3.5, "counter_read_left": -15.2, "counter_read_right": -9.0, "power_read_left": -15.2, "power_read_right": -12.9, "rpo_bubble_left": 4.3, "rpo_bubble_right": 4.3, "rpo_slant_left": 4.3, "rpo_slant_right": 4.3, "rpo_stick_left": 4.3, "rpo_stick_right": 4.3, "qb_draw": 4.3,
                                 # West Coast (décembre 2026) : recalés (calib_runs3)
                                 "zone_slice_left": -4.3, "zone_slice_right": -0.4, "lead_stretch_left": 5.1, "lead_stretch_right": 7.4,
                                 # Wide Zone (décembre 2026) : recalés (calib_runs3)
                                 "duo_left": 2.7, "duo_right": 1.2, "crack_toss_left": 9.0, "crack_toss_right": 8.2, "pin_pull_left": 5.9, "pin_pull_right": 7.4,
                                 # Power Run (décembre 2026)
                                 "wham_left": -0.4, "wham_right": 0.4, "gt_counter_left": -2.7, "gt_counter_right": 2.7, "power_1b_left": -3.5, "power_1b_right": -0.4,
                                 "counter_lead_left": -3.5, "counter_lead_right": 2.7,
                                 # Option / RPO (décembre 2026)
                                 "inside_veer_left": -7.4, "inside_veer_right": -12.8, "midline_left": -2.7, "midline_right": -3.5, "load_option_left": -1.2, "load_option_right": 2.0, "rpo_glance_left": 4.3, "rpo_glance_right": 1.2, "rpo_pop_left": 4.3, "rpo_pop_right": 1.2}
    SLOW_SHORT, SLOW_MID, SLOW_DEEP = 0.8, 0.65, 0.54        # vitesse gardée à la réception
    YAC_CTX = -10.0                          # après la réception, le receveur est souvent pris de face : plaquages plus sûrs
    YAC_SHORT = 6.0                          # passes courtes : le receveur attrape en mouvement, plus de yards après la réception
    PA_EXTRA = 0.05
    SCREEN_RELEASE = 0.9                     # écran : les OL lâchent leurs blocs
    UNLEARNED_FROM = 58.0                    # jeu mal su : sous cette maîtrise (moyenne de la ligue 66, rookie 48-56)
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
        key = lambda p: -p.mix(pass_rush_technique=.5, pass_rush_strength=.5)
        groups = {"lb": dfn.lb, "s": dfn.s, "cb": dfn.cb}
        pool = sorted([p for g in blitz.pool for p in groups[g]], key=key)
        if len(pool) < blitz.extra_rushers:                      # pas assez de joueurs à ce poste (nickel / dime) : on complète avec les autres
            pool += sorted([p for g in groups.values() for p in g if p not in pool], key=key)
        rushers += pool[:blitz.extra_rushers]
    return rushers


STICK_ROUTES = frozenset({"hitch", "stick", "curl", "out", "quick_out", "quick_in", "dig"})


READ_DEPTH = 8.0      # yards : au-delà, le #2 est « vertical »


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


def _progression(w, off, concept: PassConcept, rng):
    """Ordre de lecture du QB. Concept du joueur : le sien (la défense lui enlève parfois la 1re option, comme pour les autres jeux)."""
    if not concept.read_labels:
        return R._targets_2d(off, concept, rng)
    by_label = {b.label: b.p for b in w.off if b.group in ("WR", "TE", "RB")}
    out = [by_label[lab] for lab in concept.read_labels if lab in by_label]
    if len(out) >= 2 and rng.random() < R.READ_TAKEAWAY:
        out.append(out.pop(0))
    return out


def presnap_look(off, dfn, formation: str, coverage_id: str, blitz: Optional[Blitz], press: bool, los: float, ball_y: float = G.MID,
                 motion: Optional[str] = None, motion_key: str = "", dc_quality: float = 60.0) -> dict:
    """
    Alignement des deux équipes juste avant le snap (même géométrie que l'action jouée), au format d'une trace d'une seule frame : ce que
    l'attaque voit en arrivant sur la ligne (coquille à 1 ou 2 safeties, joueurs qui montent pour blitzer, press). Ne tire aucun nombre au
    hasard : regarder l'alignement ne change jamais le résultat. Avec une motion, la trace compte plusieurs images (le mouvement) et `look["motion"]` décrit ce que
    l'attaque en lit (suivi du défenseur, indice homme / zone) ; la même clé donne la même réponse que le jeu lui-même.
    """
    off_slots = G.offense_alignment(off, formation or "shotgun", los, ball_y)
    def_slots, jobs = G.defense_alignment(dfn, coverage_id, _rushers(dfn, blitz), off_slots, los, ball_y, press)
    sc = SCALE_TRACE
    slots = [(sl, "O") for sl in off_slots] + [(sl, "D") for sl in def_slots]
    frames, info = [[v for sl, _ in slots for v in (int(round(sl.x * sc)), int(round(sl.y * sc)))]], None
    if motion:
        import random
        w = World(random.Random(0), los, ball_y, off_slots, def_slots, jobs, False)
        info = PRE.apply(w, motion, dc_quality, motion_key)
        if info.get("applied"):
            frames = w.rec.presnap
    return {"dt": DT, "scale": sc, "los": los, "ball_y": round(ball_y, 2),
            "players": [{"id": sl.player.id if sl.player is not None else None, "name": sl.player.name if sl.player is not None else "",
                         "team": t, "label": sl.label, "group": sl.group} for sl, t in slots],
            "frames": frames, "ball": [[int(round(los * sc)), int(round(ball_y * sc)), 0]] * len(frames), "marks": [], "motion": info}


# ----------------------------------------------------------------------------- monde d'une action
class Pair:
    """Duel de blocage en cours : edge > 0 = le bloqueur gagne."""
    __slots__ = ("b", "d", "edge", "kind", "t0", "help")

    def __init__(self, b: Body, d: Body, edge: float, kind: str, t0: float):
        self.b, self.d, self.edge, self.kind, self.t0 = b, d, edge, kind, t0
        self.help = 0


class World:
    def __init__(self, rng, los: float, ball_y: float, off_slots, def_slots, jobs, record: bool):
        self.rng, self.los, self.ball_y = rng, los, ball_y
        self.off = [Body(s.player, "O", s.label, s.group, s.x, s.y, s.side) for s in off_slots]
        self.dfn = [Body(s.player, "D", s.label, s.group, s.x, s.y, s.side) for s in def_slots]
        for b in self.dfn:
            b.job = jobs.get(id(b.p))
        self.bodies = self.off + self.dfn
        self.by = {id(b.p): b for b in self.bodies}
        self.t = 0.0
        self.pairs: List[Pair] = []
        self.holder: Optional[Body] = None
        self.flight = None                     # (x0, y0, x1, y1, t0, t1)
        self.rest = (los, ball_y)              # où le ballon est posé quand personne ne le tient (après une passe incomplète)
        self.rec = Recorder(self.bodies, los, ball_y, record)
        self.duels: List[Pair] = []            # tous les duels engagés (pour le résumé)
        self.flags_screen = False
        self.cov_id = ""
        self.run_play = False                  # course (et non passe) : yards après contact (T2.RUN_DRIVE)
        self.st = False                        # retour de coup de pied (FootballEngine/returns2d.py) : duels de blocage génériques

    def body(self, p) -> Optional[Body]:
        return self.by.get(id(p)) if p is not None else None

    def engage(self, b: Body, d: Body, edge: float, kind: str):
        if d.pair is not None:                 # double-team
            d.pair.edge += (T2.DOUBLE_TEAM if kind == "run" else T2.PASS_DOUBLE) / (1 + d.pair.help)
            d.pair.help += 1
            b.pair, b.state = d.pair, "help"
            return
        p = Pair(b, d, edge, kind, self.t)
        b.pair = d.pair = p
        b.state, d.state = "engaged", "engaged"
        self.pairs.append(p)
        self.duels.append(p)

    def release(self, p: Pair, winner: str, goal: Optional[Tuple[float, float]] = None):
        if p in self.pairs:
            self.pairs.remove(p)
        for o in self.off:
            if o.pair is p:
                o.pair, o.state = None, "block"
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
            p.d.place(p.b.x + ux * 0.4 + px_ * 0.9, p.b.y + uy * 0.4 + py_ * 0.9)

    def ball(self) -> Tuple[float, float, float]:
        if self.flight is not None:
            x0, y0, x1, y1, t0, t1 = self.flight
            s = 1.0 if t1 <= t0 else min(1.0, max(0.0, (self.t - t0) / (t1 - t0)))
            peak = 1.0 + 2.2 * (t1 - t0)
            return x0 + (x1 - x0) * s, y0 + (y1 - y0) * s, 1.8 + 4 * peak * s * (1 - s)
        h = self.holder
        return (h.x, h.y, 1.0) if h is not None else (self.rest[0], self.rest[1], 0.0)

    def frame(self):
        if self.rec.on:
            bx, by, bz = self.ball()
            self.rec.frame(bx, by, bz)

    def mark(self, kind: str, **kw):
        self.rec.mark(kind, self.t, **kw)


def _unit(dx, dy):
    d = math.hypot(dx, dy)
    return (dx / d, dy / d) if d > 1e-6 else (1.0, 0.0)


# ----------------------------------------------------------------------------- duels de blocage
def _update_pairs(w: World, goal: Tuple[float, float], carrier: Optional[Body], aim_y: float):
    """Chaque duel avance d'un pas : dégagement (taux par seconde), recul ou pénétration, défenseur tenu devant son bloqueur."""
    rng = w.rng
    for p in list(w.pairs):
        b, d = p.b, p.d
        if p.kind == "run":
            lam = (T2.ST_SHED if w.st else T2.RUN_SHED) * math.exp(-p.edge / T2.RUN_SCALE)
            if carrier is not None and math.hypot(carrier.x - d.x, carrier.y - d.y) < 2.5:
                lam *= T2.NEAR_SHED
        else:
            lam = T2.RUSH_RATE * math.exp(-p.edge / T2.RUSH_SCALE)
            if w.t < d.info.get("bite", 0.0):                    # play action : le rusher joue d'abord la course, il ne cherche pas à passer
                lam = 0.0
        if rng.random() < 1.0 - math.exp(-lam * DT):
            w.release(p, "d", goal if carrier is None else (carrier.x, carrier.y))
            continue
        gx, gy = goal if carrier is None else (carrier.x, carrier.y)
        ux, uy = _unit(gx - d.x, gy - d.y)                    # le défenseur veut aller vers le ballon
        if p.kind == "run":
            v = max(-1.6, min(1.6, -p.edge * T2.RUN_PUSH))     # > 0 : le défenseur pénètre ; < 0 : il recule
            lat = 0.0
            if p.edge > 0:                                      # le bloqueur gagnant écarte son homme du couloir
                lat = (1.0 if d.y > aim_y else -1.0) * min(p.edge, 15.0) * 0.03
        else:
            v = max(0.0, -p.edge * T2.POCKET_PUSH) if p.edge < 0 else -0.15
            lat = 0.0
        nbx = b.x + ux * v * DT
        nby = b.y + uy * v * DT + lat * DT
        b.place(nbx, nby)
        d.place(nbx - ux * 0.95, nby - uy * 0.95)        # le défenseur reste devant son bloqueur (côté opposé au ballon)


def _summarize_duels(w: World, kind: str):
    out = []
    for p in w.duels:
        if p.b.p is None or p.d.p is None:
            continue
        out.append({"offense": p.b.p.name, "defense": p.d.p.name, "edge": round(p.edge if kind == "run" else -p.edge, 1)})
    return out


# ----------------------------------------------------------------------------- porteur de balle et plaquages
def _open_field(w: World, c: Body, side_pref: float):
    """Porteur en terrain ouvert : vers l'en-but en s'écartant des défenseurs libres devant lui, loin des lignes de touche."""
    fx, fy = 1.0, 0.0
    for d in w.dfn:
        if d.pair is not None or d.state == "down":
            continue
        dx, dy = d.x - c.x, d.y - c.y
        dist = math.hypot(dx, dy)
        if dist > T2.EVADE_R or dx < -2.0:
            continue
        wt = (T2.EVADE_R - dist) / T2.EVADE_R
        lateral = dy / (abs(dy) + 0.6) if abs(dy) > 0.15 else -side_pref
        fy -= lateral * wt * T2.EVADE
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


BREAK_CAP, BREAK_SLOPE = 80.0, 0.5          # rendements décroissants : un 99 en trucking / agility ne rend pas le porteur intouchable
BACK_BREAK_CAP, BACK_BREAK_SLOPE = 68.0, 0.25     # running backs : un RB pesait autant que le QB (2,9 contre 2,8 points par match pour +5 d'attributs) ; seul le porteur de course est touché, pas les receveurs


def _break_skill(c: Body) -> float:
    if c.group in ("WR", "TE") or c.group == "QB":
        v = c.p.mix(agility=.45, trucking=.25, size=.15, speed=.15)
    else:
        v = c.p.mix(trucking=.4, agility=.4, size=.2)
    back = c.group == "RB" and not c.info.get("returner")         # le retourneur est placé comme un RB, mais le plafond des running backs ne le concerne pas
    cap, slope = (BACK_BREAK_CAP, BACK_BREAK_SLOPE) if back else (BREAK_CAP, BREAK_SLOPE)
    return v if v <= cap else cap + slope * (v - cap)


def _tackles(w: World, c: Body, ctx: float, flags: List[str]) -> Optional[Body]:
    """Plaquages tentés par les défenseurs au contact du porteur ; retourne le plaqueur (None si le porteur reste debout)."""
    rng = w.rng
    contacts = []
    for d in w.dfn:
        if d.stun > 0 or d.state == "down":
            continue
        reach = closest_approach(c, d)
        if d.pair is not None:
            if reach < 0.75:
                contacts.append((d, T2.TACKLE_ARM))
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
    gang = T2.GANG if len(contacts) > 1 else 0.0
    for d, extra in sorted(contacts, key=lambda de: -de[0].p.mix(tackle=.8, awareness=.2)):
        tk = d.p.mix(tackle=.75, awareness=.1, speed=.15)
        ux, uy = _unit(d.x - c.x, d.y - c.y)
        front = hx * ux + hy * uy
        z = T2.TACKLE_BIAS + (tk - br) / T2.TACKLE_SCALE + extra + gang - ctx / T2.TACKLE_CTX + (T2.TACKLE_BEHIND if front < -0.3 else 0.0)
        if rng.random() < logistic(z):
            drive = 0.0
            if w.run_play:                                     # course : le porteur continue de pousser sur le plaqueur (yards après contact),
                drive = T2.RUN_DRIVE * (0.25 if c.x < w.los else 1.0) * (0.5 if gang else 1.0)   # peu dans le champ arrière ou à deux
            if front > 0.3:                                    # yards après contact : le porteur tombe en avant (trucking contre plaquage)
                fall = rng.gauss(T2.FALL_FRONT + drive + T2.DRIVE_TRUCK * (c.attr("trucking") - tk) + 0.08 * sp, 0.8 + 0.4 * drive)
            else:
                fall = rng.gauss(T2.FALL_SIDE + 0.5 * drive + 0.08 * sp, 0.7)
            c.x += max(-1.0, min(3.5 + 1.5 * drive, fall))
            return d
        d.stun = T2.MISS_STUN
        c.vx *= 0.8
        c.vy *= 0.8
        if "broken_tackle" not in flags:
            flags.append("broken_tackle")
        w.mark("missed_tackle", player=d.p.id)
    return None


def _pursue(w: World, d: Body, c: Body, factor: float = 1.0):
    dist = d.dist(c)
    if dist < 1.5:                                            # au contact : on attaque le porteur lui-même
        d.steer(c.x + c.vx * 0.1, c.y + c.vy * 0.1, factor=factor, arrive=False)
        return
    # loin : angle de poursuite selon l'awareness ; près : on se place sur sa trajectoire (point d'interception exact)
    lead = 1.0 if dist < 6.0 else max(0.5, min(1.0, T2.PURSUIT_LEAD + T2.PURSUIT_AWARE * (d.attr("awareness") - 60.0)))
    px, py = intercept_point(d, c.x, c.y, c.vx, c.vy, lead=lead)
    d.steer(px, py, factor=factor, arrive=False)


def _carry(w: World, c: Body, ctx: float, flags: List[str], max_t: float, slide_after: Optional[float] = None):
    """Le porteur court jusqu'au plaquage, à la sortie du terrain ou à l'en-but ; tous les défenseurs libres le poursuivent."""
    side_pref = 1.0 if w.rng.random() < 0.5 else -1.0
    start_x = c.x
    for o in w.off:
        if o is not c and o.state in ("route", "ball"):
            o.state = "block"
    while w.t < max_t:
        w.t += DT
        _open_field(w, c, side_pref)
        for d in w.dfn:
            if d.pair is not None or d.state == "down":
                continue
            _pursue(w, d, c)
        for o in w.off:
            if o is not c and o.pair is None:
                _escort(w, o, c)
        _update_pairs(w, (c.x, c.y), c, c.y)
        _new_blocks(w, c, "run", 0.0)
        w.frame()
        if c.x >= 100.0:
            return None, "touchdown"
        if c.y <= 0.0 or c.y >= G.FIELD_W:
            return None, "out_of_bounds"
        if slide_after is not None and c.x - start_x >= slide_after and any(d.pair is None and c.dist(d) < 2.2 for d in w.dfn):
            return None, "slide"
        edge = min(c.y, G.FIELD_W - c.y)
        if edge < T2.SIDELINE and c.x < 95.0 and any(d.pair is None and d.stun <= 0 and c.dist(d) < 3.0 for d in w.dfn):
            c.y = -0.5 if c.y < G.MID else G.FIELD_W + 0.5          # près de la touche et rattrapé : il sort du terrain plutôt que d'être plaqué
            w.frame()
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


def _new_blocks(w: World, carrier: Optional[Body], kind: str, ctx: float, inside: bool = True, states=None, skip=()):
    """Engagements : un bloqueur au contact de sa cible (ou d'un défenseur libre qui passe devant lui) commence un duel."""
    for o in w.off:
        if o.pair is not None or o.group in ("QB",) or o is carrier or o.stun > 0 or o.state in ("route", "carrier") or o.info.get("runoff"):
            continue
        if states is not None and o.state not in states:
            continue
        tgt = o.info.get("target")
        cands = [tgt] if tgt is not None else []
        cands += [d for d in w.dfn if d is not tgt and d.pair is None and d.dist(o) < 1.1]
        beaten = o.info.get("beaten")
        for d in cands:
            if d is None or d.state == "down" or d.dist(o) > (T2.ST_CONTACT if w.st else 1.35) or d in skip:
                continue
            if d.pair is not None and d.pair.help >= 1:
                continue
            if beaten is not None and beaten[0] is d and w.t < beaten[1]:
                continue
            if o.info.get("path") and d is not tgt:             # il n'est pas arrivé : il ne s'arrête pas sur le premier venu
                continue
            if kind == "run" and o.info.get("cut") and d is tgt:
                _cut(w, o, d)
                break
            if kind == "run" and w.st:                          # équipes spéciales : n'importe quel poste bloque et se dégage
                edge = st_block_value(o) - st_shed_value(d) + T2.RUN_CTX_W * ctx
            elif kind == "run":
                edge = _block_value_run(o, o.info.get("inside", inside)) - _shed_value(d, inside) + T2.RUN_CTX_W * ctx
                if d is tgt:
                    edge += o.info.get("angle", 0.0)
            else:
                edge = o.p.mix(pass_block_footwork=.5, pass_block_strenght=.5) - d.p.mix(pass_rush_technique=.55, pass_rush_strength=.45) - ctx
            w.engage(o, d, edge, kind)
            break


def _assign_tasks(w: World, tasked, jobs_of: dict, box, line, taken: set, ps: int, aim_y: float, los: float):
    """Les assignations choisies passent avant l'automatique : chacune vise son défenseur, avec son angle et son trajet."""
    order = {j: i for i, j in enumerate(("pull_kick", "kickout", "pull_trap", "wham", "combo", "double", "drive", "cut", "down", "reach", "scoop",
                                          "hinge", "slice", "climb", "insert", "arc", "pull_lead"))}
    for o in sorted(tasked, key=lambda o: order.get(jobs_of[o.label], 99)):
        job = jobs_of[o.label]
        o.info["lead"] = job == "pull_lead"
        if job == "pull_lead":
            o.info["climb"] = False
            continue
        if job in ("combo", "double") and o.info.get("combo"):          # déjà pris comme partenaire
            continue
        d = BLK.target(job, o, box, taken, ps, aim_y, w.ball_y, los)
        if d is None:
            continue
        o.info["target"], o.info["climb"] = d, False
        taken.add(id(d))
        out = (d.y - o.y) * ps
        if job in ("pull_kick", "kickout", "pull_trap", "wham"):
            d.info["invite"] = T2.INVITE
        if job == "down":
            o.info["angle"] = T2.ANGLE_DOWN
        elif job == "reach":
            o.info["angle"], o.info["inside"] = T2.ANGLE_REACH - T2.REACH_FAR * max(0.0, out - 1.0), False
        elif job == "scoop":
            o.info["inside"] = False
        elif job in ("pull_kick", "kickout"):
            o.info["angle"], o.info["path"] = T2.ANGLE_KICK, [(los - 1.6, d.y - ps * 1.2)]
        elif job in ("pull_trap", "wham"):
            o.info["angle"], o.info["path"] = T2.ANGLE_TRAP, [(los - 1.3, d.y - ps * 1.2 * (1 if (d.y - o.y) * ps > 0 else -1))]
        elif job == "hinge":
            o.info["angle"] = T2.ANGLE_HINGE
        elif job == "slice":
            o.info["angle"], o.info["path"] = T2.ANGLE_TRAP, [(los - 1.8, d.y + ps * 1.5)]
        elif job == "arc":
            o.info["path"] = [(los - 0.5, o.y + ps * 3.0), (los + 2.0, o.y + ps * 4.0)]
        elif job == "cut":
            o.info["cut"] = True
        if job in ("combo", "double"):
            mates = [m for m in w.off if m is not o and m.group in ("OL", "TE") and abs(m.y - o.y) <= 3.2
                     and (jobs_of.get(m.label) == job or (m in line and m.info.get("target") is None))]
            if mates:
                m = min(mates, key=lambda m: (jobs_of.get(m.label) != job, abs(m.y - d.y)))
                for x in (o, m):
                    x.info["combo"], x.info["target"], x.info["climb"] = job, d, False


def _cut(w: World, o: Body, d: Body):
    """Bloc aux genoux : le défenseur trébuche, ou le bloqueur le rate complètement. Dans les deux cas le bloqueur est au sol."""
    chance = R.clip(T2.CUT_BASE + 0.012 * (_block_value_run(o, False) - _shed_value(d, False)), 0.15, 0.8)
    if w.rng.random() < chance:
        d.stun = max(d.stun, T2.CUT_STUN)
    o.stun, o.info["target"], o.info["cut"] = 2.0, None, False


def _combo_climb(w: World, box, aim_y: float):
    """Combo : après le double-team, celui qui aide monte sur le linebacker le plus proche du point d'attaque."""
    for o in w.off:
        if o.state != "help" or o.info.get("combo") != "combo" or o.pair is None:
            continue
        o.info.setdefault("joined", w.t)
        if w.t - o.info["joined"] < T2.COMBO_TIME:
            continue
        aimed = {id(x.info.get("target")) for x in w.off if x.info.get("target") is not None}
        lbs = [d for d in box if d.pair is None and id(d) not in aimed and (d.group == "LB" or d.x > w.los + 2.5) and d.dist(o) < 9.0]
        if not lbs:
            continue
        pair = o.pair
        pair.edge -= T2.DOUBLE_TEAM / pair.help
        pair.help -= 1
        o.pair, o.state, o.info["combo"] = None, "block", None
        o.info["target"] = min(lbs, key=lambda d: abs(d.y - aim_y) + 0.5 * d.dist(o))


# ----------------------------------------------------------------------------- COURSE
def run_2d(off, dfn, play: RunPlay, cov: Coverage, def_tags, oc_quality: float, dc_quality: float, rng, plan_off: float = 0.0,
           plan_def: float = 0.0, formation: Optional[str] = None, blitz: Optional[Blitz] = None, los: float = 25.0,
           ball_y: float = G.MID, record: bool = True, press: bool = False, motion: Optional[str] = None, motion_key: str = "",
           spots: Optional[dict] = None) -> R.RunResult:
    formation = formation or "under_center"
    inside = play.gap == "inside"
    ctx = (play.fit.get(dfn.personnel.fit_as or dfn.personnel.id, 0.0) + (play.fit.get("blitz", 0.0) if blitz is not None and blitz.extra_rushers else 0.0) + run_bonus(play, len(off.rbs))
           + FORMATIONS[formation]["run"].get(play.gap, 0.0) + _ctx_coach(oc_quality, dc_quality)
           - defense_tag_points(def_tags, "run", play.gap) + plan_off - plan_def)
    ctx += T2.RUN_ADJ.get(play.id, play.ctx_adj)
    ctx -= R.Tuning.RZ_RUN * R.red_zone_squeeze(100.0 - los)              # zone rouge : la défense se resserre (comme le moteur de ligue)
    option = R.option_decision(off, dfn, def_tags[0] if def_tags else None, blitz is not None and bool(blitz.extra_rushers), rng) if play.option else None
    if option is not None:                                   # le QB lit l'ailier : il garde (style « sneak » : le QB porte) ou il donne (le back porte)
        ctx += T2.OPTION_SCALE * (R.Tuning.OPTION_RIGHT if option["correct"] else R.Tuning.OPTION_WRONG)
    keeps = option["keep"] if option is not None else play.carrier == "QB"
    style = play.style or ("draw" if play.id == "draw" else "counter" if play.id.startswith("counter") else "sneak" if keeps else "base")
    tag1 = def_tags[0] if def_tags else None
    react_shift = (-0.15 if tag1 == "run" else 0.25 if tag1 == "pass" else 0.0) + {"draw": 0.35, "counter": 0.2}.get(style, 0.0)
    if style == "draw":
        formation = "shotgun"
    off_slots = G.offense_alignment(off, formation, los, ball_y, spots)
    rushers = _rushers(dfn, blitz)
    def_slots, jobs = G.defense_alignment(dfn, cov.id, rushers, off_slots, los, ball_y, press)
    w = World(rng, los, ball_y, off_slots, def_slots, jobs, record)
    w.run_play = True
    _send(w, dfn, blitz)
    w.motion = PRE.apply(w, motion, dc_quality, motion_key) if motion else None
    if w.motion and w.motion.get("applied"):
        ctx += MOT.points(w.motion["id"], cov.family, "run", w.motion["late"], True)
    qb = w.body(off.qb)
    runner_p = off.qb if style == "sneak" else off.rbs[0] if off.rbs else (off.wrs[0] if off.wrs else off.qb)
    c = w.body(runner_p)
    custom = play.aim is not None                                  # concept de course du joueur
    aim_y, width = (ball_y + play.aim, play.width) if custom else G.run_aim(play.id, ball_y)
    shotgun = formation == "shotgun"
    t_hand = 0.45 if shotgun else 0.6
    mesh = (min(c.x0 + (1.2 if shotgun else 2.8), los - 2.6), qb.y0 + 0.3 * (aim_y - ball_y))
    if style == "draw":                                      # le QB montre la passe, le RB attend : remise tardive
        t_hand, mesh = 1.15, (los - 5.6, ball_y)
    elif style == "counter":                                 # pas de leurre du côté opposé, puis retour vers le point d'attaque
        mesh = (mesh[0], ball_y - 1.2 * (1 if aim_y >= ball_y else -1))
        t_hand += 0.15
    stretch = (los - 1.2, aim_y) if not inside else None             # outside : le porteur prend la largeur avant de remonter
    # --- assignations de blocage : les défenseurs les plus proches du point d'attaque d'abord, chacun pris par le bloqueur libre le
    # plus proche en largeur (ligne, TE) ; les linebackers sont pris par un bloqueur qui monte au second rideau
    jobs_of = play.jobs
    line = [b for b in w.off if b is not c and b.label not in play.pullers
            and (jobs_of.get(b.label) == "block" or (b.group in ("OL", "TE") and b.label not in jobs_of))]
    box = [d for d in w.dfn if (d.job and d.job.kind == "rush") or d.group in ("DL", "LB") or (d.group == "S" and d.x < los + 8.5)]
    taken = set()
    ps = 1 if aim_y >= ball_y else -1
    tasked = [b for b in w.off if b is not c and b.label in jobs_of and jobs_of[b.label] not in ("block", "lead", "crack", "stalk", "runoff")]
    _assign_tasks(w, tasked, jobs_of, box, line, taken, ps, aim_y, los)
    for d in sorted((d for d in box if id(d) not in taken), key=lambda d: abs(d.y - aim_y) + 0.35 * max(0.0, d.x - los - 1.0)):
        reach = 3.4 if d.x < los + 2.5 else 5.0
        free = [o for o in line if o.info.get("target") is None and not o.info.get("combo") and abs(o.y - d.y) <= reach]
        if not free:
            continue
        o = min(free, key=lambda o: abs(o.y - d.y) + (0.5 if (o.y - d.y) * (aim_y - d.y) < 0 else 0.0))
        o.info["target"] = d
        o.info["climb"] = d.x >= los + 2.5
        taken.add(id(d))
    fb = w.body(off.rbs[1]) if len(off.rbs) > 1 else None
    if fb is not None and fb.label in jobs_of:
        fb = None
    if fb is not None and style != "sneak" and fb.label not in jobs_of:
        fb.info["lead"] = True
    for pull in (b for b in w.off if b.label in play.pullers):
        pull.info["lead"], pull.info["climb"] = True, False
    if style in ("counter", "power") and not custom:                        # le guard du côté opposé tire et ouvre la voie
        pull = next((b for b in w.off if b.label == ("RG" if aim_y >= ball_y else "LG")), None)
        if pull is not None:
            t_ = pull.info.pop("target", None)
            if t_ is not None:
                taken.discard(id(t_))
            pull.info["lead"], pull.info["climb"] = True, False
    for b in (b for b in w.off if b is not c and b.label in jobs_of):
        job = jobs_of[b.label]
        if job == "lead":
            b.info["lead"] = True
        elif job == "runoff":
            b.info["runoff"] = True
        elif job == "crack":                                    # le défenseur de la boîte le plus proche, vers l'intérieur
            inner = [d for d in box if id(d) not in taken and (d.y - b.y) * (ball_y - b.y) >= 0 and d.dist(b) < 12.0]
            if inner:
                b.info["target"] = min(inner, key=lambda d: d.dist(b))
                taken.add(id(b.info["target"]))
    for wr in (b for b in w.off if b is not c and ((b.group == "WR" and b.label not in jobs_of) or jobs_of.get(b.label) == "stalk")):
        cands = [d for d in w.dfn if d.group in ("CB", "S") and id(d) not in taken and d.dist(wr) < 10.0]
        if cands:
            d = min(cands, key=lambda d: d.dist(wr))
            wr.info["target"] = d
            taken.add(id(d))
    for d in w.dfn:
        aw = d.attr("awareness")
        if d.group == "LB" or (d.group == "S" and d.x < los + 8.5):
            d.react = max(0.1, T2.LB_REACT - 0.006 * (aw - 75.0) + react_shift)
            d.info["fill"] = T2.LB_FILL - (1.2 if tag1 == "run" else 0.0)
        else:
            d.react = max(0.2, T2.DB_REACT + (0.15 if d.job and d.job.deep else 0.0) - 0.008 * (aw - 75.0) + react_shift)
    flags: List[str] = []
    w.holder = qb
    if style == "sneak":
        w.holder = c
        if play.max_yards:                                   # sneak : couloir étroit ; le QB qui garde sur une option court dans la largeur du jeu
            width = 0.8
    lane = aim_y
    next_lane_t = t_hand
    vision = runner_p["vision"] if runner_p is not off.qb else 60.0
    tackler, how = None, "timeout"
    # --- avant que le porteur ne passe la ligne
    while w.t < 3.5:
        w.t += DT
        t = w.t
        has_ball = w.holder is c
        # attaque
        if not has_ball:
            if style == "draw":
                qb.steer(los - 7.0, ball_y, factor=0.6)
                c.steer(mesh[0], mesh[1] - 0.8, factor=0.4)
            else:
                qb.steer(mesh[0] - 0.4, mesh[1] + 0.6 * (1 if aim_y >= ball_y else -1), factor=0.7)
                tx, ty = (stretch if stretch and c.dist_to(*mesh) < 1.0 else mesh)
                c.steer(tx, ty, factor=(0.85 if t < t_hand else 1.0) * carry_speed_factor(c.vmax), arrive=False)
            if t >= t_hand and (qb.dist(c) < 2.2 or t >= t_hand + 0.4):
                w.holder = c
                w.mark("handoff", player=c.p.id)
        else:
            if c is not qb:
                qb.steer(qb.x - 1.0, qb.y - (1.0 if aim_y >= ball_y else -1.0), factor=0.5)
            if t >= next_lane_t:
                lane = _choose_lane(w, c, aim_y, width, vision, los)
                next_lane_t = t + 0.3
            if not inside and c.x < los - 0.8 and abs(c.y - aim_y) > 1.5:
                c.steer(los - 0.6, lane, factor=carry_speed_factor(c.vmax), arrive=False)
            else:
                c.steer(los + 1.5, lane, factor=carry_speed_factor(c.vmax), arrive=False)
        for o in w.off:
            if o is c or o is qb or o.pair is not None:
                continue
            _blocker_move(w, o, c, t, fb, aim_y, los)
        # défense
        for d in w.dfn:
            if d.pair is not None:
                continue
            if style == "draw" and t < t_hand and d.job is not None and d.job.kind == "rush":     # la ligne monte vers le QB
                d.steer(qb.x, qb.y, arrive=False)
                continue
            _run_defender(w, d, c, t, los, aim_y, has_ball)
        _update_pairs(w, (los - 2.0, aim_y), c if has_ball else None, aim_y)
        _combo_climb(w, box, aim_y)
        _new_blocks(w, c, "run", ctx, inside)
        w.frame()
        if c.y <= 0.0 or c.y >= G.FIELD_W:
            how = "out_of_bounds"
            break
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
    w.mark("end", how=how)
    w.frame()                                                # position finale (après la chute en avant du porteur)
    end_x = min(c.x, 100.0)
    yards = int(round(end_x - los))
    if how == "touchdown":
        yards = int(100 - los)
    if play.max_yards and yards > play.max_yards:            # sneak : quelques yards au plus
        yards = play.max_yards
    if yards >= 15:
        flags.append("explosive")
    if yards < 0 and tackler is not None and tackler.group == "DL" and any(p.d is tackler for p in w.duels):
        flags.append("blocker_beaten")
    if how == "out_of_bounds":
        flags.append("out_of_bounds")
    lost = how != "touchdown" and rng.random() < R.Tuning.FUMBLE_RATE * (1 + (80 - runner_p["carrying"]) / 200)
    duels = sorted(_summarize_duels(w, "run"), key=lambda x: -x["edge"])
    duels = [duels[0], duels[-1]] if len(duels) >= 2 else (duels * 2 if duels else [{"offense": None, "defense": None, "edge": 0.0}] * 2)
    meta = {"engine": "2d", "edge": round(ctx, 2), "duels": duels, "end": how, "lane": round(lane - ball_y, 1)}
    if option is not None:
        flags.append("option_keep" if option["keep"] else "option_give")
        if not option["correct"]:
            flags.append("bad_read")
        meta["option"] = option
    res = R.RunResult(yards, runner_p, tackler.p if tackler is not None else None, lost, flags, meta)
    res.motion = w.motion
    res.trace = w.rec.export()
    res.end_y = c.y
    return res


def _choose_lane(w: World, c: Body, aim_y: float, width: float, vision: float, los: float) -> float:
    """Vision du porteur : il compare quelques couloirs autour du point visé (défenseurs libres proches = danger) et prend le meilleur."""
    best, best_s = aim_y, -1e9
    outward = 1.0 if aim_y >= w.ball_y else -1.0
    for k in (-2, -1, 0, 1, 2):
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
        s = -danger - 0.35 * abs(ly - aim_y) - 0.25 * abs(ly - c.y) + w.rng.gauss(0.0, 0.5 + 0.12 * max(0.0, 100.0 - vision))
        if s > best_s:
            best, best_s = ly, s
    return best


def _blocker_move(w: World, o: Body, c: Body, t: float, fb: Optional[Body], aim_y: float, los: float):
    if o.stun > 0:
        o.hold(0.6)
        return
    if o.info.get("runoff"):                                       # leurre : il emmène son défenseur vers le fond
        o.steer(o.x + 8.0, o.y, arrive=False)
        return
    if o.info.get("lead") and o.group == "OL" and t <= 0.45:      # guard qui tire : longe la ligne derrière ses coéquipiers
        o.steer(los - 1.6, o.y + 0.6 * (aim_y - o.y), arrive=False)
        return
    if o.info.get("lead") and o.info.get("target") is None and t > (0.45 if o.group == "OL" else 0.3):     # bloqueur de tête : le premier défenseur libre devant le couloir
        cands = [d for d in w.dfn if d.pair is None and d.x > los - 1 and abs(d.y - aim_y) < 5.0]
        if cands:
            o.info["target"] = min(cands, key=lambda d: d.dist_to(los + 1.0, aim_y))
        else:
            o.steer(los + 1.0, aim_y, arrive=False)
            return
    path = o.info.get("path")
    if path:                                                      # trajet imposé (pull, slice, arc) avant d'aller sur sa cible
        px, py = path[0]
        if math.hypot(o.x - px, o.y - py) < 0.9 or t > 1.6:
            path.pop(0)
        else:
            o.steer(px, py, arrive=False)
            return
    tgt = o.info.get("target")
    if tgt is None or tgt.state == "down":
        _escort(w, o, c)
        return
    if tgt.pair is not None and tgt.pair.b is not o and not o.info.get("combo"):
        o.info["target"] = None
        _escort(w, o, c)
        return
    if o.info.get("climb") and t < 0.25:                     # aide sur la ligne avant de monter au 2e rideau
        o.steer(o.x + 0.6, o.y + (0.4 if aim_y > o.y else -0.4), factor=0.6)
        return
    if o.group == "WR" and t < 0.5:
        o.steer(o.x + 1.0, o.y, factor=0.7)
        return
    ux, uy = _unit(c.x - tgt.x, c.y - tgt.y)
    o.steer(tgt.x + ux * 0.7, tgt.y + uy * 0.7, arrive=False)


def _run_defender(w: World, d: Body, c: Body, t: float, los: float, aim_y: float, has_ball: bool):
    if d.state == "down":
        d.hold(0.3)
        return
    job = d.job
    if t < d.info.get("invite", 0.0):                        # laissé libre pour un kick out / trap : il monte sans voir venir le bloc
        d.steer(los - 1.2, d.y0, factor=0.7)
        return
    if job is not None and job.kind == "rush":
        if not has_ball and _rush_path(w, d, t, los):
            return
        if d.state == "free" or t > 0.5:
            _pursue(w, d, c)
        else:
            d.steer(los - 1.0, d.y0 + 0.3 * (c.y - d.y0), arrive=False)
        return
    if t < d.react:                                          # lecture : petit pas, ou repli si on pense passe
        if d.group in ("CB", "S") and job is not None and job.kind != "man":
            d.steer(d.x + 1.0, d.y, factor=0.5)
        elif job is not None and job.kind == "man" and job.target is not None:
            r = w.body(job.target)
            if r is not None:
                d.steer(r.x + 2.0, r.y, factor=0.8)
        else:
            d.hold(0.5)
        return
    if d.group == "LB" and c.x < los + 0.5 and not d.info.get("shoot"):     # flotte vers le ballon et attaque le couloir à 2-3 yards
        px, py = intercept_point(d, c.x, c.y, c.vx, c.vy, lead=0.8)
        d.steer(max(px, los + d.info.get("fill", T2.LB_FILL)), py, arrive=False)
        return
    _pursue(w, d, c)


# ----------------------------------------------------------------------------- PASSE
def _receiver_ctx(off, dfn, concept: PassConcept, cov: Coverage, blitz: Blitz, off_tag, def_tags, oc_q, dc_q, plan_off, plan_def,
                  protect: bool, formation: Optional[str] = None) -> Dict[int, float]:
    """Points de contexte par receveur (mêmes termes que resolve_pass, sans les écarts de joueurs que l'espace mesure déjà)."""
    depth = concept.depth
    trick = "play_action" if concept.play_action else None
    common = (concept.fit.get(cov.id, 0.0) + offense_tag_points(off_tag, cov) - defense_tag_points(def_tags, "pass", depth, trick)
              - (BLITZ_PROTECT_OPENNESS_COST if protect else 0.0) + plan_off - plan_def + _ctx_coach(oc_q, dc_q)
              + (concept.fit_blitz if blitz.extra_rushers else 0.0) - 0.5 * cov.depth_strength[depth] + formation_cover_points(formation, cov))
    common += T2.CONCEPT_ADJ.get(concept.id, concept.ctx_adj)                # recalage du concept sur le moteur abstrait (compare2d.calibrate_concepts)
    skills = {id(t): R._receiver_skill(t, depth) for t in off.wrs + off.tes + off.rbs}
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
        players = R.COVERAGE_REF + R.RECEIVER_WEIGHT * (v - R.COVERAGE_REF) - ds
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


ARM_SPEED, ARM_SPEED_REF = 0.15, 84.0      # vitesse du ballon (yards/s) par point de bras autour d'un bras moyen de titulaire (0,11 : le bras pesait trois fois moins que la précision)


def _ball_speed(qb, depth: str) -> float:
    v = 17.0 + 0.11 * (ARM_SPEED_REF - 70.0) + ARM_SPEED * (qb["arm_talent"] - ARM_SPEED_REF)      # même vitesse qu'avant pour un bras moyen de titulaire
    return v * (1.05 if depth == "deep" else 1.0)


def _aim(w: World, qb: Body, r: Body, vb: float) -> Tuple[float, float, float]:
    T = r.dist(qb) / vb + 0.15
    px, py = r.x, r.y
    for _ in range(3):
        px, py = _project(r, T, w.t)
        T = math.hypot(px - qb.x, py - qb.y) / vb + 0.15
    return px, py, T


def _window(w: World, qb: Body, r: Body, vb: float, ctx: float) -> Tuple[float, float, float, float, Optional[Body]]:
    """Fenêtre de passe (yards) : marge du receveur sur le défenseur qui peut arriver le premier au point de réception."""
    px, py, T = _aim(w, qb, r, vb)
    best, who = 99.0, None
    for d in w.dfn:
        if d.job is not None and d.job.kind == "rush":
            continue
        react = min(T, max(0.05, d.react + T2.CTX_LAG * ctx))
        fx, fy = d.x + d.vx * react, d.y + d.vy * react
        margin = math.hypot(fx - px, fy - py) - d.vmax * 0.9 * max(0.0, T - react)
        if margin < best:
            best, who = margin, d
    if px < w.los - 3 or py < 0.5 or py > G.FIELD_W - 0.5:
        best -= 3.0
    return best + T2.CTX_WIN * ctx, px, py, T, who


def pass_2d(off, dfn, concept: PassConcept, cov: Coverage, blitz: Blitz, off_tag, def_tags, oc_quality: float, dc_quality: float, rng,
            yards_to_goal: int, plan_off: float = 0.0, plan_def: float = 0.0, plan_pressure: float = 0.0, formation: Optional[str] = None,
            press: bool = False, read_bonus: float = 0.0, ball_y: float = G.MID, record: bool = True, down: int = 1,
            to_go: Optional[float] = None, double_rushers=(), double_receivers=(), run_threat: float = 1.0, workload: Optional[dict] = None,
            motion: Optional[str] = None, motion_key: str = "", spots: Optional[dict] = None, routes: Optional[dict] = None) -> R.PassResult:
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
    aware = R.read_skill(q, concept.id)
    protect = off_tag == "blitz_beater"
    pa = concept.play_action
    boot = concept.id in BOOT_CONCEPTS or concept.rollout
    off_slots = G.offense_alignment(off, formation, los, ball_y, spots)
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
    def_slots, jobs = G.defense_alignment(dfn, cov.id, rushers, off_slots, los, ball_y, press)
    w = World(rng, los, ball_y, off_slots, def_slots, jobs, record)
    w.motion = PRE.apply(w, motion, dc_quality, motion_key) if motion else None
    _send(w, dfn, blitz)
    w.cov_id = cov.id
    qb = w.body(qbp)
    w.holder = qb
    common = (cov.pressure + R.dc_points(dc_quality) - R.coach_points(oc_quality) + plan_pressure - R.Tuning.PRESS_CENTER
              + FORMATIONS[formation]["pressure"] + (1.5 if def_tags and def_tags[0] == "pass" else 0.0) - (BLITZ_PROTECT_BONUS if protect else 0.0))
    ctx = _receiver_ctx(off, dfn, concept, cov, blitz, off_tag, def_tags, oc_quality, dc_quality, plan_off, plan_def, protect, formation)
    if w.motion and w.motion.get("applied"):                          # la motion : points d'attaque selon le timing, lecture de la couverture par le QB
        mp = MOT.points(w.motion["id"], cov.family, "pass", w.motion["late"], True)
        ctx = {k: v + mp for k, v in ctx.items()}
        read_bonus += MOT.read_effect(w.motion["man_prob"], cov.family, aware)
    if T2.QB_CTX:                                                    # anticipation : un bon QB place le ballon avant que la fenêtre ne s'ouvre (et l'inverse)
        lead = T2.QB_CTX * (0.6 * (q["accuracy"] - R.QB_REF["accuracy"]) + 0.4 * (aware - R.QB_REF["awareness"]))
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
    # --- QB : drop, fausse remise, bootleg
    drop_depth, drop_time = G.DROP[depth]
    set_x = los + (drop_depth if formation == "under_center" else min(drop_depth + 0.5, -5.8 - (0.0 if depth == "short" else 1.0)))
    set_y = ball_y
    fake_until = 0.0
    if pa:
        fake_until = 0.65
        drop_time = max(drop_time, fake_until + 1.0) + T2.PA_EXTRA       # le drop se fait pendant la fausse remise
        set_x = los - 7.0
        if boot:
            set_x, set_y = los - 6.0, ball_y + 7.5 * G.BOOT_SIDE
    elif boot:                                                          # sprint out : pas de fausse remise, le QB sort directement vers le côté du bootleg
        set_x, set_y = los - 5.5, ball_y + 7.0 * G.BOOT_SIDE
    # --- receveurs et protection
    routes = routes or G.CONCEPT_ROUTES.get(concept.id, G.CONCEPT_ROUTES["short"])
    rb_main = w.body(off.rbs[0]) if off.rbs else None
    for b in w.off:
        if b.group in ("WR", "TE", "RB"):
            name = routes.get(b.label, "hitch")
            if protect and (b is rb_main or (b.group == "TE" and b.label == "Y")):
                name = "block"
            side = b.side or (1 if b.y >= ball_y else -1)
            if b.group == "RB" and not b.side:
                side = -G.BOOT_SIDE if pa else (1 if rng.random() < 0.5 else -1)
            pts, settle = G.route_points(name, b.x, b.y, side)
            base, mods = RT.split(name)
            if sticks is not None and base in STICK_ROUTES and pts:            # 3e essai : la route se pose au-delà de la ligne du 1er essai
                need = los + sticks + T2.STICKS_DEPTH - pts[0][0]
                if 0.0 < need <= 9.0:
                    pts = [(x + need, y) for x, y in pts]
            if b.group == "WR" and base not in SCREEN_ROUTES:                  # profil : le menaceur vertical descend plus loin, le technicien coupe plus court
                deep = T2.WR_DEPTH * R.air_profile(b.p) / (1.0 + R.Tuning.WR_AIR)
                pts = [(b.x + (x - b.x) * deep, y) for x, y in pts]
            elif b.group == "RB" and base in RB_OUTLETS:
                pts = [(x + T2.RB_SHIFT, y) for x, y in pts]
            pts = [(min(x, 109.0), y) for x, y in pts]                         # zone rouge : les routes s'arrêtent au fond de l'en-but
            short, late = _unlearned(b.p, concept.id) if name != "block" else (1.0, 0.0)
            if short < 1.0:                                       # jeu mal su : route coupée trop court, départ hésitant
                pts = [(b.x + (x - b.x) * short, y) for x, y in pts]
            b.route, b.settle, b.wp = pts, settle and b.group != "RB", 0      # le back ne s'arrête pas : il se présente en mouvement
            b.state = "block" if name == "block" else "route"
            b.info["route"] = name
            b.info["release"] = late
            if b.group == "RB" and name != "block":
                b.info["release"] = (0.95 if pa else 0.8) + late           # vérifie la protection (ou fait la fausse course) avant de sortir
                b.info["check"] = True
            b.info["brk"] = "speed" if "speed" in mods else "hard" if "hard" in mods else None
            b.info.pop("go_at", None)
            b.info.pop("home", None)
            b.info.pop("ready", None)
            b.info["chip"] = "chip" in mods and b.group in ("TE", "RB")
            b.info["stutter"] = "stutter" in mods
            if "stutter" in mods:
                b.info["release"] += STUTTER_LATE
            if b.info["chip"]:
                b.info["release"] = max(b.info["release"], CHIP_TIME + late)
                b.info["check"] = False
            if ("delay" in mods or "check" in mods) and b.group in ("TE", "RB"):      # bloque d'abord, sort ensuite
                b.state, b.info["go_at"], b.info["stay"] = "block", (DELAY_TIME if "delay" in mods else CHECK_TIME) + late, "check" in mods
                b.info["release"], b.info["check"] = 0.0, False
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
    if dfn.front in CUSTOM_FRONT_SPOTS:                     # front du joueur : la ligne coulisse, chacun prend son rusher dans l'ordre (pas de croisement)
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
    extra_ol = [o for o in ol if o.info.get("target") is None]
    star_ds = [w.body(p) for p in (chosen or ([star_p] if star_plan and star_p is not None else []))]
    star_ds = [d for d in star_ds if d is not None and id(d) in taken]
    star_d = star_ds[0] if star_ds else None
    for k, o in enumerate(extra_ol):                        # OL sans rusher : aide le duel le plus proche (double-team), ou celui du rusher dominant / désigné
        near = [x for x in ol if x.info.get("target") is not None]
        if star_ds:
            o.info["help"] = star_ds[k % len(star_ds)]
        elif near:
            o.info["help"] = min(near, key=lambda x: abs(x.y - o.y)).info["target"]
    blockers_extra = [b for b in w.off if b.state == "block" and b.group in ("RB", "TE")]
    unblocked = [d for d in rush_b if id(d) not in taken]
    for b in blockers_extra:
        if unblocked:
            d = min(unblocked, key=lambda d: d.dist(b))
            unblocked.remove(d)
            b.info["target"] = d
            taken.add(id(d))
        elif star_ds:                                           # personne d'autre à prendre : le RB / TE aide contre le rusher dominant / désigné
            b.info["help"] = star_ds[len(star_ds) - 1]
    if rb_main is not None and rb_main.info.get("check") and unblocked:      # le RB ramasse le blitzeur libre au lieu de sortir
        d = min(unblocked, key=lambda d: d.dist(rb_main))
        rb_main.state, rb_main.info["target"] = "block", d
        unblocked.remove(d)
        taken.add(id(d))
    # --- couverture : temps de réaction et retards
    for d in w.dfn:
        job = d.job
        aw = d.attr("awareness")
        d.react = max(0.1, T2.BALL_REACT - 0.005 * (aw - 75.0) + (0.12 if job is not None and job.kind == "man" else 0.0))
        if pa and job is not None and job.kind == "rush" and d.group == "DL":
            d.info["bite"] = (T2.PA_DL_BITE + (0.2 if def_tags and def_tags[0] == "run" else 0.0)) * run_threat       # la défense ne croit à la fausse remise que si la course est une menace
        if job is None or job.kind == "rush":
            continue
        if job.kind == "man":
            r = w.body(job.target)
            rr = r.p.mix(route__running=.6, speed=.25, agility=.15) if r is not None else 70.0
            rr = R.COVERAGE_REF + R.RECEIVER_WEIGHT * (rr - R.COVERAGE_REF)
            ms = R.coverage_value(d.p, d.p.mix(man_coverage=.6, speed=.2, awareness=.2))         # même poids de la qualité du défenseur que le moteur abstrait
            lag = T2.MAN_LAG + T2.MAN_SLOPE * (rr - ms) + T2.CTX_LAG * ctx.get(id(job.target), 0.0)
            if (press and d.group == "CB" or job.press) and r is not None:            # jam à la ligne : le receveur perd du temps... ou passe et laisse son homme derrière
                jam = d.p.mix(man_coverage=.5, strength=.3, speed=.2) - r.p.mix(route__running=.5, speed=.3, strength=.2)
                jam -= STUTTER_JAM if r.info.get("stutter") else 0.0
                if rng.random() < logistic(jam / 10.0):
                    r.info["release"] = max(r.info["release"], 0.45 + 0.1 * rng.random())
                    lag -= 0.10
                else:
                    r.info["release"] = max(r.info["release"], 0.12)
                    lag += 0.28
                    d.info["beaten"] = True
            d.info["lag"] = max(0.05, min(0.95, lag))
        else:
            zs = d.p.mix(zone_coverage=.55, awareness=.25, speed=.2)
            d.info["zreact"] = max(0.1, T2.ZONE_REACT - 0.006 * (zs - 75.0) - 0.006 * (R.coverage_value(d.p, zs) - zs))
        if pa and d.group in ("LB",) or (pa and d.group == "S" and d.x < los + 8.5):     # les linebackers mordent à la fausse course
            carrier = off.rbs[0] if off.rbs else None
            pa_pts = 0.9 + 0.1 * ((carrier.mix(speed=.3, vision=.4, trucking=.3) if carrier else 70.0) - 80.0) + FORMATIONS[formation]["play_action"]
            tag_run = def_tags and def_tags[0] == "run"
            d.info["bite"] = max(0.0, min(1.3, 0.55 + 0.05 * pa_pts - 0.012 * (aw - 75.0) + (0.35 if tag_run else 0.0))) * run_threat
    # --- progression
    p_read = R.read_probability(aware, dc_quality, oc_quality, read_bonus)
    read_ok = rng.random() < p_read
    flags: List[str] = []
    if not read_ok:
        flags.append("qb_misread")
    noise_sd = T2.OPEN_NOISE if read_ok else T2.MISREAD_NOISE
    max_reads = 1 + (aware >= 60) + (aware >= 75) + (aware >= 88)
    if protect:
        max_reads = min(max_reads, 2)
    order = [t for t in _progression(w, off, concept, rng) if w.body(t) is not None and (w.body(t).state == "route" or "go_at" in w.body(t).info)]
    order = order[:max(1, max_reads)] or [t for t in off.wrs + off.tes + off.rbs][:1]
    screen = concept.id == "screen"
    screen_b = None
    if screen:                                               # écran : un seul receveur (RB, sinon bulle d'un receveur), les OL lâchent leurs blocs
        first = next((t for t in R._targets_2d(off, concept, rng) if w.body(t) is not None), None) or (off.rbs or off.wrs)[0]
        screen_b = w.body(first)
        side = screen_b.side or (1 if screen_b.y >= ball_y else -1)
        name = "rb_screen" if screen_b.group == "RB" else "bubble"
        screen_b.route, screen_b.settle = G.route_points(name, screen_b.x, screen_b.y, side)
        if name == "rb_screen":
            screen_b.route = [(x + T2.SCREEN_SHIFT, y) for x, y in screen_b.route]
        screen_b.wp, screen_b.state, screen_b.info["release"], screen_b.info["check"] = 0, "route", 0.35, False
        screen_b.info["route"] = name
        order = [first]
        drop_time = 1.15
        for b in w.off:
            if b.group == "WR" and b is not screen_b and abs(b.y - screen_b.y) < 14:     # receveurs du côté de l'écran : ils bloquent
                b.state, b.info["screen_from"] = "screen", 0.4
    vb = _ball_speed(q, depth)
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
            bv = o.p.mix(pass_block_footwork=.5, pass_block_strenght=.5) if o.group == "OL" else R.Tuning.PICKED_UP_VALUE
            rush_matchups.append((o, t, rv - bv + common))
    for d in unblocked:
        rush_matchups.append((None, d, d.p.mix(pass_rush_technique=.55, pass_rush_strength=.45) - R.Tuning.UNBLOCKED_VALUE + common))
    for d in rush_b:
        if d.group != "DL":
            d.info["bite"] = max(d.info.get("bite", 0.0), T2.BLITZ_DELAY)        # un blitzeur part de plus loin : il déclenche après le snap
    # ------------------------------------------------------------------ boucle avant le lancer
    while w.t < 7.0:
        w.t += DT
        t = w.t
        # QB
        if pa and t < fake_until:
            qb.steer(los - 3.0, ball_y - 0.8 * G.BOOT_SIDE, factor=0.6)
            if rb_main is not None:
                rb_main.steer(los - 1.5, ball_y - 2.0 * G.BOOT_SIDE, factor=0.8, arrive=False)
        else:
            threat = _nearest_free_rusher(w, qb)
            if threat is not None and qb.dist(threat) < 4.0 and next_read is not None:
                ux, uy = _unit(qb.x - threat.x, qb.y - threat.y)
                qb.steer(min(qb.x + ux * 2.0, los - 1.5), G.clamp(qb.y + uy * 2.0, 2.0, G.FIELD_W - 2.0), factor=0.55)
            else:
                qb.steer(set_x, set_y, factor=0.9 if not boot else 1.0)
        if next_read is None and t >= drop_time - (0.25 if formation != "under_center" and not pa else 0.0):
            next_read = t
        # receveurs et bloqueurs
        for b in w.off:
            if b is not qb and b.pair is not None and "go_at" in b.info and b.state == "block" and t >= b.info["go_at"]:
                _leave_block(w, b, qb)                                  # engagé : il lâche son bloc (sauf check release)
            if b is qb or b.pair is not None:
                continue
            if "go_at" in b.info and b.state == "block" and t >= b.info["go_at"]:
                _leave_block(w, b, qb)
            if b.info.get("chip") and t <= CHIP_TIME:
                _chip(w, b, rush_b)
            if b.state == "route":
                if pa and b is rb_main and t < fake_until:
                    continue
                _route_step(b, t)
            elif b.state == "screen":
                if t >= b.info.get("screen_from", 0.0):
                    _escort(w, b, screen_b, skip=rush_b)              # les rushers sont laissés passer : on bloque devant l'écran
                else:
                    b.hold(0.5)
            elif b.group == "OL" or b.state == "block":
                _pass_block_move(w, b, qb, los)
        if screen and t >= T2.SCREEN_RELEASE and not w.flags_screen:      # les OL laissent passer les rushers et sortent bloquer devant
            w.flags_screen = True
            for o in ol:
                if o.pair is not None:
                    w.release(o.pair, "d", (qb.x, qb.y))
                o.state, o.stun, o.info["screen_from"] = "screen", 0.0, t + 0.2
                o.info.pop("beaten", None)
        # défense
        for d in w.dfn:
            if d.pair is not None:
                continue
            _cover_step(w, d, qb, t, los)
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
            pressured = True
            flags.append("pressure")
            max_after = 1 + (aware >= 88)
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
            if rng.random() < logistic(T2.SACK_BIAS + lunge + on_move + (hit - mob) / T2.SACK_SCALE - T2.SACK_MOB * (mob - 65.0)):
                away = R.clip(T2.AWAY_BASE + T2.AWAY_AWARE * (aware - 75.0) + T2.AWAY_DOMINANT * max(0.0, hit - mob - T2.AWAY_FROM), 0.0, 0.5)
                if rng.random() < away:
                    outcome = "throwaway"
                    break
                outcome, sacker = "sack", threat
                break
            threat.stun = 0.9
            w.mark("escape", player=qbp.id)
        # lectures
        if next_read is not None and t >= next_read and i_read < len(order):    # ceux qui bloquent encore passent après
            order[i_read:] = sorted((x for x in order[i_read:] if not w.body(x).info.get("home")), key=lambda x: _held(w, w.body(x)))
        if next_read is not None and t >= next_read and i_read < len(order) and not _held(w, w.body(order[i_read])):
            r = w.body(order[i_read])
            win, px, py, T, d_near = _window(w, qb, r, vb, ctx.get(id(order[i_read]), 0.0))
            perceived = win + rng.gauss(0.0, noise_sd)
            if sticks is not None and not screen:                               # 3e essai : derrière la ligne du 1er essai d'abord
                perceived += T2.STICKS_READ if px - los >= sticks else -T2.STICKS_READ
            if px - los > T2.MAX_AIR:                                         # trop loin pour ce lancer : il attend ou regarde ailleurs
                perceived -= T2.FAR_PENALTY
            thr = T2.THR_BASE - T2.THR_ACC * (q["accuracy"] - 80.0) - T2.THR_STEP * i_read - (99.0 if screen else 0.0)
            if px - los > T2.DEEP_FROM:                                        # le long ballon ne part que sur un receveur nettement détaché
                thr += T2.THR_DEEP
            reads.append({"read": i_read + 1, "target": r.p.id, "name": r.p.name, "position": r.p.position, "open": round(perceived, 1)})
            if best is None or perceived > best[0]:
                best = (perceived, r, win, px, py, T, d_near, i_read)
            if perceived >= thr:
                reads[-1]["thrown"] = True
                target_b, outcome = r, "throw"
                break
            i_read += 1
            next_read = t + T2.READ_DT * (0.7 if pressured else 1.0)
        imminent = threat is not None and qb.dist(threat) < 1.8
        if (next_read is not None and i_read >= len(order)) or (imminent and next_read is not None):
            if pressured and rng.random() < T2.THROWAWAY:
                outcome = "throwaway"
                break
            lane_free = not any(d.pair is None and d.x > qb.x - 1 and d.dist(qb) < 5.0 and d.job and d.job.kind == "rush" for d in w.dfn)
            if pressured and lane_free and rng.random() < R.clip(T2.SCRAMBLE_BASE + 0.01 * (q["speed"] - 75), 0.05, 0.6):
                outcome = "scramble"
                break
            if best is not None and not pressured and best[0] < T2.FORCE_MIN and \
                    rng.random() < R.clip(T2.SAFE_AWAY + 0.01 * (aware - 75.0), 0.05, 0.9):
                outcome = "throwaway"                                           # poche propre, personne d'ouvert : il ne force pas
                break
            if best is not None and (not imminent or best[0] > -2.5):
                target_b, outcome = best[1], "throw"
                reads[best[7]]["thrown"] = True
                reads[best[7]]["forced"] = True
                flags.append("forced_throw")
                break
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
                           fumble_lost=rng.random() < 0.10)
        return _finish(res, w, qb)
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
        tackler, how = _carry(w, qb, 0.0, flags, w.t + 8.0, slide_after=4.0)
        yards = int(round(min(qb.x, 100.0) - los)) if how != "touchdown" else int(100 - los)
        res = R.PassResult("scramble", max(0, yards), qbp, flags=flags + (["out_of_bounds"] if how == "out_of_bounds" else []), reads=reads,
                           matchups=matchups)
        res.tackler = tackler.p if tackler is not None else None
        return _finish(res, w, qb)
    return _throw_and_catch(w, qb, target_b, qbp, depth, vb, acc_mix, pressured, ctx, flags, reads, matchups, los, boot, concept)


def _finish(res, w: World, qb: Body, end_y: Optional[float] = None):
    w.mark("end")
    for _ in range(4):
        w.t += DT
        for b in w.bodies:
            b.hold(0.5)
        w.frame()
    res.motion = getattr(w, "motion", None)
    res.trace = w.rec.export()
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


def _route_step(b: Body, t: float):
    if t < b.info.get("release", 0.0):
        if b.info.get("check"):
            b.steer(b.x0 + 0.3, b.y0, factor=0.3)
        else:
            b.hold(0.3)
        return
    rr = b.attr("route running")
    brk = b.info.get("brk")
    if b.wp < len(b.route):
        tx, ty = b.route[b.wp]
        cut = 0.5 + max(0.0, 100.0 - rr) / 90.0
        if brk:
            cut *= SPEED_RADIUS if brk == "speed" else HARD_RADIUS
        last = b.wp == len(b.route) - 1
        if b.dist_to(tx, ty) < (0.35 if last and b.settle else cut):
            b.wp += 1
            if b.wp < len(b.route):
                tx, ty = b.route[b.wp]
                last = b.wp == len(b.route) - 1
        v_end = None
        if not last:                                          # freine avant la cassure selon l'angle (un bon route runner garde plus de vitesse)
            nx, ny = b.route[b.wp + 1]
            ax, ay = _unit(tx - b.x, ty - b.y)
            bx_, by_ = _unit(nx - tx, ny - ty)
            cos_t = ax * bx_ + ay * by_
            v_end = b.vmax * max(0.25, min(1.0, 0.55 + 0.45 * cos_t + 0.004 * (rr - 75.0)))
            if brk == "speed":                                # arrondi : presque pas de freinage
                v_end = max(v_end, b.vmax * SPEED_KEEP)
            elif brk == "hard":
                v_end *= HARD_BRAKE
        burst = (rr - HARD_FROM) / HARD_DIV if brk == "hard" and b.wp else 0.0      # la relance après le plant : un gain seulement s'il sait le faire
        b.steer(tx, ty, factor=carry_speed_factor(b.vmax), arrive=last and b.settle, acc_mult=1.0 + (rr - 75.0) / 100.0 + burst, v_end=v_end)
    elif b.settle:
        b.hold(0.4)
    else:
        sp = b.speed
        ux, uy = (b.vx / sp, b.vy / sp) if sp > 0.3 else (1.0, 0.0)
        ty = b.y + uy * 3.0
        if ty < 1.5 or ty > G.FIELD_W - 1.5:                 # le long de la ligne de touche
            uy = 0.0
            ux = 1.0
        b.steer(b.x + ux * 3.0, G.clamp(b.y + uy * 3.0, 1.0, G.FIELD_W - 1.0), factor=carry_speed_factor(b.vmax), arrive=False)


def _held(w: World, b: Body) -> bool:
    """Encore en protection, ou tout juste sorti : le QB ne le regarde pas encore."""
    return (b.state == "block" and "go_at" in b.info) or w.t < b.info.get("ready", 0.0)


def _leave_block(w: World, b: Body, qb: Body):
    """Bloque puis sort. En « check release », il reste s'il a un rusher à lui."""
    if b.info.get("stay") and (b.pair is not None or b.info.get("target") is not None):
        del b.info["go_at"]
        b.state, b.info["home"] = "block", True
        return
    if b.pair is not None:
        w.release(b.pair, "d", (qb.x, qb.y))
    b.state, b.stun = "route", 0.0
    b.info.pop("go_at", None)
    b.info["ready"] = w.t + LOOK_DELAY
    b.info.pop("target", None)


def _chip(w: World, b: Body, rush_b):
    """Coup d'épaule au passage : le rusher proche est ralenti, une seule fois."""
    for d in rush_b:
        if d.pair is None and d.dist(b) < CHIP_REACH:
            d.stun = max(d.stun, CHIP_STUN)
            b.info["chip"] = False
            return


def _pass_block_move(w: World, o: Body, qb: Body, los: float):
    if o.stun > 0:
        o.hold(0.6)
        return
    tgt = o.info.get("target")
    if tgt is None or tgt.pair is not None and tgt.pair.b is not o:
        help_t = o.info.get("help")
        if help_t is not None and help_t.pair is not None and help_t.dist(o) < 3.0:
            w.engage(o, help_t, 0.0, "pass")
            return
        free = [d for d in w.dfn if d.pair is None and d.job is not None and d.job.kind == "rush" and d.dist(o) < 4.0]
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
                bv = max(bv, R.Tuning.PICKED_UP_VALUE - 18.0)
            w.engage(o, d, bv - rv - common + (w.rng.gauss(0.0, T2.RUSH_NOISE) if T2.RUSH_NOISE else 0.0), "pass")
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


def _cover_step(w: World, d: Body, qb: Body, t: float, los: float):
    job = d.job
    if d.state == "down":
        d.hold(0.3)
        return
    if job is None:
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
    bite = d.info.get("bite", 0.0)
    if bite and t < bite:                                    # mord à la fausse course : avance vers la ligne
        d.steer(los + 1.0, d.y + 0.3 * (w.ball_y - d.y), factor=0.7)
        return
    if job.kind == "man":
        r = w.body(job.target)
        if r is not None and d.info.get("matched"):          # zone « match » ou règle : il suit le receveur qu'il a pris
            lag = int(round(d.info.get("lag", 0.3) / DT))
            hx, hy = r.hist[-1 - lag] if len(r.hist) > lag else (r.x, r.y)
            lead = 1.5 + 0.35 * max(0.0, r.vx) if hx - los > READ_DEPTH else 0.3
            d.steer(hx + lead, hy, arrive=False, v_end=max(r.speed, 1.0))
            return
        if r is None:
            d.hold(0.5)
            return
        lag = int(round(d.info.get("lag", 0.3) / DT))
        hx, hy = r.hist[-1 - lag] if len(r.hist) > lag else (r.x0, r.y0)
        # coussin de départ qui se referme (le défenseur recule en miroir au lieu de foncer sur son receveur), puis il colle à la trace
        cushion = max(0.6, (d.x0 - r.x0) - 1.5 * t)
        tx = max(hx + cushion + 0.35 * max(0.0, r.vx), d.x0 - 1.0)   # recule en anticipant la vitesse du receveur, ne redescend jamais
        d.steer(tx, hy, arrive=False, v_end=max(r.speed, 1.0))
        return
    # zone (et safety libre) : on recule vers le landmark, puis on se place sur le receveur le plus menaçant de la zone
    if job.read:
        _read_two(w, d, t, los)
        return
    lx, ly = job.x, job.y
    if t < d.info.get("zreact", 0.3) + 0.4:
        d.steer(lx, ly, factor=0.85)
        return
    radius = 11.0 if job.deep else 7.5
    threat, tscore = None, -1e9
    for r in w.off:
        if r.state != "route":
            continue
        if job.deep:                                         # zone profonde : les receveurs qui montent dans son couloir
            if r.x < los + 6.0 or abs(r.y - ly) > radius or lx - r.x > 14.0:
                continue
            score = r.x + 0.5 * max(0.0, r.vx) - 0.3 * abs(r.y - ly)
        else:
            dist = math.hypot(r.x - lx, r.y - ly)
            if dist > radius:
                continue
            score = -dist - 0.3 * max(0.0, r.x - lx)
        if score > tscore:
            threat, tscore = r, score
    if threat is None:
        d.steer(lx, ly, factor=0.8)
        return
    if job.match:
        d.job = G.Job("man", threat.p)
        d.info["matched"], d.info["lag"] = True, T2.MAN_LAG
    if job.deep:                                             # reste au-dessus du receveur (coussin) et dans son couloir
        tx = max(lx - 1.0, threat.x + 2.5 + 0.35 * max(0.0, threat.vx))
        ty = G.clamp(threat.y, ly - radius, ly + radius)
        d.steer(tx, ty, arrive=False, v_end=0.0 if tx - d.x < 0.5 else None)
        return
    lag = int(round(d.info.get("zreact", 0.3) / DT))
    hx, hy = threat.hist[-1 - lag] if len(threat.hist) > lag else (threat.x, threat.y)
    ux, uy = _unit(qb.x - hx, qb.y - hy)
    tx, ty = hx + ux * 1.2, hy + uy * 1.2
    if math.hypot(tx - lx, ty - ly) > radius * 1.25:
        ux, uy = _unit(tx - lx, ty - ly)
        tx, ty = lx + ux * radius * 1.25, ly + uy * radius * 1.25
    d.steer(tx, ty, arrive=True)


def _fly(w: World, qb: Body, bx: float, by: float, vb: float, receiver: Optional[Body]):
    T = math.hypot(bx - qb.x, by - qb.y) / vb
    w.flight = (qb.x, qb.y, bx, by, w.t, w.t + T)
    w.holder = None
    w.mark("throw", x=round(bx, 1), y=round(by, 1))
    return T


def _throw_and_catch(w: World, qb: Body, r: Body, qbp, depth: str, vb: float, acc_mix: float, pressured: bool, ctx: Dict[int, float],
                     flags: List[str], reads, matchups, los: float, boot: bool, concept: PassConcept):
    rng = w.rng
    cx = ctx.get(id(r.p), 0.0)
    px, py, T = _aim(w, qb, r, vb)
    sd = {"short": T2.ERR_SHORT, "intermediate": T2.ERR_MID, "deep": T2.ERR_DEEP}[depth] * max(0.4, 1.0 + T2.ERR_ACC * (85.0 - acc_mix)) * (1.45 if pressured else 1.0) * (1.0 if boot else 1.0)
    bx, by = px + rng.gauss(0.0, sd * 1.15), py + rng.gauss(0.0, sd)
    T = _fly(w, qb, bx, by, vb, r)
    t_land = w.t + T
    r.state = "ball"
    react_extra = T2.CTX_LAG * cx
    for d in w.dfn:
        d.info["ball_t"] = w.t + max(0.05, d.react + react_extra)
    # vol du ballon
    while w.t < t_land - 1e-6:
        w.t += DT
        if w.t >= t_land - 0.75 * T or r.dist_to(bx, by) < 6.0:
            r.steer(bx, by, arrive=True)
        else:
            _route_step(r, w.t)
        for b in w.off:
            if b is r or b is qb or b.pair is not None:
                continue
            if b.state == "route":
                _route_step(b, w.t)
            else:
                b.hold(0.6)
        qb.hold(0.5)
        for d in w.dfn:
            if d.pair is not None:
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
        w.frame()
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
    out_of_field = by < 0.0 or by > G.FIELD_W or bx > 110.0
    d_catch = best_d.p.mix(catching=.6, awareness=.4) if best_d is not None else 50.0
    # 1. balle hors de portée du receveur
    if dr > T2.CATCH_R + 0.6 or out_of_field:
        if best_d is not None and dd < T2.PLAY_R and not out_of_field and rng.random() < T2.INT_STRAY * T2.INT_DEPTH.get(depth, 1.0) * R.clip((d_catch - 40) / 50, 0.2, 1.2) * _int_pos(best_d):
            return _interception(w, qb, rp, best_d, flags, reads, matchups, air, bx, by, los)
        w.mark("incomplete")
        res = R.PassResult("incomplete", 0, qbp, rp, defender, flags, reads, matchups, air_yards=air)
        return _finish(res, w, qb, w.ball_y)
    contested = best_d is not None and dd < T2.PLAY_R + 0.7
    p_c = R.clip(T2.CATCH_BASE + T2.CATCH_SKILL * (rp["catching"] - 85.0) - T2.CATCH_DIST * max(0.0, dr - 0.8), 0.05, 0.98)
    if contested:
        d_skill = best_d.p.mix(man_coverage=.35, zone_coverage=.25, catching=.2, size=.2)
        d_skill = R.coverage_value(best_d.p, d_skill)
        r_skill = R.COVERAGE_REF + R.RECEIVER_WEIGHT * (rp.mix(catching=.5, size=.3, route__running=.2) - R.COVERAGE_REF)
        z = T2.CONTEST_BIAS + (dr - dd) * T2.CONTEST_DIST + (d_skill - r_skill) / T2.CONTEST_SCALE - 0.05 * cx
        if rng.random() < logistic(z):
            p_int = T2.INT_SHARE * T2.INT_DEPTH.get(depth, 1.0) * R.clip((d_catch - 40.0) / 45.0, 0.2, 1.3) * (1.3 if dd < dr else 0.75) * _int_pos(best_d)
            if rng.random() < p_int:
                return _interception(w, qb, rp, best_d, flags, reads, matchups, air, bx, by, los)
            w.mark("breakup", player=best_d.p.id)
            dpi = rng.random() < R.Tuning.DPI_RATE[depth] * T2.DPI_MULT
            res = R.PassResult("incomplete", 0, qbp, rp, defender, flags + (["dpi"] if dpi else []), reads, matchups, dpi=dpi, air_yards=air)
            return _finish(res, w, qb, w.ball_y)
        p_c *= 0.88
    if rng.random() >= p_c:
        w.mark("drop", player=rp.id)
        res = R.PassResult("incomplete", 0, qbp, rp, defender, flags, reads, matchups, air_yards=air)
        return _finish(res, w, qb, w.ball_y)
    # 2. réception puis yards après la réception
    w.mark("catch", player=rp.id)
    r.x, r.y = bx + (r.x - bx) * 0.3, by + (r.y - by) * 0.3
    slow = {"short": T2.SLOW_SHORT, "intermediate": T2.SLOW_MID, "deep": T2.SLOW_DEEP}[depth]                               # la réception coûte de la vitesse (surtout en extension sur une passe longue)
    if r.group == "RB":
        slow = T2.RB_SLOW
        for d in w.dfn:                                       # leur attention était sur les receveurs plus loin : un temps de retard
            if d.dist(r) < T2.RB_REACT_R:
                d.stun = max(d.stun, T2.RB_REACT)
    r.vx, r.vy = r.vx * slow, r.vy * slow
    w.holder = r
    r.state = "carrier"
    for d in w.dfn:
        if d.job is not None and d.job.kind == "rush" and d.pair is not None:
            w.release(d.pair, "o")
    yac_ctx = 0.4 * cx + T2.YAC_CTX + (T2.YAC_SHORT if depth == "short" else 0.0) - (T2.RB_YAC if r.group == "RB" else 0.0)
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
    res.tackler = tackler.p if tackler is not None else None
    w.mark("end", how=how)
    w.frame()
    res.motion = getattr(w, "motion", None)
    res.trace = w.rec.export()
    res.end_y = r.y
    return res


def _int_pos(d: Body) -> float:
    """Répartition des interceptions entre corners et safeties (calée sur le moteur de ligue)."""
    return T2.INT_CB if d.group == "CB" else T2.INT_S if d.group == "S" else 1.0


def _interception(w: World, qb: Body, rp, d: Body, flags, reads, matchups, air, bx, by, los):
    w.mark("interception", player=d.p.id)
    w.holder = d
    back = int(R.clip(w.rng.gauss(7, 9), 0, 45))
    res = R.PassResult("interception", 0, qb.p, rp, d.p, flags, reads, matchups, return_yards=back, air_yards=air)
    return _finish(res, w, qb, by)
