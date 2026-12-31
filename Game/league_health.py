"""
Santé de la ligue sur plusieurs saisons : mesures par saison, alertes de dérive, rapport CSV (+ graphique si matplotlib).

    python -m Game.league_health         # simule 25 saisons (DEFAULT_SEASONS) sans interface (long : plusieurs heures) et écrit le rapport
    python -m Game.league_health 5       # nombre de saisons au choix
    --from-preset                        # départ propre : preset « base » (au lieu de l'état de la partie en cours)
    --export-state-at=N                  # l'export d'état (ci-dessous) s'arrête à la saison N
    --no-export                          # pas d'export d'état
    --cycle                              # procédure complète : pool du preset -> draft initiale (picks remis à tous) -> simulation -> rebase du preset (picks échangés gardés)
    --cold-playbook                      # départ à froid : tous les joueurs à 0 sur tous les jeux (attaque et défense) ; le rebase du cycle garde ensuite la connaissance acquise
                                         # (implicite avec --cycle ; --warm-playbook garde au contraire la connaissance du preset)
    --report-dir=NOM                     # écrit le rapport dans Game/reports/NOM (pour lancer deux runs en parallèle)
    --leagues=N                          # N ligues indépendantes en même temps, une par groupe de coeurs, et un rapport commun (Game/health_leagues.py)

Par défaut, l'état de la ligue est exporté à la fin de chaque saison dans Game/reports/etat_exporte (dossier remplacé à chaque saison) :
un run peut être coupé à tout moment puis rebasé (python -m Game.make_base Game/reports/etat_exporte --start-year=2026).

Dérive avec les années (à partir de 8 saisons) : début du run contre fin du run, pour chaque attribut de chaque poste et pour les stats de match, dans
Game/reports/drift.txt et ratings_history.csv, avec une alerte dans league_health.txt au-delà des limites (Game/health_drift.py).

Les mesures et les seuils sont purs (testés dans Tests/test_league_health.py) ; la simulation passe par Game/headless.py.
Mesures par saison :
  parité       écart-type des victoires, victoires de la meilleure équipe, champion, nombre de champions distincts récents
  plafond      masse salariale moyenne / plafond, équipes au-dessus du plafond
  âge          âge moyen des titulaires, part des joueurs de 33 ans et plus
  qualité      note moyenne des titulaires, 95e percentile des notes
  picks        part maximale du capital de picks détenue par une équipe, indice de Gini
  scoring      points par équipe et par match, yards à la passe du meilleur QB
"""
import os
import sys
import time

import numpy as np
import json
import pandas as pd

REPORT_DIR = "Game/reports"
STARTERS = {"QB": 1, "RB": 2, "WR": 3, "TE": 2, "OL": 5, "DL": 4, "LB": 3, "CB": 3, "S": 2, "K": 1, "P": 1}

# Seuils d'alerte (valeurs réalistes pour la NFL : écart-type des victoires ~3, âge des titulaires ~26-28...)
THRESHOLDS = {
    "wins_std": (2.0, 4.0),                # parité : ni trop plate, ni trop inégale
    "champions_last5": (3, None),          # au moins 3 champions différents sur 5 saisons
    "payroll_ratio": (0.85, 1.08),         # masse salariale moyenne / plafond
    "teams_over_cap": (None, 6),
    "starter_age": (25.0, 29.0),
    "share_33_plus": (None, 0.08),
    "starter_grade_drift": (-2.5, 2.5),    # variation de la note moyenne des titulaires par rapport à la 1re saison
    # capital de picks = valeur des picks des 3 prochaines drafts. Équilibre parfait : 3,1 % par équipe (1/32) ; en NFL, l'équipe la mieux dotée tourne autour de 5-6 %
    # (deux ou trois 1ers tours en plus), au-delà de 9 % c'est une dynastie de picks (le plafond d'acquisition des IA est 8 %, plus un peu d'appréciation des picks) ;
    # pas de plancher : des picks répartis presque à égalité conviennent. Gini : ~0,10-0,25 en NFL ; 0 = égalité parfaite.
    "pick_share_max": (None, 0.09), "pick_gini": (None, 0.30),
    "picks_min": (14, None),               # nombre de picks de l'équipe la moins dotée sur 3 saisons (NFL : le minimum actuel est 16 ; seuil dur du marché : 14)
    "points_per_team": (17.0, 29.0),
    "coach_top_turnover": (0.15, None),     # part des 20 meilleurs head coachs / coordinateurs qui changent d'équipe (ou quittent) d'une saison à l'autre ; NFL : ~25 %
    "coach_tenure": (None, 5.5),            # ancienneté moyenne des 20 meilleurs (saisons dans la même équipe) : trop haut = un staff figé
    "staff_autocorr": (None, 0.80),         # corrélation de la note du staff (HC + OC + DC) d'une équipe d'une saison à la suivante
    "coach_wins_corr": (None, 0.55),        # corrélation note du staff / victoires : trop haut = les coachs décident tout
    # ancienneté des titulaires en poste (saisons consécutives dans le même poste de la même équipe), mesurée à partir de la 10e saison (avant, l'historique est trop court) ;
    # NFL : un head coach en poste a en moyenne ~4,5 ans d'ancienneté (le plus ancien : 20 ans et plus), un coordinateur ~2,5 ans (rares à 10 ans et plus)
    "hc_tenure": (2.5, 7.0), "coord_tenure": (1.5, 4.5), "hc_tenure_median": (2.0, 5.0), "coord_tenure_median": (1.0, 3.5),                # pas de plafond sur le plus long mandat (Belichick est resté plus de 20 ans)
    # renouvellement du talent : part des titulaires d'une saison qui sont encore titulaires de la même équipe la saison suivante (NFL : environ 60 à 65 %)
    "starter_retention": (0.45, 0.78),
    # repos des titulaires (semaines 16-18) : part des titulaires ménagés par des équipes déjà qualifiées ; nul = la règle ne sert jamais, trop haut = les équipes se couchent
    "rested_share": (0.01, 0.15),
    "ai_building_per_team": (0.3, 6.0),      # team buildings organisés par les staffs IA : par équipe et par saison (jamais = pas de contrepoids au moral ; trop = vestiaires toujours en crise)
    "rested_win_pct": (0.20, 0.65),          # victoires des équipes la semaine où elles ménagent au moins 5 titulaires : elles perdent plus, mais ne s'effondrent pas
    "buyers_win_now_share": (0.30, 0.90),    # les équipes win now achètent des joueurs avec des picks (leur part des acheteurs ne doit être ni négligeable ni exclusive)
    "sellers_rebuild_share": (0.25, 0.90),   # ... et les équipes en reconstruction vendent leurs vétérans
    # Hall of Fame (Game/hall_of_fame.py), mesuré à partir de la 15e saison : membres par saison écoulée (NFL : 5 à 8 par an ; ici une classe de 4 au plus), poids du poste le plus représenté, postes représentés
    "hof_per_year": (0.5, 4.0), "hof_max_position_share": (None, 0.40), "hof_positions": (8, None),
    # Hall of Famers par tour de draft, en % des membres entrés par une draft de la partie, à partir de 40 membres (propositions, à caler sur la NFL)
    # records de la ligue tombés par saison (saison, carrière, match), et paliers dont toute la ligue parle, en moyenne à partir de la 11e saison (Game/record_watch.py)
    "records_league": (0.3, 3.0), "records_marks": (1.0, 12.0),
    "hof_r1": (35.0, 60.0), "hof_r1_3": (65.0, None), "hof_late": (8.0, 30.0),
    "age_rb_starters": (23.5, 27.5), "age_qb_starters": (25.0, 32.0),      # âge moyen des titulaires RB (NFL ~25,5) et QB (NFL ~29 ; borne basse large : première mesure, à resserrer)
    "partial_wins_qb": (0.08, 0.80),         # le QB doit compter dans les victoires, à effectif égal : corrélation partielle note du QB / victoires en retirant l'effet de la note des autres titulaires
                                             # (la corrélation brute est faussée : les équipes qui paient un grand QB ont un effectif moins bon, -0,3 entre les deux, ce qui la ramène vers 0)
    "ol_dl_gap": (-3.5, 1.0),               # rush des DL titulaires moins blocage des OL titulaires (points) : le taux de sacks y est très sensible (+1,7 -> +45 % de sacks) ; la ligne d'attaque ne doit pas décrocher
    "sacks_per_team_game": (1.9, 3.1),       # NFL ~2,4
    "sacks_top10": (9.0, 18.0),              # moyenne des 10 meilleurs sackers de la saison (NFL ~12-17)
    "win_autocorr": (None, 0.42),          # corrélation des victoires d'une saison à la suivante (NFL ~0,3-0,35) : trop haut = les mêmes équipes restent en haut
    # statistiques individuelles (records NFL : 1 964 yds réception, 2 105 yds course, 149 réceptions, 5 477 yds passe, 55 TD passe, 22,5 sacks)
    "stat_max_rec_yds": (None, 2100), "stat_max_rec": (None, 150), "stat_max_targets": (None, 220), "stat_max_rush_yds": (None, 2300),
    "stat_max_pass_yds": (None, 5700), "stat_max_pass_td": (None, 58), "stat_max_sacks": (None, 24), "stat_max_ints": (None, 14),
    "stat_max_target_share": (None, 0.40), "stat_rec_vs_pass_yds": (0.97, 1.03),
}


