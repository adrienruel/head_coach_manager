"""
Reconstruit le preset de base (« Ligue de départ ») à partir de l'état final d'une longue simulation, sans reprendre les records.

    python -m Game.league_health 25 --export-state-at=15      # simule 25 saisons et exporte l'état après la 15e dans Game/reports/etat_exporte
    python -m Game.make_base [dossier exporté] [--start-year=2026]   # fabrique le preset de base (+ « intersaison prête » + scénarios) depuis cet export
    python -m Game.make_base --scenarios-only [id ...]               # reconstruit seulement les scénarios (qb_out, playoff_race démarrent déjà en pleine saison)

Ce qui est repris : joueurs, effectifs, contrats, picks, coachs, GM, scouts, besoins, philosophies, programmes universitaires (CSV de données).
Ce qui est volontairement laissé de côté : records et Hall of Fame (retired_players.csv, statistiques des saisons passées), forme / blessures,
compositions, listes IR / équipe d'entraînement, séances de scouting de l'utilisateur, saison universitaire en cours, journaux de match.
Les anciens presets (base, prête, scénarios) sont rangés dans Game/presets_old/<date>/ (rien n'est supprimé) ; les scénarios se reconstruisent
au prochain lancement. L'« intersaison prête » est recalculée dans un dossier temporaire (la partie en cours n'est pas touchée).
"""
import json
import os
import shutil
import sys
import tempfile
from datetime import datetime

DATA_FOLDERS = ["Players", "Rosters", "Teams", "Coaches", "Draft"]
# état de partie et historique qui ne doivent pas entrer dans un preset de départ
STATE_AND_RECORDS = ["Players/retired_players.csv", "Players/player_status.csv", "Rosters/roster_flags.csv", "Rosters/depth_chart.csv", "Rosters/st_depth.csv",
                     "Players/career_stats.csv", "Players/playbook_mastery.csv", "Teams/base_offense.csv", "Teams/base_defense.csv", "Teams/playbook_staff.csv", "Teams/film.json", "Teams/coach_books.json", "Teams/st_readiness.csv", "Teams/situational_readiness.csv", "Teams/situational_focus.csv",
                     "Players/suspensions.csv", "Players/conduct_log.csv", "Players/character_known.csv", "Teams/team_chemistry.csv", "Draft/user_scouting.csv", "Draft/college_class.csv", "Draft/college_games.csv", "Draft/college_standings.csv", "Draft/college_stats.csv",
                     "Players/hall_of_fame.csv", "Players/hof_ballot.csv", "Players/season_honors.csv", "Players/champions.csv", "Players/champion_rosters.csv", "Players/grade_history.csv",
                     "Players/memories.csv", "Players/memory_watch.csv", "Players/hidden_traits.csv", "Draft/legends_seen.csv", "Players/personas.csv", "Players/stories.csv"]      # + mémoire de la ligue (Hall of Fame, honneurs, champions) : un nouveau départ repart sans histoire
PLAYBOOK_FILES = ["Players/playbook_mastery.csv", "Teams/base_offense.csv", "Teams/base_defense.csv", "Teams/playbook_staff.csv"]      # connaissance des jeux : gardée par un rebase de cycle
KEEP_GAME_FILES_EXCEPT = ("player_stats.csv", "awards.json", "tendencies.json")       # statistiques et trophées d'une saison : ils nourrissent les records, pas repris


def _read_export(export_dir):
    with open(os.path.join(export_dir, "export.json"), encoding="utf-8") as f:
        return json.load(f)


def clean_export(export_dir, target, keep_playbook=False):
    """Copie l'export dans `target` sans l'état de partie ni l'historique ; ne garde des saisons jouées que les classements / résultats."""
    for folder in DATA_FOLDERS:
        src = os.path.join(export_dir, folder)
        if os.path.isdir(src):
            shutil.copytree(src, os.path.join(target, folder), ignore=shutil.ignore_patterns("__pycache__", "*.py", "*.pyc"))
    for rel in STATE_AND_RECORDS:
        if keep_playbook and rel in PLAYBOOK_FILES:
            continue
        path = os.path.join(target, rel)
        if os.path.exists(path):
            os.remove(path)
    games_src, games_dst = os.path.join(export_dir, "Games"), os.path.join(target, "Games")
    if os.path.isdir(games_src):
        shutil.copytree(games_src, games_dst, ignore=shutil.ignore_patterns("GameLogs", *KEEP_GAME_FILES_EXCEPT))


