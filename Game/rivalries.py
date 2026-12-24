"""
Rivalités entre head coachs (Specs/spec_personnages_vivants.md, section 12). Elles suivent les personnes, pas les équipes : la vôtre vous suit si vous changez de club.

Une rivalité est une chaleur de 0 à 100 qui monte à chaque épisode et retombe d'une saison à l'autre. Trois niveaux publics : tension, rivalité, ennemi juré.
  Épisodes   élimination en playoffs, matchs de division serrés, ancien adjoint devenu head coach, assistant débauché, humiliation, pique ou hommage devant la presse
  Vitesse    le tempérament des deux hommes (Coaches/coach_legends.py) ; MAX_RIVALS rivalités et un ennemi juré par coach, au plus
  Effets     affiche plus attirante pour le prime time, moral plus sensible au résultat, patience du propriétaire (votre équipe), questions de la presse. Rien sur le terrain.

Fichiers (repris dans les presets) : Coaches/rivalries.csv, Coaches/coach_meetings.csv (tous les matchs entre head coachs, pour le bilan), Coaches/staff_history.csv (staff de chaque saison,
pour reconnaître un ancien adjoint). Se désactive : save["rivalries"] = False (Season > Settings), ou RIVALRIES=off.
"""
import json
import os

import pandas as pd

from Coaches import coach_legends
from Game import hall_of_fame as HOF, memories
from Game.special_skills import _u

PATH, MEETINGS, STAFF = "Coaches/rivalries.csv", "Coaches/coach_meetings.csv", "Coaches/staff_history.csv"
COLS = ["a", "b", "name_a", "name_b", "heat", "peak", "since", "last", "episodes"]
MEETING_COLS = ["year", "week", "game_id", "home", "away", "home_coach", "away_coach", "home_score", "away_score", "round"]
STAFF_COLS = ["year", "team", "position", "coach"]
LEVELS = [(80, "Sworn enemies"), (50, "Rivalry"), (25, "Tension")]             # chaleur minimale de chaque niveau, du plus fort au plus faible
MAX_RIVALS, MAX_TENSE = 2, 3                            # par coach : rivalités (niveau 2 et plus), et en tout ; un seul ennemi juré
COOL, COLD = 0.86, 0.55                                 # d'une saison à l'autre : avec un épisode dans l'année, sans
GONE = 8.0                                              # sous cette chaleur, elle s'oublie
KEEP = 8                                                # épisodes gardés
CLOSE = 8
PLAYOFF = {"WC": (24, "wild card round"), "DR": (28, "divisional round"), "CC": (34, "conference championship"), "SB": (42, "Super Bowl")}
AGAIN, ROUT, ROUT_MARGIN = 22, 9, 31                    # éliminé une nouvelle fois par le même homme ; humiliation
DIVISION = {3: 9, 8: 6}                                 # match de division : écart maximal -> chaleur
TITLE_WEEK, TITLE = 15, 9                               # fin de saison entre deux équipes de tête d'une même division
PUPIL, PUPIL_WINS, STOLEN, LINK, BURNED = 29, 10, 11, 32, 16        # ancien adjoint, l'élève bat le maître, assistant débauché, vieux rivaux emblématiques
JAB, RESPECT, AI_JAB = 13, -11, 8                       # devant la presse
JAB_FROM, JAB_ODDS = 62.0, 0.40                         # un coach de ce tempérament chambre parfois son rival avant le match
MORALE = {0: 1.0, 1: 1.12, 2: 1.28, 3: 1.45}            # poids du résultat sur le moral des joueurs
OWNER_WIN, OWNER_LOSS, OWNER_MAX = 1.5, -2.0, 5.0       # patience du propriétaire par match contre un rival (double en playoffs)
JUNIOR = ("OC", "DC", "ST")
AI_QUOTES = ["We know exactly what they are going to do. We always have.", "I have nothing to prove to him. The standings do that for me.", "He talks a lot during the week. Sunday is a different day.",
             "Good coach. Better talker.", "I hope he brings his best team. I would hate for him to have an excuse."]


def enabled(save=None):
    return os.environ.get("RIVALRIES", "").lower() != "off" and bool((save or {}).get("rivalries", True))