def gini(values):
    v = np.sort(np.asarray(values, dtype=float))
    if len(v) == 0 or v.sum() == 0:
        return 0.0
    n = len(v)
    return float((2 * np.arange(1, n + 1) - n - 1).dot(v) / (n * v.sum()))


def _starters(players):
    p = players.sort_values("grade", ascending=False).copy()
    p["rank"] = p.groupby(["team", "position"]).cumcount()
    return p[p["rank"] < p["position"].map(STARTERS).fillna(1)]


def player_stat_metrics(per_game):
    """
    Mesures sur les statistiques individuelles d'une saison (DataFrame une ligne par joueur et par match : player_id, team, colonnes de comptage).
    Records de la ligue, nombre de joueurs au-delà de seuils réalistes, part de cibles du premier receveur et cohérence réceptions / passes.
    """
    if per_game is None or len(per_game) == 0:
        return {}
    cols = [c for c in ("pass_att", "pass_cmp", "pass_yds", "pass_td", "rush_att", "rush_yds", "rush_td", "targets", "rec", "rec_yds", "rec_td",
                        "tackles", "sacks", "ints", "int_thrown") if c in per_game.columns]
    tot = per_game.groupby("player_id")[cols].sum()
    for missing in ("targets", "rec", "rec_yds", "rec_td", "rush_yds", "rush_td", "pass_yds", "pass_td"):         # colonne absente : zéro
        if missing not in tot.columns:
            tot[missing] = 0.0
    out = {"stat_max_rec_yds": float(tot["rec_yds"].max()), "stat_rec_yds_p5": float(tot["rec_yds"].nlargest(5).iloc[-1]),
           "stat_n_rec_1500": int((tot["rec_yds"] >= 1500).sum()), "stat_max_rec": float(tot["rec"].max()),
           "stat_max_targets": float(tot["targets"].max()), "stat_max_rush_yds": float(tot["rush_yds"].max()),
           "stat_n_rush_1500": int((tot["rush_yds"] >= 1500).sum()), "stat_max_pass_yds": float(tot["pass_yds"].max()),
           "stat_max_pass_td": float(tot["pass_td"].max()), "stat_max_rec_td": float(tot["rec_td"].max()),
           "stat_max_rush_td": float(tot["rush_td"].max())}
    for key, col in (("stat_max_sacks", "sacks"), ("stat_max_ints", "ints"), ("stat_max_tackles", "tackles")):
        if col in tot:
            out[key] = float(tot[col].max())
    if "sacks" in tot:
        out["sacks_top10"] = float(tot["sacks"].nlargest(10).mean())
    if "team" in per_game.columns and "targets" in per_game.columns:      # part des cibles de son équipe prise par un seul receveur
        team_of = per_game.drop_duplicates("player_id").set_index("player_id")["team"]
        team_targets = per_game.groupby("team")["targets"].sum()
        share = tot["targets"] / tot.index.map(team_of).map(team_targets).values.clip(1)
        out["stat_max_target_share"] = float(share.max())
    total_pass = float(tot["pass_yds"].sum())
    out["stat_rec_vs_pass_yds"] = float(tot["rec_yds"].sum() / total_pass) if total_pass else None
    return out


def rested_win_pct(year, results, min_rested=5):
    """Part de victoires des équipes la semaine où elles ménagent au moins `min_rested` titulaires (None sans repos). Les semaines sont lues dans Games/{year}/rested.csv ;
    results : season_results (une ligne par match, dans l'ordre des semaines)."""
    path = f"Games/{year}/rested.csv"
    sched_path = f"Games/{year}/schedule.csv"
    if not os.path.exists(path) or not os.path.exists(sched_path) or not len(results):
        return None
    rested = pd.read_csv(path).groupby(["Week", "Team"]).size()
    rested = rested[rested >= min_rested]
    if not len(rested):
        return None
    sched = pd.read_csv(sched_path).sort_values(["Week", "GameId"]).reset_index(drop=True)
    games = sched.iloc[:len(results)].assign(Home_Score=results["Home_Score"].values, Away_Score=results["Away_Score"].values)
    outcome = {}
    for g in games.itertuples():
        outcome[(g.Week, g.Home)] = 1.0 if g.Home_Score > g.Away_Score else (0.5 if g.Home_Score == g.Away_Score else 0.0)
        outcome[(g.Week, g.Away)] = 1.0 if g.Away_Score > g.Home_Score else (0.5 if g.Home_Score == g.Away_Score else 0.0)
    vals = [outcome[k] for k in rested.index if k in outcome]
    return float(np.mean(vals)) if vals else None


def line_gap(starters, ratings_path="Players/all_players_ratings.csv"):
    """Équilibre des lignes : rush moyen des DL titulaires (technique .55 / force .45) moins blocage moyen des OL titulaires (appui / force), en points. None si les notes manquent."""
    if not os.path.exists(ratings_path):
        return None
    cols = ["player_id", "pass_rush_technique", "pass_rush_strength", "pass_block_footwork", "pass_block_strenght"]
    r = pd.read_csv(ratings_path, usecols=lambda c: c in cols).drop_duplicates("player_id").set_index("player_id")
    if not set(cols[1:]) <= set(r.columns):
        return None
    ids = lambda pos: starters.loc[starters["position"] == pos, "player_id"]           # noqa: E731
    dl, ol = r.reindex(ids("DL")), r.reindex(ids("OL"))
    rush = (0.55 * dl["pass_rush_technique"] + 0.45 * dl["pass_rush_strength"]).mean()
    block = (0.5 * ol["pass_block_footwork"] + 0.5 * ol["pass_block_strenght"]).mean()
    return None if pd.isna(rush) or pd.isna(block) else float(rush - block)


def cap_carry():
    """{index d'équipe: report de plafond de la saison} (Game/core.py) : une équipe qui dépense ses économies n'est pas au-dessus de son plafond."""
    from Game import core
    try:
        with core.use_save_path("Game/headless_save.json"):
            carry = core.load_save().get("cap_carry") or {}
    except (OSError, ValueError):
        return {}
    return {i: float(carry.get(t, 0.0)) for i, t in enumerate(core.teams_info()["Team"])}


def season_metrics(year, standings, champion, roster, contracts, capital, cap, points_per_team=None, top_qb_yards=None, player_stats=None, carry=None):
    """
    Mesures d'une saison terminée.
    standings : Team, Wins ; roster : player_id, team (index), position, grade, age ; contracts : Team (index), Offer ;
    capital : Owner, Value (picks futurs) ; cap : plafond de l'année.
    """
    wins = standings["Wins"].astype(float)
    payroll = contracts.groupby("Team")["Offer"].sum()
    starters = _starters(roster)
    shares = capital.groupby("Owner")["Value"].sum()
    shares = shares / shares.sum() if shares.sum() else shares
    counts = capital.groupby("Owner").size()
    if "Team" in capital.columns:
        counts = counts.reindex(sorted(capital["Team"].unique()), fill_value=0)       # nombre de picks par équipe (3 ans à venir)
    rested_path = f"Games/{year}/rested.csv"
    if os.path.exists(rested_path):
        rested_share = len(pd.read_csv(rested_path)) / max(1, 3 * len(starters))
    else:
        rested_share = 0.0 if os.path.exists(f"Games/{year}/season_results.csv") else None      # saison simulée sans aucun repos, ou pas de données
    return {
        "year": year, "rested_share": rested_share, "wins_std": float(wins.std(ddof=0)), "best_wins": int(wins.max()), "champion": champion,
        "payroll_ratio": float(payroll.mean() / cap), "teams_over_cap": int((payroll > cap + payroll.index.map(lambda i: float((carry or {}).get(i, 0.0)))).sum()),
        "starter_age": float(starters["age"].mean()),
        "age_rb_starters": float(starters.loc[starters["position"] == "RB", "age"].mean()), "age_qb_starters": float(starters.loc[starters["position"] == "QB", "age"].mean()), "share_33_plus": float((roster["age"] >= 33).mean()),
        "ol_dl_gap": line_gap(starters), "grade_ol_starters": float(starters.loc[starters["position"] == "OL", "grade"].mean()), "grade_dl_starters": float(starters.loc[starters["position"] == "DL", "grade"].mean()), "starter_grade": float(starters["grade"].mean()), "grade_p95": float(roster["grade"].quantile(0.95)),
        "pick_share_max": float(shares.max()) if len(shares) else 0.0, "pick_gini": gini(shares.values),
        "pick_top_team": str(shares.idxmax()) if len(shares) else "",
        "pick_own_share": float((capital["Team"] == capital["Owner"]).mean()) if "Team" in capital.columns and len(capital) else None,
        "picks_min": int(counts.min()), "picks_min_team": str(counts.idxmin()), "picks_max": int(counts.max()), "picks_max_team": str(counts.idxmax()),
        "points_per_team": points_per_team, "top_qb_yards": top_qb_yards,
        "starters_json": json.dumps({str(t): sorted(map(str, g["player_id"])) for t, g in starters.groupby("team")}),
        "team_wins": json.dumps({str(t): float(w) for t, w in zip(standings["Team"], wins)}),
        **player_stat_metrics(player_stats),
    }


