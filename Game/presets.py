"""
Presets : instantanés complets de la partie (CSV de données + save.json) pour repartir vite d'un état connu.

Deux sortes de presets :
  * "template" : état de départ sans équipe choisie (ex. « Ligue de départ », « Intersaison 2028 prête »).
    Charger un template puis choisir une équipe démarre une partie sans recalculer l'intersaison.
  * "save" : sauvegarde d'une partie en cours (équipe, phase, picks de draft...), restaurée à l'identique.

Un preset = un dossier Game/presets/<nom>/ contenant data/<Dossier>/*.csv, games/<année>/ (journaux de match : logs.zip),
save.json et meta.json. Toutes les fonctions travaillent depuis la racine du projet (répertoire courant).
"""
import gzip
import json
import os
import re
import shutil
import stat
import time
import zipfile
from datetime import datetime

PRESET_DIR = "Game/presets"
BACKUP_DIR = "Game/backups"
SAVE_PATH = "Game/save.json"
DATA_FOLDERS = ["Players", "Rosters", "Teams", "Coaches", "Draft"]
BASE, READY, AUTOSAVE = "base", "ready", "autosave"
# fichiers d'état d'une partie : s'ils sont absents du preset (créé avant leur existence), ils doivent disparaître à la restauration
STATE_FILES = ["Rosters/roster_flags.csv", "Rosters/depth_chart.csv", "Rosters/st_depth.csv", "Players/player_status.csv", "Players/appearance.csv", "Players/retired_players.csv",
               "Players/career_stats.csv", "Players/playbook_mastery.csv", "Teams/base_offense.csv", "Teams/base_defense.csv", "Teams/playbook_staff.csv", "Teams/film.json", "Teams/coach_books.json", "Teams/st_readiness.csv", "Teams/situational_readiness.csv", "Teams/situational_focus.csv",
               "Players/suspensions.csv", "Players/conduct_log.csv", "Players/character_known.csv", "Teams/team_chemistry.csv",
               "Players/hall_of_fame.csv", "Players/hof_ballot.csv", "Players/season_honors.csv", "Players/champions.csv", "Players/champion_rosters.csv", "Players/grade_history.csv",
               "Players/memories.csv", "Players/memory_watch.csv", "Players/hidden_traits.csv", "Draft/legends_seen.csv", "Players/personas.csv",
               "Players/farewells.csv", "Coaches/hc_history.csv", "Teams/franchise_hof.csv", "Players/press_prospects.csv", "Coaches/coach_legends_seen.csv",
               "Coaches/rivalries.csv", "Coaches/coach_meetings.csv", "Coaches/staff_history.csv", "Players/game_records.csv", "Players/stories.csv"]
FIXED_FILES = ("legends.csv", "coach_legends.csv")      # fiches du jeu (Draft/legends.py) : ni enregistrées ni écrasées par un preset


def _force_remove(function, path, _excinfo):
    """Gestionnaire d'erreur de rmtree : retire l'attribut lecture seule (Windows / OneDrive) puis réessaie."""
    try:
        os.chmod(path, stat.S_IWRITE)
        function(path)
    except OSError:
        pass


def _rmtree(path, attempts=3):
    """Supprime un dossier même si Windows ou la synchronisation OneDrive verrouille des fichiers un instant."""
    for attempt in range(attempts):
        if not os.path.exists(path):
            return True
        try:
            shutil.rmtree(path, onerror=_force_remove)
        except OSError:
            pass
        if not os.path.exists(path):
            return True
        time.sleep(0.2 * (attempt + 1))
    return not os.path.exists(path)


def _copy_file(src, dest):
    """Copie un fichier en écrasant la destination, même en lecture seule."""
    if os.path.exists(dest):
        try:
            os.chmod(dest, stat.S_IWRITE)
        except OSError:
            pass
    shutil.copy2(src, dest)


def _pack(src, dest_gz):
    """Copie `src` compressé en gzip (les CSV de données se compressent d'environ 85 %)."""
    if os.path.exists(dest_gz):
        try:
            os.chmod(dest_gz, stat.S_IWRITE)
        except OSError:
            pass
    with open(src, "rb") as fin, gzip.open(dest_gz, "wb", compresslevel=6) as fout:
        shutil.copyfileobj(fin, fout)


def _unpack(src_gz, dest):
    if os.path.exists(dest):
        try:
            os.chmod(dest, stat.S_IWRITE)
        except OSError:
            pass
    with gzip.open(src_gz, "rb") as fin, open(dest, "wb") as fout:
        shutil.copyfileobj(fin, fout)


_NAME_RE = re.compile(r"^[A-Za-z0-9_-]{1,80}$")


def _path(name, *parts):
    """Chemin d'un fichier d'un preset. Le nom vient de l'API : seuls lettres, chiffres, « _ » et « - » sont acceptés
    (sinon « ../.. » ou un chemin absolu permettraient de lire ou de supprimer n'importe quel dossier)."""
    if not isinstance(name, str) or not _NAME_RE.match(name):
        raise ValueError(f"Invalid preset name: {name!r}")
    return os.path.join(PRESET_DIR, name, *parts)


