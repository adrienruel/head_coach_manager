"""
Plaquage et force des postes offensifs (RB, FB, WR, TE) : jusqu'ici à 10 (« sans rapport avec le poste »), si bien que les équipes spéciales n'auraient été jouées que par des
défenseurs. Ces attributs ne comptent pas dans la note du poste (poids 0) : ils servent aux équipes spéciales (couverture, blocs, retours), où un WR rapide qui plaque
bien vaut un LB. Les « joueurs d'équipes spéciales » (environ un sur quatre) y excellent ; les autres plaquent comme on peut le faire quand ce n'est pas son métier.
"""
import numpy as np
import pandas as pd

POSITIONS = ("RB", "FB", "WR", "TE")
SPECIALIST_SHARE = 0.25
BASE = 10.0


SNAP_POSITIONS = ("QB", "RB", "FB", "WR", "TE", "OL", "DL", "LB", "CB", "S")


def fill_snapping(df: pd.DataFrame, seed=None) -> pd.DataFrame:
    """
    Les joueurs de champ ont long_snapping = 10 (neutre) : si le long snapper est blessé, personne ne sait snapper. Un joueur de champ sur dix environ (surtout TE, OL, LB)
    a appris à snapper (35-60), les autres restent entre 10 et 25. Idempotent : seules les lignes à 10 pile sont tirées.
    """
    if "long_snapping" not in df.columns:
        return df
    # la première classe de draft n'avait pas cette note : vide, elle devenait 100 à la progression suivante (tous les rookies en long snappers parfaits)
    wrong = (df["position"] != "LS") & (df["long_snapping"].isna() | (df["long_snapping"] >= 100))
    if wrong.any():
        df.loc[wrong, "long_snapping"] = BASE
    rng = np.random.default_rng(None if seed is None else seed + 1)
    m = df["position"].isin(SNAP_POSITIONS) & (df["long_snapping"] == BASE)
    n = int(m.sum())
    if not n:
        return df
    pos = df.loc[m, "position"]
    chance = np.where(pos.isin(["TE", "OL", "LB"]), 0.14, 0.04)
    skilled = rng.random(n) < chance
    df.loc[m, "long_snapping"] = np.where(skilled, rng.integers(35, 61, n), rng.integers(11, 26, n))
    return df


def fill(df: pd.DataFrame, seed=None) -> pd.DataFrame:
    """Donne tackle / strength aux RB, WR et TE qui les ont à la valeur neutre (10). Idempotent : les lignes déjà remplies ne bougent pas."""
    df = fill_snapping(df, seed)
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


def fill_prospects(prospects, potentials, seed=None):
    """Notes d'équipes spéciales d'une classe qui entre dans la ligue (les anciennes classes ne les ont pas) ; le potentiel de ces notes est la note elle-même."""
    out = prospects.copy()
    if "long_snapping" not in out.columns:
        out["long_snapping"] = BASE
    cols = ["tackle", "strength", "long_snapping"]
    before = out.reindex(columns=cols)
    out = fill(out, seed)
    pot = potentials.copy()
    new = out.drop_duplicates("player_id").set_index("player_id")
    changed = pot["player_id"].isin(out.loc[(out[cols] != before).any(axis=1), "player_id"])
    if "long_snapping" not in pot.columns:
        pot["long_snapping"] = pot["player_id"].map(new["long_snapping"]).fillna(BASE)
    for c in cols:
        if c in pot.columns and changed.any():
            pot.loc[changed, c] = pot.loc[changed, "player_id"].map(new[c])
    return out, pot


def migrate(root=".", seed=2027) -> int:
    """Applique `fill` aux joueurs existants (ratings, puis potentiels et archives avec les mêmes valeurs). Retourne le nombre de joueurs touchés."""
    import os
    p = lambda f: os.path.join(root, "Players", f)  # noqa: E731
    ratings = pd.read_csv(p("all_players_ratings.csv"))
    cols = [c for c in ("tackle", "strength", "long_snapping") if c in ratings.columns]
    before = ratings[cols].copy()
    ratings = fill(ratings, seed)
    changed = (ratings[cols] != before).any(axis=1)
    if not changed.any():
        return 0
    ratings.to_csv(p("all_players_ratings.csv"), index=False)
    new = ratings.loc[changed].set_index("player_id")[cols]
    for f in ("all_players_potentials.csv", "archived_players.csv"):
        if os.path.exists(p(f)):
            df = pd.read_csv(p(f))
            m = df["player_id"].isin(new.index)
            if not m.any():                                   # pandas 3 : une série vide de texte ne s'écrit pas dans une colonne float
                continue
            for c in cols:
                if c in df.columns:
                    df.loc[m, c] = df.loc[m, "player_id"].map(new[c])
            df.to_csv(p(f), index=False)
    return int(changed.sum())
