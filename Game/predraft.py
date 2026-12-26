"""
Calendrier pré-draft : Senior Bowl, Shrine Bowl, Combine (tests physiques + médical), Interviews, Pro Days, Workouts individuels.
Disponible de la re-signature jusqu'au premier choix de la draft. Chaque étape est jouée une fois (« Étape suivante ») ; vous répartissez d'abord
le budget de vos scouts (Game/prospect_scouting.budget). Chaque événement débloque l'information qui lui correspond (Game/predraft_info.py) et
ajoute des séances de scouting (palier de connaissance, Game/prospect_view.py) ; les équipes IA font aussi leur tournée.

  Senior Bowl   rangs ~13 à 140 ; 1 point par joueur : lecture technique
  Shrine Bowl   rangs ~45 à 220 ; 1 point par joueur : lecture technique
  Combine       rangs 1 à 330, automatique : tests physiques chiffrés (publics) + bilan médical
  Interviews    invités du Combine ; points = 12 + niveau des scouts : drive, apprentissage, régularité, sang-froid, caractère (3 niveaux)
  Pro Days      4 points par université : mesures des absents du Combine + lecture technique
  Workouts      jusqu'à 8 joueurs (+ niveau des scouts), +2 séances : lecture technique précise
"""
import pandas as pd

from Draft import college_season, user_scouting
from Game import predraft_info as info, prospect_scouting
from Game.core import write_save

EVENTS = [
    {"id": "senior_bowl", "name": "Senior Bowl", "kind": "player", "cost": 1, "reps": 1, "ranks": (13, 140), "source": "bowl",
     "text": "Training and game: your scouts judge the technique of observed players (ratings by key position quality, on sight)."},
    {"id": "shrine_bowl", "name": "Shrine Bowl", "kind": "player", "cost": 1, "reps": 1, "ranks": (45, 220), "source": "bowl",
     "text": "Second showcase, more geared towards the mid-tier: same technical reading of observed players."},
    {"id": "combine", "name": "Combine", "kind": "auto", "cost": 0, "reps": 0, "ranks": (1, 330),
     "text": "Physical testing for all invitees (40 yards, bench press, vertical jump, 3 cones), public results, and medical evaluation (durability, vague). Nothing to choose."},
    {"id": "interviews", "name": "Interviews", "kind": "player", "cost": 1, "reps": 1, "ranks": (1, 330), "source": "interview",
     "text": "Interviews with Combine invitees: drive, learnability, consistency, composure, and character, on three levels: a good idea, not the exact value."},
    {"id": "pro_days", "name": "Pro Days", "kind": "college", "cost": 4, "reps": 1, "ranks": None, "source": "pro_day",
     "text": "Your scouts move around a college: measuring prospects absent from the Combine and reading the technique of all his prospects."},
    {"id": "workouts", "name": "Individual Workouts", "kind": "visit", "cost": 1, "reps": 2, "ranks": None, "source": "workout",
     "text": "Private session on the position: precise technical reading (few spots)."},
]
STAGE_BY_ID = {e["id"]: i for i, e in enumerate(EVENTS)}
VISIT_BASE = 8
INTERVIEW_BASE = 12


def available(save):
    return bool(save.get("team")) and save.get("phase") in ("resign", "free_agency", "draft") and not (save.get("draft") or {}).get("picks") and not (save.get("draft") or {}).get("initial")


def _state(save):
    return save.setdefault("predraft", {"year": save.get("year"), "stage": 0, "picks": {}, "log": []})


def _fresh(save):
    st = save.get("predraft")
    if st is None or st.get("year") != save.get("year"):
        save["predraft"] = {"year": save.get("year"), "stage": 0, "picks": {}, "log": []}
    return save["predraft"]


