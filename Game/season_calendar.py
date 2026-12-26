"""
Calendrier daté de la saison (spec : Specs/spec_semaine_camp_presaison.md), calqué sur la NFL (saison 2025 : arrivée des vétérans le 22 juillet, pré-saison les
7, 14 et 21 août, coupe le 26 août, semaine 1 le jeudi 4 septembre).

Le paramètre est la date de la semaine 1 : `save["season_start_shift"]` = décalage en semaines entières par rapport au jeudi après Labor Day (0 = référence,
-1 = une semaine plus tôt). Le camp ouvre à date fixe : une semaine 1 plus tôt raccourcit le camp, une semaine 1 plus tard l'allonge.
"""
import datetime as dt
from typing import Dict, List, Optional

CAMP_OPEN = (7, 22)                    # arrivée des vétérans (mois, jour) ; les rookies arrivent une semaine avant
ROOKIE_LEAD_DAYS = 7
PRESEASON_OFFSETS = (-28, -21, -14)    # jours avant la semaine 1 : pré-saison 1, 2, 3
CUTDOWN_OFFSET = -9
MAX_SHIFT = 2                          # une saison ne démarre pas plus de 2 semaines plus tôt ou plus tard
REF_REST_WEEKS = 30.0                  # semaines entre la fin de la saison précédente (début février) et la semaine 1 de référence
MIN_CAMP_WEEKS = 1
SEASON_END_MONTH_DAY = (2, 9)          # le Super Bowl, deuxième dimanche de février environ


def labor_day(year: int) -> dt.date:
    d = dt.date(year, 9, 1)
    return d + dt.timedelta(days=(0 - d.weekday()) % 7)          # premier lundi de septembre


def reference_week1(year: int) -> dt.date:
    """Jeudi après Labor Day (4 septembre 2025, 10 septembre 2026)."""
    return labor_day(year) + dt.timedelta(days=3)


def week1(year: int, shift: int = 0) -> dt.date:
    shift = max(-MAX_SHIFT, min(MAX_SHIFT, int(shift or 0)))
    return reference_week1(year) + dt.timedelta(weeks=shift)


def camp_open(year: int) -> dt.date:
    return dt.date(year, *CAMP_OPEN)


