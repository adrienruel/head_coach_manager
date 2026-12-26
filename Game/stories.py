"""
Les histoires (Specs/spec_personnages_vivants.md, section 20) : une carrière racontée en chapitres, au fil de ce qui arrive vraiment au joueur.

Qui en a une : les prospects emblématiques (Draft/legends.py : fil, objet, personne qui compte, passé), et chaque année quelques joueurs ordinaires à qui il arrive quelque chose
(choix de fin de draft devenu star, retour de blessure, successeur d'une star, vétéran titré après quatre équipes).
Un chapitre = un fait calculé (jamais inventé) et une phrase de Game/story_texts.py. La fin dépend de la carrière : grande, bonne ou courte.
Le joueur de votre équipe vient aussi vous parler (Game/moments.py) ; il se souvient de vos réponses, et le dit à la fin.

Fichier : Players/stories.csv (repris dans les sauvegardes). Rien ne touche aux notes. Se désactive : save["stories"] = False (My Profile > Game version), ou MEMORIES=off en simulation.
"""
import contextlib
import json
import os

import pandas as pd

from Game import memories, tradeoffs
from Game.story_texts import ARCS, ENDING, SCENES, STAGES

PATH = "Players/stories.csv"
COLS = ["player_id", "open", "data"]
HURT_WEEKS = 6                              # blessure qui mérite un chapitre
STAR_GRADE, STAR_RANK = 83.0, {"QB": 6, "RB": 6, "TE": 6, "K": 3, "P": 3, "LS": 1}      # révélation : note et rang au poste (10 pour les autres)
STALL_SEASON, STALL_AGE = 3, 28             # panne : à partir de la 3e saison sans être titulaire
FALL_AGE, FALL_POINTS = 30, 5.0
BORN_YEAR, LATE_ROUND, HEIR_YEARS, WANDER_TEAMS = 3, 5, 2, 4      # histoires de joueurs ordinaires : au plus 3 par an
QUIET_WEEKS = 3                             # semaines entre deux chapitres d'un même joueur en saison (hors playoffs), et entre deux visites dans votre bureau
TRUST_MORALE = 4.0                          # moral au début de la saison, s'il vous fait confiance (ou plus du tout)
NEWS = {"breakout", "title", "crown", "hall"}
SHOWN = 12
PART = {"head": "Concussion", "torso": "Broken ribs", "arms": "Arm injury", "legs": "Leg injury", "knees": "Knee injury"}


def enabled(save):
    return memories.enabled(save or {}) and bool((save or {}).get("stories", True))


# ---------------------------------------------------------------- stockage
def load():
    """{player_id: histoire}."""
    if not os.path.exists(PATH):
        return {}
    df = pd.read_csv(PATH, dtype={"player_id": str, "data": str})
    return {r.player_id: json.loads(r.data) for r in df.itertuples()}


def _store(S):
    pd.DataFrame([[p, not d.get("end"), json.dumps(d, ensure_ascii=False)] for p, d in S.items()], columns=COLS).to_csv(PATH, index=False)


@contextlib.contextmanager
def edit():
    S = load()
    before = json.dumps(S, sort_keys=True)
    yield S
    if json.dumps(S, sort_keys=True) != before:
        _store(S)


# ---------------------------------------------------------------- écrire
def _short(text):
    """« his sister, who runs the clothing line » -> « his sister » ; « a volleyball » -> « the volleyball » : l'histoire l'a déjà présenté."""
    s = str(text).split(",")[0].strip()
    for a in ("a ", "an "):
        if s.startswith(a):
            return "the " + s[len(a):]
    return s


def _cap(s):
    return s[:1].upper() + s[1:]


