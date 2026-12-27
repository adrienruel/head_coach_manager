"""
Record Watch : suivre un joueur qui approche d'un palier ou d'un record, jusqu'au moment où il y arrive ou le manque (Specs/spec_personnages_vivants.md, section 19).

Tout est relu dans les statistiques (Game/career_stats.py, saison en cours), rien n'est deviné :
  season   record de la saison (ligue après SEASONS_LEAGUE saisons d'histoire, franchise après SEASONS_TEAM) et paliers de saison
  career   paliers et records de carrière, seulement pour ceux dont toute la carrière est connue (les vétérans ont joué avant le début de la partie, sans statistiques)
  game     records sur un match, gardés dans Players/game_records.csv (les statistiques match par match ne sont conservées que deux saisons)
  streak   séries en cours : victoires de suite, matchs de suite avec un touchdown, field goals de suite
  coach    victoires d'un head coach (Coaches/hc_history.csv)
Pendant un match en 3D, Game/record_live.py suit les mêmes objectifs action par action. Aucun effet sur les actions. Se désactive : save["record_watch"] = False.
"""
import functools
import os

import pandas as pd

from Game import hall_of_fame as HOF, memories
from Game.memories import nice

PATH = "Players/game_records.csv"
COLS = ["stat", "scope", "value", "player_id", "name", "opponent", "year", "week", "since"]
STATS = {"pass_yds": "passing yards", "pass_td": "touchdown passes", "rush_yds": "rushing yards", "rush_td": "rushing touchdowns", "rec_yds": "receiving yards", "rec": "catches",
         "rec_td": "touchdown catches", "sacks": "sacks", "ints": "interceptions", "fgm": "field goals", "td": "touchdowns"}
ONE = {"pass_td": "touchdown pass", "rush_td": "rushing touchdown", "rec": "catch", "rec_td": "touchdown catch", "sacks": "sack", "ints": "interception", "fgm": "field goal", "td": "touchdown",
       "pass_yds": "passing yard", "rush_yds": "rushing yard", "rec_yds": "receiving yard"}
SEASON = ("pass_yds", "pass_td", "rush_yds", "rush_td", "rec_yds", "rec", "rec_td", "sacks", "ints", "fgm")
SEASONS_LEAGUE, SEASONS_TEAM, SEASONS_CAREER, SEASONS_GAME = 5, 3, 10, 3          # saisons d'histoire avant de parler de record
FROM_WEEK, KEEP_UP, SOON = 6, 0.95, 3                    # entrée dans la liste : semaine, part du record que la projection doit atteindre, matchs pour atteindre un palier
CARD, MINE = 5, 4                                        # lignes de la carte, dont les vôtres au plus quand la ligue a quelque chose à montrer
# sous ces totaux, un record de franchise ne veut rien dire
FLOOR = {"pass_yds": 3500, "pass_td": 28, "rush_yds": 1200, "rush_td": 12, "rec_yds": 1100, "rec": 85, "rec_td": 10, "sacks": 10, "ints": 6, "fgm": 30}
GAME_FLOOR = {"pass_yds": 380, "pass_td": 5, "rush_yds": 160, "rush_td": 3, "rec_yds": 170, "rec": 11, "rec_td": 3, "sacks": 4, "ints": 3}
# paliers : (valeurs, à partir de laquelle la ligue entière en parle)
SEASON_MARKS = {"pass_yds": ((4000, 5000), 5000), "pass_td": ((40, 50), 50), "rush_yds": ((1000, 1500, 2000), 2000), "rec_yds": ((1000, 1500), 1800), "td": ((20, 25), 25), "rec": ((100,), 130),
                "sacks": ((10, 15, 20), 20), "ints": ((10,), 10)}
CAREER_MARKS = {"pass_yds": (range(10000, 90001, 10000), 40000), "pass_td": (range(100, 701, 100), 300), "rush_yds": (range(5000, 20001, 5000), 10000), "rec_yds": (range(5000, 25001, 5000), 10000),
                "td": (range(50, 201, 50), 100), "sacks": (range(50, 201, 50), 100), "ints": (range(25, 101, 25), 50), "fgm": (range(100, 601, 100), 300)}
COACH_MARKS = (range(50, 401, 50), 100)
STREAK = {"win": 7, "td": 7, "pass_td": 25, "fg": 20}
WEIGHT = {("season", "league"): 100, ("career", "league"): 95, ("coach", "mark"): 60, ("career", "team"): 75, ("season", "team"): 70, ("career", "mark"): 60, ("season", "mark"): 45, ("streak", "mark"): 30}
BIG = 25                                                 # poids en plus d'un palier dont toute la ligue parle
NEWS_MAX, NEWS_LEFT, NEWS_CHASES = 2, 4, 3               # articles par joueur et par saison ; matchs restants quand un record devient crédible ; articles « il peut le faire » par saison, au plus
MISSED = 0.5                                             # manqué de peu : moins de la moitié d'un de ses matchs


def enabled(save):
    return bool(save.get("record_watch", True))


def count(n, col):
    return f"{int(n):,} {ONE[col] if int(n) == 1 else STATS[col]}"


