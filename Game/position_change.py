"""
Conversion de poste à l'intersaison : un joueur change de rôle (OT, guard, centre, DE / DT...) ou de poste voisin (CB / S, DL / LB, WR / TE...).
Il n'a plus la pénalité « pas à son rôle » (Players/roles.misfit) mais perd du learning et de la technique : un métier à réapprendre. Son potentiel
ne bouge pas, la progression des saisons suivantes lui rend donc une partie de ce qu'il a perdu. Une conversion par joueur et par saison.
Les équipes IA s'en servent pour équilibrer leurs rôles (une ligne avec quatre centres et un seul guard, par exemple).
"""
import pandas as pd

from Players import roles
from Players.players_progression import _weights_by_position, compute_grades

RATINGS, POTENTIALS = "Players/all_players_ratings.csv", "Players/all_players_potentials.csv"
PHASES = ("coach_hiring", "resign", "free_agency", "draft", "preseason")
NEIGHBOURS = {"CB": ("S",), "S": ("CB",), "DL": ("LB",), "LB": ("DL",), "WR": ("TE", "RB"), "TE": ("WR", "OL", "FB"), "OL": ("TE",), "RB": ("WR", "FB"), "FB": ("RB", "TE")}
# ce que coûte la conversion : (learning, attributs techniques, awareness)
ROLE_COST = (6.0, 3.0, 0.0)            # autre rôle au même poste
POSITION_COST = (14.0, 8.0, 4.0)       # autre poste
OLD_AGE, OLD_FACTOR = 29, 1.3          # après cet âge on apprend moins bien : coût majoré
NEEDS = {"OL": {"OT": 2, "G": 2, "C": 1}, "DL": {"DE": 2, "DT": 2}, "LB": {"ILB": 1, "OLB": 2}, "S": {"FS": 1, "SS": 1}}


def _technical():
    cat = pd.read_csv("Players/attribute_cat.csv", sep=";")
    return cat.loc[cat["Category"] == "technical", "Attribute"].tolist()


def _converted(row, position, role, technical):
    """Ligne de notes après conversion (grade non recalculé)."""
    new = row.copy()
    learning, technique, awareness = ROLE_COST if position == row["position"] else POSITION_COST
    factor = OLD_FACTOR if float(row.get("age", 25) or 25) >= OLD_AGE else 1.0
    for attr, cost in [("learning", learning), ("awareness", awareness)] + [(a, technique) for a in technical]:
        if cost and attr in new.index and pd.notna(new[attr]):
            new[attr] = max(1.0, float(new[attr]) - cost * factor) if float(new[attr]) > 1 else new[attr]
    new["position"] = position
    new["role_forced"] = role or ""
    return new


def _grade(row):
    weights = _weights_by_position(pd.read_csv("Players/Players_weights.csv", sep=";"))
    weights = {p: w for p, w in weights.items() if p == row["position"]}
    frame = pd.DataFrame([row[[c for c in row.index if c == "position" or any(c in w.index for w in weights.values())]]])      # seulement ce qui entre dans la note
    for col in frame.columns:                                                  # pandas 3 a retiré errors="ignore" : on convertit ce qui est numérique, le reste reste du texte
        try:
            frame[col] = pd.to_numeric(frame[col])
        except (ValueError, TypeError):
            pass
    return float(compute_grades(frame, weights).iloc[0])


def _targets(found):
    """[(poste, rôle)] vers lesquels ce joueur (une ligne de notes) peut être converti."""
    position, current = found.iloc[0]["position"], roles.classify(found).iloc[0]
    targets = [(position, r) for r in roles.ROLES.get(position, ()) if r != current]
    for other in NEIGHBOURS.get(position, ()):
        targets += [(other, r) for r in roles.ROLES.get(other, ("",))]
    return targets


def options(player_id, ratings=None):
    """Conversions possibles d'un joueur, avec la note qu'il aurait juste après."""
    ratings = pd.read_csv(RATINGS) if ratings is None else ratings
    found = ratings[ratings["player_id"] == player_id]
    if not len(found):
        return []
    row = found.iloc[0]
    position = row["position"]
    technical = _technical()
    out = []
    for pos, role in _targets(found):
        new = _converted(row, pos, role, technical)
        out.append({"position": pos, "role": role, "label": roles.LABELS.get(role, pos), "same_position": pos == position,
                    "grade_before": round(float(row["grade"]), 1), "grade_after": round(_grade(new), 1)})
    return out


