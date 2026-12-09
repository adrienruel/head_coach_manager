"""
Schémas des coordinateurs : ce que leur playbook favorise (concepts, formations, personnels, couvertures) et leurs jeux « signature »
(travaillés toute la semaine : petit bonus d'exécution). Les noms sont ceux de Coaches/coach_model.py.
"""
import math

SIGNATURE_POINTS = 1.2

OFFENSE_SCHEMES = {
    "West Coast": {"concepts": {"slant": 2.2, "hitch": 2.0, "mesh": 1.8, "screen": 1.8, "out": 1.4, "deep": 0.6, "verticals": 0.5,
                                "stick": 2.4, "smash": 1.6, "drive": 0.9, "pa_leak": 0.9},
                   "formations": {"under_center": 1.4, "shotgun": 0.8, "split_back": 1.6, "trips": 0.9}, "personnel": {"11": 1.1, "21": 1.1},
                   "signature": ["slant", "hitch", "mesh", "screen", "stick"]},
    "Air Coryell": {"concepts": {"post": 2.0, "verticals": 2.2, "corner": 1.8, "pa_post": 1.8, "deep": 1.5, "short": 0.6,
                                 "y_cross": 2.0, "double_move": 1.8, "comeback": 1.4, "flea_flicker": 0.7, "stick": 0.4},
                    "formations": {"under_center": 1.3, "split_back": 1.0, "trips": 0.8}, "personnel": {"11": 1.2, "12": 1.1},
                    "signature": ["post", "verticals", "corner", "pa_post", "y_cross", "double_move"]},
    "Air Raid / Spread": {"concepts": {"mesh": 2.0, "verticals": 1.8, "slant": 1.6, "hitch": 1.8, "screen": 1.4, "dig": 1.4,
                                       "smash": 2.2, "stick": 1.5, "drive": 1.3, "y_cross": 1.0, "comeback": 0.8, "double_move": 0.6},
                          "formations": {"shotgun": 2.5, "under_center": 0.3, "trips": 2.4, "bunch": 1.8},
                          "personnel": {"10": 2.5, "11": 1.2, "12": 0.5, "22": 0.2},
                          "signature": ["mesh", "verticals", "hitch", "smash"]},
    "Erhardt-Perkins": {"concepts": {"dig": 1.6, "curl": 1.4, "flood": 1.5, "slant": 1.2, "drive": 2.2, "stick": 1.1, "y_cross": 0.8, "comeback": 0.8,
                                     "pa_leak": 0.8},
                        "runs": {"power_left": 1.3, "power_right": 1.3},
                        "formations": {"split_back": 1.0, "bunch": 1.8, "trips": 1.3, "heavy": 0.8}, "personnel": {"12": 1.3, "11": 1.0},
                        "signature": ["dig", "flood", "curl", "drive"]},
    "Wide Zone (Shanahan)": {"concepts": {"pa_boot": 2.4, "pa_post": 1.8, "out": 1.4, "flood": 1.3, "pa_leak": 1.8, "stick": 0.8},
                             "runs": {"outside_left": 1.8, "outside_right": 1.8, "counter_left": 1.5, "counter_right": 1.5, "toss_left": 1.8,
                                      "toss_right": 1.8, "reverse": 0.8},
                             "formations": {"under_center": 1.8, "pistol": 1.5, "split_back": 1.8}, "personnel": {"21": 1.6, "12": 1.2},
                             "signature": ["pa_boot", "pa_post", "outside_left", "outside_right", "toss_left", "toss_right"]},
    "Power Run": {"concepts": {"pa_post": 1.6, "short": 1.0, "hitch": 1.0, "pa_leak": 2.0, "flea_flicker": 0.6},
                  "runs": {"inside_left": 1.4, "inside_center": 1.4, "inside_right": 1.4, "counter_left": 1.8, "counter_right": 1.8, "draw": 1.3, "qb_sneak": 2.0,
                           "power_left": 2.2, "power_right": 2.2},
                  "formations": {"under_center": 2.2, "pistol": 1.2, "heavy": 3.0, "split_back": 1.2}, "personnel": {"12": 1.8, "21": 1.7, "22": 2.2, "13": 2.0},
                  "signature": ["inside_center", "counter_left", "counter_right", "qb_sneak", "power_left", "power_right"]},
    "Option / RPO": {"concepts": {"pa_boot": 1.8, "screen": 1.4, "slant": 1.4, "hitch": 1.2, "stick": 0.8, "pa_leak": 0.8, "flea_flicker": 0.9},
                     "runs": {"draw": 1.6, "counter_left": 1.5, "counter_right": 1.5, "outside_left": 1.3, "outside_right": 1.3,
                              "read_option_left": 2.4, "read_option_right": 2.4, "toss_left": 1.3, "toss_right": 1.3, "reverse": 1.5},
                     "formations": {"shotgun": 1.8, "pistol": 2.0, "trips": 1.2, "bunch": 0.8}, "personnel": {"11": 1.2, "12": 1.1},
                     "signature": ["draw", "pa_boot", "outside_left", "outside_right", "read_option_left", "read_option_right"]},
}