# ---------------------------------------------------------------- les chiffres
class Book:
    """Tout ce qu'il faut savoir après la semaine `week` : saisons passées, totaux de la saison en cours, qui a une carrière complète."""

    def __init__(self, year, week, past=None, rows=None, people=None):
        self.year, self.week = int(year), int(week)
        self.past = _past(self.year) if past is None else past
        rows = _rows(self.year) if rows is None else rows
        self.rows = rows
        self.now = _totals(rows[rows["week"] <= self.week])
        self.seasons = self.past["year"].nunique()
        self.first = int(self.past["year"].min()) if len(self.past) else self.year
        self.people = _people() if people is None else people

    def complete(self, pid):
        """Toute sa carrière est-elle dans les statistiques ?"""
        p = self.people.get(pid)
        return p is not None and p["start"] is not None and self.year - p["start"] >= self.first

    @functools.cached_property
    def career(self):
        """Totaux avant cette saison, par joueur."""
        return self.past.groupby("player_id")[[*SEASON, "td"]].sum() if len(self.past) else pd.DataFrame(columns=[*SEASON, "td"])

    @functools.cached_property
    def career_rows(self):
        return self.career.to_dict("index")

    @functools.cached_property
    def best(self):
        """{(stat, None ou équipe): (valeur, nom, année)} : records de saison avant celle-ci."""
        out = {}
        for col in SEASON:
            if not len(self.past):
                continue
            r = self.past.loc[self.past[col].idxmax()]
            out[col, None] = (float(r[col]), nice(r["name"]), int(r["year"]))
            for i in self.past.groupby("team")[col].idxmax():
                r = self.past.loc[i]
                out[col, r["team"]] = (float(r[col]), nice(r["name"]), int(r["year"]))
        return out

    @functools.cached_property
    def best_career(self):
        """{(stat, None ou équipe): (total, nom)} : records de carrière de joueurs partis (de la ligue, ou de la franchise). Entre deux joueurs actifs, le record changerait de main chaque semaine."""
        out = {}
        if not len(self.past):
            return out
        names = self.past.drop_duplicates("player_id", keep="last").set_index("player_id")["name"]
        for col in CAREER_MARKS:
            top = self.career[col].sort_values(ascending=False)
            if len(top) and top.index[0] not in self.people and top.iloc[0] > 0:
                out[col, None] = (float(top.iloc[0]), nice(names[top.index[0]]))
            per = self.past.groupby(["team", "player_id"])[col].sum()
            for team, t in per.groupby(level=0):
                pid = t.idxmax()[1]
                if t.max() > 0 and (self.people.get(pid) or {}).get("team") != team:
                    out[col, team] = (float(t.max()), nice(names[pid]))
        return out


def _add_td(t):
    return t.assign(td=t["rush_td"] + t["rec_td"])


_PAST = {"key": None, "table": None}


def _past(year):
    """Saisons d'avant `year`, une ligne par joueur et par saison. Elles ne changent pas pendant la saison : gardées tant que leurs fichiers sont les mêmes."""
    from Game import career_stats
    key = (os.getcwd(), int(year), *((p, st.st_mtime_ns, st.st_size) for p in career_stats.sources(before=year) for st in (os.stat(p),)))
    if _PAST["key"] != key:
        t = career_stats.season_table(before=year)
        t = _add_td(t[t["year"] < year]).reset_index(drop=True)
        _PAST.update(key=key, table=t.assign(player_id=t["player_id"].astype(str)))
    return _PAST["table"].copy()


def _rows(year):
    from Game.season import season_stats
    t = season_stats(year)
    if t is None or not len(t) or "week" not in t.columns:
        return pd.DataFrame(columns=["week", "game_id", "player_id", "name", "team", "position", *SEASON, "fga", "td"])
    t = t.copy()
    for c in (*SEASON, "fga"):
        t[c] = t[c].fillna(0) if c in t.columns else 0
    return _add_td(t.assign(player_id=t["player_id"].astype(str)))


def _totals(rows):
    if not len(rows):
        return pd.DataFrame(columns=["name", "team", "position", "games", *SEASON, "td"])
    g = rows.groupby("player_id")
    return g[[*SEASON, "td"]].sum().join(g[["name", "team", "position"]].last()).assign(games=g.size())


def _people():
    """{joueur sous contrat: {team, start: saisons depuis son arrivée}}."""
    from Game.personas import _teams
    r = pd.read_csv("Players/all_players_ratings.csv", usecols=lambda c: c in ("player_id", "age", "entry_age"))
    where = {str(k): v for k, v in _teams().items()}
    gone = r["age"] - r["entry_age"] if "entry_age" in r.columns else pd.Series([None] * len(r))
    return {str(p): {"team": where.get(str(p)), "start": int(g) if g == g and g is not None else None} for p, g in zip(r["player_id"], gone)}