def _nth(n):
    return f"{n}" + ("th" if 10 < n % 100 < 14 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th"))


def _last(name):
    return str(name).split(" ", 1)[-1]


def _fill(text, d, **more):
    t, w = _short(d.get("thread") or "his bag"), _short(d.get("witness") or "his mother")
    if d.get("other") and (w == d["other"] or d.get("kind") == "brother" and w.startswith("his brother")):
        w = "his mother"                                                         # le personnage lié joue ailleurs dans la ligue : il n'est ni en tribune ni à table
    words = {"last": _last(d["name"]), "t": t, "T": _cap(t), "w": w, "W": _cap(w), "team": d.get("team") or "team", "other": d.get("other") or "him", **more}
    for k, v in words.items():
        text = text.replace("{" + k + "}", str(v))
    return _cap(text)


def _u(*seed):
    from Game.special_skills import _u as u
    return u("story", *seed)


def _pick(S, stage, options, arc, *seed):
    """La phrase la moins vue dans la ligue pour ce chapitre (et ce fil, si elle lui est propre : `arc`) ; à égalité, au hasard."""
    if not options:
        return 0
    used = [c.get("k") for d in S.values() if arc in ("", d["arc"]) for c in d["chapters"] if c["stage"] == stage]
    return min(range(len(options)), key=lambda i: (used.count(i), _u(stage, i, *seed)))


def _chapter(S, save, pid, stage, fact, week=None, lines=None, title=None, **more):
    """Ajoute un chapitre à l'histoire de `pid`. `lines` : phrases propres au fil ; sinon celles du chapitre commun."""
    d = S[pid]
    titles, common = STAGES[stage]
    options = lines if lines else common
    k = _pick(S, stage, options, d["arc"] if lines else "", pid)
    week = int(save.get("week") or 0) if week is None else int(week)
    c = {"year": int(save["year"]), "week": week, "stage": stage, "team": d.get("team") or "", "title": title or titles[int(_u(stage, pid) * len(titles)) % len(titles)],
         "fact": fact, "text": _fill(options[k], d, **more) if options else "", "k": k}
    d["chapters"].append(c)
    if save.get("team") and c["team"] == save["team"] and stage not in ("arrive", "bench"):
        save.setdefault("notices", []).append({"year": c["year"], "week": week if week < 99 else int(save.get("week") or 0), "text": f"{d['name']}, {c['title'][0].lower()}{c['title'][1:]}. {c['fact']} {c['text']}"})
    if stage in NEWS and (d.get("legend") or c["team"] == save.get("team")) or stage == "end" and d["end"] != "short":
        from Game import news
        memories.safe(news.enqueue, save, "storyline", f"{pid}-{stage}", ctx={"player_id": pid, "chapter": len(d["chapters"]) - 1, "story": d})
    return c


def _arc(d, key):
    return ARCS[d["arc"]].get(key) or []


def _new(pid, name, position, arc, team, thread, witness, past, legend="", other="", other_id="", kind="", hook=""):
    return {"name": name, "position": position, "arc": arc, "team": team, "thread": thread, "witness": witness, "hook": hook, "past": past, "legend": legend, "other": other, "other_id": other_id, "kind": kind,
            "chapters": [], "trust": 0, "said": [], "seasons": 0, "starts": 0, "peak": 0.0, "stars": 0, "rings": 0, "met": 0, "flags": [], "turn": "", "end": ""}


def _from_card(pid, card, team):
    from Draft import legends
    kind, _, other = str(card["link"]).partition(":")
    o = legends.cards().loc[other] if other in legends.cards().index else None
    d = _new(pid, f"{card['first']} {card['last']}", card["position"], card["arc"] if card["arc"] in ARCS else "grind", team, card["thread"], card["witness"], card["story"], legend=card["legend_id"], hook=card["hook"],
             other=f"{o['first']} {o['last']}" if o is not None else "", kind=kind)
    if o is not None:
        s = legends.seen()
        hit = s[s["legend_id"] == other]["player_id"].dropna()
        d["other_id"] = str(hit.iloc[-1]) if len(hit) else ""
    return d


# ---------------------------------------------------------------- draft et début de saison
def on_draft(save):
    """Le jour où son nom est appelé."""
    if not enabled(save) or (save.get("draft") or {}).get("initial"):
        return
    from Draft import legends
    with edit() as S:
        for p in (save.get("draft") or {}).get("picks", []):
            pid = str(p["player_id"])
            card = legends.card_of(pid)
            if card is None:
                continue
            S[pid] = d = _from_card(pid, card, p["team"])
            r, n = int(p["round"]), int(p["pick"])
            stage = "high" if r == 1 else "mid" if r <= 3 else "low"
            fact = f"The {p['team']} take him with the first pick of the draft." if n == 1 else f"The {p['team']} take him in round {r}, with pick number {n}."
            _chapter(S, save, pid, stage, fact, 0, _arc(d, stage))


def _teams():
    from Game.personas import _teams as t
    return {str(p): v for p, v in t().items()}


def _moves(S, save, week):
    """Changements d'équipe depuis la dernière fois, et retrouvailles avec le personnage lié."""
    now = _teams()
    for pid, d in S.items():
        team = now.get(pid)
        if d["end"] or not team or team == d["team"]:
            continue
        old, d["team"] = d["team"], team
        n = d.pop("here", 0)
        if not old:
            continue
        stay = f" after {n} season{'s' if n > 1 else ''}" if n else ""
        _chapter(S, save, pid, "moved", f"He leaves the {old}{stay}, and joins the {team}.", week)
        if team == save.get("team"):
            d["turn"] = "moved"
    for pid, d in S.items():
        o = d["other_id"]
        if d["end"] or not o or "together" in d["flags"] or now.get(o) is None or now.get(o) != d["team"] or now.get(pid) != d["team"]:
            continue
        d["flags"].append("together")
        _chapter(S, save, pid, "together", f"He and {d['other']} are now both with the {d['team']}.", week)
    return now


def on_season_start(save):
    """Non-draftés, parties commencées avant les histoires, départs de l'intersaison, joueurs sortis de la ligue ; et la confiance gagnée avec le temps."""
    if not enabled(save):
        return
    from Draft import legends
    from Game.special_skills import _add_morale
    year, seen = int(save["year"]), legends.seen().dropna(subset=["player_id"])
    alive = set(pd.read_csv("Players/all_players_ratings.csv", usecols=["player_id"])["player_id"].astype(str))
    with edit() as S:
        now = _teams()
        for r in seen.itertuples():
            pid = str(r.player_id)
            if pid in S or pid not in now or r.legend_id not in legends.cards().index:
                continue
            S[pid] = d = _from_card(pid, legends.cards().loc[r.legend_id], now[pid])
            if int(r.draft_year) >= year - 1:
                _chapter(S, save, pid, "low", f"Nobody called his name in the draft. The {now[pid]} signed him afterwards.", 0, _arc(d, "low"))
            else:
                d["seasons"] = year - int(r.draft_year)
                _chapter(S, save, pid, "arrive", f"Drafted in {int(r.draft_year)}, he plays for the {now[pid]}.", 0)
        for d in S.values():                                                     # le personnage lié est arrivé dans la ligue après lui
            if d["legend"] and d["other"] and not d["other_id"]:
                key = str(legends.cards().loc[d["legend"], "link"]).partition(":")[2] if d["legend"] in legends.cards().index else ""
                hit = seen[seen["legend_id"] == key]
                d["other_id"] = str(hit.iloc[-1]["player_id"]) if len(hit) else ""
        _moves(S, save, 0)
        for pid in [p for p, d in S.items() if not d["end"] and p not in alive]:
            _close(S, save, pid, "He has left the league, without a farewell game.")
        lift = {p: TRUST_MORALE * (1 if d["trust"] > 0 else -1) for p, d in S.items() if not d["end"] and d["team"] == save.get("team") and abs(d["trust"]) >= 2 and d["said"]}
    if lift:
        _add_morale(lift)


# ---------------------------------------------------------------- semaine
def _calm(d, save, week):
    """Pas deux chapitres coup sur coup."""
    c = d["chapters"][-1] if d["chapters"] else None
    return c is None or c["year"] != int(save["year"]) or week - c["week"] >= QUIET_WEEKS


def on_week(save, week, players, injuries, rows, playoffs=False):
    """Après les matchs : blessure, retour, face à face, grande soirée. `rows` : résultats de la semaine (Home, Away, Home_Score, Away_Score)."""
    if not enabled(save):
        return
    year = int(save["year"])
    with edit() as S:
        if not S:
            return
        now = _moves(S, save, week)
        out = {}
        if os.path.exists("Players/player_status.csv"):
            st = pd.read_csv("Players/player_status.csv", usecols=lambda c: c in ("player_id", "injured_weeks"), dtype={"player_id": str})
            out = dict(zip(st["player_id"], st["injured_weeks"].fillna(0)))
        hurt = {str(i["player_id"]): i for i in injuries if int(i.get("weeks") or 0) >= HURT_WEEKS}
        log = [m for m in memories.load() if m["year"] == year and m["week"] == int(week) and m["kind"] in ("playoff", "game", "monday", "trick")]
        score = {}
        for r in rows.itertuples():
            hs, as_ = int(r.Home_Score), int(r.Away_Score)
            score[r.Home], score[r.Away] = (r.Away, hs, as_), (r.Home, as_, hs)
        for pid, d in S.items():
            if d["end"] or pid not in now:
                continue
            if pid in hurt:
                n = int(hurt[pid]["weeks"])
                d["out"] = n
                if d.get("hurt_year") != year:                                     # un seul chapitre de blessure par saison
                    d["hurt_year"] = year
                    where = PART.get(hurt[pid].get("part"), "Injury")
                    _chapter(S, save, pid, "hurt", f"{where}. Out for about {n} weeks.", week)
                    if d["team"] == save.get("team"):
                        d["turn"] = "hurt"
                continue
            if d.get("out") and not out.get(pid):
                n = d.pop("out")
                if d["team"] in score and "back" not in d["flags"]:
                    d["flags"].append("back")
                    foe, us, them = score[d["team"]]
                    _chapter(S, save, pid, "back", f"First game back after {n} weeks out: {d['team']} {us}, {foe} {them}.", week)
                    continue
            mine = next((m for m in log if any(str(p["id"]) == pid for p in m["people"])), None)
            if mine is not None and (playoffs or _calm(d, save, week)):
                me = next(p for p in mine["people"] if str(p["id"]) == pid)
                _chapter(S, save, pid, "bad" if me["side"] == "bad" else "night", f"{me['text'] or mine['headline']}. {mine['detail']}", week)
                continue
            _face(S, save, pid, d, now, score, out, week, playoffs)


def _face(S, save, pid, d, now, score, out, week, playoffs):
    """Il joue contre son rival, son frère ou son ancien coéquipier : la première fois, puis seulement en playoffs."""
    o = d["other_id"]
    if not o or now.get(o) is None or d["team"] not in score or score[d["team"]][0] != now[o] or out.get(o) or out.get(pid) or d["met"] and not playoffs:
        return
    foe, us, them = score[d["team"]]
    d["met"] += 1
    stage = "pair" if d["kind"] != "rival" else "duel_won" if us > them else "duel_lost"
    again = "in the playoffs" if playoffs else "for the first time in this league"
    _chapter(S, save, pid, stage, f"He plays against {d['other']} {again}: {d['team']} {us}, {foe} {them}.", week, title="January, face to face" if playoffs and d["kind"] == "rival" else None)


# ---------------------------------------------------------------- fin de saison
def _season_rows(year):
    from Game import hall_of_fame as HOF
    g = HOF._history()
    if not len(g):
        return g, {}
    g = g[g["year"] == year].assign(player_id=lambda x: x["player_id"].astype(str)).drop_duplicates("player_id").set_index("player_id")
    bowl = HOF.pro_bowl_mask(g.reset_index())
    return g, dict(zip(g.index, bowl.values))


def on_season_end(save, awards=None, champion=None):
    """Ce que cette saison a changé, une fois les honneurs connus : deux chapitres au plus par joueur."""
    if not enabled(save):
        return
    year = int(save["year"])
    g, bowl = _season_rows(year)
    if not len(g):
        return
    from Game import hall_of_fame as HOF
    ages = pd.read_csv("Players/all_players_ratings.csv", usecols=["player_id", "age", "exp", "name", "position"], dtype={"player_id": str}).drop_duplicates("player_id").set_index("player_id")
    won = {}
    for title, w in (awards or {}).items():
        if isinstance(w, dict) and w.get("player_id"):
            won.setdefault(str(w["player_id"]), []).append(title)
    with edit() as S:
        now = _teams()
        for pid, d in list(S.items()):
            if d["end"] or pid not in now:
                continue
            row = g.loc[pid] if pid in g.index else None
            starter = bool(row is not None and row["starter"])
            grade, rank = (float(row["grade"]), int(row["rank"])) if row is not None else (0.0, 999)
            allpro = rank <= HOF.ALLPRO_SLOTS.get(d["position"], 1)
            d["seasons"] += 1
            d["here"] = d.get("here", 0) + 1
            d["starts"] += starter
            d["stars"] += allpro
            found, team = [], d["team"]
            if champion and team == champion:
                d["rings"] += 1
                found.append(("title", f"The {team} win the Super Bowl.", _arc(d, "title")) if d["rings"] == 1 else
                             ("title", f"The {team} win the Super Bowl again. It is his {_nth(d['rings'])} ring.", ["The first one was for {w}, he says. This one is for him.", "He knew where to stand this time, and he let somebody else have the place."]))
            if won.get(pid) and "crown" not in d["flags"]:
                d["flags"].append("crown")
                found.append(("crown", f"{' and '.join(won[pid][:2])}, {year}.", None))
            elif allpro and "crown" not in d["flags"] and "breakout" in d["flags"]:
                d["flags"].append("crown")
                found.append(("crown", f"All-Pro in {year}, for the first time.", None))
            if "breakout" not in d["flags"] and starter and (grade >= STAR_GRADE and rank <= STAR_RANK.get(d["position"], 10) or bowl.get(pid) and rank <= 2 * STAR_RANK.get(d["position"], 10)):
                d["flags"].append("breakout")
                _turn(d, save, "breakout")
                found.append(("breakout", f"{'All-Pro' if allpro else 'One of the best in the league at his position'} in his {_nth(d['seasons'])} season, with the {team}.", _arc(d, "breakout")))
            age = int(ages.loc[pid, "age"]) if pid in ages.index else 25
            if "breakout" in d["flags"] and "fall" not in d["flags"] and age >= FALL_AGE and d["peak"] - grade >= FALL_POINTS:
                d["flags"].append("fall")
                found.append(("fall", f"He is {age}, and " + ("he has lost his place." if not starter else "the numbers have started to say so."), None))
            if d["seasons"] == 1 and "breakout" not in d["flags"]:
                found.append(("rookie", f"A starter for the {team} in his first season.", None) if starter else ("bench", f"First season with the {team}, behind other players.", None))
            elif not {"breakout", "stall"} & set(d["flags"]) and d["seasons"] >= STALL_SEASON and not starter and age <= STALL_AGE:
                d["flags"].append("stall")
                _turn(d, save, "stall")
                found.append(("stall", f"After {d['seasons']} seasons, he is still not a starter for the {team}.", _arc(d, "stall")))
            d["peak"] = max(d["peak"], grade)
            for stage, fact, lines in found[:2]:
                _chapter(S, save, pid, stage, fact, 99, lines)
        for r in HOF.members().itertuples():
            pid = str(r.player_id)
            if pid in S and S[pid]["end"] and "hall" not in S[pid]["flags"]:
                S[pid]["flags"].append("hall")
                S[pid]["end"] = "great"
                _chapter(S, save, pid, "hall", f"Elected to the Hall of Fame, class of {int(r.year)}.", 99)
        memories.safe(_born, S, save, g, ages, champion)


def _turn(d, save, what):
    if d["team"] == save.get("team") and f"talk_{what}" not in d["flags"]:
        d["turn"] = what


def _born(S, save, g, ages, champion):
    """Les histoires qui commencent sans prévenir, chez des joueurs que personne n'avait annoncés."""
    from Game import career_stats, personas
    year, found = int(save["year"]), []
    stars = g[g["starter"].astype(bool) & (g["grade"] >= STAR_GRADE) & (g["rank"] <= g["position"].map(STAR_RANK).fillna(10))]
    drafted = {str(w["key"]): (w["team"], w["data"]) for w in memories._watch() if w["kind"] == "draft"}
    left = {}
    if os.path.exists("Players/farewells.csv"):
        f = pd.read_csv("Players/farewells.csv", dtype={"id": str})
        for r in f[(f["kind"] == "player") & f["tier"].isin(["star", "card"]) & (f["year"] > year - HEIR_YEARS)].itertuples():
            left[r.team, r.position] = memories.nice(r.name)
    t = career_stats.season_table()
    clubs = t.groupby(t["player_id"].astype(str))["team"].nunique() if len(t) else {}
    log = personas.load()
    for r in stars.itertuples():
        pid = str(r.Index)
        if pid in S or pid not in ages.index or r.position in memories.MINOR:
            continue
        name, age = memories.nice(ages.loc[pid, "name"]), int(ages.loc[pid, "age"])
        back = next((x for x in (log.get(pid) or {}).get("tags", []) if x["id"] == "comeback" and x["year"] == year), None)
        n = int(clubs.get(pid, 1)) if len(clubs) else 1
        if back:
            found.append((3, r, _new(pid, name, r.position, "glass", r.team, "the brace from that winter", "his physiotherapist", f"{back['why']}. In between there was a room with a mat, a clock and a man who counted to ten all day. Two of his doctors had begun to speak about him in the past tense.")))
        elif champion == r.team and n >= WANDER_TEAMS and age >= FALL_AGE:
            found.append((3, r, _new(pid, name, r.position, "home", r.team, "the suitcase that he never unpacks", "his wife", f"{n} teams, and a house in none of those cities. He has been traded, released and forgotten on a list, and he has a key to nothing. He says that he knows every airport by its coffee.")))
        elif pid in drafted and int(drafted[pid][1]["round"]) >= LATE_ROUND:
            team, w = drafted[pid]
            how = ["He was painting a fence when the phone rang, and he finished the fence first.", "He had gone to bed. His mother took the call, and wrote the name of the team on her hand.", "He had already bought the shoes for an interview at a bank.",
                   "His college had planned nothing, and the janitor opened the gym for eleven people."]
            found.append((2, r, _new(pid, name, r.position, "doubted", r.team, "the list of the men who went before him", "his college coach", f"The {team} took him in round {w['round']}, with pick number {w['pick']}. " + how[int(_u("late", pid) * len(how)) % len(how)])))
        elif (r.team, r.position) in left:
            who = left[r.team, r.position]
            found.append((2, r, _new(pid, name, r.position, "heir", r.team, "the old name plate", "the equipment manager", f"{who} had played there for so long that people gave directions by his locker. When he retired, somebody had to stand in that place on the first Sunday. The stadium was polite about it.", other=who)))
    found.sort(key=lambda x: (x[1].team != save.get("team"), -x[0], int(x[1].rank)))
    for _, r, d in found[:BORN_YEAR]:
        pid = str(r.Index)
        S[pid] = d
        d.update(seasons=1, starts=1, peak=float(r.grade), flags=["breakout"])
        if champion == r.team and d["arc"] == "home":
            d["rings"] = 1
            _chapter(S, save, pid, "title", f"The {r.team} win the Super Bowl, and it is his first ring.", 99, _arc(d, "title"))
        else:
            _chapter(S, save, pid, "breakout", f"One of the best in the league at his position in {year}, with the {r.team}.", 99, _arc(d, "breakout"))


# ---------------------------------------------------------------- la dernière page
def _verdict(d):
    if d["stars"] >= 3 or d["stars"] >= 1 and d["rings"] or "crown" in d["flags"] and d["starts"] >= 6:
        return "great"
    return "good" if "breakout" in d["flags"] or d["starts"] >= 5 else "short"


def _close(S, save, pid, fact):
    d = S[pid]
    d["end"] = _verdict(d)
    c = _chapter(S, save, pid, "end", fact, 0, _arc(d, d["end"]))
    kept = [s for s in d["said"] if s["trust"] > 0] or d["said"]
    if kept:
        s = kept[-1]
        c["you"] = f"{s['text']} " + ("He told that story on his last day." if s["trust"] > 0 else "He brought it up on his last day, and he was smiling, almost.")
    return c


def on_offseason(save):
    """Retraites de l'intersaison (Game/farewell.py) : chaque histoire ouverte trouve sa fin."""
    if not enabled(save) or not os.path.exists("Players/farewells.csv"):
        return
    f = pd.read_csv("Players/farewells.csv", dtype={"id": str})
    with edit() as S:
        for r in f[(f["year"] == int(save["year"])) & (f["kind"] == "player")].to_dict("records"):
            pid = r["id"]
            if pid not in S or S[pid]["end"]:
                continue
            d = S[pid]
            ring = f" and {d['rings']} ring{'s' if d['rings'] > 1 else ''}" if d["rings"] else ""
            _close(S, save, pid, f"He retires at {int(r['age'])}, after {max(1, d['seasons'])} season{'s' if d['seasons'] > 1 else ''}{ring}.")


# ---------------------------------------------------------------- il vient vous parler
def _scene(save, pid, d, key):
    place, text, options, (calm, shrug) = SCENES[key]
    opts = []
    for tone, say, fx, line, trust, kept in options:
        real = {k: v for k, v in fx.items() if k != "player"}
        real["players"] = {pid: fx.get("player", 0.0)}
        real["story"] = {"id": pid, "trust": trust, "text": _fill(kept, d)}
        opts.append({"tone": tone, "text": _fill(say, d), "fx": real, "line": _fill(line, d), "hints": tradeoffs.hints(tone, fx, _last(d["name"]))})
    opts.append({"tone": tradeoffs.NEUTRAL, "text": _fill(calm, d), "fx": {}, "line": _fill(shrug, d), "hints": tradeoffs.hints(tradeoffs.NEUTRAL, {})})
    return {"id": f"story-{pid}-{key}", "kind": "story", "title": f"{d['name']}: {ARCS[d['arc']]['label'].lower()}", "place": place, "until": "week", "steps": [{"by": "", "text": _fill(text, d), "options": opts}]}


def talk(save, week):
    """Une visite dans votre bureau, de temps en temps : un tournant récent d'abord, sinon le fil de son histoire."""
    from Game import delegation, moments, special_skills
    if not enabled(save) or not special_skills.roles(save) or delegation.is_delegated(save, "media"):
        return False
    last = save.get("story_talk") or [0, 0]
    if last[0] == int(save["year"]) and int(week) - last[1] < QUIET_WEEKS:
        return False
    with edit() as S:
        mine = [(p, d) for p, d in S.items() if not d["end"] and d["team"] == save.get("team")]
        turns = [(p, d, f"turn_{d['turn']}") for p, d in mine if d["turn"] and f"talk_{d['turn']}" not in d["flags"] and not (d["turn"] == "hurt" and not d.get("out"))]
        first = [(p, d, d["arc"]) for p, d in mine if "talk" not in d["flags"] and int(week) >= 3 and (d["arc"] not in ("duel", "bond", "heir") or d["other"]) and not d.get("out")]
        for pid, d, key in sorted(turns, key=lambda x: _u("turn", week, x[0])) + sorted(first, key=lambda x: (len(x[1]["said"]), _u("talk", week, x[0]))):
            if not moments.push(save, _scene(save, pid, d, key)):
                continue
            d["flags"].append(f"talk_{d['turn']}" if key.startswith("turn_") else "talk")
            if key.startswith("turn_"):
                d["turn"] = ""
            save["story_talk"] = [int(save["year"]), int(week)]
            return True
    return False


def heard(save, id, trust, text):
    """Votre réponse (Game/moments.apply) : il s'en souviendra."""
    with edit() as S:
        d = S.get(str(id))
        if d is None:
            return
        d["trust"] = max(-3, min(3, d["trust"] + int(trust)))
        d["said"] = (d["said"] + [{"year": int(save["year"]), "week": int(save.get("week") or 0), "team": save.get("team"), "trust": int(trust), "text": text}])[-6:]


# ---------------------------------------------------------------- lecture
def when(c):
    if not c["week"]:
        return f"{c['year']} offseason"
    return f"End of the {c['year']} season" if c["week"] == 99 else f"Week {c['week']}, {c['year']}" if c["week"] <= 18 else f"{c['year']} playoffs"


def _view(pid, d, n=SHOWN):
    a = ARCS[d["arc"]]
    return {"player_id": pid, "name": d["name"], "position": d["position"], "team": d["team"], "label": a["label"], "ask": _fill(a["ask"], d), "hook": d.get("hook", ""), "past": d["past"], "ended": bool(d["end"]), "ending": ENDING.get(d["end"], ""),
            "chapters": [{**{k: c.get(k, "") for k in ("title", "fact", "text", "team", "stage", "you")}, "when": when(c)} for c in d["chapters"][-n:]], "more": max(0, len(d["chapters"]) - n),
            "said": [{"year": s["year"], "text": s["text"], "good": s["trust"] > 0} for s in d["said"]], "trust": "He trusts you" if d["trust"] >= 2 else "He is careful with you" if d["trust"] <= -2 else ""}


def of(save, pid):
    """L'histoire d'un joueur pour sa fiche ; None s'il n'en a pas (encore)."""
    d = load().get(str(pid)) if enabled(save) else None
    return _view(str(pid), d) if d else None


def view(save):
    """L'écran Stories : celles de votre équipe, celles de la ligue (dernier chapitre d'abord), et les livres refermés."""
    if not enabled(save):
        return {"enabled": False, "mine": [], "league": [], "closed": []}
    stamp = lambda d: (d["chapters"][-1]["year"], d["chapters"][-1]["week"]) if d["chapters"] else (0, 0)      # noqa: E731
    S = sorted(load().items(), key=lambda x: stamp(x[1]), reverse=True)
    team = save.get("team")
    return {"enabled": True, "mine": [_view(p, d) for p, d in S if not d["end"] and d["team"] == team], "league": [_view(p, d, 3) for p, d in S if not d["end"] and d["team"] != team][:40],
            "closed": [_view(p, d, 1) for p, d in S if d["end"]][:40]}


def of_the_week(save, year, week):
    """Le chapitre de la semaine pour The Weekly Report, le vôtre d'abord ; None s'il ne s'est rien passé."""
    if not enabled(save):
        return None
    weight = {"title": 9, "hurt": 6, "back": 7, "duel_won": 6, "duel_lost": 5, "pair": 6, "night": 5, "bad": 4, "moved": 4, "together": 7}
    best = [(weight.get(c["stage"], 0) + 2 * (c["team"] == save.get("team")) + bool(d["legend"]), p, d, c) for p, d in load().items() for c in d["chapters"] if c["year"] == int(year) and c["week"] == int(week)]
    if not best:
        return None
    _, pid, d, c = max(best, key=lambda x: (x[0], _u(x[1], week)))
    return {"player_id": pid, "name": d["name"], "position": d["position"], "team": c["team"] or d["team"], "label": ARCS[d["arc"]]["label"], "ask": _fill(ARCS[d["arc"]]["ask"], d), "past": " ".join(x for x in (d.get("hook"), d["past"]) if x), "chapter": {**c, "when": when(c)}, "number": len(d["chapters"])}
