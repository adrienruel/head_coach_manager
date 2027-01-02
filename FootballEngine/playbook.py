"""
Vocabulaire tactique. Tout est dans des registres (dicts) : ajouter un concept de passe, une couverture ou un blitz = ajouter une entrée.
Les valeurs d'adéquation sont en « points de notes » : elles s'ajoutent aux écarts de niveau entre joueurs (échelle ~0-100).
"""
import json
import os
from functools import lru_cache
from dataclasses import dataclass, field, replace
from typing import Dict, Optional, Tuple

# ----------------------------------------------------------------------------- personnels
@dataclass(frozen=True)
class OffPersonnel:
    code: str            # « 11 » = 1 RB, 1 TE (donc 3 WR)
    rb: int
    te: int
    ol: int = 5          # 6 = sixième lineman (« j », jumbo) : inéligible, il prend la place d'un receveur
    tackle: bool = False   # « t » : un des tight ends est un lineman déclaré éligible (tackle-eligible), il compte comme TE

    @property
    def wr(self):
        return 5 - self.rb - self.te - (self.ol - 5)

    @property
    def label(self):
        return self.code + (" · 6th OL, ineligible" if self.ol > 5 else " · tackle-eligible" if self.tackle else "")


STANDARD_PERSONNEL = ("10", "11", "12", "13", "20", "21", "22")
HEAVY_PERSONNEL = ("12j", "21j", "22j", "12t", "22t")        # six linemen : le sixième inéligible (j), ou éligible à la place d'un TE (t)
OFF_PERSONNEL: Dict[str, OffPersonnel] = {c: OffPersonnel(c, int(c[0]), int(c[1]), 6 if c.endswith("j") else 5, c.endswith("t")) for c in STANDARD_PERSONNEL + HEAVY_PERSONNEL}


@dataclass(frozen=True)
class DefPersonnel:
    id: str
    dl: int
    lb: int
    cb: int
    s: int
    fit_as: str = ""          # package dont on emprunte la colonne des tableaux « fit » des jeux de course (aucune ne connaît ce package)


DEF_PERSONNEL: Dict[str, DefPersonnel] = {
    "4-3": DefPersonnel("4-3", 4, 3, 2, 2), "3-4": DefPersonnel("3-4", 3, 4, 2, 2),
    "nickel": DefPersonnel("nickel", 4, 2, 3, 2), "dime": DefPersonnel("dime", 4, 1, 4, 2),
    "3-3-5": DefPersonnel("3-3-5", 3, 3, 3, 2, fit_as="nickel"),          # trois linemen, trois linebackers, cinq defensive backs (le « 3-3 stack »)
}

# ----------------------------------------------------------------------------- jeux de course
@dataclass(frozen=True)
class RunPlay:
    id: str
    name: str
    gap: str             # inside / outside
    side: str            # left / center / right
    fit: Dict[str, float] = field(default_factory=dict)      # points pour l'attaque selon le personnel défensif vu (« blitz » : si la défense blitze)
    carrier: str = "RB"  # « QB » : le quarterback porte le ballon ; « WR » : un receveur (reverse)
    max_yards: int = 0   # plafond de gain (0 = aucun) : le sneak ne donne que quelques yards
    bonus: float = 0.0   # points d'exécution propres au jeu
    style: str = ""      # « power » : le guard du côté faible tire sans leurre ; vide : déduit de l'identifiant (draw, counter, sneak)
    trick: bool = False  # jeu « truqué » : privilégié par les coachs qui aiment les trick plays (philosophie trick_plays)
    min_rb: int = 0      # nombre de running backs / fullbacks demandé (iso : un fullback de tête)
    option: bool = False  # le QB lit un défenseur et décide en cours de jeu : garder le ballon ou le donner (resolve.option_decision)
    rpo: str = ""         # RPO : identifiant de la passe rapide lancée si la lecture dit « lance » (resolve.rpo_decision), sinon remise du jeu de course
    aim: Optional[float] = None       # concept du joueur (custom_run) : point visé par rapport au ballon (gauche > 0) ; None : geometry.run_aim
    width: float = 1.5                # ... largeur du couloir
    pullers: Tuple[str, ...] = ()     # ... linemen qui tirent (LT LG RG RT)
    jobs: Dict[str, str] = field(default_factory=dict)       # ... étiquette -> tâche (block, lead, crack, stalk, runoff)
    rules: Dict[str, str] = field(default_factory=dict)      # ... étiquette -> règle de bloc (block_rules.RULES) ; absent : la façon de bloquer choisie
    front: str = ""                   # ... façon de bloquer choisie (custom_run.SCHEMES)
    kick: str = ""                    # ... étiquette du joueur qui sort le dernier homme de la ligne
    ctx_adj: float = 0.0              # ... recalage 2D
    runner: str = ""                  # ... étiquette du porteur choisi ; vide : le porteur habituel (`carrier`)
    give: str = ""                    # ... façon de donner le ballon (custom_run.GIVES) ; vide : remise main à main
    opt: str = ""                     # ... façon de jouer l'option (run_schemes.OPTIONS) ; vide : lecture simple (`read`)
    give_aim: float = 0.0             # ... option : où va le back quand le QB donne (yards depuis le ballon, positif du côté de `aim`)
    read: str = ""                    # le joueur lu (resolve.READS) : option ou RPO ; vide : l'ailier défensif (option) ou le linebacker (RPO)


