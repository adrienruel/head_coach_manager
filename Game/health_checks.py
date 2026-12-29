"""
Contrôles supplémentaires du health check (Game/league_health.py) : domination et pente du moteur, extrêmes par équipe, cohérence des données,
réalisme des matchs et répartition des statistiques.

`extra_metrics(year, champion)` mesure une saison à partir des fichiers du projet ; `extra_alerts(history)` compare l'historique aux seuils.
Seuils « NFL » : repères de la saison 2025 (Pro-Football-Reference : 23 points, ~64 % de passes réussies, 0,7 interception, 4,4 yards par course,
85,6 % de field goals ; 6,35 pénalités par équipe ; 74,5 % des kickoffs retournés ; 53,9 % de victoires à domicile sur 2021-2025 ; ~3,5 % de blanchissages sur 2000-2009 ; 9 équipes à 15 victoires ou plus dans l'histoire). Les autres sont des choix de jeu.
Sans repère fiable, la mesure est seulement écrite dans le rapport, sans alerte.
"""
import glob
import json
import os

import numpy as np
import pandas as pd

from Game import core
from Players import roles

MIN_AT_POSITION = {"QB": 1, "RB": 2, "WR": 3, "TE": 1, "OL": 5, "DL": 4, "LB": 3, "CB": 3, "S": 2, "K": 1, "P": 1}     # sous ce nombre, l'équipe ne peut pas aligner ses titulaires
GRADE_STARTERS = {"QB": 1, "RB": 1, "WR": 3, "TE": 1, "OL": 5, "DL": 4, "LB": 3, "CB": 3, "S": 2}
ATTRIBUTES = ["awareness", "accuracy", "arm_talent", "speed", "learning", "size", "durability", "trucking", "agility", "carrying", "stamina", "vision",
              "catching", "route running", "pass_block_footwork", "pass_block_strenght", "run_block_footwork", "run_block_strength", "tackle",
              "pass_rush_technique", "pass_rush_strength", "strength", "block_shedding", "man_coverage", "zone_coverage", "kick_accuracy", "kick_power", "grade"]
MEAN_SEASONS = 5

# clé -> (minimum, maximum, libellé) : moyenne des MEAN_SEASONS dernières saisons
THRESHOLDS = {
    "dom_teams_15wins": (None, 0.8, "Teams with 15+ wins per season"),
    "team_sacks_high": (None, 70.0, "Most sacks by one team"),
    "team_sacks_low": (15.0, None, "Fewest sacks by one team"),
    "team_sacks_std": (None, 14.0, "Spread of team sack totals (standard deviation; NFL ~9-10)"),
    "true_strength_std": (None, 0.16, "Spread of true team strength (win rate against an average team, luck removed; NFL ~0.145)"),
    "home_win_pct": (0.51, 0.58, "Home team win rate"),
    "shutout_share": (None, 0.05, "Share of games with a shutout"),
    "completion_pct": (60.0, 68.0, "Completion percentage"),
    "int_per_team_game": (0.55, 1.0, "Interceptions per team and game"),
    "yards_per_carry": (3.9, 4.8, "Yards per carry"),
    "qb_rating_max": (None, 122.0, "Best passer rating of the season (NFL ~110-118, record 122.5)"),
    "qb_rating_mean": (84.0, 98.0, "Average passer rating of the starting quarterbacks (NFL ~92)"),
    "qb_rating_std": (None, 15.0, "Spread of passer ratings between starting quarterbacks (standard deviation; NFL ~10-11)"),
    "qb_rating_note_corr": (0.30, None, "Correlation between a quarterback's note and his passer rating"),
    "qb_low_note_high_rating": (None, 1.0, "Quarterbacks noted below the median starter with a passer rating of 110+"),
    "fg_pct": (80.0, 90.0, "Field goal percentage"),
    "n_10_sacks": (10.0, 30.0, "Players with 10+ sacks"),
    "penalties_per_team_game": (5.5, 7.2, "Penalties per team and game"),
    "kickoff_return_pct": (65.0, 85.0, "Share of kickoffs returned"),
    "no_huddle_share": (1.0, 20.0, "Share of plays run in no huddle (%; NFL ~8-10)"),
    "audible_share": (1.0, 30.0, "Share of plays with an audible (%)"),
    "audible_yards_gap": (-0.5, 2.5, "Yards per play when the audible is called minus when the quarterback forgets it (same moment)"),
    "playoff_wear_gap": (0.0, None, "Wear of the teams that played in the playoffs minus the others (they played more games)"),
    "playoff_injured_played": (None, 2.0, "Players back on the field in the round after being hurt in a playoff game"),
    "wear_over_55_share": (None, 35.0, "Rostered players past the wear level where endurance drops (%)"),
}
QB_MIN_ATT_PER_GAME = 14         # passes par match de l'équipe pour être classé (règle NFL)
QB_HIGH_RATING = 110.0           # une très grande saison
QB_ABSURD_RATING = 130.0         # une seule saison à ce niveau est une anomalie (record NFL : 122,5) ; la moyenne sur 5 saisons la cacherait
SITUATION_TOLERANCE = 0.08       # écart toléré entre la réussite mesurée de chaque situation et LEAGUE_SUCCESS (estimation du jeu, voir FootballEngine/situations.py)
SITUATION_MIN_PLAYS = 300        # sous ce nombre d'actions sur la saison, la mesure n'est pas comparée
# clé -> libellé : la moindre occurrence, sur la dernière saison, est une anomalie
INTEGRITY = {
    "bad_duplicate_players": "Players on two rosters",
    "bad_orphan_contracts": "Contracts without a rostered player",
    "bad_missing_contracts": "Rostered players without a contract",
    "bad_position_shortfalls": "Team positions without enough players to field the starters",
    "bad_teams_without_guards": "Teams with fewer than 2 guards",
    "bad_attributes_out_of_range": "Player ratings outside 0-100",
}


