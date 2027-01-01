"""
Playbooks des systèmes (décembre 2026) : ce que chaque philosophie met réellement dans son livre de jeux, fidèle à ses stéréotypes.

Avant, un jeu absent d'une table valait 1,0 (ou 0,4 pour une spécialité) : tous les systèmes jouaient presque tout le catalogue. Ici chaque système liste
TOUS ses jeux, ses formations, ses personnels et, en défense, ses fronts, couvertures et blitzes. Un poids >= IN_BOOK (0,7 en attaque comme pour les fronts,
1,1 pour les couvertures et blitzes, comme le calcule `playbook_learning`) veut dire « dans le playbook » ; ce qui n'est pas listé tombe à OUT_PLAY / OUT_FORM :
le système ne l'appelle presque jamais et ses joueurs ne le travaillent pas.

Les jeux se nomment par leur base : « power » vaut power_left et power_right, « inside » vaut inside_left, inside_center et inside_right.
`apply()` est appelé en fin de schemes.py ; `summary()` rend le décompte par système (formations, jeux par type) pour le rapport.
"""
from typing import Dict, List

OUT_PLAY = 0.15
OWN = {p: "Run n Shoot" for p in ("rns_go", "rns_streak", "rns_switch", "rns_choice", "rns_slide")}          # jeux d'un seul système : ils ne valent que si tous les receveurs lisent
OUT_OWN = 0.01            # ... les autres ne les ont pas installés
OUT_FORM = 0.10
IN_BOOK = 0.7
IN_BOOK_DEF = 1.1
MIN_LISTED = 0.3          # une formation plus rare que cela n'est pas listée : elle vaut `formation_other`

TYPES = ("run", "option", "screen", "pass_short", "pass_intermediate", "pass_deep", "play_action", "trick")

