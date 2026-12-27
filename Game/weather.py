"""
Météo d'un match : tirée du lieu et de la date (le même match a toujours le même temps), et ses effets sur le jeu.
Effets réglés sur les matchs NFL 2015-2025 (données nflverse) comparés au temps sec et calme : la passe et les field goals baissent avec le vent et la pluie,
la neige pèse surtout sur la passe, le froid raccourcit les coups de pied. La chaleur, le ciel couvert et le brouillard ne changent rien.
"""
import hashlib
import math

import pandas as pd

EFFECTS = True                     # False : la météo reste visuelle
DOMES = {"Falcons", "Lions", "Saints", "Vikings", "Raiders", "Rams", "Chargers", "Cowboys", "Texans", "Cardinals", "Colts"}
COLD = {"Packers", "Bears", "Bills", "Patriots", "Browns", "Steelers", "Bengals", "Jets", "Giants", "Eagles", "Ravens", "Commanders", "Broncos", "Chiefs"}
WET = {"Seahawks"}
# chances sur 100 de [couvert, pluie, neige, brouillard] ; le reste : ciel dégagé. Saisons : 0 août-septembre, 1 octobre-novembre, 2 décembre-janvier
ODDS = {"cold": [[20, 10, 0, 2], [25, 18, 3, 6], [25, 10, 28, 7]], "wet": [[30, 25, 0, 4], [35, 35, 0, 8], [30, 40, 8, 8]],
        "mild": [[20, 14, 0, 1], [22, 14, 0, 4], [26, 18, 2, 6]]}
# vent en mph, parts observées dehors : environ 65 % sous 10, 23 % de 10 à 14, 9 % de 15 à 19, 3 % au-delà
WIND = [(65, 0, 9), (23, 10, 14), (9, 15, 19), (3, 20, 28)]
SKIES = ("clear", "cloudy", "rain", "snow", "fog")
CALM = {"sky": "clear", "wind": 0, "cold": False, "dome": False}

# retraits d'attributs (points), puis effets directs : part de passes, réussite des field goals, yards de punt, fumbles en plus (part). Réglés avec Tests/weather_calibration.py
ATTRIBUTES = ("accuracy", "arm_talent", "catching")
DIRECT = ("passing", "fg", "punt", "slip")
SKY_EFFECTS = {"rain": ((4.0, 1.0, 6.0), (0.02, 0.045, 1.0, 0.45)), "snow": ((5.0, 2.0, 6.0), (0.035, 0.05, 0.0, 0.0))}
WIND_EFFECTS = {10: ((2.5, 2.5, 0.0), (0.0, 0.045, 0.5, 0.0)), 15: ((3.5, 4.0, 0.0), (0.01, 0.055, 0.5, 0.3)), 20: ((5.0, 6.0, 0.0), (0.03, 0.065, 1.0, 0.3))}
COLD_EFFECTS = ((2.0, 0.0, 1.0), (0.0, 0.01, 4.0, 0.0))
NONE = dict.fromkeys(DIRECT, 0.0)
# direction du vent (dir, en degrés) par rapport au terrain : 0 pousse vers l'en-but que l'équipe à domicile attaque au 1er quart, 90 est de travers.
# Les données NFL n'ont que la vitesse : ces trois réglages sont des estimations, neutres en moyenne sur toutes les directions.
FG_CARRY, PUNT_CARRY = 0.3, 0.35          # yards gagnés (vent dans le dos) ou perdus (de face) par mph
MEAN_CROSS = 2 / math.pi                  # part moyenne de travers : la pénalité de précision d'un field goal varie autour de sa moyenne


def _roll(key: str, salt: str, size: int = 100) -> int:
    return int.from_bytes(hashlib.sha1(f"{salt}|{key}".encode()).digest()[:4], "big") % size


def _week(year, game_id):
    try:
        schedule = pd.read_csv(f"Games/{year}/schedule.csv")
        return int(schedule.loc[schedule["GameId"] == int(game_id), "Week"].iloc[0])
    except (OSError, KeyError, ValueError, IndexError):
        return 1


def forecast(home: str, year, game_id, week=None, preseason: int = 0, playoff: bool = False, neutral: bool = False) -> dict:
    """Le temps du match de `home` : {sky, wind (mph), cold, dome}. Stade couvert ou terrain neutre : temps calme."""
    if neutral or home in DOMES:
        return {**CALM, "dome": home in DOMES and not neutral}
    if playoff or not str(game_id).isdigit() and not preseason:
        season = 2
    elif preseason:
        season = 0
    else:
        week = week if isinstance(week, int) else _week(year, game_id)
        season = 0 if week <= 4 else 1 if week <= 12 else 2
    climate = "cold" if home in COLD else "wet" if home in WET else "mild"
    key = f"{home}|{year}|{game_id}|{preseason}"
    sky, r = "clear", _roll(key, "sky")
    for name, chance in zip(SKIES[1:], ODDS[climate][season]):
        if r < chance:
            sky = name
            break
        r -= chance
    r = _roll(key, "wind")
    for chance, low, high in WIND:
        if r < chance:
            break
        r -= chance
    wind = low + _roll(key, "gust", high - low + 1)
    cold = sky == "snow" or climate == "cold" and season == 2 and _roll(key, "cold") < 45
    return {"sky": sky, "wind": wind, "dir": _roll(key, "dir", 360), "cold": cold, "dome": False}


def apply(player, penalties: dict, slip: float = 0.0):
    """Retire les points de météo à un joueur, pour ce match seulement (copie de ses attributs), et rend le ballon glissant."""
    if penalties:
        player.a = dict(player.a)
        for name, value in penalties.items():
            if name in player.a:
                player.a[name] -= value
    if slip:
        player.slip = 1.0 + slip


def effects(weather) -> tuple:
    """({attribut: points retirés}, {effet direct: valeur}) ; les effets du ciel, du vent et du froid s'additionnent."""
    attrs, direct = [0.0] * len(ATTRIBUTES), [0.0] * len(DIRECT)
    if not weather or not EFFECTS:
        return {}, dict(NONE)
    wind = max((w for w in WIND_EFFECTS if weather.get("wind", 0) >= w), default=None)
    gust = WIND_EFFECTS.get(wind)
    if gust and "dir" in weather:
        cross = abs(math.sin(math.radians(weather["dir"]))) / MEAN_CROSS
        gust = (gust[0], tuple(v * cross if name == "fg" else v for name, v in zip(DIRECT, gust[1])))
    for found in (SKY_EFFECTS.get(weather.get("sky")), gust, COLD_EFFECTS if weather.get("cold") else None):
        if found:
            attrs = [t + v for t, v in zip(attrs, found[0])]
            direct = [t + v for t, v in zip(direct, found[1])]
    return {a: v for a, v in zip(ATTRIBUTES, attrs) if v}, dict(zip(DIRECT, direct))


def tailwind(weather, home_side: bool, quarter: int) -> float:
    """Vent dans le dos (mph, négatif : de face) de l'équipe qui attaque ; les équipes changent de côté à chaque quart, la prolongation reprend comme le 1er."""
    if not weather or not EFFECTS or "dir" not in weather:
        return 0.0
    side = (1 if home_side else -1) * (-1 if quarter in (2, 4) else 1)
    return side * weather.get("wind", 0) * math.cos(math.radians(weather["dir"]))