RUN_PLAYS: Dict[str, RunPlay] = {p.id: p for p in (
    RunPlay("inside_left", "Inside zone strong", "inside", "left"), RunPlay("inside_center", "Inside zone center", "inside", "center"),
    RunPlay("inside_right", "Inside zone weak", "inside", "right"), RunPlay("outside_left", "Outside run strong", "outside", "left"),
    RunPlay("outside_right", "Outside run weak", "outside", "right"),
    RunPlay("draw", "Draw", "inside", "center", {"dime": 4.0, "nickel": 2.0, "4-3": -1.0, "3-4": -2.0, "blitz": 3.0}),
    RunPlay("counter_left", "Strong counter", "inside", "left", {"blitz": 2.5, "3-4": 1.0}),
    RunPlay("counter_right", "Weak counter", "inside", "right", {"blitz": 2.5, "3-4": 1.0}),
    RunPlay("qb_sneak", "QB sneak", "inside", "center", {}, "QB", 3, 4.0),
    # Power Run : le guard du côté faible tire et ouvre le couloir (mêmes blocs que le counter, sans le leurre)
    RunPlay("power_left", "Power strong", "inside", "left", {"4-3": 1.0, "3-4": -0.5, "blitz": -1.5}, bonus=0.6, style="power"),
    RunPlay("power_right", "Power weak", "inside", "right", {"4-3": 1.0, "3-4": -0.5, "blitz": -1.5}, bonus=0.6, style="power"),
    # Wide Zone / Option : toss sweep, le porteur prend toute la largeur ; bon contre les fronts légers, risqué contre les OLB qui tiennent le bord
    RunPlay("toss_left", "Toss sweep strong", "outside", "left", {"dime": 3.0, "nickel": 1.5, "4-3": 0.5, "3-4": -1.5, "blitz": 1.5}),
    RunPlay("toss_right", "Toss sweep weak", "outside", "right", {"dime": 3.0, "nickel": 1.5, "4-3": 0.5, "3-4": -1.5, "blitz": 1.5}),
    # Option / RPO : le quarterback lit l'ailier défensif et garde le ballon (résultat selon sa vitesse et son agilité, pas sa force)
    RunPlay("read_option_left", "Read option strong (QB reads)", "outside", "left", {"nickel": 1.0, "dime": 1.5, "3-4": -1.0, "blitz": -2.0}, "QB", 0, 7.0, option=True),
    RunPlay("read_option_right", "Read option weak (QB reads)", "outside", "right", {"nickel": 1.0, "dime": 1.5, "3-4": -1.0, "blitz": -2.0}, "QB", 0, 7.0, option=True),
    # trick play : reverse, un receveur reprend le ballon à contre-courant (la défense qui court vers l'autre côté est piégée)
    RunPlay("reverse", "Reverse", "outside", "right", {"blitz": 2.0, "3-4": 0.5}, "WR", 0, 0.3, "", True),
    # --- course intérieure : dive rapide, trap (le guard piège le tackle qui pénètre), iso (le fullback ouvre dans le trou)
    RunPlay("dive", "Dive", "inside", "center", {"nickel": 1.0, "dime": 2.0, "3-4": -1.0, "4-3": 0.3, "blitz": -1.0}, bonus=0.4),
    RunPlay("trap_left", "Trap strong", "inside", "left", {"3-4": 1.0, "4-3": 0.6, "blitz": 3.0, "dime": -1.0}, bonus=0.3, style="power"),
    RunPlay("trap_right", "Trap weak", "inside", "right", {"3-4": 1.0, "4-3": 0.6, "blitz": 3.0, "dime": -1.0}, bonus=0.3, style="power"),
    RunPlay("iso_left", "Iso / lead strong", "inside", "left", {"4-3": 0.8, "3-4": 0.5, "nickel": -1.5, "dime": -3.0, "blitz": -1.0}, bonus=0.8, min_rb=2),
    RunPlay("iso_right", "Iso / lead weak", "inside", "right", {"4-3": 0.8, "3-4": 0.5, "nickel": -1.5, "dime": -3.0, "blitz": -1.0}, bonus=0.8, min_rb=2),
    # --- course extérieure : stretch (zone, le porteur lit et recoupe), buck sweep (le guard tire vers l'extérieur), triple option (pitch)
    RunPlay("stretch_left", "Stretch strong", "outside", "left", {"dime": 2.0, "nickel": 1.0, "4-3": 0.3, "3-4": -1.0, "blitz": 1.0}, bonus=0.2),
    RunPlay("stretch_right", "Stretch weak", "outside", "right", {"dime": 2.0, "nickel": 1.0, "4-3": 0.3, "3-4": -1.0, "blitz": 1.0}, bonus=0.2),
    RunPlay("buck_left", "Buck sweep strong", "outside", "left", {"4-3": 0.8, "3-4": -0.5, "nickel": 0.5, "blitz": -1.0}, bonus=0.5, style="power"),
    RunPlay("buck_right", "Buck sweep weak", "outside", "right", {"4-3": 0.8, "3-4": -0.5, "nickel": 0.5, "blitz": -1.0}, bonus=0.5, style="power"),
    RunPlay("triple_option_left", "Triple option strong (pitch)", "outside", "left", {"nickel": 1.2, "dime": 2.0, "3-4": -1.0, "blitz": -1.5}, bonus=4.2, option=True),
    RunPlay("triple_option_right", "Triple option weak (pitch)", "outside", "right", {"nickel": 1.2, "dime": 2.0, "3-4": -1.0, "blitz": -1.5}, bonus=4.2, option=True),
    # --- le quarterback garde : QB power (dans le trou, courses de lecture), le résultat vient de sa vitesse / agilité
    RunPlay("qb_power_left", "QB power strong", "inside", "left", {"nickel": 1.0, "dime": 2.0, "3-4": -1.5, "blitz": -2.0}, "QB", 0, 5.5),
    RunPlay("qb_power_right", "QB power weak", "inside", "right", {"nickel": 1.0, "dime": 2.0, "3-4": -1.5, "blitz": -2.0}, "QB", 0, 5.5),
    # --- spread : speed option, counter read (bash), power read, QB draw, RPO (inside zone + bubble / slant / stick)
    RunPlay("speed_option_left", "Speed option strong", "outside", "left", {"nickel": 0.8, "dime": 1.5, "3-4": -1.0, "blitz": -1.5}, bonus=4.0, option=True),
    RunPlay("speed_option_right", "Speed option weak", "outside", "right", {"nickel": 0.8, "dime": 1.5, "3-4": -1.0, "blitz": -1.5}, bonus=4.0, option=True),
    RunPlay("counter_read_left", "Counter read strong (bash)", "inside", "left", {"blitz": 1.5, "3-4": 0.5, "nickel": 0.3}, bonus=3.5, style="counter", option=True),
    RunPlay("counter_read_right", "Counter read weak (bash)", "inside", "right", {"blitz": 1.5, "3-4": 0.5, "nickel": 0.3}, bonus=3.5, style="counter", option=True),
    RunPlay("power_read_left", "Power read strong", "inside", "left", {"nickel": 0.5, "dime": 1.0, "3-4": -1.0, "blitz": -1.5}, bonus=3.5, style="power", option=True),
    RunPlay("power_read_right", "Power read weak", "inside", "right", {"nickel": 0.5, "dime": 1.0, "3-4": -1.0, "blitz": -1.5}, bonus=3.5, style="power", option=True),
    RunPlay("qb_draw", "QB draw", "inside", "center", {"dime": 3.0, "nickel": 1.5, "4-3": -1.0, "3-4": -2.0, "blitz": 3.0}, "QB", 0, 4.5),
    RunPlay("rpo_bubble_left", "RPO inside zone + bubble strong", "inside", "left", {}, bonus=0.5, rpo="bubble_screen"),
    RunPlay("rpo_bubble_right", "RPO inside zone + bubble weak", "inside", "right", {}, bonus=0.5, rpo="bubble_screen"),
    RunPlay("rpo_slant_left", "RPO inside zone + slant strong", "inside", "left", {}, bonus=0.5, rpo="slant"),
    RunPlay("rpo_slant_right", "RPO inside zone + slant weak", "inside", "right", {}, bonus=0.5, rpo="slant"),
    RunPlay("rpo_stick_left", "RPO inside zone + stick strong", "inside", "left", {}, bonus=0.5, rpo="stick"),
    RunPlay("rpo_stick_right", "RPO inside zone + stick weak", "inside", "right", {}, bonus=0.5, rpo="stick"),
    # --- receveur porteur (motion) : jet sweep, le receveur part en mouvement et prend le ballon à pleine vitesse (moteur abstrait)
    RunPlay("jet_sweep_left", "Jet sweep strong", "outside", "left", {"4-3": 0.8, "3-4": -1.0, "nickel": 1.0, "blitz": 1.5}, "WR", 0, 0.6),
    RunPlay("jet_sweep_right", "Jet sweep weak", "outside", "right", {"4-3": 0.8, "3-4": -1.0, "nickel": 1.0, "blitz": 1.5}, "WR", 0, 0.6))}

RUN_PLAYS.update({p.id: p for p in (
    RunPlay("zone_slice_left", "Inside zone slice strong", "inside", "left", {"4-3": 0.4, "nickel": 0.6, "dime": 1.0, "3-4": -0.3, "blitz": -0.5}, bonus=0.3),
    RunPlay("zone_slice_right", "Inside zone slice weak", "inside", "right", {"4-3": 0.4, "nickel": 0.6, "dime": 1.0, "3-4": -0.3, "blitz": -0.5}, bonus=0.3),
    RunPlay("lead_stretch_left", "Fullback stretch strong", "outside", "left", {"4-3": 0.5, "nickel": 0.5, "dime": 1.5, "3-4": -0.8, "blitz": 0.8}, bonus=0.3, min_rb=2),
    RunPlay("lead_stretch_right", "Fullback stretch weak", "outside", "right", {"4-3": 0.5, "nickel": 0.5, "dime": 1.5, "3-4": -0.8, "blitz": 0.8}, bonus=0.3, min_rb=2))})

RUN_PLAYS.update({p.id: p for p in (
    RunPlay("duo_left", "Duo strong", "inside", "left", {"4-3": 0.7, "nickel": 0.9, "dime": 1.2, "3-4": 0.3, "blitz": -0.2}, bonus=0.2),
    RunPlay("duo_right", "Duo weak", "inside", "right", {"4-3": 0.7, "nickel": 0.9, "dime": 1.2, "3-4": 0.3, "blitz": -0.2}, bonus=0.2),
    RunPlay("crack_toss_left", "Crack toss strong", "outside", "left", {"4-3": 0.4, "nickel": 0.6, "dime": 1.8, "3-4": 0.3, "blitz": 1.0}, bonus=0.2),
    RunPlay("crack_toss_right", "Crack toss weak", "outside", "right", {"4-3": 0.4, "nickel": 0.6, "dime": 1.8, "3-4": 0.3, "blitz": 1.0}, bonus=0.2),
    RunPlay("pin_pull_left", "Pin and pull strong", "outside", "left", {"4-3": 0.6, "nickel": 0.6, "dime": 1.4, "3-4": -0.4, "blitz": 0.6}, style="power", bonus=0.3),
    RunPlay("pin_pull_right", "Pin and pull weak", "outside", "right", {"4-3": 0.6, "nickel": 0.6, "dime": 1.4, "3-4": -0.4, "blitz": 0.6}, style="power", bonus=0.3))})

RUN_PLAYS.update({p.id: p for p in (
    RunPlay("wham_left", "Wham strong", "inside", "left", {"4-3": 0.6, "3-4": 1.0, "nickel": 0.8, "dime": 1.4, "blitz": 0.2}, style="power", bonus=0.3),
    RunPlay("wham_right", "Wham weak", "inside", "right", {"4-3": 0.6, "3-4": 1.0, "nickel": 0.8, "dime": 1.4, "blitz": 0.2}, style="power", bonus=0.3),
    RunPlay("gt_counter_left", "GT counter strong", "inside", "left", {"4-3": 0.8, "3-4": 0.6, "nickel": 0.7, "dime": 1.0, "blitz": 0.9}, style="counter", bonus=0.4),
    RunPlay("gt_counter_right", "GT counter weak", "inside", "right", {"4-3": 0.8, "3-4": 0.6, "nickel": 0.7, "dime": 1.0, "blitz": 0.9}, style="counter", bonus=0.4),
    RunPlay("power_1b_left", "Power one back strong", "inside", "left", {"4-3": 0.9, "3-4": -0.3, "nickel": 0.6, "dime": 1.2, "blitz": -1.0}, style="power", bonus=0.4),
    RunPlay("power_1b_right", "Power one back weak", "inside", "right", {"4-3": 0.9, "3-4": -0.3, "nickel": 0.6, "dime": 1.2, "blitz": -1.0}, style="power", bonus=0.4),
    RunPlay("counter_lead_left", "Fullback counter strong", "inside", "left", {"4-3": 0.7, "3-4": 0.9, "nickel": 0.5, "dime": 0.8, "blitz": 1.8}, style="counter", bonus=0.5, min_rb=2),
    RunPlay("counter_lead_right", "Fullback counter weak", "inside", "right", {"4-3": 0.7, "3-4": 0.9, "nickel": 0.5, "dime": 0.8, "blitz": 1.8}, style="counter", bonus=0.5, min_rb=2))})

