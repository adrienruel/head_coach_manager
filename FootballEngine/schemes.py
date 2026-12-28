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
    "switch": (("aggressiveness", 0.4),), "mesh_wheel": (("tempo", 0.3),), "mesh_dig": (("tempo", 0.3),), "snag": (("tempo", 0.3),),
    "double_smash": (("tempo", 0.3),), "stick_nod": (("trick_plays", 0.4), ("aggressiveness", 0.3)), "fade_stop": (("aggressiveness", 0.3),),
    "tunnel_screen": (("tempo", 0.4),), "slip_screen": (("trick_plays", 0.2),), "middle_screen": (("trick_plays", 0.2),),
    "pa_shot": (("aggressiveness", 0.6), ("trick_plays", 0.3)),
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
    "triple_option_left": ("21", "split_back"), "triple_option_right": ("21", "split_back"), "qb_power_left": ("11", "pistol"), "qb_power_right": ("11", "pistol"),
    "jet_sweep_left": ("11", "trey"), "jet_sweep_right": ("11", "trey"),
    "spacing": ("11", "trips"), "shallow": ("11", "shotgun"), "bubble_screen": ("10", "doubles"), "swing": ("11", "trey"), "choice": ("11", "trey"),
    "levels": ("12", "ace"), "dagger": ("11", "trey"), "angle": ("21", "offset_i"), "mills": ("12", "off_balanced"), "wheel": ("21", "split_back"),
    "fade": ("11", "empty"), "deep_out": ("12", "ace"), "pa_cross": ("12", "ace"), "pa_dig": ("21", "wing"),
    "switch": ("10", "shotgun"), "mesh_wheel": ("11", "trips"), "mesh_dig": ("10", "doubles"), "snag": ("11", "trips"), "double_smash": ("10", "doubles"),
    "stick_nod": ("11", "trips"), "fade_stop": ("10", "empty"), "tunnel_screen": ("10", "doubles"), "slip_screen": ("11", "shotgun"),
    "middle_screen": ("11", "pistol"), "pa_shot": ("12", "ace"),
}


# formations possibles d'un jeu (poids) : un jeu ne se joue pas toujours du même alignement, sinon l'attaque est lisible. L'IA tire dans cette table
# (formations légales avec le personnel appelé, pondérées par le goût du playbook) ; la formation « de référence » PLAY_HOME sert au schéma.
PLAY_FORMATIONS = {
    "power_left": {"under_center": 3, "offset_i": 2.5, "heavy": 2, "ace": 1.5, "off_balanced": 1.5, "wing": 1, "pistol": 1},
    "toss_left": {"split_back": 3, "wing": 2, "offset_i": 1, "under_center": 1, "pistol": 1, "off_balanced": 1, "shotgun": 1},
    "read_option_left": {"pistol": 3, "shotgun": 3, "trey": 1.5, "doubles": 1, "off_balanced": 0.7},
    "reverse": {"split_back": 2, "trey": 2, "shotgun": 1.5, "pistol": 1.5, "wing": 1},
    "dive": {"split_back": 2, "under_center": 2, "offset_i": 1.5, "pistol": 1.5, "shotgun": 1, "ace": 1, "heavy": 1},
    "trap_left": {"under_center": 3, "heavy": 1.5, "ace": 1.5, "offset_i": 1.5, "off_balanced": 1.2, "wing": 1, "split_back": 1},
    "iso_left": {"offset_i": 3, "under_center": 2, "split_back": 1.5, "heavy": 1.5, "wing": 1, "pistol": 1},
    "stretch_left": {"wing": 2, "under_center": 2, "pistol": 2, "split_back": 1.5, "off_balanced": 1, "trey": 1, "shotgun": 1, "ace": 1},
    "buck_left": {"wing": 3, "offset_i": 1.5, "under_center": 1.5, "off_balanced": 1.5, "split_back": 1.5, "ace": 1},
    "triple_option_left": {"split_back": 3, "under_center": 2, "offset_i": 2, "pistol": 1.2, "shotgun": 0.6},
    "qb_power_left": {"pistol": 2.5, "shotgun": 2, "trey": 1.5, "off_balanced": 1.5, "under_center": 1, "heavy": 1},
    "jet_sweep_left": {"trey": 3, "shotgun": 2, "pistol": 2, "doubles": 1.5, "split_back": 1},
    "stick": {"trips": 3, "trey": 2, "shotgun": 2, "doubles": 1.5, "bunch": 1, "under_center": 1, "pistol": 1},
    "smash": {"trips": 2.5, "shotgun": 2, "doubles": 2, "trey": 2, "pistol": 1, "bunch": 1},
    "drive": {"bunch": 2.5, "shotgun": 2, "trey": 2, "under_center": 1.5, "doubles": 1.5, "ace": 1, "trips": 1},
    "y_cross": {"under_center": 2, "ace": 2, "shotgun": 2, "off_balanced": 1.5, "trey": 1.5, "split_back": 1, "doubles": 1, "pistol": 1},
    "comeback": {"shotgun": 3, "doubles": 2, "trips": 1.5, "pistol": 1.5, "trey": 1, "empty": 1, "under_center": 1},
    "double_move": {"shotgun": 3, "doubles": 2, "trips": 1.5, "empty": 1.5, "pistol": 1, "trey": 1},
    "pa_leak": {"heavy": 2, "ace": 2.5, "under_center": 2, "wing": 1.5, "split_back": 1.5, "offset_i": 1.5, "off_balanced": 1},
    "flea_flicker": {"split_back": 2.5, "offset_i": 1.5, "under_center": 2, "ace": 1, "wing": 1, "heavy": 1},
    "spacing": {"trips": 2, "doubles": 2, "shotgun": 2, "trey": 1.5, "bunch": 1.5, "empty": 1.5, "pistol": 1},
    "shallow": {"shotgun": 3, "doubles": 2, "trey": 1.5, "trips": 1, "empty": 1, "under_center": 1, "pistol": 1},
    "bubble_screen": {"doubles": 3, "trips": 2, "shotgun": 2, "trey": 1.5, "bunch": 1, "empty": 1},
    "swing": {"trey": 2, "shotgun": 2, "doubles": 1.5, "pistol": 1.5, "split_back": 1.5, "under_center": 1, "empty": 1},
    "choice": {"trey": 2.5, "doubles": 2, "shotgun": 2, "trips": 1.5, "empty": 1, "bunch": 1},
    "levels": {"ace": 2, "shotgun": 2, "trey": 2, "under_center": 1.5, "off_balanced": 1.5, "doubles": 1.5, "bunch": 1},
    "dagger": {"trey": 2, "shotgun": 2, "ace": 1.5, "doubles": 1.5, "under_center": 1.5, "trips": 1},
    "angle": {"offset_i": 2, "split_back": 2, "shotgun": 2, "trey": 1.5, "pistol": 1.5, "under_center": 1},
    "mills": {"off_balanced": 2, "ace": 1.5, "under_center": 2, "shotgun": 2, "trey": 1.5, "split_back": 1, "doubles": 1},
    "wheel": {"split_back": 2.5, "shotgun": 2, "offset_i": 1.5, "trey": 1.5, "pistol": 1.5, "under_center": 1},
    "fade": {"empty": 2.5, "trips": 2, "doubles": 2, "shotgun": 2, "bunch": 1.5, "trey": 1, "ace": 1},
    "deep_out": {"ace": 2, "under_center": 2, "shotgun": 2, "doubles": 1.5, "trey": 1.5, "off_balanced": 1},
    "pa_cross": {"ace": 2.5, "under_center": 2.5, "wing": 1.5, "offset_i": 1.5, "split_back": 1.5, "heavy": 1, "off_balanced": 1},
    "pa_dig": {"wing": 2.5, "under_center": 2.5, "ace": 1.5, "offset_i": 1.5, "split_back": 1.5, "heavy": 1, "pistol": 1},
}
for _base, _side in (("power", "right"), ("toss", "right"), ("read_option", "right"), ("trap", "right"), ("iso", "right"), ("stretch", "right"),
                     ("buck", "right"), ("triple_option", "right"), ("qb_power", "right"), ("jet_sweep", "right")):
    PLAY_FORMATIONS[f"{_base}_{_side}"] = PLAY_FORMATIONS[f"{_base}_left"]