def realign_potentials(target):
    """
    Ramène le potentiel des joueurs de 25 ans et plus vers leur niveau (voir Players/development.align_potentials) dans l'état exporté : une simulation
    lancée avant cette règle contient des vétérans en déclin qui gardent un potentiel de jeune. Retourne le nombre de joueurs dont le potentiel baisse.
    """
    import pandas as pd
    from Players import development
    from Players.players_progression import _weights_by_position, compute_grades
    ratings_path, pot_path = (os.path.join(target, "Players", f) for f in ("all_players_ratings.csv", "all_players_potentials.csv"))
    if not (os.path.exists(ratings_path) and os.path.exists(pot_path)):
        return 0
    ratings, pot = pd.read_csv(ratings_path), pd.read_csv(pot_path)
    attributes = pd.read_csv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Players", "attribute_cat.csv"), sep=";")
    weights = pd.read_csv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Players", "Players_weights.csv"), sep=";")
    aligned = development.align_potentials(ratings, pot, attributes)
    changed = int(((aligned[attributes["Attribute"].tolist()].fillna(-1) != pot[attributes["Attribute"].tolist()].fillna(-1)).any(axis=1)).sum())
    aligned["potential_grade"] = compute_grades(aligned, _weights_by_position(weights))
    aligned.to_csv(pot_path, index=False)
    return changed


def shift_to_start_year(target, last_season, start_year):
    """
    Renomme les saisons : la ligue exportée « après la saison `last_season` » repart en `start_year` (donc après la saison start_year - 1).
    Les années des picks et des dossiers de saison avancent d'autant ; les montants en dollars (contrats, salaires des coachs) sont ramenés à l'échelle
    de l'inflation de la nouvelle année (le plafond est lié à l'année : sans cela tout serait hors plafond). Retourne le facteur appliqué.
    """
    import pandas as pd
    from Game import economy
    delta = (start_year - 1) - last_season
    factor = economy.inflation(start_year) / economy.inflation(last_season + 1)

    def edit(rel, fn):
        path = os.path.join(target, rel)
        if os.path.exists(path):
            df = pd.read_csv(path)
            fn(df)
            df.to_csv(path, index=False)

    edit("Rosters/contracts.csv", lambda df: df.__setitem__("Offer", (df["Offer"] * factor).round(-3).astype(int)))
    for rel in ("Coaches/team_coaches.csv", "Coaches/expired.csv"):
        edit(rel, lambda df: df.__setitem__("salary", (df["salary"] * factor).round(-3).astype(int)) if "salary" in df.columns else None)
    edit("Rosters/draft_capital.csv", lambda df: df.__setitem__("Year", df["Year"].astype(int) + delta))
    games = os.path.join(target, "Games")
    if os.path.isdir(games):
        for d in sorted((d for d in os.listdir(games) if d.isdigit()), key=int, reverse=(delta > 0)):
            os.rename(os.path.join(games, d), os.path.join(games, str(int(d) + delta)))
    return factor


def trim_pick_window(target, year):
    """Le preset ne garde que 3 drafts de picks (celle de `year` et les 2 suivantes) : c'est la fenêtre échangeable."""
    import pandas as pd
    path = os.path.join(target, "Rosters", "draft_capital.csv")
    if os.path.exists(path):
        df = pd.read_csv(path)
        df[df["Year"] <= year + 2].to_csv(path, index=False)


def cap_pick_holdings(target):
    """
    Les picks échangés pendant la simulation restent à leur propriétaire (les équipes qui ont échangé leurs picks contre des joueurs gardent cet écart),
    sauf l'excédent au-delà du plafond de Draft.trading.PICK_COUNT_LIMIT x la moyenne : les moins bons picks en trop retournent à l'équipe d'origine.
    Retourne le nombre de picks rendus.
    """
    import pandas as pd
    from Draft import trading
    path = os.path.join(target, "Rosters", "draft_capital.csv")
    if not os.path.exists(path):
        return 0
    df = pd.read_csv(path)
    if not {"Team", "Owner", "Value"} <= set(df.columns):
        return 0
    cap = int(trading.PICK_COUNT_LIMIT * len(df) / max(1, df["Team"].nunique()))
    moved = 0
    for team, n in df["Owner"].value_counts().items():
        if n <= cap:
            continue
        mine = df[(df["Owner"] == team) & (df["Team"] != team)].sort_values("Value")
        for idx in mine.index[: n - cap]:
            df.loc[idx, "Owner"] = df.loc[idx, "Team"]
            moved += 1
    df.to_csv(path, index=False)
    return moved


