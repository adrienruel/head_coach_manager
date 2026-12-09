"""
Pré-saison (entre la draft et la saison) : un camp d'entraînement et trois matchs de présaison pour découvrir vos rookies.

Le palier de scouting d'un rookie (Game/rookie_reveal.py) monte à chaque étape (EXPOSURE_PER_STEP de connaissance par étape). Vous pouvez en plus observer
de près des joueurs précis (rookies de votre effectif ou agents libres, ex. les non-draftés) : chaque observation coûte des points du budget de scouting de
l'étape (même budget que le scouting des prospects, Game/prospect_scouting.py) et ajoute OBSERVE_GAIN de connaissance, définitivement. Un agent libre n'avance
que par vos observations : s'il n'est pas observé, il garde son palier. Lancer la saison termine les étapes restantes automatiquement.
"""
import pandas as pd

from Game import modes, prospect_scouting, prospect_view as pv, rookie_reveal as RR
from Game.core import write_save

STEPS = [("camp", "Training camp"), ("g1", "Match de présaison 1"), ("g2", "Match de présaison 2"), ("g3", "Match de présaison 3")]
EXPOSURE_PER_STEP = 0.8          # connaissance gagnée par étape par tous les rookies sous contrat (4 étapes : 3,2 ; la saison prend le relais, voir rookie_reveal.exposure)
OBSERVE_GAIN = 1.0               # connaissance ajoutée par une observation
OBSERVE_COST = prospect_scouting.PLAYER_COST
MAX_OBSERVATIONS = 3             # par joueur et par pré-saison


def _state(save):
    st = save.get("preseason")
    if not st or st.get("year") != save.get("year"):
        st = {"year": save.get("year"), "step": 0, "spent": 0, "observed": {}, "log": []}
        save["preseason"] = st
    return st


def step(save):
    """Nombre d'étapes terminées (0 à 4) ; 4 hors pré-saison (la connaissance acquise reste)."""
    if save.get("phase") != "preseason":
        return len(STEPS)
    return int(_state(save)["step"])


def _tier(save, pid):
    return RR.tier(save, pid)


def candidates(save):
    """Rookies que vous pouvez observer : ceux de votre effectif et les agents libres encore masqués (palier < 5)."""
    entries = (save.get("rookie_reveal") or {}).get("players") or {}
    if not entries or not save.get("team"):
        return []
    rt = pd.read_csv("Rosters/roster_table.csv")
    mine = set(rt[rt["team"] == save["team_index"]]["player"].astype(str))
    rostered = set(rt["player"].astype(str))
    ratings = pd.read_csv("Players/all_players_ratings.csv").drop_duplicates("player_id").set_index("player_id")
    out = []
    for pid in entries:
        if pid not in ratings.index or (pid in rostered and pid not in mine):
            continue
        t = _tier(save, pid)
        if t >= 5:
            continue
        r, e = ratings.loc[pid], entries[pid]
        out.append({"player_id": pid, "name": r["name"], "position": r["position"], "age": int(r["age"]), "mine": pid in mine, "tier": t,
                    "tier_name": pv.TIER_NAMES[t], "letter": e["letter"], "pot_letter": e["pot_letter"] if t >= 2 else None,
                    "observed": int(_state(save)["observed"].get(pid, 0))})
    out.sort(key=lambda x: (not x["mine"], x["tier"], x["name"]))
    return out


def budget(save):
    return prospect_scouting.budget(save)


def view(save):
    if save.get("phase") != "preseason":
        return {"available": False, "reason": "La pré-saison a lieu entre la draft et la saison."}
    st = _state(save)
    done = int(st["step"])
    return {"available": True, "steps": [{"id": k, "label": n, "state": "done" if i < done else "current" if i == done else "todo"} for i, (k, n) in enumerate(STEPS)],
            "step": done, "finished": done >= len(STEPS), "budget": budget(save), "spent": int(st["spent"]), "cost": OBSERVE_COST, "max_observations": MAX_OBSERVATIONS,
            "can_scout": modes.controls_gm(save), "players": candidates(save), "log": st["log"][-30:]}


def observe(save, player_id):
    """Observe un rookie de près (coûte OBSERVE_COST points du budget de l'étape)."""
    if save.get("phase") != "preseason":
        raise ValueError("Les observations se font pendant la pré-saison.")
    if not modes.controls_gm(save):
        raise ValueError("Vos scouts sont gérés par le GM IA de votre équipe.")
    st = _state(save)
    if int(st["step"]) >= len(STEPS):
        raise ValueError("La pré-saison est terminée.")
    entry = ((save.get("rookie_reveal") or {}).get("players") or {}).get(str(player_id))
    if entry is None or str(player_id) not in {c["player_id"] for c in candidates(save)}:
        raise ValueError("Ce joueur n'est pas observable (déjà entièrement connu, ou sous contrat ailleurs).")
    if st["observed"].get(str(player_id), 0) >= MAX_OBSERVATIONS:
        raise ValueError("Vous avez déjà observé ce joueur au maximum.")
    if st["spent"] + OBSERVE_COST > budget(save):
        raise ValueError("Plus de budget de scouting pour cette étape.")
    before = _tier(save, player_id)
    entry["k"] = round(float(entry["k"]) + OBSERVE_GAIN, 2)
    st["spent"] += OBSERVE_COST
    st["observed"][str(player_id)] = st["observed"].get(str(player_id), 0) + 1
    after = _tier(save, player_id)
    write_save(save)
    return {"ok": True, "tier_before": before, "tier_after": after, "spent": st["spent"], "budget": budget(save)}


def advance(save, silent=False):
    """Étape suivante (camp, puis les 3 matchs) : les rookies se révèlent un peu ; le budget d'observation est remis à zéro. Retourne les changements de palier."""
    if save.get("phase") != "preseason":
        raise ValueError("Pas de pré-saison en cours.")
    st = _state(save)
    if int(st["step"]) >= len(STEPS):
        raise ValueError("La pré-saison est terminée : lancez la saison.")
    before = {c["player_id"]: c["tier"] for c in candidates(save)}
    st["step"] = int(st["step"]) + 1
    st["spent"] = 0
    after = {c["player_id"]: c for c in candidates(save)}
    ratings = pd.read_csv("Players/all_players_ratings.csv").drop_duplicates("player_id").set_index("player_id")
    changes = []
    for pid, t0 in before.items():
        t1 = after[pid]["tier"] if pid in after else 5
        if t1 > t0:
            changes.append({"player_id": pid, "name": ratings.loc[pid, "name"], "position": ratings.loc[pid, "position"], "from": t0, "to": t1,
                            "mine": (after[pid]["mine"] if pid in after else True)})
    label = STEPS[st["step"] - 1][1]
    if not silent:
        st["log"].append({"step": label, "changes": changes})
    write_save(save)
    return {"step": label, "changes": changes}


def finish(save):
    """Termine les étapes restantes (lancement de la saison) sans interaction."""
    if save.get("phase") != "preseason":
        return
    while int(_state(save)["step"]) < len(STEPS):
        advance(save, silent=True)
