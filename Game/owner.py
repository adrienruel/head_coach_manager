"""
La lubie de votre propriétaire (Specs/spec_personnages_vivants.md, section 14) : au-delà des victoires, il a une idée fixe, et elle colore son jugement de fin de saison.

  stars    des joueurs que la ligue honore      youth   une équipe jeune
  thrift   une masse salariale raisonnable      show    des points, beaucoup

Une seule par équipe, la même toute la partie (save["owner_met"]) : en changeant de club, on change de patron. On se compare aux 31 autres équipes, avec ce que tout le
monde peut voir. Jamais plus de MAX points de patience, dans un sens ou dans l'autre. Se désactive : save["owner_whim"] = False (Season > Settings).
"""
import os

import pandas as pd

from Game import hall_of_fame as HOF
from Game.special_skills import _u

MAX = 3.0
WHIMS = {
    "stars": {"name": "He wants stars", "goal": "All-Pros and Pro Bowlers on the roster", "said": ["I sell jerseys, coach. Find me a name people want on their back.", "Nobody ever bought a ticket to see depth."],
              "good": "He introduces your stars to his friends by their first name.", "bad": "He asked, twice, who the famous one was."},
    "youth": {"name": "He wants a young team", "goal": "The youngest starters in the league", "said": ["I like to watch things grow. Except the bill for the doctors.", "Every veteran you sign is a kid who sits."],
              "good": "He knows the birthday of every starter. They are all recent.", "bad": "He calls it the museum. He means your lineup."},
    "thrift": {"name": "He counts every dollar", "goal": "A low payroll", "said": ["Money does not block, coach. I have checked.", "Bring me a winner. Bring me the receipt too."],
               "good": "He framed the payroll sheet. You are not sure he is joking.", "bad": "He forwards you the payroll every Monday. No message, just the file."},
    "show": {"name": "He wants a show", "goal": "Points on the board", "said": ["I pay for a scoreboard. Use it.", "Ten to seven is a time of day, not a football game."],
             "good": "He stands up in his box on third and long now.", "bad": "He left the last home game early. He owns the stadium."},
}
FIRST = ["Harlan", "Preston", "Conrad", "Everett", "Sterling", "Augustus", "Whitman", "Leland", "Royce", "Barnaby", "Clement", "Winslow"]
LAST = ["Vandermeer", "Ashcombe", "Pruitt", "Holloran", "Castellane", "Whitcombe", "Drummond", "Fairbank", "Okonjo-Reed", "Stavros", "Lindqvist", "Merriweather", "Abernathy", "Tolliver", "Rosendahl", "Kincannon"]


def enabled(save):
    return bool(save.get("owner_whim", True)) and bool(save.get("team")) and not save.get("unemployed")


def _seed(save):
    return (save.get("owner_met") or {}).get("seed", 0)


def name_of(save):
    t = (_seed(save), save["team"])
    return f"{FIRST[int(_u('owner-f', *t) * len(FIRST))]} {LAST[int(_u('owner-l', *t) * len(LAST))]}"


def whim(save):
    """Sa lubie. Un coach qui ne tient pas l'effectif n'est jugé que sur ce qu'il décide : les jeunes et le spectacle."""
    from Game import modes
    pool = list(WHIMS) if modes.controls_gm(save) else ["youth", "show"]
    return pool[int(_u("whim", _seed(save), save["team"]) * len(pool))]


# ---------------------------------------------------------------- où vous en êtes
def _measure(save, kind):
    """{équipe: valeur}, la plus haute étant la meilleure à ses yeux. {} si rien n'est encore connu."""
    from Game.season import _roster_players
    year = int(save["year"])
    if kind == "show":
        path = f"Games/{year}/season_results.csv"
        if not os.path.exists(path):
            return {}
        r = pd.read_csv(path)
        both = pd.concat([r[["Home", "Home_Score"]].set_axis(["t", "p"], axis=1), r[["Away", "Away_Score"]].set_axis(["t", "p"], axis=1)])
        return both.groupby("t")["p"].mean().to_dict() if len(both) >= 64 else {}
    if kind == "thrift":
        from Game.core import payroll_by_team, teams_info
        ct = pd.read_csv("Rosters/contracts.csv")
        pay, names = payroll_by_team(None, ct), teams_info()["Team"].tolist()
        return {names[int(i)]: -float(v) for i, v in pay.items() if 0 <= int(i) < len(names)}
    pl = _roster_players(save)
    if kind == "youth":
        return (-pl[pl["starter"]].groupby("team_name")["age"].mean()).to_dict()
    g = HOF._history()
    if g.empty:
        return {}
    g = g[g["year"] >= g["year"].max() - 1]
    pts = pd.Series(0.0, index=g.index).mask(HOF.pro_bowl_mask(g), 1.0).mask(g["rank"] <= g["position"].map(HOF.ALLPRO_SLOTS).fillna(1), 2.0)
    best = pts.groupby(g["player_id"].astype(str)).max()
    out = pl.assign(v=pl["player_id"].astype(str).map(best).fillna(0.0)).groupby("team_name")["v"].sum()
    return out.to_dict()


def standing(save, kind=None):
    """(rang de votre équipe, nombre d'équipes) aux yeux du propriétaire, ou None. À égalité, le meilleur rang."""
    vals = _measure(save, kind or whim(save))
    if save["team"] not in vals:
        return None
    return 1 + sum(v > vals[save["team"]] for v in vals.values()), len(vals)


def delta(save):
    """Patience gagnée ou perdue en fin de saison : +MAX pour le 1er, -MAX pour le dernier."""
    if not enabled(save) or not save.get("owner_met"):
        return 0.0
    s = standing(save)
    return 0.0 if s is None or s[1] < 2 else round(MAX * (1 - 2 * (s[0] - 1) / (s[1] - 1)), 1)


def introduce(save):
    """Début de saison : il vous dit ce qu'il attend, une fois par club."""
    if not enabled(save) or (save.get("owner_met") or {}).get("team") == save["team"]:
        return
    import random
    save["owner_met"] = {"team": save["team"], "year": int(save["year"]), "seed": (save.get("owner_met") or {}).get("seed") or random.randrange(1, 10 ** 6)}      # une autre partie, un autre patron
    w = WHIMS[whim(save)]
    save.setdefault("notices", []).append({"year": int(save["year"]), "week": 0, "text": f"{name_of(save)}, who owns the {save['team']}: \"{w['said'][int(_u('said', _seed(save), save['team']) * len(w['said']))]}\""})


def view(save):
    if not enabled(save) or (save.get("owner_met") or {}).get("team") != save["team"]:
        return None
    k = whim(save)
    w, s = WHIMS[k], standing(save, k)
    third = None if s is None else 0 if s[0] <= s[1] / 3 else 2 if s[0] > 2 * s[1] / 3 else 1
    return {"owner": name_of(save), "id": k, "name": w["name"], "goal": w["goal"], "said": w["said"][int(_u("said", _seed(save), save["team"]) * len(w["said"]))], "rank": s[0] if s else None, "of": s[1] if s else None,
            "mood": "" if third is None else [w["good"], "He has not said anything yet. He is watching.", w["bad"]][third], "tone": "" if third is None else ["good", "", "bad"][third], "max": MAX}
