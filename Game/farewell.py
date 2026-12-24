"""
Départs à la retraite et cérémonies du Hall of Fame (Specs/spec_personnages_vivants.md, sections 11.1 et 11.2).

Avant et après le traitement des retraites (Game/lifecycle.py), on compare la ligue : qui est parti, d'où, et qui mérite mieux qu'une ligne.
  star   plein écran, 3 au plus par intersaison : légende de votre franchise, star de la ligue, coach titré ou longtemps en poste
  card   carte d'adieu : joueur marquant de votre équipe
  list   les autres
Rien ici ne change une règle du jeu : tout est lu (carrière, honneurs, souvenirs, surnom), les mots d'adieu et les discours sont des gabarits.

Fichiers (repris dans les presets) : Players/farewells.csv (un départ par ligne), Coaches/hc_history.csv (head coach et bilan de chaque équipe par saison).
"""
import os

import pandas as pd

from Game import hall_of_fame as HOF, memories
from Game.core import write_save

PATH, HISTORY = "Players/farewells.csv", "Coaches/hc_history.csv"
COLS = ["year", "id", "kind", "tier", "name", "position", "age", "team", "note", "score", "exp"]          # exp : saisons en NFL, y compris celles d'avant la partie
HISTORY_COLS = ["year", "team", "coach_id", "name", "wins", "losses", "title"]
STARS = 3                                              # pleins écrans par intersaison, au plus
LEAGUE_STAR = 40.0                                     # score de carrière (Game/hall_of_fame.py ; 45 = Hall of Fame)
LEGEND_YEARS, LEGEND_SCORE = 5, 22.0                   # légende de votre franchise : saisons chez vous et score de carrière
CARD_YEARS, CARD_SCORE = 3, 8.0
YOUNG_LEAGUE = 5                                       # avant, les carrières d'avant la partie manquent : le rang de la dernière saison compte
COACH_YEARS, COACH_WINS = 8, 80


def _load(path, cols):
    return HOF._read(path, cols)


# ---------------------------------------------------------------- carrière
def _tables():
    from Game import career_stats, records
    table = career_stats.season_table()
    return table, records.career_table(table)


def _stints(rows):
    """[(équipe, première saison, dernière saison)] dans l'ordre."""
    out = []
    for r in rows.sort_values("year").itertuples():
        if out and out[-1][0] == r.team:
            out[-1][2] = int(r.year)
        else:
            out.append([r.team, int(r.year), int(r.year)])
    return out


def _span(a, b):
    return str(a) if a == b else f"{a}-{b}"


def _scores(ids, career):
    mine = career[career["player_id"].astype(str).isin(set(map(str, ids)))]
    got = HOF.score_players(mine) if len(mine) else pd.DataFrame()
    return {str(r["player_id"]): r for r in got.to_dict("records")} if len(got) else {}


def _coach_record(coach_id, hist=None):
    h = _load(HISTORY, HISTORY_COLS) if hist is None else hist
    h = h[h["coach_id"].astype(str) == str(coach_id)].sort_values("year")
    if h.empty:
        return None
    return {"years": len(h), "wins": int(h["wins"].sum()), "losses": int(h["losses"].sum()), "titles": int(h["title"].astype(bool).sum()), "stints": _stints(h)}


def record_coaches(save, wins, champion=None):
    """Fin de saison : qui dirigeait chaque équipe, et avec quel résultat."""
    year, rows = int(save["year"]), []
    if not os.path.exists("Coaches/team_coaches.csv"):
        return
    tc = pd.read_csv("Coaches/team_coaches.csv")
    names = pd.read_csv("Coaches/coaches.csv").drop_duplicates("coach_id").set_index("coach_id")["name"]
    for r in tc[tc["Position"] == "HC"].itertuples():
        if r.Team in wins and r.Coach in names.index:
            rows.append([year, r.Team, r.Coach, names[r.Coach], int(wins[r.Team][0]), int(wins[r.Team][1]), r.Team == champion])
    HOF._append(HISTORY, HISTORY_COLS, rows, key_year=year)


