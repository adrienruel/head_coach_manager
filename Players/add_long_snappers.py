"""
Migration : ajoute le poste LS (long snapper) à une base existante. Idempotente (ne fait rien si des LS existent déjà).

- colonne `long_snapping` (10 = sans rapport avec le poste, comme kick_* pour les autres) dans ratings / potentiels / espn ;
- `PER_TEAM` LS par équipe sous contrat minimum, plus `FREE` LS libres (réserve de remplaçants) ;
- jamais draftés : ils n'entrent dans aucune classe de prospects.
Usage : python -m Players.add_long_snappers [dossier_racine]
"""
import os
import sys

import numpy as np
import pandas as pd

from Players.generate_players import ls_generation

PER_TEAM = 1
FREE = 40
BASE = 10.0
GRADE_LETTERS = [("A+", 89), ("A", 87), ("A-", 85), ("B+", 82), ("B", 79), ("B-", 76), ("C+", 73), ("C", 70), ("C-", 67), ("D+", 64), ("D", 60), ("D-", 55)]


DEFAULT_WEIGHTS = {"long_snapping": 60, "awareness": 15, "tackle": 8, "run_block_strength": 5, "durability": 5, "speed": 4, "size": 3}    # poids d'un LS si le fichier n'en a pas


def grade_of(row, weights):
    match = weights[weights["Philosophy"] == row["type"]] if len(weights) else weights
    if len(match):
        w = match.iloc[0]
        cols = [c for c in weights.columns if c not in ("Position", "Philosophy")]
        pairs = [(float(w[c]), c) for c in cols]
    else:                                                    # aucun poids de LS dans le fichier (preset ancien, fichier du jeu sans LS) : poids par défaut
        pairs = [(float(v), c) for c, v in DEFAULT_WEIGHTS.items()]
    num = sum(wt * float(row.get(c, BASE)) for wt, c in pairs)
    den = sum(wt for wt, _ in pairs)
    return num / den


def letter(g):
    for let, lo in GRADE_LETTERS:
        if g >= lo:
            return let
    return "F"


def _ensure_weights(root="."):
    """Poids des notes : le poste LS et la colonne long_snapping doivent exister (preset ancien, ou fichier du jeu sans LS). Retourne les poids."""
    weights_path = os.path.join(root, "Players", "Players_weights.csv")
    weights = pd.read_csv(weights_path, sep=";")
    changed = False
    for c in DEFAULT_WEIGHTS:                                # colonne d'attribut ajoutée avec le poste (long_snapping) : 0 pour les autres postes
        if c not in weights.columns:
            weights[c] = 0.0
            changed = True
    if "LS" not in set(weights["Position"]):                 # aucune ligne LS : poids par défaut, un par type de LS
        rows = [{"Position": "LS", "Philosophy": kind, **{c: float(DEFAULT_WEIGHTS.get(c, 0)) for c in weights.columns if c not in ("Position", "Philosophy")}}
                for kind in ls_generation.TYPES]
        weights = pd.concat([weights, pd.DataFrame(rows)], ignore_index=True)
        changed = True
    if changed:
        weights.to_csv(weights_path, sep=";", index=False)
    return weights


