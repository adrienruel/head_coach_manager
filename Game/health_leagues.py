"""
Plusieurs ligues indépendantes en parallèle pour le Health check :

    python -m Game.league_health 8 --from-preset --leagues=4      # 4 ligues de 8 saisons en même temps

Une saison dépend de la précédente : une seule ligue n'occupe donc qu'un ou deux coeurs, quel que soit le processeur. Plusieurs ligues de quelques saisons donnent plus de
mesures dans le même temps, et montrent ce qui tient du réglage (présent dans toutes les ligues) ou du hasard (une seule).
Chaque ligue tourne dans son dossier isolé et écrit son rapport habituel dans Game/reports/<nom>/league_1, league_2... ; ce module lance les processus,
puis réunit leurs mesures dans leagues.csv (toutes les saisons) et leagues.txt (moyennes, écart entre ligues, alertes et nombre de ligues concernées).
"""
import os
import subprocess
import sys
import time

import pandas as pd

DEFAULT_NAME = "leagues"
REFUSED = ("--cycle", "--inplace", "--export-state-at")          # ces options réécrivent l'état de départ ou les fichiers du jeu : une seule ligue à la fois
SHOWN = ("points_per_team", "wins_std", "sacks_per_team_game")    # toujours affichées en premier

LATE = (("hof_", 14), ("records_", 10))                           # mesures qui n'ont de sens qu'après ce nombre de saisons (voir league_health.alerts)


