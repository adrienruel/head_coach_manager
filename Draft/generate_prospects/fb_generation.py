"""
Prospects fullback : peu de joueurs par classe (un fullback ne se draft presque jamais haut), un profil de bloqueur massif (voir Players/generate_players/fb_generation.py).
Même format de fichiers que les autres postes : fb_real.csv (attributs de 0 à 99) et fb.csv (lettres et note ESPN).
"""
import pandas

from Draft.generate_prospects import pool
from Players.generate_players import fb_generation as base

COLUMNS = ["name", "awareness", "speed", "trucking", "agility", "vision", "carrying", "size", "durability", "learning", "stamina", "catching", "route running",
           "pass_block_footwork", "pass_block_strenght", "run_block_footwork", "run_block_strength"]
LETTER_COLUMNS = [c for c in COLUMNS if c != "name"]


def main():
    df = base.generate(pool.n(pool.BASE_COUNTS["FB"]), prospect=True)[COLUMNS + ["type", "age", "exp"]]
    weights = pandas.read_csv("Players/Players_weights.csv", sep=";")
    w = weights[(weights["Position"] == "FB") & (weights["Philosophy"] == "Balanced")]
    if len(w):
        w = w.iloc[0].drop(["Position", "Philosophy"]).dropna().astype(float)
        cols = [c for c in w.index if c in df.columns]
        df["grade"] = (df[cols] * w[cols]).sum(axis=1) / w[cols].sum()
    else:
        df["grade"] = df[LETTER_COLUMNS].mean(axis=1)
    df["position"] = "FB"
    df.to_csv("Draft/generate_prospects/fb_real.csv")
    for col in LETTER_COLUMNS:
        df[col] = pandas.Series(pool.letters(df[col]), index=df.index, dtype=object)
    df["espn_grade"] = pool.espn_grade(df["grade"])
    df.to_csv("Draft/generate_prospects/fb.csv")
