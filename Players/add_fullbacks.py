"""
Migration : le fullback devient un poste (FB). Jusqu'ici c'était un rôle déduit des attributs d'un running back (Players/roles.py) : les RB les plus massifs et les moins
rapides (environ 12 %) jouaient le fullback. Idempotente (rien à convertir si des FB existent déjà ; les tables sont complétées dans tous les cas).

- les RB qui jouaient le rôle de FB passent au poste FB (ratings, potentiels, espn, classe de draft, archives, tableaux dérivés), avec un type de fullback ;
- notes recalculées avec les poids du poste (Players_weights.csv : blocage, masse et hargne comptent, la vitesse à peine) ;
- poids, minimum de roster, objectif de note, colonnes par poste (scouts, besoins, philosophie de poste) : le FB reprend celles du RB ;
- `FREE` fullbacks libres en plus (réserve de remplaçants), puis quelques-uns de plus chaque année (Game/udfa.py).
Usage : python -m Players.add_fullbacks [dossier_racine]
"""
import os
import sys

import numpy as np
import pandas as pd

from Players import roles
from Players.generate_players import fb_generation

FREE = 12                       # fullbacks libres ajoutés (la ligue de départ n'en a qu'une trentaine, pour une trentaine d'équipes qui en jouent)
BASE = 10.0
TYPE_WEIGHTS = {            # écarts au poids équilibré (chaque type pèse un peu plus sur ce qui le définit)
    "Lead Blocker": {"run_block_strength": 4, "run_block_footwork": 3, "pass_block_footwork": 1, "pass_block_strenght": 1, "carrying": -2, "catching": -2},
    "Short Yardage": {"carrying": 6, "trucking": 4, "run_block_strength": -2, "run_block_footwork": -2, "catching": -2},
    "H-Back": {"catching": 6, "route running": 4, "speed": 2, "run_block_strength": -4, "run_block_footwork": -3, "trucking": -3},
    "Balanced": {},
}
BALANCED_WEIGHTS = {"awareness": 7, "speed": 3, "learning": 5, "size": 6, "durability": 5, "trucking": 8, "agility": 2, "carrying": 4, "stamina": 5, "catching": 5, "route running": 2,
                    "pass_block_footwork": 6, "pass_block_strenght": 6, "run_block_footwork": 16, "run_block_strength": 18, "vision": 2}
STATE_FILES = (("Players", "all_players_ratings.csv"), ("Players", "all_players_potentials.csv"), ("Players", "all_players_espn.csv"), ("Players", "archived_players.csv"),
               ("Players", "retired_players.csv"), ("Draft", "all_prospects_ratings.csv"), ("Draft", "all_prospects_potentials.csv"), ("Draft", "all_prospects_espn.csv"),
               ("Draft", "draftboards.csv"), ("Rosters", "full_roster.csv"), ("Rosters", "depth_chart.csv"), ("Teams", "team_players_evaluation.csv"))


def weights_row(kind):
    w = dict(BALANCED_WEIGHTS)
    for k, d in TYPE_WEIGHTS.get(kind, {}).items():
        w[k] = w.get(k, 0) + d
    return w


def _ensure_weights(root):
    path = os.path.join(root, "Players", "Players_weights.csv")
    weights = pd.read_csv(path, sep=";")
    if "FB" in set(weights["Position"]):
        return weights
    rows = []
    for kind in fb_generation.TYPES:
        w = weights_row(kind)
        rows.append({"Position": "FB", "Philosophy": kind, **{c: float(w.get(c, 0)) for c in weights.columns if c not in ("Position", "Philosophy")}})
    weights = pd.concat([weights, pd.DataFrame(rows)], ignore_index=True)
    weights.to_csv(path, sep=";", index=False)
    return weights


