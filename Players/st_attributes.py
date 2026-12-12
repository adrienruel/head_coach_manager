"""
Plaquage et force des postes offensifs (RB, WR, TE) : jusqu'ici à 10 (« sans rapport avec le poste »), si bien que les équipes spéciales n'auraient été jouées que par des
défenseurs. Ces attributs ne comptent pas dans la note du poste (poids 0) : ils servent aux équipes spéciales (couverture, blocs, retours), où un WR rapide qui plaque
bien vaut un LB. Les « joueurs d'équipes spéciales » (environ un sur quatre) y excellent ; les autres plaquent comme on peut le faire quand ce n'est pas son métier.
"""
import numpy as np
import pandas as pd

POSITIONS = ("RB", "WR", "TE")
SPECIALIST_SHARE = 0.25
BASE = 10.0


def fill(df: pd.DataFrame, seed=None) -> pd.DataFrame:
    """Donne tackle / strength aux RB, WR et TE qui les ont à la valeur neutre (10). Idempotent : les lignes déjà remplies ne bougent pas."""
    rng = np.random.default_rng(seed)
    for c in ("tackle", "strength"):
        if c not in df.columns:
            df[c] = BASE
    m = df["position"].isin(POSITIONS) & (df["tackle"] == BASE) & (df["strength"] == BASE)
    n = int(m.sum())
    if not n:
        return df
    sub = df.loc[m]
    speed = sub["speed"].astype(float).to_numpy()
    size = sub["size"].astype(float).to_numpy() if "size" in sub.columns else np.full(n, 60.0)
    aware = sub["awareness"].astype(float).to_numpy()
    special = rng.random(n) < SPECIALIST_SHARE                   # le « joueur d'équipes spéciales »
    tackle = 36 + 0.25 * (speed - 70) + 0.15 * (size - 60) + 0.15 * (aware - 65) + rng.normal(0, 9, n) + np.where(special, 26, 0)
    strength = 40 + 0.35 * (size - 60) + rng.normal(0, 9, n) + np.where(special, 10, 0)
    te = (sub["position"] == "TE").to_numpy()
    strength = strength + np.where(te, 10, 0)
    df.loc[m, "tackle"] = np.clip(tackle, 15, 92).round()
    df.loc[m, "strength"] = np.clip(strength, 20, 92).round()
    return df


def migrate(root=".", seed=2027) -> int:
    """Applique `fill` aux joueurs existants (ratings, puis potentiels et archives avec les mêmes valeurs). Retourne le nombre de joueurs touchés."""
    import os
    p = lambda f: os.path.join(root, "Players", f)  # noqa: E731
    ratings = pd.read_csv(p("all_players_ratings.csv"))
    before = ratings[["tackle", "strength"]].copy()
    ratings = fill(ratings, seed)
    changed = (ratings["tackle"] != before["tackle"]) | (ratings["strength"] != before["strength"])
    if not changed.any():
        return 0
    ratings.to_csv(p("all_players_ratings.csv"), index=False)
    new = ratings.loc[changed].set_index("player_id")[["tackle", "strength"]]
    for f in ("all_players_potentials.csv", "archived_players.csv"):
        if os.path.exists(p(f)):
            df = pd.read_csv(p(f))
            m = df["player_id"].isin(new.index) & (df["tackle"] == BASE) & (df["strength"] == BASE)
            for c in ("tackle", "strength"):
                df.loc[m, c] = df.loc[m, "player_id"].map(new[c])
            df.to_csv(p(f), index=False)
    return int(changed.sum())