RUN_PLAYS.update({p.id: p for p in (
    RunPlay("inside_veer_left", "Inside veer strong", "inside", "left", {"4-3": 0.6, "3-4": -0.5, "nickel": 0.5, "dime": 1.0, "blitz": -1.5}, bonus=3.8, option=True),
    RunPlay("inside_veer_right", "Inside veer weak", "inside", "right", {"4-3": 0.6, "3-4": -0.5, "nickel": 0.5, "dime": 1.0, "blitz": -1.5}, bonus=3.8, option=True),
    RunPlay("midline_left", "Midline option strong", "inside", "left", {"4-3": 0.4, "3-4": -1.0, "nickel": 0.6, "dime": 1.2, "blitz": -1.0}, bonus=3.4, option=True),
    RunPlay("midline_right", "Midline option weak", "inside", "right", {"4-3": 0.4, "3-4": -1.0, "nickel": 0.6, "dime": 1.2, "blitz": -1.0}, bonus=3.4, option=True),
    RunPlay("load_option_left", "Load option strong", "outside", "left", {"nickel": 1.0, "dime": 1.8, "3-4": -0.8, "blitz": -1.0}, bonus=4.3, option=True),
    RunPlay("load_option_right", "Load option weak", "outside", "right", {"nickel": 1.0, "dime": 1.8, "3-4": -0.8, "blitz": -1.0}, bonus=4.3, option=True),
    RunPlay("rpo_glance_left", "RPO inside zone + glance strong", "inside", "left", {}, bonus=0.5, rpo="glance"),
    RunPlay("rpo_glance_right", "RPO inside zone + glance weak", "inside", "right", {}, bonus=0.5, rpo="glance"),
    RunPlay("rpo_pop_left", "RPO inside zone + pop pass strong", "inside", "left", {}, bonus=0.5, rpo="pop_pass"),
    RunPlay("rpo_pop_right", "RPO inside zone + pop pass weak", "inside", "right", {}, bonus=0.5, rpo="pop_pass"))})

# le joueur lu de chaque option / RPO du livre (les autres : l'ailier défensif pour une option, le linebacker pour un RPO)
BOOK_READS = {"inside_veer": "tackle", "midline": "tackle", "triple_option": "tackle", "load_option": "force", "speed_option": "force",
              "rpo_bubble": "nickel", "rpo_pop": "overhang"}
for _pid, _p in list(RUN_PLAYS.items()):
    _base = _pid.replace("_left", "").replace("_right", "")
    if _base in BOOK_READS and not _p.read:
        RUN_PLAYS[_pid] = replace(_p, read=BOOK_READS[_base])

# formation de l'attaque : ajustement des courses selon le jeu / le gap, et de la pression sur les passes
FORMATIONS: Dict[str, Dict] = {
    "under_center": {"label": "Under center", "run": {"inside": 1.5, "outside": 0.5, "draw": -1.5}, "pressure": 0.8, "play_action": 2.0},
    "shotgun": {"label": "Shotgun", "run": {"inside": -1.0, "outside": 0.3, "draw": 1.5}, "pressure": -1.0, "play_action": 0.0},
    "pistol": {"label": "Pistol", "run": {"inside": 0.8, "outside": 0.8, "draw": 0.5}, "pressure": -0.5, "play_action": 1.0},
    # Split backs : QB sous le centre, deux backs de part et d'autre (West Coast / Wide Zone) : course extérieure et fausses remises
    "split_back": {"label": "Split backs", "run": {"inside": 0.6, "outside": 1.2, "draw": -1.0}, "pressure": 0.3, "play_action": 1.8,
                   "kinds": ("run", "pass"), "min_rb": 2},
    # Heavy : fullback, tight ends serrés, trois à quatre blocs devant le QB (Power Run) : course intérieure, protection, play action courte
    "heavy": {"label": "Heavy (jumbo)", "run": {"inside": 2.4, "outside": -0.3, "draw": -2.0}, "pressure": 0.0, "play_action": 2.4,
              "kinds": ("run", "pass"), "min_blockers": 3},
    # Trips : trois receveurs du même côté, le QB en shotgun ; surcharge une zone, bonne contre les couvertures zone
    "trips": {"label": "Trips", "run": {"inside": -1.5, "outside": -0.3, "draw": 0.8}, "pressure": -0.8, "play_action": -0.5,
              "kinds": ("pass",), "min_wr": 3, "vs_man": -0.4, "vs_zone": 1.4},
    # Bunch : trois receveurs groupés qui se croisent ; les défenseurs en individuelle se gênent (picks), la zone ferme mieux les routes serrées
    "bunch": {"label": "Bunch", "run": {"inside": -1.5, "outside": -0.5, "draw": 0.5}, "pressure": -0.6, "play_action": -0.5,
              "kinds": ("pass",), "min_wr": 3, "vs_man": 2.2, "vs_zone": -0.6},
    # Off balanced (ligne déséquilibrée) : le tackle gauche passe à droite et le tight end prend sa place (TE G C G T T) ; surcharge du côté fort, la défense doit se réajuster
    "off_balanced": {"label": "Off balanced", "run": {"inside": 1.0, "outside": 1.8, "draw": -1.0}, "pressure": 0.0, "play_action": 1.5,
                     "kinds": ("run", "pass"), "min_te": 1, "vs_zone": 0.4},
    # Empty : plus de back dans le champ arrière (5 receveurs), le QB seul en shotgun ; la défense doit déclarer sa couverture, mais personne pour aider à la protection (plus de pression)
    "empty": {"label": "Empty", "run": {"inside": -3.0, "outside": -2.0, "draw": -0.5}, "pressure": 0.4, "play_action": -2.0,
              "kinds": ("pass",), "min_wr": 3, "max_rb": 1, "vs_man": 0.8, "vs_zone": 0.6},
    # Doubles (2x2) : personnel 10, deux receveurs de chaque côté (un extérieur et un slot), le QB en shotgun ; la défense ne peut pas se cacher d'un côté
    "doubles": {"label": "Doubles (2x2)", "run": {"inside": -1.2, "outside": 0.2, "draw": 1.0}, "pressure": -0.9, "play_action": -0.5,
                "kinds": ("run", "pass"), "min_wr": 4, "vs_man": 0.6, "vs_zone": 0.4},
    # Ace : deux tight ends en ligne, un seul back sous le centre (12) ; équilibré, bonne menace de course et de play action
    "ace": {"label": "Ace (2 TE)", "run": {"inside": 1.2, "outside": 0.6, "draw": -1.2}, "pressure": 0.3, "play_action": 1.9,
            "kinds": ("run", "pass"), "min_te": 2, "max_rb": 1},
    # Offset I : fullback décalé derrière le tackle ; le tailback choisit son côté (Power Run, lead blocks, iso)
    "offset_i": {"label": "Offset I", "run": {"inside": 1.8, "outside": 0.4, "draw": -1.8}, "pressure": 0.3, "play_action": 2.1,
                 "kinds": ("run", "pass"), "min_rb": 2},
    # Wing : un tight end en aile, derrière et à l'extérieur du tackle, fullback décalé (Wing-T / Wide Zone) : courses extérieures et jeux de fausse remise
    "wing": {"label": "Wing", "run": {"inside": 0.8, "outside": 1.6, "draw": -1.0}, "pressure": 0.2, "play_action": 2.0,
             "kinds": ("run", "pass"), "min_te": 1, "min_rb": 2},
    # Trey : tight end et deux receveurs du même côté, le dernier receveur isolé de l'autre côté (11, 12) ; mix course / passe avec une menace de chaque côté
    "trey": {"label": "Trey (TE + 2 WR)", "run": {"inside": 0.0, "outside": 0.4, "draw": 0.3}, "pressure": -0.5, "play_action": 0.8,
             "kinds": ("run", "pass"), "min_te": 1, "min_wr": 2, "vs_zone": 1.0, "vs_man": 0.3},
}
FORMATIONS.update({
    # I-formation : fullback puis tailback alignés derrière le QB sous le centre (deux backs obligatoires) ; la formation reine de la course intérieure
    "i_form": {"label": "I-formation", "run": {"inside": 1.9, "outside": 0.2, "draw": -1.8}, "pressure": 0.4, "play_action": 2.2,
               "kinds": ("run", "pass"), "min_rb": 2},
    # Weak I : le fullback est décalé du côté faible (l'inverse du Strong I) : le tailback choisit son côté, la défense lit mal la force
    "weak_i": {"label": "Weak I", "run": {"inside": 1.4, "outside": 0.9, "draw": -1.6}, "pressure": 0.3, "play_action": 2.0,
               "kinds": ("run", "pass"), "min_rb": 2},
    # Twins : deux receveurs du même côté (extérieur et slot), un receveur seul de l'autre, TE en ligne : 2x1 équilibré
    "twins": {"label": "Twins", "run": {"inside": 0.6, "outside": 0.6, "draw": -0.3}, "pressure": -0.2, "play_action": 1.2,
              "kinds": ("run", "pass"), "min_wr": 2, "min_te": 1, "vs_zone": 0.4},
    # Six OL (jumbo) : un sixième lineman inéligible, à droite du tackle ; un bloqueur de plus, un receveur de moins (12j, 21j, 22j). Jamais une surprise : la défense sait ce qui vient.
    "six_ol": {"label": "Six OL (jumbo)", "run": {"inside": 2.6, "outside": 0.2, "draw": -2.0}, "pressure": -0.2, "play_action": 2.2,
               "kinds": ("run", "pass"), "min_te": 1, "ol6": True},
    # Tackle over : un tackle déclaré éligible compte comme tight end (12t, 22t) : bloqueur en ligne, mais il peut recevoir (Nate Solder)
    "tackle_over": {"label": "Tackle over", "run": {"inside": 1.7, "outside": 1.0, "draw": -1.2}, "pressure": 0.2, "play_action": 2.4,
                    "kinds": ("run", "pass"), "min_te": 2, "tackle": True},
})

