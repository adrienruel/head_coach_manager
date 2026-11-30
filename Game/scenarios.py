"""
Scénarios : des départs de partie avec une situation et un objectif particuliers, au-dessus du preset de départ.

  * rebuild    : l'équipe la plus faible de la ligue, propriétaire patient ; objectif : une qualification en playoffs en 3 saisons ;
  * qb_out     : une très bonne équipe dont le QB star se blesse pour la saison après la semaine 3, avec un remplaçant très faible ;
  * three_peat : le dernier champion (ou la meilleure équipe), propriétaire exigeant ; objectif : 3 titres de suite.

Chaque scénario est un preset « template » (scenario_<id>) avec son équipe imposée : on ne choisit pas l'équipe. Le preset est
construit au premier lancement puis réutilisé. Il suit ensuite un objectif au fil des saisons (`save["scenario"]`).
"""
import numpy as np
import pandas as pd

from Game import player_status as PS
from Game import season
from Game.core import load_status, write_status

QB_OUT_AFTER_WEEK = 3
SCENARIOS = {
    "standard": {"label": "Partie libre", "detail": "Aucune contrainte particulière."},
    "rebuild": {"label": "Reconstruction", "detail": "Votre équipe est en ruine (titulaires affaiblis). Le propriétaire est patient : "
                                                      "objectif, une qualification en playoffs en 3 saisons.", "seasons": 3},
    "qb_out": {"label": "Quarterback blessé", "detail": "La saison est lancée : 3 semaines jouées, et votre QB star se blesse pour "
                                                        "le reste de l'année, avec un remplaçant très faible. Objectif : aller quand même en playoffs.", "seasons": 1, "start_week": QB_OUT_AFTER_WEEK},
    "three_peat": {"label": "Three-peat", "detail": "Vous héritez d'un effectif de champion, avec un propriétaire exigeant. "
                                                   "Objectif : 3 titres de suite.", "seasons": 3},
}
RUIN_SHIFT, BOOST_SHIFT, AFFECTED = -9, 6, 22        # décalage des attributs et nombre de joueurs touchés (les mieux notés)
BACKUP_QB_SHIFT = -14
START_PATIENCE = {"rebuild": 90.0, "qb_out": 70.0, "three_peat": 45.0}
EXPECTED = {"three_peat": 13.5}


def listing(presets_module=None):
    """Scénarios proposés (sans « partie libre »), avec l'équipe imposée quand le preset est déjà construit."""
    out = []
    for k, v in SCENARIOS.items():
        if k == "standard":
            continue
        name = preset_name(k)
        meta = presets_module.get_meta(name) if presets_module and presets_module.exists(name) else None
        out.append({"id": k, "label": v["label"], "detail": v["detail"], "team": meta["team"] if meta else None, "built": bool(meta)})
    return out


def shift_players(ratings, player_ids, delta, attributes, compute_grades, weights_by_pos):
    """Décale les attributs applicables (> 10) de ces joueurs ; retourne les notes recalculées."""
    ratings = ratings.copy()
    cols = [a for a in attributes if a in ratings.columns]
    mask = ratings["player_id"].isin(player_ids).values
    sub = ratings.loc[mask, cols].astype(float)
    ratings.loc[mask, cols] = np.where(sub > 10, np.clip(sub + delta, 1, 99), sub)
    ratings["grade"] = compute_grades(ratings, weights_by_pos)
    return ratings


def team_strengths(ratings, roster_table, names):
    """Force de chaque équipe : moyenne des 22 meilleures notes de son effectif."""
    df = roster_table.merge(ratings[["player_id", "grade"]], left_on="player", right_on="player_id")
    return {names[int(t)]: float(g.nlargest(22).mean()) for t, g in df.groupby("team")["grade"] if 0 <= int(t) < len(names)}


def pick_team(scenario, strengths, champion=None):
    """Équipe imposée par le scénario : la plus forte (QB blessé, three-peat : le dernier champion s'il existe) ou la plus faible."""
    ranked = sorted(strengths, key=strengths.get)
    if scenario == "rebuild":
        return ranked[0]
    if scenario == "three_peat" and champion in strengths:
        return champion
    return ranked[-1]


def preset_name(scenario):
    return f"scenario_{scenario}"


