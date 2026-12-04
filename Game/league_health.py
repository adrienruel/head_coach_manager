"""
Santé de la ligue sur plusieurs saisons : mesures par saison, alertes de dérive, rapport CSV (+ graphique si matplotlib).

    python -m Game.league_health         # simule 25 saisons (DEFAULT_SEASONS) sans interface (long : plusieurs heures) et écrit le rapport
    python -m Game.league_health 5       # nombre de saisons au choix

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
    # capital de picks = valeur des picks des 3 prochaines drafts. Équilibre parfait : 3,1 % par équipe (1/32) ; en NFL, l'équipe la mieux dotée tourne autour de 5-6 %
    # (deux ou trois 1ers tours en plus), au-delà de 9 % c'est une dynastie de picks (le plafond d'acquisition des IA est 8 %, plus un peu d'appréciation des picks) ;
    # sous 4 % le marché des picks est mort (personne n'échange). Gini : ~0,10-0,25 en NFL ; 0 = égalité parfaite.
    "pick_share_max": (0.04, 0.09), "pick_gini": (0.05, 0.30),
    "points_per_team": (17.0, 29.0),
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
    if "team" in per_game.columns and "targets" in per_game.columns:      # part des cibles de son équipe prise par un seul receveur
        team_of = per_game.drop_duplicates("player_id").set_index("player_id")["team"]
        team_targets = per_game.groupby("team")["targets"].sum()
        share = tot["targets"] / tot.index.map(team_of).map(team_targets).values.clip(1)
        out["stat_max_target_share"] = float(share.max())
    total_pass = float(tot["pass_yds"].sum())
    out["stat_rec_vs_pass_yds"] = float(tot["rec_yds"].sum() / total_pass) if total_pass else None
    return out


def season_metrics(year, standings, champion, roster, contracts, capital, cap, points_per_team=None, top_qb_yards=None, player_stats=None):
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
        "pick_top_team": str(shares.idxmax()) if len(shares) else "",
        "points_per_team": points_per_team, "top_qb_yards": top_qb_yards,
        **player_stat_metrics(player_stats),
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
    check("pick_gini", float(last["pick_gini"]), "Inégalité du capital de picks (Gini)")
    if "points_per_team" in history and history["points_per_team"].notna().any():
        check("points_per_team", float(last["points_per_team"]), "Points par équipe")
    for key, label in (("stat_max_rec_yds", "Yards de réception du meilleur receveur"), ("stat_max_rec", "Réceptions du meilleur receveur"),
                       ("stat_max_targets", "Cibles du premier receveur"), ("stat_max_rush_yds", "Yards de course du meilleur coureur"),
                       ("stat_max_pass_yds", "Yards à la passe du meilleur QB"), ("stat_max_pass_td", "TD à la passe du meilleur QB"),
                       ("stat_max_sacks", "Sacks du meilleur défenseur"), ("stat_max_ints", "Interceptions du meilleur défenseur"),
                       ("stat_max_target_share", "Part des cibles d'un seul receveur"), ("stat_rec_vs_pass_yds", "Yards de réception / yards de passe")):
        if key in history and pd.notna(last.get(key)):
            check(key, float(last[key]), label)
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
    qb_yards, per_game = None, None
    stats_path = f"Games/{year}/player_stats.csv"
    if os.path.exists(stats_path):
        per_game = pd.read_csv(stats_path)
        qb_yards = float(per_game.groupby("player_id")["pass_yds"].sum().max())
    return season_metrics(year, standings, champion, rt, contracts, capital, economy.salary_cap(year), points, qb_yards, per_game)


def export_state(directory, last_year=None):
    """Copie les données de la ligue (sans journaux de match ni records) : état de départ d'un nouveau preset de base (voir Game/make_base.py)."""
    import shutil
    if os.path.isdir(directory):
        shutil.rmtree(directory, ignore_errors=True)
    for folder in ("Players", "Rosters", "Teams", "Coaches", "Draft"):
        if os.path.isdir(folder):
            shutil.copytree(folder, os.path.join(directory, folder), ignore=shutil.ignore_patterns("__pycache__", "*.py", "*.pyc", "*.xlsx"))
    for year in ([last_year, last_year - 1] if last_year else []):          # classement et résultats des deux dernières saisons (sans journaux de match)
        src = os.path.join("Games", str(year))
        if os.path.isdir(src):
            shutil.copytree(src, os.path.join(directory, "Games", str(year)), ignore=shutil.ignore_patterns("GameLogs"), dirs_exist_ok=True)


DEFAULT_SEASONS = 25


def run(first_year, seasons, progress=print, export_after=None, export_dir=None):
    """
    Simule `seasons` saisons (sans interface) et mesure chacune ; retourne l'historique.
    export_after = N : à la fin de la N-ième saison (avant l'intersaison suivante), l'état des données est copié dans `export_dir`.
    """
    from Game import headless
    rows = []
    for year in range(first_year, first_year + seasons):
        headless.play_season(year, progress)
        rows.append(collect(year))
        write_report(pd.DataFrame(rows))
        if export_after and export_dir and len(rows) == export_after:
            export_state(export_dir, year)
            with open(os.path.join(export_dir, "export.json"), "w", encoding="utf-8") as f:
                f.write('{"last_season": %d, "seasons": %d}' % (year, len(rows)))
            progress(f"État après {len(rows)} saisons exporté dans {export_dir}")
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
    inplace = "--inplace" in sys.argv                       # ancien comportement : travaille directement dans les dossiers du jeu
    n = int(args[0]) if args else DEFAULT_SEASONS
    for stream in (sys.stdout, sys.stderr):                 # sortie redirigée sous Windows : évite l'UnicodeEncodeError sur les emojis
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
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
        history = run(first, n, export_after=export_after, export_dir=os.path.join(root, "Game", "reports", "etat_exporte") if export_after else None)
        for line in alerts(history):
            print("ALERTE :", line)
    finally:
        if sandbox:
            import shutil
            os.chdir(root)
            shutil.rmtree(sandbox, ignore_errors=True)