def level(heat):
    return next((3 - i for i, (floor, _) in enumerate(LEVELS) if float(heat) >= floor), 0)


def label(lv):
    return LEVELS[3 - lv][1] if lv else ""


# ---------------------------------------------------------------- stockage
def load():
    d = HOF._read(PATH, COLS)
    return [{**r, "heat": float(r["heat"]), "peak": int(r["peak"]), "since": int(r["since"]), "last": int(r["last"]), "episodes": json.loads(r["episodes"])} for r in d.to_dict("records")]


def _store(rows):
    pd.DataFrame([{**r, "heat": round(r["heat"], 1), "episodes": json.dumps(r["episodes"], ensure_ascii=False)} for r in rows], columns=COLS).to_csv(PATH, index=False)


def find(rows, a, b):
    k = tuple(sorted((str(a), str(b))))
    return next((r for r in rows if (r["a"], r["b"]) == k), None)


def coaches():
    """{équipe: {"id", "name"}} des head coachs en poste."""
    return {t: d["HC"] for t, d in memories.staff().items() if d.get("HC")}


def meetings():
    return HOF._read(MEETINGS, MEETING_COLS)


def human(name):
    """« BELLANDI  Rocco » ou « DOE Sam » -> prénom puis nom ; un nom déjà lisible reste tel quel."""
    first = str(name).split()[0] if str(name).split() else ""
    return memories.nice(name) if len(first) > 1 and first.isupper() else str(name)


def history(a, b, games=None):
    """Tous les matchs entre ces deux hommes, du plus récent au plus ancien, quelles que soient leurs équipes. `won` : l'identifiant du vainqueur, ou None."""
    m = meetings() if games is None else games
    if m.empty:
        return []
    a, b = str(a), str(b)
    h, v = m["home_coach"].astype(str), m["away_coach"].astype(str)
    out = []
    for r in m[(h == a) & (v == b) | (h == b) & (v == a)].iloc[::-1].itertuples():
        d = int(r.home_score) - int(r.away_score)
        out.append({"year": int(r.year), "week": int(r.week), "round": r.round if isinstance(r.round, str) else "", "home": r.home, "away": r.away, "home_score": int(r.home_score), "away_score": int(r.away_score),
                    "won": None if d == 0 else str(r.home_coach if d > 0 else r.away_coach), "margin": abs(d)})
    return out


def tally(a, games):
    w = sum(g["won"] == str(a) for g in games)
    return w, sum(g["won"] not in (None, str(a)) for g in games), sum(g["won"] is None for g in games)


# ---------------------------------------------------------------- la chaleur
def _pace(a, b):
    """Deux hommes placides s'échauffent moins vite que deux soupe au lait (0,7 à 1,35)."""
    return 0.7 + 0.65 * (coach_legends.temperament(a) + coach_legends.temperament(b)) / 200.0


def _room(rows, r, heat):
    """Une rivalité reste rare : au-delà de MAX_RIVALS par coach, on en reste au niveau d'en dessous ; un seul ennemi juré."""
    for floor, most in ((LEVELS[0][0], 1), (LEVELS[1][0], MAX_RIVALS), (LEVELS[2][0], MAX_TENSE)):
        if heat >= floor > r["heat"] and any(sum(x is not r and x["heat"] >= floor and p in (x["a"], x["b"]) for x in rows) >= most for p in (r["a"], r["b"])):
            heat = floor - 0.1
    return min(100.0, max(0.0, heat))


def heat_up(save, rows, a, b, points, text, kind, week=0, new=True):
    """Ajoute un épisode entre `a` et `b` ({"id", "name"}). `new` : peut faire naître une rivalité. Retourne le nouveau niveau s'il vient de monter, sinon 0."""
    if str(a["id"]) == str(b["id"]):
        return 0
    r = find(rows, a["id"], b["id"])
    year = int(save["year"])
    if r is None:
        if not new or points <= 0:
            return 0
        x, y = sorted((a, b), key=lambda c: str(c["id"]))
        r = {"a": str(x["id"]), "b": str(y["id"]), "name_a": human(x["name"]), "name_b": human(y["name"]),
             "heat": 0.0, "peak": 0, "since": year, "last": year, "episodes": []}
        rows.append(r)
    before = level(r["heat"])
    r["heat"] = _room(rows, r, r["heat"] + (points * _pace(r["a"], r["b"]) if points > 0 else points))
    r["last"] = year
    r["episodes"] = (r["episodes"] + [{"year": year, "week": int(week), "kind": kind, "text": text, "hot": points > 0}])[-KEEP:]
    now = level(r["heat"])
    r["peak"] = max(r["peak"], now)
    return now if now > before else 0


