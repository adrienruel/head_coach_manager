"""
Aperçu d'une équipe avant de la choisir (écran d'accueil) : effectif, staff et picks, lus dans le point de départ choisi (preset) ;
à défaut (preset absent), dans les données de la partie en cours.
"""
import os

import pandas as pd

from Coaches import coach_model as M
from Game import presets

POS_ORDER = ["QB", "RB", "FB", "WR", "TE", "OL", "DL", "LB", "CB", "S", "K", "P", "LS"]


def _read(preset, folder, name):
    path = presets._stored(presets._path(preset, "data", folder), name) if preset and presets.exists(preset) else None
    path = path or os.path.join(folder, name)
    return pd.read_csv(path) if os.path.isfile(path) else None


def view(preset, team):
    roster = _read(preset, "Rosters", "full_roster.csv")
    if roster is None or team not in set(roster["Team"]):
        raise ValueError("Unknown Team.")
    mine = roster[roster["Team"] == team]
    salary = _read(preset, "Rosters", "contracts.csv")
    pay = {}
    if salary is not None:
        pay = dict(zip(salary["Player"], salary["Offer"]))
    players = [{"name": r["name"], "position": r["position"], "age": int(r["age"]), "grade": round(float(r["grade"]), 1), "salary": float(pay.get(r["player"], 0.0)),
                "expiring": int(r.get("contract", 2) or 0) <= 1}
               for _, r in mine.sort_values("grade", ascending=False).iterrows()]
    players.sort(key=lambda p: (POS_ORDER.index(p["position"]) if p["position"] in POS_ORDER else 99, -p["grade"]))
    staff = []
    tc, coaches = _read(preset, "Coaches", "team_coaches.csv"), _read(preset, "Coaches", "coaches.csv")
    if tc is not None and coaches is not None:
        from Game import coach_grades
        curve = coach_grades.Curve(coaches, tc)
        by_id = coaches.drop_duplicates("coach_id").set_index("coach_id")
        for _, r in tc[tc["Team"] == team].iterrows():
            if r["Coach"] in by_id.index:
                c = by_id.loc[r["Coach"]]
                staff.append({"role": r["Position"], "name": c["name"], "age": int(c["age"]), "scheme": c["scheme"], "rating": round(M.role_rating(c, r["Position"]), 1)})
                staff[-1]["letter"] = curve.letter(r["Position"], "rating", staff[-1]["rating"])
    order = {k: i for i, k in enumerate(["HC", "OC", "DC", "ST", "QB", "RB", "WR", "TE", "OL", "DL", "LB", "DB"])}
    staff.sort(key=lambda s: order.get(s["role"], 99))
    cap = _read(preset, "Rosters", "draft_capital.csv")
    picks = []
    if cap is not None:
        own = cap[cap["Owner"] == team].sort_values(["Year", "Round", "Pick"])
        picks = [{"year": int(r["Year"]), "round": int(r["Round"]), "from": r["Team"], "value": round(float(r["Value"]))} for _, r in own.iterrows()]
    save = presets._read_json(presets._path(preset, "save.json")) if preset and presets.exists(preset) else None
    cap_value = float((save or {}).get("cap") or 0) or None
    payroll = sum(p["salary"] for p in players)
    # même logique que l'en-tête pendant les re-signatures : les contrats qui expirent ne comptent pas encore
    committed = sum(p["salary"] for p in players if not p["expiring"])
    return {"team": team, "players": players, "staff": staff, "picks": picks, "payroll": payroll, "committed": committed, "cap": cap_value}
