"""
Agents libres non draftés (UDFA) : étape qui suit la draft, avant l'avant-saison.

Les prospects de la classe qui n'ont été choisis par personne sont libres. Les équipes les signent par lots de 3 (une « ronde »), au contrat minimum
sur 3 ans. Vous signez vos lots de 3 quand vous voulez et vous vous arrêtez quand vous voulez (ou quand votre effectif de 90 est plein) ; à chaque
lot que vous signez, les équipes IA font une ronde (donc vous passez avant elles à chaque ronde). Quand vous terminez, les équipes IA jouent les
rondes qu'il leur reste (AI_MAX_ROUNDS en tout : environ 15 non-draftés par équipe). En simulation sans utilisateur, seules les équipes IA jouent.
Ces joueurs se battent ensuite pour une place dans les 53 / l'équipe d'entraînement (coupes de l'avant-saison).
"""
import random

import pandas as pd
from Players.add_fullbacks import roster_minimum as _roster_minimum      # ce fichier lu avec la ligne FB, même s'il date d'avant le poste

from Game import economy
from Game.core import OFFSEASON_ROSTER_LIMIT, _commit, teams_info, write_save

BATCH = 3
AI_MAX_ROUNDS = 5
YEARS = 3
NEW_SNAPPERS = 10                # nouveaux long snappers libres par an
NEED_BONUS = 4.0


def is_open(save):
    st = save.get("udfa") or {}
    return bool(st.get("open")) and st.get("year") == save.get("year")


def open_window(save):
    """Ouvre l'étape (appelée à la fin de la draft)."""
    from Players import add_long_snappers                                  # les long snappers ne sont jamais draftés : ils arrivent chaque année dans la réserve
    add_long_snappers.add_free_snappers(NEW_SNAPPERS, seed=int(save.get("year") or 0))
    save["udfa"] = {"year": save.get("year"), "open": True, "round": 0, "signed": []}


def pool():
    """Joueurs de la classe qui vient d'être draftée et que personne n'a signé : arrivés cette année (âge = âge d'arrivée), sans équipe."""
    ratings = pd.read_csv("Players/all_players_ratings.csv")
    if "entry_age" not in ratings.columns:
        return ratings.iloc[0:0]
    rostered = set(pd.read_csv("Rosters/roster_table.csv")["player"])
    fresh = ratings[ratings["entry_age"].notna() & (ratings["age"] == ratings["entry_age"]) & ~ratings["player_id"].isin(rostered)]
    return fresh


def _counts():
    rt = pd.read_csv("Rosters/roster_table.csv")
    ratings = pd.read_csv("Players/all_players_ratings.csv")[["player_id", "position"]]
    merged = rt.merge(ratings, left_on="player", right_on="player_id")
    return merged.groupby(["team", "position"]).size().to_dict(), rt.groupby("team").size().to_dict()


def _ai_round(save, rng):
    """Une ronde : chaque équipe IA signe jusqu'à 3 non-draftés parmi les meilleurs selon son évaluation, en priorité aux postes qui manquent de monde."""
    free = pool()
    if free.empty:
        return []
    names = teams_info()["Team"].tolist()
    mins = _roster_minimum().set_index("position")
    ev = pd.read_csv("Teams/team_players_evaluation.csv")
    ev = ev[ev["player_id"].isin(set(free["player_id"]))]
    by_team = {t: g for t, g in ev.groupby("Team")}
    missing = free[~free["player_id"].isin(set(ev["player_id"]))]           # évaluation périmée (joueur arrivé depuis) : sa vraie note sert de repli
    if len(missing):
        fb = pd.DataFrame({"Player": missing["name"], "Position": missing["position"], "Grade": missing["grade"], "Potential Grade": missing["grade"],
                           "Final Grade": missing["grade"], "player_id": missing["player_id"]})
        by_team = {t: pd.concat([by_team.get(t, ev.iloc[0:0]), fb.assign(Team=t)], ignore_index=True) for t in names}
    by_pos, sizes = _counts()
    taken, rows = set(), []
    order = list(range(len(names)))
    rng.shuffle(order)
    for ti in order:
        team = names[ti]
        if team == save.get("team") or team not in by_team or sizes.get(ti, 0) >= OFFSEASON_ROSTER_LIMIT:
            continue
        cand = by_team[team]
        cand = cand[~cand["player_id"].isin(taken)].copy()
        if cand.empty:
            continue
        have = cand["Position"].map(lambda p: by_pos.get((ti, p), 0))
        need = cand["Position"].map(lambda p: mins["minimum"].get(p, 0))
        cand["_score"] = cand["Final Grade"] + NEED_BONUS * (have < need)
        from Game import fullback
        fb_min, fb_max, _ = fullback.limits(team)                              # le fullback dépend de la philosophie offensive de l'équipe
        need = need.where(cand["Position"] != "FB", fb_min)
        cand["_score"] = cand["Final Grade"] + NEED_BONUS * (have < need)
        cand = cand[have < cand["Position"].map(lambda p: fb_max if p == "FB" else mins["maximum"].get(p, 99))]
        for _, r in cand.sort_values("_score", ascending=False).head(BATCH).iterrows():
            if sizes.get(ti, 0) >= OFFSEASON_ROSTER_LIMIT:
                break
            taken.add(r["player_id"])
            rows.append((ti, r["player_id"]))
            sizes[ti] = sizes.get(ti, 0) + 1
            by_pos[(ti, r["Position"])] = by_pos.get((ti, r["Position"]), 0) + 1
    if rows:
        rt = pd.read_csv("Rosters/roster_table.csv")
        ct = pd.read_csv("Rosters/contracts.csv")
        salary = int(economy.min_salary(int(save["year"])))
        rt = pd.concat([rt, pd.DataFrame([{"team": ti, "player": pid, "contract": YEARS} for ti, pid in rows])], ignore_index=True)
        ct = pd.concat([ct, pd.DataFrame([{"Team": ti, "Player": pid, "Offer": salary} for ti, pid in rows])], ignore_index=True)
        rt.to_csv("Rosters/roster_table.csv", index=False)
        ct.to_csv("Rosters/contracts.csv", index=False)
    return rows


