"""
Schémas des coordinateurs : ce que leur playbook favorise (concepts, formations, personnels, couvertures) et leurs jeux « signature »
(travaillés toute la semaine : petit bonus d'exécution). Les noms sont ceux de Coaches/coach_model.py.
"""
SIGNATURE_POINTS = 1.2

OFFENSE_SCHEMES = {
    "West Coast": {"concepts": {"slant": 2.2, "hitch": 2.0, "mesh": 1.8, "screen": 1.8, "out": 1.4, "deep": 0.6, "verticals": 0.5},
                   "formations": {"under_center": 1.4, "shotgun": 0.8}, "personnel": {"11": 1.1, "21": 1.1},
                   "signature": ["slant", "hitch", "mesh", "screen"]},
    "Air Coryell": {"concepts": {"post": 2.0, "verticals": 2.2, "corner": 1.8, "pa_post": 1.8, "deep": 1.5, "short": 0.6},
                    "formations": {"under_center": 1.3}, "personnel": {"11": 1.2, "12": 1.1},
                    "signature": ["post", "verticals", "corner", "pa_post"]},
    "Air Raid / Spread": {"concepts": {"mesh": 2.0, "verticals": 1.8, "slant": 1.6, "hitch": 1.8, "screen": 1.4, "dig": 1.4},
                          "formations": {"shotgun": 2.5, "under_center": 0.3}, "personnel": {"10": 2.5, "11": 1.2, "12": 0.5, "22": 0.2},
                          "signature": ["mesh", "verticals", "hitch"]},
    "Erhardt-Perkins": {"concepts": {"dig": 1.6, "curl": 1.4, "flood": 1.5, "slant": 1.2}, "formations": {}, "personnel": {"12": 1.3, "11": 1.0},
                        "signature": ["dig", "flood", "curl"]},
    "Wide Zone (Shanahan)": {"concepts": {"pa_boot": 2.4, "pa_post": 1.8, "out": 1.4, "flood": 1.3},
                             "runs": {"outside_left": 1.8, "outside_right": 1.8, "counter_left": 1.5, "counter_right": 1.5},
                             "formations": {"under_center": 1.8, "pistol": 1.5}, "personnel": {"21": 1.6, "12": 1.2},
                             "signature": ["pa_boot", "pa_post", "outside_left", "outside_right"]},
    "Power Run": {"concepts": {"pa_post": 1.6, "short": 1.0, "hitch": 1.0},
                  "runs": {"inside_left": 1.4, "inside_center": 1.4, "inside_right": 1.4, "counter_left": 1.8, "counter_right": 1.8, "draw": 1.3, "qb_sneak": 2.0},
                  "formations": {"under_center": 2.2, "pistol": 1.2}, "personnel": {"12": 1.8, "21": 1.7, "22": 2.2, "13": 2.0},
                  "signature": ["inside_center", "counter_left", "counter_right", "qb_sneak"]},
    "Option / RPO": {"concepts": {"pa_boot": 1.8, "screen": 1.4, "slant": 1.4, "hitch": 1.2},
                     "runs": {"draw": 1.6, "counter_left": 1.5, "counter_right": 1.5, "outside_left": 1.3, "outside_right": 1.3},
                     "formations": {"shotgun": 1.8, "pistol": 2.0}, "personnel": {"11": 1.2, "12": 1.1},
                     "signature": ["draw", "pa_boot", "outside_left", "outside_right"]},
}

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