def reset_draft_capital(target):
    """Chaque équipe repart avec tous ses propres picks : le capital de picks hérité d'une longue simulation est très inégal (l'inégalité vient du point de départ)."""
    import pandas as pd
    path = os.path.join(target, "Rosters", "draft_capital.csv")
    if os.path.exists(path):
        df = pd.read_csv(path)
        if {"Team", "Owner"} <= set(df.columns):
            df["Owner"] = df["Team"]
            df.to_csv(path, index=False)


def archive_old_presets(preset_dir="Game/presets", archive_root="Game/presets_old"):
    """Range les presets de départ (base, prête, scénarios) dans Game/presets_old/<date>/ ; les sauvegardes de parties restent en place."""
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    moved = []
    if not os.path.isdir(preset_dir):
        return moved
    for name in sorted(os.listdir(preset_dir)):
        if name == "base" or name == "ready" or name.startswith("scenario_"):
            dest = os.path.join(archive_root, stamp, name)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            shutil.move(os.path.join(preset_dir, name), dest)
            moved.append(name)
    return moved


def build_base(export_dir, label=None, start_year=None, reset_picks=False, keep_playbook=False):
    """
    Crée le preset « base » depuis `export_dir`. Retourne ses métadonnées. À lancer depuis la racine du projet.
    start_year : renomme les saisons pour que la ligue démarre cette année-là (ex. 2026) ; sinon l'année qui suit la dernière saison simulée.
    """
    from Game import presets
    info = _read_export(export_dir)
    last = int(info["last_season"])
    stage = tempfile.mkdtemp(prefix="make_base_")
    try:
        clean_export(export_dir, stage, keep_playbook)
        realign_potentials(stage)
        if start_year and int(start_year) != last + 1:
            shift_to_start_year(stage, last, int(start_year))
            last = int(start_year) - 1
        trim_pick_window(stage, int(start_year) if start_year else last + 1)
        if not reset_picks:
            cap_pick_holdings(stage)
        if reset_picks:                                     # par défaut les picks restent ceux de la simulation (les équipes qui ont échangé gardent leur avantage)
            reset_draft_capital(stage)
        archive_old_presets()
        label = label or f"Starting league (after the season {last}, {info.get('seasons', '?')} years simulated)"
        meta = presets.snapshot(presets.BASE, label, {"phase": "setup", "year": last + 1}, kind="template", data_root=stage)
        games_src = os.path.join(stage, "Games")
        if os.path.isdir(games_src):                                       # classement et résultats de la dernière saison : nécessaires à l'intersaison
            shutil.copytree(games_src, os.path.join(presets._path(presets.BASE), "games"), dirs_exist_ok=True)
        return meta
    finally:
        shutil.rmtree(stage, ignore_errors=True)


def build_ready(progress=print):
    """
    Calcule l'« intersaison prête » depuis le preset de base dans un dossier temporaire (même procédure qu'une nouvelle partie), puis la copie
    dans Game/presets/ready. Demande 1 à 3 minutes. La partie en cours et les données du jeu ne sont pas touchées.
    """
    root = os.getcwd()
    tmp = tempfile.mkdtemp(prefix="make_ready_")
    try:
        os.makedirs(os.path.join(tmp, "Game", "presets"))
        shutil.copytree(os.path.join(root, "Game", "presets", "base"), os.path.join(tmp, "Game", "presets", "base"))
        shutil.copytree(os.path.join(root, "utils"), os.path.join(tmp, "utils"), ignore=shutil.ignore_patterns("__pycache__"))
        for folder in DATA_FOLDERS:
            os.makedirs(os.path.join(tmp, folder), exist_ok=True)
        shutil.copytree(os.path.join(root, "Draft", "generate_prospects"), os.path.join(tmp, "Draft", "generate_prospects"),
                        ignore=shutil.ignore_patterns("__pycache__", "*.py", "*.pyc"), dirs_exist_ok=True)       # la nouvelle partie crée la classe de la prochaine draft (scouting hérité)
        os.chdir(tmp)
        sys.path.insert(0, root)
        from Game import lifecycle, presets
        os.makedirs("Games", exist_ok=True)
        lifecycle.new_game("Patriots", progress, preset=presets.BASE)
        ready = os.path.join(tmp, "Game", "presets", presets.READY)
        os.chdir(root)
        dest = os.path.join(root, "Game", "presets", presets.READY)
        if os.path.isdir(dest):
            shutil.rmtree(dest, ignore_errors=True)
        shutil.copytree(ready, dest, dirs_exist_ok=True)          # rmtree peut échouer à moitié sous OneDrive
    finally:
        os.chdir(root)
        shutil.rmtree(tmp, ignore_errors=True)