# ----------------------------------------------------------------------------- philosophie du coordinateur -> goût pour chaque jeu
# jeu -> ((philosophie, intensité), ...) : le poids du jeu est multiplié par exp(somme intensité x (valeur - 50) / 50). Une philosophie à 100 donne
# donc environ +/- 40 % de poids pour une intensité de 0,35 et un facteur 4 pour un trick play d'intensité 1,4 (à 0 : un quart). Les philosophies :
# run_pass (0 course / 100 passe), aggressiveness (paris, jeux de gros gain), trick_plays (faux jeux), tempo (jeu rapide). pass_depth ne figure pas ici :
# il choisit déjà la profondeur des passes avant le concept.
PLAY_STYLE = {
    # trick plays et faux-semblants
    "reverse": (("trick_plays", 1.4),), "flea_flicker": (("trick_plays", 1.4), ("aggressiveness", 0.5)),
    "read_option_left": (("trick_plays", 0.7), ("tempo", 0.4)), "read_option_right": (("trick_plays", 0.7), ("tempo", 0.4)),
    "pa_post": (("trick_plays", 0.4), ("aggressiveness", 0.4)), "pa_boot": (("trick_plays", 0.5),), "pa_leak": (("trick_plays", 0.4), ("run_pass", -0.4)),
    "draw": (("trick_plays", 0.4),), "screen": (("trick_plays", 0.4), ("tempo", 0.3)), "counter_left": (("trick_plays", 0.3),), "counter_right": (("trick_plays", 0.3),),
    # jeu rapide : plus le tempo est élevé, plus on sort le ballon vite
    "stick": (("tempo", 0.5),), "smash": (("tempo", 0.5),), "slant": (("tempo", 0.4),), "hitch": (("tempo", 0.4),), "mesh": (("tempo", 0.3),),
    # coups de profondeur : coachs agressifs
    "double_move": (("aggressiveness", 0.9),), "y_cross": (("aggressiveness", 0.4),), "post": (("aggressiveness", 0.4),), "verticals": (("aggressiveness", 0.4),),
    "corner": (("aggressiveness", 0.4),), "deep": (("aggressiveness", 0.4),), "comeback": (("aggressiveness", 0.2),),
    # course physique (coachs qui veulent courir) et course sur le périmètre (équipes qui étirent la défense)
    "power_left": (("run_pass", -0.8),), "power_right": (("run_pass", -0.8),), "inside_left": (("run_pass", -0.3),), "inside_center": (("run_pass", -0.3),),
    "inside_right": (("run_pass", -0.3),), "qb_sneak": (("aggressiveness", 0.3),),
    "toss_left": (("run_pass", 0.3), ("tempo", 0.3)), "toss_right": (("run_pass", 0.3), ("tempo", 0.3)),
}
# jeux « truqués » : un coach qui n'aime pas ça ne les appelle presque jamais
TRICK_PLAYS = ("reverse", "flea_flicker")
PLAY_HOME = {                                                  # personnel et formation de référence d'un jeu (schéma affiché dans Mon playbook)
    "power_left": ("21", "under_center"), "power_right": ("21", "under_center"), "toss_left": ("21", "split_back"), "toss_right": ("21", "split_back"),
    "read_option_left": ("11", "pistol"), "read_option_right": ("11", "pistol"), "reverse": ("11", "split_back"),
    "stick": ("11", "trips"), "smash": ("11", "trips"), "drive": ("11", "bunch"), "y_cross": ("12", "under_center"), "comeback": ("11", "shotgun"),
    "double_move": ("11", "shotgun"), "pa_leak": ("12", "heavy"), "flea_flicker": ("21", "split_back"),
}


