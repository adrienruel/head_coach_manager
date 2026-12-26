"""
Le fullback selon la philosophie offensive : certaines équipes de la NFL en alignent un chaque semaine (Wide Zone, Power Run, jeu de pro-set), d'autres n'en ont pas du tout (spread, Air Raid).
Le besoin vient de la part des actions que le schéma de l'équipe joue avec deux backs et un tight end au moins (personnels 21, 22 et leurs variantes lourdes) : FootballEngine/schemes.py.
Sert aux besoins de poste (Teams/team_needs_generate.py), à la free agency, aux agents libres non draftés et à la draft : une équipe sans fullback dans son livre n'en recrute pas, une équipe qui
en joue beaucoup et n'en a pas en cherche un.
"""
import os

import pandas as pd

PATH = "Teams/team_players_philosophy.csv"
NONE_BELOW = 0.10            # part de personnels avec un fullback sous laquelle l'équipe n'en veut pas
TWO_FROM = 0.53              # à partir de là le schéma en use assez pour en garder deux (Power Run)
_cache = {"mtime": None, "scheme": {}}


def share(scheme: str) -> float:
    """Part des appels d'un schéma offensif jouée avec un fullback (deux backs ou plus et au moins un tight end)."""
    from FootballEngine import playbook as PB, schemes as SCH
    spec = SCH.OFFENSE_SCHEMES.get(scheme)
    if not spec:
        return 0.30                                         # schéma inconnu (personnalisé) : un fullback comme tout le monde
    table = spec.get("personnel", {})
    total = sum(table.values()) or 1.0
    return sum(w for code, w in table.items() if code in PB.OFF_PERSONNEL and PB.OFF_PERSONNEL[code].rb >= 2 and PB.OFF_PERSONNEL[code].te >= 1) / total


def count_for(scheme: str) -> int:
    """Combien de fullbacks le schéma veut : 0 (spread), 1, ou 2 (Power Run)."""
    s = share(scheme)
    return 0 if s < NONE_BELOW else 2 if s >= TWO_FROM else 1


def schemes_of_teams(path=PATH) -> dict:
    """{équipe: schéma offensif} d'après la philosophie de l'équipe (son OC)."""
    if not os.path.exists(path):
        return {}
    m = os.path.getmtime(path)
    if _cache["mtime"] != m:
        df = pd.read_csv(path, index_col=0)
        _cache.update(mtime=m, scheme=dict(zip(df["Team"], df["Off_philo"])))
    return _cache["scheme"]


def limits(team: str, path=PATH):
    """(minimum, maximum, titulaires) de fullbacks d'une équipe : (0, 0, 1) sans fullback dans son livre, (1, 2, 1) avec un, (2, 3, 2) avec deux."""
    n = count_for(schemes_of_teams(path).get(team, ""))
    return {0: (0, 0, 1), 1: (1, 2, 1), 2: (2, 3, 2)}[n]