PLAY_FORMATIONS.update({
    "switch": {"shotgun": 3, "trips": 2.5, "doubles": 2, "trey": 1.5, "empty": 1.5, "pistol": 1, "bunch": 1},
    "mesh_wheel": {"trips": 2.5, "doubles": 2, "shotgun": 2, "trey": 1.5, "bunch": 1.5, "empty": 1, "pistol": 1},
    "mesh_dig": {"shotgun": 2.5, "trips": 2, "doubles": 2, "empty": 1.5, "trey": 1.5, "bunch": 1},
    "snag": {"trips": 3, "bunch": 2, "shotgun": 2, "trey": 1.5, "doubles": 1.5, "empty": 1, "under_center": 1},
    "double_smash": {"doubles": 3, "shotgun": 2.5, "empty": 2, "trips": 1, "trey": 1.5, "pistol": 1},
    "stick_nod": {"trips": 2.5, "shotgun": 2.5, "doubles": 2, "trey": 1.5, "bunch": 1.5, "empty": 1, "under_center": 1},
    "fade_stop": {"empty": 2.5, "doubles": 2, "trips": 2, "shotgun": 2, "bunch": 1.5, "trey": 1},
    "tunnel_screen": {"doubles": 3, "trips": 2, "shotgun": 2, "empty": 1, "bunch": 1.5, "trey": 1.5},
    "slip_screen": {"shotgun": 3, "pistol": 2, "doubles": 1.5, "trey": 1.5, "under_center": 1.5, "split_back": 1},
    "middle_screen": {"shotgun": 3, "pistol": 2, "under_center": 2, "split_back": 1.5, "doubles": 1, "trey": 1},
    "pa_shot": {"under_center": 3, "ace": 2, "pistol": 2, "split_back": 1.5, "wing": 1.5, "trey": 1, "shotgun": 1},
})
# nouveaux concepts spread / Air Raid : poids dans chaque playbook (la table de chaque schéma ci-dessus ne les liste pas)
_NEW_CONCEPT_WEIGHTS = {
    "Air Raid / Spread": {"mesh_wheel": 1.8, "mesh_dig": 1.9, "switch": 1.4, "snag": 1.6, "double_smash": 1.6, "stick_nod": 1.2, "fade_stop": 1.1,
                          "tunnel_screen": 1.8, "slip_screen": 1.0, "middle_screen": 0.7, "pa_shot": 0.9},
    "West Coast": {"snag": 2.0, "double_smash": 1.5, "slip_screen": 1.6, "middle_screen": 1.4, "tunnel_screen": 0.9, "mesh_dig": 1.2, "stick_nod": 0.9, "fade_stop": 0.9},
    "Air Coryell": {"switch": 1.8, "pa_shot": 2.0, "stick_nod": 1.6, "fade_stop": 1.4, "mesh_dig": 0.8},
    "Erhardt-Perkins": {"snag": 1.3, "mesh_dig": 1.5, "switch": 1.0, "double_smash": 1.0, "middle_screen": 0.9},
    "Wide Zone (Shanahan)": {"pa_shot": 2.0, "slip_screen": 1.0, "snag": 0.8},
    "Power Run": {"pa_shot": 1.6, "middle_screen": 0.9},
    "Option / RPO": {"tunnel_screen": 1.6, "slip_screen": 1.0, "snag": 1.2, "pa_shot": 1.0},
}
for _name, _extra in _NEW_CONCEPT_WEIGHTS.items():
    OFFENSE_SCHEMES[_name]["concepts"].update(_extra)
_NEW_RUN_WEIGHTS = {'Air Raid / Spread': {'rpo_bubble_left': 2.4, 'rpo_bubble_right': 2.4, 'rpo_slant_left': 2.0, 'rpo_slant_right': 2.0, 'rpo_stick_left': 1.6, 'rpo_stick_right': 1.6, 'read_option_left': 1.8, 'read_option_right': 1.8, 'power_read_left': 1.5, 'power_read_right': 1.5, 'counter_read_left': 1.2, 'counter_read_right': 1.2, 'qb_draw': 1.4, 'jet_sweep_left': 1.4, 'jet_sweep_right': 1.4, 'speed_option_left': 0.8, 'speed_option_right': 0.8},
    'Option / RPO': {'rpo_bubble_left': 2.2, 'rpo_bubble_right': 2.2, 'rpo_slant_left': 1.8, 'rpo_slant_right': 1.8, 'rpo_stick_left': 1.4, 'rpo_stick_right': 1.4, 'speed_option_left': 2.2, 'speed_option_right': 2.2, 'counter_read_left': 2.0, 'counter_read_right': 2.0, 'power_read_left': 1.8, 'power_read_right': 1.8, 'qb_draw': 1.2},
    'Erhardt-Perkins': {'rpo_slant_left': 0.8, 'rpo_slant_right': 0.8, 'rpo_stick_left': 0.8, 'rpo_stick_right': 0.8, 'power_read_left': 0.7, 'power_read_right': 0.7},
    'West Coast': {'rpo_slant_left': 0.9, 'rpo_slant_right': 0.9, 'rpo_stick_left': 0.8, 'rpo_stick_right': 0.8},
    'Power Run': {'power_read_left': 1.2, 'power_read_right': 1.2, 'counter_read_left': 1.2, 'counter_read_right': 1.2, 'qb_draw': 0.8},
    'Wide Zone (Shanahan)': {'rpo_stick_left': 0.9, 'rpo_stick_right': 0.9, 'rpo_bubble_left': 0.8, 'rpo_bubble_right': 0.8}}
for _name, _extra in _NEW_RUN_WEIGHTS.items():
    OFFENSE_SCHEMES[_name].setdefault("runs", {}).update(_extra)
PLAY_FORMATIONS.update({
    "speed_option_left": {"pistol": 3, "shotgun": 2.5, "trey": 1.5, "doubles": 1, "split_back": 0.8, "off_balanced": 0.7},
    "counter_read_left": {"shotgun": 3, "pistol": 2.5, "trey": 1.5, "off_balanced": 1, "doubles": 1, "under_center": 0.7},
    "power_read_left": {"shotgun": 3, "pistol": 2.5, "trey": 1.5, "doubles": 1.2, "off_balanced": 1},
    "qb_draw": {"shotgun": 3, "pistol": 2, "doubles": 2, "trey": 1.2, "off_balanced": 0.8, "under_center": 0.6},
    "rpo_bubble_left": {"doubles": 3, "shotgun": 2.5, "pistol": 2, "trey": 1.2, "off_balanced": 0.8},
    "rpo_slant_left": {"shotgun": 3, "doubles": 2.5, "pistol": 2.5, "trey": 1.5, "off_balanced": 0.8},
    "rpo_stick_left": {"shotgun": 3, "pistol": 2.5, "doubles": 2, "trey": 1.5, "off_balanced": 0.8, "under_center": 0.6},
})
for _base in ("speed_option", "counter_read", "power_read", "rpo_bubble", "rpo_slant", "rpo_stick"):
    PLAY_FORMATIONS[f"{_base}_right"] = PLAY_FORMATIONS[f"{_base}_left"]
PLAY_HOME.update({"speed_option_left": ("11", "pistol"), "speed_option_right": ("11", "pistol"), "counter_read_left": ("11", "shotgun"),
                  "counter_read_right": ("11", "shotgun"), "power_read_left": ("11", "shotgun"), "power_read_right": ("11", "shotgun"),
                  "qb_draw": ("11", "shotgun"), "rpo_bubble_left": ("10", "doubles"), "rpo_bubble_right": ("10", "doubles"),
                  "rpo_slant_left": ("11", "shotgun"), "rpo_slant_right": ("11", "shotgun"), "rpo_stick_left": ("11", "pistol"), "rpo_stick_right": ("11", "pistol")})
PLAY_STYLE.update({"speed_option_left": (("trick_plays", 0.5), ("tempo", 0.3)), "speed_option_right": (("trick_plays", 0.5), ("tempo", 0.3)),
                   "counter_read_left": (("trick_plays", 0.4), ("run_pass", -0.2)), "counter_read_right": (("trick_plays", 0.4), ("run_pass", -0.2)),
                   "power_read_left": (("trick_plays", 0.3), ("run_pass", -0.2)), "power_read_right": (("trick_plays", 0.3), ("run_pass", -0.2)),
                   "qb_draw": (("trick_plays", 0.3), ("aggressiveness", 0.3)),
                   **{f"rpo_{k}_{s}": (("tempo", 0.5), ("trick_plays", 0.2)) for k in ("bubble", "slant", "stick") for s in ("left", "right")}})