def migrate(root=".", seed=2026):
    p = lambda *a: os.path.join(root, *a)
    ratings = pd.read_csv(p("Players", "all_players_ratings.csv"))
    _ensure_minimum(root)
    _ensure_archive_columns(root)
    _ensure_weights(root)                                    # même si les LS existent déjà : un preset a pu être réenregistré sans leurs poids
    if (ratings["position"] == "LS").any():
        return 0
    pot = pd.read_csv(p("Players", "all_players_potentials.csv"))
    espn = pd.read_csv(p("Players", "all_players_espn.csv"))
    weights = _ensure_weights(root)
    weights = weights[weights["Position"] == "LS"]
    teams = pd.read_csv(p("Teams", "team_info.csv"))
    n_teams = len(teams)
    n = n_teams * PER_TEAM + FREE
    for df in (ratings, pot, espn):
        if "long_snapping" not in df.columns:
            df["long_snapping"] = BASE
    new = append_players(root, n, seed, ratings, pot, espn, weights)

    cat = p("Players", "attribute_cat.csv")
    txt = open(cat, encoding="utf-8", newline="").read()
    if "long_snapping" not in txt:
        nl = "\r\n" if "\r\n" in txt else "\n"
        open(cat, "w", encoding="utf-8", newline="").write(txt.rstrip("\r\n") + nl + "long_snapping;technical" + nl)

    _extend_position_tables(root)
    rt = pd.read_csv(p("Rosters", "roster_table.csv"))
    ct = pd.read_csv(p("Rosters", "contracts.csv"))
    ids = new["player_id"].tolist()
    team_rows = ids[:n_teams * PER_TEAM]
    salary = int(ct["Offer"].min()) if len(ct) else 1000000
    add = [{"team": i % n_teams, "player": pid, "contract": 2} for i, pid in enumerate(team_rows)]
    rt = pd.concat([rt, pd.DataFrame(add)], ignore_index=True)
    ct = pd.concat([ct, pd.DataFrame([{"Team": a["team"], "Player": a["player"], "Offer": salary} for a in add])], ignore_index=True)
    rt.to_csv(p("Rosters", "roster_table.csv"), index=False)
    ct.to_csv(p("Rosters", "contracts.csv"), index=False)
    return n


def _max_id(root, ratings):
    """Plus grand numéro de joueur déjà attribué : ligue, classe de draft en cours et joueurs archivés (un identifiant ne sert qu'une fois)."""
    ids = [ratings["player_id"]]
    for folder, name in (("Draft", "all_prospects_ratings.csv"), ("Players", "archived_players.csv")):
        path = os.path.join(root, folder, name)
        if os.path.exists(path):
            df = pd.read_csv(path)
            if "player_id" in df.columns:
                ids.append(df["player_id"])
    nums = pd.concat(ids).dropna().astype(str).str.extract(r"(\d+)$")[0].dropna().astype(int)
    return int(nums.max()) if len(nums) else 0


def append_players(root, n, seed, ratings, pot, espn, weights):
    """Crée `n` long snappers libres et les écrit dans les trois fichiers de joueurs ; retourne leur table."""
    p = lambda *a: os.path.join(root, *a)  # noqa: E731
    new = ls_generation.generate(n, seed)
    for c in ratings.columns:
        if c not in new.columns:
            new[c] = np.nan
    for c in [c for c in ratings.columns if c not in ("name", "type", "position", "player_id") and ratings[c].dtype != object]:
        if c in new.columns and c not in ("age", "exp", "grade"):
            new[c] = new[c].fillna(BASE)
    new["grade"] = [grade_of(r, weights) for _, r in new.iterrows()]
    last = _max_id(root, ratings)
    new["player_id"] = [f"PLY{last + 1 + i:06d}" for i in range(n)]
    new["years_unsigned"] = 0.0
    new["drive"] = np.clip(np.random.default_rng(seed).normal(65, 12, n), 30, 99).round()
    for c in ("dev_coach_cum", "dev_drive_cum", "dev_luck_cum"):
        new[c] = 0.0
    new["entry_grade"], new["entry_potential_grade"], new["entry_age"] = new["grade"], new["grade"], new["age"]
    # un long snapper n'a pas de plafond de formation : son potentiel est sa note
    ratings = pd.concat([ratings, new[[c for c in ratings.columns if c in new.columns]]], ignore_index=True)
    pn = new.copy()
    pn["potential_grade"] = pn["grade"]
    pot = pd.concat([pot, pn[[c for c in pot.columns if c in pn.columns]]], ignore_index=True)
    en = new.copy()
    en["espn_grade"] = en["grade"].map(letter)
    espn = pd.concat([espn, en[[c for c in espn.columns if c in en.columns]]], ignore_index=True)
    ratings.to_csv(p("Players", "all_players_ratings.csv"), index=False)
    pot.to_csv(p("Players", "all_players_potentials.csv"), index=False)
    espn.to_csv(p("Players", "all_players_espn.csv"), index=False)

    return new