def _results_metrics(year):
    path = f"Games/{year}/season_results.csv"
    if not os.path.exists(path):
        return {}
    r = pd.read_csv(path)
    if not len(r):
        return {}
    margin = r["Home_Score"] - r["Away_Score"]
    return {"home_win_pct": float(((margin > 0) + 0.5 * (margin == 0)).mean()),
            "one_score_share": float((margin.abs() <= 8).mean()),
            "blowout_share": float((margin.abs() >= 21).mean()),
            "shutout_share": float(((r["Home_Score"] == 0) | (r["Away_Score"] == 0)).mean()),
            "tie_share": float((margin == 0).mean())}


def _stats_metrics(year):
    path = f"Games/{year}/player_stats.csv"
    if not os.path.exists(path):
        return {}
    s = pd.read_csv(path)
    if not len(s):
        return {}
    team_games = len(s[["game_id", "team"]].drop_duplicates())
    total = s.sum(numeric_only=True)
    ratio = lambda a, b, k=1.0: float(k * total.get(a, 0) / total[b]) if total.get(b, 0) else None          # noqa: E731
    cols = [c for c in ("pass_yds", "rush_yds", "rec_yds", "sacks", "rush_att") if c in s]
    players = s.groupby("player_id")[cols].sum()
    teams = s.groupby("team")[cols].sum()
    over = lambda c, n: int((players[c] >= n).sum()) if c in players else None          # noqa: E731
    return {"completion_pct": ratio("pass_cmp", "pass_att", 100.0), "yards_per_carry": ratio("rush_yds", "rush_att"), "fg_pct": ratio("fgm", "fga", 100.0),
            "int_per_team_game": float(total.get("int_thrown", 0) / team_games), "fumbles_per_team_game": float(total.get("fumbles_lost", 0) / team_games),
            "kick_returns_per_team_game": float(total.get("kr_att", 0) / team_games), "punts_per_team_game": float(total.get("punts", 0) / team_games),
            "n_4000_pass": over("pass_yds", 4000), "n_1000_rush": over("rush_yds", 1000), "n_1000_rec": over("rec_yds", 1000), "n_10_sacks": over("sacks", 10),
            "team_sacks_high": float(teams["sacks"].max()), "team_sacks_low": float(teams["sacks"].min()), "team_sacks_std": float(teams["sacks"].std()),
            "team_rush_yds_high": float(teams["rush_yds"].max()), "team_rush_yds_low": float(teams["rush_yds"].min())}