STAFF_ROLES = ("HC", "OC", "DC")
TOP_COACHES = 20


def staff_ratings(coaches, tc):
    """({équipe: note moyenne HC / OC / DC}, {coach_id: (équipe, rôle, note)} pour les rôles HC / OC / DC) à partir de coaches.csv et team_coaches.csv."""
    from Coaches import coach_model as M
    by_id = coaches.set_index("coach_id")
    rows = {}
    for _, r in tc[tc["Position"].isin(STAFF_ROLES)].iterrows():
        if r["Coach"] not in by_id.index:
            continue
        c = by_id.loc[r["Coach"]]
        sec = c["secondary position"] if isinstance(c["secondary position"], str) else ""
        rows[r["Coach"]] = (r["Team"], r["Position"], float(M.fit_rating(c, r["Position"], c["position"], sec)))
    team = {}
    for team_name, _, rating in rows.values():
        team.setdefault(team_name, []).append(rating)
    return {t: float(np.mean(v)) for t, v in team.items()}, rows


def coach_metrics():
    """Mesures du marché des coachs (saison terminée) : instantané JSON des postes HC / OC / DC (coach_id: [équipe, rôle, note]) et note du staff par équipe."""
    if not (os.path.exists("Coaches/coaches.csv") and os.path.exists("Coaches/team_coaches.csv")):
        return {}
    team, rows = staff_ratings(pd.read_csv("Coaches/coaches.csv"), pd.read_csv("Coaches/team_coaches.csv"))
    return {"staff_json": json.dumps({k: [v[0], v[1], round(v[2], 1)] for k, v in rows.items()}),
            "staff_team_json": json.dumps({t: round(v, 2) for t, v in team.items()})}


def coach_rotation(history, last=5):
    """
    Rotation des coachs à partir de l'historique : (renouvellement des 20 meilleurs, ancienneté moyenne des 20 meilleurs en saisons,
    persistance de la note du staff, corrélation note du staff / victoires). None quand les données manquent.
    """
    if "staff_json" not in history:
        return None, None, None, None
    snaps = [json.loads(v) for v in history["staff_json"].dropna() if isinstance(v, str)]
    if len(snaps) < 2:
        return None, None, None, None
    turnover = []
    for a, b in zip(snaps[:-1], snaps[1:]):
        top = sorted(a, key=lambda k: -a[k][2])[:TOP_COACHES]
        turnover.append(float(np.mean([not (k in b and b[k][0] == a[k][0]) for k in top])))
    top = sorted(snaps[-1], key=lambda k: -snaps[-1][k][2])[:TOP_COACHES]
    tenure = []
    for k in top:
        n, team = 0, snaps[-1][k][0]
        for snap in reversed(snaps):
            if k in snap and snap[k][0] == team:
                n += 1
            else:
                break
        tenure.append(n)
    teams = [json.loads(v) for v in history["staff_team_json"].dropna() if isinstance(v, str)] if "staff_team_json" in history else []
    wins = [json.loads(v) for v in history["team_wins"].dropna() if isinstance(v, str)] if "team_wins" in history else []
    persistence = []
    for a, b in zip(teams[:-1], teams[1:]):
        common = sorted(set(a) & set(b))
        if len(common) > 3:
            persistence.append(float(np.corrcoef([a[t] for t in common], [b[t] for t in common])[0, 1]))
    link = []
    for t, w in zip(teams, wins):
        common = sorted(set(t) & set(w))
        if len(common) > 3:
            link.append(float(np.corrcoef([t[x] for x in common], [w[x] for x in common])[0, 1]))
    mean = lambda v: float(np.mean(v[-last:])) if v else None            # noqa: E731
    return mean(turnover), float(np.mean(tenure)) if tenure else None, mean(persistence), mean(link)


def hall_of_fame_wait():
    from Game import hall_of_fame
    return hall_of_fame.WAIT_YEARS


def post_tenures(history):
    """{rôle: [ancienneté en saisons des titulaires actuels]} pour HC / OC / DC : saisons consécutives dans le même poste de la même équipe (jusqu'à la dernière saison de l'historique)."""
    if "staff_json" not in history:
        return {}
    snaps = [json.loads(v) for v in history["staff_json"].dropna() if isinstance(v, str)]
    if not snaps:
        return {}
    out = {}
    for cid, (team, role, _) in snaps[-1].items():
        n = 0
        for snap in reversed(snaps):
            if cid in snap and snap[cid][0] == team and snap[cid][1] == role:
                n += 1
            else:
                break
        out.setdefault(role, []).append(n)
    return out


def tenure_summary(history):
    """(ancienneté moyenne des head coachs, des coordinateurs OC / DC, la plus longue) ; None sans données."""
    t = post_tenures(history)
    coords = t.get("OC", []) + t.get("DC", [])
    return (float(np.mean(t["HC"])) if t.get("HC") else None, float(np.mean(coords)) if coords else None,
            max((max(v) for v in t.values() if v), default=None))


def tenure_medians(history):
    """(médiane de l'ancienneté des head coachs, médiane de celle des coordinateurs OC / DC) ; None sans données. La moyenne est tirée par quelques mandats très longs."""
    t = post_tenures(history)
    coords = t.get("OC", []) + t.get("DC", [])
    return (float(np.median(t["HC"])) if t.get("HC") else None, float(np.median(coords)) if coords else None)


def starter_retention(history, last=5):
    """Part des titulaires de la saison t encore titulaires de la même équipe en t+1, moyenne des `last` dernières paires (None sans données)."""
    if "starters_json" not in history:
        return None
    snaps = [json.loads(v) for v in history["starters_json"].dropna() if isinstance(v, str)]
    vals = []
    for a, b in zip(snaps[:-1], snaps[1:]):
        kept = total = 0
        for team, ids in a.items():
            total += len(ids)
            kept += len(set(ids) & set(b.get(team, ())))
        if total:
            vals.append(kept / total)
    return float(np.mean(vals[-last:])) if vals else None


def win_autocorr(history, last=5):
    """Corrélation des victoires d'une équipe entre deux saisons consécutives, moyenne des `last` dernières paires (None sans historique)."""
    if "team_wins" not in history:
        return None
    seasons = [json.loads(v) for v in history["team_wins"].dropna() if isinstance(v, str)]
    vals = []
    for a, b in zip(seasons[:-1], seasons[1:]):
        teams = sorted(set(a) & set(b))
        if len(teams) > 3:
            vals.append(float(np.corrcoef([a[t] for t in teams], [b[t] for t in teams])[0, 1]))
    return float(np.mean(vals[-last:])) if vals else None