# West Coast (décembre 2026) : formations, style, poids par système
PLAY_FORMATIONS.update({
    "texas": {"split_back": 3, "under_center": 2.5, "offset_i": 2, "shotgun": 2, "pistol": 1.5, "ace": 1.5, "trey": 1},
    "y_option": {"shotgun": 2.5, "trey": 2.5, "ace": 2, "under_center": 2, "trips": 1.5, "doubles": 1.5, "split_back": 1},
    "hi_lo": {"shotgun": 2.5, "doubles": 2, "trey": 2, "trips": 2, "under_center": 1.5, "split_back": 1.5, "pistol": 1.5},
    "sprint_out": {"under_center": 3, "split_back": 2.5, "ace": 2, "pistol": 2, "wing": 1.5, "trey": 1, "shotgun": 1},
    "waggle": {"under_center": 3, "ace": 2.5, "split_back": 2, "wing": 2, "offset_i": 1.5, "pistol": 1, "heavy": 1},
    "sail": {"shotgun": 2.5, "trey": 2, "doubles": 2, "under_center": 2, "trips": 1.5, "split_back": 1.5, "ace": 1},
    "bang8": {"under_center": 2.5, "shotgun": 2.5, "split_back": 2, "trey": 1.5, "ace": 1.5, "pistol": 1.5, "trips": 1},
    "pa_texas": {"under_center": 3, "split_back": 2.5, "offset_i": 2, "ace": 2, "pistol": 1.5, "wing": 1.5, "shotgun": 1},
    "zone_slice_left": {"under_center": 3, "pistol": 2.5, "split_back": 2, "ace": 2, "wing": 1.5, "shotgun": 1.5, "trey": 1, "offset_i": 1},
    "lead_stretch_left": {"offset_i": 3, "split_back": 2.5, "wing": 2.5, "under_center": 2, "pistol": 1.5, "ace": 1.5, "trey": 1},
})
for _base in ("zone_slice", "lead_stretch"):
    PLAY_FORMATIONS[f"{_base}_right"] = PLAY_FORMATIONS[f"{_base}_left"]
PLAY_HOME.update({"texas": ("21", "split_back"), "y_option": ("11", "trey"), "hi_lo": ("11", "shotgun"), "sprint_out": ("12", "ace"), "waggle": ("12", "ace"),
                  "sail": ("11", "trey"), "bang8": ("11", "under_center"), "pa_texas": ("21", "offset_i"),
                  "zone_slice_left": ("12", "under_center"), "zone_slice_right": ("12", "under_center"),
                  "lead_stretch_left": ("21", "offset_i"), "lead_stretch_right": ("21", "offset_i")})
PLAY_STYLE.update({"texas": (("tempo", 0.2),), "y_option": (("tempo", 0.2),), "hi_lo": (("tempo", 0.3),), "sprint_out": (("trick_plays", 0.2), ("run_pass", -0.1)),
                   "waggle": (("trick_plays", 0.4), ("aggressiveness", 0.3)), "sail": (("aggressiveness", 0.3),), "bang8": (("aggressiveness", 0.4),),
                   "pa_texas": (("trick_plays", 0.3),),
                   **{f"{k}_{s}": (("run_pass", 0.2), ("tempo", 0.2)) for k in ("zone_slice", "lead_stretch") for s in ("left", "right")}})
_WC_WEIGHTS = {
    "West Coast": {"texas": 2.4, "y_option": 1.8, "hi_lo": 2.2, "sprint_out": 1.6, "waggle": 2.0, "sail": 1.4, "bang8": 1.3, "pa_texas": 1.8},
    "Erhardt-Perkins": {"texas": 1.2, "y_option": 1.4, "hi_lo": 1.3, "sail": 1.0},
    "Wide Zone (Shanahan)": {"waggle": 2.4, "sprint_out": 1.6, "pa_texas": 1.6, "bang8": 1.4},
    "Air Coryell": {"sail": 1.4, "bang8": 1.6, "y_option": 1.0},
    "Air Raid / Spread": {"hi_lo": 1.2, "sail": 1.1},
    "Power Run": {"pa_texas": 1.0, "waggle": 1.0},
    "Option / RPO": {"sprint_out": 1.2, "waggle": 1.0},
}
for _name, _extra in _WC_WEIGHTS.items():
    OFFENSE_SCHEMES[_name]["concepts"].update(_extra)
_WC_RUNS = {"West Coast": {"zone_slice_left": 1.8, "zone_slice_right": 1.8, "lead_stretch_left": 1.6, "lead_stretch_right": 1.6},
            "Wide Zone (Shanahan)": {"zone_slice_left": 2.0, "zone_slice_right": 2.0, "lead_stretch_left": 1.8, "lead_stretch_right": 1.8},
            "Erhardt-Perkins": {"zone_slice_left": 0.9, "zone_slice_right": 0.9},
            "Power Run": {"lead_stretch_left": 1.0, "lead_stretch_right": 1.0, "zone_slice_left": 0.8, "zone_slice_right": 0.8}}
for _name, _extra in _WC_RUNS.items():
    OFFENSE_SCHEMES[_name].setdefault("runs", {}).update(_extra)
OFFENSE_SCHEMES["West Coast"]["signature"] = ["slant", "hitch", "texas", "hi_lo", "screen"]


# nouvelles formations : I-formation (singleback à deux backs sous le centre), Weak I (inverse du Strong I), Twins (proche du Trey)
for _t in PLAY_FORMATIONS.values():
    if "under_center" in _t and "i_form" not in _t:
        _t["i_form"] = round(_t["under_center"] * 0.9, 2)
    if "offset_i" in _t and "weak_i" not in _t:
        _t["weak_i"] = round(_t["offset_i"] * 0.6, 2)
    if "trey" in _t and "twins" not in _t:
        _t["twins"] = round(_t["trey"] * 0.8, 2)
for _sch in OFFENSE_SCHEMES.values():
    _f = _sch.get("formations")
    if _f:
        _f.setdefault("i_form", _f.get("under_center", 0.7))
        _f.setdefault("weak_i", _f.get("offset_i", 0.7) * 0.8)
        _f.setdefault("twins", _f.get("trey", 0.7))


# Wide Zone / Shanahan (décembre 2026)
PLAY_FORMATIONS.update({
    "duo_left": {"i_form": 3, "under_center": 2.5, "offset_i": 2.5, "heavy": 2, "ace": 2, "wing": 1.5, "pistol": 1.5, "shotgun": 1, "split_back": 1.5},
    "crack_toss_left": {"split_back": 2.5, "offset_i": 2.5, "under_center": 2, "i_form": 2, "wing": 2, "trey": 1.5, "twins": 1.5, "pistol": 1.5, "off_balanced": 1.5},
    "pin_pull_left": {"under_center": 2.5, "i_form": 2.5, "offset_i": 2, "wing": 2, "ace": 2, "split_back": 1.5, "pistol": 1.5, "trey": 1, "off_balanced": 1.5},
    "yankee": {"under_center": 3, "split_back": 2.5, "ace": 2, "i_form": 2, "pistol": 2, "twins": 1.5, "trey": 1.5, "shotgun": 1},
    "deep_cross": {"shotgun": 2.5, "under_center": 2.5, "twins": 2, "trey": 2, "doubles": 1.5, "trips": 1.5, "pistol": 1.5, "split_back": 1.5},
    "pa_wheel": {"under_center": 3, "ace": 2.5, "wing": 2, "split_back": 2, "offset_i": 2, "i_form": 2, "pistol": 1.5, "heavy": 1},
    "all_curls": {"shotgun": 2.5, "doubles": 2, "trey": 2, "twins": 2, "trips": 2, "under_center": 1.5, "pistol": 1.5, "empty": 1, "bunch": 1},
    "pa_drive": {"under_center": 3, "ace": 2, "split_back": 2, "i_form": 2, "pistol": 2, "trey": 1.5, "twins": 1.5, "wing": 1.5},
})
for _base in ("duo", "crack_toss", "pin_pull"):
    PLAY_FORMATIONS[f"{_base}_right"] = PLAY_FORMATIONS[f"{_base}_left"]
PLAY_HOME.update({"duo_left": ("21", "i_form"), "duo_right": ("21", "i_form"), "crack_toss_left": ("21", "split_back"), "crack_toss_right": ("21", "split_back"),
                  "pin_pull_left": ("12", "under_center"), "pin_pull_right": ("12", "under_center"), "yankee": ("11", "under_center"), "deep_cross": ("11", "shotgun"),
                  "pa_wheel": ("12", "ace"), "all_curls": ("11", "shotgun"), "pa_drive": ("21", "split_back")})
PLAY_STYLE.update({"yankee": (("aggressiveness", 0.4), ("trick_plays", 0.3)), "deep_cross": (("aggressiveness", 0.3),), "pa_wheel": (("trick_plays", 0.4),),
                   "all_curls": (("tempo", 0.3),), "pa_drive": (("trick_plays", 0.3),),
                   **{f"{k}_{s}": (("run_pass", 0.2), ("tempo", 0.2)) for k in ("duo", "crack_toss", "pin_pull") for s in ("left", "right")}})
