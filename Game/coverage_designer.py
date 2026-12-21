"""Écran « Coverage designer » : qui couvre, quelle mission et quelle règle (FootballEngine/custom_coverage) ; test et enregistrement."""
from typing import Dict

from FootballEngine import custom_coverage as CCV, custom_pressure as CP, front_lab as LAB, geometry as G, team_settings as TS
from FootballEngine.playbook import DEF_PERSONNEL

RESULT: Dict = {}


def view(save, personnel: str = "4-3"):
    personnel = personnel if personnel in DEF_PERSONNEL else "4-3"
    presets = CCV.presets(personnel)
    return {"personnel": list(DEF_PERSONNEL), "jobs": CCV.JOBS, "zones": {k: [v[1], v[2]] for k, v in CCV.ZONES.items()},
            "zone_rules": CCV.ZONE_RULES, "man_rules": CCV.MAN_RULES, "players": CP.positions(personnel), "presets": presets,
            "design": {"personnel": personnel, "players": presets["Cover 3"]},
            "cases": CCV.CASES, "takes": CCV.TAKES, "read_rules": {"quarters": CCV.QUARTERS, "palms": CCV.PALMS, "trips": CCV.TRIPS},
            "cases3": CCV.CASES3, "takes3": CCV.TAKES3, "three": CCV.THREE,
            "styles": {side: {st: CCV.side_style(personnel, side, st) for st in ("man", "zone", "palms", "quarters")} for side in ("left", "right")},
            "field": {"width": G.FIELD_W, "mid": G.MID, "ol": [[lab, -0.5 if lab == "C" else -0.8, y] for lab, y in zip(G.OL_LABELS, G.OL_Y)]},
            "saved": saved_view(save)}


def saved_view(save):
    """Couvertures enregistrées et maîtrise moyenne des joueurs en couverture."""
    from Game import playbook_learning as PL
    mine = TS.get(save["team"]).get("custom_coverages") or []
    if not mine:
        return []
    players = PL.defense_players()
    rows = players[(players["team"] == save["team"]) & (players["position"] != "DL")] if len(players) else players
    book = PL.Book(players) if len(rows) else None
    out = []
    for d in mine:
        key = f"cov:{CCV.coverage_id(d)}"
        values = [book.get(p, key) for p in rows["player_id"]] if book else []
        out.append({**d, "mastery": round(sum(values) / len(values), 1) if values else None})
    return out


def _clean(body: dict, name):
    try:
        return CCV.clean({**(body.get("design") or {}), "name": name})
    except (TypeError, AttributeError) as e:
        raise ValueError(f"Invalid coverage: {e}")


def save_coverage(save, body: dict):
    new = _clean(body, body.get("name"))
    mine = [p for p in TS.get(save["team"]).get("custom_coverages") or [] if p["name"] != new["name"]] + [new]
    if len(mine) > CCV.MAX_COVERAGES:
        raise ValueError(f"You already have {CCV.MAX_COVERAGES} coverages: delete one first.")
    TS.update(save["team"], {"custom_coverages": mine})
    return {"saved": saved_view(save)}


def delete_coverage(save, body: dict):
    mine = [p for p in TS.get(save["team"]).get("custom_coverages") or [] if p["name"] != body.get("name")]
    TS.update(save["team"], {"custom_coverages": mine or None})
    return {"saved": saved_view(save)}


def start_test(save, body: dict):
    from Game import engine
    d = _clean(body, "test")
    team = save["team"]

    def job(progress):
        progress("Testing your coverage against runs and passes...")
        RESULT.clear()
        RESULT.update(team=team, personnel=d["personnel"], players=d["players"], reads=d.get("reads"), **LAB.check_coverage(d))

    engine.run_job("Coverage test", job)
    return {"started": True}


def test_result(save):
    return RESULT if RESULT.get("team") == save.get("team") else {}