def workers_per_league(leagues, cores=None):
    """Processus de match de chaque ligue : les coeurs sont partagés."""
    cores = cores or os.cpu_count() or 4
    return max(1, min(12, cores // max(1, leagues)))


def commands(argv, leagues, name):
    """Ligne de commande de chaque ligue (mêmes options, son propre dossier de rapport, pas d'export d'état : elles se le disputeraient)."""
    bad = [a for a in argv if a.startswith(REFUSED)]
    if bad:
        raise SystemExit(f"--leagues cannot be combined with {', '.join(bad)}.")
    keep = [a for a in argv if not a.startswith(("--leagues=", "--report-dir=")) and a != "--no-export"]
    return [[sys.executable, "-m", "Game.league_health", *keep, "--no-export", f"--report-dir={name}/league_{i}"] for i in range(1, leagues + 1)]


def _seasons_done(folder):
    try:
        return len(pd.read_csv(os.path.join(folder, "league_health.csv"), usecols=["year"]))
    except (OSError, ValueError):
        return 0


def run(argv, leagues, root, progress=print, poll=5.0):
    """Lance les ligues, suit leur avancement, écrit le rapport commun. Retourne le tableau de toutes les saisons (colonne `league`)."""
    name = next((a.split("=", 1)[1] for a in argv if a.startswith("--report-dir=")), "") or DEFAULT_NAME
    base = os.path.join(root, "Game", "reports", name)
    env = {**os.environ, "MATCH_WORKERS": os.environ.get("MATCH_WORKERS") or str(workers_per_league(leagues)), "PYTHONIOENCODING": "utf-8"}
    procs, logs = [], []
    lines = commands(argv, leagues, name)
    start = time.time()
    try:
        for i, line in enumerate(lines, 1):
            folder = os.path.join(base, f"league_{i}")
            os.makedirs(folder, exist_ok=True)
            for file in ("league_health.csv", "ratings_history.csv"):
                old = os.path.join(folder, file)
                if os.path.exists(old):                               # rapport d'un run précédent : ne pas le compter dans celui-ci s'il échoue
                    os.remove(old)
            logs.append(open(os.path.join(folder, "run.log"), "w", encoding="utf-8"))
            procs.append(subprocess.Popen(line, cwd=root, env=env, stdout=logs[-1], stderr=subprocess.STDOUT))
        progress(f"{leagues} leagues started, {env['MATCH_WORKERS']} match process(es) each. Reports in {base}")
        seen = [0] * leagues
        while any(p.poll() is None for p in procs):
            time.sleep(poll)
            for i in range(leagues):
                n = _seasons_done(os.path.join(base, f"league_{i + 1}"))
                if n > seen[i]:
                    seen[i] = n
                    progress(f"League {i + 1}: {n} season(s) done ({(time.time() - start) / 60:.0f} min)")
    finally:
        for p in procs:                                               # Ctrl+C : aucune ligue ne continue seule
            if p.poll() is None:
                p.terminate()
        for f in logs:
            f.close()
    for i, p in enumerate(procs, 1):
        if p.returncode:
            progress(f"WARNING: league {i} stopped with an error, see {os.path.join(base, f'league_{i}', 'run.log')}")
    history = gather(base, leagues)
    ratings = gather(base, leagues, "ratings_history.csv")
    if not len(history):
        raise SystemExit("No season was completed.")
    text = summary(history, ratings)
    from Game import league_health as L
    L._write_atomic(os.path.join(base, "leagues.csv"), history.to_csv(index=False))
    L._write_atomic(os.path.join(base, "leagues.txt"), text)
    progress(text)
    return history


def gather(base, leagues, name="league_health.csv"):
    frames = []
    for i in range(1, leagues + 1):
        path = os.path.join(base, f"league_{i}", name)
        if os.path.exists(path):
            frames.append(pd.read_csv(path).copy().assign(league=i))
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def summary(history, ratings=None):
    """Texte du rapport commun : chaque mesure qui a un seuil, moyenne de toutes les saisons, plus basse et plus haute ligue, puis les alertes et le nombre de ligues touchées."""
    from Game import league_health as L
    groups = dict(tuple(history.groupby("league")))
    keys = [k for k in dict.fromkeys(SHOWN + tuple(L.THRESHOLDS)) if k in history.columns and pd.api.types.is_numeric_dtype(history[k]) and history[k].notna().any()]
    out = [f"{len(groups)} leagues, {len(history)} seasons in total ({', '.join(f'league {i}: {len(g)}' for i, g in groups.items())})", "",
           f"{'measure':<28}{'mean':>9}{'lowest':>9}{'highest':>9}   target   (lowest and highest: average of one league)"]
    age = history.groupby("league").cumcount()
    for k in keys:
        rows = history[age >= next((n for prefix, n in LATE if k.startswith(prefix)), 0)]
        if not rows[k].notna().any():
            continue
        means = rows.groupby("league")[k].mean().dropna()
        lo, hi = L.THRESHOLDS.get(k, (None, None))
        target = f"{'' if lo is None else lo} to {'' if hi is None else hi}" if lo is not None and hi is not None else f"at least {lo}" if lo is not None else f"at most {hi}" if hi is not None else ""
        mean = float(rows[k].mean())
        flag = "  <--" if (lo is not None and mean < lo) or (hi is not None and mean > hi) else ""
        out.append(f"{k:<28}{mean:>9.2f}{means.min():>9.2f}{means.max():>9.2f}   {target}{flag}")
    found = {}
    for i, g in groups.items():
        levels = ratings[ratings["league"] == i].drop(columns="league").reset_index(drop=True) if ratings is not None and len(ratings) else None
        for text in L.alerts(g.drop(columns="league").reset_index(drop=True), levels):
            found.setdefault(_label(text), []).append((i, text))
    out += ["", "ALERTS (present in every league: a setting to change; in one league only: probably chance)"]
    for label, hits in sorted(found.items(), key=lambda x: -len({i for i, _ in x[1]})):
        out.append(f"  - {len({i for i, _ in hits})}/{len(groups)}  {hits[0][1] if len(hits) == 1 else label}")
    if not found:
        out.append("  none")
    return "\n".join(out) + "\n"


def _label(text):
    """L'alerte sans ses chiffres, pour reconnaître la même d'une ligue à l'autre."""
    for sep in (" too low", " too high"):
        if sep in text:
            return text.split(sep)[0] + sep
    return text.split(":")[0]