for _name, _extra in {"Wide Zone (Shanahan)": {"yankee": 2.6, "deep_cross": 2.0, "pa_wheel": 2.2, "pa_drive": 1.8, "all_curls": 1.0},
                      "West Coast": {"yankee": 1.0, "deep_cross": 1.2, "all_curls": 1.4, "pa_drive": 1.0},
                      "Power Run": {"pa_wheel": 1.2, "yankee": 0.8}, "Erhardt-Perkins": {"deep_cross": 1.2, "pa_drive": 1.0},
                      "Air Coryell": {"yankee": 1.4, "deep_cross": 1.4}, "Air Raid / Spread": {"all_curls": 1.4, "deep_cross": 1.2},
                      "Option / RPO": {"pa_drive": 1.0}}.items():
    OFFENSE_SCHEMES[_name]["concepts"].update(_extra)
for _name, _extra in {"Wide Zone (Shanahan)": {"crack_toss_left": 2.2, "crack_toss_right": 2.2, "pin_pull_left": 1.6, "pin_pull_right": 1.6, "duo_left": 1.4, "duo_right": 1.4},
                      "Power Run": {"duo_left": 2.0, "duo_right": 2.0, "pin_pull_left": 1.4, "pin_pull_right": 1.4, "crack_toss_left": 0.8, "crack_toss_right": 0.8},
                      "Erhardt-Perkins": {"duo_left": 1.2, "duo_right": 1.2}, "Option / RPO": {"crack_toss_left": 1.4, "crack_toss_right": 1.4}}.items():
    OFFENSE_SCHEMES[_name].setdefault("runs", {}).update(_extra)
OFFENSE_SCHEMES["Wide Zone (Shanahan)"]["signature"] = ["outside_left", "outside_right", "pa_boot", "yankee", "crack_toss_left", "crack_toss_right"]


# les jeux de base : chacun peut se jouer depuis plusieurs formations (alignements) et snaps ; les formations pour passes seulement (trips, bunch, empty) en sont exclues pour les courses
_BASE_TABLES = {
    "inside": {"i_form": 3, "under_center": 3, "offset_i": 2.5, "shotgun": 2, "pistol": 2.5, "split_back": 2, "heavy": 2, "ace": 2, "weak_i": 1.2, "wing": 1, "twins": 1, "doubles": 1, "trey": 1, "off_balanced": 1},
    "outside": {"under_center": 3, "split_back": 2.5, "i_form": 2, "offset_i": 2, "pistol": 2, "shotgun": 1.5, "wing": 2, "ace": 1.5, "trey": 1.5, "twins": 1.5, "off_balanced": 1.5, "doubles": 1, "weak_i": 1},
    "draw": {"shotgun": 3, "pistol": 2.5, "doubles": 2, "trey": 1.5, "twins": 1.5, "under_center": 1, "split_back": 0.8},
    "counter": {"under_center": 2.5, "i_form": 2.5, "offset_i": 2, "pistol": 2, "shotgun": 2, "split_back": 2, "weak_i": 1.5, "ace": 1.5, "wing": 1.5, "off_balanced": 1.5, "heavy": 1, "trey": 1},
    "qb_sneak": {"under_center": 3, "i_form": 2, "heavy": 2, "ace": 1.5, "pistol": 1, "shotgun": 0.5},
    "short": {"shotgun": 3, "under_center": 2, "pistol": 2, "doubles": 2, "trey": 1.5, "twins": 1.5, "split_back": 1.5, "trips": 1.5, "i_form": 1, "ace": 1, "empty": 1},
    "intermediate": {"shotgun": 3, "under_center": 2.5, "pistol": 2, "doubles": 2, "trey": 2, "twins": 2, "trips": 1.5, "split_back": 1.5, "ace": 1.5, "i_form": 1, "empty": 1, "bunch": 1},
    "deep": {"shotgun": 3, "under_center": 2, "pistol": 2, "doubles": 2, "trey": 2, "trips": 2, "twins": 1.5, "empty": 1.5, "split_back": 1, "ace": 1, "i_form": 1},
    "slant": {"shotgun": 3, "doubles": 2.5, "pistol": 2, "under_center": 2, "trey": 2, "twins": 2, "trips": 1.5, "split_back": 1, "empty": 1},
    "mesh": {"shotgun": 3, "doubles": 2, "trips": 2, "bunch": 2, "trey": 1.5, "twins": 1.5, "pistol": 1.5, "under_center": 1.5, "empty": 1.5},
    "curl": {"shotgun": 2.5, "under_center": 2.5, "pistol": 2, "doubles": 2, "twins": 2, "trey": 1.5, "split_back": 1.5, "trips": 1.5, "ace": 1.5, "i_form": 1},
    "dig": {"under_center": 2.5, "shotgun": 2.5, "pistol": 2, "twins": 2, "trey": 2, "doubles": 1.5, "split_back": 1.5, "ace": 1.5, "trips": 1.5, "i_form": 1},
    "post": {"under_center": 2.5, "shotgun": 2.5, "pistol": 2, "doubles": 2, "twins": 2, "split_back": 2, "trey": 1.5, "i_form": 1.5, "ace": 1.5, "trips": 1, "empty": 1},
    "verticals": {"shotgun": 3, "doubles": 2.5, "empty": 2, "trips": 2, "trey": 2, "twins": 1.5, "pistol": 1.5, "under_center": 1.5, "bunch": 1},
    "screen": {"shotgun": 3, "pistol": 2, "under_center": 2, "doubles": 2, "trey": 1.5, "twins": 1.5, "split_back": 1.5, "trips": 1.5, "i_form": 1, "bunch": 1},
    "hitch": {"shotgun": 3, "doubles": 2.5, "pistol": 2, "under_center": 2, "twins": 2, "trey": 2, "trips": 1.5, "split_back": 1, "empty": 1, "i_form": 1},
    "out": {"under_center": 2.5, "shotgun": 2.5, "pistol": 2, "twins": 2, "trey": 2, "doubles": 1.5, "split_back": 1.5, "ace": 1.5, "trips": 1, "i_form": 1},
    "flood": {"under_center": 2.5, "shotgun": 2.5, "trey": 2.5, "trips": 2, "twins": 2, "pistol": 2, "doubles": 1.5, "ace": 1.5, "split_back": 1.5, "bunch": 1},
    "corner": {"under_center": 2.5, "shotgun": 2.5, "pistol": 2, "trey": 2, "twins": 2, "doubles": 2, "trips": 1.5, "split_back": 1.5, "ace": 1.5, "i_form": 1},
    "pa_post": {"under_center": 3, "i_form": 2.5, "split_back": 2.5, "offset_i": 2, "ace": 2, "pistol": 2, "wing": 1.5, "twins": 1.5, "trey": 1.5, "shotgun": 1},
    "pa_boot": {"under_center": 3, "ace": 2.5, "split_back": 2.5, "i_form": 2, "offset_i": 2, "wing": 2, "pistol": 1.5, "twins": 1.5, "trey": 1.5, "shotgun": 1},
}
for _pid in ("inside_left", "inside_center", "inside_right"):
    PLAY_FORMATIONS.setdefault(_pid, _BASE_TABLES["inside"])
for _pid in ("outside_left", "outside_right"):
    PLAY_FORMATIONS.setdefault(_pid, _BASE_TABLES["outside"])
for _pid in ("counter_left", "counter_right"):
    PLAY_FORMATIONS.setdefault(_pid, _BASE_TABLES["counter"])
for _pid in ("draw", "qb_sneak", "short", "intermediate", "deep", "slant", "mesh", "curl", "dig", "post", "verticals", "screen", "hitch", "out", "flood", "corner",
             "pa_post", "pa_boot"):
    PLAY_FORMATIONS.setdefault(_pid, _BASE_TABLES[_pid if _pid in _BASE_TABLES else "short"])
# six linemen : les jeux physiques de courte distance s'alignent aussi en six OL ou tackle over (seulement avec ce personnel, voir playbook.formation_allowed)
for _pid, _tab in list(PLAY_FORMATIONS.items()):
    if _pid.rsplit("_", 1)[0] in ("power", "iso", "dive", "trap", "wham", "duo", "gt_counter", "counter_lead", "inside", "pa_leak", "waggle") or _pid in ("inside_center", "qb_sneak", "dive", "pa_leak", "waggle"):
        PLAY_FORMATIONS[_pid] = {**_tab, "six_ol": 2.0, "tackle_over": 1.5}