# Une formation est un ALIGNEMENT (I-formation, Strong I, Twins, Trips...) ; le snap (sous le centre, shotgun, pistol) est la profondeur du QB.
# Clé du moteur -> (identifiant de la formation, nom, snap). Le singleback se joue des trois façons : trois clés, une seule formation.
SNAPS: Dict[str, str] = {"under_center": "Under center", "shotgun": "Shotgun", "pistol": "Pistol"}
FORMATION_SET_OF: Dict[str, Tuple[str, str, str]] = {
    "under_center": ("singleback", "Singleback", "under_center"), "shotgun": ("singleback", "Singleback", "shotgun"), "pistol": ("singleback", "Singleback", "pistol"),
    "i_form": ("i_form", "I-formation", "under_center"), "offset_i": ("strong_i", "Strong I", "under_center"), "weak_i": ("weak_i", "Weak I", "under_center"),
    "split_back": ("pro_set", "Pro set (split backs)", "under_center"), "ace": ("ace", "Ace (2 TE)", "under_center"), "heavy": ("heavy", "Heavy (jumbo)", "under_center"),
    "wing": ("wing", "Wing", "under_center"), "off_balanced": ("unbalanced", "Unbalanced", "under_center"), "twins": ("twins", "Twins", "under_center"),
    "trey": ("trey", "Trey (TE + 2 WR)", "pistol"), "doubles": ("doubles", "Doubles (2x2)", "shotgun"), "trips": ("trips", "Trips", "shotgun"),
    "bunch": ("bunch", "Bunch", "shotgun"), "empty": ("empty", "Empty", "shotgun"),
    "six_ol": ("six_ol", "Six OL (jumbo)", "under_center"), "tackle_over": ("tackle_over", "Tackle over", "under_center"),
}
for _k, (_sid, _sl, _snap) in FORMATION_SET_OF.items():
    FORMATIONS[_k]["set"], FORMATIONS[_k]["set_label"], FORMATIONS[_k]["snap"] = _sid, _sl, _snap
    FORMATIONS[_k]["label"] = _sl if _sid != "singleback" else f"{_sl} · {SNAPS[_snap].lower()}"
BASE_FORMATIONS = ("under_center", "shotgun", "pistol")


def canonical_formation(formation: Optional[str], personnel: str) -> Optional[str]:
    """Un singleback sous le centre avec deux backs dans le champ arrière est un I-formation."""
    if formation == "under_center" and OFF_PERSONNEL[personnel].rb >= 2:
        return "i_form"
    return formation


@lru_cache(maxsize=None)
def formation_allowed(formation: Optional[str], personnel: str, kind: str) -> bool:
    """La formation est-elle jouable avec ce personnel offensif et ce type de jeu (course / passe) ?"""
    f = FORMATIONS.get(formation or "")
    if f is None:
        return False
    pers = OFF_PERSONNEL[personnel]
    if bool(f.get("ol6")) != (pers.ol > 5) or bool(f.get("tackle")) != pers.tackle:        # le sixième lineman ne se joue que dans ses deux formations, et elles que avec lui
        return False
    return (kind in f.get("kinds", ("run", "pass")) and f.get("min_rb", 0) <= pers.rb <= f.get("max_rb", 9) and pers.wr >= f.get("min_wr", 0)
            and pers.te >= f.get("min_te", 0) and pers.rb + pers.te >= f.get("min_blockers", 0) and _legal(formation, personnel))


_LEGAL: Dict[Tuple[str, str], bool] = {}


def _legal(formation: str, personnel: str) -> bool:
    """L'alignement respecte les règles (7 sur la ligne, extrémités éligibles, 4 au plus en retrait) : vérifié sur la géométrie réelle, mis en cache."""
    key = (formation, personnel)
    if key not in _LEGAL:
        from types import SimpleNamespace
        from FootballEngine import geometry as G
        n = OFF_PERSONNEL[personnel]
        mk = lambda k: [SimpleNamespace() for _ in range(k)]  # noqa: E731
        unit = SimpleNamespace(ol=mk(n.ol), qb=SimpleNamespace(), rbs=mk(n.rb), tes=mk(n.te), wrs=mk(n.wr))
        _LEGAL[key] = not G.alignment_problems(G.offense_alignment(unit, formation, 30.0, G.MID), 30.0)
    return _LEGAL[key]


def run_family(play_id: str) -> str:
    """La course sans son côté : power_left et power_right sont le même jeu pour la défense qui l'étudie."""
    for side in ("_left", "_right", "_center"):
        if play_id.endswith(side):
            return play_id[:-len(side)]
    return play_id


def run_bonus(play: "RunPlay", n_rb: int) -> float:
    """Points d'exécution propres au jeu ; un jeu qui demande un fullback (iso) est mal exécuté sans lui."""
    return play.bonus if n_rb >= play.min_rb else play.bonus - 1.5


def formation_cover_points(formation: Optional[str], coverage) -> float:
    """Points pour l'attaque selon la formation face à la famille de couverture (man / zone) : trips contre zone, bunch contre individuelle."""
    f = FORMATIONS.get(formation or "")
    return 0.0 if f is None else f.get("vs_" + coverage.family, 0.0)

# ----------------------------------------------------------------------------- passes
DEPTHS = ("short", "intermediate", "deep")


@dataclass(frozen=True)
class PassConcept:
    id: str
    name: str
    depth: str
    reads: Tuple[Tuple[str, int], ...]                       # progression : (poste, rang parmi les joueurs sur le terrain)
    fit: Dict[str, float] = field(default_factory=dict)      # couverture -> points pour l'attaque (positif = favorable)
    yac: float = 0.0                                         # yards après la réception en plus (écrans)
    air_scale: float = 1.0                                   # part des yards en l'air (écran : très court)
    air_mult: float = 1.0                                    # recalage sur le 2D : profondeur moyenne des passes (sans être un écran)
    time_mult: float = 1.0                                   # recalage sur le 2D : temps de pression (sortie de poche = moins de pression)
    scramble_mult: float = 1.0                               # recalage sur le 2D : le QB sorti de la poche court moins
    comp_adj: float = 0.0                                    # recalage sur le 2D : probabilité de complétion
    play_action: bool = False                                # fausse remise : profite de la menace de la course
    fit_blitz: float = 0.0                                   # points pour l'attaque quand la défense blitze
    trick: bool = False                                      # jeu « truqué » : privilégié par les coachs qui aiment les trick plays
    read_labels: Tuple[str, ...] = ()                        # concept du joueur (custom_concept) : progression par joueur, dans son ordre
    rollout: bool = False                                    # concept du joueur : le QB sort de la poche
    ctx_adj: float = 0.0                                     # concept du joueur : recalage 2D (les jeux du livre l'ont dans CONCEPT_ADJ)
    protection: str = ""                                     # concept du joueur : protection (protections.SCHEMES) ; vide : protection par défaut du moteur


