"""
Hall of Fame de chaque franchise (Specs/spec_personnages_vivants.md, section 11.3), à côté de celui de la ligue. Un seul intronisé par an et par équipe.

  * Éligibles : joueurs et head coachs retirés depuis WAIT saisons, qui ont marqué CETTE franchise : on ne compte que leurs saisons, honneurs, titres et souvenirs avec elle.
  * Scrutin (fin de saison) : jusqu'à 4 finalistes. Les fans les classent ; vous choisissez votre préféré. Les deux voix pèsent autant :
      fans  3, 2, 1, 0 points selon leur classement, et 1 de plus à leur favori quand il a plus de la moitié des voix ;   vous  3 points à votre préféré.
    À égalité, votre préféré passe. Il perd donc s'il est le dernier choix des fans, ou loin derrière un raz-de-marée.
  * Effets : suivre les fans soigne la popularité ; imposer un autre nom la baisse un peu ; honorer un mal-aimé fait réagir la presse.
  * Cérémonie à la mi-temps d'un match à domicile de la saison suivante (Game/show.py), nom affiché au stade.
  * Sans choix de votre part avant la saison suivante, les fans décident. Pas de candidat à la hauteur : personne cette année-là. Les équipes de l'IA suivent leurs fans.

Fichier (repris dans les presets) : Teams/franchise_hof.csv. Le scrutin en cours est dans save["franchise_ballot"].
"""
import math

import pandas as pd

from Game import farewell, hall_of_fame as HOF, memories
from Game.core import write_save

PATH = "Teams/franchise_hof.csv"
COLS = ["year", "team", "id", "kind", "name", "position", "score", "summary", "by"]        # by : fans (leur favori), you (votre choix contre le leur), both
WAIT, YEARS_MIN = 2, 3                             # saisons depuis le dernier match, saisons dans la franchise
MIN_SCORE = 30.0                                   # valeur pour la franchise
FINALISTS = 4
SEASON_POINT, MEMORY_POINT = 1.2, 0.10             # par saison dans la franchise ; par point d'intensité au-dessus de 40 d'un bon souvenir
COACH = {"win": 0.45, "title": 14.0, "years": 4}
LANDSLIDE = 0.50
LOVED, OVERRULED, DISLIKED = 2.0, -1.5, -3.0       # popularité
DISLIKED_SHARE = 0.12                              # sous cette part des voix, un choix imposé fait réagir la presse
CEREMONY_WEEK = 4                                  # premier match à domicile à partir de cette semaine


def members(team=None):
    m = HOF._read(PATH, COLS)
    return m[m["team"] == team] if team and len(m) else m


# ---------------------------------------------------------------- valeur pour la franchise
def _player_scores(year, team, table):
    """Score de chaque joueur retiré pour ses seules saisons avec cette équipe."""
    import os

    from Game import records
    if not len(table) or not os.path.exists("Players/retired_players.csv"):
        return []
    retired = set(pd.read_csv("Players/retired_players.csv")["player_id"].astype(str))
    last = table.groupby("player_id")["year"].max()
    mine = table[(table["team"] == team) & table["player_id"].isin(retired)]
    n = mine.groupby("player_id")["year"].nunique()
    ok = {p for p in n.index if n[p] >= YEARS_MIN and last[p] <= int(year) - WAIT}
    if not ok:
        return []
    mine = mine[mine["player_id"].isin(ok)]
    grades = HOF._history()
    honors = HOF._read(HOF.HONORS, ["year", "title", "player_id", "name", "team", "position", "score"])
    scored = HOF.score_players(records.career_table(mine), None if grades.empty else _only(grades, team), _only(honors, team) if len(honors) else honors)
    out = []
    for r in scored.to_dict("records"):
        out.append({"id": str(r["player_id"]), "kind": "player", "name": r["name"], "position": r["position"], "years": int(n[r["player_id"]]), "score": float(r["total"]) + SEASON_POINT * int(n[r["player_id"]]),
                    "summary": HOF.summary({**r, "seasons": int(n[r["player_id"]])})})
    return out


def _only(df, team):
    """Lignes de cette équipe, les autres gardées mais neutres (le classement par conférence du Pro Bowl a besoin de toute la ligue)."""
    if "rank" in df.columns:
        keep = df["team"] == team
        return df.assign(player_id=df["player_id"].where(keep, "~" + df["player_id"].astype(str)))
    return df[df["team"] == team]