# Power Run (décembre 2026)
PLAY_FORMATIONS.update({
    "wham_left": {"i_form": 3, "offset_i": 2.5, "under_center": 2.5, "heavy": 2.5, "ace": 2, "wing": 2, "split_back": 1.5, "weak_i": 1.5, "pistol": 1.5, "off_balanced": 1.5},
    "gt_counter_left": {"under_center": 2.5, "i_form": 2.5, "offset_i": 2.5, "split_back": 2, "pistol": 2, "shotgun": 2, "weak_i": 2, "ace": 1.5, "wing": 1.5, "heavy": 1.5, "off_balanced": 2},
    "power_1b_left": {"under_center": 3, "shotgun": 2.5, "pistol": 2.5, "ace": 2, "twins": 1.5, "trey": 1.5, "doubles": 1, "wing": 1, "heavy": 1},
    "counter_lead_left": {"i_form": 3, "offset_i": 2.5, "split_back": 2.5, "weak_i": 2, "under_center": 2, "wing": 2, "heavy": 1.5, "pistol": 1.5},
    "pa_power_cross": {"under_center": 3, "i_form": 2.5, "offset_i": 2.5, "ace": 2, "split_back": 2, "pistol": 2, "wing": 1.5, "twins": 1.5, "heavy": 1, "shotgun": 1},
    "pa_te_corner": {"under_center": 3, "i_form": 2.5, "offset_i": 2.5, "ace": 2, "wing": 2, "split_back": 2, "heavy": 1.5, "pistol": 1.5, "twins": 1, "trey": 1},
    "pa_sprint": {"under_center": 3, "split_back": 2.5, "ace": 2, "i_form": 2, "offset_i": 2, "wing": 1.5, "pistol": 1.5, "twins": 1, "trey": 1},
})
for _base in ("wham", "gt_counter", "power_1b", "counter_lead"):
    PLAY_FORMATIONS[f"{_base}_right"] = PLAY_FORMATIONS[f"{_base}_left"]
PLAY_HOME.update({"wham_left": ("22", "i_form"), "wham_right": ("22", "i_form"), "gt_counter_left": ("21", "offset_i"), "gt_counter_right": ("21", "offset_i"),
                  "power_1b_left": ("12", "under_center"), "power_1b_right": ("12", "under_center"), "counter_lead_left": ("21", "weak_i"), "counter_lead_right": ("21", "weak_i"),
                  "pa_power_cross": ("21", "offset_i"), "pa_te_corner": ("12", "ace"), "pa_sprint": ("21", "split_back")})
PLAY_STYLE.update({"pa_power_cross": (("trick_plays", 0.3),), "pa_te_corner": (("aggressiveness", 0.4), ("trick_plays", 0.3)), "pa_sprint": (("trick_plays", 0.2),),
                   **{f"{k}_{s}": (("run_pass", 0.3),) for k in ("wham", "gt_counter", "power_1b", "counter_lead") for s in ("left", "right")}})
for _name, _extra in {"Power Run": {"pa_power_cross": 2.2, "pa_te_corner": 2.0, "pa_sprint": 1.6}, "Erhardt-Perkins": {"pa_power_cross": 1.2},
                      "Wide Zone (Shanahan)": {"pa_sprint": 1.2}, "West Coast": {"pa_power_cross": 1.0, "pa_sprint": 1.2}, "Air Coryell": {"pa_te_corner": 1.2}}.items():
    OFFENSE_SCHEMES[_name]["concepts"].update(_extra)
for _name, _extra in {"Power Run": {"wham_left": 2.0, "wham_right": 2.0, "gt_counter_left": 2.2, "gt_counter_right": 2.2, "power_1b_left": 1.8, "power_1b_right": 1.8,
                                    "counter_lead_left": 2.0, "counter_lead_right": 2.0},
                      "Erhardt-Perkins": {"wham_left": 1.2, "wham_right": 1.2, "gt_counter_left": 1.2, "gt_counter_right": 1.2, "power_1b_left": 1.0, "power_1b_right": 1.0},
                      "Wide Zone (Shanahan)": {"wham_left": 0.8, "wham_right": 0.8, "counter_lead_left": 1.0, "counter_lead_right": 1.0},
                      "Option / RPO": {"gt_counter_left": 0.8, "gt_counter_right": 0.8}}.items():
    OFFENSE_SCHEMES[_name].setdefault("runs", {}).update(_extra)
OFFENSE_SCHEMES["Power Run"]["signature"] = ["power_left", "power_right", "counter_lead_left", "counter_lead_right", "iso_left", "iso_right"]


# Erhardt-Perkins (décembre 2026)
PLAY_FORMATIONS.update({
    "rub_pick": {"bunch": 3, "trey": 2.5, "trips": 2, "off_balanced": 2, "doubles": 1.5, "shotgun": 1.5, "twins": 1.5, "ace": 1},
    "rb_delay": {"shotgun": 2.5, "under_center": 2, "pistol": 2, "ace": 2, "split_back": 1.5, "doubles": 1.5, "trey": 1.5, "off_balanced": 1.5},
    "te_whip": {"off_balanced": 2.5, "ace": 2.5, "trey": 2.5, "twins": 2, "under_center": 2, "shotgun": 2, "bunch": 1.5, "heavy": 1},
})
PLAY_HOME.update({"rub_pick": ("11", "bunch"), "rb_delay": ("12", "ace"), "te_whip": ("12", "off_balanced")})
for _name, _extra in {"Erhardt-Perkins": {"rub_pick": 2.4, "rb_delay": 2.0, "te_whip": 2.2}, "West Coast": {"rb_delay": 1.2, "te_whip": 1.0},
                      "Air Raid / Spread": {"rub_pick": 1.2}, "Air Coryell": {"te_whip": 0.8}}.items():
    OFFENSE_SCHEMES[_name]["concepts"].update(_extra)
_EP = OFFENSE_SCHEMES["Erhardt-Perkins"]
_EP["signature"] = ["drive", "levels", "dagger", "rub_pick", "te_whip"]
_EP["personnel"] = {"12": 1.3, "11": 1.0, "21": 1.0, "22": 0.8, "13": 0.5}
for _n, _c in {"Erhardt-Perkins": 1.35, "West Coast": 1.15, "Air Coryell": 1.1, "Option / RPO": 1.15, "Wide Zone (Shanahan)": 1.0,
               "Air Raid / Spread": 0.85, "Power Run": 0.8}.items():
    OFFENSE_SCHEMES[_n]["complexity"] = _c        # difficulté d'apprentissage du playbook (la contrepartie de sa richesse)
for _n, _a in {"Erhardt-Perkins": 1.0, "West Coast": 0.5, "Air Coryell": 0.4, "Air Raid / Spread": 0.3, "Wide Zone (Shanahan)": 0.3, "Option / RPO": 0.4, "Power Run": 0.15}.items():
    OFFENSE_SCHEMES[_n]["plan_adapt"] = _a        # à quel point le plan de la semaine déplace les appels (identité fixe vs plan refait chaque semaine)
_EP["tailor"] = 0.25                      # plan de match : repère la faille de la défense adverse bien plus souvent
_EP["formation_variety"] = 0.95           # le même jeu sort de formations très variées
# Largeur de formations : l'E-P ouvre tout le catalogue à poids égaux ; les autres schémas se resserrent sur leurs formations signature
import FootballEngine.playbook as _pb
for _n, _s in OFFENSE_SCHEMES.items():
    _w = _s.setdefault("formations", {})
    if _n == "Erhardt-Perkins":
        for _f in _pb.FORMATIONS:
            _w[_f] = round(max(1.0, _w.get(_f, 1.0) ** 0.5), 2)
    else:
        for _f in list(_w):
            _w[_f] = round(_w[_f] ** 1.4, 2)
            if _w[_f] < 0.3:
                del _w[_f]
        _s.setdefault("formation_variety", 0.65)


# Option / RPO et Air Coryell (décembre 2026)
PLAY_FORMATIONS.update({
    "inside_veer_left": {"pistol": 3, "split_back": 2.5, "offset_i": 2, "shotgun": 2, "under_center": 1.5, "i_form": 1.5, "trey": 1, "twins": 1},
    "midline_left": {"pistol": 3, "shotgun": 2.5, "split_back": 2, "under_center": 2, "offset_i": 1.5, "i_form": 1.5, "ace": 1},
    "load_option_left": {"pistol": 3, "split_back": 2.5, "offset_i": 2.5, "wing": 2, "under_center": 2, "i_form": 1.5, "off_balanced": 1.5, "trey": 1},
    "rpo_glance_left": {"shotgun": 3, "pistol": 2.5, "doubles": 2, "trey": 1.5, "twins": 1.5, "off_balanced": 0.8},
    "rpo_pop_left": {"shotgun": 3, "pistol": 2.5, "doubles": 2, "trey": 1.5, "off_balanced": 1.2, "under_center": 0.8},
    "glance": {"shotgun": 3, "pistol": 2.5, "doubles": 2, "trey": 2, "twins": 1.5, "trips": 1.5, "under_center": 1},
    "pop_pass": {"shotgun": 3, "pistol": 2.5, "doubles": 2, "trey": 1.5, "off_balanced": 1.5, "ace": 1, "under_center": 1},
    "dino": {"under_center": 3, "split_back": 2.5, "twins": 2, "trey": 2, "ace": 2, "shotgun": 1.5, "i_form": 1.5, "off_balanced": 1.5},
    "twin_post": {"under_center": 2.5, "shotgun": 2.5, "twins": 2.5, "trey": 2, "doubles": 2, "split_back": 1.5, "trips": 1.5, "pistol": 1.5},
    "sluggo": {"shotgun": 3, "doubles": 2.5, "trips": 2.5, "trey": 2, "twins": 2, "under_center": 2, "empty": 1, "pistol": 1.5},
})
for _base in ("inside_veer", "midline", "load_option", "rpo_glance", "rpo_pop"):
    PLAY_FORMATIONS[f"{_base}_right"] = PLAY_FORMATIONS[f"{_base}_left"]