def _pool(save):
    """Prospects avec leur rang médiatique (classement public, identique pour tous)."""
    from Draft import espn
    prospects = pd.read_csv(college_season.PROSPECTS_PATH).drop_duplicates("player_id")
    scores = espn.espn_scores(prospects, None)
    ranks = espn.espn_ranks(scores)
    df = prospects.set_index("player_id")[["name", "position", "college"]].copy()
    df["rank"] = ranks.reindex(df.index)
    return df.reset_index()


def _eligible(event, pool):
    if event["ranks"] is None:
        return pool
    lo, hi = event["ranks"]
    return pool[(pool["rank"] >= lo) & (pool["rank"] <= hi)]


def budget(save, event):
    if event["kind"] == "auto":
        return 0
    if event["id"] == "interviews":
        return INTERVIEW_BASE + int(round(prospect_scouting.scout_level(save["team"])))
    if event["kind"] == "visit":
        return VISIT_BASE + int(round(prospect_scouting.scout_level(save["team"])))
    return prospect_scouting.budget(save)


def _cost(event, picks):
    return event["cost"] * len(picks)


def view(save):
    if not available(save):
        return {"available": False, "reason": "The pre-draft calendar opens at re-signings and closes at the first pick of the draft."}
    prospect_scouting.prepare(save)
    st = _fresh(save)
    pool = _pool(save)
    stage = st["stage"]
    events = []
    for i, e in enumerate(EVENTS):
        item = {"id": e["id"], "name": e["name"], "text": e["text"], "kind": e["kind"], "cost": e["cost"], "reps": e["reps"],
                "status": "done" if i < stage else ("current" if i == stage else "later")}
        if i == stage:
            elig = _eligible(e, pool)
            item["budget"] = budget(save, e)
            item["picks"] = st["picks"].get(e["id"], [])
            item["used"] = _cost(e, item["picks"])
            if e["kind"] in ("player", "visit"):
                item["options"] = [{"id": r["player_id"], "name": r["name"], "position": r["position"], "college": r["college"], "rank": int(r["rank"])}
                                   for r in elig.sort_values("rank").to_dict("records")]
            elif e["kind"] == "auto":
                item["options"] = []
                item["invited"] = int(len(elig))
            else:
                counts = pool.groupby("college").size().sort_values(ascending=False)
                item["options"] = [{"id": c, "name": c, "count": int(n)} for c, n in counts.items()]
        if i < stage:
            item["result"] = next((l for l in st["log"] if l["event"] == e["id"]), None)
        events.append(item)
    return {"available": True, "year": st["year"], "stage": stage, "finished": stage >= len(EVENTS), "events": events, "log": st["log"]}


def pick(save, event_id, targets):
    if not available(save):
        raise ValueError("Pre-draft calendar closed.")
    st = _fresh(save)
    if event_id not in STAGE_BY_ID or STAGE_BY_ID[event_id] != st["stage"]:
        raise ValueError("This is not the current step.")
    event = EVENTS[st["stage"]]
    targets = [str(t) for t in dict.fromkeys(targets or [])]
    pool = _pool(save)
    elig = _eligible(event, pool)
    if event["kind"] in ("player", "visit"):
        valid = set(elig["player_id"].astype(str))
    elif event["kind"] == "position":
        valid = set(elig["position"])
    else:
        valid = set(pool["college"])
    if any(t not in valid for t in targets):
        raise ValueError("Target not invited to this event.")
    if _cost(event, targets) > budget(save, event):
        raise ValueError(f"Your targets cost {_cost(event, targets)} scouting points and you have {budget(save, event)}: remove some on the Prospects screen.")
    st["picks"][event["id"]] = targets
    write_save(save)
    return view(save)