def build_scenarios(ids=None, progress=print):
    """
    Prépare les scénarios depuis le preset de base / prêt, dans un dossier temporaire : les presets d'ÉTAPE (Game/presets/scenario_stage_w<semaine>,
    saison déjà jouée jusqu'à la bonne semaine : rien n'est simulé au lancement) et les équipes éligibles de chaque scénario (Game/scenario_eligible.json).
    Les données du jeu et la partie en cours ne sont pas touchées. Demande 1 à 3 minutes par scénario.
    """
    root = os.getcwd()
    from Game import scenarios as sc
    wanted = [k for k in (ids or sc.SCENARIOS) if k != "standard"]
    tmp = tempfile.mkdtemp(prefix="make_scen_")
    try:
        os.makedirs(os.path.join(tmp, "Game", "presets"))
        for name in ("base", "ready"):
            src = os.path.join(root, "Game", "presets", name)
            if os.path.isdir(src):
                shutil.copytree(src, os.path.join(tmp, "Game", "presets", name))
        shutil.copytree(os.path.join(root, "utils"), os.path.join(tmp, "utils"), ignore=shutil.ignore_patterns("__pycache__"))
        for folder in DATA_FOLDERS:
            os.makedirs(os.path.join(tmp, folder), exist_ok=True)
        os.makedirs(os.path.join(tmp, "Games"), exist_ok=True)
        gp = os.path.join(root, "Draft", "generate_prospects")                       # modèles de prospects (lus et réécrits à la création d'une classe)
        shutil.copytree(gp, os.path.join(tmp, "Draft", "generate_prospects"), ignore=shutil.ignore_patterns("__pycache__", "*.py", "*.pyc"))
        os.chdir(tmp)
        sys.path.insert(0, root)
        from Game import lifecycle
        all_eligible = {}
        for week in sorted({sc.stage_of(k) for k in wanted}):
            progress(f"Step: {'offseason' if not week else 'week ' + str(week)}...")
            all_eligible.update(lifecycle.build_stage(week, progress))
            if week:
                dest = os.path.join(root, "Game", "presets", sc.stage_preset(week))
                if os.path.isdir(dest):
                    shutil.rmtree(dest, ignore_errors=True)
                shutil.copytree(os.path.join(tmp, "Game", "presets", sc.stage_preset(week)), dest, dirs_exist_ok=True)
        os.chdir(root)
        sc.save_eligible({k: v for k, v in all_eligible.items() if k in wanted})
        for k in wanted:
            progress(f"  {k} : {len(all_eligible.get(k, []))} Eligible teams ({', '.join(all_eligible.get(k, [])[:6])}...)")
    finally:
        os.chdir(root)
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    os.chdir(root)
    sys.path.insert(0, root)
    if "--scenarios-only" in sys.argv:                  # python -m Game.make_base --scenarios-only [id ...] : reconstruit seulement les scénarios
        build_scenarios([a for a in sys.argv[1:] if not a.startswith("--")] or None)
        sys.exit(0)
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    export = args[0] if args else os.path.join(root, "Game", "reports", "etat_exporte")
    start = next((int(a.split("=")[1]) for a in sys.argv if a.startswith("--start-year=")), None)        # ex. --start-year=2026
    meta = build_base(export, start_year=start, reset_picks="--reset-picks" in sys.argv)
    print(f"Base preset created: {meta['label']} (year {meta['year']})")
    if "--no-ready" not in sys.argv:
        build_ready()
        print("Offseason salary cap recalculated.")
        if "--no-scenarios" not in sys.argv:
            build_scenarios()
            print("Prepared scenarios.")
