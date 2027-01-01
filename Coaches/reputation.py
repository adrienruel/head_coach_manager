"""
Le poids d'un head coach dans son club : sa réputation (0-100) dit si l'équipe cherche les joueurs de SON football ou ceux du GM.

  réputation  ce que la ligue sait de lui : sa note de head coach, son expérience, puis son bilan (victoires, titres : Coaches/hc_history.csv) ;
  autorité    part de l'évaluation des joueurs qui suit le profil de ses coordinateurs (AUTHORITY_MIN pour un inconnu, AUTHORITY_MAX pour un grand nom) ;
              le reste suit la vision du GM (Teams/gm_model.vision).
En carrière, la réputation de votre personnage est celle de l'écran Career.
"""
import os

import pandas as pd

HISTORY = "Coaches/hc_history.csv"
RATING_CENTER, RATING_SLOPE = 78.0, 3.0              # note moyenne d'un head coach en poste ; points de réputation par point de note
BASE = 42.0
AGE_CENTER, AGE_SLOPE, AGE_MAX = 54.0, 0.6, 8.0      # un vétéran est plus écouté qu'un débutant
NET_WIN, NET_MAX, TITLE, TITLE_MAX = 0.6, 30.0, 12.0, 36.0
AUTHORITY_MIN, AUTHORITY_MAX = 0.15, 0.90
LOW, HIGH = 20.0, 80.0                               # réputation où l'autorité atteint ses bornes
LABELS = ((70, "Big name"), (50, "Respected"), (30, "Still proving himself"), (0, "Unknown"))


def _clip(x, lo, hi):
    return max(lo, min(hi, x))


def records(path=HISTORY):
    """{coach: (victoires, défaites, titres)} de toutes ses saisons de head coach."""
    if not os.path.exists(path):
        return {}
    h = pd.read_csv(path)
    h["title"] = h["title"].astype(str) == "True"
    g = h.groupby(h["coach_id"].astype(str))[["wins", "losses", "title"]].sum()
    return {i: (int(r.wins), int(r.losses), int(r.title)) for i, r in zip(g.index, g.itertuples())}


def reputation(coach, record=None):
    """0-100. coach : ligne de Coaches/coaches.csv ; record : (victoires, défaites, titres)."""
    from Coaches import coach_model as M
    wins, losses, titles = record or (0, 0, 0)
    value = (BASE + RATING_SLOPE * (M.role_rating(coach, "HC") - RATING_CENTER) + _clip(AGE_SLOPE * (float(coach.get("age", AGE_CENTER)) - AGE_CENTER), -AGE_MAX, AGE_MAX)
             + _clip(NET_WIN * (wins - losses), -NET_MAX, NET_MAX) + min(TITLE_MAX, TITLE * titles))
    return _clip(value, 0.0, 100.0)


def authority(rep):
    return AUTHORITY_MIN + (AUTHORITY_MAX - AUTHORITY_MIN) * _clip((float(rep) - LOW) / (HIGH - LOW), 0.0, 1.0)


def label(rep):
    return next(text for floor, text in LABELS if rep >= floor)


def _career():
    """(coach_id, réputation) de votre personnage en mode Carrière, sinon (None, None)."""
    try:
        from Game import core, modes, oc_career
        save = core.load_save()
        if modes.mode_of(save) == "career":
            return oc_career.USER_COACH_ID, float(oc_career.state_of(save)["reputation"])
    except (ImportError, OSError, ValueError, KeyError, TypeError):
        pass
    return None, None


def by_team(coaches, team_coaches, history=None):
    """{équipe: réputation de son head coach} ; une équipe sans head coach est absente."""
    history = records() if history is None else history
    by_id = coaches.drop_duplicates("coach_id").set_index("coach_id")
    me, mine = _career()
    out = {}
    for r in team_coaches[team_coaches["Position"] == "HC"].itertuples():
        if r.Coach == me:
            out[r.Team] = mine
        elif r.Coach in by_id.index:
            out[r.Team] = reputation(by_id.loc[r.Coach], history.get(str(r.Coach)))
    return out