def _tell(save, r, lv):
    """Une rivalité monte d'un niveau : on vous prévient si elle vous concerne, la presse parle des plus chaudes."""
    people = coaches()
    mine = (people.get(save.get("team")) or {}).get("id")
    involved = str(mine) in (r["a"], r["b"])
    if involved:
        other = r["name_b"] if r["a"] == str(mine) else r["name_a"]
        text = {1: f"Something is building between your head coach and {other}.", 2: f"It is a rivalry now: your head coach and {other}.", 3: f"Sworn enemies. Your head coach and {other} will never forgive each other."}[lv]
        save.setdefault("notices", []).append({"year": int(save["year"]), "week": int(save.get("week") or 0), "text": f"{text} {r['episodes'][-1]['text']}"})
    if lv >= (2 if involved else 3):
        from Game import news
        memories.safe(news.enqueue, save, "rivalry", f"{r['a']}-{r['b']}-{lv}", ctx={"a": r["a"], "b": r["b"], "level": lv})


# ---------------------------------------------------------------- épisodes
def log_staff(save):
    """Photo des staffs de la saison, une fois par an."""
    year = int(save["year"])
    d = HOF._read(STAFF, STAFF_COLS)
    if (len(d) and (d["year"] == year).any()) or not os.path.exists("Coaches/team_coaches.csv"):
        return
    tc = pd.read_csv("Coaches/team_coaches.csv")
    new = pd.DataFrame({"year": year, "team": tc["Team"], "position": tc["Position"], "coach": tc["Coach"]})
    new = new[~new["position"].isin(["SCOUT", "PHYSIO"])]
    pd.concat([d[d["year"] > year - 7], new], ignore_index=True).to_csv(STAFF, index=False)


def _bosses(coach, year, d):
    """{head coach: dernière année} : ceux dont il a été l'adjoint."""
    mine = d[(d["coach"] == coach) & (d["position"] != "HC") & (d["year"] < year)]
    hc = d[d["position"] == "HC"].set_index(["team", "year"])["coach"].to_dict()
    out = {}
    for r in mine.itertuples():
        boss = hc.get((r.team, r.year))
        if boss and boss != coach:
            out[boss] = max(out.get(boss, (0, "")), (int(r.year), r.position))
    return out


ROLE = {"OC": "offensive coordinator", "DC": "defensive coordinator", "ST": "special teams coordinator"}


def on_season_start(save):
    """Nouveaux head coachs, assistants partis plus haut, vieux rivaux qui se retrouvent."""
    if not enabled(save):
        return []
    year, fresh = int(save["year"]), HOF._read(STAFF, STAFF_COLS)
    fresh = not (len(fresh) and (fresh["year"] == year).any())
    log_staff(save)
    d, people, rows = HOF._read(STAFF, STAFF_COLS), coaches(), load()
    if not fresh:                                                            # déjà fait cette saison
        return []
    rows = _cool(rows, year)
    team_of = {str(p["id"]): t for t, p in people.items()}
    before = {r.coach for r in d[(d["year"] == year - 1) & (d["position"] == "HC")].itertuples()}
    knew = (d["year"] == year - 1).any()
    up = []
    for team, p in people.items():
        if p["id"] not in before and knew:                                  # il vient de prendre une équipe
            for boss, (when, role) in _bosses(p["id"], year, d).items():
                if boss in team_of:
                    b = people[team_of[boss]]
                    text = f"{memories.nice(p['name'])} was {memories.nice(b['name'])}'s {ROLE.get(role, f'{role} coach')}. Now he runs the {team}."
                    burned = str(p["id"]) in ((save.get("press") or {}).get("burned") or {}) and team_of[boss] == save.get("team")      # renvoyé, et humilié devant la presse
                    if burned:
                        text += " He kept the newspaper from the day he was fired."
                    up.append((heat_up(save, rows, p, b, (PUPIL if role in JUNIOR else PUPIL * 0.6) + (BURNED if burned else 0), text, "pupil"), p["id"], boss))
        link = coach_legends.public(p["id"])
        other = str((link or {}).get("link") and link["link"]["coach_id"] or "")
        if other in team_of and link["link"]["kind"] == "Old rival" and find(rows, p["id"], other) is None:
            text = f"{memories.nice(p['name'])} and {link['link']['name']} have disliked each other for years. They both run a team now."
            up.append((heat_up(save, rows, p, people[team_of[other]], LINK, text, "old"), p["id"], other))
    if knew:                                                                 # assistant débauché : même homme, poste plus élevé, chez un autre coach
        last = {r.coach: r for r in d[d["year"] == year - 1].itertuples()}
        rank = {"HC": 0, "OC": 1, "DC": 1}
        for r in d[(d["year"] == year) & d["position"].isin(["OC", "DC"])].itertuples():
            was = last.get(r.coach)
            if was is None or was.team == r.team or rank.get(was.position, 2) <= 1:
                continue
            old, new = people.get(was.team), people.get(r.team)
            if old and new and old["id"] in before:
                text = f"The {r.team} hired a {was.position} coach away from the {was.team} to make him their {ROLE[r.position]}."
                up.append((heat_up(save, rows, old, new, STOLEN, text, "stolen"), old["id"], new["id"]))
    _store(rows)
    for lv, a, b in up:
        if lv:
            _tell(save, find(rows, a, b), lv)
    return up


