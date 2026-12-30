"""
Production d'une saison régulière : ce que le joueur a fait sur le terrain, en un nombre comparable entre joueurs du même poste. C'est le SEUL critère des sélections All-Pro et
Pro Bowl (Game/hall_of_fame.py, Game/pro_bowl.py) : ni la note, ni la réputation. La note ne départage que des égalités.

Chaque formule compte ce qui dépasse un remplaçant : un titulaire moyen toute la saison vaut plus qu'une star qui a joué six matchs.
"""
import pandas as pd

from Game import stats as game_stats

TD = 20.0                              # un touchdown vaut 20 yards, une interception en coûte 45 (adjusted net yards per attempt)


def value(totals):
    """Série : production de chaque ligne de `totals` (Game/stats.season_totals), selon son poste."""
    t = totals
    c = lambda k: t[k].fillna(0).astype(float) if k in t.columns else pd.Series(0.0, index=t.index)      # noqa: E731
    fumbles = 40.0 * c("fumbles_lost")
    passing = c("pass_yds") + TD * c("pass_td") - 45.0 * c("int_thrown") - 5.0 * c("pass_att")
    rushing = c("rush_yds") + TD * c("rush_td") - 2.5 * c("rush_att")
    receiving = c("rec_yds") + TD * c("rec_td") + 5.0 * c("rec") - 3.0 * c("targets")
    splash = 2.0 * c("tfl") + 2.0 * c("sacks") + 1.5 * c("pressures") + 4.0 * c("forced_fum") + 3.0 * c("fum_rec") + 6.0 * c("def_td")
    hits = c("tackles") - 0.5 * c("assist_tackles")                  # un sack compte déjà un plaquage et un tfl ; un plaquage partagé compte pour moitié
    cover = (9.0 * c("cov_targets") - c("cov_yds") - TD * c("cov_td")) / 10.0
    protect = (0.075 * c("pass_blocks") - c("press_allowed")) + 3.0 * (0.02 * c("pass_blocks") - c("sacks_allowed"))
    drive = lambda floor: c("run_wins") - floor * c("run_blocks")      # noqa: E731
    by = {
        "QB": passing + rushing - fumbles,
        "RB": rushing + receiving - fumbles,
        "WR": receiving + rushing - fumbles,
        "TE": receiving + rushing - fumbles + 1.5 * drive(0.45),
        "FB": receiving + rushing - fumbles + 6.0 * drive(0.60),
        "OL": protect + 0.5 * drive(0.82),
        "DL": hits + splash + 6.0 * c("ints") + 2.0 * c("pds"),
        "LB": hits + splash + 6.0 * c("ints") + 2.0 * c("pds") + 0.5 * cover,
        "CB": 0.3 * hits + splash + 8.0 * c("ints") + 3.0 * c("pds") + cover,
        "S": 0.5 * hits + splash + 8.0 * c("ints") + 3.0 * c("pds") + cover,
        "K": 3.0 * c("fgm") - 2.3 * c("fga"),
        "P": (c("punt_yds") - 40.0 * c("punts")) / 10.0 + c("punt_in20") - c("punt_tb"),
        "LS": 0.05 * c("long_snaps") - 3.0 * c("bad_snaps") + 2.0 * c("st_tackles"),
    }
    out = pd.Series(0.0, index=t.index)
    for pos, v in by.items():
        out = out.where(t["position"] != pos, v)
    return out.round(2)


def of_season(year):
    """{player_id: production} de la saison régulière `year` ; vide sans statistiques."""
    totals = game_stats.season_totals(game_stats.load_season(year))
    if not len(totals):
        return {}
    v = value(totals)
    seen = v.abs().groupby(totals["position"]).transform("sum") > 0             # poste sans aucune statistique (saison commencée avant qu'on les compte) : pas de production
    return dict(zip(totals.loc[seen, "player_id"].astype(str), v[seen].astype(float)))


def ranked(players, year, made=None):
    """
    `players` (player_id, position, grade) triés du plus productif au moins productif, colonne `production` ajoutée (NaN : aucune statistique, classé après tous les autres).
    La note ne sert qu'à départager : deux joueurs à égalité, ou un poste dont personne n'a de statistiques.
    """
    made = of_season(year) if made is None else made
    p = players.assign(production=players["player_id"].astype(str).map(made).astype(float))
    return p.sort_values(["production", "grade"], ascending=False, na_position="last", kind="stable")