def add_free_snappers(n, seed=None, root="."):
    """Renouvellement annuel : `n` nouveaux long snappers libres (ils ne sont jamais draftés : seule source du poste avec la génération initiale)."""
    ratings = pd.read_csv(os.path.join(root, "Players", "all_players_ratings.csv"))
    pot = pd.read_csv(os.path.join(root, "Players", "all_players_potentials.csv"))
    espn = pd.read_csv(os.path.join(root, "Players", "all_players_espn.csv"))
    weights = pd.read_csv(os.path.join(root, "Players", "Players_weights.csv"), sep=";")
    weights = weights[weights["Position"] == "LS"]
    for df in (ratings, pot, espn):
        if "long_snapping" not in df.columns:
            df["long_snapping"] = BASE
    append_players(root, n, seed, ratings, pot, espn, weights)
    return n


def _ensure_archive_columns(root):
    """Les fichiers de joueurs partis (retraités, archivés) reçoivent la colonne en dernier, comme le fichier des ratings : les lignes ajoutées ensuite gardent la même largeur."""
    for f in ("archived_players.csv", "retired_players.csv", "all_players_ratings_tmp.csv", "all_players_potentials_tmp.csv"):
        path = os.path.join(root, "Players", f)
        if os.path.exists(path):
            df = pd.read_csv(path)
            if "kick_power" in df.columns and "long_snapping" not in df.columns:
                df["long_snapping"] = BASE
                df.to_csv(path, index=False)


def _ensure_minimum(root):
    """Le roster minimum doit connaître le poste LS (les presets anciens n'ont pas la ligne)."""
    path = os.path.join(root, "Rosters", "roster_minimum.csv")
    df = pd.read_csv(path, sep=";")
    if "LS" not in set(df["position"]):
        df.loc[len(df)] = ["LS", 1, 1, 1, 1]
        df.to_csv(path, sep=";", index=False)


def _extend_position_tables(root):
    """Les tables à une colonne par poste reçoivent LS : évaluations des scouts (comme le P), besoins (comblés), philosophie de poste."""
    for f in ("scouts.csv", "expired.csv", "coaches.csv"):
        path = os.path.join(root, "Coaches", f)
        if not os.path.exists(path):
            continue
        df = pd.read_csv(path)
        for pre in ("eval_", "pot_eval_"):
            if pre + "P" in df.columns and pre + "LS" not in df.columns:
                df.insert(list(df.columns).index(pre + "P") + 1, pre + "LS", df[pre + "P"])
        df.to_csv(path, index=False)
    for f, value in (("team_needs.csv", "Filled"), ("team_players_philosophy.csv", "Balanced")):
        path = os.path.join(root, "Teams", f)
        if os.path.exists(path):
            df = pd.read_csv(path)
            if "LS" not in df.columns:
                df["LS"] = value
                df.to_csv(path, index=False)
    path = os.path.join(root, "Players", "grade_targets.csv")
    if os.path.exists(path):
        df = pd.read_csv(path, header=None if not open(path).readline().lower().startswith("position") else 0)
        if "LS" not in df.iloc[:, 0].astype(str).tolist():
            ref = df[df.iloc[:, 0].astype(str) == "K"]
            if len(ref):
                df.loc[len(df)] = ["LS", float(ref.iloc[0, 1])]
                df.to_csv(path, index=False, header=open(path).readline().lower().startswith("position"))


if __name__ == "__main__":
    print(migrate(sys.argv[1] if len(sys.argv) > 1 else "."), "long snappers ajoutés")