def _divisions():
    from Game.core import teams_info
    info = teams_info()
    return info.set_index("Team")["Division"].to_dict() if "Division" in info.columns else {}


def on_games(save, week, rows, game_ids, playoffs=False):
    """Après une semaine ou une ronde : le bilan entre coachs, et les épisodes qui comptent."""
    if not enabled(save) or not len(rows):
        return []
    log_staff(save)
    people, year, division, book = coaches(), int(save["year"]), _divisions(), load()
    from Game.saturday import _pct, _record_table
    table = {} if playoffs else _record_table(save)
    past, new, up = meetings(), [], []
    for gid, r in zip(game_ids, rows.itertuples()):
        h, a = people.get(r.Home), people.get(r.Away)
        if not h or not a:
            continue
        hs, as_, rnd = int(r.Home_Score), int(r.Away_Score), next((k for k in PLAYOFF if str(gid).startswith(k)), "") if playoffs else ""
        new.append([year, int(week), str(gid), r.Home, r.Away, h["id"], a["id"], hs, as_, rnd])
        if hs == as_:
            continue
        (w, wt, l, lt) = (h, r.Home, a, r.Away) if hs > as_ else (a, r.Away, h, r.Home)
        margin, score = abs(hs - as_), f"{wt} {max(hs, as_)}, {lt} {min(hs, as_)}"
        known = find(book, h["id"], a["id"])
        old = history(h["id"], a["id"], past)
        points, text, kind, fresh = 0, "", "", False
        if rnd:
            base, name = PLAYOFF[rnd]
            out = sum(g["round"] != "" and g["won"] == str(w["id"]) for g in old)
            points, kind, fresh = (base if margin <= CLOSE else 10) + (AGAIN if out else 0), "playoff", True
            text = f"{score} in the {name}." + (f" The {'second' if out == 1 else 'third' if out == 2 else 'latest'} time {memories.nice(w['name'])} ends {memories.nice(l['name'])}'s season." if out else "")
        elif margin >= ROUT_MARGIN and (known or coach_legends.temperament(l["id"]) > 55):
            points, kind, fresh, text = ROUT, "rout", True, f"{score}. {memories.nice(l['name'])} did not stay long for the handshake."
        elif division.get(r.Home) and division.get(r.Home) == division.get(r.Away) and margin <= CLOSE:
            points, kind, fresh = next(v for k, v in DIVISION.items() if margin <= k), "division", True
            text = f"{score}, in the {division[r.Home]}."
            tops = [t for t in division if division[t] == division[r.Home]]
            two = sorted(tops, key=lambda t: -_pct(table.get(t, (0, 0, 0))))[:2]
            if week >= TITLE_WEEK and {r.Home, r.Away} == set(two):
                points, text = points + TITLE, f"{score}, with the {division[r.Home]} on the line."
        elif known and level(known["heat"]) and margin <= CLOSE:
            points, kind, text = 4, "close", f"{score}."
        if known and not rnd and any(e["kind"] == "pupil" for e in known["episodes"]) and not old and points >= 0:
            points, kind, text = max(points, PUPIL_WINS), "pupil_win", f"{score}. Their first meeting since they worked together."
        if points:
            up.append((heat_up(save, book, h, a, points, text, kind, week, new=fresh), h["id"], a["id"]))
    HOF._append(MEETINGS, MEETING_COLS, new)
    _store(book)
    for lv, a, b in up:
        if lv:
            _tell(save, find(book, a, b), lv)
    if not playoffs:
        memories.safe(_taunts, save, int(week) + 1)
    return up