# ---------------------------------------------------------------- qui part
def before():
    """Photo de la ligue avant les retraites : équipe de chaque joueur, coachs présents, retraités déjà connus."""
    from Game.personas import _teams
    gone = pd.read_csv("Players/retired_players.csv")["player_id"].astype(str) if os.path.exists("Players/retired_players.csv") else []
    coaches = pd.read_csv("Coaches/coaches.csv") if os.path.exists("Coaches/coaches.csv") else pd.DataFrame(columns=["coach_id", "name", "position", "age"])
    return {"teams": _teams(), "gone": set(gone), "coaches": coaches.drop_duplicates("coach_id").set_index("coach_id")[["name", "position", "age"]].to_dict("index")}


def after(year, team, seen):
    """Départs de l'intersaison `year`, classés et enregistrés."""
    if not seen:
        return []
    ret = pd.read_csv("Players/retired_players.csv") if os.path.exists("Players/retired_players.csv") else pd.DataFrame(columns=["player_id"])
    new = ret[~ret["player_id"].astype(str).isin(seen["gone"])]
    table, career = _tables()
    score = _scores(new["player_id"], career)
    log = memories.load()
    grades = HOF._history()
    last_rank = {r.player_id: int(r.rank) for r in grades[grades["year"] == int(year) - 1].itertuples()} if len(grades) else {}
    young = grades["year"].nunique() < YOUNG_LEAGUE if len(grades) else True
    here = table[table["team"] == team].groupby("player_id")["year"].nunique().to_dict() if team and len(table) else {}
    last_team = table.sort_values("year").groupby("player_id")["team"].last().to_dict() if len(table) else {}
    rows = []
    for r in new.to_dict("records"):
        pid = str(r["player_id"])
        s, mine = score.get(pid) or {}, int(here.get(pid, 0))
        total = float(s.get("total", 0.0))
        told = [m for m in log if any(p["id"] == pid for p in m["people"])]
        ours = seen["teams"].get(pid) == team and bool(team)
        star = total >= LEAGUE_STAR or young and last_rank.get(pid, 99) <= HOF.ALLPRO_SLOTS.get(r["position"], 1) and r["position"] not in memories.MINOR
        legend = mine >= LEGEND_YEARS and (total >= LEGEND_SCORE or any(m["team"] == team for m in told))
        card = mine >= CARD_YEARS and total >= CARD_SCORE or (ours or mine) and bool(told) or ours and young and last_rank.get(pid, 999) <= 32
        exp = int(r["exp"]) if r.get("exp") == r.get("exp") and r.get("exp") else 0
        note = HOF.summary({**s, "seasons": max(exp, int(s["seasons"]))}) if s and s.get("seasons") else ""
        rows.append([int(year), pid, "player", "star" if star or legend else "card" if card else "list", r["name"], r["position"], int(r["age"]), seen["teams"].get(pid) or last_team.get(pid, ""), note, round(total + 12 * legend + 4 * len(told), 1), exp])
    rows += _coaches_gone(year, seen, log)
    stars = sorted((r for r in rows if r[3] == "star"), key=lambda r: -r[9])
    for r in stars[STARS:]:                                                # le plein écran reste rare
        r[3] = "card" if r[7] == team and team else "list"
    HOF._append(PATH, COLS, rows, key_year=int(year))
    return [dict(zip(COLS, r)) for r in rows]