_R = lambda *r: tuple(r)  # noqa: E731
PASS_CONCEPTS: Dict[str, PassConcept] = {c.id: c for c in (
    # génériques (choisis quand on ne précise que la profondeur)
    PassConcept("short", "Short pass", "short", _R(("WR", 1), ("TE", 0), ("RB", 0), ("WR", 0))),
    PassConcept("intermediate", "Intermediate pass", "intermediate", _R(("WR", 0), ("TE", 0), ("WR", 1), ("RB", 0))),
    PassConcept("deep", "Deep pass", "deep", _R(("WR", 0), ("WR", 1), ("WR", 2), ("TE", 0), ("RB", 0))),
    # concepts nommés
    PassConcept("slant", "Slant", "short", _R(("WR", 0), ("WR", 1), ("TE", 0), ("RB", 0)),
                {"cover_1": 4, "man": 6, "cover_2": -3, "cover_3": 1, "cover_4": 2}, yac=1.0, air_mult=1.15, comp_adj=-0.13),
    PassConcept("mesh", "Mesh", "short", _R(("TE", 0), ("WR", 1), ("WR", 2), ("RB", 0)),
                {"cover_1": 5, "man": 7, "cover_2": -2, "cover_3": -4, "cover_4": -3}, comp_adj=-0.20, yac=0.9),
    PassConcept("curl", "Curl", "intermediate", _R(("WR", 0), ("WR", 1), ("TE", 0), ("RB", 0)),
                {"cover_1": -1, "man": -3, "cover_2": 1, "cover_3": 5, "cover_4": 0}, air_mult=1.0, yac=0.5, time_mult=0.7, scramble_mult=0.45),
    PassConcept("dig", "Dig", "intermediate", _R(("WR", 1), ("TE", 0), ("WR", 0), ("RB", 0)),
                {"cover_1": 2, "man": 1, "cover_2": 5, "cover_3": 1, "cover_4": -3}),
    PassConcept("post", "Post", "deep", _R(("WR", 0), ("WR", 1), ("TE", 0), ("RB", 0)),
                {"cover_1": 3, "man": 4, "cover_2": 6, "cover_3": -4, "cover_4": -5}),
    PassConcept("verticals", "Verticals", "deep", _R(("WR", 0), ("WR", 1), ("WR", 2), ("TE", 0), ("RB", 0)),
                {"cover_1": 1, "man": 2, "cover_2": 5, "cover_3": -3, "cover_4": -7}),
    PassConcept("screen", "Screen", "short", _R(("RB", 0), ("WR", 2), ("WR", 1), ("TE", 0)),
                {"cover_1": 1, "man": 2, "cover_2": 2, "cover_3": 3, "cover_4": 3}, yac=3.5, air_scale=0.3, fit_blitz=6.0),
    PassConcept("hitch", "Hitch", "short", _R(("WR", 0), ("WR", 1), ("TE", 0), ("RB", 0)),
                {"cover_1": 0, "man": -2, "cover_2": -1, "cover_3": 4, "cover_4": -1}),
    PassConcept("out", "Out", "intermediate", _R(("WR", 1), ("WR", 0), ("TE", 0), ("RB", 0)),
                {"cover_1": 2, "man": 3, "cover_2": -3, "cover_3": 2, "cover_4": 1}),
    PassConcept("flood", "Flood", "intermediate", _R(("WR", 0), ("TE", 0), ("RB", 0), ("WR", 1)),
                {"cover_1": -2, "man": -2, "cover_2": 3, "cover_3": 4, "cover_4": 0}),
    PassConcept("corner", "Corner", "deep", _R(("WR", 0), ("WR", 1), ("TE", 0)),
                {"cover_1": 2, "man": 3, "cover_2": 6, "cover_3": 1, "cover_4": -5}),
    PassConcept("pa_post", "Play action post", "deep", _R(("WR", 0), ("WR", 1), ("TE", 0), ("RB", 0)),
                {"cover_1": 3, "man": 4, "cover_2": 4, "cover_3": -1, "cover_4": -3}, play_action=True, air_mult=0.72, comp_adj=-0.11),
    PassConcept("pa_boot", "Play action boot", "intermediate", _R(("TE", 0), ("WR", 1), ("WR", 0), ("RB", 0)),
                {"cover_1": 0, "man": -1, "cover_2": 2, "cover_3": 3, "cover_4": 1}, play_action=True, comp_adj=-0.15, air_mult=0.7, scramble_mult=0.25),
    # --- jeu rapide (West Coast / Air Raid) : timing, ballon sorti vite
    PassConcept("stick", "Stick", "short", _R(("TE", 0), ("WR", 1), ("WR", 0), ("RB", 0)),
                {"cover_1": 1, "man": -1, "cover_2": 2, "cover_3": 4, "cover_4": 2}),
    PassConcept("smash", "Smash", "short", _R(("WR", 1), ("WR", 0), ("TE", 0), ("RB", 0)),
                {"cover_1": 1, "man": -2, "cover_2": 6, "cover_3": 1, "cover_4": 1}),
    # --- Erhardt-Perkins : couches de routes sur le même terrain, lecture par niveaux
    PassConcept("drive", "Drive (shallow + dig)", "intermediate", _R(("WR", 1), ("TE", 0), ("WR", 0), ("RB", 0)),
                {"cover_1": 4, "man": 5, "cover_2": 3, "cover_3": 3, "cover_4": 1}),
    # --- Air Coryell : routes profondes et jeux de faux-semblants
    PassConcept("y_cross", "Y-cross", "deep", _R(("WR", 0), ("TE", 0), ("WR", 1), ("RB", 0)),
                {"cover_1": 4, "man": 4, "cover_2": 2, "cover_3": 4, "cover_4": -2}),
    PassConcept("comeback", "Comeback", "intermediate", _R(("WR", 0), ("WR", 1), ("TE", 0), ("RB", 0)),
                {"cover_1": 3, "man": 3, "cover_2": -1, "cover_3": 3, "cover_4": 1}),
    PassConcept("double_move", "Double move", "deep", _R(("WR", 0), ("WR", 1), ("WR", 2), ("TE", 0)),
                {"cover_1": 5, "man": 5, "cover_2": 0, "cover_3": 3, "cover_4": -1}),
    # --- Power Run / Wide Zone : la course qui marche ouvre la passe ; le TE s'échappe derrière les linebackers qui mordent
    PassConcept("pa_leak", "Play action leak (TE)", "short", _R(("TE", 0), ("RB", 0), ("WR", 0), ("WR", 1)),
                {"cover_1": 2, "man": 1, "cover_2": 3, "cover_3": 4, "cover_4": 2}, play_action=True),
    # --- trick play : faux jeu + passe à un receveur remis au QB (la défense qui mord à la course est battue sur toute la ligne)
    PassConcept("flea_flicker", "Flea flicker", "deep", _R(("WR", 0), ("WR", 1), ("TE", 0), ("RB", 0)),
                {"cover_1": 3, "man": 4, "cover_2": 4, "cover_3": 2, "cover_4": -1}, play_action=True, trick=True),
    # --- jeu court : cinq routes à plat qui étirent la zone, écrans de receveur, dump au back
    PassConcept("spacing", "Spacing", "short", _R(("TE", 0), ("WR", 1), ("WR", 0), ("RB", 0)),
                {"cover_1": 1, "man": -1, "cover_2": 3, "cover_3": 4, "cover_4": 2}),
    PassConcept("shallow", "Shallow cross", "short", _R(("WR", 1), ("TE", 0), ("WR", 2), ("RB", 0)),
                {"cover_1": 5, "man": 6, "cover_2": 0, "cover_3": 2, "cover_4": 0}),
    PassConcept("bubble_screen", "Bubble screen (receiver)", "short", _R(("WR", 1), ("WR", 2), ("WR", 0), ("RB", 0)),
                {"cover_1": 1, "man": 2, "cover_2": 0, "cover_3": 1, "cover_4": 2}, yac=3.2, air_scale=0.25, fit_blitz=3.0),
    PassConcept("swing", "Swing (back)", "short", _R(("RB", 0), ("TE", 0), ("WR", 1), ("WR", 0)),
                {"cover_1": 2, "man": 1, "cover_2": 3, "cover_3": 3, "cover_4": 2}, yac=1.5, fit_blitz=3.0),
    PassConcept("choice", "Choice route (slot)", "short", _R(("WR", 1), ("WR", 0), ("TE", 0), ("RB", 0)),
                {"cover_1": 3, "man": 5, "cover_2": 2, "cover_3": 1, "cover_4": 1}),
    # --- jeu intermédiaire : couches, seam + dig, route du back en angle
    PassConcept("levels", "Levels", "intermediate", _R(("WR", 1), ("TE", 0), ("WR", 0), ("RB", 0)),
                {"cover_1": 3, "man": 2, "cover_2": 4, "cover_3": 2, "cover_4": 1}),
    PassConcept("dagger", "Dagger", "intermediate", _R(("WR", 0), ("WR", 1), ("TE", 0), ("RB", 0)),
                {"cover_1": 2, "man": 2, "cover_2": 5, "cover_3": 3, "cover_4": -3}),
    PassConcept("angle", "Angle (Texas)", "intermediate", _R(("RB", 0), ("WR", 0), ("TE", 0), ("WR", 1)),
                {"cover_1": 3, "man": 1, "cover_2": 0, "cover_3": 2, "cover_4": 0}, fit_blitz=1.0),
    # --- jeu profond : mills, wheel du back, fade en bout de terrain, out profond
    PassConcept("mills", "Mills (post + dig)", "deep", _R(("WR", 0), ("WR", 1), ("TE", 0), ("RB", 0)),
                {"cover_1": 3, "man": 3, "cover_2": 5, "cover_3": 2, "cover_4": -2}),
    PassConcept("wheel", "Wheel (back)", "deep", _R(("WR", 0), ("RB", 0), ("WR", 1), ("TE", 0)),
                {"cover_1": 5, "man": 3, "cover_2": 4, "cover_3": -1, "cover_4": 0}),
    PassConcept("fade", "Fade", "deep", _R(("WR", 0), ("WR", 1), ("TE", 0), ("RB", 0)),
                {"cover_1": 3, "man": 4, "cover_2": 2, "cover_3": 1, "cover_4": -1}),
    PassConcept("deep_out", "Deep out", "deep", _R(("WR", 1), ("WR", 0), ("TE", 0), ("RB", 0)),
                {"cover_1": 3, "man": 3, "cover_2": -3, "cover_3": 3, "cover_4": 2}),
    # --- play action : le TE ou un receveur croise derrière les linebackers qui mordent à la course
    PassConcept("pa_cross", "Play action cross", "deep", _R(("WR", 1), ("TE", 0), ("WR", 0), ("RB", 0)),
                {"cover_1": 4, "man": 4, "cover_2": 4, "cover_3": -1, "cover_4": -2}, play_action=True),
    PassConcept("pa_dig", "Play action dig", "intermediate", _R(("WR", 0), ("TE", 0), ("WR", 1), ("RB", 0)),
                {"cover_1": 2, "man": 2, "cover_2": 5, "cover_3": 2, "cover_4": -1}, play_action=True),
    # --- spread / Air Raid : switch, mesh + wheel / dig, snag, double smash, stick nod, fade stop, écrans (tunnel, back, centre), shot en play action
    PassConcept("switch", "Switch (crossing verticals)", "deep", _R(("WR", 1), ("WR", 0), ("TE", 0), ("RB", 0)),
                {"cover_1": 3, "man": 4, "cover_2": 3, "cover_3": -1, "cover_4": 3}),
    PassConcept("mesh_wheel", "Mesh + wheel", "intermediate", _R(("TE", 0), ("WR", 1), ("RB", 0), ("WR", 0)),
                {"cover_1": 5, "man": 6, "cover_2": 2, "cover_3": -2, "cover_4": -1}),
    PassConcept("mesh_dig", "Mesh + dig (smoke)", "intermediate", _R(("WR", 0), ("TE", 0), ("WR", 1), ("RB", 0)),
                {"cover_1": 4, "man": 5, "cover_2": 3, "cover_3": -1, "cover_4": -2}),
    PassConcept("snag", "Snag (spot)", "short", _R(("WR", 1), ("WR", 0), ("RB", 0), ("TE", 0)),
                {"cover_1": 1, "man": 0, "cover_2": 2, "cover_3": 4, "cover_4": 0}),
    PassConcept("double_smash", "Double smash", "short", _R(("WR", 1), ("WR", 0), ("TE", 0), ("RB", 0)),
                {"cover_1": 1, "man": 0, "cover_2": 6, "cover_3": 1, "cover_4": 2}),
    PassConcept("stick_nod", "Stick nod (stick and go)", "deep", _R(("WR", 1), ("WR", 0), ("TE", 0), ("RB", 0)),
                {"cover_1": 4, "man": 5, "cover_2": 1, "cover_3": 2, "cover_4": 2}),
    PassConcept("fade_stop", "Fade stop", "intermediate", _R(("WR", 0), ("WR", 1), ("TE", 0), ("RB", 0)),
                {"cover_1": 2, "man": 2, "cover_2": -1, "cover_3": 3, "cover_4": 0}),
    PassConcept("tunnel_screen", "Tunnel screen", "short", _R(("WR", 1), ("WR", 2), ("RB", 0), ("TE", 0)),
                {"cover_1": 2, "man": 3, "cover_2": 2, "cover_3": 3, "cover_4": 3}, yac=3.8, air_scale=0.3, fit_blitz=5.0),
    PassConcept("slip_screen", "Slip screen (back)", "short", _R(("RB", 0), ("WR", 1), ("TE", 0), ("WR", 0)),
                {"cover_1": 1, "man": 2, "cover_2": 1, "cover_3": 2, "cover_4": 2}, yac=3.2, air_scale=0.3, fit_blitz=6.0),
    PassConcept("middle_screen", "Back screen to center", "short", _R(("RB", 0), ("TE", 0), ("WR", 1), ("WR", 0)),
                {"cover_1": 1, "man": 1, "cover_2": 2, "cover_3": 3, "cover_4": 3}, yac=4.2, air_scale=0.3, fit_blitz=7.0),
    PassConcept("pa_shot", "Play action shot", "deep", _R(("WR", 0), ("WR", 1), ("TE", 0), ("RB", 0)),
                {"cover_1": 4, "man": 4, "cover_2": 3, "cover_3": -3, "cover_4": -3}, play_action=True),
    # West Coast (décembre 2026)
    PassConcept("texas", "Texas (back angle route)", "short", _R(("RB", 0), ("TE", 0), ("WR", 1), ("WR", 0)),
                {"cover_1": 4, "man": 5, "cover_2": 1, "cover_3": 3, "cover_4": -1}),
    PassConcept("y_option", "Y-option (TE option route)", "intermediate", _R(("TE", 0), ("WR", 1), ("WR", 0), ("RB", 0)),
                {"cover_1": 2, "man": 1, "cover_2": 4, "cover_3": 3, "cover_4": 2}),
    PassConcept("hi_lo", "Hi-Lo (flat and curl)", "short", _R(("WR", 1), ("RB", 0), ("TE", 0), ("WR", 0)),
                {"cover_1": 1, "man": -1, "cover_2": 5, "cover_3": 4, "cover_4": 3}),
    PassConcept("sprint_out", "Sprint out", "short", _R(("WR", 1), ("TE", 0), ("WR", 0), ("RB", 0)),
                {"cover_1": 1, "man": -1, "cover_2": 3, "cover_3": 4, "cover_4": 2}, fit_blitz=2.5, time_mult=0.85, scramble_mult=0.7, comp_adj=-0.12, yac=0.0),
    PassConcept("waggle", "Waggle (bootleg with TE drag)", "intermediate", _R(("TE", 0), ("WR", 1), ("RB", 0), ("WR", 0)),
                {"cover_1": 0, "man": -1, "cover_2": 3, "cover_3": 4, "cover_4": 2}, play_action=True, fit_blitz=3.0, time_mult=0.95, scramble_mult=0.05, air_mult=1.2),
    PassConcept("sail", "Sail (go, out, flat)", "intermediate", _R(("WR", 1), ("WR", 0), ("RB", 0), ("TE", 0)),
                {"cover_1": 2, "man": 1, "cover_2": -1, "cover_3": 4, "cover_4": 2}),
    PassConcept("bang8", "Bang 8 (post and dig)", "deep", _R(("WR", 0), ("WR", 1), ("TE", 0), ("RB", 0)),
                {"cover_1": 3, "man": 3, "cover_2": 5, "cover_3": 0, "cover_4": -3}),
    PassConcept("pa_texas", "Play action Texas", "short", _R(("RB", 0), ("TE", 0), ("WR", 1), ("WR", 0)),
                {"cover_1": 3, "man": 3, "cover_2": 2, "cover_3": 3, "cover_4": 2}, play_action=True),
    # Wide Zone / Shanahan (décembre 2026)
    PassConcept("yankee", "Yankee (deep cross and post)", "deep", _R(("WR", 0), ("WR", 1), ("TE", 0), ("RB", 0)),
                {"cover_1": 3, "man": 3, "cover_2": 4, "cover_3": 2, "cover_4": -2}, play_action=True),
    PassConcept("deep_cross", "Deep cross", "deep", _R(("WR", 1), ("WR", 0), ("TE", 0), ("RB", 0)),
                {"cover_1": 3, "man": 2, "cover_2": 3, "cover_3": 1, "cover_4": 1}),
    PassConcept("pa_wheel", "Play action TE wheel", "deep", _R(("TE", 0), ("WR", 1), ("WR", 0), ("RB", 0)),
                {"cover_1": 2, "man": 1, "cover_2": 3, "cover_3": 4, "cover_4": 2}, play_action=True, fit_blitz=2.5),
    PassConcept("all_curls", "All curls", "short", _R(("WR", 1), ("TE", 0), ("WR", 0), ("RB", 0)),
                {"cover_1": -1, "man": -2, "cover_2": 4, "cover_3": 4, "cover_4": 3}),
    PassConcept("pa_drive", "Play action naked drive", "intermediate", _R(("WR", 1), ("TE", 0), ("WR", 0), ("RB", 0)),
                {"cover_1": 2, "man": 4, "cover_2": 2, "cover_3": 3, "cover_4": 2}, play_action=True, fit_blitz=3.0),
    # Power Run (décembre 2026) : la passe sort des fausses remises de course puissante
    PassConcept("pa_power_cross", "Play action power cross", "intermediate", _R(("TE", 0), ("WR", 1), ("WR", 0), ("RB", 0)),
                {"cover_1": 3, "man": 3, "cover_2": 2, "cover_3": 3, "cover_4": 1}, play_action=True),
    PassConcept("pa_te_corner", "Play action TE corner", "deep", _R(("TE", 0), ("WR", 0), ("WR", 1), ("RB", 0)),
                {"cover_1": 3, "man": 1, "cover_2": 5, "cover_3": 1, "cover_4": -2}, play_action=True),
    PassConcept("pa_sprint", "Play action sprint out", "short", _R(("WR", 1), ("TE", 0), ("RB", 0), ("WR", 0)),
                {"cover_1": 1, "man": 0, "cover_2": 3, "cover_3": 4, "cover_4": 2}, play_action=True, fit_blitz=2.5),
    # Erhardt-Perkins (December 2026): the game plan is built from named concepts
    PassConcept("rub_pick", "Rub / pick", "short", _R(("WR", 1), ("WR", 0), ("TE", 0), ("RB", 0)),
                {"cover_1": 2, "man": 5, "cover_2": 0, "cover_3": 1, "cover_4": 0}, fit_blitz=2.0),
    PassConcept("rb_delay", "Back delay", "short", _R(("RB", 0), ("TE", 0), ("WR", 1), ("WR", 0)),
                {"cover_1": 0, "man": -1, "cover_2": 2, "cover_3": 4, "cover_4": 2}, fit_blitz=3.5),
    PassConcept("te_whip", "TE whip", "short", _R(("TE", 0), ("WR", 1), ("WR", 0), ("RB", 0)),
                {"cover_1": 3, "man": 4, "cover_2": 1, "cover_3": 1, "cover_4": 1}, fit_blitz=1.5),
    # Option / RPO and Air Coryell (December 2026)
    PassConcept("glance", "Glance (slant RPO)", "short", _R(("WR", 0), ("WR", 1), ("TE", 0), ("RB", 0)),
                {"cover_1": 1, "man": 2, "cover_2": 2, "cover_3": 3, "cover_4": 2}, fit_blitz=2.0),
    PassConcept("pop_pass", "TE pop pass", "short", _R(("TE", 0), ("WR", 1), ("WR", 0), ("RB", 0)),
                {"cover_1": 1, "man": 0, "cover_2": 2, "cover_3": 3, "cover_4": 3}, fit_blitz=1.5),
    PassConcept("dino", "Dino (post-curl)", "deep", _R(("WR", 0), ("TE", 0), ("WR", 1), ("RB", 0)),
                {"cover_1": 3, "man": 2, "cover_2": 4, "cover_3": 2, "cover_4": 1}),
    PassConcept("twin_post", "Double post", "deep", _R(("WR", 0), ("WR", 1), ("TE", 0), ("RB", 0)),
                {"cover_1": 2, "man": 1, "cover_2": 3, "cover_3": 4, "cover_4": 0}),
    PassConcept("sluggo", "Sluggo (slant and go)", "deep", _R(("WR", 1), ("WR", 0), ("TE", 0), ("RB", 0)),
                {"cover_1": 3, "man": 4, "cover_2": -1, "cover_3": 1, "cover_4": 0}, fit_blitz=-1.0),
    # Run n Shoot (janvier 2027) : peu de concepts, tous les receveurs lisent la couverture pendant la route (Ellison, Davis, June Jones)
    PassConcept("rns_go", "Go (Run n Shoot)", "intermediate", _R(("WR", 2), ("WR", 1), ("WR", 0), ("WR", 3), ("RB", 0)), {}),
    PassConcept("rns_streak", "Streak (four reads)", "deep", _R(("WR", 2), ("WR", 3), ("WR", 0), ("WR", 1), ("RB", 0)), {}),
    PassConcept("rns_switch", "Switch read", "deep", _R(("WR", 0), ("WR", 2), ("WR", 3), ("WR", 1), ("RB", 0)), {}),
    PassConcept("rns_choice", "Choice (isolated receiver)", "intermediate", _R(("WR", 0), ("WR", 2), ("WR", 3), ("WR", 1), ("RB", 0)), {}),
    PassConcept("rns_slide", "Slide", "short", _R(("WR", 2), ("WR", 3), ("RB", 0), ("WR", 1), ("WR", 0)), {}),
)}