# ============================================================================== ATTAQUES
# runs : courses (le jeu au sol, y compris les courses de lecture) ; passes : tous les concepts de passe, rangés par type pour la lisibilité
OFFENSE: Dict[str, dict] = {
    # --- West Coast : le jeu court minuté remplace la course (Walsh, Holmgren, Reid). Pro set et singleback sous le centre, trois pas, horizontal, YAC.
    "West Coast": {
        "personnel": {"21": 1.9, "11": 1.2, "12": 0.8, "10": 0.3, "22": 0.3, "13": 0.1, "20": 0.2},
        "formations": {"split_back": 3.0, "under_center": 2.4, "i_form": 2.0, "trey": 1.8, "twins": 1.6, "ace": 1.0, "doubles": 1.0, "shotgun": 1.0, "offset_i": 0.5,
                       "pistol": 0.25, "trips": 0.5, "bunch": 0.4, "empty": 0.4, "weak_i": 0.3, "off_balanced": 0.3, "wing": 0.15, "heavy": 0.1},
        "runs": {"inside": 1.4, "outside": 1.4, "draw": 1.2, "counter": 1.0, "dive": 1.2, "stretch": 1.0, "zone_slice": 1.6, "lead_stretch": 1.4,
                 "toss": 1.0, "qb_sneak": 1.0},
        "short": {"slant": 2.4, "hitch": 2.0, "mesh": 1.8, "stick": 2.4, "smash": 1.6, "spacing": 1.5, "shallow": 1.8, "swing": 2.0, "texas": 2.4, "hi_lo": 2.2,
                  "snag": 2.0, "double_smash": 1.5, "rb_delay": 1.2, "short": 1.4, "sprint_out": 1.6},
        "intermediate": {"curl": 1.6, "out": 1.4, "dig": 1.2, "flood": 1.5, "angle": 1.8, "y_option": 1.8,                         "intermediate": 1.0, "sail": 1.0},
        "deep": {"deep": 0.8, "post": 1.0, "bang8": 1.3, "deep_cross": 1.0},
        "screen": {"screen": 2.0, "slip_screen": 1.6, "middle_screen": 1.4, "tunnel_screen": 0.9},
        "play_action": {"waggle": 2.0, "pa_texas": 1.8, "pa_boot": 1.2, "pa_post": 1.0, "pa_drive": 1.0, "pa_sprint": 1.2,                        },
        "signature": ["slant", "hitch", "texas", "hi_lo", "screen"],
    },
    # --- Air Coryell : arbre de routes numéroté, verticales et croisés profonds, play action sur le I, bras du QB (Coryell, Gibbs, Martz, Turner).
    "Air Coryell": {
        "personnel": {"11": 1.4, "12": 1.0, "21": 1.0, "10": 0.4, "22": 0.4, "13": 0.1, "20": 0.1},
        "formations": {"offset_i": 4.0, "i_form": 2.2, "under_center": 2.4, "twins": 1.8, "trey": 1.6, "split_back": 1.4, "ace": 1.2, "off_balanced": 1.4,
                       "shotgun": 1.0, "doubles": 0.6, "trips": 0.5, "weak_i": 0.4, "empty": 0.4, "bunch": 0.3, "pistol": 0.3, "wing": 0.2, "heavy": 0.15},
        "runs": {"inside": 1.4, "draw": 1.4, "counter": 1.0, "dive": 1.0, "iso": 1.2, "toss": 1.0, "power": 0.9,                 "gt_counter": 1.0, "qb_sneak": 1.0},
        "short": {"hitch": 1.0, "slant": 1.0, "short": 0.8, "swing": 0.9, "texas": 0.8},
        "intermediate": {"dig": 1.8, "comeback": 1.6, "out": 1.2, "intermediate": 1.0, "dagger": 1.6, "sail": 1.8, "y_option": 1.0, "flood": 1.2,                         "fade_stop": 1.0},
        "deep": {"post": 2.4, "verticals": 2.4, "corner": 2.0, "deep": 1.6, "y_cross": 2.0, "double_move": 1.8, "deep_out": 1.8, "dino": 2.4, "twin_post": 2.2,
                 "sluggo": 1.8, "mills": 2.0, "wheel": 1.6, "fade": 1.4, "switch": 1.6, "stick_nod": 1.2, "deep_cross": 1.4, "bang8": 1.6},
        "screen": {"screen": 1.0},
        "play_action": {"pa_post": 2.0, "pa_shot": 2.0, "pa_cross": 1.8, "pa_dig": 1.4, "pa_te_corner": 1.2, "pa_wheel": 1.0, "yankee": 1.6,                        },
        "trick": {"flea_flicker": 1.0},
        "signature": ["post", "verticals", "dino", "twin_post", "pa_post", "y_cross"],
    },
    # --- Air Raid / Spread : peu de concepts, répétés ; shotgun, empty, trips, bunch, doubles, personnel 10 ; presque pas de course ni de play action (Leach, Mumme, Kingsbury).
    "Air Raid / Spread": {
        "personnel": {"10": 5.0, "11": 1.4, "20": 1.5, "12": 0.1, "21": 0.1, "22": 0.02, "13": 0.01},
        "formations": {"trips": 8.0, "empty": 6.5, "doubles": 6.5, "bunch": 3.8, "shotgun": 2.8, "trey": 1.6, "twins": 1.6, "pistol": 0.25, "off_balanced": 0.5,
                       "under_center": 0.15, "ace": 0.1, "split_back": 0.1, "i_form": 0.1, "weak_i": 0.1, "offset_i": 0.1, "wing": 0.1, "heavy": 0.1},
        "runs": {"inside": 1.4, "draw": 2.0, "qb_draw": 1.4, "counter": 0.9, "outside": 0.8, "jet_sweep": 0.9,                 "qb_sneak": 1.0},
        "option": {"rpo_bubble": 2.4, "rpo_slant": 2.0, "rpo_stick": 1.6, "read_option": 1.4, "power_read": 1.4, "rpo_glance": 1.4, "rpo_pop": 1.2,
                   },
        "short": {"mesh": 2.6, "smash": 2.4, "stick": 1.8, "slant": 1.6, "hitch": 1.8, "spacing": 1.8, "shallow": 2.2, "choice": 1.8, "snag": 1.6,
                  "double_smash": 1.6, "all_curls": 1.6, "hi_lo": 1.0, "glance": 1.4, "pop_pass": 1.0},
        "intermediate": {"dig": 1.4, "curl": 1.6, "levels": 1.8, "drive": 1.6, "mesh_dig": 1.9, "mesh_wheel": 1.8, "fade_stop": 1.1,                         "dagger": 1.0},
        "deep": {"verticals": 2.6, "y_cross": 1.8, "fade": 1.4, "sluggo": 1.3, "switch": 1.4, "deep": 1.0, "post": 1.0, "stick_nod": 1.2,
                 },
        "screen": {"bubble_screen": 2.4, "tunnel_screen": 2.0, "screen": 1.4, "slip_screen": 1.2},
        "play_action": {},
        "signature": ["mesh", "verticals", "hitch", "smash"],
    },
    # --- Erhardt-Perkins : un jeu = un concept, joué de tous les personnels et de toutes les formations ; le plus gros livre, plan refait chaque semaine (Belichick, McDaniels).
    "Erhardt-Perkins": {
        "personnel": {"12": 1.6, "11": 1.0, "21": 1.3, "22": 1.1, "13": 0.9, "10": 0.5, "20": 0.5, "12t": 1.2, "22t": 1.1, "12j": 1.0, "21j": 1.0, "22j": 1.0},
        "formations": {"off_balanced": 1.6, "ace": 1.5, "trey": 1.5, "twins": 1.5, "bunch": 1.3, "trips": 1.2, "offset_i": 1.1, "split_back": 1.0, "heavy": 1.0,
                       "wing": 1.0, "empty": 1.0, "doubles": 1.0, "i_form": 1.0, "weak_i": 1.0, "under_center": 1.0, "shotgun": 1.0, "pistol": 1.0, "tackle_over": 1.3, "six_ol": 1.0},
        "runs": {"power": 1.6, "iso": 1.5, "dive": 1.4, "trap": 1.5, "counter": 1.3, "inside": 1.4, "duo": 1.4, "wham": 1.4, "gt_counter": 1.3, "power_1b": 1.2,
                 "buck": 1.0, "outside": 0.9, "draw": 1.0, "zone_slice": 1.0, "counter_lead": 1.0, "qb_sneak": 1.0},
        "option": {"rpo_slant": 0.8, "rpo_stick": 0.8},
        "short": {"stick": 1.4, "slant": 1.4, "shallow": 1.6, "spacing": 1.3, "mesh": 1.0, "hitch": 1.0, "rub_pick": 2.4, "rb_delay": 2.0, "te_whip": 2.2, "swing": 1.2,
                  "choice": 1.0, "snag": 1.4, "texas": 1.0, "hi_lo": 1.2, "glance": 1.0, "pop_pass": 1.2, "short": 1.0, "double_smash": 0.8},
        "intermediate": {"dig": 1.8, "curl": 1.6, "flood": 1.6, "drive": 2.4, "levels": 2.2, "dagger": 2.0, "angle": 1.4, "comeback": 1.0, "out": 1.2, "mesh_dig": 1.5,
                         "y_option": 1.4, "sail": 1.0, "intermediate": 1.0},
        "deep": {"deep_cross": 1.2, "y_cross": 1.0, "post": 0.9, "deep": 0.8, "corner": 0.8, "verticals": 0.7, "switch": 1.0, "mills": 1.2, "double_move": 0.7},
        "screen": {"screen": 1.2, "slip_screen": 1.2, "middle_screen": 1.2, "tunnel_screen": 0.7},
        "play_action": {"pa_cross": 1.4, "pa_leak": 1.0, "pa_drive": 1.0, "pa_boot": 0.8, "pa_power_cross": 1.2, "pa_post": 0.8, "pa_dig": 0.8},
        "trick": {"flea_flicker": 0.7, "reverse": 0.7},
        "signature": ["drive", "levels", "dagger", "rub_pick", "te_whip"],
    },
    # --- Wide Zone (Shanahan) : course à l'extérieur (zone étirée), bootleg et play action qui lui ressemblent ; under center, wing, I, personnel 21 (Shanahan, McVay, LaFleur).
    "Wide Zone (Shanahan)": {
        "personnel": {"21": 2.4, "11": 1.3, "12": 1.4, "22": 0.9, "13": 0.3, "10": 0.15, "20": 0.1},
        "formations": {"wing": 6.5, "under_center": 2.4, "i_form": 2.3, "split_back": 2.3, "pistol": 1.8, "offset_i": 1.8, "trey": 1.5, "ace": 1.6, "off_balanced": 1.4,
                       "twins": 1.3, "shotgun": 0.5, "weak_i": 0.5, "trips": 0.4, "doubles": 0.3, "bunch": 0.3, "heavy": 0.3, "empty": 0.15},
        "runs": {"outside": 2.6, "stretch": 2.4, "zone_slice": 2.0, "lead_stretch": 1.8, "crack_toss": 2.2, "toss": 1.6, "counter": 1.8, "buck": 1.4, "duo": 1.4,
                 "pin_pull": 1.6, "inside": 1.4, "draw": 0.9, "jet_sweep": 1.2, "counter_lead": 1.0, "qb_sneak": 1.0},
        "option": {"rpo_stick": 0.9, "rpo_bubble": 0.7},
        "short": {"sprint_out": 1.6, "texas": 1.0, "stick": 1.0, "slant": 0.8, "hitch": 0.8, "shallow": 1.0, "all_curls": 1.0},
        "intermediate": {"flood": 1.4, "out": 1.2, "drive": 1.0, "curl": 1.0, "dig": 1.0, "sail": 1.2, "angle": 0.9},
        "deep": {"deep_out": 1.4, "bang8": 1.4, "deep_cross": 2.0, "wheel": 1.4, "y_cross": 1.0, "post": 1.0},
        "screen": {"screen": 1.2, "slip_screen": 1.0, "middle_screen": 1.0},
        "play_action": {"pa_boot": 2.6, "pa_post": 2.0, "pa_leak": 2.0, "pa_cross": 2.2, "pa_dig": 1.6, "pa_wheel": 2.2, "pa_drive": 1.8, "pa_shot": 2.0, "yankee": 2.6,
                        "waggle": 2.4, "pa_texas": 1.6, "pa_sprint": 1.6, "pa_te_corner": 1.0},
        "trick": {"reverse": 1.0},
        "signature": ["outside_left", "outside_right", "pa_boot", "yankee", "crack_toss_left", "crack_toss_right"],
    },
    # --- Power Run : gap blocking, fullback, deux tight ends, I et jumbo ; la passe sort du play action (Lombardi, Parcells, Harbaugh).
    "Power Run": {
        "personnel": {"22": 3.5, "21": 2.5, "12": 3.0, "13": 3.0, "11": 0.5, "20": 0.05, "10": 0.03, "12j": 2.0, "21j": 2.0, "22j": 2.5, "12t": 1.5, "22t": 1.5},
        "formations": {"offset_i": 9.5, "i_form": 3.0, "under_center": 3.0, "heavy": 4.7, "six_ol": 4.0, "tackle_over": 2.5, "wing": 4.7, "ace": 3.8, "off_balanced": 3.4, "weak_i": 3.0, "split_back": 1.3,
                       "pistol": 0.25, "twins": 0.3, "trey": 0.3, "shotgun": 0.25, "doubles": 0.1, "trips": 0.1, "bunch": 0.15, "empty": 0.1},
        "runs": {"power": 2.6, "iso": 2.4, "counter_lead": 2.2, "gt_counter": 2.2, "wham": 2.0, "trap": 2.0, "duo": 2.0, "dive": 1.8, "inside": 1.6, "counter": 1.8,
                 "power_1b": 1.8, "buck": 1.4, "pin_pull": 1.4, "qb_sneak": 2.0, "toss": 1.0, "lead_stretch": 1.2, "qb_power": 1.2,
                 },
        "option": {"power_read": 0.7},
        "short": {"short": 1.0, "hitch": 1.2, "stick": 0.9},
        "intermediate": {"out": 1.0, "dig": 0.8},
        "deep": {"deep": 0.8, "post": 0.8, "fade": 1.4},
        "screen": {"screen": 1.0, "middle_screen": 0.9},
        "play_action": {"pa_leak": 2.4, "pa_power_cross": 2.4, "pa_te_corner": 2.2, "pa_sprint": 1.8, "pa_boot": 1.4, "pa_post": 1.6, "pa_cross": 1.0, "pa_dig": 1.2,
                        "pa_shot": 1.8, "waggle": 1.2},
        "trick": {"flea_flicker": 0.7, "reverse": 0.7},
        "signature": ["power_left", "power_right", "counter_lead_left", "counter_lead_right", "iso_left", "iso_right"],
    },
    # --- Option / RPO : le QB lit un défenseur ; pistol, shotgun, trey, split backs ; courses de lecture, RPO, jet sweep, bootleg (Georgia Tech, Baylor, Lamar Jackson).
    "Option / RPO": {
        "personnel": {"11": 1.5, "12": 0.9, "21": 1.3, "10": 0.9, "22": 0.2, "13": 0.1, "20": 0.1},
        "formations": {"pistol": 3.5, "shotgun": 2.4, "trey": 3.0, "twins": 3.0, "doubles": 1.9, "split_back": 1.5, "off_balanced": 1.3, "offset_i": 0.6, "wing": 0.5,
                       "under_center": 0.4, "trips": 0.5, "empty": 0.3, "i_form": 0.3, "weak_i": 0.2, "bunch": 0.3, "ace": 0.3, "heavy": 0.15},
        "runs": {"read_option": 2.6, "inside_veer": 2.4, "triple_option": 2.2, "midline": 2.0, "load_option": 2.0, "speed_option": 2.2, "counter_read": 2.0,
                 "power_read": 2.0, "qb_power": 2.0, "jet_sweep": 2.0, "qb_draw": 1.6, "draw": 1.4, "dive": 1.6, "counter": 1.3,                "inside": 1.2, "qb_sneak": 1.0},
        "option": {"rpo_bubble": 2.4, "rpo_slant": 2.2, "rpo_stick": 1.8, "rpo_glance": 2.0, "rpo_pop": 1.8},
        "short": {"slant": 1.8, "hitch": 1.4, "stick": 1.2, "glance": 1.8, "pop_pass": 1.6, "swing": 1.4, "choice": 1.4,                 "shallow": 1.0, "short": 1.0, "sprint_out": 1.2},
        "intermediate": {"curl": 0.8, "out": 0.8},
        "deep": {"verticals": 1.0, "fade": 0.9, "deep": 0.8},
        "screen": {"bubble_screen": 2.2, "tunnel_screen": 1.8, "screen": 1.4, "slip_screen": 1.2, "middle_screen": 0.8},
        "play_action": {"pa_boot": 2.2, "pa_shot": 1.4, "pa_leak": 1.0, "pa_post": 1.0, "waggle": 1.0},
        "trick": {"reverse": 1.4, "flea_flicker": 0.9},
        "signature": ["inside_veer_left", "inside_veer_right", "read_option_left", "read_option_right", "rpo_glance_left", "pa_boot"],
    },
    # --- Run n Shoot : personnel 10 permanent, pas de tight end ; une poignée de concepts où chaque receveur lit la couverture et choisit sa route ; courses draw, trap et
    # zone intérieure contre la boîte légère (Ellison, Mouse Davis, June Jones ; Lions, Oilers et Falcons des années 90). Ses défauts viennent du terrain : personne pour aider la ligne.
    "Run n Shoot": {
        "personnel": {"10": 8.0, "11": 0.15, "20": 0.15, "12": 0.02, "21": 0.02, "22": 0.02, "13": 0.01},
        "formations": {"doubles": 8.0, "trips": 7.0, "empty": 1.0, "shotgun": 1.6, "bunch": 0.3},
        "runs": {"inside": 2.0, "draw": 2.6, "trap": 2.0, "qb_draw": 1.4, "outside": 0.8, "qb_sneak": 1.0},
        "option": {"rpo_bubble": 0.8},
        "short": {"rns_slide": 2.8, "choice": 1.4, "hitch": 1.2, "slant": 1.0, "short": 0.8, "smash": 0.9},
        "intermediate": {"rns_go": 3.2, "rns_choice": 2.8, "fade_stop": 1.2, "comeback": 0.9, "intermediate": 0.8},
        "deep": {"rns_streak": 2.8, "rns_switch": 2.6, "verticals": 1.0, "post": 0.9, "deep": 0.8},
        "screen": {"screen": 1.4, "slip_screen": 1.2, "bubble_screen": 1.0, "middle_screen": 0.9},
        "play_action": {},
        "signature": ["rns_go", "rns_streak", "rns_switch", "rns_choice", "rns_slide"],
    },
}