def auto_picks(save):
    """Scouting confié à vos recruteurs : ils choisissent les cibles de l'étape, dans le budget, d'après votre tableau (sinon le classement des médias)."""
    st = _fresh(save)
    if st["stage"] >= len(EVENTS):
        return []
    event = EVENTS[st["stage"]]
    if event["kind"] == "auto" or st["picks"].get(event["id"]):
        return st["picks"].get(event["id"], [])
    n, pool = int(budget(save, event) // max(1, event["cost"])), _pool(save)
    elig = _eligible(event, pool).assign(score=lambda d: -d["rank"].astype(float))
    import os
    if os.path.exists("Draft/draftboards.csv"):
        b = pd.read_csv("Draft/draftboards.csv", index_col=0)
        b = b[b["Team"] == save["team"]].drop_duplicates("player_id").set_index("player_id")["Final Grade"]
        elig["score"] = elig["player_id"].map(b).fillna(b.min() - 1 if len(b) else 0.0)
    best = elig.sort_values("score", ascending=False)
    if event["kind"] in ("player", "visit"):
        out = best["player_id"].astype(str).head(n).tolist()
    elif event["kind"] == "position":
        out = best["position"].drop_duplicates().head(n).tolist()
    else:
        out = best.head(80)["college"].value_counts().index[:n].tolist()
    st["picks"][event["id"]] = out
    return out


def _targets_to_players(event, targets, pool):
    if event["kind"] in ("player", "visit"):
        return list(targets)
    if event["kind"] == "auto":
        return pool[pool["rank"] <= event["ranks"][1]]["player_id"].astype(str).tolist()
    return pool[pool["college"].isin(targets)]["player_id"].astype(str).tolist()


def _record(st, pid, key, value):
    st.setdefault("info", {}).setdefault(pid, {})[key] = value


def _apply(save, st, event, players, pool):
    """Informations de l'étape (voir Game/predraft_info.py) ; renvoie {player_id: séances de scouting gagnées}."""
    team, year = save["team"], int(save["year"])
    raw = pd.read_csv(college_season.PROSPECTS_PATH).drop_duplicates("player_id").set_index("player_id")
    row = lambda pid: {**raw.loc[pid].to_dict(), "player_id": pid}  # noqa: E731
    reps = {pid: event["reps"] for pid in players if pid in raw.index and event["reps"]}
    tested = set(st.setdefault("tested", []))
    if event["id"] == "combine":
        for pid in players:
            if pid in raw.index:
                _record(st, pid, "medical", info.medical(row(pid), team, year))
                tested.add(pid)
    elif event["id"] == "pro_days":
        for pid in players:
            if pid not in raw.index:
                continue
            reps[pid] = 1 if pid in tested else 2
            tested.add(pid)
            _record(st, pid, "pro_day", info.technical(row(pid), "pro_day", team, year))
    elif event["id"] == "interviews":
        for pid in players:
            if pid in raw.index:
                _record(st, pid, "interview", info.interview(row(pid), team, year))
    else:                                                          # bowls et workouts : lecture technique
        for pid in players:
            if pid in raw.index:
                _record(st, pid, event["source"], info.technical(row(pid), event["source"], team, year))
    st["tested"] = sorted(tested)
    return reps


def next_stage(save):
    """Joue l'étape en cours avec les cibles choisies, les équipes IA font leur tournée, puis on passe à l'étape suivante."""
    if not available(save):
        raise ValueError("Pre-draft calendar closed.")
    st = _fresh(save)
    if st["stage"] >= len(EVENTS):
        raise ValueError("The schedule is complete.")
    event = EVENTS[st["stage"]]
    picks = st["picks"].get(event["id"], [])
    pool = _pool(save)
    players = _targets_to_players(event, picks, pool)
    reps = _apply(save, st, event, players, pool)
    if reps:
        user_scouting.add_reps(save["team"], reps)
    prospect_scouting.ai_scouting(save)
    st["log"].append({"event": event["id"], "name": event["name"], "targets": len(picks), "players": len(players)})
    st["stage"] += 1
    write_save(save)
    import Draft.draftboard as draftboard
    draftboard.refresh_team(save["team"])
    from Game import prospect_view
    prospect_view.record_reveals(save)
    from Game import news
    news.on_predraft_stage(save, event["id"])              # actualités : résumé de l'étape (Senior Bowl, Shrine Bowl, Combine, Pro Days)
    return view(save)
