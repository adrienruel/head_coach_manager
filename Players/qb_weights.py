"""
Ce que vaut un quarterback : la note affichée (profil Balanced) et la note selon la philosophie de l'équipe (Teams/coach_philosophy.offense_profile).

Les poids de Balanced suivent le moteur : matchs où les attributs des deux QB sont tirés au hasard, régression sur l'écart au score. +10 d'accuracy vaut environ
2,7 points par match, +10 d'awareness 2,3, +10 de bras 2,0, +10 de vitesse, de gabarit ou de trucking presque rien. Le learning compte par la maîtrise du playbook, la
durabilité par les matchs joués. Les autres profils gardent ce socle et le penchent vers ce que le coordinateur recherche.

Une partie sauvegardée transporte sa propre table de poids : `migrate` la met à jour et recalcule les notes des QB (comme Players/add_fullbacks.py).
"""
import os

import pandas as pd

PROFILES = {                      # somme : 100
    "Balanced": {"accuracy": 31, "awareness": 25, "arm_talent": 21, "learning": 7, "durability": 5, "agility": 5, "speed": 3, "size": 2, "carrying": 1},
    "Pocket": {"accuracy": 36, "awareness": 28, "arm_talent": 18, "learning": 8, "durability": 5, "agility": 2, "size": 3},
    "Strong Arm": {"accuracy": 27, "awareness": 20, "arm_talent": 34, "learning": 5, "durability": 5, "agility": 4, "speed": 2, "size": 3},
    "Game Manager": {"accuracy": 34, "awareness": 32, "arm_talent": 12, "learning": 11, "durability": 5, "agility": 3, "speed": 1, "carrying": 2},
    "Scrambler": {"accuracy": 24, "awareness": 21, "arm_talent": 17, "learning": 4, "durability": 5, "agility": 11, "speed": 13, "carrying": 5},
}
ENGINE = {"accuracy": 0.37, "awareness": 0.30, "arm_talent": 0.27, "learning": 0.04, "agility": 0.02}      # ce que voit un GM à l'œil parfait (Teams/engine_fit.py)
GRADED = (("Players/all_players_ratings.csv", ("grade",)), ("Players/all_players_potentials.csv", ("grade", "potential_grade")), ("Rosters/full_roster.csv", ("grade",)),
          ("Draft/all_prospects_ratings.csv", ("grade",)), ("Draft/all_prospects_potentials.csv", ("grade", "potential_grade")))


def _table(path):
    weights = pd.read_csv(path, sep=";")
    out, changed = weights.copy(), False
    columns = [c for c in weights.columns if c not in ("Position", "Philosophy")]
    out[columns] = out[columns].astype(float)
    for kind, mine in PROFILES.items():
        row = (weights["Position"] == "QB") & (weights["Philosophy"] == kind)
        wanted = [float(mine.get(c, 0.0)) for c in columns]
        if row.any() and list(out.loc[row, columns].iloc[0]) != wanted:
            out.loc[row, columns] = wanted
            changed = True
    return out, changed


def _engine_table(path):
    df = pd.read_csv(path, sep=";")
    qb = df[df["Position"] == "QB"]
    if qb.empty or dict(zip(qb["attribute"], qb["weight"])) == ENGINE:
        return df, False
    mine = pd.DataFrame([{**qb.iloc[0].to_dict(), "attribute": a, "weight": w} for a, w in ENGINE.items()], columns=df.columns)
    return pd.concat([mine, df[df["Position"] != "QB"]], ignore_index=True), True


def _regrade(root, balanced):
    """Notes des QB recalculées avec les nouveaux poids. Dans chaque fichier, un potentiel ne passe pas sous le niveau actuel."""
    level = {}
    for name, columns in GRADED:
        path = os.path.join(root, *name.split("/"))
        if not os.path.exists(path):
            continue
        df = pd.read_csv(path, dtype={"player_id": str}, low_memory=False)
        rows = df["position"] == "QB" if "position" in df.columns else pd.Series(False, index=df.index)
        attributes = [a for a in balanced if a in df.columns]
        if not rows.any() or len(attributes) < len(balanced):
            continue
        score = sum(df.loc[rows, a].astype(float) * balanced[a] for a in attributes) / sum(balanced.values())
        if columns == ("grade",):
            df.loc[rows, "grade"] = score
            level.update(zip(df.loc[rows, "player_id"], score))
        else:                                                    # fichier des potentiels : ses attributs sont les plafonds, sa colonne « grade » le niveau actuel
            now = df.loc[rows, "player_id"].map(level)
            if "grade" in df.columns:
                df.loc[rows, "grade"] = now.fillna(df.loc[rows, "grade"])
            df.loc[rows, "potential_grade"] = pd.concat([score, now], axis=1).max(axis=1)
        df.to_csv(path, index=False)


def migrate(root="."):
    """Met les poids des QB à jour et recalcule leurs notes. True si quelque chose a changé ; sans effet la fois suivante."""
    path, engine = (os.path.join(root, "Players", f) for f in ("Players_weights.csv", "engine_weights.csv"))
    if not os.path.exists(path):
        return False
    weights, changed = _table(path)
    if os.path.exists(engine):
        table, stale = _engine_table(engine)
        if stale:
            table.to_csv(engine, sep=";", index=False)
    if changed:
        _regrade(root, PROFILES["Balanced"])
        weights.to_csv(path, sep=";", index=False)              # en dernier : une migration interrompue recommence
    return changed