def alerts(history, ratings=None):
    """
    Liste d'alertes (texte) à partir de l'historique des mesures (DataFrame, une ligne par saison, ordre chronologique).
    Ne regarde que la dernière saison, sauf pour les tendances (champions récents, dérive de la note des titulaires, dérives de Game/health_drift.py).
    `ratings` : historique des notes par poste et par attribut (health_drift.collect), facultatif.
    """
    if len(history) == 0:
        return []
    last = history.iloc[-1]
    out = []

    def check(key, value, label):
        lo, hi = THRESHOLDS[key]
        if value is None or (isinstance(value, float) and np.isnan(value)):
            return
        if lo is not None and value < lo:
            out.append(f"{label} too low: {value:.2f} (minimum {lo})")
        if hi is not None and value > hi:
            out.append(f"{label} too high: {value:.2f} (maximum {hi})")

    check("wins_std", float(last["wins_std"]), "Standard deviation of wins")
    ac = win_autocorr(history)
    if ac is not None:
        check("win_autocorr", ac, "Win persistence (year-to-year autocorrelation, mean of the last 5 seasons)")
    for key, label in (("rested_win_pct", "Win rate of teams resting starters"), ("sacks_per_team_game", "Sacks per team and game"),
                       ("sacks_top10", "Average of the 10 best sackers"), ("ol_dl_gap", "DL rush minus OL pass block (starters)"),
                       ("buyers_win_now_share", "Share of player purchases made by win-now teams"), ("sellers_rebuild_share", "Share of player sales made by rebuilding teams"),
                       ("age_rb_starters", "Average age of RB starters"), ("age_qb_starters", "Average age of QB starters"),
                       ("partial_wins_qb", "Partial correlation QB rating / wins (other starters held constant)")):
        if key in history and history[key].notna().any():
            check(key, float(history[key].dropna().tail(5).mean()), label + " (mean of the last 5 seasons)")
    if "ai_building_per_team" in history and history["ai_building_per_team"].notna().any():
        check("ai_building_per_team", float(history["ai_building_per_team"].dropna().tail(5).mean()), "AI team buildings per team and season (mean of the last 5 seasons)")
    if "rested_share" in history and history["rested_share"].notna().any():
        check("rested_share", float(history["rested_share"].dropna().tail(5).mean()), "Starters rested in the last 3 weeks (share, mean of the last 5 seasons)")
    check("starter_retention", starter_retention(history), "Starter retention (same team, next season)")
    turnover, tenure, persistence, link = coach_rotation(history)
    check("coach_top_turnover", turnover, "Turnover of the 20 best head coaches / coordinators (mean of the last 5 seasons)")
    check("coach_tenure", tenure, "Average tenure of the 20 best head coaches / coordinators (seasons)")
    check("staff_autocorr", persistence, "Staff quality persistence (year-to-year autocorrelation)")
    check("coach_wins_corr", link, "Staff rating / wins correlation")
    if len(history) >= 10:
        hc_t, coord_t, max_t = tenure_summary(history)
        check("hc_tenure", hc_t, "Average tenure of head coaches in post (seasons)")
        check("coord_tenure", coord_t, "Average tenure of coordinators in post (seasons)")
        hc_m, coord_m = tenure_medians(history)
        check("hc_tenure_median", hc_m, "Median tenure of head coaches in post (seasons)")
        check("coord_tenure_median", coord_m, "Median tenure of coordinators in post (seasons)")
    if len(history) >= 15 and "hof_members" in history and history["hof_members"].notna().any():
        last_hof = history.dropna(subset=["hof_members"]).iloc[-1]
        check("hof_per_year", float(last_hof["hof_members"]) / max(1, len(history) - hall_of_fame_wait()), "Hall of Fame members per season elapsed since the first election")
        if last_hof["hof_members"] >= 10:
            check("hof_max_position_share", float(last_hof["hof_max_position_share"]), "Share of the most represented position among Hall of Fame members")
            check("hof_positions", int(last_hof["hof_positions"]), "Positions represented in the Hall of Fame")
    if "hof_drafted" in history and history["hof_drafted"].notna().any() and float(history["hof_drafted"].dropna().iloc[-1]) >= HOF_MEASURED:
        by_round = history.dropna(subset=["hof_drafted"]).iloc[-1]
        for key, label in (("hof_r1", "Hall of Famers drafted in round 1 (%)"), ("hof_r1_3", "Hall of Famers drafted in rounds 1 to 3 (%)"), ("hof_late", "Hall of Famers from rounds 4 to 7 or undrafted (%)")):
            check(key, float(by_round[key]), label)
    if len(history) > RECORDS_FROM and "records_league" in history:
        for key, label in (("records_league", "League records broken per season, after ten seasons"), ("records_marks", "Major milestones reached per season, after ten seasons")):
            check(key, float(history[key].iloc[RECORDS_FROM:].mean()), label)
    check("payroll_ratio", float(last["payroll_ratio"]), "Payroll / Salary Cap")
    check("teams_over_cap", int(last["teams_over_cap"]), "Teams over the cap")
    check("starter_age", float(last["starter_age"]), "Average Starter Age")
    check("share_33_plus", float(last["share_33_plus"]), "Share of 33 and over")
    check("pick_share_max", float(last["pick_share_max"]), "Max pick capital")
    check("pick_gini", float(last["pick_gini"]), "Pick capital imbalance (Gini)")
    for col, label in (("pick_top_team", "richest pick capital"), ("picks_max_team", "most picks"), ("picks_min_team", "fewest picks")):
        if col in history.columns and len(history) >= 3:
            recent = list(history[col].tail(5))
            run = 1
            while run < len(recent) and recent[-1 - run] == recent[-1]:
                run += 1
            if run >= 3:
                out.append(f"Pick rotation: {recent[-1]} is the team with the {label} for {run} seasons in a row")
    if "picks_min" in history and history["picks_min"].notna().any():
        check("picks_min", float(history["picks_min"].min()), "Fewest picks held by a team over 3 seasons")
    if "points_per_team" in history and history["points_per_team"].notna().any():
        check("points_per_team", float(last["points_per_team"]), "Points per team")
    for key, label in (("stat_max_rec_yds", "Best receiver's receiving yards"), ("stat_max_rec", "Top receiver's receptions"),
                       ("stat_max_targets", "Top primary receiver targets"), ("stat_max_rush_yds", "Best running back rushing yards"),
                       ("stat_max_pass_yds", "Top QB's passing yards"), ("stat_max_pass_td", "QB's passing TD"),
                       ("stat_max_sacks", "Best defender sacks"), ("stat_max_ints", "Best defensive player interceptions"),
                       ("stat_max_target_share", "Share of targets from a single receiver"), ("stat_rec_vs_pass_yds", "Receiving yards / passing yards")):
        if key in history and pd.notna(last.get(key)):
            check(key, float(last[key]), label)
    recent = history["champion"].dropna().tail(5)
    if len(recent) >= 5 and recent.nunique() < THRESHOLDS["champions_last5"][0]:
        out.append(f"Dynasty: only {recent.nunique()} different champions in the last 5 seasons ({', '.join(recent)})")
    if len(history) >= 4:
        drift = float(history["starter_grade"].iloc[-1] - history["starter_grade"].iloc[0])
        check("starter_grade_drift", drift, "Starter grade drift since the 1st season")
    from Game import health_checks, health_drift
    return out + health_checks.extra_alerts(history) + health_drift.stat_alerts(history) + health_drift.rating_alerts(ratings, _drift_weights(ratings))


def _drift_weights(ratings):
    from Game import health_drift
    path = "Players/Players_weights.csv"
    return health_drift.position_weights(path) if ratings is not None and os.path.exists(path) else None


def _write_atomic(path, text):
    """Écrit via un fichier temporaire puis remplace : un éditeur qui rouvre le rapport pendant l'écriture ne le voit jamais vide ni tronqué."""
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    os.replace(tmp, path)


RUN_ID = time.strftime("%Y%m%d_%H%M%S")            # identifie ce health check : son historique est archivé à part, il n'est plus écrasé par le suivant


def archive_run(history, directory):
    """Garde dans le temps : copie de l'historique du run dans history/ et records absolus de chaque statistique (stat_max_*, tous runs confondus) dans stat_records.csv."""
    if not len(history):
        return
    os.makedirs(os.path.join(directory, "history"), exist_ok=True)
    _write_atomic(os.path.join(directory, "history", f"league_health_{RUN_ID}.csv"), history.to_csv(index=False))
    path = os.path.join(directory, "stat_records.csv")
    records = pd.read_csv(path).set_index("stat") if os.path.exists(path) else pd.DataFrame(columns=["value", "year", "run"]).rename_axis("stat")
    for col in [c for c in history.columns if c.startswith("stat_max_")]:
        values = history[col].dropna()
        if not len(values):
            continue
        best = float(values.max())
        if col not in records.index or best > float(records.loc[col, "value"]):
            records.loc[col] = [best, int(history.loc[values.idxmax(), "year"]), RUN_ID]
    _write_atomic(path, records.reset_index().to_csv(index=False))


def write_report(history, directory=None, ratings=None):
    directory = directory or REPORT_DIR
    os.makedirs(directory, exist_ok=True)
    archive_run(history, directory)
    problems = alerts(history, ratings)
    from Game import health_drift
    health_drift.write(directory, history, ratings, _drift_weights(ratings), _write_atomic, RUN_ID)
    hc_t, coord_t, max_t = tenure_summary(history)
    hc_m, coord_m = tenure_medians(history)
    turnover, _, persistence, link = coach_rotation(history)
    fmt = lambda v: "n/a" if v is None else f"{v:.2f}"                  # noqa: E731
    coach_line = (f"Coaches: HC tenure {fmt(hc_t)} seasons (median {fmt(hc_m)}), coordinator tenure {fmt(coord_t)} (median {fmt(coord_m)}), longest {fmt(max_t)}; top-20 turnover {fmt(turnover)}, "
                  f"staff persistence {fmt(persistence)}, staff/wins correlation {fmt(link)}\n") if hc_t is not None else ""
    retention = starter_retention(history)
    if retention is not None:
        coach_line = coach_line + f"Talent: starter retention {retention:.2f} (same team, next season)\n"
    _write_atomic(os.path.join(directory, "league_health.csv"), history.to_csv(index=False))
    _write_atomic(os.path.join(directory, "league_health.txt"),
                  f"Simulated seasons: {len(history)}\nALERTS:\n" + ("\n".join(f"  - {a}" for a in problems) if problems else "  none") + "\n" + coach_line + "\n"
                  + history.round(3).to_string(index=False))
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, axes = plt.subplots(2, 3, figsize=(13, 6))
        for ax, (col, title) in zip(axes.flat, [("wins_std", "Parity (standard deviation of wins)"), ("payroll_ratio", "Payroll / Salary Cap"),
                                                 ("starter_age", "Average Starter Age"), ("starter_grade", "Average starter grade"),
                                                 ("pick_share_max", "Max pick capital"), ("points_per_team", "Points per team")]):
            ax.plot(history["year"], history[col], marker="o")
            ax.set_title(title, fontsize=10)
            ax.grid(alpha=.3)
        fig.tight_layout()
        fig.savefig(os.path.join(directory, "league_health.png"), dpi=110)
    except Exception:  # noqa: BLE001 - le graphique est facultatif
        pass
    return problems


