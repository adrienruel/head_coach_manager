"""
Statistiques individuelles : agrégation des matchs, leaders, note de performance (production) et trophées de la saison.

Le moteur de match (MatchEngine) écrit une ligne de statistiques par joueur et par match ; ce module en tire :
  * des totaux de saison et des classements ;
  * une note de performance par match (50 = performance attendue) qui alimente la forme de chaque joueur
    (Game/player_status.py) pour les postes qui ont des statistiques (QB, RB, WR, TE, défenseurs, K) ;
  * les trophées de fin de saison (MVP, attaquant, défenseur, coach et rookies de l'année).
"""
import os

import numpy as np
import pandas as pd

COUNTING = ["pass_att", "pass_cmp", "pass_yds", "pass_td", "rush_att", "rush_yds", "rush_td", "targets", "rec", "rec_yds",
            "rec_td", "tackles", "assist_tackles", "tfl", "fga", "fgm", "punts", "punt_yds", "punt_in20", "punt_tb", "sacks", "ints", "int_thrown", "fumbles_lost", "long_snaps", "bad_snaps", "st_snaps", "st_tackles", "kick_blocks", "kr_att", "kr_yds", "kr_td", "pr_att", "pr_yds", "pr_td",
            "forced_fum", "fum_rec", "def_td",
            "pass_blocks", "press_allowed", "sacks_allowed", "run_blocks", "run_wins", "pressures", "cov_targets", "cov_cmp", "cov_yds", "cov_td", "pds"]      # FootballEngine/credit.py


def season_path(year):
    return f"Games/{year}/player_stats.csv"


def load_season(year):
    """Statistiques match par match de la saison (une ligne par joueur et par match) ou None."""
    path = season_path(year)
    return pd.read_csv(path) if os.path.exists(path) else None


def stat_line(totals_row):
    """Résumé d'une ligne de totaux pour l'infobulle : "QB : 212/330, 2 450 yds, 17 TD", etc."""
    r = totals_row
    pos = r["position"]
    if pos == "QB" and r["pass_att"] > 0:
        return f"{int(r['pass_cmp'])}/{int(r['pass_att'])} · {int(r['pass_yds'])} yds · {int(r['pass_td'])} TD · {int(r.get('int_thrown', 0))} INT · rating {r['passer_rating']:.0f}"
    if pos == "RB" and r["rush_att"] > 0:
        return f"{int(r['rush_att'])} runs · {int(r['rush_yds'])} yds · {int(r['rush_td'])} TD · {int(r['rec'])} rec."
    if pos in ("WR", "TE", "RB") and r["targets"] > 0:
        return f"{int(r['rec'])} rec. on {int(r['targets'])} targets · {int(r['rec_yds'])} yds · {int(r['rec_td'])} TD"
    if pos in ("DL", "LB", "CB", "S"):
        return f"{int(r['tackles'])} tackles · {int(r['tfl'])} yards lost · {int(r.get('sacks', 0))} sacks · {int(r.get('ints', 0))} INT"
    if pos == "OL":
        return f"{int(r.get('sacks_allowed', 0))} sacks and {int(r.get('press_allowed', 0))} pressures allowed · {100 * r.get('run_wins', 0) / max(1, r.get('run_blocks', 0)):.0f}% run blocks won"
    if pos == "FB":
        return f"{100 * r.get('run_wins', 0) / max(1, r.get('run_blocks', 0)):.0f}% run blocks won · {int(r['rush_yds'] + r['rec_yds'])} yds"
    if pos == "K":
        return f"{int(r['fgm'])}/{int(r['fga'])} field goals"
    if pos == "LS":
        return f"{int(r.get('long_snaps', 0))} snaps · {int(r.get('bad_snaps', 0))} bad · {int(r.get('tackles', 0))} tackles"
    if pos == "P":
        return f"{int(r['punts'])} punts · {r['punt_yds'] / max(1, r['punts']):.0f} yds avg · {int(r.get('punt_in20', 0) or 0)} inside the 20"
    return ""


def passer_rating(att, cmp_, yds, td, interceptions=0):
    """Passer rating de la NFL (0 à 158,3)."""
    att = np.maximum(np.asarray(att, dtype=float), 1e-9)
    a = np.clip((np.asarray(cmp_) / att - 0.3) * 5, 0, 2.375)
    b = np.clip((np.asarray(yds) / att - 3) * 0.25, 0, 2.375)
    c = np.clip(np.asarray(td) / att * 20, 0, 2.375)
    d = np.clip(2.375 - np.asarray(interceptions) / att * 25, 0, 2.375)
    return (a + b + c + d) / 6 * 100