def _coaches_gone(year, seen, log):
    left = set(pd.read_csv("Coaches/coaches.csv")["coach_id"]) if os.path.exists("Coaches/coaches.csv") else set(seen["coaches"])
    hist, rows = _load(HISTORY, HISTORY_COLS), []
    for cid, c in seen["coaches"].items():
        if cid in left:
            continue
        rec = _coach_record(cid, hist)
        told = [m for m in log if any(p["id"] == cid for p in m["people"])]
        if not rec and not told:
            continue
        big = bool(rec) and (rec["titles"] or rec["years"] >= COACH_YEARS or rec["wins"] >= COACH_WINS)
        note = f"{rec['wins']}-{rec['losses']} as a head coach" + (f", {rec['titles']} title{'s' if rec['titles'] > 1 else ''}" if rec["titles"] else "") if rec else ""
        rows.append([int(year), cid, "coach", "star" if big else "list", c["name"], "HC" if rec else c["position"], int(c["age"]) if c["age"] == c["age"] else 0, rec["stints"][-1][0] if rec else "", note,
                     round((8 * rec["titles"] + 0.4 * rec["wins"] if rec else 0) + 4 * len(told), 1), rec["years"] if rec else 0])
    return rows


# ---------------------------------------------------------------- hommage
def _mates(pid, table, honors_ids):
    """Coéquipiers les plus marquants : le plus de saisons ensemble, les stars d'abord."""
    mine = set(zip(table[table["player_id"] == pid]["team"], table[table["player_id"] == pid]["year"]))
    if not mine:
        return []
    t = table[pd.Series([k in mine for k in zip(table["team"], table["year"])], index=table.index) & (table["player_id"] != pid)]
    g = t.groupby("player_id").agg(n=("year", "nunique"), name=("name", "last"), position=("position", "last")).reset_index()
    g["v"] = g["n"] + 3 * g["player_id"].isin(honors_ids)
    g = g[(g["n"] >= 2) | g["player_id"].isin(honors_ids)]
    return [{"id": r.player_id, "name": memories.nice(r.name), "position": r.position, "years": int(r.n)} for r in g.sort_values(["v", "n"], ascending=False).head(2).itertuples()]


def _coach_of(pid, table):
    """Le head coach avec qui il a passé le plus de saisons."""
    h = _load(HISTORY, HISTORY_COLS)
    mine = set(zip(table[table["player_id"] == pid]["team"], table[table["player_id"] == pid]["year"]))
    h = h[[(t, y) in mine for t, y in zip(h["team"], h["year"])]] if len(h) else h
    if not len(h):
        return None
    top = h.groupby("coach_id").agg(n=("year", "nunique"), name=("name", "last")).sort_values("n", ascending=False).iloc[0]
    return {"name": memories.nice(top["name"]), "years": int(top["n"])}


def tribute(person_id, year=None):
    """Tout ce que montre l'écran d'une personne : carrière, honneurs, surnom, souvenirs, ce qui suit."""
    from Coaches import coach_legends
    from Game import personas, show
    pid = str(person_id)
    f = _load(PATH, COLS)
    f = f[f["id"].astype(str) == pid]
    row = f.iloc[-1].to_dict() if len(f) else {}
    table, career = _tables()
    out = {"id": pid, "kind": row.get("kind", "player"), "name": memories.nice(row.get("name") or ""), "position": row.get("position", ""), "age": int(row["age"]) if row.get("age") == row.get("age") and row.get("age") else None,
           "team": row.get("team") if isinstance(row.get("team"), str) else "", "year": int(row["year"]) if row else year, "nickname": personas.nickname(pid) or coach_legends.nickname(pid), "memories": memories.of_person(pid),
           "stints": [], "honors": "", "line": "", "since": None, "seasons": 0, "next": "", "coach": None, "mates": [], "job": None}
    if out["kind"] == "coach":
        rec = _coach_record(pid)
        if rec:
            out.update(stints=[{"team": t, "years": _span(a, b)} for t, a, b in rec["stints"]], seasons=rec["years"], honors=f"{rec['titles']} title{'s' if rec['titles'] > 1 else ''}" if rec["titles"] else "", line=f"{rec['wins']} wins, {rec['losses']} losses")
        out["words"] = _coach_words(out, rec)
        return out
    rows = table[table["player_id"].astype(str) == pid] if len(table) else table
    if len(rows):
        c = career[career["player_id"].astype(str) == pid].iloc[0]
        s = _scores([pid], career).get(pid)
        out.update(name=memories.nice(c["name"]), position=c["position"], seasons=int(c["seasons"]), line=show.season_line(c), honors=", ".join(x for x in HOF.summary(s).split(", ") if not x.endswith("seasons")) if s else "",
                   stints=[{"team": t, "years": _span(a, b)} for t, a, b in _stints(rows)], team=out["team"] or rows.sort_values("year").iloc[-1]["team"])
        exp = int(row["exp"]) if row.get("exp") == row.get("exp") and row.get("exp") else 0
        if exp > out["seasons"] + 1:                                        # il jouait avant le début de la partie : ses statistiques ne disent pas tout
            out.update(seasons=exp, since=int(rows["year"].min()))
        g = HOF._history()
        honored = set(g[g["rank"] <= g["position"].map(HOF.ALLPRO_SLOTS).fillna(1)]["player_id"]) if len(g) else set()
        out.update(coach=_coach_of(pid, table), mates=_mates(pid, table, honored))
        last = int(rows["year"].max())
        if s and s["total"] >= HOF.MIN_SCORE * 0.6:
            out["next"] = f"He can be elected to the Hall of Fame from {last + HOF.WAIT_YEARS}."
    from FootballEngine import view2d
    out["job"] = _new_job(pid)
    out["figure"] = memories.safe(view2d.figure, _home(out), pid, out["position"]) if _home(out) else None        # portrait : sa figurine du match en 3D
    out["words"] = _words(out, rows)
    return out


