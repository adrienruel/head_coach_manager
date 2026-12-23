"""Écran « Front designer » : le joueur place sa ligne, ses linebackers et, s'il le veut, ses corners et ses safeties (FootballEngine/custom_front), teste et enregistre ; appelable en match."""
from typing import Dict

from FootballEngine import custom_front as CF, front_lab as LAB, geometry as G, team_settings as TS
from FootballEngine.playbook import DEF_FRONTS, DEF_PERSONNEL, front_allowed

RESULT: Dict = {}


def view(save, personnel: str = "4-3", front: str = "base"):
    personnel = personnel if personnel in DEF_PERSONNEL else "4-3"
    front = front if front_allowed(front, personnel) and front in DEF_FRONTS else "base"
    return {"personnel": list(DEF_PERSONNEL), "fronts": [{"id": k, "label": f.name} for k, f in DEF_FRONTS.items() if personnel in f.personnel],
            "design": {"personnel": personnel, "spots": CF.start(personnel, front)},
            "backs": [s for s in CF.start(personnel, front, backs=True) if s[1] in CF.BACKS],
            "field": {"width": G.FIELD_W, "mid": G.MID, "ol": [[lab, -0.5 if lab == "C" else -0.8, y] for lab, y in zip(G.OL_LABELS, G.OL_Y)]},
            "saved": saved_view(save)}


def saved_view(save):
    """Fronts enregistrés et maîtrise moyenne de la ligne et des linebackers (un front neuf part bas)."""
    from FootballEngine import knowledge as KN
    from Game import playbook_learning as PL
    mine = TS.get(save["team"]).get("custom_fronts") or []
    if not mine:
        return []
    players = PL.defense_players()
    rows = players[(players["team"] == save["team"]) & players["position"].isin(["DL", "LB"])] if len(players) else players        # la maîtrise du front : ligne et linebackers
    book = PL.Book(players) if len(rows) else None
    out = []
    for d in mine:
        key = f"front:{CF.front_id(d)}"
        values = [book.get(p, key) for p in rows["player_id"]] if book else []
        out.append({**d, "mastery": round(sum(values) / len(values), 1) if values else None})
    return out


def preview(save, body: dict):
    try:
        d = CF.clean({**(body.get("design") or {}), "name": "preview"})
    except (TypeError, ValueError, IndexError) as e:
        return {"error": str(e)}
    return {"error": "", "design": {"personnel": d["personnel"], "spots": d["spots"]}, "gaps": CF.gaps(d), "technique": CF.technique(d), "box": CF.box(d)}


def save_front(save, body: dict):
    try:
        new = CF.clean({**(body.get("design") or {}), "name": body.get("name")})
    except (TypeError, IndexError) as e:
        raise ValueError(f"Invalid front: {e}")
    fronts = [f for f in TS.get(save["team"]).get("custom_fronts") or [] if f["name"] != new["name"]] + [new]
    if len(fronts) > CF.MAX_FRONTS:
        raise ValueError(f"You already have {CF.MAX_FRONTS} fronts: delete one first.")
    TS.update(save["team"], {"custom_fronts": fronts})
    return {"saved": saved_view(save)}


def delete_front(save, body: dict):
    fronts = [f for f in TS.get(save["team"]).get("custom_fronts") or [] if f["name"] != body.get("name")]
    TS.update(save["team"], {"custom_fronts": fronts or None})
    return {"saved": saved_view(save)}


def start_test(save, body: dict):
    from Game import engine
    d = CF.clean({**(body.get("design") or {}), "name": "test"})
    team = save["team"]

    def job(progress):
        progress("Testing your front against runs and passes...")
        RESULT.clear()
        RESULT.update(team=team, spots=d["spots"], personnel=d["personnel"], **LAB.check(d))

    engine.run_job("Front test", job)
    return {"started": True}


def test_result(save):
    return RESULT if RESULT.get("team") == save.get("team") else {}
