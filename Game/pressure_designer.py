"""Écran « Pressure designer » : qui met la pression, par où et quand (FootballEngine/custom_pressure) ; test et enregistrement."""
from typing import Dict

from FootballEngine import custom_pressure as CP, front_lab as LAB, geometry as G, run_fit as RF, team_settings as TS
from FootballEngine.playbook import DEF_PERSONNEL

RESULT: Dict = {}


def view(save, personnel: str = "4-3"):
    personnel = personnel if personnel in DEF_PERSONNEL else "4-3"
    spots = CP.positions(personnel)
    return {"personnel": list(DEF_PERSONNEL), "paths": CP.PATHS, "timings": CP.TIMINGS, "players": spots,
            "run_gaps": RF.GAPS, "run_techniques": RF.TECHNIQUES, "two_gap_techniques": list(RF.TWO_GAPS), "run_presets": RF.PRESETS,
            "run_preset_values": {name: RF.clean(RF.preset(name, spots), personnel) for name in RF.PRESETS},
            "design": {"personnel": personnel, "rushers": CP.default_rushers(personnel), "run": {}},
            "field": {"width": G.FIELD_W, "mid": G.MID, "ol": [[lab, -0.5 if lab == "C" else -0.8, y] for lab, y in zip(G.OL_LABELS, G.OL_Y)]},
            "saved": saved_view(save)}


def saved_view(save):
    """Pressions enregistrées et maîtrise moyenne des joueurs qui rushent."""
    from Game import playbook_learning as PL
    mine = TS.get(save["team"]).get("custom_pressures") or []
    if not mine:
        return []
    players = PL.defense_players()
    rows = players[players["team"] == save["team"]] if len(players) else players
    book = PL.Book(players) if len(rows) else None
    out = []
    for d in mine:
        key = f"blitz:{CP.pressure_id(d)}"
        values = [book.get(p, key) for p in rows["player_id"]] if book else []
        out.append({**d, "mastery": round(sum(values) / len(values), 1) if values else None})
    return out


def _clean(body: dict, name):
    try:
        return CP.clean({**(body.get("design") or {}), "name": name})
    except (TypeError, AttributeError) as e:
        raise ValueError(f"Invalid pressure: {e}")


def save_pressure(save, body: dict):
    new = _clean(body, body.get("name"))
    mine = [p for p in TS.get(save["team"]).get("custom_pressures") or [] if p["name"] != new["name"]] + [new]
    if len(mine) > CP.MAX_PRESSURES:
        raise ValueError(f"You already have {CP.MAX_PRESSURES} pressures: delete one first.")
    TS.update(save["team"], {"custom_pressures": mine})
    return {"saved": saved_view(save)}


def delete_pressure(save, body: dict):
    mine = [p for p in TS.get(save["team"]).get("custom_pressures") or [] if p["name"] != body.get("name")]
    TS.update(save["team"], {"custom_pressures": mine or None})
    return {"saved": saved_view(save)}


def start_test(save, body: dict):
    from Game import engine
    d = _clean(body, "test")
    team = save["team"]

    def job(progress):
        progress("Testing your pressure against runs and passes...")
        RESULT.clear()
        RESULT.update(team=team, personnel=d["personnel"], rushers=d["rushers"], run=d.get("run") or {}, **LAB.check_pressure(d))

    engine.run_job("Pressure test", job)
    return {"started": True}


def test_result(save):
    return RESULT if RESULT.get("team") == save.get("team") else {}
