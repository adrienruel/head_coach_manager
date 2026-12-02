"""
Santé de la ligue sur plusieurs saisons : mesures par saison, alertes de dérive, rapport CSV (+ graphique si matplotlib).

    python -m Game.league_health 20      # simule 20 saisons sans interface (long : plusieurs heures) et écrit le rapport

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

import numpy as np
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
    "pick_share_max": (None, 0.12),
    "points_per_team": (17.0, 29.0),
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


def season_metrics(year, standings, champion, roster, contracts, capital, cap, points_per_team=None, top_qb_yards=None):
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
    return {
        "year": year, "wins_std": float(wins.std(ddof=0)), "best_wins": int(wins.max()), "champion": champion,
        "payroll_ratio": float(payroll.mean() / cap), "teams_over_cap": int((payroll > cap * 1.0).sum()),
        "starter_age": float(starters["age"].mean()), "share_33_plus": float((roster["age"] >= 33).mean()),
        "starter_grade": float(starters["grade"].mean()), "grade_p95": float(roster["grade"].quantile(0.95)),
        "pick_share_max": float(shares.max()) if len(shares) else 0.0, "pick_gini": gini(shares.values),
        "points_per_team": points_per_team, "top_qb_yards": top_qb_yards,
    }


def alerts(history):
    """
    Liste d'alertes (texte) à partir de l'historique des mesures (DataFrame, une ligne par saison, ordre chronologique).
    Ne regarde que la dernière saison, sauf pour les tendances (champions récents, dérive de la note des titulaires).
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
            out.append(f"{label} trop bas : {value:.2f} (minimum {lo})")
        if hi is not None and value > hi:
            out.append(f"{label} trop haut : {value:.2f} (maximum {hi})")

    check("wins_std", float(last["wins_std"]), "Écart-type des victoires")
    check("payroll_ratio", float(last["payroll_ratio"]), "Masse salariale / plafond")
    check("teams_over_cap", int(last["teams_over_cap"]), "Équipes au-dessus du plafond")
    check("starter_age", float(last["starter_age"]), "Âge moyen des titulaires")
    check("share_33_plus", float(last["share_33_plus"]), "Part des 33 ans et plus")
    check("pick_share_max", float(last["pick_share_max"]), "Part max du capital de picks")
    if "points_per_team" in history and history["points_per_team"].notna().any():
        check("points_per_team", float(last["points_per_team"]), "Points par équipe")
    recent = history["champion"].dropna().tail(5)
    if len(recent) >= 5 and recent.nunique() < THRESHOLDS["champions_last5"][0]:
        out.append(f"Dynastie : seulement {recent.nunique()} champions différents sur les 5 dernières saisons ({', '.join(recent)})")
    if len(history) >= 4:
        drift = float(history["starter_grade"].iloc[-1] - history["starter_grade"].iloc[0])
        check("starter_grade_drift", drift, "Dérive de la note des titulaires depuis la 1re saison")
    return out


def write_report(history, directory=None):
    directory = directory or REPORT_DIR
    os.makedirs(directory, exist_ok=True)
    history.to_csv(os.path.join(directory, "league_health.csv"), index=False)
    problems = alerts(history)
    with open(os.path.join(directory, "league_health.txt"), "w", encoding="utf-8") as f:
        f.write(f"Saisons simulées : {len(history)}\n")
        f.write("ALERTES :\n" + ("\n".join(f"  - {a}" for a in problems) if problems else "  aucune") + "\n\n")
        f.write(history.round(3).to_string(index=False))
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, axes = plt.subplots(2, 3, figsize=(13, 6))
        for ax, (col, title) in zip(axes.flat, [("wins_std", "Parité (écart-type des victoires)"), ("payroll_ratio", "Masse salariale / plafond"),
                                                 ("starter_age", "Âge moyen des titulaires"), ("starter_grade", "Note moyenne des titulaires"),
                                                 ("pick_share_max", "Part max du capital de picks"), ("points_per_team", "Points par équipe")]):
            ax.plot(history["year"], history[col], marker="o")
            ax.set_title(title, fontsize=10)
            ax.grid(alpha=.3)
        fig.tight_layout()
        fig.savefig(os.path.join(directory, "league_health.png"), dpi=110)
    except Exception:  # noqa: BLE001 - le graphique est facultatif
        pass
    return problems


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
    qb_yards = None
    stats_path = f"Games/{year}/player_stats.csv"
    if os.path.exists(stats_path):
        qb_yards = float(pd.read_csv(stats_path).groupby("player_id")["pass_yds"].sum().max())
    return season_metrics(year, standings, champion, rt, contracts, capital, economy.salary_cap(year), points, qb_yards)


def run(first_year, seasons, progress=print):
    """Simule `seasons` saisons (sans interface) et mesure chacune ; retourne l'historique."""
    from Game import headless
    rows = []
    for year in range(first_year, first_year + seasons):
        headless.play_season(year, progress)
        rows.append(collect(year))
        write_report(pd.DataFrame(rows))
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
    inplace = "--inplace" in sys.argv                       # ancien comportement : travaille directement dans les dossiers du jeu
    n = int(args[0]) if args else 5
    sandbox = None
    REPORT_DIR = os.path.join(root, "Game", "reports")
    if not inplace:
        sandbox = make_sandbox(root)
        os.chdir(sandbox)
        print(f"Simulation isolée dans {sandbox} (vos fichiers ne sont pas touchés ; --inplace pour travailler dessus).", flush=True)
    try:
        from Game import core, headless
        headless.install_retrying_writes()
        first = core.last_played_season() + 1
        headless.play_offseason(first)
        history = run(first, n)
        for line in alerts(history):
            print("ALERTE :", line)
    finally:
        if sandbox:
            import shutil
            os.chdir(root)
            shutil.rmtree(sandbox, ignore_errors=True)