def _qb_metrics(year):
    """Passer rating des QB titulaires (assez de passes pour être classés) : niveau, écart, et lien avec leur note."""
    from Game import stats
    path = f"Games/{year}/player_stats.csv"
    if not os.path.exists(path):
        return {}
    s = pd.read_csv(path)
    if not len(s):
        return {}
    games = int(s.groupby("team")["game_id"].nunique().max())
    q = stats.season_totals(s[s["position"] == "QB"])
    q = q[q["pass_att"] >= QB_MIN_ATT_PER_GAME * games]
    if not len(q):
        return {}
    best = q.loc[q["passer_rating"].idxmax()]
    out = {"qb_rating_max": float(best["passer_rating"]), "qb_rating_min": float(q["passer_rating"].min()), "qb_rating_mean": float(q["passer_rating"].mean()),
           "qb_rating_std": float(q["passer_rating"].std()), "qb_rating_110": int((q["passer_rating"] >= QB_HIGH_RATING).sum())}
    notes = pd.read_csv("Players/all_players_ratings.csv").drop_duplicates("player_id").set_index("player_id")["grade"]
    q = q.assign(note=q["player_id"].map(notes))
    if pd.notna(q.loc[best.name, "note"]):
        out["qb_rating_max_note"] = float(q.loc[best.name, "note"])          # la note de celui qui a le meilleur rating
    q = q.dropna(subset=["note"])
    if len(q) >= 8 and q["note"].std() > 0 and q["passer_rating"].std() > 0:
        out["qb_rating_note_corr"] = float(np.corrcoef(q["note"], q["passer_rating"])[0, 1])
        out["qb_low_note_high_rating"] = int(((q["note"] < q["note"].median()) & (q["passer_rating"] >= QB_HIGH_RATING)).sum())
    return out


def _event_metrics(year):
    """Pénalités, kickoffs et prolongations, lus dans les événements de chaque match de saison régulière."""
    path = f"Games/{year}/season_results.csv"
    games = penalties = kickoffs = returned = overtime = 0
    for name in glob.glob(f"Games/{year}/GameLogs/*_events.json"):
        game_id = os.path.basename(name).split("_")[0]
        if not game_id.isdigit():                                          # playoffs (et présaison) à part
            continue
        with open(name, encoding="utf-8") as f:
            events = json.load(f)
        games += 1
        penalties += sum(e["type"] == "penalty" for e in events)
        kicks = [e for e in events if e["type"] == "kickoff" and e["result"] in ("return", "touchback")]
        kickoffs += len(kicks)
        returned += sum(e["result"] == "return" for e in kicks)
        overtime += any(e["situation"]["quarter"] >= 5 for e in events)
    if not games or not os.path.exists(path):
        return {}
    return {"penalties_per_team_game": penalties / (2.0 * games), "kickoff_return_pct": 100.0 * returned / kickoffs if kickoffs else None,
            "overtime_share": overtime / games}


def _domination_metrics(year):
    path = f"Games/{year}/season_standings.csv"
    if not os.path.exists(path):
        return {}
    s = pd.read_csv(path)
    games = (s["Wins"] + s["Losses"] + s["Ties"]).replace(0, np.nan)
    g = float(games.max())
    strength = float(np.sqrt(max(0.0, (s["Wins"] + 0.5 * s["Ties"]).var(ddof=0) - 0.25 * g)) / g) if g == g else None       # variance des victoires moins celle du hasard (g matchs à 50 %)
    return {"true_strength_std": strength, "dom_teams_15wins": int((s["Wins"] >= 15).sum()), "dom_teams_2wins_or_less": int((s["Wins"] <= 2).sum()),
            "dom_perfect": int((s["Wins"] == games).sum()), "dom_winless": int(((s["Losses"] == games)).sum()),
            "points_against_low": float((s["PA"] / games).min()), "points_against_high": float((s["PA"] / games).max()),
            "points_for_high": float((s["PF"] / games).max()), "points_for_low": float((s["PF"] / games).min())}


def _roster_frames():
    names = pd.read_csv("Teams/team_info.csv", sep=";")["Team"].tolist()
    ratings = pd.read_csv("Players/all_players_ratings.csv")
    rt = pd.read_csv("Rosters/roster_table.csv")
    mine = rt.merge(ratings, left_on="player", right_on="player_id")
    mine["Team"] = mine["team"].map(lambda i: names[int(i)])
    return names, ratings, rt, mine