PLAY_HOME.update({"inside_veer_left": ("11", "pistol"), "inside_veer_right": ("11", "pistol"), "midline_left": ("11", "pistol"), "midline_right": ("11", "pistol"),
                  "load_option_left": ("21", "split_back"), "load_option_right": ("21", "split_back"), "rpo_glance_left": ("11", "shotgun"), "rpo_glance_right": ("11", "shotgun"),
                  "rpo_pop_left": ("11", "shotgun"), "rpo_pop_right": ("11", "shotgun"), "glance": ("11", "shotgun"), "pop_pass": ("12", "shotgun"),
                  "dino": ("21", "twins"), "twin_post": ("11", "under_center"), "sluggo": ("11", "trips")})
PLAY_STYLE.update({**{f"{k}_{s}": (("trick_plays", 0.5), ("tempo", 0.3)) for k in ("inside_veer", "midline", "load_option") for s in ("left", "right")},
                   "dino": (("aggressiveness", 0.5),), "twin_post": (("aggressiveness", 0.4),), "sluggo": (("aggressiveness", 0.5), ("trick_plays", 0.2),)})
for _name, _extra in {"Air Coryell": {"dino": 2.4, "twin_post": 2.2, "sluggo": 1.8}, "Option / RPO": {"glance": 1.8, "pop_pass": 1.6},
                      "Air Raid / Spread": {"glance": 1.4, "pop_pass": 1.0, "sluggo": 1.3}, "West Coast": {"dino": 0.8, "glance": 1.0}, "Erhardt-Perkins": {"pop_pass": 1.2, "glance": 1.0}}.items():
    OFFENSE_SCHEMES[_name]["concepts"].update(_extra)
for _name, _extra in {"Option / RPO": {"inside_veer_left": 2.2, "inside_veer_right": 2.2, "midline_left": 1.8, "midline_right": 1.8, "load_option_left": 2.0, "load_option_right": 2.0,
                                       "rpo_glance_left": 2.0, "rpo_glance_right": 2.0, "rpo_pop_left": 1.8, "rpo_pop_right": 1.8},
                      "Air Raid / Spread": {"rpo_glance_left": 1.4, "rpo_glance_right": 1.4, "rpo_pop_left": 1.2, "rpo_pop_right": 1.2},
                      "Air Coryell": {"gt_counter_left": 1.2, "gt_counter_right": 1.2, "power_1b_left": 1.0, "power_1b_right": 1.0, "wham_left": 0.8, "wham_right": 0.8},
                      "Power Run": {"inside_veer_left": 0.5, "inside_veer_right": 0.5}}.items():
    OFFENSE_SCHEMES[_name].setdefault("runs", {}).update(_extra)
OFFENSE_SCHEMES["Air Coryell"]["signature"] = ["post", "verticals", "dino", "twin_post", "pa_post", "y_cross"]
OFFENSE_SCHEMES["Option / RPO"]["signature"] = ["inside_veer_left", "inside_veer_right", "read_option_left", "read_option_right", "rpo_glance_left", "pa_boot"]


def play_formations(play_id: str) -> dict:
    """Formations possibles d'un jeu (poids) ; vide si le jeu se joue de n'importe quel alignement de base."""
    return PLAY_FORMATIONS.get(play_id, {})


# jeux de spécialité : un playbook qui ne les liste pas ne les appelle que rarement (les autres jeux valent 1,0 par défaut)
SPECIALTY = ("stick", "smash", "drive", "y_cross", "comeback", "double_move", "pa_leak", "flea_flicker", "power_left", "power_right", "toss_left",
             "toss_right", "read_option_left", "read_option_right", "reverse",
             "dive", "trap_left", "trap_right", "iso_left", "iso_right", "stretch_left", "stretch_right", "buck_left", "buck_right",
             "triple_option_left", "triple_option_right", "qb_power_left", "qb_power_right", "jet_sweep_left", "jet_sweep_right",
             "spacing", "shallow", "bubble_screen", "swing", "choice", "levels", "dagger", "angle", "mills", "wheel", "fade", "deep_out",
             "pa_cross", "pa_dig", "speed_option_left", "speed_option_right", "counter_read_left", "counter_read_right", "power_read_left", "power_read_right", "rpo_bubble_left", "rpo_bubble_right", "rpo_slant_left", "rpo_slant_right", "rpo_stick_left", "rpo_stick_right", "qb_draw", "switch", "mesh_wheel", "mesh_dig", "snag", "double_smash", "stick_nod", "fade_stop", "tunnel_screen", "slip_screen", "middle_screen", "pa_shot")
