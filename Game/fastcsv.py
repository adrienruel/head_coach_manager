"""
Cache de lecture des CSV : le jeu relit des dizaines de fois par semaine les mêmes fichiers (ratings, effectifs, contrats...). Chaque lecture
analyse le fichier en entier ; ce cache garde le DataFrame tant que le fichier n'a pas changé (chemin + date de modification + taille) et en
renvoie une copie, donc rien ne change pour l'appelant.

Garde-fous : un fichier modifié il y a moins de 20 ms n'est jamais servi depuis le cache (la date de modification est trop grossière pour
les distinguer), toute écriture via DataFrame.to_csv invalide l'entrée, et les journaux de match / options exotiques ne sont pas mis en cache.
"""
import csv
import os
import time
from collections import OrderedDict

import numpy as np
import pandas as pd

MAX_ENTRIES = 64
MAX_BYTES = 40_000_000          # on ne garde pas les très gros fichiers
FRESH_NS = 20_000_000
_COW = int(pd.__version__.split(".")[0]) >= 3          # pandas 3 : la copie est différée jusqu'à la première écriture (copy-on-write), donc presque gratuite
_CACHE: "OrderedDict[tuple, pd.DataFrame]" = OrderedDict()
_GAMES: "OrderedDict[tuple, pd.DataFrame]" = OrderedDict()
MAX_GAMES = 20
_STATS = {"hits": 0, "misses": 0}
_original_read_csv = pd.read_csv
_original_to_csv = pd.DataFrame.to_csv


def _key(path, kwargs):
    if not isinstance(path, (str, os.PathLike)) or not str(path).endswith(".csv") or "GameLogs" in str(path) and not str(path).endswith("_player_stats.csv"):
        return None
    try:
        items = tuple(sorted((k, repr(v)) for k, v in kwargs.items()))
        if any(callable(v) for v in kwargs.values()):
            return None
        st = os.stat(path)
    except (OSError, TypeError):
        return None
    if st.st_size > MAX_BYTES or time.time_ns() - st.st_mtime_ns < FRESH_NS:
        return None
    return (os.path.abspath(path), st.st_mtime_ns, st.st_size, items)


def read_csv(path, *args, **kwargs):
    wanted = kwargs.get("usecols")
    if callable(wanted) and not args:                             # choix des colonnes par une fonction : la table entière, elle, peut venir du cache
        rest = {k: v for k, v in kwargs.items() if k != "usecols"}
        if _key(path, rest) is not None:
            df = read_csv(path, **rest)
            return df[[c for c in df.columns if wanted(c)]]
    key = _key(path, kwargs) if not args else None
    if key is None:
        return _original_read_csv(path, *args, **kwargs)
    cache = _GAMES if "GameLogs" in key[0] else _CACHE            # les 16 matchs de la semaine, relus par les statistiques puis les souvenirs, sans chasser les tables du jeu
    hit = cache.get(key)
    if hit is not None:
        cache.move_to_end(key)
        _STATS["hits"] += 1
        return hit.copy(deep=not _COW)
    _STATS["misses"] += 1
    df = _original_read_csv(path, **kwargs)
    cache[key] = df.copy(deep=not _COW)
    while len(cache) > (MAX_GAMES if cache is _GAMES else MAX_ENTRIES):
        cache.popitem(last=False)
    return df


def _drop(path):
    target = os.path.abspath(str(path))
    for cache in (_CACHE, _GAMES):
        for key in [k for k in cache if k[0] == target]:
            del cache[key]


def _columns(df):
    """Colonnes prêtes pour le module csv, ou None si un type demande le travail complet de pandas (dates, catégories...)."""
    out = []
    for i in range(df.shape[1]):
        a = df.iloc[:, i].to_numpy() if isinstance(df.dtypes.iloc[i], np.dtype) else None
        if a is None or a.dtype.kind not in "iubfO" or (a.dtype.kind == "f" and a.dtype != np.float64):
            return None
        values = a.tolist()
        if a.dtype.kind in "fO":
            missing = pd.isna(a)
            if missing.any():
                values = ["" if m else v for m, v in zip(missing.tolist(), values)]
        out.append(values)
    return out


_TEXT: "OrderedDict[tuple, list]" = OrderedDict()          # colonnes déjà mises en texte : d'une écriture à l'autre, presque toutes les colonnes d'une table sont les mêmes
MAX_TEXT = 400
_SPECIAL = ('"', "\n", "\r")


def _text_columns(df):
    """Chaque colonne en textes prêts à écrire, ou None si une colonne demande le module csv (guillemets, retours à la ligne) ou pandas."""
    out, keep = [], len(df) >= 200
    for i in range(df.shape[1]):
        a = df.iloc[:, i].to_numpy() if isinstance(df.dtypes.iloc[i], np.dtype) else None
        if a is None or a.dtype.kind not in "iubfO" or (a.dtype.kind == "f" and a.dtype != np.float64):
            return None
        kind = a.dtype.kind
        key = (a.dtype.str, a.tobytes()) if keep and kind != "O" else None
        text = _TEXT.get(key) if key is not None else None
        if text is not None:
            _TEXT.move_to_end(key)
        else:
            values = a.tolist()
            text = list(map(repr if kind == "f" else str, values))
            if kind in "fO":
                missing = pd.isna(a)
                if missing.any():
                    text = ["" if m else t for m, t in zip(missing.tolist(), text)]
            if kind == "O":
                joined = "\0".join(text)
                if any(c in joined for c in _SPECIAL):
                    return None
                if "," in joined:
                    text = [f'"{t}"' if "," in t else t for t in text]
            if key is not None:
                _TEXT[key] = text
                while len(_TEXT) > MAX_TEXT:
                    _TEXT.popitem(last=False)
        out.append(text)
    return out


def _write_fast(df, path):
    """Le même fichier que DataFrame.to_csv(path, index=False), à l'octet près, bien plus vite. False : à écrire par pandas."""
    if not df.shape[1] or df.columns.nlevels > 1 or not all(type(c) is str for c in df.columns):
        return False
    if df.shape[1] > 1 and not any(c in name for name in df.columns for c in _SPECIAL + (",",)):
        columns = _text_columns(df)
        if columns is not None:
            lines = [",".join(df.columns), *map(",".join, zip(*columns)), ""]
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(os.linesep.join(lines))
            return True
    columns = _columns(df)
    if columns is None:
        return False
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator=os.linesep)
        w.writerow(list(df.columns))
        w.writerows(zip(*columns))
    return True


def to_csv(self, path_or_buf=None, *args, **kwargs):
    if isinstance(path_or_buf, (str, os.PathLike)):
        _drop(path_or_buf)
        if not args and kwargs == {"index": False} and str(path_or_buf).endswith(".csv") and _write_fast(self, path_or_buf):
            _drop(path_or_buf)
            return None
    result = _original_to_csv(self, path_or_buf, *args, **kwargs)
    if isinstance(path_or_buf, (str, os.PathLike)):
        _drop(path_or_buf)
    return result


def install():
    """Active le cache (idempotent). Appelé au chargement de Game.core."""
    if pd.read_csv is read_csv or os.environ.get("FOOTBALL_NO_CSV_CACHE"):          # variable d'environnement : coupe-circuit pour diagnostiquer
        return
    pd.read_csv = read_csv
    pd.DataFrame.to_csv = to_csv


def uninstall():
    pd.read_csv = _original_read_csv
    pd.DataFrame.to_csv = _original_to_csv
    _CACHE.clear()
    _GAMES.clear()


def stats():
    return dict(_STATS, entries=len(_CACHE))
