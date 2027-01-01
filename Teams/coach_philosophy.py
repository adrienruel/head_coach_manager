"""
Philosophie de jeu de chaque équipe, tirée du PLAYBOOK de ses coordinateurs : le schéma et les réglages (run_pass, pass_depth, blitz, man_zone) de
l'OC fixent le profil recherché à chaque poste offensif, ceux du DC les postes défensifs. Teams/team_players_philosophy.csv (utilisé par les
évaluations des équipes et par la composition automatique) est recalculé à chaque changement de staff. K et P gardent leur profil.

Qui décide des joueurs que l'équipe cherche ? Les colonnes GM_<poste> portent les profils voulus par le GM (Teams/gm_model.vision), Coach_weight la part des
coachs : un head coach réputé impose les siens, un inconnu suit surtout le GM (Coaches/reputation.py). La composition, elle, reste celle des coachs.
"""
import os

import pandas as pd

PATH = "Teams/team_players_philosophy.csv"
COLUMNS = ["Team", "Off_philo", "Def_philo", "QB", "RB", "FB", "WR", "TE", "OL", "DL", "LB", "CB", "S", "K", "P", "LS"]
GM_POSITIONS = ["QB", "RB", "WR", "TE", "OL", "DL", "LB", "CB", "S"]
GM_COLUMNS = ["GM_off", "GM_def"] + ["GM_" + p for p in GM_POSITIONS] + ["HC_reputation", "Coach_weight"]


def _v(coach, key):
    value = None if coach is None else coach.get(key)
    return 50.0 if value is None or pd.isna(value) else float(value)


def offense_profile(coach):
    """{QB, RB, WR, TE, OL} -> profil (clés de Players/Players_weights.csv) selon l'OC."""
    rp, depth, scheme = _v(coach, "run_pass"), _v(coach, "pass_depth"), (coach or {}).get("scheme", "")
    qb = ("Scrambler" if scheme == "Option / RPO" else "Strong Arm" if depth >= 68 else "Game Manager" if depth <= 32
          else "Pocket" if rp >= 75 else "Balanced")
    rb = ("Elusive" if scheme == "Wide Zone (Shanahan)" else "Power" if scheme == "Power Run" else "Workhorse" if rp <= 28
          else "Receiving" if rp >= 68 else "Three Down Back" if scheme == "West Coast" else "Balanced")
    wr = "Route Running" if scheme == "Run n Shoot" else "Speedster" if depth >= 75 else "Tall/Speed" if depth >= 62 else "Route Running" if depth <= 40 else "Balanced"
    te = "Blocking" if rp <= 30 else "Playmaker" if rp >= 70 else "Balanced"
    ol = "Pass Pro" if rp >= 68 else "Run Block" if rp <= 42 else "Balanced"
    return {"QB": qb, "RB": rb, "WR": wr, "TE": te, "OL": ol}


def defense_profile(coach):
    """{DL, LB, CB, S} -> profil selon le DC : blitz (rush ou arrêt de la course) et man_zone (individuelle ou zone)."""
    blitz, mz, scheme = _v(coach, "blitz"), _v(coach, "man_zone"), (coach or {}).get("scheme", "")
    dl = "Pass Rusher" if blitz >= 62 else "Run Stopper" if blitz <= 38 else "Balanced"
    lb = ("Pass Rusher" if blitz >= 65 else "Buck" if scheme == "3-4 Base" else "Zone" if mz <= 40 else "Run Stopper" if blitz <= 40 else "Balanced")
    cb = "Man" if mz >= 65 else "Zone" if mz <= 35 else "Balanced"
    s = "Centerfield" if mz <= 35 else "Run Support" if mz >= 65 else "Balanced"
    return {"DL": dl, "LB": lb, "CB": cb, "S": s}