def camp_weeks(year: int, shift: int = 0) -> int:
    """Semaines entières de camp avant la première semaine de pré-saison."""
    first_game = week1(year, shift) + dt.timedelta(days=PRESEASON_OFFSETS[0])
    return max(MIN_CAMP_WEEKS, (first_game - camp_open(year)).days // 7)


def camp_start(year: int, shift: int, week: int) -> dt.date:
    """
    Premier jour de la semaine de camp numéro `week` (0 = la première) ; au-delà de la dernière, le jour du premier match de pré-saison. La première commence à l'ouverture du camp
    (elle prend les jours en trop), les autres durent sept jours et mènent au premier match. L'écran de la pré-saison et le calendrier d'entraînement lisent tous les deux cette date.
    """
    first_game = week1(year, shift) + dt.timedelta(days=PRESEASON_OFFSETS[0])
    n = camp_weeks(year, shift)
    if week <= 0:
        return min(camp_open(year), first_game)
    return first_game - dt.timedelta(weeks=max(0, n - int(week)))


def plan(year: int, shift: int = 0) -> List[Dict]:
    """Semaines du camp à la semaine 1 : [{id, kind, label, start, days}] (start : date de début de la semaine ; days : jours jusqu'à la semaine suivante)."""
    w1 = week1(year, shift)
    out = []
    for i in range(camp_weeks(year, shift)):                          # les semaines de camp finissent la veille du premier match de pré-saison
        start = camp_start(year, shift, i)
        out.append({"id": f"camp_{i + 1}", "kind": "camp", "label": f"Training camp — week {i + 1}", "start": start.isoformat(), "days": (camp_start(year, shift, i + 1) - start).days})
    for k, off in enumerate(PRESEASON_OFFSETS, start=1):
        out.append({"id": f"pre_{k}", "kind": "preseason", "label": f"Preseason game {k}", "start": (w1 + dt.timedelta(days=off)).isoformat(),
                    "days": (PRESEASON_OFFSETS[k] - off) if k < len(PRESEASON_OFFSETS) else -off})
    return out


def offseason_rest_weeks(year: int, shift: int = 0) -> float:
    """Semaines de repos entre la fin de la saison précédente et la semaine 1 de cette saison."""
    end = dt.date(year, *SEASON_END_MONTH_DAY)
    return (week1(year, shift) - end).days / 7.0


def offseason_keep(wear_keep_ref: float, year: int, shift: int = 0) -> float:
    """Part de l'usure conservée à l'intersaison : la référence (`WEAR_OFFSEASON_KEEP`) vaut pour l'intersaison NFL complète ; moins de repos = plus d'usure restante."""
    weeks = offseason_rest_weeks(year, shift)
    ref = offseason_rest_weeks(year, 0)
    return max(0.0, min(1.0, wear_keep_ref ** (weeks / ref)))


def rest_days(game_day: int, previous_game_day: Optional[int]) -> int:
    """Jours de repos entre deux matchs (jours de la semaine : 3 = jeudi, 6 = dimanche, 0 = lundi de la semaine suivante). Semaine normale (dimanche à dimanche) : 7."""
    if previous_game_day is None:
        return 7
    return max(3, (game_day - previous_game_day) % 7 or 7)


# ----------------------------------------------------------------------------- jours de match et repos entre deux matchs
THURSDAY, SATURDAY, SUNDAY, MONDAY = 3, 5, 6, 7                 # jour de la semaine (lundi de la semaine suivante = 7)
THURSDAY_GAMES, MONDAY_GAMES = 1, 1                # un match du jeudi soir, un du lundi soir par semaine (hors semaine 1 : le jeudi est le match d'ouverture)


def game_days(year: int, week: int, games) -> Dict[str, int]:
    """Jour de match de chaque équipe (3 jeudi, 5 samedi, 6 dimanche, 7 lundi), lu dans le programme de la saison (Game/prime_time.py) ; sans programme, le tirage `drawn_days`."""
    from Game import prime_time
    return prime_time.days_of_week(year, week, [(h, a) for h, a in games]) or drawn_days(year, week, games)


def drawn_days(year: int, week: int, games) -> Dict[str, int]:
    """Un match le jeudi, un le lundi, les autres le dimanche. Tirage déterministe (année, semaine)."""
    import random
    games = sorted((h, a) for h, a in games)
    days = {}
    for h, a in games:
        days[h] = days[a] = SUNDAY
    if len(games) >= 3:
        rng = random.Random(f"{year}|{week}|days")
        picks = rng.sample(range(len(games)), THURSDAY_GAMES + MONDAY_GAMES)
        for idx, day in zip(picks, [THURSDAY] * THURSDAY_GAMES + [MONDAY] * MONDAY_GAMES):
            days[games[idx][0]] = days[games[idx][1]] = day
    return days


def rest_days_for_week(year: int, week: int, schedule) -> Dict[str, float]:
    """
    Jours écoulés depuis son match précédent pour chaque équipe qui joue la semaine `week` (7 : dimanche à dimanche ; 4 : dimanche puis jeudi ; 14 environ après un bye).
    schedule : DataFrame (Week, Home, Away) ou liste de (semaine, domicile, extérieur).
    """
    rows = [(int(w), h, a) for w, h, a in (schedule[["Week", "Home", "Away"]].itertuples(index=False, name=None) if hasattr(schedule, "itertuples") else schedule)]
    by_week: Dict[int, list] = {}
    for w, h, a in rows:
        by_week.setdefault(w, []).append((h, a))
    now = game_days(year, week, by_week.get(week, []))
    out = {}
    for team, day in now.items():
        gap, prev_w = 0, week - 1
        while prev_w >= 1 and team not in {t for g in by_week.get(prev_w, []) for t in g}:
            gap, prev_w = gap + 1, prev_w - 1
        if prev_w < 1:
            out[team] = 7.0                                            # premier match de la saison : rien avant
            continue
        before = game_days(year, prev_w, by_week[prev_w])[team]
        out[team] = float(7 * (week - prev_w) + day - before)
    return out
