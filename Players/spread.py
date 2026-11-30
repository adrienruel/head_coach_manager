"""
Étalement des notes : la ligue d'origine avait des notes très resserrées (écart-type ~3 : presque tous les joueurs entre
78 et 86), ce qui rendait les listes illisibles. Les notes passent à une échelle plus large (moyenne ~74, écart-type ~6,5 :
de ~50 pour les remplaçants à 90+ pour les stars) en décalant les attributs applicables de chaque joueur.

    nouvelle note = C_NEW + K × (ancienne note − C_OLD)

Le moteur de match reste calé sur l'ancienne échelle : `engine_frame` remet les attributs à l'échelle d'origine avant le
calcul des matchs (la parité entre équipes et le nombre de points ne changent donc pas).
Tout est idempotent : on n'étale que des données encore à l'ancienne échelle (détectée à l'écart-type).
"""
import os

import numpy as np
import pandas as pd

K, C_OLD, C_NEW = 2.2, 82.0, 74.0
WIDE_STD = 5.5                     # au-dessus : déjà à la nouvelle échelle (ancienne ~3-4, nouvelle ~7-9)
TARGET_STD = 6.5                   # écart-type visé des joueurs sous contrat, par poste (entretenu chaque année)
META_COLUMNS = {"player_id", "name", "position", "grade", "age", "exp", "type", "drive", "college", "production", "index",
                "entry_grade", "entry_potential_grade", "entry_age", "potential_grade"}


def to_new(grade):
    return C_NEW + K * (np.asarray(grade, dtype=float) - C_OLD)


def to_legacy(grade):
    return C_OLD + (np.asarray(grade, dtype=float) - C_NEW) / K


def attribute_columns(df, attributes):
    return [a for a in attributes if a in df.columns]


def is_wide(grades):
    grades = pd.Series(grades).dropna()
    return len(grades) > 10 and float(grades.std()) > WIDE_STD


def stretch(df, cols, weights_by_pos, compute_grades, target_fn, potentials=None, passes=3):
    """
    Décale les attributs applicables (> 10) de chaque joueur pour que sa note devienne `target_fn(note)`.
    Plusieurs passes corrigent la perte due au plafond de 99. `potentials` (aligné par player_id) reçoit les mêmes décalages,
    ce qui conserve la marge de progression. Retourne (df, potentials) avec les notes recalculées.
    """
    df = df.copy()
    applicable = (df[cols].values > 10)
    original = df[cols].values.astype(float)
    grade = compute_grades(df, weights_by_pos).values
    want = target_fn(grade)
    for _ in range(passes):
        delta = np.nan_to_num(want - compute_grades(df, weights_by_pos).values)
        base = np.floor(delta)[:, None]
        shift = base + (np.random.rand(len(df), len(cols)) < (delta[:, None] - base))
        cur = df[cols].values.astype(float)
        df[cols] = np.where(applicable, np.clip(cur + shift, 1, 99), cur)
    df["grade"] = compute_grades(df, weights_by_pos)
    applied = df[cols].values.astype(float) - original
    if potentials is not None and len(potentials):
        pot = potentials.copy()
        index = df["player_id"].reset_index(drop=True)
        by_player = pd.DataFrame(applied, columns=cols)
        by_player["player_id"] = index
        by_player = by_player.drop_duplicates("player_id").set_index("player_id")
        rows = pot["player_id"].map(lambda p: p in by_player.index).values
        for c in cols:
            if c not in pot.columns:
                continue
            add = pot["player_id"].map(by_player[c]).fillna(0).values
            ok = rows & (pot[c].values > 10)
            pot.loc[ok, c] = np.clip(pot.loc[ok, c].values + add[ok], 1, 99)
        # le potentiel ne descend jamais sous la note actuelle
        cur = df.drop_duplicates("player_id").set_index("player_id")
        for c in cols:
            if c in pot.columns and c in cur.columns:
                now = pot["player_id"].map(cur[c])
                ok = now.notna() & (pot[c] > 10)
                pot.loc[ok, c] = np.maximum(pot.loc[ok, c], now[ok])
        pot["potential_grade"] = compute_grades(pot, weights_by_pos)
        return df, pot
    return df, potentials