def _new_job(pid):
    """Devenu coach ? {coach_id, position, équipe s'il en a déjà une}."""
    try:
        co = pd.read_csv("Coaches/coaches.csv")
    except OSError:
        return None
    if "former_player_id" not in co.columns:
        return None
    co = co[co["former_player_id"].astype(str) == pid]
    if co.empty:
        return None
    c = co.iloc[0]
    tc = pd.read_csv("Coaches/team_coaches.csv") if os.path.exists("Coaches/team_coaches.csv") else pd.DataFrame(columns=["Coach", "Team"])
    team = tc[tc["Coach"] == c["coach_id"]]["Team"]
    return {"coach_id": c["coach_id"], "position": c["position"], "team": team.iloc[0] if len(team) else None}


def _pick(options, *seed):
    from Game.special_skills import _u
    return options[int(_u("farewell", *seed) * len(options)) % len(options)]


def _words(t, rows):
    """Le mot d'adieu, tiré de ce qu'a été sa carrière."""
    from Game import personas
    pid, ids = t["id"], {x["id"] for x in ((personas.load().get(t["id"]) or {}).get("tags") or [])}
    state = (personas.load().get(pid) or {}).get("state")
    teams = list(dict.fromkeys(s["team"] for s in t["stints"]))
    if state in ("reformed", "settled"):
        return _pick(["\"Some of you gave up on me, and you had your reasons. Some of you didn't. I know every one of your names.\"", "\"I was given a second career. I tried to deserve it.\""], pid)
    if "ring" in t["honors"]:
        return _pick(["\"I'm leaving with a ring, two bad knees and nothing to complain about.\"", "\"People ask me about the trophy. I think about the bus ride home.\"", "\"We won it all once. Nobody can come and take that back.\""], pid)
    if len(teams) == 1 and t["seasons"] >= 5 and not t["since"]:
        return _pick([f"\"One locker, one jersey, {t['seasons']} seasons. I wouldn't change a day.\"", f"\"I came to the {teams[0]} as a kid. I'm leaving as one of theirs.\""], pid)
    if "comeback" in ids or "glass" in ids:
        return _pick(["\"My body has been asking for a while. Today I'm saying yes.\"", "\"I learned to walk again for this game. It was worth every step.\""], pid)
    if len(teams) >= 4:
        return _pick([f"\"{len(teams)} cities, {len(teams)} playbooks, one suitcase. Thank you for having me.\"", "\"I never unpacked everything. Now I will.\""], pid)
    return _pick(["\"The game doesn't owe me anything. I still owe it a few phone calls.\"", "\"I told my kids I'd be home for dinner. They laughed. We'll see.\"", "\"I kept thinking there would be one more season. There isn't, and that's all right.\"",
                  "\"I'll miss Sundays. I won't miss Mondays.\""], pid)


