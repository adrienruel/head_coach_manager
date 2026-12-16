"""
Bilan des head coachs IA : de quoi juger un entraîneur au-delà de ses victoires de saison régulière.

On garde, par saison, les victoires, la qualification en playoffs et les matchs de playoffs gagnés de chaque head coach (Coaches/hc_record.csv).
`firing_prob` corrige la probabilité de licenciement de base (fonction des victoires) :
  * stagnation : 3-4 saisons avec le même coach, des victoires mais aucun match de playoffs gagné -> virable ;
  * équipe « win now » (philosophie Value_Now ou effectif qui gagne 10 matchs) : chaque saison sans victoire en playoffs ajoute une pression ;
  * crédit : des victoires en playoffs récentes protègent (finale de conférence ou mieux la dernière saison : presque intouchable) ;
  * usure : au-delà de TENURE_FROM saisons dans le même club, le risque de départ monte (retraite, démission, promotion).
"""
import os

import pandas as pd

PATH = "Coaches/hc_record.csv"
COLS = ["Team", "Coach", "Year", "Wins", "Playoffs", "PlayoffWins"]
WINDOW = 4
STAGNATION = {3: 0.12, 4: 0.28}                  # saisons sans victoire en playoffs (avec >= STAGNATION_WINS victoires de moyenne)
STAGNATION_WINS = 9.0
WIN_NOW_STEP, WIN_NOW_MISSED, WIN_NOW_CAP = 0.08, 0.15, 0.45
CREDIT_PLAYOFF_WINS, CREDIT_FACTOR = 2, 0.6      # >= 2 victoires en playoffs sur la fenêtre : probabilité x 0.6
CHAMPIONSHIP_FACTOR = 0.2                        # finale de conférence ou plus la dernière saison
TENURE_FROM, TENURE_STEP = 8, 0.02
MAX_PROB = 0.95
PLAYOFF_FILES = ("wildcard_round_results.csv", "divisional_round_results.csv", "conference_round_results.csv", "super_bowl_result.csv")


def playoff_wins(season_dir):
    """({équipe: matchs de playoffs gagnés}, {équipe: tour atteint 0-4 (finale = 4)}) pour une saison jouée."""
    wins, reached = {}, {}
    for i, name in enumerate(PLAYOFF_FILES):
        path = os.path.join(season_dir, name)
        if not os.path.exists(path):
            continue
        for r in pd.read_csv(path).itertuples():
            for t in (r.Home, r.Away):
                reached[t] = max(reached.get(t, 0), i + 1)
            winner = r.Home if r.Home_Score > r.Away_Score else r.Away
            wins[winner] = wins.get(winner, 0) + 1
    return wins, reached


def load():
    if os.path.exists(PATH):
        return pd.read_csv(PATH)
    return pd.DataFrame(columns=COLS)


def record_season(year, standings, hc_by_team, season_dir):
    """Ajoute la saison `year` (déjà jouée) pour le head coach de chaque équipe ; remplace une saison déjà enregistrée."""
    wins, reached = playoff_wins(season_dir)
    rows = [{"Team": r.Team, "Coach": hc_by_team.get(r.Team), "Year": year, "Wins": int(r.Wins), "Playoffs": int(r.Team in reached),
             "PlayoffWins": int(wins.get(r.Team, 0))} for r in standings.itertuples() if hc_by_team.get(r.Team)]
    df = load()
    df = df[df["Year"] != year]
    df = pd.concat([df, pd.DataFrame(rows, columns=COLS)], ignore_index=True)
    df.to_csv(PATH, index=False)
    return df


def tenure_rows(df, team, coach):
    """Saisons de ce coach dans cette équipe, des plus récentes aux plus anciennes (consécutives)."""
    return df[(df["Team"] == team) & (df["Coach"] == coach)].sort_values("Year", ascending=False)


def firing_prob(base, rows, win_now):
    """Probabilité de licenciement corrigée. `rows` : bilan du coach dans l'équipe (récent d'abord) ; """
    if rows is None or not len(rows):
        return float(base)
    p = float(base)
    recent = rows.head(WINDOW)
    n = len(recent)
    total_pw = int(recent["PlayoffWins"].sum())
    avg_wins = float(recent["Wins"].mean())
    if total_pw == 0 and avg_wins >= STAGNATION_WINS:
        p += max((v for k, v in STAGNATION.items() if n >= k), default=0.0)       # des victoires mais jamais de playoffs gagnés
    if win_now:
        streak = 0
        for r in recent.itertuples():
            if r.PlayoffWins == 0:
                streak += 1
            else:
                break
        press = streak * WIN_NOW_STEP + (WIN_NOW_MISSED if not int(recent.iloc[0]["Playoffs"]) else 0.0)
        p += min(WIN_NOW_CAP, press)
    if int(recent.iloc[0]["PlayoffWins"]) >= 2:                       # finale de conférence atteinte la dernière saison
        p *= CHAMPIONSHIP_FACTOR
    elif total_pw >= CREDIT_PLAYOFF_WINS:
        p *= CREDIT_FACTOR
    seasons = len(rows)
    if seasons > TENURE_FROM:
        p += TENURE_STEP * (seasons - TENURE_FROM)
    return float(min(MAX_PROB, max(0.0, p)))


def is_win_now(philosophy, recent_wins):
    """Une équipe attend des playoffs si sa philosophie est Value_Now ou si elle gagne au moins 10 matchs de moyenne."""
    return philosophy == "Value_Now" or (len(recent_wins) > 0 and sum(recent_wins) / len(recent_wins) >= 10.0)