def gm_columns(gm, reputation):
    """Ce que veut le GM à chaque poste et la part laissée aux coachs ; sans GM IA (ou sans head coach connu) les coachs décident seuls."""
    if gm is None or reputation is None:
        return {**dict.fromkeys(GM_COLUMNS, ""), "HC_reputation": "" if reputation is None else round(reputation, 1), "Coach_weight": 1.0}
    from Coaches import reputation as R
    from Teams import gm_model
    see = gm_model.vision(gm)
    wanted = {**offense_profile(see["OFF"]), **defense_profile(see["DEF"])}
    return {"GM_off": see["OFF"]["scheme"], "GM_def": see["DEF"]["scheme"], **{"GM_" + p: k for p, k in wanted.items()},
            "HC_reputation": round(reputation, 1), "Coach_weight": round(R.authority(reputation), 3)}


def describe(team):
    """Qui fixe les profils recherchés par l'équipe, pour l'affichage : {share, reputation, label, gm, off, def, positions}. None si personne n'est en poste."""
    from Coaches import reputation as R
    from Teams import engine_fit
    coaches, staff = pd.read_csv("Coaches/coaches.csv"), pd.read_csv("Coaches/team_coaches.csv")
    rep = R.by_team(coaches, staff[staff["Team"] == team]).get(team)
    gm = engine_fit.gms_by_team(exempt=engine_fit.user_team()).get(team)
    by_id, mine = coaches.drop_duplicates("coach_id").set_index("coach_id"), {}
    for role, profile in (("OC", offense_profile), ("DC", defense_profile)):
        who = staff[(staff["Team"] == team) & (staff["Position"] == role)]["Coach"]
        if len(who) and who.iloc[0] in by_id.index:
            mine.update(profile(by_id.loc[who.iloc[0]].to_dict()))
    if not mine:
        return None
    his = gm_columns(gm, rep)
    return {"share": round(100 * his["Coach_weight"]), "reputation": None if rep is None else round(rep), "label": None if rep is None else R.label(rep),
            "gm": " ".join(str(gm["name"]).split()) if gm else None, "off": his["GM_off"], "def": his["GM_def"],
            "positions": [{"position": p, "coach": mine[p], "gm": his["GM_" + p]} for p in GM_POSITIONS if p in mine]}


def sync(coaches, team_coaches, path=PATH, gms=None, reputations=None):
    """
    Réécrit le fichier de philosophie des équipes d'après leurs OC / DC. coaches : table des coachs (coach_id, scheme, run_pass...) ; team_coaches :
    (Team, Position, Coach). Les équipes sans OC ou DC gardent l'ancien profil de ce côté du terrain ; K et P sont conservés.
    gms : {équipe: ligne de Teams/gms.csv} des GM qui ont leur mot à dire ; reputations : {équipe: réputation du head coach}.
    """
    old = pd.read_csv(path, index_col=0) if os.path.exists(path) else pd.DataFrame(columns=COLUMNS)
    old = old.set_index("Team", drop=False) if len(old) else old
    by_id = coaches.drop_duplicates("coach_id").set_index("coach_id")
    rows = []
    for team in (old["Team"].tolist() if len(old) else sorted(team_coaches["Team"].unique())):
        prev = old.loc[team].to_dict() if len(old) and team in old.index else {c: "Balanced" for c in COLUMNS}
        row = {c: prev.get(c, "Balanced") for c in COLUMNS}
        row["Team"] = team
        for role, side in (("OC", "Off"), ("DC", "Def")):
            g = team_coaches[(team_coaches["Team"] == team) & (team_coaches["Position"] == role)]
            if not len(g) or g.iloc[0]["Coach"] not in by_id.index:
                continue
            coach = by_id.loc[g.iloc[0]["Coach"]].to_dict()
            row[f"{side}_philo"] = coach.get("scheme", row[f"{side}_philo"])
            row.update(offense_profile(coach) if role == "OC" else defense_profile(coach))
        row.update(gm_columns((gms or {}).get(team), (reputations or {}).get(team)))
        rows.append(row)
    out = pd.DataFrame(rows, columns=COLUMNS + GM_COLUMNS)
    out.to_csv(path)
    return out