# ---------------------------------------------------------------- objectifs d'un joueur
def marks(book, pid, r):
    """Tout ce que ce joueur peut encore atteindre : [{kind, scope, col, target, cur, holder, big}]. `target` : le total à atteindre (le record plus un)."""
    out = []

    def add(kind, scope, col, target, cur, holder="", big=False):
        out.append({"kind": kind, "scope": scope, "col": col, "target": int(target), "cur": int(cur), "holder": holder, "big": big, "id": pid, "name": nice(r["name"]), "team": r["team"], "pos": r["position"], "games": int(r["games"])})

    for col in SEASON:
        cur = r[col]
        if cur <= 0:
            continue
        lg, mine = book.best.get((col, None)), book.best.get((col, r["team"]))
        if lg and book.seasons >= SEASONS_LEAGUE and lg[0] > 0:
            add("season", "league", col, lg[0] + 1, cur, f"{lg[1]}, {int(lg[0]):,} in {lg[2]}", True)
        if mine and book.seasons >= SEASONS_TEAM and mine[0] >= FLOOR[col] and not (lg and mine[0] >= lg[0] and book.seasons >= SEASONS_LEAGUE):
            add("season", "team", col, mine[0] + 1, cur, f"{mine[1]}, {int(mine[0]):,} in {mine[2]}")
    for col, (steps, big) in SEASON_MARKS.items():
        for v in steps:
            add("season", "mark", col, v, r[col], big=v >= big)
    if book.complete(pid):
        old = book.career_rows.get(pid)
        for col, (steps, big) in CAREER_MARKS.items():
            cur = r[col] + (old[col] if old is not None else 0)
            if cur <= 0:
                continue
            for v in steps:
                add("career", "mark", col, v, cur, big=v >= big)
            lg = book.best_career.get((col, None))
            if lg and book.seasons >= SEASONS_CAREER and lg[0] >= steps[0]:
                add("career", "league", col, lg[0] + 1, cur, f"{lg[1]}, {int(lg[0]):,}", True)
            tm = book.best_career.get((col, r["team"]))
            if tm and book.seasons >= SEASONS_CAREER - 2 and tm[0] >= steps[0]:
                here = r[col] + float(book.past[(book.past["player_id"] == pid) & (book.past["team"] == r["team"])][col].sum())
                add("career", "team", col, tm[0] + 1, here, f"{tm[1]}, {int(tm[0]):,}")
    return out


def weight(m):
    need = max(0, m["target"] - m["cur"])
    avg = max(0.2, m.get("avg") or 1.0)
    return WEIGHT[m["kind"], m["scope"]] + (BIG if m["big"] and m["scope"] == "mark" else 0) + 20 * max(0.0, 1 - need / avg / SOON)


def _games_left(year, week):
    s = pd.read_csv(f"Games/{year}/schedule.csv")
    s = s[s["Week"] > week]
    return pd.concat([s["Home"], s["Away"]]).value_counts().to_dict()


def _name_of(m):
    where = {"league": "the league record", "team": "the franchise record"}.get(m["scope"])
    if m["scope"] == "mark":
        return f"{m['target']:,}" + (" for his career" if m["kind"] == "career" else "")
    return where + (" for a career" if m["kind"] == "career" else "")


def say(m):
    """(ce qu'il a, ce qui lui manque) en clair."""
    need = m["target"] - m["cur"]
    have = f"{m['cur']:,} {'career ' if m['kind'] == 'career' else ''}{STATS[m['col']] if m['cur'] != 1 else ONE[m['col']]}"
    return have, f"{need:,} from {_name_of(m)}"


def chases(save, week=None, book=None):
    """Tous les objectifs à portée dans la ligue, du plus fort au moins fort. Un par joueur et par statistique : le plus important."""
    year = int(save["year"])
    week = int(save.get("week") or 0) if week is None else week
    book = book or Book(year, week)
    left, me = _games_left(year, week), save.get("team")
    if not week or not len(book.now):
        return []
    out = {}
    for pid, r in zip(book.now.index, book.now.to_dict("records")):
        n = left.get(r["team"], 0)
        if not n or (book.people.get(pid) or {}).get("team") != r["team"]:                 # échangé, coupé, retraité : la suite s'écrira ailleurs
            continue
        for m in marks(book, pid, r):
            need = m["target"] - m["cur"]
            if need <= 0:
                continue
            avg = r[m["col"]] / max(1, r["games"])
            m.update(avg=float(avg), left=int(n), need=int(need), mine=r["team"] == me)
            if m["kind"] == "season" and m["scope"] != "mark":
                m["projection"] = int(round(m["cur"] + avg * n))
                if week < FROM_WEEK or m["projection"] < KEEP_UP * m["target"] or m["scope"] == "team" and not m["mine"]:
                    continue
                m["pace"] = int(round(m["cur"] - (m["target"] - 1) * r["games"] / max(1, r["games"] + n)))
            elif need > avg * min(SOON, n) or avg <= 0:
                continue
            elif not m["mine"] and not m["big"]:
                continue
            m["w"] = weight(m)
            key = (pid, m["col"])
            if key not in out or m["w"] > out[key]["w"]:
                out[key] = m
    return sorted(out.values(), key=lambda m: -m["w"])


