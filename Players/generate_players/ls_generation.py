"""
Long snappers (poste LS). Ils ne sont JAMAIS draftés : aucune classe de prospects n'en contient. Ils viennent de la réserve de joueurs libres (génération initiale,
puis les équipes les signent au minimum), comme dans la NFL où les long snappers sont presque tous des non-draftés.

Profil : le long snap domine ; un bon snapper plaque aussi (il court dans la couverture des punts) et bloque sur les field goals ; aucune autre qualité ne compte.
"""
import random

import numpy as np
import pandas as pd

from utils.names import pick_name

TYPES = ["Balanced", "Accuracy Snapper", "Athletic Snapper"]
POSITION = "LS"
BASE_ATTRIBUTE = 10.0                          # valeur des attributs sans rapport avec le poste (comme pour K et P)


def _clip(x, lo, hi):
    return int(max(lo, min(hi, round(x))))


def generate_one(rng: random.Random, np_rng: np.random.Generator) -> dict:
    kind = rng.choice(TYPES)
    age = 0
    while age < 22:
        age = int(np_rng.normal(28, 4.5))
    exp = max(0, age - 22 - rng.randint(0, 2))
    snap = _clip(np_rng.normal(74, 11), 45, 99)              # le long snap fait le joueur
    awareness = _clip(np_rng.normal(72, 9), 45, 99)
    tackle = _clip(np_rng.normal(52 if kind != "Athletic Snapper" else 66, 9), 25, 85)
    speed = _clip(np_rng.normal(50 if kind != "Athletic Snapper" else 62, 8), 30, 80)
    block = _clip(np_rng.normal(58, 9), 30, 85)
    if kind == "Accuracy Snapper":
        snap = _clip(snap + 8, 45, 99)
    row = {"name": pick_name(), "awareness": awareness, "speed": speed, "learning": _clip(np_rng.normal(70, 10), 40, 99),
           "size": _clip(np_rng.normal(60, 8), 35, 90), "durability": _clip(np_rng.normal(88, 6), 60, 99), "stamina": _clip(np_rng.normal(80, 8), 50, 99),
           "tackle": tackle, "run_block_strength": block, "long_snapping": snap, "type": kind, "age": age, "exp": exp, "position": POSITION}
    return row


def generate(n: int, seed=None) -> pd.DataFrame:
    """`n` long snappers au format des fichiers de ratings (les attributs absents valent BASE_ATTRIBUTE ; la note est calculée par l'appelant)."""
    rng, np_rng = random.Random(seed), np.random.default_rng(seed)
    return pd.DataFrame([generate_one(rng, np_rng) for _ in range(int(n))])