def convert(player_id, position, role, year, ratings=None, potentials=None, write=True):
    """Applique la conversion aux fichiers de notes et de potentiels ; retourne la nouvelle note."""
    ratings = pd.read_csv(RATINGS) if ratings is None else ratings
    potentials = pd.read_csv(POTENTIALS) if potentials is None else potentials
    found = ratings[ratings["player_id"] == player_id]
    if not len(found) or (position, role or "") not in _targets(found):
        raise ValueError("This conversion is not possible for this player.")
    i = ratings.index[ratings["player_id"] == player_id][0]
    for col, default in (("role_forced", ""), ("converted_year", 0)):
        if col not in ratings.columns:
            ratings[col] = default
    ratings["role_forced"] = ratings["role_forced"].astype(object)
    last = pd.to_numeric(ratings.at[i, "converted_year"], errors="coerce")             # NaN (joueur jamais converti, colonne ajoutée plus tard) : « NaN or 0 » resterait NaN et int() plantait, donc aucune conversion IA
    if (0 if pd.isna(last) else int(last)) == int(year):
        raise ValueError("This player has already changed position this offseason.")
    new = _converted(ratings.loc[i], position, role, _technical())
    new["grade"] = _grade(new)
    new["converted_year"] = int(year)
    for col in ratings.columns:
        ratings.at[i, col] = new[col]
    mine = potentials["player_id"] == player_id
    if mine.any():
        potentials.loc[mine, "position"] = position
        weights = _weights_by_position(pd.read_csv("Players/Players_weights.csv", sep=";"))
        potentials.loc[mine, "potential_grade"] = compute_grades(potentials[mine], weights)
    if write:
        ratings.to_csv(RATINGS, index=False)
        potentials.to_csv(POTENTIALS, index=False)
    return float(new["grade"])


def view(save, player_id):
    """Bloc « changement de poste » de la fiche d'un de vos joueurs (None si ce n'est pas à vous de décider ou pas le moment)."""
    from Game import modes
    if save.get("phase") not in PHASES or not modes.controls_coach(save):
        return None
    ratings = pd.read_csv(RATINGS)
    year = ratings.loc[ratings["player_id"] == player_id, "converted_year"] if "converted_year" in ratings.columns else pd.Series(dtype=float)
    done = bool(len(year) and pd.to_numeric(year, errors="coerce").iloc[0] == save["year"])
    return {"done": done, "options": [] if done else options(player_id, ratings)}


def change(save, player_id, position, role):
    """Conversion demandée par l'utilisateur pour un de ses joueurs."""
    from Game import modes
    if save.get("phase") not in PHASES:
        raise ValueError("Position changes are only possible during the offseason.")
    if not modes.controls_coach(save):
        raise ValueError("Positions are decided by the coach.")
    rt = pd.read_csv("Rosters/roster_table.csv")
    if not ((rt["player"] == player_id) & (rt["team"] == save["team_index"])).any():
        raise ValueError("This player is not on your roster.")
    if modes.mode_of(save) == "career":                                             # coordinateur : seulement son côté du ballon
        from Game import oc_career
        if position not in oc_career.controlled_positions(save):
            raise ValueError("Career Mode: you only manage the players on your side of the ball.")
    grade = convert(player_id, position, role, save["year"])
    import Rosters.rosters_functions as rf
    rf.create_full_table()
    return {"grade": round(grade, 1)}


def balance_ai(save):
    """
    Avant la saison : une équipe IA à court d'un rôle (moins de joueurs que de titulaires à ce rôle) convertit un joueur d'un rôle en surplus au même
    poste, le meilleur parmi ceux qui ne seraient pas titulaires à leur rôle. Retourne le nombre de conversions.
    """
    ratings, potentials = pd.read_csv(RATINGS), pd.read_csv(POTENTIALS)
    rt = pd.read_csv("Rosters/roster_table.csv")
    user = save.get("team_index") if save.get("team") else None
    done = 0
    for team, group in rt.groupby("team"):
        if team == user:
            continue
        for position, needs in NEEDS.items():
            mine = ratings[ratings["player_id"].isin(group["player"]) & (ratings["position"] == position)]
            if not len(mine):
                continue
            current = roles.classify(mine)
            count = {r: int((current == r).sum()) for r in needs}
            for role, need in needs.items():
                while count[role] < need:
                    surplus = [r for r in needs if count[r] > needs[r]]
                    spare = [p for r in surplus for p in mine[current == r].sort_values("grade", ascending=False)["player_id"].iloc[needs[r]:]]
                    spare = ratings[ratings["player_id"].isin(spare)].sort_values("grade", ascending=False)
                    if not len(spare):
                        break
                    pid = spare.iloc[0]["player_id"]
                    old = current[mine["player_id"] == pid].iloc[0]
                    try:
                        convert(pid, position, role, save["year"], ratings, potentials, write=False)
                    except ValueError:
                        break
                    count[old] -= 1
                    count[role] += 1
                    current[mine["player_id"] == pid] = role
                    done += 1
    if done:
        ratings.to_csv(RATINGS, index=False)
        potentials.to_csv(POTENTIALS, index=False)
    return done