# ============================================================================== DEFENSES
# Chaque défense liste TOUTES ses couvertures et tous ses types de blitz (un absent vaudrait 1,0) ; les fronts non listés ne sont jamais appelés (« base » reste toujours possible).
COVERS = ("cover_1", "cover_2", "cover_3", "cover_4", "cover_6", "man", "two_man")
BLITZ_TYPES = ("lb", "db", "zone", "all_out", "dog", "double_a", "corner", "safety", "cross", "green_dog")


def _cov(**kw) -> Dict[str, float]:
    return {c: kw.get(c, 0.3) for c in COVERS}


def _blz(**kw) -> Dict[str, float]:
    return {b: kw.get(b, 0.3) for b in BLITZ_TYPES}


DEFENSE: Dict[str, dict] = {
    # --- 4-3 Under : quatre en ligne avec le under (DT à l'intérieur fort, SAM sur le TE), Cover 3 et Cover 1 derrière, blitz mesuré des linebackers.
    "4-3 Under": {
        "coverage": _cov(cover_3=2.2, cover_1=1.6, cover_2=1.2, cover_4=0.6, cover_6=0.3, man=0.5, two_man=0.4),
        "blitz_types": _blz(lb=1.3, dog=1.2, safety=1.2, cross=0.7, db=0.5, zone=0.6, corner=0.5, double_a=0.4, all_out=0.3, green_dog=1.2),
        "fronts": {"under": 2.4, "over": 1.5, "base": 1.2, "bear": 0.8, "goal_line": 1.0, "wide_9": 0.7},
        "personnel": {"4-3": 1.5, "nickel": 0.9, "3-4": 0.1, "dime": 0.6},
        "blitz": 0.9, "show": 0.7, "press": 0.15, "signature": ["cover_3"],
    },
    # --- 3-4 Base : trois linemen, quatre linebackers dont deux rushers de bord, fronts impairs, Cover 3 / Cover 1 et zone blitz (Parcells, Belichick, Capers).
    "3-4 Base": {
        "coverage": _cov(cover_3=1.6, cover_1=1.4, cover_6=1.2, cover_2=0.7, cover_4=0.8, man=0.8, two_man=0.7),
        "blitz_types": _blz(zone=1.8, cross=1.4, lb=1.4, dog=1.1, double_a=0.5, all_out=0.4, db=0.5, corner=0.4, safety=0.7, green_dog=0.9),
        "fronts": {"okie": 2.4, "odd_stack": 1.8, "tite": 1.4, "eagle": 0.9, "base": 1.0, "goal_line": 1.0},
        "personnel": {"3-4": 2.5, "4-3": 0.2, "nickel": 0.8, "dime": 0.4},
        "blitz": 1.3, "show": 1.1, "press": 0.2, "signature": ["cover_1", "cover_3"],
    },
    # --- Tampa 2 : quatre rapides qui rushent seuls, Cover 2 avec le MIKE en couloir profond, presque pas de blitz (Dungy, Kiffin).
    "Tampa 2": {
        "coverage": _cov(cover_2=3.2, cover_3=0.8, cover_4=0.4, cover_1=0.3, cover_6=0.4, man=0.2, two_man=0.3),
        "blitz_types": _blz(lb=0.9, zone=0.4, dog=0.3, corner=0.2, safety=0.3, cross=0.3, double_a=0.2, all_out=0.1, db=0.2, green_dog=0.2),
        "fronts": {"wide_9": 2.4, "base": 1.8, "over": 1.4, "under": 1.2, "goal_line": 0.9},
        "personnel": {"4-3": 1.6, "nickel": 0.8, "3-4": 0.05, "dime": 0.3},
        "blitz": 0.4, "show": 0.3, "press": 0.0, "signature": ["cover_2"],
    },
    # --- Cover 3 (Seattle) : un safety au centre, deux corners et le SS en tiers, cornerbacks physiques ; under et over, blitz rare (Carroll, Quinn).
    "Cover 3 (Seattle)": {
        "coverage": _cov(cover_3=3.2, cover_1=1.1, cover_4=0.9, cover_2=0.5, cover_6=0.4, man=0.3, two_man=0.3),
        "blitz_types": _blz(safety=1.2, lb=0.9, dog=0.7, zone=0.6, cross=0.4, corner=0.4, db=0.5, double_a=0.2, all_out=0.2, green_dog=0.8),
        "fronts": {"under": 2.6, "over": 1.6, "base": 1.0, "wide_9": 1.0, "goal_line": 1.0},
        "personnel": {"4-3": 1.3, "nickel": 1.1, "3-4": 0.1, "dime": 0.5},
        "blitz": 0.6, "show": 0.4, "press": 0.3, "signature": ["cover_3"],
    },
    # --- Fangio (Cover 6) : coquilles à deux safeties, quarts et cover 6 qui s'ajustent selon la formation, boîte légère, nickel et dime, pressions simulées de la zone.
    "Fangio (Cover 6)": {
        "coverage": _cov(cover_6=3.0, cover_4=2.0, cover_2=1.1, cover_3=0.9, cover_1=0.6, man=0.3, two_man=0.8),
        "blitz_types": _blz(zone=1.8, safety=1.5, db=1.4, corner=1.3, lb=0.5, cross=0.6, dog=0.3, double_a=0.2, all_out=0.1, green_dog=0.5),
        "fronts": {"double_edge": 2.2, "quarter_fill": 2.0, "amoeba": 1.8, "mug": 1.0, "eagle": 1.0, "odd_stack": 0.9, "wide_9": 1.0, "base": 0.8, "goal_line": 0.8},
        "personnel": {"nickel": 1.8, "dime": 1.5, "4-3": 0.7, "3-4": 0.4},
        "blitz": 0.8, "show": 1.3, "press": 0.05, "signature": ["cover_6", "cover_4"],
    },
    # --- Press Man : corners au contact, Cover 1 et deux-hommes derrière, blitz de corner et dog (Rex Ryan, Del Rio, Phillips) ; nickel de base.
    "Press Man": {
        "coverage": _cov(cover_1=3.0, two_man=2.0, man=1.8, cover_4=0.5, cover_3=0.4, cover_2=0.3, cover_6=0.2),
        "blitz_types": _blz(dog=2.0, corner=1.8, lb=1.2, safety=1.2, cross=0.9, double_a=0.8, all_out=0.8, db=1.0, zone=0.3, green_dog=2.0),
        "fronts": {"bear": 1.6, "stack_46": 1.2, "double_edge": 1.2, "base": 1.4, "mug": 1.4, "goal_line": 1.0, "wide_9": 1.0, "under": 0.8},
        "personnel": {"nickel": 1.4, "4-3": 1.0, "dime": 0.6, "3-4": 0.3},
        "blitz": 1.3, "show": 1.0, "press": 0.8, "signature": ["cover_1", "two_man"],
    },
    # --- 46 Pressure : huit dans la boîte, safety en avant, double A-gap, blitz dans tous les sens, man et Cover 1 derrière (Buddy Ryan, Rex Ryan).
    "46 Pressure": {
        "coverage": _cov(cover_1=2.4, man=2.2, two_man=1.2, cover_3=0.5, cover_2=0.2, cover_4=0.2, cover_6=0.2),
        "blitz_types": _blz(double_a=2.2, cross=1.8, all_out=1.8, dog=1.5, lb=1.4, safety=0.8, corner=0.8, db=0.6, zone=0.3, green_dog=1.3),
        "fronts": {"stack_46": 3.5, "bear": 2.8, "mug": 1.6, "eagle": 1.2, "goal_line": 1.0, "base": 0.7, "over": 0.7},
        "personnel": {"4-3": 1.8, "3-4": 0.6, "nickel": 0.8, "dime": 0.2},
        "blitz": 2.4, "show": 1.6, "press": 0.5, "signature": ["man", "cover_1"],
    },
    # --- Zone Blitz (LeBeau) : fronts impairs, un lineman retombe en zone et un linebacker ou un défensif arrière rush ; fire zone en Cover 3 (LeBeau, Capers).
    "Zone Blitz (LeBeau)": {
        "coverage": _cov(cover_3=2.4, cover_1=0.8, cover_2=0.8, cover_4=0.5, cover_6=0.6, man=0.2, two_man=0.2),
        "blitz_types": _blz(zone=3.2, cross=1.8, safety=1.2, db=1.2, corner=1.0, lb=0.8, dog=0.3, double_a=0.3, all_out=0.2, green_dog=0.3),
        "fronts": {"odd_stack": 2.2, "okie": 2.0, "amoeba": 1.8, "mug": 1.2, "eagle": 1.4, "double_edge": 1.0, "tite": 0.8, "goal_line": 0.8, "base": 0.7, "stack_33": 0.8},
        "personnel": {"3-4": 2.4, "nickel": 1.4, "4-3": 0.2, "dime": 0.6},
        "blitz": 1.9, "show": 1.6, "press": 0.05, "signature": ["cover_3"],
    },
    # --- Multiple (Hybrid) : tous les fronts, toutes les couvertures, on change selon l'adversaire (Belichick) : le plus large livre, sans identité fixe.
    "Multiple (Hybrid)": {
        "coverage": _cov(cover_1=1.3, cover_3=1.3, cover_2=1.2, cover_4=1.2, man=1.1, two_man=1.2, cover_6=1.2),
        "blitz_types": _blz(lb=1.2, dog=1.1, safety=1.1, zone=1.2, cross=1.1, corner=1.1, db=1.1, double_a=1.1, all_out=1.1, green_dog=1.1),
        "fronts": {"base": 1.2, "over": 1.4, "under": 1.4, "bear": 1.2, "okie": 1.3, "tite": 1.2, "odd_stack": 1.2, "double_edge": 1.3, "wide_9": 1.0, "stack_46": 1.0,
                   "quarter_fill": 1.2, "mug": 1.3, "amoeba": 1.3, "eagle": 1.2, "goal_line": 1.2, "stack_33": 1.0},
        "personnel": {"3-4": 1.4, "4-3": 1.4, "nickel": 1.2, "dime": 1.0},
        "blitz": 1.0, "show": 1.2, "press": 0.3, "signature": ["cover_1", "two_man"],
    },
}