def _integrity_metrics():
    names, ratings, rt, mine = _roster_frames()
    ct = pd.read_csv("Rosters/contracts.csv")
    live = ct[~ct["Player"].astype(str).str.startswith(core.DEAD_PREFIX)]
    signed = set(zip(rt["team"], rt["player"]))
    paid = set(zip(live["Team"], live["Player"]))
    counts = mine.groupby(["Team", "position"]).size()
    shortfalls = sum(1 for t in names for p, n in MIN_AT_POSITION.items() if counts.get((t, p), 0) < n)
    guards = roles.add_roles(mine).query("role == 'G'").groupby("Team").size()
    values = mine[[c for c in ATTRIBUTES if c in mine]]
    return {"bad_duplicate_players": int(rt["player"].duplicated().sum()), "bad_orphan_contracts": len(paid - signed),
            "bad_missing_contracts": len(signed - paid), "bad_position_shortfalls": int(shortfalls),
            "bad_teams_without_guards": int(sum(1 for t in names if guards.get(t, 0) < 2)),
            "bad_attributes_out_of_range": int(((values < 0) | (values > 100)).sum().sum()),
            "roster_size_max": int(rt.groupby("team").size().max()),
            "dl_speed_90_share": float((mine.loc[mine["position"] == "DL", "speed"] >= 90).mean())}


def _slope_metrics(year):
    """Ce que vaut un point de note : victoires en plus par point de note moyenne des titulaires, et part des victoires que la note explique."""
    path = f"Games/{year}/season_standings.csv"
    if not os.path.exists(path):
        return {}
    _, _, _, mine = _roster_frames()
    mine = mine.sort_values("grade", ascending=False)
    mine = mine[mine.groupby(["Team", "position"]).cumcount() < mine["position"].map(GRADE_STARTERS).fillna(0)]
    grade = mine.groupby("Team")["grade"].mean()
    wins = pd.read_csv(path).set_index("Team")["Wins"]
    both = pd.concat([grade, wins], axis=1).dropna()
    if len(both) < 8 or both["grade"].std() == 0 or both["Wins"].std() == 0:
        return {}
    return {"wins_per_grade_point": float(np.polyfit(both["grade"], both["Wins"], 1)[0]),
            "wins_explained_by_grade": float(np.corrcoef(both["grade"], both["Wins"])[0, 1] ** 2),
            "team_grade_spread": float(both["grade"].max() - both["grade"].min())}


def _engine_fit_metrics(year):
    """Ce que l'œil des GM change : écart de force « moteur » des effectifs (Players/engine_weights.csv), part des victoires qu'il explique, et lien avec l'œil du GM de l'équipe."""
    from Teams import engine_fit
    path = f"Games/{year}/season_standings.csv"
    weights = engine_fit.engine_weights()
    if not os.path.exists(path) or not weights:
        return {}
    _, _, _, mine = _roster_frames()
    mine = mine.sort_values("grade", ascending=False)
    mine = mine[mine.groupby(["Team", "position"]).cumcount() < mine["position"].map(GRADE_STARTERS).fillna(0)]
    scales = engine_fit.position_scales()
    parts = []
    for pos, w in weights.items():
        sub = mine[mine["position"] == pos]
        if len(sub):
            parts.append(scales.get(pos, 0.1) * sub.assign(engine=sum(wt * sub[a].fillna(40.0) for a, wt in w.items() if a in sub)).groupby("Team")["engine"].mean())
    if not parts:
        return {}
    engine = pd.concat(parts, axis=1).sum(axis=1)                       # points de marge par match attendus de la composition des titulaires
    wins = pd.read_csv(path).set_index("Team")["Wins"]
    both = pd.concat([engine.rename("engine"), wins], axis=1).dropna()
    out = {"engine_score_std": float(both["engine"].std())}
    if len(both) >= 8 and both["Wins"].std() > 0:
        out["wins_explained_by_engine"] = float(np.corrcoef(both["engine"], both["Wins"])[0, 1] ** 2)
        fits = pd.Series({t: float(v) for t, v in engine_fit.team_fits().items()}).reindex(both.index).dropna()
        if len(fits) >= 8 and fits.std() > 0:
            out["gm_eye_engine_corr"] = float(np.corrcoef(fits, both.loc[fits.index, "engine"])[0, 1])
            out["gm_eye_wins_corr"] = float(np.corrcoef(fits, both.loc[fits.index, "Wins"])[0, 1])
    return out


def _college_metrics():
    from Game import college_staff
    df = college_staff.load()
    return {"college_coaches": int(len(df)), "college_new_this_season": int((df["since"] == df["since"].max()).sum()) if len(df) else 0}


