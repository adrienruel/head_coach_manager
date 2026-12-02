"""
Cache de lecture des CSV : le jeu relit des dizaines de fois par semaine les mêmes fichiers (ratings, effectifs, contrats...). Chaque lecture
analyse le fichier en entier ; ce cache garde le DataFrame tant que le fichier n'a pas changé (chemin + date de modification + taille) et en
renvoie une copie, donc rien ne change pour l'appelant.

Garde-fous : un fichier modifié il y a moins de 150 ms n'est jamais servi depuis le cache (la date de modification est trop grossière pour
les distinguer), toute écriture via DataFrame.to_csv invalide l'entrée, et les journaux de match / options exotiques ne sont pas mis en cache.
"""
import os
import time
from collections import OrderedDict

import pandas as pd

MAX_ENTRIES = 64
MAX_BYTES = 40_000_000          # on ne garde pas les très gros fichiers
FRESH_NS = 150_000_000
_CACHE: "OrderedDict[tuple, pd.DataFrame]" = OrderedDict()
_STATS = {"hits": 0, "misses": 0}
_original_read_csv = pd.read_csv
_original_to_csv = pd.DataFrame.to_csv


def _key(path, kwargs):
    if not isinstance(path, (str, os.PathLike)) or not str(path).endswith(".csv") or "GameLogs" in str(path):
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
    key = _key(path, kwargs) if not args else None
    if key is None:
        return _original_read_csv(path, *args, **kwargs)
    hit = _CACHE.get(key)
    if hit is not None:
        _CACHE.move_to_end(key)
        _STATS["hits"] += 1
        return hit.copy()
    _STATS["misses"] += 1
    df = _original_read_csv(path, **kwargs)
    _CACHE[key] = df.copy()
    while len(_CACHE) > MAX_ENTRIES:
        _CACHE.popitem(last=False)
    return df


def _drop(path):
    target = os.path.abspath(str(path))
    for key in [k for k in _CACHE if k[0] == target]:
        del _CACHE[key]


def to_csv(self, path_or_buf=None, *args, **kwargs):
    if isinstance(path_or_buf, (str, os.PathLike)):
        _drop(path_or_buf)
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


def stats():
    return dict(_STATS, entries=len(_CACHE))