def season_totals(per_game):
    """Totaux par joueur (colonnes de comptage sommées, nombre de matchs avec une action)."""
    if per_game is None or len(per_game) == 0:
        return pd.DataFrame(columns=["player_id", "name", "team", "position", "games"] + COUNTING)
    for col in COUNTING:                        # anciens fichiers de statistiques sans les nouvelles colonnes
        if col not in per_game.columns:
            per_game = per_game.assign(**{col: 0})
    g = per_game.groupby("player_id")
    totals = g[COUNTING].sum()
    totals["games"] = g.size()
    for col in ("name", "team", "position"):
        totals[col] = g[col].last()
    totals["passer_rating"] = passer_rating(totals["pass_att"], totals["pass_cmp"], totals["pass_yds"], totals["pass_td"], totals["int_thrown"])
    totals["ypc"] = totals["rush_yds"] / totals["rush_att"].replace(0, np.nan)
    return totals.reset_index()


LEADER_BOARDS = {
    "Passing Yards": ("pass_yds", "pass_att", 100),
    "Passing touchdowns": ("pass_td", "pass_att", 100),
    "Rushing yards": ("rush_yds", "rush_att", 30),
    "Receiving yards": ("rec_yds", "targets", 20),
    "Receptions": ("rec", "targets", 20),
    "Tackles": ("tackles", None, 0),
    "Sacks": ("sacks", None, 0),
    "Interceptions": ("ints", None, 0),
    "Field goals made": ("fgm", "fga", 5),
}


def leaders(totals, n=5):
    """{classement: [{name, team, position, valeur}, ...]} pour les statistiques principales."""
    out = {}
    for title, (col, attempts_col, minimum) in LEADER_BOARDS.items():
        d = totals
        if attempts_col and minimum:
            qualified = d[d[attempts_col] >= minimum]
            d = qualified if len(qualified) else d                   # début de saison : personne n'atteint encore le minimum
        top = d.sort_values(col, ascending=False).head(n)
        out[title] = [{"player_id": r.player_id, "name": r.name, "team": r.team, "position": r.position, "value": int(getattr(r, col))}
                      for r in top.itertuples() if getattr(r, col) > 0]
    return out


def performance(per_game):
    """
    Note de performance (0-100, 50 = attendue) de chaque ligne joueur-match, selon son poste. Les petits échantillons
    sont ramenés vers 50 : un receveur ciblé une fois ne peut pas avoir une note extrême.
    """
    d = per_game.copy()
    perf = pd.Series(50.0, index=d.index)
    qb = (d["position"] == "QB") & (d["pass_att"] >= 5)
    rating = passer_rating(d["pass_att"], d["pass_cmp"], d["pass_yds"], d["pass_td"])
    shrink = np.clip(d["pass_att"] / 25.0, 0, 1)
    perf[qb] = 50 + (rating[qb] - 85) / 2.2 * shrink[qb]
    rb = d["position"].isin(["RB", "QB", "WR"]) & (d["rush_att"] >= 3) & ~qb
    yoe = d["rush_yds"] - 4.3 * d["rush_att"] + 6 * d["rush_td"]
    perf[rb] = 50 + yoe[rb] / 4.0 * np.clip(d["rush_att"][rb] / 15.0, 0.3, 1)
    rec = d["position"].isin(["WR", "TE", "RB"]) & (d["targets"] >= 1) & ~rb
    value = d["rec_yds"] + 8 * d["rec_td"] + 2 * d["rec"] - 5 * d["targets"]
    perf[rec] = 50 + value[rec] / 4.0 * np.clip(d["targets"][rec] / 6.0, 0.3, 1)
    dfn = d["position"].isin(["DL", "LB", "CB", "S"])
    shared = 0.5 * d["assist_tackles"][dfn].fillna(0) if "assist_tackles" in d.columns else 0.0          # un plaquage à deux compte pour moitié
    perf[dfn] = 50 + 4 * (d["tackles"][dfn] - shared - 3) + 6 * d["tfl"][dfn]
    k = (d["position"] == "K") & (d["fga"] >= 1)
    perf[k] = 50 + 15 * (d["fgm"][k] - 0.75 * d["fga"][k])
    return perf.clip(0, 100)


STAT_POSITIONS = ("QB", "RB", "WR", "TE", "DL", "LB", "CB", "S", "K")