# ---------------------------------------------------------------- séries en cours et coachs
def streaks(save, week=None, book=None):
    """Les séries qui peuvent continuer dimanche : [{kind: "streak", what, n, id, name, team, text}]."""
    year = int(save["year"])
    week = int(save.get("week") or 0) if week is None else week
    book = book or Book(year, week)
    before = _rows(year - 1)
    rows = pd.concat([before.assign(y=0), book.rows[book.rows["week"] <= week].assign(y=1)], ignore_index=True)
    out = []

    def add(what, n, text, pid="", name="", team="", pos=""):
        out.append({"kind": "streak", "scope": "mark", "what": what, "n": int(n), "id": pid, "name": name, "team": team, "pos": pos, "text": text, "mine": team == save.get("team"), "w": WEIGHT["streak", "mark"] + min(20, n - STREAK[what])})

    if len(rows):
        rows = rows.sort_values(["y", "week"])
        alive = rows.groupby("player_id").tail(1)
        ids = set(alive[(alive["td"] > 0) | (alive["pass_td"] > 0) | (alive["fga"] > 0) & (alive["fgm"] == alive["fga"])]["player_id"])
        for pid, g in rows[rows["player_id"].isin(ids)].groupby("player_id"):
            r = g.iloc[-1]
            if r["y"] != 1 or (book.people.get(pid) or {}).get("team") != r["team"]:
                continue
            who = (pid, nice(r["name"]), r["team"], r["position"])
            if r["td"] > 0 and (n := _run(g["td"] > 0)) >= STREAK["td"]:
                add("td", n, f"{n} straight games with a touchdown", *who)
            if r["position"] == "QB" and (n := _run(g["pass_td"] > 0)) >= STREAK["pass_td"]:
                add("pass_td", n, f"{n} straight games with a touchdown pass", *who)
            if r["position"] == "K" and r["fga"] > 0:
                miss = g[(g["fga"] > g["fgm"])]
                since = g.loc[miss.index[-1]:].iloc[1:] if len(miss) else g
                if (n := int(since["fgm"].sum())) >= STREAK["fg"]:
                    add("fg", n, f"{n} field goals in a row without a miss", *who)
    for team, n in _wins(year, week).items():
        if n >= STREAK["win"]:
            add("win", n, f"{n} wins in a row", team=team)
    return sorted(out, key=lambda s: -s["w"])


def _run(flags):
    n = 0
    for ok in reversed(list(flags)):
        if not ok:
            break
        n += 1
    return n


def _wins(year, week):
    """{équipe: victoires de suite cette saison}."""
    path = f"Games/{year}/season_results.csv"
    if not os.path.exists(path):
        return {}
    res = pd.read_csv(path)
    weeks = pd.read_csv(f"Games/{year}/schedule.csv")["Week"].iloc[:len(res)]
    out = {}
    for r in res[(weeks <= week).values].itertuples():
        for t, d in ((r.Home, r.Home_Score - r.Away_Score), (r.Away, r.Away_Score - r.Home_Score)):
            out[t] = out.get(t, 0) + 1 if d > 0 else 0
    return out


def coaches(save, week=None):
    """Les head coachs à une ou deux victoires d'un palier (victoires de saison régulière et saisons de la partie seulement)."""
    from Game.farewell import HISTORY, HISTORY_COLS
    from Game.prime_time import _table
    from Game.rivalries import human
    if not os.path.exists("Coaches/team_coaches.csv"):
        return []
    h = HOF._read(HISTORY, HISTORY_COLS)
    year, now = int(save["year"]), _table(int(save["year"]))
    old = h[h["year"] < year].groupby("coach_id")["wins"].sum().to_dict() if len(h) else {}
    tc = pd.read_csv("Coaches/team_coaches.csv")
    names = pd.read_csv("Coaches/coaches.csv").drop_duplicates("coach_id").set_index("coach_id")["name"]
    out = []
    for r in tc[tc["Position"] == "HC"].itertuples():
        total = int(old.get(r.Coach, 0) + int(now.get(r.Team, (0, 0))[0]))
        mark = next((v for v in COACH_MARKS[0] if v > total), None)
        mine = r.Team == save.get("team")
        if not total or mark is None or mark - total > 2 or r.Coach not in names.index or not mine and mark < COACH_MARKS[1]:
            continue
        out.append({"kind": "coach", "scope": "mark", "id": str(r.Coach), "name": human(names[r.Coach]), "team": r.Team, "pos": "HC", "cur": total, "target": mark, "need": mark - total, "big": mark >= COACH_MARKS[1], "mine": mine, "w": WEIGHT["coach", "mark"]})
    return out


# ---------------------------------------------------------------- records sur un match
def game_records():
    """{(stat, None ou équipe): ligne}. Le fichier est créé avec les saisons encore détaillées dans Games/."""
    if not os.path.exists(PATH):
        _start_games()
    t = HOF._read(PATH, COLS)
    return {(r["stat"], None if r["scope"] == "league" else r["scope"]): r for r in t.to_dict("records")}


def _start_games():
    from Game import career_stats
    book = {}
    for y in career_stats._live_years():
        rows = _rows(y)
        for w in sorted(rows["week"].unique()):
            _games_of(book, y, w, rows)
    _save_games(book)


def _save_games(book):
    pd.DataFrame(list(book.values()), columns=COLS).to_csv(PATH, index=False)


