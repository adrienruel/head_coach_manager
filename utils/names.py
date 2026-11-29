"""Listes de noms chargées une seule fois (chemins relatifs au projet)."""
import os
import pandas as pd

_DIR = os.path.dirname(os.path.abspath(__file__))
SURNAMES = pd.read_csv(os.path.join(_DIR, "surnames.csv"), header=None)[0].tolist()
FIRSTNAMES = pd.read_csv(os.path.join(_DIR, "firstnames.csv"), header=None)[0].tolist()