def week_performances(game_stats, starters):
    """
    Notes de performance de la semaine : {player_id: note} pour les titulaires des postes avec statistiques.
    game_stats : lignes joueur-match de la semaine ; starters : DataFrame (player_id, position, team_name) des titulaires
    des équipes ayant joué. Un titulaire sans aucune action reçoit les statistiques d'un joueur discret (zéros).
    """
    base = starters[starters["position"].isin(STAT_POSITIONS)][["player_id", "position"]]
    if len(game_stats):
        merged = base.merge(game_stats.drop(columns=["position"], errors="ignore").drop_duplicates("player_id"), on="player_id", how="left")
    else:
        merged = base.copy()
        for c in COUNTING:
            merged[c] = 0
    merged[COUNTING] = merged[COUNTING].fillna(0)
    perf = performance(merged)
    return dict(zip(merged["player_id"], perf))


COACH_AWARD = "Coach of the Year"
AWARDS = {"MVP": "Most Valuable Player", "Best offensive player": "Offensive Player of the Year", "Best defensive player": "Defensive Player of the Year", COACH_AWARD: COACH_AWARD,
          "Offensive Rookie of the Year": "Offensive Rookie of the Year", "Defensive Rookie of the Year": "Defensive Rookie of the Year"}      # clé enregistrée -> nom affiché
TE_FLOOR = 230.0                    # une saison de référence de tight end : en dessous, un bon TE gagnerait le trophée offensif trop facilement


def award_tables(totals, wins=None, rookies=()):
    """
    Classement de chaque trophée de joueur : {trophée: DataFrame triée, colonne `_v`}. `wins` : {équipe: victoires} (le MVP vient d'une équipe qui gagne) ; `rookies` : identifiants des
    joueurs de première année. L'attaquant de l'année est jugé contre les meilleurs de son poste (sinon un QB gagnerait les deux trophées chaque saison) ; le défenseur, sur ses
    plaquages mais aussi ses sacks, ses interceptions et les ballons qu'il fait perdre.
    """
    if len(totals) == 0:
        return {}
    t = totals.copy()
    num = lambda c: t[c].fillna(0) if c in t.columns else 0.0      # noqa: E731
    offense = (0.04 * t["pass_yds"] + 4 * t["pass_td"] + 0.1 * t["rush_yds"] + 6 * t["rush_td"] + 0.1 * t["rec_yds"] + 6 * t["rec_td"] + 0.5 * t["rec"]
               - 2 * num("int_thrown") - 2 * num("fumbles_lost"))
    defense = (t["tackles"] - 0.5 * num("assist_tackles") + 2 * t["tfl"] + 2 * num("sacks") + 6 * num("ints") + 4 * num("forced_fum") + 3 * num("fum_rec") + 6 * num("def_td"))
    defense = defense.where(t["position"].isin(["DL", "LB", "CB", "S"]), 0.0)
    ref = offense.groupby(t["position"]).apply(lambda s: s.nlargest(10).mean())
    if "TE" in ref.index and "WR" in ref.index:
        ref["TE"] = max(ref["TE"], min(TE_FLOOR, 0.75 * ref["WR"]))
    against = (offense / t["position"].map(ref).replace(0, np.nan)).fillna(0.0).where(t["position"].isin(["QB", "RB", "FB", "WR", "TE"]), 0.0)
    if "FB" in ref.index and "RB" in ref.index:
        against = against.where(t["position"] != "FB", offense / max(1.0, ref["RB"]))
    if wins:
        median_wins = float(np.median(list(wins.values())))
        mvp = offense * (1 + 0.04 * (t["team"].map(wins).fillna(median_wins) - median_wins))
    else:
        mvp = offense
    first = t["player_id"].isin(set(rookies))
    tables = {"MVP": mvp, "Best offensive player": 100 * against, "Best defensive player": defense, "Offensive Rookie of the Year": mvp.where(first, 0.0), "Defensive Rookie of the Year": defense.where(first, 0.0)}
    return {k: t.assign(_v=v)[v > 0].sort_values("_v", ascending=False, kind="stable") for k, v in tables.items()}


def awards(totals, wins=None, rookies=(), coach=None):
    """Trophées de la saison : {trophée: {player_id, name, team, position, score} ou None}. `coach` : le coach de l'année, déjà choisi (Game/races.py)."""
    out = {}
    tables = award_tables(totals, wins, rookies)
    for title in AWARDS if tables else ():
        if title == COACH_AWARD:
            out[title] = coach
            continue
        r = tables[title].iloc[0] if len(tables[title]) else None
        out[title] = None if r is None else {"player_id": r["player_id"], "name": r["name"], "team": r["team"], "position": r["position"], "score": round(float(r["_v"]), 1)}
    return out