def _coach_scores(year, team):
    import os
    h = HOF._read(farewell.HISTORY, farewell.HISTORY_COLS)
    if h.empty or not os.path.exists("Coaches/coaches.csv"):
        return []
    active = set(pd.read_csv("Coaches/coaches.csv")["coach_id"])
    out = []
    for cid, g in h[h["team"] == team].groupby("coach_id"):
        if cid in active or len(g) < COACH["years"] or int(h[h["coach_id"] == cid]["year"].max()) > int(year) - WAIT:
            continue
        t = int(g["title"].astype(bool).sum())
        out.append({"id": str(cid), "kind": "coach", "name": g["name"].iloc[-1], "position": "HC", "years": len(g), "score": COACH["win"] * int(g["wins"].sum()) + COACH["title"] * t,
                    "summary": f"{int(g['wins'].sum())}-{int(g['losses'].sum())}" + (f", {t} title{'s' if t > 1 else ''}" if t else "") + f", {len(g)} seasons as head coach"})
    return out


def _with_story(c, team, log):
    """Souvenirs avec cette équipe : les bons ajoutent à la valeur et à l'affection, les mauvais ne coûtent qu'en affection."""
    from Game import personas
    told = [(m, p) for m in log for p in m["people"] if p["id"] == c["id"] and (p.get("team") or m["team"]) == team]
    good = sum(m["intensity"] - 40 for m, p in told if p["side"] == "good")
    bad = sum(m["intensity"] - 40 for m, p in told if p["side"] == "bad")
    d = personas.load().get(c["id"]) or {}
    tags = {t["id"] for t in d.get("tags", [])}
    love = 0.03 * (good - 1.5 * bad) + 0.6 * bool(personas.nickname(c["id"])) + 0.8 * ("loyal" in tags) + 0.5 * ("worker" in tags) - 1.0 * ("mercenary" in tags) \
        + {"troubled": -1.4, "relapsed": -1.8, "reformed": 0.3, "settled": 0.6}.get(d.get("state"), 0.0)
    return {**c, "score": round(c["score"] + MEMORY_POINT * good, 1), "love": love}


def candidates(year, team, table=None, log=None):
    if table is None:
        from Game import career_stats
        table = career_stats.season_table()
    log = memories.load() if log is None else log
    done = set(members(team)["id"].astype(str)) if len(members(team)) else set()
    found = [_with_story(c, team, log) for c in _player_scores(year, team, table) + _coach_scores(year, team) if c["id"] not in done]
    return sorted((c for c in found if c["score"] >= MIN_SCORE), key=lambda c: -c["score"])[:FINALISTS]


def fan_vote(year, team, cands):
    """Part des voix de chaque finaliste : ce qu'il a fait, et surtout l'affection qu'il inspire."""
    from Game.special_skills import _u
    w = {c["id"]: math.exp(0.035 * c["score"] + 0.55 * c["love"] + 0.9 * (_u("fans", year, team, c["id"]) - 0.5)) for c in cands}
    total = sum(w.values()) or 1.0
    return {k: v / total for k, v in w.items()}


def count(share, pick=None):
    """Dépouillement : (élu, points). Sans choix de votre part, les fans décident."""
    order = sorted(share, key=lambda k: -share[k])
    pts = {k: max(0, FINALISTS - 1 - i) for i, k in enumerate(order)}
    if share[order[0]] > LANDSLIDE:
        pts[order[0]] += 1
    if pick is None:
        return order[0], pts
    pts[pick] += FINALISTS - 1
    best = max(pts.values())
    return (pick if pts[pick] == best else next(k for k in order if pts[k] == best)), pts


# ---------------------------------------------------------------- scrutin
def on_season_end(save):
    """Fin de saison : les équipes de l'IA votent, le bulletin de votre franchise s'ouvre."""
    from Game import career_stats
    from Game.core import teams_info
    year, table, log = int(save["year"]), career_stats.season_table(), memories.load()
    rows = []
    for team in teams_info()["Team"]:
        if len(members(team)) and (members(team)["year"] == year).any():
            continue
        cands = candidates(year, team, table, log)
        if not cands:
            continue
        share = fan_vote(year, team, cands)
        if team == save.get("team") and farewell.enabled(save):
            save["franchise_ballot"] = {"year": year, "team": team, "finalists": [{**c, "share": round(share[c["id"]], 3)} for c in cands]}
            continue
        win = next(c for c in cands if c["id"] == count(share)[0])
        rows.append(_row(year, team, win, "fans"))
    if rows:
        HOF._append(PATH, COLS, rows)


def _row(year, team, c, by):
    return [int(year), team, c["id"], c["kind"], c["name"], c["position"], c["score"], c["summary"], by]


def open_ballot(save):
    b = save.get("franchise_ballot")
    return b if b and b.get("team") == save.get("team") else None


