"""Équipes construites à la main pour les tests du moteur : leurs résultats ne dépendent pas des données de la partie en cours."""
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from FootballEngine import roster  # noqa: E402

COUNTS = {"QB": 2, "RB": 3, "WR": 5, "TE": 3, "OL": 8, "DL": 7, "LB": 5, "CB": 5, "S": 4, "K": 1, "P": 1}


def team(name, base=72.0, speed_step=2.0):
    """Équipe à 53 joueurs : tous les attributs valent `base`, sauf la vitesse qui augmente de `speed_step` d'un joueur à l'autre d'un même poste
    (le dernier du poste est donc le plus rapide). Même équipe d'un appel à l'autre."""
    rows = []
    for pos, n in COUNTS.items():
        for i in range(n):
            row = {att: base for att in roster.ATTRIBUTES}
            row.update(player_id=f"{name}-{pos}{i}", name=f"{name} {pos}{i}", position=pos, grade=base, speed=base - 6 + speed_step * i)
            rows.append(row)
    return roster.build_team(name, pd.DataFrame(rows))
