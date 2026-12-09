"""
Schémas des coordinateurs : ce que leur playbook favorise (concepts, formations, personnels, couvertures) et leurs jeux « signature »
(travaillés toute la semaine : petit bonus d'exécution). Les noms sont ceux de Coaches/coach_model.py.
"""
import math

SIGNATURE_POINTS = 1.2

OFFENSE_SCHEMES = {
    "West Coast": {"concepts": {"slant": 2.2, "hitch": 2.0, "mesh": 1.8, "screen": 1.8, "out": 1.4, "deep": 0.6, "verticals": 0.5,
                                "stick": 2.4, "smash": 1.6, "drive": 0.9, "pa_leak": 0.9,
                                "spacing": 2.0, "shallow": 1.8, "swing": 2.0, "choice": 1.5, "angle": 1.8, "levels": 1.1, "bubble_screen": 1.0},
                   "runs": {"dive": 1.2, "iso_left": 1.0, "iso_right": 1.0, "stretch_left": 1.0, "stretch_right": 1.0},
                   "formations": {"under_center": 1.4, "shotgun": 0.8, "split_back": 1.6, "trips": 0.9, "trey": 1.3, "ace": 1.0, "offset_i": 0.8,
                                  "wing": 0.6, "empty": 0.6, "off_balanced": 0.6, "doubles": 0.3}, "personnel": {"11": 1.1, "21": 1.1},
                   "signature": ["slant", "hitch", "mesh", "screen", "stick"]},
    "Air Coryell": {"concepts": {"post": 2.0, "verticals": 2.2, "corner": 1.8, "pa_post": 1.8, "deep": 1.5, "short": 0.6,
                                 "y_cross": 2.0, "double_move": 1.8, "comeback": 1.4, "flea_flicker": 0.7, "stick": 0.4,
                                 "mills": 2.0, "wheel": 1.6, "fade": 1.8, "deep_out": 1.6, "dagger": 1.5, "pa_cross": 1.8, "pa_dig": 1.4, "levels": 0.8},
                    "runs": {"dive": 0.8, "iso_left": 1.0, "iso_right": 1.0, "stretch_left": 1.0, "stretch_right": 1.0, "buck_left": 0.8, "buck_right": 0.8},
                    "formations": {"under_center": 1.3, "split_back": 1.0, "trips": 0.8, "offset_i": 2.5, "ace": 1.0, "off_balanced": 1.4, "trey": 1.0},
                    "personnel": {"11": 1.2, "12": 1.1},
                    "signature": ["post", "verticals", "corner", "pa_post", "y_cross", "double_move"]},
    "Air Raid / Spread": {"concepts": {"mesh": 2.0, "verticals": 1.8, "slant": 1.6, "hitch": 1.8, "screen": 1.4, "dig": 1.4,
                                       "smash": 2.2, "stick": 1.5, "drive": 1.3, "y_cross": 1.0, "comeback": 0.8, "double_move": 0.6,
                                       "bubble_screen": 2.2, "shallow": 2.0, "spacing": 1.6, "choice": 1.6, "levels": 1.5, "swing": 1.2, "fade": 1.2,
                                       "mills": 1.0, "wheel": 0.9},
                          "runs": {"stretch_left": 0.8, "stretch_right": 0.8, "triple_option_left": 0.4, "triple_option_right": 0.4},
                          "formations": {"shotgun": 2.5, "under_center": 0.3, "trips": 4.5, "bunch": 2.6, "empty": 4.0, "doubles": 4.0, "trey": 1.4,
                                         "off_balanced": 0.8, "ace": 0.2, "wing": 0.1, "offset_i": 0.1},
                          "personnel": {"10": 2.5, "11": 1.2, "12": 0.5, "22": 0.2},
                          "signature": ["mesh", "verticals", "hitch", "smash"]},
    "Erhardt-Perkins": {"concepts": {"dig": 1.6, "curl": 1.4, "flood": 1.5, "slant": 1.2, "drive": 2.2, "stick": 1.1, "y_cross": 0.8, "comeback": 0.8,
                                     "pa_leak": 0.8,
                                     "levels": 2.0, "dagger": 1.8, "spacing": 1.3, "angle": 1.4, "shallow": 1.2, "pa_cross": 1.2, "mills": 1.0},
                        "runs": {"power_left": 1.3, "power_right": 1.3, "iso_left": 1.3, "iso_right": 1.3, "dive": 1.2, "trap_left": 1.3, "trap_right": 1.3,
                                 "buck_left": 1.0, "buck_right": 1.0},
                        "formations": {"split_back": 1.0, "bunch": 1.8, "trips": 1.3, "heavy": 0.8, "off_balanced": 2.6, "ace": 2.2, "trey": 2.2,
                                       "offset_i": 1.2, "wing": 1.0, "empty": 1.0, "doubles": 0.8}, "personnel": {"12": 1.3, "11": 1.0},
                        "signature": ["dig", "flood", "curl", "drive"]},
    "Wide Zone (Shanahan)": {"concepts": {"pa_boot": 2.4, "pa_post": 1.8, "out": 1.4, "flood": 1.3, "pa_leak": 1.8, "stick": 0.8,
                                          "pa_dig": 1.6, "pa_cross": 2.0, "deep_out": 1.4, "spacing": 0.8, "wheel": 1.4, "levels": 1.0},
                             "runs": {"outside_left": 1.8, "outside_right": 1.8, "counter_left": 1.5, "counter_right": 1.5, "toss_left": 1.8,
                                      "toss_right": 1.8, "reverse": 0.8, "stretch_left": 2.4, "stretch_right": 2.4, "buck_left": 2.0, "buck_right": 2.0,
                                      "jet_sweep_left": 1.6, "jet_sweep_right": 1.6, "dive": 1.0, "trap_left": 1.2, "trap_right": 1.2},
                             "formations": {"under_center": 1.8, "pistol": 1.5, "split_back": 1.8, "wing": 4.0, "off_balanced": 1.3, "offset_i": 1.5,
                                            "trey": 1.2, "ace": 1.4}, "personnel": {"21": 1.6, "12": 1.2},
                             "signature": ["pa_boot", "pa_post", "outside_left", "outside_right", "toss_left", "toss_right"]},
    "Power Run": {"concepts": {"pa_post": 1.6, "short": 1.0, "hitch": 1.0, "pa_leak": 2.0, "flea_flicker": 0.6,
                               "pa_dig": 1.5, "pa_cross": 1.4, "fade": 1.3, "levels": 0.7},
                  "runs": {"inside_left": 1.4, "inside_center": 1.4, "inside_right": 1.4, "counter_left": 1.8, "counter_right": 1.8, "draw": 1.3, "qb_sneak": 2.0,
                           "power_left": 2.2, "power_right": 2.2, "iso_left": 2.4, "iso_right": 2.4, "trap_left": 2.0, "trap_right": 2.0, "dive": 1.8,
                           "buck_left": 1.6, "buck_right": 1.6, "qb_power_left": 1.4, "qb_power_right": 1.4},
                  "formations": {"under_center": 2.2, "pistol": 1.2, "heavy": 3.0, "split_back": 1.2, "offset_i": 5.0, "ace": 2.6, "off_balanced": 2.4,
                                 "wing": 3.0}, "personnel": {"12": 1.8, "21": 1.7, "22": 2.2, "13": 2.0},
                  "signature": ["inside_center", "counter_left", "counter_right", "qb_sneak", "power_left", "power_right"]},
    "Option / RPO": {"concepts": {"pa_boot": 1.8, "screen": 1.4, "slant": 1.4, "hitch": 1.2, "stick": 0.8, "pa_leak": 0.8, "flea_flicker": 0.9,
                                  "bubble_screen": 2.0, "choice": 1.3, "swing": 1.3, "angle": 1.2, "shallow": 1.3},
                     "runs": {"draw": 1.6, "counter_left": 1.5, "counter_right": 1.5, "outside_left": 1.3, "outside_right": 1.3,
                              "read_option_left": 2.4, "read_option_right": 2.4, "toss_left": 1.3, "toss_right": 1.3, "reverse": 1.5,
                              "triple_option_left": 2.4, "triple_option_right": 2.4, "qb_power_left": 2.2, "qb_power_right": 2.2,
                              "jet_sweep_left": 2.2, "jet_sweep_right": 2.2, "dive": 1.6, "stretch_left": 1.4, "stretch_right": 1.4,
                              "buck_left": 0.8, "buck_right": 0.8},
                     "formations": {"shotgun": 1.8, "pistol": 2.0, "trips": 1.2, "bunch": 0.8, "trey": 2.2, "doubles": 1.6, "empty": 1.4, "off_balanced": 1.2}, "personnel": {"11": 1.2, "12": 1.1},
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
    # nouvelles courses : physiques (iso, dive, trap, buck) ou de lecture / de périmètre (triple option, QB power, jet sweep, stretch)
    "iso_left": (("run_pass", -0.6),), "iso_right": (("run_pass", -0.6),), "dive": (("run_pass", -0.5),),
    "trap_left": (("trick_plays", 0.3), ("run_pass", -0.3)), "trap_right": (("trick_plays", 0.3), ("run_pass", -0.3)),
    "buck_left": (("run_pass", -0.4),), "buck_right": (("run_pass", -0.4),),
    "stretch_left": (("run_pass", 0.2), ("tempo", 0.3)), "stretch_right": (("run_pass", 0.2), ("tempo", 0.3)),
    "triple_option_left": (("trick_plays", 0.6), ("tempo", 0.4)), "triple_option_right": (("trick_plays", 0.6), ("tempo", 0.4)),
    "qb_power_left": (("trick_plays", 0.4), ("run_pass", -0.3), ("aggressiveness", 0.3)),
    "qb_power_right": (("trick_plays", 0.4), ("run_pass", -0.3), ("aggressiveness", 0.3)),
    "jet_sweep_left": (("trick_plays", 0.5), ("tempo", 0.4)), "jet_sweep_right": (("trick_plays", 0.5), ("tempo", 0.4)),
    # nouvelles passes : jeu court rapide (tempo), coups profonds (agressivité), play action (faux-semblants)
    "spacing": (("tempo", 0.4),), "shallow": (("tempo", 0.4),), "swing": (("tempo", 0.3),), "choice": (("tempo", 0.3),),
    "bubble_screen": (("tempo", 0.5), ("trick_plays", 0.2)), "angle": (("trick_plays", 0.2),), "levels": (("tempo", 0.2),),
    "mills": (("aggressiveness", 0.5),), "wheel": (("aggressiveness", 0.5), ("trick_plays", 0.2)), "fade": (("aggressiveness", 0.7),),
    "deep_out": (("aggressiveness", 0.3),), "dagger": (("aggressiveness", 0.3),),
    "pa_cross": (("trick_plays", 0.4), ("aggressiveness", 0.4)), "pa_dig": (("trick_plays", 0.3),),
}
# jeux « truqués » : un coach qui n'aime pas ça ne les appelle presque jamais
TRICK_PLAYS = ("reverse", "flea_flicker")
PLAY_HOME = {                                                  # personnel et formation de référence d'un jeu (schéma affiché dans Mon playbook)
    "power_left": ("21", "under_center"), "power_right": ("21", "under_center"), "toss_left": ("21", "split_back"), "toss_right": ("21", "split_back"),
    "read_option_left": ("11", "pistol"), "read_option_right": ("11", "pistol"), "reverse": ("11", "split_back"),
    "stick": ("11", "trips"), "smash": ("11", "trips"), "drive": ("11", "bunch"), "y_cross": ("12", "under_center"), "comeback": ("11", "shotgun"),
    "double_move": ("11", "shotgun"), "pa_leak": ("12", "heavy"), "flea_flicker": ("21", "split_back"),
    "iso_left": ("21", "offset_i"), "iso_right": ("21", "offset_i"), "trap_left": ("21", "under_center"), "trap_right": ("21", "under_center"),
    "dive": ("21", "split_back"), "stretch_left": ("21", "wing"), "stretch_right": ("21", "wing"), "buck_left": ("21", "wing"), "buck_right": ("21", "wing"),
    "triple_option_left": ("11", "pistol"), "triple_option_right": ("11", "pistol"), "qb_power_left": ("11", "pistol"), "qb_power_right": ("11", "pistol"),
    "jet_sweep_left": ("11", "trey"), "jet_sweep_right": ("11", "trey"),
    "spacing": ("11", "trips"), "shallow": ("11", "shotgun"), "bubble_screen": ("10", "doubles"), "swing": ("11", "trey"), "choice": ("11", "trey"),
    "levels": ("12", "ace"), "dagger": ("11", "trey"), "angle": ("21", "offset_i"), "mills": ("12", "off_balanced"), "wheel": ("21", "split_back"),
    "fade": ("11", "empty"), "deep_out": ("12", "ace"), "pa_cross": ("12", "ace"), "pa_dig": ("21", "wing"),
}


# jeux de spécialité : un playbook qui ne les liste pas ne les appelle que rarement (les autres jeux valent 1,0 par défaut)
SPECIALTY = ("stick", "smash", "drive", "y_cross", "comeback", "double_move", "pa_leak", "flea_flicker", "power_left", "power_right", "toss_left",
             "toss_right", "read_option_left", "read_option_right", "reverse",
             "dive", "trap_left", "trap_right", "iso_left", "iso_right", "stretch_left", "stretch_right", "buck_left", "buck_right",
             "triple_option_left", "triple_option_right", "qb_power_left", "qb_power_right", "jet_sweep_left", "jet_sweep_right",
             "spacing", "shallow", "bubble_screen", "swing", "choice", "levels", "dagger", "angle", "mills", "wheel", "fade", "deep_out",
             "pa_cross", "pa_dig")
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