SPECIALTY += ("texas", "y_option", "hi_lo", "sprint_out", "waggle", "sail", "bang8", "pa_texas",
              "zone_slice_left", "zone_slice_right", "lead_stretch_left", "lead_stretch_right",
              "yankee", "deep_cross", "pa_wheel", "all_curls", "pa_drive", "duo_left", "duo_right", "crack_toss_left", "crack_toss_right", "pin_pull_left", "pin_pull_right",
              "wham_left", "wham_right", "gt_counter_left", "gt_counter_right", "power_1b_left", "power_1b_right", "counter_lead_left", "counter_lead_right",
              "pa_power_cross", "pa_te_corner", "pa_sprint", "rub_pick", "rb_delay", "te_whip", "glance", "pop_pass", "dino", "twin_post", "sluggo",
              "inside_veer_left", "inside_veer_right", "midline_left", "midline_right", "load_option_left", "load_option_right")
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
                  "signature": ["cover_3"],
                  "fronts": {"under": 2.2, "over": 1.4, "base": 1.0, "bear": 0.7, "goal_line": 1.0, "mug": 0.8, "double_edge": 0.6, "amoeba": 0.4},
                  "blitz_types": {"lb": 1.2, "dog": 1.3, "safety": 1.2, "cross": 0.8, "corner": 0.6}},
    "3-4 Base": {"coverage": {"cover_3": 1.3, "cover_1": 1.3, "cover_6": 1.2}, "blitz": 1.3, "press": 0.2, "personnel": {"3-4": 2.5, "4-3": 0.2},
                 "signature": ["cover_1", "cover_3"],
                 "fronts": {"okie": 2.0, "odd_stack": 1.8, "tite": 1.4, "base": 0.8, "eagle": 1.0, "goal_line": 1.0, "mug": 1.0, "amoeba": 0.6},
                 "blitz_types": {"zone": 1.8, "cross": 1.4, "double_a": 1.0, "dog": 0.8, "lb": 0.9}},
    "Tampa 2": {"coverage": {"cover_2": 3.2, "cover_3": 0.8, "cover_4": 0.4, "cover_1": 0.3, "man": 0.2, "cover_6": 0.4, "two_man": 0.3}, "blitz": 0.5, "press": 0.0,
                "personnel": {"4-3": 1.4}, "signature": ["cover_2"], "fronts": {"wide_9": 2.2, "base": 1.6, "over": 1.2, "bear": 0.4, "stack_46": 0.3, "under": 0.8, "goal_line": 0.8, "mug": 0.3},
                "blitz_types": {"lb": 1.0, "zone": 0.6, "corner": 0.3, "dog": 0.4}},
    "Cover 3 (Seattle)": {"coverage": {"cover_3": 3.0, "cover_1": 0.9, "cover_2": 0.5, "cover_4": 0.7, "man": 0.3, "cover_6": 0.4, "two_man": 0.3}, "blitz": 0.7, "press": 0.3,
                          "personnel": {"4-3": 1.3, "nickel": 1.1}, "signature": ["cover_3"],
                          "fronts": {"under": 2.4, "over": 1.6, "wide_9": 1.0, "bear": 0.6, "stack_46": 0.4, "base": 0.9, "goal_line": 1.0, "mug": 0.7, "double_edge": 0.7},
                          "blitz_types": {"lb": 1.0, "dog": 1.0, "safety": 1.2, "zone": 0.8}},
    "Fangio (Cover 6)": {"coverage": {"cover_6": 2.1, "cover_4": 1.3, "cover_3": 1.0, "cover_2": 0.9, "cover_1": 0.8, "man": 0.4, "two_man": 0.6}, "blitz": 0.9, "press": 0.05,
                         "personnel": {"nickel": 1.5, "dime": 1.4}, "signature": ["cover_6", "cover_4"],
                         "fronts": {"double_edge": 2.0, "quarter_fill": 1.8, "wide_9": 1.4, "odd_stack": 1.3, "bear": 0.2, "stack_46": 0.3, "amoeba": 1.6, "mug": 1.2, "goal_line": 0.8, "base": 0.8},
                         "blitz_types": {"zone": 1.4, "safety": 1.5, "corner": 1.2, "db": 1.2, "lb": 0.6, "double_a": 0.5}},
    "Press Man": {"coverage": {"cover_1": 2.8, "two_man": 1.8, "man": 1.6, "cover_3": 0.4, "cover_2": 0.2, "cover_4": 0.3, "cover_6": 0.25}, "blitz": 1.3, "press": 0.75,
                  "personnel": {"nickel": 1.2}, "signature": ["cover_1", "two_man"],
                  "fronts": {"bear": 1.6, "stack_46": 1.5, "double_edge": 1.4, "base": 1.0, "mug": 1.2, "goal_line": 1.0, "amoeba": 0.8, "wide_9": 0.6, "under": 0.7},
                  "blitz_types": {"dog": 2.0, "corner": 1.8, "lb": 1.0, "safety": 1.0, "cross": 0.8, "zone": 0.3}},
    "46 Pressure": {"coverage": {"man": 2.0, "cover_1": 2.0, "two_man": 1.0, "cover_3": 0.5, "cover_4": 0.2, "cover_6": 0.2, "cover_2": 0.2}, "blitz": 2.4, "press": 0.45,
                    "personnel": {"4-3": 1.5, "3-4": 1.2}, "signature": ["man", "cover_1"],
                    "fronts": {"stack_46": 3.5, "bear": 2.4, "double_edge": 1.2, "base": 0.5, "wide_9": 0.4, "mug": 1.6, "goal_line": 1.0, "amoeba": 0.5, "under": 0.5},
                    "blitz_types": {"double_a": 2.0, "cross": 1.8, "all_out": 1.5, "dog": 1.4, "lb": 1.2, "zone": 0.4}},
    "Zone Blitz (LeBeau)": {"coverage": {"cover_3": 2.0, "cover_1": 0.9, "cover_2": 0.8, "cover_4": 0.6, "cover_6": 0.7, "man": 0.2, "two_man": 0.2}, "blitz": 1.9, "press": 0.05,
                            "personnel": {"3-4": 2.2, "nickel": 1.2, "4-3": 0.3}, "signature": ["cover_3"],
                            "fronts": {"odd_stack": 2.2, "okie": 2.0, "amoeba": 1.6, "mug": 1.2, "eagle": 1.2, "double_edge": 1.0, "tite": 0.8, "goal_line": 0.8, "base": 0.7},
                            "blitz_types": {"zone": 3.0, "cross": 1.6, "safety": 1.2, "corner": 1.0, "lb": 0.7, "dog": 0.4}},
    "Multiple (Hybrid)": {"coverage": {"cover_1": 1.3, "cover_3": 1.3, "cover_2": 1.1, "cover_4": 1.1, "man": 0.9, "two_man": 1.1, "cover_6": 1.1}, "blitz": 1.0, "press": 0.3,
                             "personnel": {"3-4": 1.4, "4-3": 1.4, "nickel": 1.2, "dime": 1.0}, "signature": ["cover_1", "two_man"],
                             "fronts": {"base": 1.2, "over": 1.4, "under": 1.4, "bear": 1.2, "okie": 1.3, "tite": 1.2, "odd_stack": 1.2, "double_edge": 1.3, "wide_9": 1.0,
                                        "stack_46": 1.0, "quarter_fill": 1.2, "mug": 1.3, "amoeba": 1.3, "eagle": 1.2, "goal_line": 1.2},
                             "blitz_types": {}},
}


# fronts possibles d'une couverture (poids) et d'un blitz (multiplicateurs) : une même couverture sort de plusieurs alignements de ligne.
COVERAGE_FRONTS = {
    "cover_1": {"goal_line": 0.6, "mug": 2.0, "amoeba": 1.0, "eagle": 1.3, "base": 3, "over": 1.5, "under": 1.5, "bear": 1.2, "stack_46": 1.4, "wide_9": 0.8, "tite": 1.5, "okie": 1.3, "odd_stack": 1.2, "double_edge": 1.0},
    "cover_2": {"goal_line": 0.5, "mug": 0.8, "amoeba": 0.8, "eagle": 1.0, "base": 3, "over": 2, "under": 2, "wide_9": 1.8, "double_edge": 1.2, "okie": 1.5, "tite": 1.0, "odd_stack": 1.0, "quarter_fill": 0.8},
    "cover_3": {"goal_line": 2.0, "mug": 1.5, "amoeba": 1.2, "eagle": 1.4, "base": 3, "over": 2, "under": 2.2, "wide_9": 1.0, "bear": 0.8, "tite": 1.6, "okie": 1.5, "odd_stack": 1.2, "double_edge": 0.9, "quarter_fill": 0.6},
    "cover_4": {"goal_line": 0.5, "mug": 1.2, "amoeba": 1.6, "eagle": 0.8, "base": 3, "over": 1.5, "under": 1.5, "wide_9": 1.0, "okie": 1.0, "odd_stack": 1.4, "double_edge": 1.4, "quarter_fill": 1.5},
    "man": {"goal_line": 2.5, "mug": 2.2, "amoeba": 1.2, "eagle": 0.8, "base": 2, "stack_46": 2.5, "bear": 1.5, "double_edge": 1.5, "under": 1.2, "okie": 1.0, "odd_stack": 1.5, "wide_9": 1.0},
    "cover_6": {"goal_line": 0.4, "mug": 1.2, "amoeba": 1.8, "eagle": 0.8, "base": 3, "over": 1.6, "under": 1.6, "wide_9": 1.0, "odd_stack": 1.4, "okie": 1.2, "double_edge": 1.2, "quarter_fill": 1.2},
    "two_man": {"goal_line": 0.8, "mug": 1.0, "amoeba": 1.2, "eagle": 0.8, "base": 3, "over": 1.4, "under": 1.4, "wide_9": 1.4, "double_edge": 1.4, "okie": 1.2, "tite": 1.0, "odd_stack": 1.0, "quarter_fill": 0.8},
}
BLITZ_FRONTS = {
    "none": {},
    "lb": {"stack_46": 2.0, "odd_stack": 1.8, "bear": 1.4, "base": 0.8, "wide_9": 0.6, "quarter_fill": 0.4, "mug": 1.6, "goal_line": 0.5},
    "db": {"quarter_fill": 2.5, "double_edge": 1.5, "wide_9": 1.2, "bear": 0.5, "tite": 0.6, "amoeba": 1.4, "goal_line": 0.2},
    "zone": {"odd_stack": 1.8, "okie": 1.6, "double_edge": 1.4, "stack_46": 1.2, "amoeba": 1.8, "mug": 1.4, "goal_line": 0.3},
    "all_out": {"stack_46": 2.5, "bear": 1.5, "base": 0.5, "wide_9": 0.5, "mug": 1.6, "goal_line": 1.0},
    "dog": {"stack_46": 1.8, "bear": 1.5, "mug": 1.6, "odd_stack": 1.4, "base": 0.9, "quarter_fill": 0.5, "wide_9": 0.6},
    "double_a": {"mug": 3.0, "stack_46": 1.6, "bear": 1.3, "odd_stack": 1.2, "wide_9": 0.3, "quarter_fill": 0.2, "base": 0.5},
    "corner": {"quarter_fill": 2.2, "double_edge": 1.5, "amoeba": 1.4, "wide_9": 1.0, "bear": 0.4, "tite": 0.5},
    "safety": {"quarter_fill": 2.0, "amoeba": 1.6, "double_edge": 1.3, "wide_9": 1.0, "base": 0.9, "bear": 0.6},
    "cross": {"odd_stack": 2.0, "okie": 1.5, "amoeba": 1.6, "stack_46": 1.4, "mug": 1.3, "eagle": 1.2, "wide_9": 0.5},
}


def front_coverage(front: str, coverage: str) -> float:
    """Affinité d'un front pour une couverture (le même tableau que coverage_fronts, lu dans l'autre sens) : 1,0 = neutre."""
    table = COVERAGE_FRONTS.get(coverage) or {}
    if not table:
        return 1.0
    mean = sum(table.values()) / len(table)
    return (table.get(front, 0.6 * mean) / mean) ** 0.8


