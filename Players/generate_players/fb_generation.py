"""
Fullbacks (poste FB) : masse, blocage de tête sur les courses, un peu de course à une yard et quelques ballons. Un FB n'est pas un running back lent : sa note vient du blocage
(run_block_*), de la masse et de la hargne (trucking), la vitesse et l'agilité comptent à peine. Les équipes qui n'en jouent pas (spread, air raid) n'en recrutent pas : la demande
dépend de la philosophie offensive (Game/fullback.py).

Types : Lead Blocker (le blocage avant tout), Short Yardage (le gros porteur de la 3e-et-1), H-Back (hybride : attrape, bloque aussi), Balanced.
Sert aux fichiers de joueurs (migration Players/add_fullbacks.py, renouvellement annuel) ; les prospects ont leur propre fichier (Draft/generate_prospects/fb_generation.py).
"""
import random

import numpy as np
import pandas as pd

from utils.names import pick_name

TYPES = ["Lead Blocker", "Short Yardage", "H-Back", "Balanced"]
TYPE_SHARE = [0.40, 0.25, 0.20, 0.15]
POSITION = "FB"
BASE_ATTRIBUTE = 10.0


def _clip(x, lo, hi):
    return int(max(lo, min(hi, round(x))))


def generate_one(rng: random.Random, np_rng: np.random.Generator, prospect: bool = False) -> dict:
    """Un fullback (attributs de 0 à 99, comme les fichiers de ratings) ; `prospect` : 20-24 ans sans expérience (classe de draft)."""
    kind = rng.choices(TYPES, weights=TYPE_SHARE)[0]
    if prospect:
        age, exp = rng.randint(20, 24), 0
    else:
        age = 0
        while age < 21:
            age = int(np_rng.normal(26, 3.5))
        exp = max(0, age - 21 - rng.randint(0, 3))

    def g(mu, sd, lo=35, hi=99):
        return _clip(np_rng.normal(mu, sd), lo, hi)

    lead, power, hback = kind == "Lead Blocker", kind == "Short Yardage", kind == "H-Back"
    row = {
        "name": pick_name(),
        "awareness": g(66, 11), "learning": g(62, 12), "durability": g(78, 11, 50), "stamina": g(76, 10, 50),
        "size": g(86 if not hback else 78, 7, 62), "speed": g(64 if not hback else 74, 8, 40, 92),
        "agility": g(52 if not hback else 64, 9, 30, 90), "vision": g(54, 10, 30, 90),
        "trucking": g(80 if power else 72, 9, 40), "carrying": g(78 if power else 52, 12, 25, 96),
        "catching": g(72 if hback else 52, 11, 25, 92), "route running": g(66 if hback else 42, 11, 20, 90),
        "run_block_strength": g(82 if lead else 74 if power else 64, 8, 40), "run_block_footwork": g(80 if lead else 70 if power else 62, 8, 40),
        "pass_block_footwork": g(66 if lead else 58, 10, 30), "pass_block_strenght": g(68 if lead else 58, 10, 30),
        "type": kind, "age": age, "exp": exp, "position": POSITION,
    }
    return row


def generate(n: int, seed=None, prospect: bool = False) -> pd.DataFrame:
    """`n` fullbacks au format des fichiers de ratings (les attributs sans rapport avec le poste valent BASE_ATTRIBUTE ; la note est calculée par l'appelant)."""
    rng, np_rng = random.Random(seed), np.random.default_rng(seed)
    return pd.DataFrame([generate_one(rng, np_rng, prospect) for _ in range(int(n))])


INITIAL_COUNT = 36                  # fullbacks de la ligue de départ (une trentaine d'équipes, une partie n'en joue pas : réserve et agents libres comprise)


def main():
    """Fichiers de la génération initiale (comme les autres postes) : fb_real.csv (attributs de 0 à 99) et fb.csv (lettres et note ESPN)."""
    from Draft.generate_prospects import pool
    df = generate(INITIAL_COUNT)
    weights = pd.read_csv("Players/Players_weights.csv", sep=";")
    w = weights[(weights["Position"] == "FB") & (weights["Philosophy"] == "Balanced")]
    cols = [c for c in df.columns if c not in ("name", "type", "age", "exp", "position")]
    if len(w):
        w = w.iloc[0].drop(["Position", "Philosophy"]).dropna().astype(float)
        use = [c for c in w.index if c in df.columns]
        df["grade"] = (df[use] * w[use]).sum(axis=1) / w[use].sum()
    else:
        df["grade"] = df[cols].mean(axis=1)
    df.to_csv("Players/generate_players/fb_real.csv")
    for col in cols:
        df[col] = pd.Series(pool.letters(df[col]), index=df.index, dtype=object)
    df["espn_grade"] = pool.espn_grade(df["grade"])
    df.to_csv("Players/generate_players/fb.csv")