def _taunts(save, week):
    """Avant un match entre rivaux, un coach au sang chaud a parfois un mot de trop. Le vôtre ne parle qu'en conférence de presse."""
    path = f"Games/{save['year']}/schedule.csv"
    if not os.path.exists(path):
        return
    sc, people, rows = pd.read_csv(path), coaches(), load()
    mine, hot = str((people.get(save.get("team")) or {}).get("id")), False
    for g in sc[sc["Week"] == week].itertuples():
        for t, o in ((g.Home, g.Away), (g.Away, g.Home)):
            if t not in people or o not in people:
                continue
            p, q = people[t], people[o]
            r = find(rows, p["id"], q["id"])
            if r is None or not level(r["heat"]) or str(p["id"]) == mine or coach_legends.temperament(p["id"]) < JAB_FROM or _u("jab", save["year"], week, p["id"]) >= JAB_ODDS:
                continue
            line = AI_QUOTES[int(_u("line", save["year"], week, p["id"]) * len(AI_QUOTES))]
            lv = heat_up(save, rows, p, q, AI_JAB, f"{memories.nice(p['name'])} before the game: \"{line}\"", "jab", week)
            hot = True
            if str(q["id"]) == mine:
                save["rival_quote"] = {"year": int(save["year"]), "week": int(week), "by": memories.nice(p["name"]), "text": line}
            if lv:
                _tell(save, r, lv)
    if hot:
        _store(rows)


def speak(save, other_team, points, text, week=0):
    """Vous parlez d'un autre coach devant la presse : une pique (`points` > 0) ou un hommage (< 0). Retourne le niveau atteint s'il vient de monter."""
    if not enabled(save):
        return 0
    people, rows = coaches(), load()
    a, b = people.get(save.get("team")), people.get(other_team)
    if not a or not b:
        return 0
    lv = heat_up(save, rows, a, b, points, text, "jab" if points > 0 else "respect", week)
    _store(rows)
    if lv:
        _tell(save, find(rows, a["id"], b["id"]), lv)
    return lv


def _cool(rows, year):
    """D'une saison à l'autre, on oublie un peu ; tout, si l'un des deux a raccroché. `year` : la saison qui commence."""
    alive = set(pd.read_csv("Coaches/coaches.csv", usecols=["coach_id"])["coach_id"].astype(str)) if os.path.exists("Coaches/coaches.csv") else None
    for r in rows:
        r["heat"] *= COOL if r["last"] >= year - 1 else COLD
    return [r for r in rows if r["heat"] >= GONE and (alive is None or {r["a"], r["b"]} <= alive)]


# ---------------------------------------------------------------- effets
def between(home, away, rows=None, people=None):
    """Rivalité entre les head coachs de ces deux équipes, ou None s'il n'y en a pas (niveau 0)."""
    people, rows = people or coaches(), load() if rows is None else rows
    if home not in people or away not in people:
        return None
    r = find(rows, people[home]["id"], people[away]["id"])
    return r if r and level(r["heat"]) else None


def by_teams(save):
    """{frozenset(équipes): niveau} des rivalités entre head coachs en poste (attrait des affiches)."""
    if not enabled(save):
        return {}
    team_of = {str(p["id"]): t for t, p in coaches().items()}
    return {frozenset((team_of[r["a"]], team_of[r["b"]])): level(r["heat"]) for r in load() if r["a"] in team_of and r["b"] in team_of and level(r["heat"])}