def _ensure_minimum(root):
    """Le roster minimum connaît le poste FB. Le minimum réel est celui de la philosophie de l'équipe (Game/fullback.py) : ici 0, plafond de 3."""
    path = os.path.join(root, "Rosters", "roster_minimum.csv")
    df = pd.read_csv(path, sep=";")
    if "FB" not in set(df["position"]):
        at = list(df["position"]).index("RB") + 1 if "RB" in set(df["position"]) else len(df)
        top = pd.DataFrame([{"position": "FB", "minimum": 0, "maximum": 3, "for_ratings": 1, "maximum_active": 2}])
        pd.concat([df.iloc[:at], top, df.iloc[at:]], ignore_index=True).to_csv(path, sep=";", index=False)


def roster_minimum(path="Rosters/roster_minimum.csv"):
    """Le tableau des effectifs par poste, avec la ligne FB même si le fichier date d'avant le poste (preset ou sauvegarde ancienne restaurée en cours de route)."""
    df = pd.read_csv(path, sep=";")
    if "FB" not in set(df["position"]):
        at = list(df["position"]).index("RB") + 1 if "RB" in set(df["position"]) else len(df)
        top = pd.DataFrame([{"position": "FB", "minimum": 0, "maximum": 3, "for_ratings": 1, "maximum_active": 2}])
        df = pd.concat([df.iloc[:at], top, df.iloc[at:]], ignore_index=True)
    return df


def _after(df, anchor, new, values):
    if anchor in df.columns and new not in df.columns:
        df.insert(list(df.columns).index(anchor) + 1, new, values)
        return True
    return False


def _extend_position_tables(root):
    """Les tables à une colonne par poste reçoivent FB, copie de celles du RB : évaluations des scouts, besoins (comblés), philosophie de poste."""
    for f in ("scouts.csv", "expired.csv", "coaches.csv"):
        path = os.path.join(root, "Coaches", f)
        if os.path.exists(path):
            df = pd.read_csv(path)
            hit = False
            for pre in ("eval_", "pot_eval_"):
                hit = _after(df, pre + "RB", pre + "FB", df[pre + "RB"] if pre + "RB" in df.columns else None) or hit
            if hit:
                df.to_csv(path, index=False)
    path = os.path.join(root, "Teams", "team_scouts.csv")
    if os.path.exists(path):
        df = pd.read_csv(path)
        hit = False
        for k in ("physical", "technical", "mental"):
            hit = _after(df, f"RB_{k}", f"FB_{k}", df[f"RB_{k}"] if f"RB_{k}" in df.columns else None) or hit
        if hit:
            df.to_csv(path, index=False)
    for f, value in (("team_needs.csv", "Filled"), ("team_players_philosophy.csv", "Balanced")):
        path = os.path.join(root, "Teams", f)
        if os.path.exists(path):
            df = pd.read_csv(path)
            if _after(df, "RB", "FB", value):
                df.to_csv(path, index=False)


def _fb_type(r):
    if r["carrying"] >= 72 and r["trucking"] >= 70:
        return "Short Yardage"
    if r["catching"] >= 66 and r["speed"] >= 72:
        return "H-Back"
    return "Lead Blocker" if r["run_block_strength"] >= 58 else "Balanced"


def _set_target(root, ratings):
    """Objectif de note du poste (Players/grade_targets.csv) : la moyenne des FB de départ, pour qu'aucune correction ne les tire."""
    path = os.path.join(root, "Players", "grade_targets.csv")
    if not os.path.exists(path):
        return
    df = pd.read_csv(path)
    if "FB" in set(df["position"].astype(str)):
        return
    fb = ratings[ratings["position"] == "FB"]["grade"]
    value = float(fb.mean()) if len(fb) else 70.0
    pd.concat([df, pd.DataFrame([{"position": "FB", "target": value}])], ignore_index=True).to_csv(path, index=False)


