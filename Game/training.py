"""
Entraînements pendant la saison : l'arbitrage entre le playbook et l'entraînement personnel.

Chaque semaine, une équipe partage son temps d'entraînement :
    playbook        les jeux du coaches meeting progressent (Game/playbook_learning.week_update : taux x part playbook / 50 %) ;
    personnel       les joueurs progressent sur leurs attributs techniques et mentaux (un peu sur les attributs de force), vers leur potentiel.
La part playbook se règle au coaches meeting (save["training_focus"], 25 / 50 / 75 % ; 50 % par défaut, comme les équipes IA).

Progression personnelle (par semaine, par attribut, +1 point avec une probabilité) :
    BASE x (part personnelle / 50 %) x âge (jeunes > vétérans) x drive (trait caché) x teaching du coach de poste x poids de l'attribut
    x marge jusqu'au potentiel (rien au-delà du potentiel).
Sur une saison à 50 %, un jeune joueur loin de son potentiel gagne environ +1 point par attribut entraînable ; un vétéran de 31 ans, +0,3.
La progression d'intersaison (Players/players_progression.py) reste inchangée et plafonnée par le potentiel : ce qui est acquis en saison
réduit la marge restante.
"""
import numpy as np
import pandas as pd

from Game.core import write_save

SHARES = {"playbook": 75, "balanced": 50, "personal": 25}
DEFAULT_SHARE = 50
BASE = 0.060
# attributs entraînables et leur poids (ce qui ne s'entraîne pas en semaine : vitesse, taille, bras, durabilité, learning)
TRAINABLE = {"awareness": 1.0, "vision": 1.0, "zone_coverage": 1.0, "accuracy": 1.0, "elusiveness": 1.0, "carrying": 1.0, "catching": 1.0,
             "route running": 1.0, "pass_block_footwork": 1.0, "run_block_footwork": 1.0, "tackle": 1.0, "pass_rush_technique": 1.0,
             "block_shedding": 1.0, "man_coverage": 1.0, "kick_accuracy": 1.0,
             "strength": 0.5, "stamina": 0.5, "trucking": 0.5, "pass_block_strenght": 0.5, "run_block_strength": 0.5, "pass_rush_strength": 0.5,
             "kick_power": 0.3}
POSITION_COACH = {"QB": "QB", "RB": "RB", "WR": "WR", "TE": "TE", "OL": "OL", "DL": "DL", "LB": "LB", "CB": "DB", "S": "DB", "K": "ST", "P": "ST"}


def share(save, team=None):
    """Part du temps d'entraînement consacrée au playbook (en %) pour une équipe."""
    if team is None or team == save.get("team"):
        return int(save.get("training_focus", DEFAULT_SHARE))
    return DEFAULT_SHARE


def set_share(save, value):
    value = SHARES.get(value, value)
    try:
        value = int(value)
    except (TypeError, ValueError):
        raise ValueError("Part d'entraînement inconnue.")
    if not 0 <= value <= 100:
        raise ValueError("La part du playbook va de 0 à 100 %.")
    save["training_focus"] = value
    write_save(save)
    return {"training_focus": value}


def age_factor(age):
    return np.where(age < 26, 1.0, np.where(age < 30, 0.6, np.where(age < 33, 0.3, 0.12)))


def develop(ratings, potentials, team_of, personal_share, teaching, rng):
    """
    Une semaine d'entraînement personnel (fonction pure). ratings / potentials : DataFrames indexés par player_id ;
    team_of : player_id -> équipe (joueurs sous contrat) ; personal_share : équipe -> part personnelle (0-1) ;
    teaching : (équipe, groupe de coachs) -> facteur. Retourne (ratings mis à jour, {player_id: points gagnés}).
    """
    r = ratings.copy()
    ids = [p for p in r.index if p in team_of and p in potentials.index]
    if not ids:
        return r, {}
    sub = r.loc[ids]
    pot = potentials.loc[ids]
    teams = pd.Series([team_of[p] for p in ids], index=ids)
    pers = teams.map(lambda t: personal_share.get(t, 0.5)).to_numpy() / 0.5
    teach = np.array([teaching.get((team_of[p], POSITION_COACH.get(sub.at[p, "position"], "")), 1.0) for p in ids])
    drive = sub["drive"].fillna(60).to_numpy() if "drive" in sub.columns else np.full(len(ids), 60.0)
    common = BASE * pers * age_factor(sub["age"].to_numpy()) * (1.0 + 0.015 * (drive - 60.0)) * teach
    gains = pd.Series(0, index=ids)
    for attr, w in TRAINABLE.items():
        if attr not in sub.columns or attr not in pot.columns:
            continue
        cur = sub[attr].to_numpy(dtype=float)
        head = pot[attr].to_numpy(dtype=float) - cur
        ok = (cur > 10) & (head > 0)
        p = common * w * np.clip(head / 4.0, 0.0, 1.0)
        hit = ok & (rng.random(len(ids)) < p)
        if hit.any():
            r.loc[np.array(ids)[hit], attr] = cur[hit] + 1
            gains[np.array(ids)[hit]] += 1
    return r, {p: int(g) for p, g in gains.items() if g}


def _teaching_table():
    """(équipe, groupe) -> facteur 0,8-1,2 selon le teaching du coach de poste (1 sans coach)."""
    from FootballEngine import roster
    out = {}
    roster.load_team(next(iter(_teams())))
    for team, sheet in roster._LEAGUE["teams"].items():
        for group, coach in sheet.position_coaches.items():
            out[(team, group)] = max(0.8, min(1.2, 0.8 + 0.4 * (coach.teaching - 40.0) / 60.0))
    return out


def _teams():
    return pd.read_csv("Rosters/full_roster.csv", usecols=["Team"])["Team"].unique()


def week_development(save, week=None, rng=None):
    """Après chaque semaine : entraînement personnel de tous les joueurs sous contrat ; écrit les notes et le grade."""
    from Players.players_progression import _weights_by_position, compute_grades
    rng = rng if rng is not None else np.random.default_rng()
    ratings = pd.read_csv("Players/all_players_ratings.csv")
    potentials = pd.read_csv("Players/all_players_potentials.csv").drop_duplicates("player_id").set_index("player_id")
    full = pd.read_csv("Rosters/full_roster.csv", usecols=["player_id", "Team"])
    team_of = dict(zip(full["player_id"].astype(str), full["Team"]))
    ratings["player_id"] = ratings["player_id"].astype(str)
    potentials.index = potentials.index.astype(str)
    rat = ratings.set_index("player_id")
    personal = {t: 1.0 - share(save, t) / 100.0 for t in set(team_of.values())}
    new, gains = develop(rat, potentials, team_of, personal, _teaching_table(), rng)
    if not gains:
        return {}
    changed = list(gains)
    weights = _weights_by_position(pd.read_csv("Players/Players_weights.csv", sep=";"))
    new.loc[changed, "grade"] = compute_grades(new.loc[changed], weights)
    new.reset_index()[ratings.columns].to_csv("Players/all_players_ratings.csv", index=False)
    mine = [p for p in changed if team_of.get(p) == save.get("team")]
    names = new["name"]
    report = sorted(({"player_id": p, "name": str(names.get(p, "")), "points": gains[p]} for p in mine), key=lambda x: -x["points"])
    prev = save.get("training_report") or {}
    save["training_report"] = {"week": week, "players": len(mine), "points": sum(gains[p] for p in mine), "top": report[:5],
                               "season": (int(prev.get("season", 0)) if prev.get("year") == save.get("year") else 0) + sum(gains[p] for p in mine),
                               "year": save.get("year")}
    return gains