FIT_PER_YARD = 3.0          # points de fit par yard mesuré : un yard au-dessus de l'habitude fait une étiquette (PASS_BEAT)


def _load_matchups(path=os.path.join(os.path.dirname(os.path.abspath(__file__)), "pass_matchups.json")) -> dict:
    """
    Ce que chaque passe du livre bat, MESURÉ sur le terrain (moteur 2D, play_lab.measure_book) : il remplace les points écrits à la main ci-dessus. Le 2D ne le
    lit pas (l'espace décide) ; il sert aux étiquettes, au choix des jeux par l'IA et au moteur abstrait, qui n'a pas de terrain.
    """
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    for pid, gaps in data["plays"].items():
        if pid in PASS_CONCEPTS:
            pts = {k: round(v * FIT_PER_YARD, 1) for k, v in gaps.items()}
            PASS_CONCEPTS[pid] = replace(PASS_CONCEPTS[pid], fit_blitz=pts.pop("blitz", 0.0), fit=pts)
    return data


PASS_MATCHUPS = _load_matchups()


def register_pass_concept(concept: PassConcept):
    PASS_CONCEPTS[concept.id] = concept


# ----------------------------------------------------------------------------- défense
@dataclass(frozen=True)
class Coverage:
    id: str
    name: str
    family: str                      # man / zone
    depth_strength: Dict[str, float]  # points en faveur de la défense, par profondeur de passe
    run_support: float               # part des safeties qui aident contre la course
    pressure: float = 0.0            # bonus de pression (couvertures agressives)


