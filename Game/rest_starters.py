"""Repos des titulaires en fin de saison régulière : une équipe déjà qualifiée (ou assurée du bye) ménage ses joueurs.
Jamais en playoffs. Le calcul est prudent : en cas d'égalité possible, l'équipe est considérée comme non qualifiée."""
import zlib

import numpy as np
import pandas as pd

PLAYOFF_SPOTS = 7                    # équipes qualifiées par conférence
LAST_WEEKS = 3                       # le repos ne concerne que les dernières semaines
REST_BYE = {0: 0.75, 1: 0.50, 2: 0.25}          # selon le nombre de semaines restantes après celle-ci : bye assuré
REST_PLAYOFF = {0: 0.30, 1: 0.15, 2: 0.0}       # qualifiée seulement
WEAR_REST_BONUS, WEAR_REST_FROM = 1.3, 50.0     # un joueur très usé a plus de chances d'être ménagé
NEVER_REST = {"K", "P", "LS"}
AGGRESSIVENESS_SPAN = 0.5                        # coach prudent (aggressiveness 0) : +50 % de repos ; agressif (1) : -50 %


def wins_table(results, teams):
    """{équipe: victoires} (égalité = 0,5) d'après season_results (Home, Away, Home_Score, Away_Score)."""
    w = {t: 0.0 for t in teams}
    for r in results.itertuples():
        if r.Home_Score > r.Away_Score:
            w[r.Home] = w.get(r.Home, 0.0) + 1
        elif r.Home_Score < r.Away_Score:
            w[r.Away] = w.get(r.Away, 0.0) + 1
        else:
            w[r.Home] = w.get(r.Home, 0.0) + 0.5
            w[r.Away] = w.get(r.Away, 0.0) + 0.5
    return w


def clinch_status(results, sched, conferences, week):
    """{équipe: 'bye' | 'playoff' | None} avant la semaine `week` (non encore jouée).
    bye : aucune autre équipe de la conférence ne peut atteindre ses victoires actuelles ;
    playoff : au plus PLAYOFF_SPOTS-1 autres équipes peuvent l'atteindre."""
    teams = list(conferences)
    wins = wins_table(results, teams)
    left = {t: 0 for t in teams}
    for r in sched[sched["Week"] >= week].itertuples():
        left[r.Home] = left.get(r.Home, 0) + 1
        left[r.Away] = left.get(r.Away, 0) + 1
    top = {t: wins[t] + left[t] for t in teams}
    out = {}
    for t in teams:
        others = [top[o] for o in teams if o != t and conferences[o] == conferences[t]]
        reach = sum(1 for v in others if v >= wins[t])
        out[t] = "bye" if reach == 0 else ("playoff" if reach <= PLAYOFF_SPOTS - 2 else None)
    return out


def rest_probability(status, weeks_after, aggressiveness=0.5):
    """Part des titulaires ménagés : table selon le statut et la semaine, modulée par le head coach : aggressiveness 0-1 (un coach agressif ménage moins ses joueurs)."""
    if status is None or weeks_after >= LAST_WEEKS:
        return 0.0
    base = (REST_BYE if status == "bye" else REST_PLAYOFF).get(weeks_after, 0.0)
    return float(np.clip(base * (1 - AGGRESSIVENESS_SPAN * 2 * (aggressiveness - 0.5)), 0.0, 0.95))


def plan(year, week, last_week, statuses, starters, wear=None, aggressiveness=None, skip_teams=()):
    """Ensemble de player_id ménagés cette semaine. starters : DataFrame (player_id, team_name, position)."""
    rested = set()
    weeks_after = last_week - week
    if weeks_after >= LAST_WEEKS:
        return rested
    wear = wear or {}
    for team, grp in starters.groupby("team_name"):
        if team in skip_teams:
            continue
        p = rest_probability(statuses.get(team), weeks_after, (aggressiveness or {}).get(team, 0.5))
        if p <= 0:
            continue
        rng = np.random.default_rng(zlib.crc32(f"rest-{year}-{week}-{team}".encode()))
        for pid, pos in zip(grp["player_id"], grp["position"]):
            if pos in NEVER_REST:
                continue
            q = p * (WEAR_REST_BONUS if wear.get(pid, 0.0) >= WEAR_REST_FROM else 1.0)
            if rng.random() < min(q, 0.95):
                rested.add(pid)
    return rested