def _coach_words(t, rec):
    if rec and rec["titles"]:
        return _pick(["\"They'll put the trophy in a glass case. I'd rather keep the whistle.\"", "\"I was lucky with my players. I told them so every day, and they never believed me.\""], t["id"])
    return _pick(["\"I've drawn enough plays on enough napkins.\"", "\"Somebody younger can yell at the referees now.\""], t["id"])


def speech(t):
    """Discours d'intronisation : ce qu'il doit à ses coachs et à ses coéquipiers, puis le souvenir qui reste."""
    pid = t["id"]
    out = [_pick(["I had a speech. I read it again last night and threw it away, so here is the short one.", "They gave me eight minutes. I never needed eight minutes to finish anything on a field.", "I was told not to cry. I would like to see them try."], pid, "open")]
    if t["coach"]:
        n = t["coach"]["years"]
        out.append(_pick([f"{t['coach']['name']}, stand up. {'One season' if n == 1 else f'{n} seasons'} together, and you never once told me I was good. You told everybody else. They told me.",
                          f"Coach {t['coach']['name'].split()[-1]} gave me the playbook and said: learn it or leave it. I am still learning it."], pid, "coach"))
    if t["mates"]:
        a = t["mates"][0]["name"]
        out.append(f"{a}, half of this is yours. You can keep it on weekends." if len(t["mates"]) == 1 else f"{a} and {t['mates'][1]['name']}, half of this is yours. You can fight over it.")
    good = next((m for m in t["memories"] if m["side"] == "good"), None)
    bad = next((m for m in t["memories"] if m["side"] == "bad"), None)
    if good:
        out.append(f"People stop me in the street about {good['when'][0].lower() + good['when'][1:]}. {good['headline'].rstrip('.')}. I was there, and I still don't believe it.")
    if bad:
        out.append(f"They also stop me about {bad['when'][0].lower() + bad['when'][1:]}. That one, I believe.")
    if t["nickname"]:
        out.append(f"You called me {t['nickname']}. My mother never did, but she knew who you meant.")
    out.append(_pick([f"To the {_home(t)} fans: you were loud, and I heard you. Thank you.", "Now let the next one have the microphone. He has waited long enough.", "That's it. That's eight minutes. Good night."], pid, "close"))
    return out


def _home(t):
    """L'équipe de sa carrière : celle où il est resté le plus longtemps."""
    return max(t["stints"], key=lambda s: _length(s["years"]))["team"] if t["stints"] else t["team"]


def _length(years):
    a, _, b = years.partition("-")
    return int(b or a) - int(a) + 1


# ---------------------------------------------------------------- écrans
def view(save, year=None):
    """Départs de l'intersaison : pleins écrans, cartes d'adieu, liste."""
    f = _load(PATH, COLS)
    if f.empty or not save.get("team"):
        return {"year": None, "stars": [], "cards": [], "others": []}
    years = sorted((int(y) for y in f["year"].unique()), reverse=True)
    year = int(year) if year and int(year) in years else years[0]
    f = f[f["year"] == year].sort_values("score", ascending=False)
    f = f.assign(name=f["name"].map(memories.nice), note=f["note"].fillna(""), team=f["team"].fillna(""))
    brief = lambda g: g[["id", "kind", "name", "position", "age", "team", "note"]].to_dict("records")      # noqa: E731
    mine = save["team"]
    rest = f[f["tier"] == "list"]
    return {"year": year, "years": years, "stars": [tribute(p) for p in f[f["tier"] == "star"]["id"]], "cards": [{**tribute(p), "note": n} for p, n in zip(f[f["tier"] == "card"]["id"], f[f["tier"] == "card"]["note"])],
            "others": brief(pd.concat([rest[rest["team"] == mine], rest[rest["team"] != mine]])), "can_hire": _can_hire(save), "wishes": list(save.get("coach_wishes") or [])}