CUSTOM_COVERAGES: Dict[str, Coverage] = {}              # couvertures créées par le joueur (custom_coverage.coverage_id les inscrit)
CUSTOM_COVERAGE_DEFS: Dict[str, dict] = {}              # id -> définition


class _Coverages(dict):
    """Le livre, plus les couvertures du joueur à la lecture (elles n'apparaissent pas en itérant : les IA ne les appellent pas)."""

    def __missing__(self, key):
        if not str(key).startswith("custom:"):
            raise KeyError(key)
        # couverture supprimée ou non rechargée (vieux matchs enregistrés) : une zone neutre du même nom
        return CUSTOM_COVERAGES.get(key) or Coverage(key, key.split(":")[1], "zone", {"short": 0, "intermediate": 0, "deep": 0}, 0.8)


COVERAGES: Dict[str, Coverage] = _Coverages({c.id: c for c in (
    Coverage("cover_1", "Cover 1", "man", {"short": 0, "intermediate": 0, "deep": 4}, 0.9),
    Coverage("cover_2", "Cover 2", "zone", {"short": 3, "intermediate": -3, "deep": -1}, 0.7),
    Coverage("cover_3", "Cover 3", "zone", {"short": -3, "intermediate": 1, "deep": 4}, 0.85),
    Coverage("cover_4", "Cover 4", "zone", {"short": -1, "intermediate": 3, "deep": 8}, 0.55),
    Coverage("man", "Man (Cover 0)", "man", {"short": 1, "intermediate": 0, "deep": -7}, 1.0, pressure=1.0),
    Coverage("cover_6", "Cover 6", "zone", {"short": 0, "intermediate": 2, "deep": 5}, 0.75),
    Coverage("two_man", "2-Man", "man", {"short": 4, "intermediate": -1, "deep": 5}, 0.7),
)})
PRESS_DEPTH = {"short": 3.0, "intermediate": 1.0, "deep": -4.0}      # press coverage (man) : gêne les routes courtes, expose derrière


@dataclass(frozen=True)
class Blitz:
    id: str
    name: str
    extra_rushers: int
    coverage_penalty: float          # points perdus en couverture (moins de défenseurs en retrait)
    pool: Tuple[str, ...] = ("lb", "s", "cb")      # positions that blitz (the best rushers of those positions go)


BLITZES: Dict[str, Blitz] = {b.id: b for b in (
    Blitz("none", "No blitz", 0, 0.0), Blitz("lb", "Linebacker blitz", 1, 3.0), Blitz("db", "Defensive back blitz", 1, 5.0, ("s", "cb")),
    Blitz("zone", "Fire zone (zone blitz)", 1, 1.5), Blitz("all_out", "Everyone", 3, 8.0, ("lb", "s")),
    # precise blitzes (December 2026): who goes, and what the coverage behind loses
    Blitz("dog", "Dog (linebacker, man behind)", 1, 2.0, ("lb",)), Blitz("double_a", "Double A-gap", 2, 6.0, ("lb",)),
    Blitz("corner", "Corner blitz", 1, 5.5, ("cb",)), Blitz("safety", "Safety blitz", 1, 4.5, ("s",)),
    Blitz("cross", "Cross blitz (linebacker exchange)", 2, 4.5, ("lb",)),
    # personne de plus au snap : en individuelle, celui dont le back ou le tight end reste bloquer part sur le QB (moteur 2D : _green_dogs)
    Blitz("green_dog", "Green dog (rush if your man blocks)", 0, 0.0, ()),
)}
ALL_OUT_RUSH = 7                 # « Everyone » : au moins sept rushers, quel que soit le nombre de linemen défensifs