def run_ai_rounds(save, rounds=None, seed=None):
    """Joue `rounds` rondes IA (par défaut toutes celles qui restent). Retourne le nombre de joueurs signés."""
    st = save.setdefault("udfa", {"year": save.get("year"), "open": True, "round": 0, "signed": []})
    rng = random.Random(seed if seed is not None else int(save.get("year") or 0) * 1000 + st.get("round", 0))
    wanted = AI_MAX_ROUNDS - st.get("round", 0) if rounds is None else rounds
    total = 0
    for _ in range(max(0, wanted)):
        rows = _ai_round(save, rng)
        st["round"] = st.get("round", 0) + 1
        total += len(rows)
        if not rows:
            break
    if total:
        import Rosters.rosters_functions as rf
        rf.create_full_table()
    return total


def view(save):
    if not is_open(save):
        return {"open": False}
    st = save["udfa"]
    free = pool()
    ev = pd.read_csv("Teams/team_players_evaluation.csv")
    mine = ev[(ev["Team"] == save["team"]) & ev["player_id"].isin(set(free["player_id"]))]
    gone = free[~free["player_id"].isin(set(mine["player_id"]))]
    mine = pd.concat([mine, pd.DataFrame({"Player": gone["name"], "Position": gone["position"], "Grade": gone["grade"], "Potential Grade": gone["grade"],
                                          "Final Grade": gone["grade"], "Team": save["team"], "player_id": gone["player_id"]})], ignore_index=True).set_index("player_id")
    size = int((pd.read_csv("Rosters/roster_table.csv")["team"] == save["team_index"]).sum())
    rows = [{"player_id": pid, "name": r["Player"], "position": r["Position"], "grade": round(float(r["Grade"]), 1),
             "potential": round(float(r["Potential Grade"]), 1)} for pid, r in mine.sort_values("Final Grade", ascending=False).iterrows()]
    return {"open": True, "round": st["round"], "ai_rounds": AI_MAX_ROUNDS, "batch": BATCH, "roster_size": size, "limit": OFFSEASON_ROSTER_LIMIT,
            "signed": st["signed"], "salary": int(economy.min_salary(int(save["year"]))), "years": YEARS, "players": rows[:150], "available": len(free)}


def sign(save, player_ids):
    """Signe un lot (3 au plus) pour votre équipe, puis les équipes IA font une ronde."""
    if not is_open(save):
        raise ValueError("The undrafted free agent stage is not open.")
    ids = list(dict.fromkeys(player_ids))
    if not ids or len(ids) > BATCH:
        raise ValueError(f"Choose from 1 to {BATCH} players by batch.")
    free = pool().set_index("player_id")
    if any(i not in free.index for i in ids):
        raise ValueError("Player unavailable.")
    ti = save["team_index"]
    size = int((pd.read_csv("Rosters/roster_table.csv")["team"] == ti).sum())
    if size + len(ids) > OFFSEASON_ROSTER_LIMIT:
        raise ValueError(f"Full Roster : {size} players, maximum {OFFSEASON_ROSTER_LIMIT}.")
    salary = int(economy.min_salary(int(save["year"])))
    for pid in ids:
        _commit(ti, pid, salary, YEARS)
        save["udfa"]["signed"].append({"player_id": pid, "name": str(free.loc[pid, "name"]), "position": str(free.loc[pid, "position"])})
    run_ai_rounds(save, rounds=1)
    write_save(save)
    return view(save)


def finish(save):
    """Vous arrêtez : les équipes IA jouent les rondes qui restent, l'étape se ferme."""
    if not is_open(save):
        return {"open": False}
    run_ai_rounds(save)
    save["udfa"]["open"] = False
    write_save(save)
    return {"open": False, "signed": save["udfa"]["signed"]}