def apply(save, scenario, progress=lambda m: None):
    """Applique un scénario à la partie qui vient de démarrer (équipe choisie, phase de re-signatures) : données puis objectif."""
    if scenario in (None, "", "standard"):
        save["scenario"] = {"id": "standard"}
        return save
    if scenario not in SCENARIOS:
        raise ValueError(f"Scénario inconnu : {scenario}")
    save["scenario"] = {"id": scenario, "seasons_left": SCENARIOS[scenario]["seasons"], "titles": 0, "playoffs": 0, "done": None}
    save["patience"] = START_PATIENCE[scenario]
    from Players.players_progression import _weights_by_position, compute_grades
    ratings = pd.read_csv("Players/all_players_ratings.csv")
    rt = pd.read_csv("Rosters/roster_table.csv")
    mine = ratings[ratings["player_id"].isin(rt[rt["team"] == save["team_index"]]["player"])]
    attributes = pd.read_csv("Players/attribute_cat.csv", sep=";")["Attribute"].tolist()
    wbp = _weights_by_position(pd.read_csv("Players/Players_weights.csv", sep=";"))
    if scenario == "qb_out":                   # un remplaçant très faible derrière la star
        qbs = mine[mine["position"] == "QB"].sort_values("grade", ascending=False)
        ratings = shift_players(ratings, set(qbs["player_id"].iloc[1:]), BACKUP_QB_SHIFT, attributes, compute_grades, wbp)
    else:
        top = mine.sort_values("grade", ascending=False).head(AFFECTED)["player_id"]
        ratings = shift_players(ratings, set(top), RUIN_SHIFT if scenario == "rebuild" else BOOST_SHIFT, attributes, compute_grades, wbp)
    ratings.to_csv("Players/all_players_ratings.csv", index=False)
    progress("Scénario : mise à jour des évaluations...")
    import Teams.team_needs_generate as team_needs_generate
    import Teams.team_players_eval as team_players_eval
    team_players_eval.main()
    team_needs_generate.main()
    return save


def owner_expected(save, default):
    return float(EXPECTED.get(save.get("scenario", {}).get("id"), default))


def after_season(save, entry):
    """Met à jour l'objectif du scénario en fin de saison (entry : ligne de carrière de la saison). Retourne l'état."""
    sc = save.get("scenario")
    if not sc or sc.get("id") in (None, "standard") or sc.get("done") is not None:
        return sc
    stage = entry["stage"]
    made = stage != "Non qualifié"
    sc["playoffs"] += int(made)
    sc["titles"] = sc["titles"] + 1 if stage == "Champion" else (sc["titles"] if sc["id"] != "three_peat" else 0)
    sc["seasons_left"] -= 1
    if sc["id"] == "three_peat":
        sc["done"] = "won" if sc["titles"] >= 3 else ("lost" if stage != "Champion" else None)
    elif sc["id"] in ("rebuild", "qb_out"):
        sc["done"] = "won" if sc["playoffs"] >= 1 else ("lost" if sc["seasons_left"] <= 0 else None)
    if sc["done"] is None and sc["seasons_left"] <= 0:
        sc["done"] = "lost"
    return sc


def progress_view(save):
    sc = save.get("scenario")
    if not sc or sc.get("id") in (None, "standard"):
        return None
    info = SCENARIOS[sc["id"]]
    return {**sc, "label": info["label"], "detail": info["detail"]}


def _qb_out_hook(save, week):
    sc = save.get("scenario") or {}
    if sc.get("id") != "qb_out" or week != QB_OUT_AFTER_WEEK or sc.get("event"):
        return
    ratings = pd.read_csv("Players/all_players_ratings.csv")
    rt = pd.read_csv("Rosters/roster_table.csv")
    mine = ratings[ratings["player_id"].isin(rt[rt["team"] == save["team_index"]]["player"]) & (ratings["position"] == "QB")]
    if mine.empty:
        return
    qb = mine.sort_values("grade", ascending=False).iloc[0]
    status = PS.ensure(load_status(), ratings, [qb["player_id"]])
    mask = status["player_id"] == qb["player_id"]
    status.loc[mask, "injured_weeks"] = PS.SEASON_ENDING_WEEKS
    status.loc[mask, "injury_total"] = PS.SEASON_ENDING_WEEKS
    write_status(status)
    sc["event"] = f"{qb['name']} (QB) est blessé pour le reste de la saison."


qb_out_hook = _qb_out_hook
season.WEEK_HOOKS[:] = [h for h in season.WEEK_HOOKS if getattr(h, "__name__", "") != "_qb_out_hook"] + [_qb_out_hook]