def _expand(table: Dict[str, float], catalog) -> Dict[str, float]:
    """« power » -> power_left et power_right, « inside » -> inside_left, inside_center, inside_right ; un nom inconnu est une erreur."""
    out: Dict[str, float] = {}
    for key, w in table.items():
        names = [key] if key in catalog else [f"{key}_{s}" for s in ("left", "right") if f"{key}_{s}" in catalog]
        if key == "inside":
            names = ["inside_left", "inside_center", "inside_right"]
        if not names or not all(n in catalog for n in names):
            raise ValueError(f"System playbook: unknown play {key!r}.")
        for n in names:
            out[n] = w
    return out


def offense_tables(name: str) -> dict:
    """Tables complètes (concepts, runs, formations, personnel) d'une attaque, tous les jeux et toutes les formations listés."""
    from FootballEngine import concepts as CPT, playbook as PB
    spec = OFFENSE[name]
    runs = {}
    for part in ("runs", "option", "trick"):
        runs.update({k: v for k, v in _expand(spec.get(part, {}), set(PB.RUN_PLAYS) | set(PB.PASS_CONCEPTS)).items() if k in PB.RUN_PLAYS})
    passes = {}
    for part in ("short", "intermediate", "deep", "screen", "play_action", "trick"):
        passes.update({k: v for k, v in _expand(spec.get(part, {}), set(PB.PASS_CONCEPTS) | set(PB.RUN_PLAYS)).items() if k in PB.PASS_CONCEPTS})
    for pid in spec.get("runs", {}):                                       # un nom de passe dans « runs » (ou l'inverse) est une faute de frappe
        if pid in PB.PASS_CONCEPTS:
            raise ValueError(f"{name}: {pid} is a pass.")
    formations = {f: w for f, w in spec["formations"].items() if w >= MIN_LISTED}           # les autres tombent à `formation_other` (voir apply)
    unknown = set(spec["formations"]) - set(PB.FORMATIONS)
    if unknown:
        raise ValueError(f"{name}: unknown formations {sorted(unknown)}")
    return {"runs": {p: runs.get(p, OUT_PLAY) for p in PB.RUN_PLAYS}, "concepts": {p: passes.get(p, OUT_OWN if OWN.get(p, name) != name else OUT_PLAY) for p in PB.PASS_CONCEPTS},
            "formations": formations, "personnel": dict(spec["personnel"])}