# jeux de spécialité : un playbook qui ne les liste pas ne les appelle que rarement (les autres jeux valent 1,0 par défaut)
SPECIALTY = ("stick", "smash", "drive", "y_cross", "comeback", "double_move", "pa_leak", "flea_flicker", "power_left", "power_right", "toss_left",
             "toss_right", "read_option_left", "read_option_right", "reverse")
SPECIALTY_DEFAULT = 0.4


def play_weight(scheme: dict, key: str, play_id: str) -> float:
    """Poids d'un jeu dans le playbook du schéma (key : « concepts » ou « runs »)."""
    return scheme.get(key, {}).get(play_id, SPECIALTY_DEFAULT if play_id in SPECIALTY else 1.0)


def philosophy_weight(coach, play_id) -> float:
    """Multiplicateur du poids d'un jeu selon la philosophie du coordinateur (1,0 = coach neutre)."""
    z = sum(k * (getattr(coach, attr, 50.0) - 50.0) / 50.0 for attr, k in PLAY_STYLE.get(play_id, ()))
    return math.exp(z)


DEFENSE_SCHEMES = {
    "4-3 Under": {"coverage": {"cover_3": 1.5, "cover_1": 1.2}, "blitz": 0.9, "press": 0.15, "personnel": {"4-3": 1.5, "nickel": 0.9},
                  "signature": ["cover_3"]},
    "3-4 Base": {"coverage": {"cover_3": 1.3, "cover_1": 1.3, "cover_6": 1.2}, "blitz": 1.3, "press": 0.2, "personnel": {"3-4": 2.5, "4-3": 0.2},
                 "signature": ["cover_1", "cover_3"]},
    "Tampa 2": {"coverage": {"cover_2": 3.2, "cover_3": 0.8, "cover_4": 0.4, "cover_1": 0.3, "man": 0.2, "cover_6": 0.4, "two_man": 0.3}, "blitz": 0.5, "press": 0.0,
                "personnel": {"4-3": 1.4}, "signature": ["cover_2"]},
    "Cover 3 (Seattle)": {"coverage": {"cover_3": 3.0, "cover_1": 0.9, "cover_2": 0.5, "cover_4": 0.7, "man": 0.3, "cover_6": 0.4, "two_man": 0.3}, "blitz": 0.7, "press": 0.3,
                          "personnel": {"4-3": 1.3, "nickel": 1.1}, "signature": ["cover_3"]},
    "Fangio (Cover 6)": {"coverage": {"cover_6": 3.0, "cover_4": 1.6, "cover_2": 0.8, "cover_3": 0.5, "cover_1": 0.5, "man": 0.3, "two_man": 0.4}, "blitz": 0.9, "press": 0.05,
                         "personnel": {"nickel": 1.5, "dime": 1.4}, "signature": ["cover_6", "cover_4"]},
    "Press Man": {"coverage": {"cover_1": 2.8, "two_man": 1.8, "man": 1.6, "cover_3": 0.4, "cover_2": 0.2, "cover_4": 0.3, "cover_6": 0.25}, "blitz": 1.3, "press": 0.75,
                  "personnel": {"nickel": 1.2}, "signature": ["cover_1", "two_man"]},
    "46 Pressure": {"coverage": {"man": 2.0, "cover_1": 2.0, "two_man": 1.0, "cover_3": 0.5, "cover_4": 0.2, "cover_6": 0.2, "cover_2": 0.2}, "blitz": 2.4, "press": 0.45,
                    "personnel": {"4-3": 1.5, "3-4": 1.2}, "signature": ["man", "cover_1"]},
}


def offense_scheme(name):
    return OFFENSE_SCHEMES.get(name or "", {})


def defense_scheme(name):
    return DEFENSE_SCHEMES.get(name or "", {})


def off_signature(coach, play_id) -> float:
    return SIGNATURE_POINTS if play_id in offense_scheme(coach.scheme).get("signature", ()) else 0.0


def def_signature(coach, coverage_id) -> float:
    return SIGNATURE_POINTS if coverage_id in defense_scheme(coach.scheme).get("signature", ()) else 0.0
