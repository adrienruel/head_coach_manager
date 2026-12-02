"""Listes de noms (chemins relatifs au projet) : listes plates pour les coachs et les GM, `pick_name` pour les joueurs (voir utils/name_pools.py)."""
import os
import pandas as pd

from utils.name_pools import pick_name  # noqa: F401  (réexporté pour les générateurs de joueurs)

_DIR = os.path.dirname(os.path.abspath(__file__))
SURNAMES = pd.read_csv(os.path.join(_DIR, "surnames.csv"), header=None)[0].tolist()
FIRSTNAMES = pd.read_csv(os.path.join(_DIR, "firstnames.csv"), header=None)[0].tolist()