def _read_events(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _feature_metrics(year):
    """
    Nouvelles features de la semaine de jeu : 7 situations (réussite = premier down ou touchdown, comme le conseil du staff), no huddle, audibles du staff, usure
    (l'endurance baisse au-delà de 55) et playoffs (les blessés d'une ronde ne rejouent pas la suivante, les équipes qui jouent plus sont plus usées).
    """
    from FootballEngine import situations as SIT
    regular, playoff = [], {}
    for name in glob.glob(f"Games/{year}/GameLogs/*_events.json"):
        gid = os.path.basename(name)[:-len("_events.json")]          # « 12 » en saison régulière, « WC_1 », « DR_2 », « CCG_AFC », « SB » en playoffs
        if gid.isdigit():
            regular.append(name)
        else:
            playoff[gid] = name
    out = {}
    if regular:
        count = {s: [0, 0] for s in SIT.SITUATIONS}
        plays = nh = aud = 0
        ay = [0.0, 0]                                           # audible appelé (« ok »)
        oy = [0.0, 0]                                           # audible possible mais oublié (« forgot ») : même moment, seule la décision diffère
        for name in regular:
            for e in _read_events(name):
                if e.get("type") not in ("run", "pass", "sack"):
                    continue
                st, call = e.get("situation") or {}, e.get("offense_call") or {}
                plays += 1
                nh += bool(call.get("no_huddle"))
                aud += bool(call.get("audible"))
                info = call.get("audible_info") or {}
                if info.get("offense") and not info.get("defense"):      # l'attaque seule a pu changer de jeu (la défense n'a pas bougé)
                    bucket = ay if info["offense"].get("result") == "ok" else oy
                    bucket[0] += e.get("yards") or 0
                    bucket[1] += 1
                try:
                    sit = SIT.classify(int(st["down"]), int(st["distance"]), int(st["yard_line"]), int(st["quarter"]), int(st["clock"]), call.get("clock_mode"))
                except (KeyError, TypeError, ValueError):
                    continue
                if sit in count:
                    count[sit][0] += 1
                    count[sit][1] += int(bool(e.get("first_down") or e.get("touchdown")))
        for sit, (n, ok) in count.items():
            out[f"sit_{sit}_plays_per_game"] = n / (2.0 * len(regular))
            out[f"sit_{sit}_rate"] = ok / n if n >= SITUATION_MIN_PLAYS else None
        out["no_huddle_share"] = 100.0 * nh / plays if plays else None
        out["audible_share"] = 100.0 * aud / plays if plays else None
        out["audible_yards_gap"] = ay[0] / ay[1] - oy[0] / oy[1] if ay[1] >= 200 and oy[1] else None
    if os.path.exists("Players/player_status.csv") and os.path.exists("Rosters/roster_table.csv"):
        status = pd.read_csv("Players/player_status.csv")
        roster = pd.read_csv("Rosters/roster_table.csv")
        if "wear" in status.columns:
            wear = roster.merge(status[["player_id", "wear"]], left_on="player", right_on="player_id")
            out["wear_mean"] = float(wear["wear"].mean())
            out["wear_over_55_share"] = float((wear["wear"] > 55).mean() * 100)
            if playoff and os.path.exists("Teams/team_info.csv"):
                names = list(pd.read_csv("Teams/team_info.csv", sep=";")["Team"])
                teams_in = set()
                for name in playoff.values():
                    for e in _read_events(name):
                        sit = e.get("situation") or {}
                        teams_in.update(t for t in (sit.get("offense"), sit.get("defense")) if t)
                wear["in"] = wear["team"].map(lambda i: names[int(i)] in teams_in if str(i).isdigit() and int(i) < len(names) else False)
                if wear["in"].any() and (~wear["in"]).any():
                    out["playoff_wear_gap"] = float(wear.loc[wear["in"], "wear"].mean() - wear.loc[~wear["in"], "wear"].mean())
    if playoff:
        order = {"WC": 0, "DR": 1, "CCG": 2, "SB": 3}
        rounds = {}
        for gid, name in playoff.items():
            rounds.setdefault(order.get(gid.split("_")[0].upper(), 9), []).append(name)
        hurt, back, injuries = set(), 0, 0            # hurt : blessés des rondes précédentes ; ils ne doivent pas être sur le terrain à la ronde suivante
        for r in sorted(rounds):
            seen, new = set(), set()
            for name in rounds[r]:
                for e in _read_events(name):
                    for side in ("offense", "defense"):
                        seen.update(str(p) for p in ((e.get("on_field") or {}).get(side) or []))
                    who = ((e.get("players") or {}).get("player") or {}).get("id")
                    if e.get("type") == "injury" and who:
                        new.add(str(who))
                        injuries += 1
            back += len(hurt & seen)
            hurt |= new
        out["playoff_injured_played"] = back
        out["playoff_injuries_per_game"] = injuries / len(playoff)
    return out


def _injury_metrics():
    if not os.path.exists("Players/player_status.csv"):
        return {}
    status = pd.read_csv("Players/player_status.csv")
    rostered = set(pd.read_csv("Rosters/roster_table.csv")["player"])
    hurt = status[status["player_id"].isin(rostered)]
    return {"injured_players_per_team": float((hurt["injury_total"] > 0).sum() / 32.0), "weeks_missed_per_team": float(hurt["injury_total"].sum() / 32.0)}


def extra_metrics(year, champion=None):
    out = {}
    for part in (lambda: _results_metrics(year), lambda: _stats_metrics(year), lambda: _qb_metrics(year), lambda: _event_metrics(year), lambda: _domination_metrics(year), _integrity_metrics,
                 lambda: _slope_metrics(year), lambda: _engine_fit_metrics(year), _college_metrics, _injury_metrics, lambda: _feature_metrics(year)):
        try:
            out.update(part())
        except (OSError, KeyError, ValueError) as exc:                 # un contrôle qui échoue ne doit jamais tuer un run de 25 saisons
            print(f"WARNING: health check measure failed ({type(exc).__name__}: {str(exc)[:200]})", flush=True)
    return out


def extra_alerts(history):
    out = []
    if len(history) == 0:
        return out
    for key, (lo, hi, label) in THRESHOLDS.items():
        if key not in history or not history[key].notna().any():
            continue
        value = float(history[key].dropna().tail(MEAN_SEASONS).mean())
        if lo is not None and value < lo:
            out.append(f"{label} too low: {value:.2f} (minimum {lo}, mean of the last {MEAN_SEASONS} seasons)")
        if hi is not None and value > hi:
            out.append(f"{label} too high: {value:.2f} (maximum {hi}, mean of the last {MEAN_SEASONS} seasons)")
    if "qb_rating_max" in history:
        for _, row in history[history["qb_rating_max"] >= QB_ABSURD_RATING].iterrows():
            out.append(f"Passer rating too high in {int(row['year'])}: {row['qb_rating_max']:.0f}" + (f" by a quarterback noted {row['qb_rating_max_note']:.0f}" if pd.notna(row.get("qb_rating_max_note")) else "")
                       + f" (limit {QB_ABSURD_RATING:.0f}, NFL record 122.5)")
    try:
        from FootballEngine import situations as SIT
        for sit in SIT.SITUATIONS:
            col = f"sit_{sit}_rate"
            if col in history and history[col].notna().any():
                value, ref = float(history[col].dropna().tail(MEAN_SEASONS).mean()), SIT.LEAGUE_SUCCESS[sit]
                if abs(value - ref) > SITUATION_TOLERANCE:
                    out.append(f"Situation {SIT.LABELS[sit]}: success rate {value:.2f} against the league reference {ref:.2f} (tolerance {SITUATION_TOLERANCE}, mean of the last {MEAN_SEASONS} seasons)")
    except ImportError:
        pass
    for key, label in (("dom_perfect", "Undefeated regular seasons"), ("dom_winless", "Winless regular seasons")):
        if key in history and history[key].fillna(0).sum() > 0:
            out.append(f"{label}: {int(history[key].fillna(0).sum())} over {len(history)} seasons")
    if "champion" in history:
        streak, best, who = 0, 0, None
        previous = None
        for champion in history["champion"]:
            streak = streak + 1 if champion == previous else 1
            previous = champion
            if streak > best:
                best, who = streak, champion
        if best >= 3:
            out.append(f"Dynasty: {who} won {best} titles in a row")
    last = history.iloc[-1]
    for key, label in INTEGRITY.items():
        value = last.get(key)
        if value is not None and pd.notna(value) and value > 0:
            out.append(f"Data: {label}: {int(value)}")
    return out