def defense_fronts(scheme: dict) -> dict:
    """Liste de fronts d'une défense (poids) ; le front de base est toujours disponible. Une même formation de ligne peut servir plusieurs défenses."""
    fronts = dict(scheme.get("fronts") or {})
    fronts.setdefault("base", 0.8)
    return fronts


def front_tactics(scheme_name: str, front: str) -> dict:
    """Tactiques d'un front pour une défense : couvertures et blitzes possibles avec leur poids relatif (somme à 1), sans la situation."""
    scheme = DEFENSE_SCHEMES.get(scheme_name or "", {})
    cov = {c: front_coverage(front, c) * scheme.get("coverage", {}).get(c, 1.0) for c in COVERAGE_FRONTS}
    blitzes = {"none": 3.0 / max(0.2, scheme.get("blitz", 1.0))}
    for b, fm in BLITZ_FRONTS.items():
        if b != "none":
            blitzes[b] = fm.get(front, 1.0) * scheme.get("blitz_types", {}).get(b, 1.0)
    out = {}
    for name, table in (("coverage", cov), ("blitz", blitzes)):
        t = sum(table.values())
        out[name] = {k: round(v / t, 3) for k, v in sorted(table.items(), key=lambda kv: -kv[1])}
    return out


def coverage_fronts(coverage: str) -> dict:
    return COVERAGE_FRONTS.get(coverage, {"base": 1.0})


def blitz_fronts(blitz: str) -> dict:
    return BLITZ_FRONTS.get(blitz or "none", {})


def offense_scheme(name):
    return OFFENSE_SCHEMES.get(name or "", {})


def defense_scheme(name):
    return DEFENSE_SCHEMES.get(name or "", {})


def off_signature(coach, play_id) -> float:
    return SIGNATURE_POINTS if play_id in offense_scheme(coach.scheme).get("signature", ()) else 0.0


def def_signature(coach, coverage_id) -> float:
    return SIGNATURE_POINTS if coverage_id in defense_scheme(coach.scheme).get("signature", ()) else 0.0


# ----------------------------------------------------------------------------- adéquation du schéma à l'effectif
# Un schéma n'est pas bon dans l'absolu : il l'est pour l'effectif qui peut le jouer. Chaque schéma réclame certaines unités (mêmes unités et mêmes écarts à
# la ligue que le staff IA : gameplan.unit_profile) ; la moyenne pondérée des écarts donne des points d'exécution sur CHAQUE jeu de l'équipe. Les poids de
# chaque schéma somment à 1 ; `scale` < 1 pour un schéma passe-partout (il réclame peu, il rapporte peu).
SCHEME_FIT_POINTS = 1.5
SCHEME_FIT_CAP = 1.3
# écart moyen de chaque unité à la table gameplan.UNIT_LEAGUE dans la ligue actuelle : on le retire pour que l'adéquation moyenne de la ligue soit nulle
# (sinon le schéma ajouterait ou retirerait des points à tout le monde)
UNIT_CENTER = {"run_block": 0.15, "pass_block": 0.17, "rb": -0.23, "qb": -0.48, "qb_arm": -0.02, "qb_acc": -0.44, "route": 0.23, "speed": 0.29, "te": 0.08,
               "dl_run": 0.04, "rush": 0.26, "lb": 0.19, "man_cov": 0.42, "zone_cov": -0.29, "deep_cov": -0.26}
SCHEME_NEEDS = {
    "West Coast": {"needs": {"qb_acc": 0.35, "route": 0.30, "te": 0.15, "pass_block": 0.20}},
    "Air Coryell": {"needs": {"qb_arm": 0.35, "speed": 0.30, "pass_block": 0.20, "route": 0.15}},
    "Air Raid / Spread": {"needs": {"qb": 0.30, "route": 0.30, "pass_block": 0.25, "speed": 0.15}},
    "Erhardt-Perkins": {"needs": {"qb": 0.30, "te": 0.20, "route": 0.20, "run_block": 0.15, "pass_block": 0.15}, "scale": 0.6},
    "Wide Zone (Shanahan)": {"needs": {"run_block": 0.40, "rb": 0.25, "qb": 0.20, "te": 0.15}},
    "Power Run": {"needs": {"run_block": 0.45, "rb": 0.30, "te": 0.25}},
    "Option / RPO": {"needs": {"rb": 0.30, "qb": 0.30, "run_block": 0.25, "speed": 0.15}},
    "Ruel Offense": {"needs": {"te": 0.35, "run_block": 0.25, "qb": 0.20, "rb": 0.20}},
    "4-3 Under": {"needs": {"dl_run": 0.35, "rush": 0.25, "lb": 0.25, "zone_cov": 0.15}},
    "3-4 Base": {"needs": {"lb": 0.35, "dl_run": 0.25, "rush": 0.20, "zone_cov": 0.20}},
    "Tampa 2": {"needs": {"zone_cov": 0.40, "lb": 0.25, "rush": 0.25, "deep_cov": 0.10}},
    "Cover 3 (Seattle)": {"needs": {"deep_cov": 0.35, "zone_cov": 0.30, "lb": 0.20, "dl_run": 0.15}},
    "Fangio (Cover 6)": {"needs": {"zone_cov": 0.35, "deep_cov": 0.25, "rush": 0.25, "man_cov": 0.15}},
    "Press Man": {"needs": {"man_cov": 0.55, "rush": 0.30, "deep_cov": 0.15}},
    "46 Pressure": {"needs": {"rush": 0.35, "man_cov": 0.30, "lb": 0.20, "dl_run": 0.15}},
    "Zone Blitz (LeBeau)": {"needs": {"lb": 0.30, "rush": 0.20, "zone_cov": 0.30, "man_cov": 0.20}},
    "Multiple (Hybrid)": {"needs": {"dl_run": 0.15, "rush": 0.15, "lb": 0.15, "man_cov": 0.15, "zone_cov": 0.20, "deep_cov": 0.20}, "scale": 0.5},
}


def scheme_fit(scheme_name, profile) -> float:
    """Points d'exécution par jeu (négatifs si l'effectif ne peut pas jouer le schéma) : `profile` = gameplan.unit_profile(équipe). 0 sans schéma connu."""
    spec = SCHEME_NEEDS.get(scheme_name or "")
    if not spec or not profile:
        return 0.0
    z = sum(w * (profile.get(k, 0.0) - UNIT_CENTER.get(k, 0.0)) for k, w in spec["needs"].items())
    return SCHEME_FIT_POINTS * spec.get("scale", 1.0) * max(-SCHEME_FIT_CAP, min(SCHEME_FIT_CAP, z))


# Ruel Offense (décembre 2026) : hybride Erhardt-Perkins / Shanahan. Petit livre (vite appris), alignements très variés, plan qui cherche le duel de la semaine.
OFFENSE_SCHEMES["Ruel Offense"] = {"complexity": 0.9, "plan_adapt": 0.7, "tailor": 0.2, "formation_variety": 0.9,
                                  # le jeu phare : personnel 12, H au large côté fort, Hip, puis insert dans le trou (iso) ; `share` : part des autres jeux de cette formation joués avec la même motion ; `weight` : poids du jeu en plus avec ce personnel
                                  "feature": {"play": "iso", "personnel": "12", "formation": "h_wide", "motion": "hip", "share": 0.75, "weight": 4.0}}
# ses alignements se glissent dans la table de chaque jeu de son livre (les systèmes qui ne listent pas ces formations ne les tirent jamais : playbook « book_only »)
for _pid in (p for p in ("outside_left", "outside_right", "stretch_left", "stretch_right", "crack_toss_left", "crack_toss_right", "duo_left", "duo_right", "trap_left", "trap_right",
             "power_left", "power_right", "slant", "all_curls", "choice", "smash", "drive", "flood", "dig", "y_option", "deep_cross", "fade", "verticals", "swing",
             "tunnel_screen", "bubble_screen", "pa_boot", "waggle", "pa_drive", "pa_cross", "yankee") if p in PLAY_FORMATIONS):
    _run, _pa = _pid in _pb.RUN_PLAYS, _pid in _pb.PASS_CONCEPTS and _pb.PASS_CONCEPTS[_pid].play_action
    PLAY_FORMATIONS[_pid] = {**PLAY_FORMATIONS[_pid], "te_iso": 2.5 if _run or _pa else 2.0, "flex": 1.0 if _run or _pa else 2.5,
                             "h_wide": 3.0 if _run or _pa else 1.5}


# Playbooks des systèmes (décembre 2026) : tables complètes fidèles aux stéréotypes, appliquées en dernier (voir system_playbooks.py)
from FootballEngine import system_playbooks as _SP  # noqa: E402
_SP.apply(OFFENSE_SCHEMES, DEFENSE_SCHEMES)