def _games_of(book, year, week, rows):
    """Met `book` à jour avec une semaine ; retourne les records tombés (l'ancien, le nouveau)."""
    new, week_rows = [], rows[rows["week"] == week]
    if not len(week_rows):
        return new
    faced = _faced(year, week)
    for col in GAME_FLOOR:
        tops = [(None, week_rows[col].idxmax())] + [(t, i) for t, i in week_rows.groupby("team")[col].idxmax().items()]
        for scope, i in tops:
            r = week_rows.loc[i]
            old = book.get((col, scope))
            if r[col] <= 0 or old is not None and r[col] <= old["value"]:
                continue
            book[col, scope] = {"stat": col, "scope": scope or "league", "value": int(r[col]), "player_id": r["player_id"], "name": r["name"], "opponent": faced.get(r["team"], ""), "year": int(year), "week": int(week),
                                "since": int(old["since"]) if old is not None else int(year)}
            if old is not None:
                new.append((old, book[col, scope], r["team"]))
    return new


def _faced(year, week):
    path = f"Games/{year}/schedule.csv"
    if not os.path.exists(path):
        return {}
    s = pd.read_csv(path)
    s = s[s["Week"] == week]
    return {**dict(zip(s["Home"], s["Away"])), **dict(zip(s["Away"], s["Home"]))}


# ---------------------------------------------------------------- après chaque semaine
def reached(book, prev, people=None):
    """Ce qui est tombé cette semaine : objectifs manqués avant, atteints maintenant."""
    out, before = [], dict(zip(prev.now.index, prev.now.to_dict("records")))
    for pid, r in zip(book.now.index, book.now.to_dict("records")):
        was = before.get(pid)
        if was is not None and all(was[c] == r[c] for c in SEASON):
            continue
        for m in marks(book, pid, r):
            gain = r[m["col"]] - (was[m["col"]] if was is not None else 0)
            if m["cur"] < m["target"] or m["cur"] - gain >= m["target"]:
                continue
            if m["kind"] == "season" and m["scope"] != "mark":                           # l'ancien record est battu, mais un autre est déjà passé devant
                rivals = book.now if m["scope"] == "league" else book.now[book.now["team"] == r["team"]]
                if rivals[m["col"]].max() > r[m["col"]]:
                    continue
            out.append(m)
    best = {}
    for m in out:                                                                       # un seul par joueur et par statistique : le plus fort (à égalité, le plus haut)
        k = (m["id"], m["col"] if m["kind"] == "season" else m["kind"])
        s = (WEIGHT[m["kind"], m["scope"]] + BIG * (m["big"] and m["scope"] == "mark"), m["target"])
        if k not in best or s > best[k][0]:
            best[k] = (s, m)
    return [m for _, m in sorted(best.values(), key=lambda x: (-x[0][0], -x[0][1]))]


def _headline(m):
    noun = STATS[m["col"]]
    if m["scope"] == "mark":
        return f"{m['name']} reaches {m['target']:,} {'career ' if m['kind'] == 'career' else ''}{noun}" + ("" if m["kind"] == "career" else " this season")
    where = "league" if m["scope"] == "league" else m["team"]
    return f"{m['name']} breaks the {where} {'career' if m['kind'] == 'career' else 'season'} record for {noun}"


def _old(m):
    """« , the old mark was Dario Vance, 5,109 in 2031 », ou la sienne."""
    if not m["holder"]:
        return ""
    who, _, rest = m["holder"].partition(", ")
    return f", past his own mark of {rest}" if who == m["name"] else f", the old mark was {m['holder']}"


def _log(save, week, m, text, big, extra=None):
    e = {"year": int(save["year"]), "week": int(week), "id": m["id"], "name": m["name"], "team": m["team"], "pos": m.get("pos", ""), "kind": m["kind"], "scope": m["scope"], "col": m.get("col", ""), "text": text, "big": bool(big),
         "mine": m["team"] == save.get("team"), **(extra or {})}
    save["record_log"] = (save.get("record_log") or [])[-59:] + [e]
    return e