def _csvs(folder):
    """CSV d'un dossier de données (noms sans l'éventuel suffixe .gz : un preset compact stocke « x.csv.gz »)."""
    if not os.path.isdir(folder):
        return []
    names = {f[:-3] if f.endswith(".csv.gz") else f for f in os.listdir(folder) if (f.endswith(".csv") or f.endswith(".csv.gz"))
             and os.path.isfile(os.path.join(folder, f))}
    return sorted(names - set(FIXED_FILES))


def _stored(folder, name):
    """Chemin du fichier tel que stocké dans un preset (compressé de préférence), ou None."""
    for candidate in (os.path.join(folder, name + ".gz"), os.path.join(folder, name)):
        if os.path.isfile(candidate):
            return candidate
    return None


def _read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _write_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)


def list_presets():
    out = []
    if not os.path.isdir(PRESET_DIR):
        return out
    for name in sorted(os.listdir(PRESET_DIR)):
        meta = _path(name, "meta.json")
        if os.path.exists(meta):
            out.append(_read_json(meta))
    return sorted(out, key=lambda m: (m["kind"] != "template", m.get("created", "")), reverse=False)


def exists(name):
    return os.path.exists(_path(name, "meta.json"))


def get_meta(name):
    return _read_json(_path(name, "meta.json"))


def _copy_games(year, dest_games):
    """Copie Games/<année> sans les GameLogs (des centaines de fichiers inutiles pour reprendre une partie)."""
    src = os.path.join("Games", str(year))
    if os.path.isdir(src):
        shutil.copytree(src, os.path.join(dest_games, str(year)), ignore=shutil.ignore_patterns("GameLogs"),
                        dirs_exist_ok=True)


LOGS, PAST = "logs.zip", "past.zip"


def _pack_past(year, dest_games):
    """Saisons plus anciennes de la partie (classements, trophées, statistiques ; sans journaux de match), en un seul fichier : l'histoire de la ligue suit la sauvegarde."""
    old = sorted(int(d) for d in os.listdir("Games") if d.isdigit() and int(d) < int(year) - 1) if os.path.isdir("Games") else []
    if not old:
        return
    os.makedirs(dest_games, exist_ok=True)
    with zipfile.ZipFile(os.path.join(dest_games, PAST), "w", zipfile.ZIP_DEFLATED, compresslevel=3) as z:
        for y in old:
            for n in os.listdir(os.path.join("Games", str(y))):
                full = os.path.join("Games", str(y), n)
                if os.path.isfile(full) and n != "tendencies.json":                # tendances des adversaires : elles ne servent que la saison suivante
                    z.write(full, f"{y}/{n}")


def _pack_logs(year, dest_games):
    """
    Journaux de match de la dernière saison jouée, en un seul fichier compressé : sans eux, une partie rechargée (à chaque lancement du jeu) perdait ses feuilles de match,
    ses replays, les tendances des adversaires et le résumé de la semaine. Le détail action par action en CSV n'est gardé que pour un match joué en direct
    (la semaine en a encore besoin). Une dizaine de Mo pour une saison complète.
    """
    for y in (int(year), int(year) - 1):
        src = os.path.join("Games", str(y), "GameLogs")
        names = os.listdir(src) if os.path.isdir(src) else []
        if not names:
            continue
        live = {n[:-len("_live.flag")] for n in names if n.endswith("_live.flag")}
        os.makedirs(os.path.join(dest_games, str(y)), exist_ok=True)
        with zipfile.ZipFile(os.path.join(dest_games, str(y), LOGS), "w", zipfile.ZIP_DEFLATED, compresslevel=3) as z:
            for n in names:
                if not n.endswith("_play_log.csv") or n[:-len("_play_log.csv")] in live:
                    z.write(os.path.join(src, n), n)
        return


def _unpack_logs(path, year):
    if os.path.exists(path):
        with zipfile.ZipFile(path) as z:
            z.extractall(os.path.join("Games", year, "GameLogs"))


