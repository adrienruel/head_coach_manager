"""
Journaux de match (Games/<année>/GameLogs/<id>_events.json) : une dizaine de modules les relisent chaque semaine (tendances, moral, temps de jeu, playbook, souvenirs...). Le journal
analysé reste en mémoire tant que le fichier ne change pas. Lecture seule : tous les lecteurs partagent la même liste.
"""
import json
import os
from functools import lru_cache


@lru_cache(maxsize=20)                          # une semaine de 16 matchs, et quelques-uns de la précédente
def _read(path, _mtime, _size):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def events(path):
    """Événements du match, ou None s'il n'a pas de journal."""
    try:
        st = os.stat(path)
    except OSError:
        return None
    return _read(os.path.abspath(path), st.st_mtime_ns, st.st_size)