def on_week(save, week, playoffs=False):
    """Après les matchs : records et paliers tombés, prévenir, écrire, et la question du dernier match."""
    if not enabled(save) or playoffs:                                                   # comme en NFL, les playoffs ne comptent ni dans la saison ni dans la carrière
        return []
    year, week = int(save["year"]), int(week)
    past, rows, people = _past(year), _rows(year), _people()
    last = int(pd.read_csv(f"Games/{year}/schedule.csv")["Week"].max())
    book, prev = Book(year, week, past, rows, people), Book(year, week - 1, past, rows, people)
    done = []
    for m in reached(book, prev):
        mine = m["team"] == save.get("team")
        if not mine and not m["big"]:
            continue
        text = _headline(m) + (f". {m['cur']:,} and counting" if week < last else f". He finishes at {m['cur']:,}") + _old(m) + "."
        done.append(_log(save, week, m, text, m["scope"] == "league" or m["big"], {"value": m["cur"], "holder": m["holder"]}))
        if mine:
            save.setdefault("notices", []).append({"year": year, "week": week, "text": ("Record. " if m["scope"] != "mark" else "Milestone. ") + text})
        if m["scope"] == "league":
            _news(save, "record_fallen", m, week, {"headline": _headline(m), "value": m["cur"], "holder": m["holder"]})
            if m["kind"] == "career":                                                   # celui d'une saison devient un souvenir en fin de saison, avec son total définitif (Game/memories.py)
                memories.record(save, [memories._memory(save, week, "record", f"career-{m['col']}-{m['id']}", 80, m["team"], "", _headline(m), text, [memories._player({"id": m["id"], "name": m["name"], "position": m["pos"]}, m["team"], "good")])])
    done += _single_games(save, week, rows) + (memories.safe(_coach_marks, save, week) or [])
    if week < last:
        for m in chases(save, week, book):
            if m["kind"] == "season" and m["scope"] == "league" and m["left"] <= NEWS_LEFT and m["projection"] >= m["target"]:
                _news(save, "record_chase", m, week, {"cur": m["cur"], "need": m["need"], "left": m["left"], "projection": m["projection"], "holder": m["holder"]})
        if week == last - 1:
            memories.safe(last_game, save, week, book)
    else:
        for m in chases(save, week - 1, prev):                                         # le dernier match : ceux qui sont restés tout près
            now = int(book.now.loc[m["id"], m["col"]]) if m["id"] in book.now.index else m["cur"]
            short = m["target"] - 1 - now
            if m["kind"] == "season" and m["scope"] != "mark" and 0 <= short <= MISSED * m["avg"] and (m["mine"] or m["scope"] == "league"):
                text = f"{m['name']} finishes {count(short + 1, m['col'])} short of {_name_of(m)} ({m['holder']})."
                done.append(_log(save, week, m, text, False, {"value": now, "holder": m["holder"], "missed": True}))
                if m["mine"]:
                    save.setdefault("notices", []).append({"year": year, "week": week, "text": text})
                if m["scope"] == "league":
                    _news(save, "record_missed", m, week, {"cur": now, "need": short + 1, "holder": m["holder"]})
    return done


def _coach_marks(save, week):
    """Un head coach vient de gagner son 50e, 100e... match."""
    from Game.farewell import HISTORY, HISTORY_COLS
    from Game.prime_time import _table
    from Game.rivalries import human
    year = int(save["year"])
    res, sched = pd.read_csv(f"Games/{year}/season_results.csv"), pd.read_csv(f"Games/{year}/schedule.csv")
    won = {r.Home if r.Home_Score > r.Away_Score else r.Away for r in res[(sched["Week"].iloc[:len(res)] == week).values].itertuples() if r.Home_Score != r.Away_Score}
    h, now = HOF._read(HISTORY, HISTORY_COLS), _table(year)
    old = h[h["year"] < year].groupby("coach_id")["wins"].sum().to_dict() if len(h) else {}
    tc = pd.read_csv("Coaches/team_coaches.csv")
    names = pd.read_csv("Coaches/coaches.csv").drop_duplicates("coach_id").set_index("coach_id")["name"]
    out = []
    for r in tc[(tc["Position"] == "HC") & tc["Team"].isin(won)].itertuples():
        total = int(old.get(r.Coach, 0) + int(now.get(r.Team, (0, 0))[0]))
        if total not in COACH_MARKS[0] or r.Coach not in names.index or r.Team != save.get("team") and total < COACH_MARKS[1]:
            continue
        text = f"{human(names[r.Coach])} wins his {total}th game as a head coach."
        out.append(_log(save, week, {"kind": "coach", "scope": "mark", "id": str(r.Coach), "name": human(names[r.Coach]), "team": r.Team, "pos": "HC"}, text, total >= COACH_MARKS[1], {"value": total}))
        if r.Team == save.get("team"):
            save.setdefault("notices", []).append({"year": year, "week": int(week), "text": "Milestone. " + text})
    return out


def _single_games(save, week, rows):
    """Records sur un match : la ligue pour tous, la franchise pour vous."""
    year, book, out = int(save["year"]), game_records(), []
    fallen = _games_of(book, year, week, rows)
    if fallen:
        _save_games(book)
    told = set()
    for old, new, team in sorted(fallen, key=lambda x: x[1]["scope"] != "league"):
        league, col = new["scope"] == "league", new["stat"]
        if year - int(old["since"]) < SEASONS_GAME or new["value"] < GAME_FLOOR[col] or not league and team != save.get("team") or (col, new["player_id"]) in told:
            continue
        told.add((col, new["player_id"]))
        m = {"kind": "game", "scope": "league" if league else "team", "col": col, "id": str(new["player_id"]), "name": nice(new["name"]), "team": team}
        text = f"{m['name']}: {count(new['value'], col)} against the {new['opponent']}. No {'player' if league else team + ' player'} had done that in one game. " + (f"The mark was his already: {int(old['value']):,}." if str(old["player_id"]) == m["id"] else f"The mark was {int(old['value']):,}, by {nice(old['name'])} in {int(old['year'])}.")
        out.append(_log(save, week, m, text, league, {"value": int(new["value"]), "holder": nice(old["name"])}))
        if team == save.get("team"):
            save.setdefault("notices", []).append({"year": year, "week": week, "text": "Record. " + text})
        if league:
            _news(save, "record_fallen", m, week, {"headline": f"{m['name']} sets the league record for {STATS[col]} in one game", "value": int(new["value"]), "holder": f"{nice(old['name'])}, {int(old['value']):,} in {int(old['year'])}"})
            if not any(x["year"] == year and x["week"] == week and x["kind"] == "game" and any(p["id"] == m["id"] for p in x["people"]) for x in memories.load()):
                memories.record(save, [memories._memory(save, week, "record", f"game-{col}-{m['id']}", 72, team, new["opponent"], f"League record: {count(new['value'], col)} in one game", text,
                                                        [memories._player({"id": m["id"], "name": m["name"], "position": ""}, team, "good")])])
    return out


