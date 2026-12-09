"""
Rookies de la classe qui vient d'être draftée (draftés ou non) : le palier de scouting (Game/prospect_view.py) ne disparaît pas avec la draft.

À la clôture de la draft, on mémorise ce que VOS scouts savaient de chaque prospect (score de connaissance et lettres). Ensuite le score monte
chaque semaine : camp d'entraînement de l'avant-saison, puis chaque semaine de saison. Tant que le palier est bas, les listes (effectif, agents libres, échanges)
montrent une lettre au lieu de la note, la fiche cache les attributs, puis les attributs cachés (drive, learning, durabilité) ; à la fin tout est connu.
"""
import numpy as np

from Game import prospect_view as pv
from Game.core import write_save

WEEKLY_GAIN = 1.0               # score de connaissance gagné par semaine (le camp compte pour 1 semaine) : un prospect jamais scouté (0,5) est au palier 5 vers la semaine 5
REVEAL_END_WEEK = 6             # au-delà, tout rookie est entièrement connu


def snapshot(save):
    """À la clôture de la draft : ce que vous saviez de chaque prospect de la classe (appelé avant que le tableau de la classe suivante ne le remplace)."""
    board = pv._board(save)
    if board is None or board.empty or not save.get("team"):
        save["rookie_reveal"] = None
        return
    year = save["year"]
    keep = {pid: e for pid, e in (((save.get("rookie_reveal") or {}).get("players")) or {}).items()          # les années précédentes : seuls les agents libres restent masqués
            if year - int(e.get("year", year)) < FREE_AGENT_YEARS and pid in _free_agents()}
    new = {str(pid): {"k": round(k["score"], 2), "letter": k["letter"], "pot_letter": k["pot_letter"], "year": year} for pid, k in pv._assess(save, board).items()}
    save["rookie_reveal"] = {"year": year, "players": {**keep, **new}}


FREE_AGENT_YEARS = 3            # un rookie qui reste agent libre garde son palier figé pendant 3 ans (personne ne l'a vu jouer) ; dès qu'une équipe le signe, il se révèle


def _rostered():
    import pandas as pd
    return set(pd.read_csv("Rosters/roster_table.csv")["player"].astype(str))


def _free_agents():
    """Joueurs sous contrat nulle part (lu à la demande)."""
    import pandas as pd
    ratings = pd.read_csv("Players/all_players_ratings.csv", usecols=["player_id"])["player_id"].astype(str)
    return set(ratings) - _rostered()


def exposure(save):
    """Semaines de connaissance acquises depuis la draft."""
    from Game import preseason
    phase = save.get("phase")
    base = preseason.TOTAL_EXPOSURE                                            # pré-saison complète : camp + 3 matchs (le temps de jeu s'ajoute dans les entrées)
    if phase == "preseason":
        return preseason.base_exposure(save)
    if phase == "season":
        return base + float(save.get("week", 0)) * WEEKLY_GAIN
    return 99.0 if phase in ("season_done",) else 0.0


def _entry(save, player_id):
    st = save.get("rookie_reveal") or {}
    e = (st.get("players") or {}).get(str(player_id))
    if e is None:
        return None
    if int(e.get("year", st.get("year", 0))) != save.get("year") and not _is_free_agent(player_id):
        return None                                            # classe d'une année précédente : seul un agent libre reste masqué
    return e


_FA_CACHE = {"key": None, "set": set()}


def _is_free_agent(player_id):
    import os
    key = os.path.getmtime("Rosters/roster_table.csv")
    if _FA_CACHE["key"] != key:
        _FA_CACHE.update(key=key, set=_rostered())
    return str(player_id) not in _FA_CACHE["set"]


def tier(save, player_id):
    """Palier (1-5) de connaissance d'un rookie. Agent libre (jusqu'à 3 ans) : palier figé, rien n'est révélé tant qu'aucune équipe ne l'a signé ;
    sous contrat : il se révèle semaine après semaine (camp, saison) puis devient un joueur comme les autres ; 5 pour tout autre joueur."""
    e = _entry(save, player_id)
    if e is None:
        return 5
    if _is_free_agent(player_id):
        return pv.tier_of(e["k"])
    st = save.get("rookie_reveal") or {}
    if int(e.get("year", st.get("year", 0))) != save.get("year") or save.get("phase") not in ("preseason", "season"):
        return 5
    if int(save.get("week", 0)) >= REVEAL_END_WEEK and save.get("phase") == "season":
        return 5
    return pv.tier_of(e["k"] + exposure(save) * WEEKLY_GAIN)


def _noisy(save, player_id, value, t, label):
    if value is None or t >= 5:
        return value
    sd = pv.NUMBER_ERROR_SD.get(t, 0.0)
    return round(float(value) + pv._z(save["team"], save["year"], player_id, label) * sd, 1)


def mask_rows(save, rows, keys=("grade", "potential", "final")):
    """Liste de lignes (dicts avec player_id) : sous le palier 3, la note est remplacée par une lettre ; au palier 3-4, elle est floutée."""
    if not (save.get("rookie_reveal") and rows):
        return rows
    for r in rows:
        t = tier(save, r["player_id"])
        if t >= 5:
            continue
        e = _entry(save, r["player_id"])
        r["tier"] = t
        if t < 3:
            r["letter"] = e["letter"]
            r["pot_letter"] = e["pot_letter"] if t >= 2 else None
            for k in keys:
                if k in r:
                    r[k] = None
        else:
            for k in keys:
                if r.get(k) is not None:
                    r[k] = _noisy(save, r["player_id"], r[k], t, "rk_" + k)
    return rows


def mask_detail(save, player_id, detail):
    """Fiche d'un rookie pas encore entièrement connu : même logique que pour un prospect (voir Game/prospect_view.mask_detail)."""
    t = tier(save, player_id)
    if t >= 5:
        return detail
    e = _entry(save, player_id)
    detail["scouting"] = {"tier": t, "tier_name": pv.TIER_NAMES[t], "tiers": pv.TIER_NAMES, "known": t >= 3, "letter": e["letter"],
                          "pot_letter": e["pot_letter"] if t >= 2 else None, "rookie": True}
    if t < 3:
        detail["attributes"], detail["key"], detail["eval"] = [], [], None
    else:
        hidden = pv.HIDDEN_ATTRIBUTES
        detail["attributes"] = [a for a in detail["attributes"] if a["attribute"] not in hidden]
        detail["key"] = [a for a in detail["key"] if a["attribute"] not in hidden]
        if detail.get("eval"):
            detail["eval"] = {k: _noisy(save, player_id, v, t, "rk_" + k) for k, v in detail["eval"].items()}
    detail["info"]["drive_estimate"] = None
    return detail
