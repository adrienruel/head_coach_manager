"""
Conseil de coupes pour le mode GM (en mode GM c'est vous seul qui décidez de couper ; ici le staff vous propose qui libérer, sans rien faire à votre place).

Un joueur n'est jamais proposé s'il est titulaire de son poste ou si le poste serait sous son minimum. Pour les autres, une valeur de conservation :
note (évaluation de vos scouts) + marge de progression des jeunes - âge avancé - absence longue ; plus elle est basse, plus le joueur est un bon candidat.
S'ajoutent le surplus au poste (au-delà du maximum), l'économie réelle (salaire moins masse salariale morte) et les contrats longs à éviter.
"""
import pandas as pd

from Game import views
from Game.core import OFFSEASON_ROSTER_LIMIT, ROSTER_LIMIT

MIN_SUGGESTIONS = 5
YOUNG_UNTIL, OLD_FROM = 25, 31
SURPLUS_BONUS = 4.0            # points de « priorité de coupe » pour un joueur au-delà du maximum de son poste
SAVING_WEIGHT = 0.6            # points de priorité par million de dollars économisé cette saison
LONG_INJURY_WEEKS = 6
ST_KEEP_PER_PHASE = 1.5        # points de conservation par unité d'équipes spéciales où le joueur est aligné (plafond ST_KEEP_MAX) : un remplaçant utile aux ST se garde
ST_KEEP_MAX = 6.0


def limit_for(save):
    return ROSTER_LIMIT if save.get("phase") in ("season", "season_done", "preseason") else OFFSEASON_ROSTER_LIMIT


def advice(save):
    rows = pd.DataFrame(views.roster_view(save))
    if rows.empty:
        return {"size": 0, "limit": limit_for(save), "over": 0, "suggestions": []}
    limits = pd.read_csv("Rosters/roster_minimum.csv", sep=";").set_index("position")
    rows["value"] = rows["final"].fillna(rows["grade"]).fillna(0.0)
    try:
        from FootballEngine import roster as R
        from FootballEngine import special_teams as ST
        st_use = {pid: e["phases"] for pid, e in ST.profile(R.load_team(save["team"]), ST.load_depth().get(save["team"], {})).items()}
    except Exception:  # noqa: BLE001 - sans effectif chargeable, pas de bonus ST
        st_use = {}
    suggestions = []
    for pos, g in rows.groupby("position"):
        g = g.sort_values("value", ascending=False).reset_index(drop=True)
        lim = limits.loc[pos]
        for rank, r in g.iterrows():
            if rank < int(lim["for_ratings"]) or len(g) <= int(lim["minimum"]) or r.get("flag") in ("ir", "ps"):
                continue                                                      # titulaire, poste à son minimum, ou déjà à l'IR / équipe d'entraînement
            age, hurt = int(r["age"] or 26), int(r.get("injured_weeks") or 0)
            keep = float(r["value"]) + (0.35 * max(0.0, float(r["potential"] or r["value"]) - float(r["value"])) if age <= YOUNG_UNTIL else 0.0)
            keep -= 0.8 * max(0, age - OLD_FROM) + (3.0 if hurt >= LONG_INJURY_WEEKS else 0.0)
            phases = st_use.get(r["player_id"], [])
            keep += min(ST_KEEP_MAX, ST_KEEP_PER_PHASE * len(phases))
            salary, dead = float(r["salary"] or 0.0), float(r["dead_if_cut"] or 0.0)
            saving = max(0.0, salary - dead) / 1e6
            surplus = len(g) > int(lim["maximum"]) and rank >= int(lim["maximum"])
            priority = -keep + SAVING_WEIGHT * saving + (SURPLUS_BONUS if surplus else 0.0)
            reasons = [f"{pos} #{rank + 1} of {len(g)} (starters: {int(lim['for_ratings'])})"]
            if surplus:
                reasons.append(f"beyond the position maximum ({int(lim['maximum'])})")
            if hurt >= LONG_INJURY_WEEKS:
                reasons.append(f"still injured {hurt} semaines")
            if age >= OLD_FROM:
                reasons.append(f"{age} ans")
            if phases:
                reasons.append(f"plays special teams ({len(phases)} unit{'s' if len(phases) > 1 else ''}: {', '.join(phases)})")
            reasons.append(f"economy {saving:.1f} M$" + (f" (dead cap {dead / 1e6:.1f} M$)" if dead else ""))
            suggestions.append({"player_id": r["player_id"], "name": r["name"], "position": pos, "age": age, "grade": float(r["value"]),
                                "potential": r["potential"], "salary": salary, "dead_if_cut": dead, "priority": round(priority, 2), "reasons": reasons})
    suggestions.sort(key=lambda s: -s["priority"])
    limit, size = limit_for(save), len(rows)
    over = max(0, size - limit)
    return {"size": size, "limit": limit, "over": over, "suggestions": suggestions[:max(MIN_SUGGESTIONS, over)]}