def starter_lines(players):
    """
    Note du dernier titulaire de chaque poste : 32 équipes x nombre de titulaires du poste (Game/economy.STARTERS : 3 WR, 5 OL, 4 DL...). Avant, la ligne
    était la 32e meilleure note de CHAQUE poste (un seul titulaire par équipe) : seules les vedettes comptaient, donc surtout des 1ers tours.
    """
    from Game import economy
    return players.groupby("position")["grade"].apply(lambda g: g.nlargest(32 * economy.STARTERS.get(g.name, 1)).min())


def rookie_outcomes(players):
    """
    Pépites et flops de la cohorte arrivée il y a 3 saisons (players : position, grade, age, entry_age, entry_grade pour les joueurs sous contrat).
    « Titulaire » = au moins la note du 32e meilleur joueur de son poste. Pépite : joueur du bas de la cohorte à l'entrée (60 % les plus faibles,
    équivalent de la fin de draft) devenu titulaire ; flop : joueur du haut de la cohorte (15 % les plus forts) qui n'est pas titulaire.
    """
    ok = {"entry_grade", "entry_age", "age"} <= set(players.columns)
    df = players.dropna(subset=["entry_grade", "entry_age"]) if ok else players.iloc[0:0]
    cohort = df[(df["age"] - df["entry_age"]) == 3]          # la colonne exp n'est pas tenue à jour : les saisons depuis l'arrivée se déduisent de l'âge
    if len(cohort) < 20:
        return {"gem_rate": None, "bust_rate": None, "cohort_size": int(len(cohort))}
    line = starter_lines(players)
    starter = cohort["grade"] >= cohort["position"].map(line)
    low = cohort["entry_grade"] <= cohort["entry_grade"].quantile(0.60)
    high = cohort["entry_grade"] >= cohort["entry_grade"].quantile(0.85)
    return {"gem_rate": float(starter[low].mean()) if low.any() else None, "bust_rate": float((~starter[high]).mean()) if high.any() else None,
            "cohort_size": int(len(cohort))}


DRAFT_YEAR = {}        # player_id -> année de la saison pendant laquelle il a été drafté
ROUND_OF = {}          # player_id -> tour de draft (drafts classiques seulement)
INITIAL_CLASS = set()  # joueurs issus de la draft initiale à 53 tours : ni drafté « classique » ni non-drafté
# Part des titulaires de la semaine 1 de 2023 selon leur tour de draft (NFL, 22 postes par équipe, hors spécialistes), en %
NFL_ROUND_SHARE = {"r1": 27.6, "r2": 20.3, "r3": 15.2, "r4": 10.9, "r5": 7.4, "r6": 4.7, "r7": 2.6, "udfa": 11.4}


def record_draft_rounds(year=None):
    """Mémorise le tour (et l'année) de draft de la classe qui vient d'être draftée (Draft/draft_recap.csv est écrasé chaque année)."""
    try:
        recap = pd.read_csv("Draft/draft_recap.csv")
    except (FileNotFoundError, pd.errors.EmptyDataError):
        return
    if "round" in recap.columns and "player_id" in recap.columns:
        if recap["round"].max() > 7:
            INITIAL_CLASS.update(recap["player_id"])
        elif len(recap):
            ROUND_OF.update(dict(zip(recap["player_id"], recap["round"].astype(int))))
            if year is not None:
                DRAFT_YEAR.update({pid: year for pid in recap["player_id"]})


def r1_retention(year, signed):
    """
    Part des 1ers tours encore titulaires 3 et 8 saisons après leur draft (r1_starters_3y / r1_starters_8y). Dénominateur = TOUS les 1ers tours de la classe
    (coupés ou partis compris) : un flop coupé compte comme un échec. None tant que la classe n'existe pas ou qu'elle compte moins de 20 joueurs.
    """
    line = starter_lines(signed)
    grades = signed.set_index("player_id")
    out = {}
    for years in (3, 8):
        ids = [pid for pid, r in ROUND_OF.items() if r == 1 and DRAFT_YEAR.get(pid) == year - years]
        if len(ids) < 20:
            out[f"r1_starters_{years}y"] = None
            continue
        kept = grades.reindex(ids).dropna(subset=["grade"])
        ok = kept["grade"] >= kept["position"].map(line)
        out[f"r1_starters_{years}y"] = float(ok.sum() / len(ids))
    return out


# Part des titulaires selon l'expérience (NFL, en %) : rookies, 1 à 3 ans, 4 à 6 ans, 7 ans et plus
NFL_EXP_SHARE = {"exp0": 6.0, "exp1_3": 35.0, "exp4_6": 35.0, "exp7p": 25.0}


def experience_shares(players):
    """Part des titulaires (hors K/P) par années d'expérience (âge - âge d'entrée), en % ; à comparer à NFL_EXP_SHARE."""
    if not {"entry_age", "age"} <= set(players.columns):
        return {k: None for k in NFL_EXP_SHARE}
    line = starter_lines(players)
    st = players[(players["grade"] >= players["position"].map(line)) & ~players["position"].isin(["K", "P", "LS"])].dropna(subset=["entry_age"])
    if len(st) < 50:
        return {k: None for k in NFL_EXP_SHARE}
    exp = st["age"] - st["entry_age"]
    return {"exp0": float((exp <= 0).mean() * 100), "exp1_3": float(exp.between(1, 3).mean() * 100),
            "exp4_6": float(exp.between(4, 6).mean() * 100), "exp7p": float((exp >= 7).mean() * 100)}


def game_starts(year):
    """Titulaires de chaque match de la saison `year` (saison régulière et playoffs) : {(game_id, équipe): [player_id...]}, d'après les joueurs sur le terrain au premier snap de chaque unité (attaque et défense)."""
    import glob
    import json
    out = {}
    for path in glob.glob(f"Games/{year}/GameLogs/*_events.json"):
        gid = os.path.basename(path).split("_")[0]
        with open(path, encoding="utf-8") as f:
            events = json.load(f)
        seen = set()
        for e in events:
            field, sit = e.get("on_field"), e.get("situation")
            if not field or not sit or e.get("type") not in ("run", "pass", "sack"):
                continue
            for side, team in (("offense", sit.get("offense")), ("defense", sit.get("defense"))):
                if team and (team, side) not in seen and field.get(side):
                    seen.add((team, side))
                    out.setdefault((gid, team), []).extend(str(p) for p in field[side])
            if len(seen) == 4:
                break
    return out


def start_metrics(starts, roster, full, status=None, team_names=None):
    """
    Mesures sur les titulaires RÉELS des matchs (qui a commencé chaque match, remplaçants compris quand le titulaire est absent), préfixe gs_ :
    expérience (gs_exp*, % des départs), âge et note moyens, part des départs par un joueur qui n'est pas parmi les titulaires par la note (gs_backup_share),
    disponibilité des titulaires (gs_availability : % des matchs de son équipe commencés par le titulaire ; gs_full_season : % des titulaires présents à 90 % des matchs),
    et ce qui manque à cette disponibilité : gs_loss_injury (estimé : matchs manqués dans la limite des semaines de blessure de la saison) et gs_loss_other (le reste : choix du staff).
    `team_names` : noms des équipes dans l'ordre de Teams/team_info.csv. `status` : état des joueurs (idle_weeks) pour la part de joueurs sans blessure ni suspension (healthy_share, healthy_share_starters).
    """
    keys = ["gs_exp0", "gs_exp1_3", "gs_exp4_6", "gs_exp7p", "gs_age", "gs_grade", "gs_backup_share", "gs_availability", "gs_full_season"]
    if not starts:
        return {k: None for k in keys}
    rows = [(team, pid) for (gid, team), ids in starts.items() for pid in ids]
    df = pd.DataFrame(rows, columns=["team", "player_id"])
    info = full.drop_duplicates("player_id").set_index("player_id")
    cols = [c for c in ("position", "grade", "age", "entry_age") if c in info.columns]
    df = df.join(info[cols], on="player_id")
    df = df[df["position"].notna() & ~df["position"].isin(["K", "P", "LS"])]
    out = {k: None for k in keys}
    if len(df) < 200:
        return out
    if "entry_age" in df.columns:
        exp = (df["age"] - df["entry_age"]).dropna()
        if len(exp):
            out.update({"gs_exp0": float((exp <= 0).mean() * 100), "gs_exp1_3": float(exp.between(1, 3).mean() * 100),
                        "gs_exp4_6": float(exp.between(4, 6).mean() * 100), "gs_exp7p": float((exp >= 7).mean() * 100)})
    out["gs_age"], out["gs_grade"] = float(df["age"].mean()), float(df["grade"].mean())
    nominal = _starters(roster[~roster["position"].isin(["K", "P", "LS"])])
    nominal_ids = set(nominal["player_id"])
    out["gs_backup_share"] = float((~df["player_id"].isin(nominal_ids)).mean() * 100)
    games = pd.Series({t: sum(1 for (g, tt) in starts if tt == t) for t in {t for (_, t) in starts}})
    n_started = df.groupby("player_id").size()
    tm = nominal.set_index("player_id")["team"]
    if team_names is not None:                                           # la table des effectifs désigne l'équipe par son numéro
        tm = tm.map(lambda i: team_names[int(i)] if isinstance(i, (int, float)) or str(i).isdigit() else i)
    avail = (n_started.reindex(tm.index).fillna(0) / tm.map(games).clip(lower=1)).clip(upper=1.0)
    out["gs_availability"], out["gs_full_season"] = float(avail.mean() * 100), float((avail >= 0.9).mean() * 100)
    if status is not None and "idle_weeks" in status.columns:
        idle = status.set_index("player_id")["idle_weeks"].fillna(0)
        team_games = tm.map(games).clip(lower=1)
        missed = (team_games - n_started.reindex(tm.index).fillna(0)).clip(lower=0)
        by_injury = pd.concat([missed, idle.reindex(tm.index).fillna(0)], axis=1).min(axis=1)          # absences expliquées par des semaines de blessure / suspension
        out["gs_loss_injury"] = float((by_injury / team_games).mean() * 100)                              # % des matchs perdus par les titulaires pour blessure
        out["gs_loss_other"] = float(((missed - by_injury) / team_games).mean() * 100)                    # % perdus sans blessure : choix du staff (rôle, maîtrise, moral, jeunes)
        rostered = idle.reindex(roster["player_id"]).dropna()
        out["healthy_share"] = float((rostered == 0).mean() * 100)
        out["healthy_share_starters"] = float((idle.reindex(list(nominal_ids)).dropna() == 0).mean() * 100)
    return out