def _convert(root, fb_ids, kinds, grades):
    """Passe les joueurs `fb_ids` au poste FB dans tous les fichiers où ils figurent (type et notes recalculées dans les fichiers de joueurs)."""
    for folder, name in STATE_FILES:
        path = os.path.join(root, folder, name)
        if not os.path.exists(path):
            continue
        df = pd.read_csv(path)
        pos = "position" if "position" in df.columns else "Position" if "Position" in df.columns else None
        if pos is None or "player_id" not in df.columns:
            continue
        m = df["player_id"].isin(fb_ids)
        if not m.any():
            continue
        df.loc[m, pos] = "FB"
        if "type" in df.columns:
            df.loc[m, "type"] = df.loc[m, "player_id"].map(kinds)
        for col in ("grade", "potential_grade"):
            if col in df.columns and col in grades:
                df.loc[m, col] = df.loc[m, "player_id"].map(grades[col]).fillna(df.loc[m, col])
        df.to_csv(path, index=False)


def migrate(root=".", seed=2027):
    """Retourne le nombre de joueurs passés au poste FB (0 si la base en a déjà)."""
    from Players.players_progression import _weights_by_position, compute_grades
    p = lambda *a: os.path.join(root, *a)  # noqa: E731
    if not os.path.exists(p("Players", "all_players_ratings.csv")):
        return 0
    ratings = pd.read_csv(p("Players", "all_players_ratings.csv"))
    weights = _ensure_weights(root)
    _ensure_minimum(root)
    _extend_position_tables(root)
    if (ratings["position"] == "FB").any():
        return 0
    wbp = {"FB": _weights_by_position(weights)["FB"]}
    ids, kinds, grades = set(), {}, {"grade": {}, "potential_grade": {}}
    sources = [("Players", "all_players_ratings.csv", "grade"), ("Players", "all_players_potentials.csv", "potential_grade"),
               ("Draft", "all_prospects_ratings.csv", "grade"), ("Draft", "all_prospects_potentials.csv", "potential_grade")]
    for folder, name, col in sources[:1] + sources[2:3]:                      # le masque se lit sur les notes (ratings), jamais sur les potentiels
        path = p(folder, name)
        if os.path.exists(path):
            df = pd.read_csv(path)
            if "position" in df.columns and len(df):
                ids |= set(df.loc[roles.fullback_mask(df), "player_id"])
    for folder, name, col in sources:
        path = p(folder, name)
        if not os.path.exists(path):
            continue
        df = pd.read_csv(path)
        m = df["player_id"].isin(ids)
        if not m.any():
            continue
        sub = df[m].copy()
        sub["position"] = "FB"
        for c in ("catching", "carrying", "trucking", "speed", "run_block_strength"):
            sub[c] = pd.to_numeric(sub[c], errors="coerce").fillna(BASE)
        if col == "grade":
            kinds.update(dict(zip(sub["player_id"], sub.apply(_fb_type, axis=1))))
        grades[col].update(dict(zip(sub["player_id"], compute_grades(sub, wbp))))
    _convert(root, ids, kinds, grades)
    ratings = pd.read_csv(p("Players", "all_players_ratings.csv"))
    _set_target(root, ratings)
    added = add_free_fullbacks(FREE, seed, root)
    _sign_where_missing(root)
    return len(ids) + added