def _news(save, kind, m, week, facts):
    """Deux articles au plus par joueur et par saison."""
    from Game import news
    book = save.setdefault("record_news", {})
    key = f"{save['year']}-{m['id']}"
    chase = f"{save['year']}-chases"
    if book.get(key, 0) >= NEWS_MAX or kind == "record_chase" and (book.get(key + m["col"]) or book.get(chase, 0) >= NEWS_CHASES):
        return
    if kind == "record_chase":
        book[chase] = book.get(chase, 0) + 1
    book[key], book[key + m["col"]] = book.get(key, 0) + 1, 1
    save["record_news"] = {k: v for k, v in book.items() if k.startswith(str(save["year"]))}
    who = {"player": m["name"], "position": m.get("pos", ""), "team": m["team"], "stat": STATS[m["col"]], "what": {"season": "season", "career": "career", "game": "single game"}[m["kind"]]}
    memories.safe(news.enqueue, save, kind, f"{m['id']}-{m['col']}-w{week}", ctx={**who, **facts, "id": m["id"], "col": m["col"]}, week=week)


# ---------------------------------------------------------------- le dernier match : le faire jouer, ou non
def last_game(save, week, book):
    """Votre dernier match ne compte plus, et un de vos joueurs est tout près : à vous de choisir."""
    from Game import modes, moments, races, rituals
    if not save.get("team") or not modes.controls_coach(save):
        return False
    import Games.play_season as ps
    year, info = int(save["year"]), ps._team_info()
    sched = pd.read_csv(f"Games/{year}/schedule.csv")
    left = [(r.Home, r.Away) for r in sched[sched["Week"] > week].itertuples()]
    rec = ps._records(races._results(year, week), info)
    state, me = races.locked(rec, info, left).get(save["team"]), save["team"]
    mates = [t for t in rec if t != me and info.loc[t, "Conference"] == info.loc[me, "Conference"]]
    top = rec[me]["W"] + rec[me]["T"] / 2 > max(rec[t]["W"] + rec[t]["T"] / 2 for t in mates) + 1                  # première place assurée
    if state != "out" and not top:
        return False
    m = next((m for m in chases(save, week, book) if m["mine"] and m["need"] <= 1.3 * m["avg"]), None)
    if m is None:
        return False
    last = m["name"].split()[-1]
    have, need = say(m)
    why = "Your season ends on Sunday, whatever happens." if state == "out" else "First place is yours already. Nothing on Sunday can change that."
    return moments.push(save, {"id": f"record-{year}-{m['id']}", "kind": "ritual", "title": "One more game", "place": "Your office", "until": "week", "steps": [{"by": "", "text": f"{why} {m['name']} is at {have}, {need}. He says he does not care about it. He knows the number by heart.", "options": [
        rituals._opt("chase", "He plays. The whole team knows the number.", {"players": {m["id"]: 9.0}, "owner": -0.5, "learn": -0.08}, f"{last} nods, once. In the hallway, you hear him telling somebody the number.", "+He will remember it", "-Owner down", "-He can get hurt in a game that does not count", "-The others practice for his number"),
        rituals._opt("rest", "He sits. No number is worth a knee.", {"players": {m["id"]: -10.0}, "owner": 0.8, "hold_out": m["id"]}, f"\"Understood,\" says {last}. He watches the whole game standing up, with his helmet in his hand.", "+Owner up", "+No risk of injury: he does not play", "-He will remember it"),
        rituals._opt("neutral", "Same plan as every week.", {}, "He plays as much as usual. The number will come, or it will not.")]}]})


def held_out(save, week):
    """Joueurs que vous ménagez cette semaine (le choix du dernier match)."""
    h = save.get("held_out") or {}
    return set(h.get("ids") or []) if h.get("year") == int(save["year"]) and h.get("week") == int(week) else set()


# ---------------------------------------------------------------- lecture
def _row(m):
    if m["kind"] == "streak":
        return {"id": m["id"], "name": m["name"] or m["team"], "team": m["team"], "pos": m["pos"], "mine": m["mine"], "have": m["text"], "need": "", "pace": "", "holder": "", "share": None, "tier": "streak", "coach": False}
    if m["kind"] == "coach":
        return {"id": m["id"], "name": m["name"], "team": m["team"], "pos": "HC", "mine": m["mine"], "have": f"{m['cur']} wins as a head coach", "need": f"{m['need']} from {m['target']}", "pace": "", "holder": "", "share": round(m["cur"] / m["target"], 3), "tier": "mark", "coach": True}
    have, need = say(m)
    p = m.get("pace")
    pace = "" if p is None else "right on the pace" if p == 0 else f"{abs(p):,} {'ahead of' if p > 0 else 'behind'} the pace"
    return {"id": m["id"], "name": m["name"], "team": m["team"], "pos": m["pos"], "mine": m["mine"], "have": have, "need": need, "pace": pace, "holder": m["holder"], "share": round(min(1.0, m["cur"] / m["target"]), 3),
            "tier": m["scope"], "coach": False, "left": m["left"]}