def round_shares(players):
    """
    Part des titulaires (titulaires de chaque poste selon économie.STARTERS, hors K et P) selon leur origine, en % du total (comme le tableau NFL) : tours 1 à 7 et non-draftés (starters_udfa :
    arrivés par une classe de prospects sans avoir été choisis). Les joueurs de la draft initiale ou plus anciens sont exclus du total.
    """
    line = starter_lines(players)
    st = players[(players["grade"] >= players["position"].map(line)) & ~players["position"].isin(["K", "P", "LS"])]      # le tableau NFL exclut les spécialistes
    rounds = st["player_id"].map(ROUND_OF)
    entered = st["entry_age"].notna() & ~st["player_id"].isin(INITIAL_CLASS) if "entry_age" in st.columns else rounds.notna()
    udfa = entered & rounds.isna()
    total = int(rounds.notna().sum() + udfa.sum())
    keys = [f"starters_r{r}" for r in range(1, 8)] + ["starters_udfa"]
    if total < 50:
        return {k: None for k in keys}
    out = {f"starters_r{r}": float((rounds == r).sum() / total * 100) for r in range(1, 8)}
    out["starters_udfa"] = float(udfa.sum() / total * 100)
    return out


HOF_MEASURED = 40                    # membres entrés en cours de partie à partir desquels la ventilation veut dire quelque chose


def hof_rounds(members, first_season):
    """
    Hall of Famers par tour de draft, en % : 1er tour, tours 1 à 3, tours 4 à 7 et non-draftés. `first_season` : {joueur: première saison jouée}. Seuls comptent les joueurs arrivés
    pendant la partie : tour connu, ou première saison après la première de la ligue (non-drafté). `hof_legends` : part des personnages emblématiques.
    """
    start = min(first_season.values()) if first_season else 0
    ids = [str(p) for p in members["player_id"]] if len(members) else []
    ours = [p for p in ids if p not in INITIAL_CLASS and (p in ROUND_OF or first_season.get(p, start) > start)]
    out = {"hof_drafted": len(ours), "hof_r1": None, "hof_r1_3": None, "hof_late": None, "hof_legends": None}
    if not ours:
        return out
    from Draft import legends
    part = lambda ok: 100.0 * sum(map(ok, ours)) / len(ours)      # noqa: E731
    known = legends.public_class(ours)
    out.update(hof_r1=part(lambda p: ROUND_OF.get(p) == 1), hof_r1_3=part(lambda p: ROUND_OF.get(p, 9) <= 3), hof_late=part(lambda p: ROUND_OF.get(p, 9) >= 4), hof_legends=part(lambda p: p in known))
    return out


def round_shares_real(starts, full):
    """Comme round_shares, mais sur les DÉPARTS RÉELS des matchs (un départ = un joueur au premier snap d'un match, K et P exclus) : mesure aussi les matchs où un remplaçant prend la place du titulaire."""
    keys = [f"starters_r{r}" for r in range(1, 8)] + ["starters_udfa"]
    if not starts:
        return {k: None for k in keys}
    df = pd.DataFrame([(pid,) for ids in starts.values() for pid in ids], columns=["player_id"])
    info = full.drop_duplicates("player_id").set_index("player_id")
    df = df.join(info[[c for c in ("position", "entry_age") if c in info.columns]], on="player_id")
    df = df[df["position"].notna() & ~df["position"].isin(["K", "P", "LS"])]
    rounds = df["player_id"].map(ROUND_OF)
    entered = df["entry_age"].notna() & ~df["player_id"].isin(INITIAL_CLASS) if "entry_age" in df.columns else rounds.notna()
    udfa = entered & rounds.isna()
    total = int(rounds.notna().sum() + udfa.sum())
    if total < 200:
        return {k: None for k in keys}
    out = {f"starters_r{r}": float((rounds == r).sum() / total * 100) for r in range(1, 8)}
    out["starters_udfa"] = float(udfa.sum() / total * 100)
    return out


def strength_metrics(standings, roster):
    """
    Force de chaque équipe cette saison (note du QB titulaire, note moyenne des autres titulaires) et ce qu'elle explique des victoires :
    corrélation victoires / QB, victoires / autres titulaires, et les deux forces JSON par équipe (pour la persistance du talent d'une saison à l'autre).
    """
    names = pd.read_csv("Teams/team_info.csv", sep=";")["Team"].tolist()
    st = _starters(roster)
    st = st.assign(name=st["team"].map(lambda i: names[int(i)] if 0 <= int(i) < len(names) else None))
    qb = st[st["position"] == "QB"].groupby("name")["grade"].max()
    rest = st[st["position"] != "QB"].groupby("name")["grade"].mean()
    wins = standings.set_index("Team")["Wins"].astype(float)
    df = pd.DataFrame({"qb": qb, "rest": rest, "wins": wins}).dropna()
    c = lambda a, b: float(np.corrcoef(df[a], df[b])[0, 1]) if len(df) > 3 and df[a].std() > 0 else None  # noqa: E731
    partial = None
    if len(df) > 5 and df["rest"].std() > 0 and df["qb"].std() > 0:
        res = lambda y: df[y] - np.polyval(np.polyfit(df["rest"], df[y], 1), df["rest"])          # noqa: E731
        partial = float(np.corrcoef(res("wins"), res("qb"))[0, 1])
    return {"corr_wins_qb": c("qb", "wins"), "partial_wins_qb": partial, "corr_wins_starters": c("rest", "wins"),
            "team_strength": json.dumps({t: [round(float(r.qb), 2), round(float(r.rest), 2)] for t, r in df.iterrows()})}


BONUS_STARTERS = {"QB": 1, "RB": 1, "WR": 3, "TE": 1, "OL": 5, "DL": 4, "LB": 3, "CB": 3, "S": 2}


def hidden_bonus_metrics(champion):
    """
    Bonus caché de chaque équipe en fin de saison (coachs + cohésion + moral, en points d'attributs, moyenne des titulaires) :
    « bonus_json » = {équipe: [avant plafond, réellement appliqué]}.
    """
    from FootballEngine import roster
    out = {}
    for team in pd.read_csv("Teams/team_info.csv", sep=";")["Team"]:
        sheet = roster.load_team(team)
        raw = [sheet.staff_bonus(pos) + p.morale_pts for pos, n in BONUS_STARTERS.items() for p in sheet.players.get(pos, [])[:n]]
        if raw:
            cap = roster.HIDDEN_BONUS_CAP
            out[team] = [round(sum(raw) / len(raw), 2), round(sum(max(-cap, min(cap, v)) for v in raw) / len(raw), 2)]
    if not out:
        return {}
    applied = [v[1] for v in out.values()]
    return {"bonus_min": min(applied), "bonus_max": max(applied), "bonus_champion": out.get(champion, [None, None])[1],
            "bonus_champion_uncapped": out.get(champion, [None, None])[0], "bonus_json": json.dumps(out)}