def _sign_where_missing(root):
    """Chaque équipe dont le schéma joue un fullback et qui n'en a aucun signe le meilleur fullback libre au minimum (la ligue de départ ne démarre pas avec la moitié des équipes sans fullback)."""
    from Game import fullback
    p = lambda *a: os.path.join(root, *a)  # noqa: E731
    if not (os.path.exists(p("Rosters", "roster_table.csv")) and os.path.exists(p("Teams", "team_info.csv"))):
        return 0
    teams = pd.read_csv(p("Teams", "team_info.csv"), sep=";")["Team"].tolist()
    ratings = pd.read_csv(p("Players", "all_players_ratings.csv"), usecols=["player_id", "position", "grade"])
    rt, ct = pd.read_csv(p("Rosters", "roster_table.csv")), pd.read_csv(p("Rosters", "contracts.csv"))
    fbs = ratings[ratings["position"] == "FB"]
    free = fbs[~fbs["player_id"].isin(set(rt["player"]))].sort_values("grade", ascending=False)["player_id"].tolist()
    have = rt[rt["player"].isin(set(fbs["player_id"]))].groupby("team").size().to_dict()
    salary = int(ct["Offer"].min()) if len(ct) else 1000000
    add = []
    for i, team in enumerate(teams):
        if free and fullback.limits(team, p("Teams", "team_players_philosophy.csv"))[0] >= 1 and have.get(i, 0) < 1:
            add.append({"team": i, "player": free.pop(0), "contract": 2})
    if add:
        pd.concat([rt, pd.DataFrame(add)], ignore_index=True).to_csv(p("Rosters", "roster_table.csv"), index=False)
        pd.concat([ct, pd.DataFrame([{"Team": a["team"], "Player": a["player"], "Offer": salary} for a in add])], ignore_index=True).to_csv(p("Rosters", "contracts.csv"), index=False)
    return len(add)


def _max_id(root, ratings):
    from Players.add_long_snappers import _max_id as m
    return m(root, ratings)


def add_free_fullbacks(n, seed=None, root=".", prospect=False):
    """`n` nouveaux fullbacks libres (réserve de remplaçants, renouvellement annuel). Retourne le nombre ajouté."""
    from Players.players_progression import _weights_by_position, compute_grades
    p = lambda *a: os.path.join(root, *a)  # noqa: E731
    ratings = pd.read_csv(p("Players", "all_players_ratings.csv"))
    pot = pd.read_csv(p("Players", "all_players_potentials.csv"))
    espn = pd.read_csv(p("Players", "all_players_espn.csv"))
    weights = _ensure_weights(root)
    new = fb_generation.generate(n, seed)
    for c in ratings.columns:
        if c not in new.columns:
            new[c] = np.nan
    for c in [c for c in ratings.columns if c not in ("name", "type", "position", "player_id") and ratings[c].dtype != object]:
        if c not in ("age", "exp", "grade"):
            new[c] = new[c].fillna(BASE)
    new["grade"] = compute_grades(new, {"FB": _weights_by_position(weights)["FB"]})
    last = _max_id(root, ratings)
    new["player_id"] = [f"PLY{last + 1 + i:06d}" for i in range(n)]
    new["years_unsigned"] = 0.0
    new["drive"] = np.clip(np.random.default_rng(seed).normal(65, 12, n), 30, 99).round()
    for c in ("dev_coach_cum", "dev_drive_cum", "dev_luck_cum"):
        new[c] = 0.0
    new["entry_grade"], new["entry_age"] = new["grade"], new["age"]
    new["entry_potential_grade"] = new["grade"] + np.random.default_rng(seed).uniform(0, 4, n)
    from Players import st_attributes
    new = st_attributes.fill(new, seed)
    rows = new[[c for c in ratings.columns if c in new.columns]]
    pn = new.copy()
    pn["potential_grade"] = new["entry_potential_grade"]
    en = new.copy()
    from Players.add_long_snappers import letter
    en["espn_grade"] = en["grade"].map(letter)
    pd.concat([ratings, rows], ignore_index=True).to_csv(p("Players", "all_players_ratings.csv"), index=False)
    pd.concat([pot, pn[[c for c in pot.columns if c in pn.columns]]], ignore_index=True).to_csv(p("Players", "all_players_potentials.csv"), index=False)
    pd.concat([espn, en[[c for c in espn.columns if c in en.columns]]], ignore_index=True).to_csv(p("Players", "all_players_espn.csv"), index=False)
    return n


if __name__ == "__main__":
    print(migrate(sys.argv[1] if len(sys.argv) > 1 else "."), "fullbacks")