def extra_rushers(blitz: "Blitz", n_dl: int) -> int:
    """Nombre de joueurs qui s'ajoutent à la ligne défensive."""
    return max(1, ALL_OUT_RUSH - n_dl) if blitz.id == "all_out" else blitz.extra_rushers


def blitzers(blitz: "Blitz", dfn, key=None) -> list:
    """Ceux qui s'ajoutent à la ligne : les meilleurs rushers des postes de la blitz, complétés par les autres s'ils n'y sont pas assez (nickel, dime)."""
    n = extra_rushers(blitz, len(dfn.dl)) if blitz.extra_rushers else 0
    if not n:
        return []
    key = key or (lambda p: -p.mix(pass_rush_technique=.5, pass_rush_strength=.5))
    groups = {"lb": dfn.lb, "s": dfn.s, "cb": dfn.cb}
    pool = sorted([p for g in blitz.pool for p in groups[g]], key=key)
    if len(pool) < n:
        pool += sorted([p for g in groups.values() for p in g if p not in pool], key=key)
    return pool[:n]


CUSTOM_BLITZES: Dict[str, Blitz] = {}                   # pressions créées par le joueur (custom_pressure.pressure_id les inscrit)
CUSTOM_PRESSURES: Dict[str, dict] = {}                  # id -> définition


def blitz_of(blitz: str) -> Blitz:
    return CUSTOM_BLITZES.get(blitz) or BLITZES[blitz]


# ----------------------------------------------------------------------------- tags (anti-défense)
DEFENSE_TAG1_BONUS, DEFENSE_TAG1_MALUS = 12.0, 12.0
DEFENSE_TAG2_BONUS, DEFENSE_TAG2_MALUS = 12.0, 14.0       # le 2e tag est plus risqué et plus rémunérateur
DEFENSE_TAGS1 = ("run", "pass")
DEFENSE_TAGS2 = {"run": ("inside", "outside"), "pass": DEPTHS}


# Étiquettes d'un jeu de passe : ce que son dessin bat (« cover 3 beater »). Elles servent à ranger et à choisir un jeu, elles ne changent rien sur le terrain :
# un zone beater bat la zone par ses routes. Seule « blitz_beater » est aussi un choix de protection : RB et TE restent bloquer.
OFFENSE_TAGS = ("man_beater", "zone_beater", "cover_1_beater", "cover_2_beater", "cover_3_beater", "cover_4_beater", "cover_6_beater", "two_man_beater", "blitz_beater")
# blitz_beater : protection renforcée (RB / TE restent bloquer) -> moins de pression, surtout face au blitz, mais seulement 2 lectures
# ----------------------------------------------------------------------------- fronts défensifs (alignement de la ligne et des linebackers)
@dataclass(frozen=True)
class DefFront:
    id: str
    name: str
    personnel: Tuple[str, ...]       # packages défensifs qui peuvent s'aligner ainsi
    run: float = 0.0                 # points en faveur de la défense contre la course
    rush: float = 0.0                # points en faveur de la défense sur le passer rush (pression sur le QB)
    note: str = ""


DEF_FRONTS: Dict[str, DefFront] = {f.id: f for f in (
    DefFront("base", "Base front", ("4-3", "3-4", "nickel", "dime", "3-3-5"), 0.0, 0.0, "standard personnel alignment"),
    DefFront("over", "Over", ("4-3", "nickel"), 0.8, 0.0, "the line slides to the strong side (TE): more solid against runs to that side"),
    DefFront("under", "Under", ("4-3", "nickel"), 0.8, 0.3, "the line slides to the weak side, the SAM attaches to the TE: plugs up the interior gaps"),
    DefFront("wide_9", "Wide 9", ("4-3", "nickel", "dime"), -1.5, 1.6, "very wide ends: elite pass rush but the interior run gives way"),
    DefFront("bear", "Bear", ("4-3",), 2.5, -1.0, "three defenders head-to-head on the interior OL: wall against the run, little pass rush"),
    DefFront("stack_46", "46", ("4-3",), 1.4, 0.9, "safety in the box, eight men near the line: very aggressive, fragile behind the coverage"),
    DefFront("tite", "Tite", ("3-4",), 1.5, -0.5, "tight line, two ends in 3-tech: solid against the run"),
    DefFront("okie", "Okie", ("3-4",), 0.4, 0.5, "classic three-man line, linebackers that move before the snap"),
    DefFront("odd_stack", "Odd stack", ("3-4",), 0.9, 0.2, "linebackers hidden behind the line: conceals the blitz and the coverage"),
    DefFront("double_edge", "Double edge", ("nickel", "dime", "4-3"), -0.4, 0.9, "two edge rushers, two interior linemen: pass rush"),
    DefFront("goal_line", "Goal line", ("4-3", "3-4"), 3.5, -1.5, "the whole line on the ball: the short-yardage wall, no coverage behind"),
    DefFront("stack_33", "3-3 stack", ("3-3-5",), 0.3, 0.4, "each linebacker stacked right behind a lineman: hides who rushes and who drops, five defensive backs behind"),
    DefFront("mug", "Mug", ("4-3", "nickel", "3-4", "3-3-5"), 0.5, 0.6, "two linebackers in the A-gaps: hides the blitz or the coverage until the snap"),
    DefFront("amoeba", "Amoeba", ("nickel", "dime", "3-4"), -0.3, 0.7, "standing players with no fixed stance who move around: scrambles protection calls"),
    DefFront("eagle", "Eagle (5-2)", ("3-4", "nickel"), 1.0, 0.4, "five men on the line with two linebackers: run first, pressure on the outside"),
    DefFront("quarter_fill", "Quarters fill", ("nickel", "dime"), -0.6, 0.0, "strong side linebacker replaced by a defensive back: light in run, more coverage"),
)}


CUSTOM_FRONTS: Dict[str, DefFront] = {}                 # fronts créés par le joueur (custom_front.front_id les inscrit)
CUSTOM_FRONT_SPOTS: Dict[str, list] = {}                # id -> [(groupe, dx, dy)]


def front_of(front: Optional[str]) -> DefFront:
    return CUSTOM_FRONTS.get(front) or DEF_FRONTS[front or "base"]


def front_allowed(front: str, personnel: str) -> bool:
    f = CUSTOM_FRONTS.get(front) or DEF_FRONTS.get(front)
    return f is not None and personnel in f.personnel


BLITZ_PROTECT_BONUS, BLITZ_PROTECT_VS_BLITZ = 2.0, 5.0
BLITZ_PROTECT_OPENNESS_COST = 6.5


PASS_READ_BOOST = 1.6
TRICK_RUN_GUESS_MALUS = 14.0     # défense qui devine « course » face à une play action : les linebackers mordent à fond
TRICK_PASS_GUESS_MALUS = 14.0    # défense qui devine « passe » face à un écran : la ligne défensive est piégée


def defense_tag_points(tags: Tuple[Optional[str], Optional[str]], play_type: str, detail: str, trick: Optional[str] = None) -> float:
    """
    tags = (tag1, tag2) : tag1 « run » / « pass », tag2 = précision (inside / outside, short / intermediate / deep).
    play_type : « run » / « pass » réellement joué ; detail : gap (inside/outside) ou profondeur de la passe.
    trick : « play_action » / « screen » si la passe jouée est un faux jeu ; malus supplémentaire quand la défense a deviné le piège à l'envers
    (course devinée contre une play action, passe devinée contre un écran) ; une passe classique ne coûte qu'un léger malus. Points pour la défense.
    """
    tag1, tag2 = tags if tags else (None, None)
    if not tag1:
        return 0.0
    if tag1 != play_type:
        extra = TRICK_RUN_GUESS_MALUS if trick == "play_action" and tag1 == "run" else 0.0
        return -DEFENSE_TAG1_MALUS * (2.0 if tag2 else 1.0) - extra     # un 2e tag sur la mauvaise famille aggrave l'erreur
    if trick == "screen" and tag1 == "pass":
        return -TRICK_PASS_GUESS_MALUS - (DEFENSE_TAG2_MALUS if tag2 else 0.0)
    points = DEFENSE_TAG1_BONUS * (PASS_READ_BOOST if play_type == "pass" else 1.0)     # une passe lue gêne moins (l'attaque a le temps de choisir) : sans ce complément, taguer la course serait toujours le bon pari
    if tag2:
        points += DEFENSE_TAG2_BONUS if tag2 == detail else -DEFENSE_TAG2_MALUS
    return points