def migrate_league(progress=lambda m: None):
    """Passe la ligue (joueurs, potentiels, classe de prospects en attente) à la nouvelle échelle. Retourne True si modifié."""
    import os
    from Players.players_progression import GRADE_TARGETS_PATH, _weights_by_position, compute_grades
    ratings = pd.read_csv("Players/all_players_ratings.csv")
    rt = pd.read_csv("Rosters/roster_table.csv")
    signed = ratings[ratings["player_id"].isin(rt["player"])]["grade"]
    attributes = pd.read_csv("Players/attribute_cat.csv", sep=";")["Attribute"].tolist()
    wbp = _weights_by_position(pd.read_csv("Players/Players_weights.csv", sep=";"))
    changed = False
    if not is_wide(signed):
        progress("Notes : étalement de la ligue (plus de variance)...")
        cols = attribute_columns(ratings, attributes)
        pots = pd.read_csv("Players/all_players_potentials.csv")
        ratings, pots = stretch(ratings, cols, wbp, compute_grades, to_new, pots)
        for column in ("entry_grade", "entry_potential_grade"):
            if column in ratings.columns:
                ratings[column] = to_new(ratings[column])
        ratings.to_csv("Players/all_players_ratings.csv", index=False)
        pots.to_csv("Players/all_players_potentials.csv", index=False)
        if os.path.exists(GRADE_TARGETS_PATH):
            targets = pd.read_csv(GRADE_TARGETS_PATH, index_col=0)
            targets["target"] = to_new(targets["target"])
            targets.to_csv(GRADE_TARGETS_PATH)
        if os.path.exists("Players/eval_previous.csv"):
            os.remove("Players/eval_previous.csv")           # ancienne échelle : plus comparable
        changed = True
    if os.path.exists("Draft/all_prospects_ratings.csv"):
        prospects = pd.read_csv("Draft/all_prospects_ratings.csv")
        if not is_wide(prospects["grade"]):
            cols = attribute_columns(prospects, attributes)
            pot_path = "Draft/all_prospects_potentials.csv"
            pots = pd.read_csv(pot_path, index_col=0) if os.path.exists(pot_path) else None
            prospects, pots = stretch(prospects, cols, wbp, compute_grades, to_new, pots)
            prospects.to_csv("Draft/all_prospects_ratings.csv", index=False)
            if pots is not None:
                pots.to_csv(pot_path)
            changed = True
    return changed


def maintain_spread(ratings, potentials, cols, weights_by_pos, compute_grades, signed_ids):
    """
    Entretien annuel : les progressions et la normalisation tassent peu à peu les notes. Si l'écart-type d'un poste
    (joueurs sous contrat) tombe sous 90 % de la cible, on l'étire doucement (au plus x1,15 par an).
    `potentials` doit avoir le même index que `ratings` (et une colonne player_id).
    """
    signed = ratings["player_id"].isin(signed_ids)
    for pos, g in ratings[signed].groupby("position")["grade"]:
        std, mean = float(g.std()), float(g.mean())
        if not np.isfinite(std) or std <= 0 or std >= 0.9 * TARGET_STD:
            continue
        k = min(1.15, TARGET_STD / std)
        mask = (ratings["position"] == pos).values
        sub, pot = stretch(ratings[mask], cols, weights_by_pos, compute_grades,
                           lambda g_, m=mean, k_=k: m + k_ * (g_ - m), potentials[mask])
        ratings.loc[mask, cols + ["grade"]] = sub[cols + ["grade"]].values
        potentials.loc[mask, [c for c in pot.columns if c in potentials.columns]] = pot[[c for c in pot.columns if c in potentials.columns]].values
        print(f"  étalement {pos}: écart-type {std:.1f} -> x{k:.2f}")
    return ratings, potentials


def engine_frame(df):
    """Remet les attributs à l'échelle d'origine pour le moteur de match (si les notes sont à la nouvelle échelle)."""
    if "grade" not in df.columns or not is_wide(df["grade"]):
        return df
    df = df.copy()
    legacy = to_legacy(df["grade"].values)
    offset = (df["grade"].values - legacy)[:, None]
    cols = attribute_columns(df, pd.read_csv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "attribute_cat.csv"), sep=";")["Attribute"].tolist())
    values = df[cols].values.astype(float)
    df[cols] = np.where(values > 10, np.clip(values - offset, 1, 99), values)
    df["grade"] = legacy
    return df