def collect(year):
    """Mesure la saison `year` à partir des fichiers du projet (à appeler après les playoffs, avant l'intersaison)."""
    from Game import economy
    standings = pd.read_csv(f"Games/{year}/season_standings.csv")
    sb = pd.read_csv(f"Games/{year}/super_bowl_result.csv").iloc[0]
    champion = sb["Home"] if sb["Home_Score"] > sb["Away_Score"] else sb["Away"]
    ratings = pd.read_csv("Players/all_players_ratings.csv")[["player_id", "position", "grade", "age"]]
    rt = pd.read_csv("Rosters/roster_table.csv").merge(ratings, left_on="player", right_on="player_id")
    contracts = pd.read_csv("Rosters/contracts.csv")
    capital = pd.read_csv("Rosters/draft_capital.csv")
    results = pd.read_csv(f"Games/{year}/season_results.csv")
    points = float((results["Home_Score"].sum() + results["Away_Score"].sum()) / (2 * len(results))) if len(results) else None
    qb_yards, per_game = None, None
    stats_path = f"Games/{year}/player_stats.csv"
    if os.path.exists(stats_path):
        per_game = pd.read_csv(stats_path)
        qb_yards = float(per_game.groupby("player_id")["pass_yds"].sum().max())
    metrics = season_metrics(year, standings, champion, rt, contracts, capital, economy.salary_cap(year), points, qb_yards, per_game, cap_carry())
    if per_game is not None and "sacks" in per_game.columns and len(results):
        metrics["sacks_per_team_game"] = float(per_game["sacks"].sum() / (2 * len(results)))
    metrics["rested_win_pct"] = rested_win_pct(year, results)
    bpath = f"Games/{year}/ai_building.csv"
    metrics["ai_building_per_team"] = (len(pd.read_csv(bpath)) / 32.0) if os.path.exists(bpath) else 0.0

    metrics.update(strength_metrics(standings, rt))
    metrics.update(coach_metrics())
    metrics.update(hidden_bonus_metrics(champion))
    from Game import health_checks
    metrics.update(health_checks.extra_metrics(year, champion))
    full = pd.read_csv("Players/all_players_ratings.csv")
    signed = full[full["player_id"].isin(rt["player"])]
    metrics.update(rookie_outcomes(signed))
    metrics.update(round_shares(signed))
    metrics.update(r1_retention(year, signed))
    metrics.update({f"starters_{k}": v for k, v in experience_shares(signed).items()})
    status = pd.read_csv("Players/player_status.csv") if os.path.exists("Players/player_status.csv") else None
    team_names = pd.read_csv("Teams/team_info.csv", sep=";")["Team"].tolist()
    starts = game_starts(year)
    metrics.update(start_metrics(starts, rt, full, status, team_names))                # titulaires réels match par match
    real_rounds = round_shares_real(starts, full)
    for k, v in real_rounds.items():                             # starters_r* / starters_udfa = part des départs réels ; l'ancienne mesure (par la note) est gardée en starters_by_grade_*
        metrics[f"starters_by_grade_{k.replace('starters_', '')}"] = metrics.get(k)
        if v is not None:
            metrics[k] = v
    for k in NFL_EXP_SHARE:                                      # starters_exp* = part des DÉPARTS RÉELS par expérience ; l'ancienne mesure (par la note) est gardée en starters_by_grade_exp*
        metrics[f"starters_by_grade_{k}"] = metrics.get(f"starters_{k}")
        if metrics.get(f"gs_{k}") is not None:
            metrics[f"starters_{k}"] = metrics[f"gs_{k}"]
    return metrics


def export_state(directory, last_year=None):
    """Copie les données de la ligue (sans journaux de match ni records) : état de départ d'un nouveau preset de base (voir Game/make_base.py)."""
    import shutil
    if os.path.isdir(directory):
        shutil.rmtree(directory, ignore_errors=True)           # peut échouer sous OneDrive (fichiers verrouillés) : la copie écrase alors par-dessus
    for folder in ("Players", "Rosters", "Teams", "Coaches", "Draft"):
        if os.path.isdir(folder):
            shutil.copytree(folder, os.path.join(directory, folder), ignore=shutil.ignore_patterns("__pycache__", "*.py", "*.pyc", "*.xlsx"), dirs_exist_ok=True)
    for year in ([last_year, last_year - 1] if last_year else []):          # classement et résultats des deux dernières saisons (sans journaux de match)
        src = os.path.join("Games", str(year))
        if os.path.isdir(src):
            shutil.copytree(src, os.path.join(directory, "Games", str(year)), ignore=shutil.ignore_patterns("GameLogs"), dirs_exist_ok=True)


def export_rolling(directory, year, seasons):
    """Exporte l'état dans un dossier temporaire puis remplace `directory` (jamais d'export à moitié écrit si le run est interrompu)."""
    import shutil
    tmp = directory + ".tmp"
    export_state(tmp, year)
    with open(os.path.join(tmp, "export.json"), "w", encoding="utf-8") as f:
        f.write('{"last_season": %d, "seasons": %d}' % (year, seasons))
    shutil.rmtree(directory, ignore_errors=True)
    try:
        os.replace(tmp, directory)
    except OSError:                                              # dossier verrouillé (OneDrive) : copie par-dessus
        shutil.copytree(tmp, directory, dirs_exist_ok=True)
        shutil.rmtree(tmp, ignore_errors=True)


def cold_playbook():
    """Départ à froid du playbook : tous les joueurs sous contrat à 0 sur chaque jeu offensif et chaque front / couverture / blitz défensif.
    Retourne le nombre de lignes écrites (Players/playbook_mastery.csv)."""
    from Game import playbook_learning as PL
    frames = []
    for players, keys in ((PL.offense_players(), PL.OFF_PLAYS), (PL.defense_players(), PL.def_keys_all())):
        frames.append(players[["player_id", "team"]].merge(pd.DataFrame({"play": list(keys)}), how="cross"))
    from FootballEngine import assignments
    for players in (PL.offense_players(), PL.defense_players()):                 # assignations partagées (blocs, protections, tâches de ligne) à 0 aussi
        for position, g in players.groupby("position"):
            skills = assignments.all_skills(position)
            if skills:
                frames.append(g[["player_id", "team"]].merge(pd.DataFrame({"play": skills}), how="cross"))
    df = pd.concat(frames, ignore_index=True)
    df["mastery"] = 0.0
    PL._write(df[["player_id", "play", "mastery", "team"]])
    for path in (PL.BASE_DEF_PATH, PL.STAFF_PATH, "Teams/base_offense.csv"):         # bases et coordinateurs enregistrés viennent du preset : on repart de rien
        if os.path.exists(path):
            os.remove(path)
    return len(df)


def rebase_after_cycle(export_dir, first_year, seasons):
    """
    Fin d'un cycle (--cycle) : le preset « base » est refait depuis l'état exporté de la dernière saison, démarrant en `first_year`. Les picks échangés pendant la simulation
    sont gardés (sauf l'excédent au-delà du plafond, rendu à l'équipe d'origine : voir make_base.cap_pick_holdings). Retourne les métadonnées, ou None si l'export est incomplet.
    À appeler depuis la racine du projet (le preset est écrit dans Game/presets).
    """
    import json
    path = os.path.join(export_dir, "export.json")
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        info = json.load(f)
    if int(info.get("seasons", 0)) != int(seasons) or int(info.get("last_season", -1)) != int(first_year) + int(seasons) - 1:
        return None                                        # run interrompu : on ne rebase pas sur un état intermédiaire sans le demander (make_base à la main)
    from Game import make_base
    return make_base.build_base(export_dir, start_year=int(first_year), keep_playbook=True)         # la connaissance des jeux acquise pendant la simulation est gardée


DEFAULT_SEASONS = 25


os.environ.setdefault("LEGENDS", "off")            # l'état exporté peut devenir la ligue de départ : aucun personnage emblématique dedans (LEGENDS=on pour les mesurer)
os.environ.setdefault("NEWS_MODE", "off")          # pas d'actualités ni d'appel à un LLM pendant les simulations de santé de la ligue


RECORDS_FROM = 10                        # avant, la ligue n'a pas assez d'histoire : les records tombent tout seuls


def record_counts(save, year):
    """Records de la ligue et grands paliers tombés cette saison (journal de Game/record_watch.py)."""
    log = [e for e in (save or {}).get("record_log") or [] if e["year"] == int(year) and not e.get("missed")]
    return {"records_league": sum(e["scope"] == "league" for e in log), "records_marks": sum(e["scope"] == "mark" and e["big"] for e in log)}