def listing(save, week=None, book=None, found=None):
    """Les lignes de la carte : vos joueurs d'abord, puis la ligue."""
    week = int(save.get("week") or 0) if week is None else week
    if not week:
        return []
    book = book or Book(int(save["year"]), week)
    found = (chases(save, week, book) if found is None else found) + (memories.safe(coaches, save, week) or []) + (memories.safe(streaks, save, week, book) or [])
    seen, keep = set(), []
    for m in sorted(found, key=lambda m: -m["w"]):                                     # un seul par personne
        k = m["id"] or m["team"]
        if k not in seen:
            seen.add(k)
            keep.append(m)
    mine, others = [m for m in keep if m["mine"]], [m for m in keep if not m["mine"] and (m["kind"] != "streak" or m["w"] >= WEIGHT["streak", "mark"] + 2)]
    k = MINE if others else CARD
    return [_row(m) for m in mine[:k] + others[:CARD - len(mine[:k])]]


def view(save):
    """Carte « Record Watch » de la page Saison."""
    if not enabled(save) or save.get("phase") != "season" or save.get("regular_done"):
        return {"on": enabled(save), "rows": [], "fallen": []}
    week = int(save.get("week") or 0)
    return {"on": True, "rows": _cached(save, week)["rows"], "fallen": [e for e in save.get("record_log") or [] if e["year"] == int(save["year"]) and e["week"] == week]}


_CACHE = {}


def _cached(save, week):
    path = f"Games/{save['year']}/player_stats.csv"
    key = (os.getcwd(), save["year"], week, save.get("team"), os.path.getmtime(path) if os.path.exists(path) else 0, os.path.getmtime("Rosters/roster_table.csv") if os.path.exists("Rosters/roster_table.csv") else 0)
    if _CACHE.get("key") != key:
        book = Book(int(save["year"]), week)
        found = chases(save, week, book)
        _CACHE.update(key=key, rows=listing(save, week, book, found), all=found)
    return _CACHE


def of_player(save, player_id):
    """Fiche du joueur : ce qu'il peut atteindre bientôt, ou None."""
    if not enabled(save) or save.get("phase") != "season" or not save.get("week"):
        return None
    return next((_row(m) for m in _cached(save, int(save["week"]))["all"] if m["id"] == str(player_id)), None)


def report(save, week):
    """Pour l'émission du mardi : ce qui est tombé dans la ligue cette semaine, et les records qu'on peut encore battre. None s'il n'y a rien à dire."""
    if not enabled(save):
        return None
    year = int(save["year"])
    fallen = [e for e in save.get("record_log") or [] if e["year"] == year and e["week"] == int(week) and e["big"] or e["year"] == year and e["week"] == int(week) and e.get("missed") and e["scope"] == "league"]
    found = chases(save, week) if int(week) != int(save.get("week") or 0) else _cached(save, int(week))["all"]
    rows, seen = [], set()
    for m in found:
        if (m["scope"] == "league" or m["big"]) and m["id"] not in seen:
            seen.add(m["id"])
            rows.append(_row(m))
    return {"fallen": fallen, "rows": rows[:4]} if fallen or rows else None


# ---------------------------------------------------------------- le match qui vient
def for_game(save, home, away, week):
    """Ce qui peut tomber dans ce match, pour les deux équipes, du plus fort au moins fort (Game/record_live.py le suit action par action). Saison régulière seulement."""
    year = int(save["year"])
    if not enabled(save) or week <= 1:
        return []
    book, out = Book(year, week - 1), {}
    for pid, r in book.now[book.now["team"].isin([home, away])].iterrows():
        for m in marks(book, pid, r):
            need, avg = m["target"] - m["cur"], r[m["col"]] / max(1, r["games"])
            if need <= 0 or avg <= 0 or need > max(2.0 * avg, 1.0):
                continue
            m.update(avg=float(avg), need=int(need))
            m["w"] = weight(m)
            k = (pid, m["col"], m["kind"])
            if k not in out or m["w"] > out[k]["w"]:
                out[k] = m
    return sorted(({**m, "text": f"{m['need']:,} {STATS[m['col']] if m['need'] != 1 else ONE[m['col']]} from {_name_of(m)}"} for m in out.values()), key=lambda m: -m["w"])


def game_marks(save, home, away):
    """Records sur un match à battre ce jour-là : [{col, scope, team, target, holder}]. La ligue pour les deux équipes, la franchise pour chacune."""
    if not enabled(save):
        return []
    out = []
    for (col, scope), r in game_records().items():
        if int(save["year"]) - int(r["since"]) < SEASONS_GAME or scope not in (None, home, away):
            continue
        out.append({"col": col, "scope": "league" if scope is None else "team", "team": scope, "target": max(int(r["value"]) + 1, GAME_FLOOR[col]), "holder": f"{nice(r['name'])}, {int(r['value']):,} in {int(r['year'])}"})
    return out