def snapshot(name, label, save=None, kind="save", data_root=None):
    """
    Enregistre l'état courant sous `name` (écrase l'éventuel preset du même nom).
    data_root : dossier contenant déjà Players/, Rosters/... à utiliser à la place du répertoire courant
    (sert à transformer une sauvegarde de sécurité en preset).
    """
    root = data_root or "."
    dest = _path(name)
    if os.path.isdir(dest):
        _rmtree(dest)          # si un fichier reste verrouillé, on écrase simplement les fichiers un par un ci-dessous
    for folder in DATA_FOLDERS:
        src = os.path.join(root, folder)
        os.makedirs(os.path.join(dest, "data", folder), exist_ok=True)
        for f in _csvs(src):
            _pack(os.path.join(src, f), os.path.join(dest, "data", folder, f + ".gz"))
    save = dict(save or {"phase": "setup"})
    year = save.get("year")
    if year and not data_root:
        _copy_games(year, os.path.join(dest, "games"))
        _copy_games(int(year) - 1, os.path.join(dest, "games"))
        if kind == "save":
            _pack_logs(year, os.path.join(dest, "games"))
            _pack_past(year, os.path.join(dest, "games"))
    _write_json(os.path.join(dest, "save.json"), save)
    meta = {"name": name, "label": label, "kind": kind, "year": year, "phase": save.get("phase"),
            "team": save.get("team"), "created": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
    _write_json(os.path.join(dest, "meta.json"), meta)
    return meta


def restore(name):
    """Remet les CSV de données et retourne le contenu de save.json du preset."""
    if not exists(name):
        raise ValueError(f"Unknown save: {name}")
    src = _path(name)
    meta = get_meta(name)
    for folder in DATA_FOLDERS:
        data = os.path.join(src, "data", folder)
        os.makedirs(folder, exist_ok=True)
        for f in _csvs(data):
            stored = _stored(data, f)
            if stored.endswith(".gz"):
                _unpack(stored, os.path.join(folder, f))
            else:
                _copy_file(stored, os.path.join(folder, f))
        from Game import attribute_migration
        attribute_migration.migrate_tree(folder)              # presets d'avant le renommage elusiveness -> agility
    for path in STATE_FILES:                                  # état de la partie absent du preset : repart de zéro
        folder, name = os.path.split(path)
        if os.path.exists(path) and _stored(os.path.join(src, "data", folder), name) is None:
            try:
                os.chmod(path, stat.S_IWRITE)
                os.remove(path)
            except OSError:
                pass
    # les résultats de saison "du futur" par rapport au preset n'ont plus de sens
    year = meta.get("year")
    past = os.path.join(src, "games", PAST)
    if year and os.path.isdir("Games"):
        for d in os.listdir("Games"):
            # la sauvegarde a toute son histoire : les saisons d'une autre partie jouée entre-temps s'y mélangeaient. Sinon (sauvegarde d'avant), un template repart d'une histoire neuve (saisons du preset seulement : plus de records d'une autre ligue) ; une sauvegarde garde les saisons plus anciennes
            if d.isdigit() and (int(d) >= int(year) or meta.get("kind") == "template" or os.path.exists(past)):
                _rmtree(os.path.join("Games", d))
    games = os.path.join(src, "games")
    if os.path.exists(past):
        with zipfile.ZipFile(past) as z:
            z.extractall("Games")
    if os.path.isdir(games):
        for d in (x for x in os.listdir(games) if x.isdigit()):
            shutil.copytree(os.path.join(games, d), os.path.join("Games", d), ignore=shutil.ignore_patterns(LOGS), dirs_exist_ok=True)
            os.makedirs(os.path.join("Games", d, "GameLogs"), exist_ok=True)
            _unpack_logs(os.path.join(games, d, LOGS), d)
    if year and meta.get("kind") == "template" and meta.get("phase") in ("setup", "coach_hiring", "resign", "free_agency", "draft"):
        _rmtree(os.path.join("Games", str(year)))             # la saison du départ n'a pas commencé : des statistiques d'une ancienne partie s'y affichaient (« Season : 1,218 yards » en présaison)
    return _read_json(os.path.join(src, "save.json"))


def delete(name):
    if name in (BASE,):
        raise ValueError("The base preset cannot be deleted.")
    _rmtree(_path(name))


def oldest_backup():
    """Plus ancienne sauvegarde de sécurité créée par une nouvelle partie : l'état des données avant tout jeu."""
    if not os.path.isdir(BACKUP_DIR):
        return None
    dirs = sorted(d for d in os.listdir(BACKUP_DIR) if os.path.isdir(os.path.join(BACKUP_DIR, d)))
    return os.path.join(BACKUP_DIR, dirs[0]) if dirs else None


def ensure_base(last_played_year):
    """
    Crée le preset 'base' (ligue de départ) s'il n'existe pas : la plus ancienne sauvegarde de sécurité si elle existe
    (données intactes avant votre première partie), sinon l'état courant des données.
    """
    if exists(BASE):
        return get_meta(BASE)
    backup = oldest_backup()
    save = {"phase": "setup", "year": last_played_year + 1}
    return snapshot(BASE, f"Starting league (after the {last_played_year} season)", save, kind="template", data_root=backup)


def compact(name=None):
    """Compresse les presets déjà créés (CSV bruts -> .csv.gz, sans perte). Retourne (octets avant, octets après)."""
    before = after = 0
    for preset in ([name] if name else [m["name"] for m in list_presets()]):
        for folder in DATA_FOLDERS:
            data = _path(preset, "data", folder)
            for f in (os.listdir(data) if os.path.isdir(data) else []):
                full = os.path.join(data, f)
                if f.endswith(".csv") and os.path.isfile(full):
                    before += os.path.getsize(full)
                    _pack(full, full + ".gz")
                    os.chmod(full, stat.S_IWRITE)
                    os.remove(full)
                    after += os.path.getsize(full + ".gz")
    return before, after


if __name__ == "__main__":
    import sys
    if sys.argv[1:2] == ["compact"]:
        b, a = compact()
        print(f"Presets compressed: {b / 1e6:.1f} MB -> {a / 1e6:.1f} MB")