def run(first_year, seasons, progress=print, export_after=None, export_dir=None):
    """
    Simule `seasons` saisons (sans interface) et mesure chacune ; retourne l'historique.
    export_dir : à la fin de CHAQUE saison (avant l'intersaison suivante), l'état des données est copié dans ce dossier, qui est remplacé : un run interrompu
    reste donc rebasable sur sa dernière saison terminée (voir Game/make_base.py). export_after = N : l'export s'arrête à la N-ième saison (c'est cet état qui reste).
    """
    from Game import headless, health_drift
    rows, levels = [], []
    for year in range(first_year, first_year + seasons):
        played = headless.play_season(year, progress)
        record_draft_rounds(year)
        rows.append(collect(year))
        rows[-1].update(record_counts(played, year))
        from Draft import trading as _tr
        rows[-1].update({"trades_draft": _tr.TRADE_STATS["draft_trades"], "picks_moved_draft": _tr.TRADE_STATS["draft_picks"],
                         "trades_other": _tr.TRADE_STATS["other_trades"], "picks_moved_other": _tr.TRADE_STATS["other_picks"],
                         **{f"trades_{k}": _tr.TRADE_STATS[f"other_{k}"] for k in ("pick_player", "player_player", "pick_pick", "mixed")},
                         **{f"round{r}_moved": _tr.TRADE_STATS[f"round{r}_moved"] for r in range(1, 8)}})
        buys, sells = sum(_tr.TRADE_STATS[f"buy_{m}"] for m in ("win_now", "balanced", "rebuild")), sum(_tr.TRADE_STATS[f"sell_{m}"] for m in ("win_now", "balanced", "rebuild"))
        rows[-1]["buyers_win_now_share"] = _tr.TRADE_STATS["buy_win_now"] / buys if buys else None        # part des achats de joueurs faits par des équipes win now
        rows[-1]["sellers_rebuild_share"] = _tr.TRADE_STATS["sell_rebuild"] / sells if sells else None
        rows[-1]["trades_player_age"] = (_tr.TRADE_STATS["moved_age_sum"] / _tr.TRADE_STATS["moved_players"]) if _tr.TRADE_STATS["moved_players"] else None
        _tr.TRADE_STATS.clear()
        try:
            from Game import hall_of_fame
            mem = hall_of_fame.members()
            rows[-1]["hof_members"] = int(len(mem))
            rows[-1]["hof_max_position_share"] = float(mem["position"].value_counts(normalize=True).max()) if len(mem) else None
            rows[-1]["hof_positions"] = int(mem["position"].nunique()) if len(mem) else 0
            from Game import career_stats
            rows[-1].update(hof_rounds(mem, career_stats.season_table().groupby("player_id")["year"].min().to_dict() if len(mem) else {}))
        except (OSError, KeyError, ValueError):
            pass
        try:
            levels.append(health_drift.collect(year, STARTERS))
        except (OSError, KeyError, ValueError) as exc:                 # une mesure qui échoue ne doit jamais tuer un run de 25 saisons
            progress(f"WARNING: ratings history failed ({type(exc).__name__}: {str(exc)[:200]})")
        write_report(pd.DataFrame(rows), ratings=pd.DataFrame(levels))
        if len(rows) % 5 == 0 or len(rows) == 1:                          # point d'étape : nombre de picks par équipe sur les 3 années à venir
            r = rows[-1]
            progress(f"YEAR PICKS {len(rows)} ({year}) : min {r['picks_min']} ({r['picks_min_team']}), max {r['picks_max']} ({r['picks_max_team']}) ; "
                     f"max share {r['pick_share_max']:.1%} ({r['pick_top_team']}), Gini {r['pick_gini']:.2f}, draft picks {r['pick_own_share']:.0%} ; "
                     f"Draft trades {r['trades_draft']} ({r['picks_moved_draft']} picks), undrafted {r['trades_other']} ({r['picks_moved_other']} picks)")
        if export_dir and (not export_after or len(rows) <= export_after):
            try:
                export_rolling(export_dir, year, len(rows))
                progress(f"State after {len(rows)} seasons exported in {export_dir}")
            except Exception as exc:                                  # fichier verrouillé (OneDrive, éditeur) : ne jamais tuer un run de 25 saisons pour un export
                progress(f"WARNING: export after {len(rows)} seasons failed ({type(exc).__name__}: {str(exc)[:200]}) - the run continues")
        if len(rows) < seasons:
            headless.play_offseason(year + 1, progress)
    return pd.DataFrame(rows)


SANDBOX_FOLDERS = ["Players", "Rosters", "Teams", "Coaches", "Draft", "utils"]


def make_sandbox(root):
    """
    Copie légère des données (sans journaux de match, ni presets) dans un dossier temporaire : la simulation s'y déroule seule et ne touche
    jamais vos fichiers, donc vous pouvez jouer pendant qu'elle tourne. Retourne le chemin du dossier.
    """
    import shutil
    import tempfile
    tmp = tempfile.mkdtemp(prefix="league_health_")
    for folder in SANDBOX_FOLDERS:
        src = os.path.join(root, folder)
        if os.path.isdir(src):
            shutil.copytree(src, os.path.join(tmp, folder), ignore=shutil.ignore_patterns("__pycache__", "*.py", "*.pyc", "*.xlsx"))
    os.makedirs(os.path.join(tmp, "Game"), exist_ok=True)
    save = os.path.join(root, "Game", "headless_save.json")
    if os.path.exists(save):
        shutil.copy2(save, os.path.join(tmp, "Game", "headless_save.json"))
    games = os.path.join(root, "Games")
    if os.path.isdir(games):
        shutil.copytree(games, os.path.join(tmp, "Games"), ignore=shutil.ignore_patterns("GameLogs", "__pycache__", "*.py", "*.xlsx"))
    return tmp


if __name__ == "__main__":
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    os.chdir(root)
    sys.path.insert(0, root)
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    export_after = next((int(a.split("=")[1]) for a in sys.argv if a.startswith("--export-state-at=")), None)     # ex. --export-state-at=15
    from_preset = "--from-preset" in sys.argv               # départ propre : restaure le preset « base » dans le dossier isolé (au lieu de l'état de la partie en cours)
    cycle = "--cycle" in sys.argv                           # cycle complet : draft initiale puis rebase du preset sur le résultat
    initial = "--initial-draft" in sys.argv or cycle        # départ par la draft initiale (effectifs vides, 53 tours, tous les picks à leur équipe)
    inplace = "--inplace" in sys.argv                       # ancien comportement : travaille directement dans les dossiers du jeu
    n = int(args[0]) if args else DEFAULT_SEASONS
    for stream in (sys.stdout, sys.stderr):                 # sortie redirigée sous Windows : évite l'UnicodeEncodeError sur les emojis
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    leagues = next((int(a.split("=")[1]) for a in sys.argv if a.startswith("--leagues=")), 1)
    if leagues > 1:
        from Game import health_leagues
        health_leagues.run(sys.argv[1:], leagues, root)
        raise SystemExit(0)
    sandbox = None
    report_name = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--report-dir=")), "")     # sous-dossier de Game/reports (deux runs en parallèle sans écraser leurs rapports)
    REPORT_DIR = os.path.join(root, "Game", "reports", report_name)
    if not inplace:
        sandbox = make_sandbox(root)
        if from_preset:
            import shutil
            src = os.path.join(root, "Game", "presets", "base")
            if not os.path.isdir(src):
                raise SystemExit("No 'base' preset.")
            shutil.copytree(src, os.path.join(sandbox, "Game", "presets", "base"))
            shutil.rmtree(os.path.join(sandbox, "Games"), ignore_errors=True)
            os.makedirs(os.path.join(sandbox, "Games"), exist_ok=True)
        if initial:                                         # la draft initiale restaure le preset « prête » : il faut le fournir au dossier isolé
            import shutil
            for name in ("ready", "base"):
                src = os.path.join(root, "Game", "presets", name)
                if os.path.isdir(src):
                    shutil.copytree(src, os.path.join(sandbox, "Game", "presets", name))
            shutil.rmtree(os.path.join(sandbox, "Games"), ignore_errors=True)         # saisons déjà jouées : repartir d'un historique vide (celui du preset)
            os.makedirs(os.path.join(sandbox, "Games"), exist_ok=True)
        os.chdir(sandbox)
        print(f"Isolated simulation in {sandbox} (your files are not touched; --inplace to work on them).", flush=True)
    try:
        from Game import core, headless
        headless.install_retrying_writes()
        if initial:
            from Game import presets
            first = int(presets.get_meta("ready" if presets.exists("ready") else "base")["year"])
            headless.play_initial_draft(first, preset="ready" if presets.exists("ready") else "base")
        elif from_preset:
            from Game import presets
            with core.use_save_path(headless.HEADLESS_SAVE):
                tmpl = presets.restore("base")
                core.write_save({**tmpl, "phase": "setup", "team": None, "team_index": -1, "log": []})
            first = int(presets.get_meta("base")["year"])
            headless.play_offseason(first)
        else:
            first = core.last_played_season() + 1
            headless.play_offseason(first)
        if "--cold-playbook" in sys.argv or (cycle and "--warm-playbook" not in sys.argv):          # un cycle repart propre : la connaissance du preset est remise à 0
            print(f"Cold playbook: {cold_playbook()} rows set to 0.", flush=True)
        from Game import hall_of_fame
        print(f"Hall of Fame and league memory reset ({hall_of_fame.reset()} files).", flush=True)       # chaque run repart sans Hall of Fame ni honneurs hérités d'un run précédent
        export_dir = None if "--no-export" in sys.argv and not cycle else os.path.join(root, "Game", "reports", "etat_exporte")
        history = run(first, n, export_after=export_after, export_dir=export_dir)
        from Game import health_drift
        for line in alerts(history, health_drift.load(REPORT_DIR)):
            print("ALERT :", line)
        cycle_done = cycle and not export_after
    finally:
        if sandbox:
            import shutil
            os.chdir(root)
            shutil.rmtree(sandbox, ignore_errors=True)
    if cycle and locals().get("cycle_done"):                 # le dossier isolé est supprimé : le rebase écrit dans le vrai preset
        os.chdir(root)
        meta = rebase_after_cycle(os.path.join(root, "Game", "reports", "etat_exporte"), first, n)
        print("Rebase of the base preset:", meta["label"] if meta else "skipped (incomplete export)", flush=True)
        if meta:                                            # « ready » et les scénarios dépendent de la base : refaits aussitôt (sinon ils restent sur l'ancienne ligue)
            from Game import make_base
            make_base.build_ready()
            make_base.build_scenarios()
            print("Ready offseason and scenarios rebuilt.", flush=True)