def ceremony(year):
    """Cérémonie du Hall of Fame : un écran par intronisé."""
    mem = HOF.members()
    mem = mem[mem["year"] == int(year)] if len(mem) else mem
    out = []
    for m in mem.sort_values("score", ascending=False).to_dict("records") if len(mem) else []:
        t = tribute(m["player_id"])
        out.append({**t, "name": memories.nice(m["name"]), "position": m["position"], "first_ballot": bool(m["first_ballot"]), "ballots": int(m["ballots"]), "honors": ", ".join(x for x in str(m["summary"]).split(", ") if not x.endswith("seasons")), "class": int(year), "speech": speech(t)})
    return out


def enabled(save):
    return bool(save.get("ceremonies", True))


def classes():
    """Promotions du Hall of Fame, de la plus récente à la plus ancienne."""
    mem = HOF.members()
    return sorted({int(y) for y in mem["year"]}, reverse=True) if len(mem) else []


def pending(save):
    """Écrans à montrer une fois : {"farewells": année, "hall_of_fame": année}. Vide s'il n'y a rien de neuf."""
    seen, out = save.get("screens_seen") or {}, {}
    if not save.get("team") or not enabled(save):
        return out
    f = _load(PATH, COLS)
    if len(f) and int(f["year"].max()) == int(save["year"]) and seen.get("farewells") != int(save["year"]) and (f[f["year"] == int(save["year"])]["tier"] != "list").any():
        out["farewells"] = int(save["year"])
    mem = HOF.members()
    if len(mem) and int(mem["year"].max()) == int(save["year"]) and save.get("phase") == "season_done" and seen.get("hall_of_fame") != int(save["year"]):
        out["hall_of_fame"] = int(save["year"])
    return out


def mark_seen(save, what):
    if what not in ("farewells", "hall_of_fame"):
        raise ValueError("Unknown screen.")
    save.setdefault("screens_seen", {})[what] = int(save["year"])
    write_save(save)
    return {"ok": True}


# ---------------------------------------------------------------- lui proposer un poste
def _can_hire(save):
    from Game import coach_hiring, modes
    return modes.recruits_staff(save) and coach_hiring.market_open(save)


def offer_job(save, coach_id):
    """Vous voulez cet ancien joueur dans votre staff : votre offre partira au tour de son poste, au salaire qu'il demande."""
    if not _can_hire(save):
        raise ValueError("The coach market is closed.")
    co = pd.read_csv("Coaches/coaches.csv")
    if coach_id not in set(co["coach_id"]):
        raise ValueError("Unknown coach.")
    wishes = save.setdefault("coach_wishes", [])
    if coach_id not in wishes:
        wishes.append(coach_id)
    write_save(save)
    return {"ok": True}


def place_wishes(save):
    """Au début d'un tour du marché des coachs : vos promesses de poste deviennent des offres, si le poste est libre."""
    from Game import coach_hiring as CH
    left = []
    for cid in save.pop("coach_wishes", None) or []:
        co = pd.read_csv("Coaches/coaches.csv").drop_duplicates("coach_id").set_index("coach_id")
        role = co.loc[cid, "position"] if cid in co.index else None
        if role is None:
            continue
        if role not in CH._round_roles(save):
            left.append(cid)
            continue
        ask = next((c["ask"] for c in CH.candidates(save, role, limit=9999)["players"] if c["coach_id"] == cid), None)
        name = memories.nice(co.loc[cid, "name"])
        try:
            if ask is None:
                raise ValueError("he has already found a job")
            r = CH.place_bid(save, role, cid, ask * 1.05, 2)
            if not r["accepted"]:
                raise ValueError(r["reason"])
        except ValueError as e:
            save.setdefault("notices", []).append({"year": int(save["year"]), "week": 0, "text": f"No offer went to {name} for your {role} coach job: {str(e)[0].lower() + str(e)[1:].rstrip('.')}."})
    if left:
        save["coach_wishes"] = left