def vote(save, pick=None, write=True):
    """Votre choix (None : vous laissez les fans décider)."""
    b = open_ballot(save)
    if not b:
        raise ValueError("There is no ballot open for your franchise.")
    share = {c["id"]: c["share"] for c in b["finalists"]}
    if pick is not None and pick not in share:
        raise ValueError("He is not on the ballot.")
    fans = max(share, key=share.get)
    won, pts = count(share, pick)
    c = next(x for x in b["finalists"] if x["id"] == won)
    by = "both" if pick == fans else "you" if won == pick else "fans"
    HOF._append(PATH, COLS, [_row(b["year"], b["team"], c, by)])
    fin = save.setdefault("finance", {})
    disliked = by == "you" and share[won] < DISLIKED_SHARE
    move = DISLIKED if disliked else OVERRULED if by == "you" else LOVED
    fin["popularity"] = max(0.0, min(100.0, float(fin.get("popularity", 50.0)) + move))
    save.pop("franchise_ballot")
    save["franchise_ceremony"] = {"id": won, "after": b["year"], "team": b["team"]}
    name = memories.nice(c["name"])
    from Game import news
    memories.safe(news.enqueue, save, "franchise_hof", f"{b['year']}-{b['team']}", ctx={"winner": c, "favorite": next(x for x in b["finalists"] if x["id"] == fans), "by": by, "disliked": disliked, "year": b["year"]})
    if write:
        write_save(save)
    return {"id": won, "name": name, "by": by, "points": pts, "popularity": round(move, 1), "disliked": disliked, "shares": share}


def close(save):
    """La saison suivante commence : sans choix de votre part, les fans décident."""
    b = save.get("franchise_ballot")
    if b and not open_ballot(save):                        # vous avez changé d'équipe entre-temps
        share = {c["id"]: c["share"] for c in b["finalists"]}
        won = count(share)[0]
        HOF._append(PATH, COLS, [_row(b["year"], b["team"], next(c for c in b["finalists"] if c["id"] == won), "fans")])
        save.pop("franchise_ballot")
    elif b:
        r = vote(save, None, write=False)
        save.setdefault("notices", []).append({"year": int(save["year"]), "week": 0, "text": f"You did not vote for the franchise Hall of Fame: the fans chose {r['name']}."})


# ---------------------------------------------------------------- cérémonie à la mi-temps
def honored_at(save, home, week, schedule=None):
    """L'intronisé fêté à la mi-temps de ce match (premier match à domicile à partir de la semaine CEREMONY_WEEK), ou None."""
    m = members(home)
    m = m[m["year"] == int(save["year"]) - 1] if len(m) else m
    if not len(m) or not isinstance(week, int) or week < CEREMONY_WEEK:
        return None
    if schedule is None:
        schedule = pd.read_csv(f"Games/{int(save['year'])}/schedule.csv")
    at_home = schedule[(schedule["Home"] == home) & (schedule["Week"] >= CEREMONY_WEEK)]["Week"]
    if not len(at_home) or int(at_home.min()) != week:
        return None
    r = m.iloc[-1]
    return {"id": str(r["id"]), "name": memories.nice(r["name"]), "position": r["position"], "summary": r["summary"], "kind": r["kind"]}


def names_of(team, before=None):
    """Noms affichés au stade, du plus récent au plus ancien ; la cuvée fêtée en dernier compte dès la cérémonie."""
    m = members(team)
    m = m[m["year"] < before] if before and len(m) else m
    return [memories.nice(n) for n in m.sort_values("year", ascending=False)["name"]] if len(m) else []


def on_week(save, week):
    """Semaine de la cérémonie de votre franchise : on vous le raconte aussi quand le match est simulé."""
    team = save.get("team")
    h = honored_at(save, team, int(week)) if team else None
    if h:
        save.pop("franchise_ceremony", None)
        save.setdefault("notices", []).append({"year": int(save["year"]), "week": int(week), "text": f"At halftime, {h['name']} took his place in the {team} Hall of Fame. His name is on the stadium wall."})


# ---------------------------------------------------------------- écran
def view(save, team=None):
    team = team or save.get("team")
    m = members(team)
    from Game import personas
    b = open_ballot(save) if team == save.get("team") else None
    log = memories.load() if b else []
    finalists = []
    for c in (b or {}).get("finalists", []):
        finalists.append({"id": c["id"], "kind": c["kind"], "name": memories.nice(c["name"]), "position": c["position"], "years": c["years"], "summary": c["summary"], "nickname": personas.nickname(c["id"]),
                          "memory": next((x for x in memories.of_person(c["id"], log) if x["team"] == team), None)})
    from Game.core import teams_info
    return {"team": team, "teams": sorted(teams_info()["Team"]), "members": [{"year": int(r.year), "id": str(r.id), "kind": r.kind, "name": memories.nice(r.name), "position": r.position, "summary": r.summary} for r in m.sort_values("year", ascending=False).itertuples()] if len(m) else [],
            "ballot": {"year": b["year"], "finalists": sorted(finalists, key=lambda x: x["name"].split()[-1])} if b else None}