def stakes(save, rows):
    """{équipe: poids du résultat sur le moral} pour les matchs de la semaine entre rivaux."""
    known = by_teams(save)
    out = {}
    for r in rows.itertuples():
        lv = known.get(frozenset((r.Home, r.Away)), 0)
        if lv:
            out[r.Home] = out[r.Away] = MORALE[lv]
    return out


def owner_delta(save):
    """Patience du propriétaire : vos matchs de la saison contre un rival (niveau 2 et plus)."""
    if not enabled(save):
        return 0.0
    me = coaches().get(save.get("team"))
    if not me:
        return 0.0
    mine, year, total = str(me["id"]), int(save["year"]), 0.0
    for r in load():
        if mine in (r["a"], r["b"]) and level(r["heat"]) >= 2:
            for g in history(r["a"], r["b"]):
                if g["year"] == year and g["won"]:
                    total += (OWNER_WIN if g["won"] == mine else OWNER_LOSS) * (2 if g["round"] else 1)
    return max(-OWNER_MAX, min(OWNER_MAX, total))


# ---------------------------------------------------------------- écrans
def _fmt(t):
    return f"{t[0]}-{t[1]}" + (f"-{t[2]}" if t[2] else "")


def card(r, me=None, people=None, log=None):
    """Fiche d'une rivalité, vue par `me` (identifiant) : bilan, épisodes, souvenirs communs."""
    people = people or coaches()
    team_of = {str(p["id"]): t for t, p in people.items()}
    a, b = (r["b"], r["a"]) if str(me) == r["b"] else (r["a"], r["b"])
    names = {r["a"]: human(r["name_a"]), r["b"]: human(r["name_b"])}
    games, lv = history(a, b), level(r["heat"])
    log = memories.load() if log is None else log
    shared = sorted((m for m in log if {a, b} <= {str(p["id"]) for p in m["people"]}), key=lambda m: -m["intensity"])[:3]
    side = lambda c: {"id": c, "name": names[c], "team": team_of.get(c, ""), "nickname": coach_legends.nickname(c)}      # noqa: E731
    return {"level": lv, "label": label(lv), "since": r["since"], "you": side(a), "them": side(b), "record": _fmt(tally(a, games)), "playoffs": _fmt(tally(a, [g for g in games if g["round"]])) if any(g["round"] for g in games) else "",
            "games": [{**g, "won": g["won"] == a if g["won"] else None, "round": PLAYOFF[g["round"]][1] if g["round"] else ""} for g in games[:6]],
            "episodes": [{"when": str(e["year"]) + (f", week {e['week']}" if e["week"] and e["week"] <= 18 else ""), "text": e["text"], "hot": e["hot"]} for e in reversed(r["episodes"])], "memories": [memories.view(m) for m in shared]}


def brief(save, home, away):
    """Pour une affiche : niveau, texte et bilan. None sans rivalité."""
    if not enabled(save):
        return None
    people = coaches()
    r = between(home, away, people=people)
    if r is None:
        return None
    c = card(r, people[home]["id"], people, [])
    w, l, _ = tally(people[home]["id"], history(r["a"], r["b"]))
    lead = f"{c['you']['name']} leads {w}-{l}" if w > l else f"{c['them']['name']} leads {l}-{w}" if l > w else f"All square, {w}-{l}" if w else ""
    return {"level": c["level"], "label": c["label"], "names": [c["you"]["name"], c["them"]["name"]], "record": lead, "text": next((e["text"] for e in c["episodes"] if e["hot"]), "")}


def view(save):
    """Page Staff : les rivalités de votre head coach, puis les plus chaudes de la ligue."""
    if not enabled(save):
        return {"on": False, "mine": [], "league": []}
    people, rows, log = coaches(), load(), memories.load()
    me = str((people.get(save.get("team")) or {}).get("id"))
    here = {str(p["id"]) for p in people.values()}
    hot = sorted((r for r in rows if level(r["heat"])), key=lambda r: -r["heat"])
    return {"on": True, "mine": [card(r, me, people, log) for r in hot if me in (r["a"], r["b"])],
            "league": [card(r, None, people, log) for r in hot if me not in (r["a"], r["b"]) and level(r["heat"]) >= 2 and {r["a"], r["b"]} <= here][:5]}