def apply(offense: dict, defense: dict) -> None:
    """Remplace les tables des systèmes de schemes.py (les autres clés : signature, complexity, plan_adapt, tailor... restent)."""
    from FootballEngine import playbook as PB
    for name, spec in OFFENSE.items():
        offense[name].update(offense_tables(name))
        if name != "Erhardt-Perkins":                                      # l'E-P liste tout le catalogue ; les autres systèmes écartent ce qu'ils ne jouent pas
            offense[name]["formation_other"] = OUT_FORM
        offense[name]["signature"] = list(spec["signature"])
    for name, spec in DEFENSE.items():
        d = defense[name]
        for key in ("coverage", "blitz_types", "personnel"):
            d[key] = dict(spec[key])
        d["fronts"] = {f: w for f, w in spec["fronts"].items() if f in PB.DEF_FRONTS}
        d["blitz"], d["press"], d["signature"] = spec["blitz"], spec["press"], list(spec["signature"])
        d["show"] = spec["show"]


def play_type(pid: str) -> str:
    from FootballEngine import concepts as CPT
    return CPT.grand_type(pid)


def summary(offense: dict, defense: dict) -> dict:
    """Décompte par système : formations (poids >= IN_BOOK), jeux par type (poids >= IN_BOOK), et en défense fronts, couvertures, blitzes, packages."""
    from FootballEngine import playbook as PB, schemes as SCH
    off, dfn = {}, {}
    for name, s in offense.items():
        counts = {t: 0 for t in TYPES}
        for pid in list(PB.RUN_PLAYS) + list(PB.PASS_CONCEPTS):
            if SCH.play_weight(s, "runs" if pid in PB.RUN_PLAYS else "concepts", pid) >= IN_BOOK:
                counts[play_type(pid)] += 1
        off[name] = {"formations": sum(1 for w in s["formations"].values() if w >= IN_BOOK), "types": counts, "total": sum(counts.values()),
                     "personnel": sum(1 for w in s["personnel"].values() if w >= 1.0)}
    for name, s in defense.items():
        dfn[name] = {"fronts": sum(1 for w in SCH.defense_fronts(s).values() if w >= IN_BOOK),
                     "coverages": sum(1 for c in PB.COVERAGES if s["coverage"].get(c, 1.0) >= IN_BOOK_DEF or c in s["signature"]),
                     "blitzes": sum(1 for b in PB.BLITZES if b != "none" and s["blitz_types"].get(b, 1.0) >= IN_BOOK_DEF),
                     "packages": sum(1 for w in s["personnel"].values() if w >= 1.0)}
    return {"offense": off, "defense": dfn}
