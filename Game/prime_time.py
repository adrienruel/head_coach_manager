"""
Jour et créneau de chaque match de saison régulière, affiches de prime time et déplacements d'affiches (Specs/spec_personnages_vivants.md, section 10).

  Games/<année>/slate.csv    une ligne par match : Week, GameId, Home, Away, slot, day, time, flexed
  day                        3 jeudi, 5 samedi, 6 dimanche, 7 lundi (mêmes codes que Game/season_calendar.py, qui lit ce fichier pour le repos et le calendrier jour par jour)
  slot                       kickoff (match d'ouverture), thanksgiving, tnf, sat, snf, mnf : prime time ; late, early : le dimanche après-midi

Les grosses affiches vont en prime time : bilans, champion en titre, rivaux de division, souvenirs communs, stars. En cours de saison, un match devenu sans intérêt est remplacé par un
meilleur match du dimanche, dans les limites de la NFL (procédures 2026) : dimanche soir 2 fois au plus de la semaine 5 à la 10 puis librement jusqu'à la 17, lundi soir de la 12 à la 17,
jeudi soir 2 fois au plus de la 13 à la 17. En semaine 18, les affiches ne sont choisies qu'après la 17 : ni jeudi ni lundi.
Une saison commencée sans ce fichier le reçoit en cours de route : les jours des semaines déjà jouées ne changent pas.
"""
import datetime as dt
import os
import random

import pandas as pd

from Game import season_calendar as CAL

SLOTS = {"kickoff": ("NFL Kickoff", CAL.THURSDAY, "8:20 PM"), "thanksgiving": ("Thanksgiving", CAL.THURSDAY, "4:30 PM"), "tnf": ("Thursday Night Football", CAL.THURSDAY, "8:00 PM"),
         "sat": ("Saturday showcase", CAL.SATURDAY, "4:30 PM"), "snf": ("Sunday Night Football", CAL.SUNDAY, "8:20 PM"), "mnf": ("Monday Night Football", CAL.MONDAY, "8:15 PM"),
         "late": ("Sunday", CAL.SUNDAY, "4:25 PM"), "early": ("Sunday", CAL.SUNDAY, "1:00 PM")}
PRIME = ("kickoff", "thanksgiving", "tnf", "sat", "snf", "mnf")
DAY_NAMES = {3: "Thu", 5: "Sat", 6: "Sun", 7: "Mon"}
COLS = ["Week", "GameId", "Home", "Away", "slot", "day", "time", "flexed"]
LAST = 18                                          # dernière semaine : affiches connues au dernier moment
SATURDAYS = (16, 17)                               # le football universitaire a fini sa saison
TURKEY_TIMES = ("12:30 PM", "4:30 PM", "8:20 PM")
TURKEY_HOSTS = ("Lions", "Cowboys")                # reçoivent à Thanksgiving quand le calendrier les met à domicile cette semaine-là
SAT_TIMES = ("4:30 PM", "8:00 PM")
LATE_GAMES = 3
CAP, CAP_FLEX, THURSDAYS = 5, 7, 2                 # soirées par équipe au départ, avec les déplacements, et jeudis
FLEX = {"snf": (5, 17, 2), "mnf": (12, 17, 2), "tnf": (13, 17, 3)}       # première et dernière semaine, préavis en semaines
FLEX_LIMIT = {"snf": (10, 2), "tnf": (17, 2)}      # au plus n fois jusqu'à cette semaine
MARGIN = 0.60                                      # l'autre affiche doit être nettement meilleure
NOISE = 0.20


def path(year):
    return f"Games/{int(year)}/slate.csv"


_CACHE = {}


def load(year):
    """Le programme de l'année (DataFrame), ou None."""
    p = path(year)
    if not os.path.exists(p):
        return None
    key = (os.path.abspath(p), os.stat(p).st_mtime_ns)
    if _CACHE.get("key") != key:
        _CACHE.update(key=key, table=pd.read_csv(p, keep_default_na=False))
    return _CACHE["table"]


def _write(year, table):
    table[COLS].sort_values(["Week", "day", "GameId"]).to_csv(path(year), index=False)
    _CACHE.clear()


def days_of_week(year, week, games):
    """{équipe: jour} de cette semaine d'après le programme, ou None s'il ne couvre pas ces matchs."""
    t = load(year)
    if t is None:
        return None
    t = t[t["Week"] == int(week)]
    if set(zip(t["Home"], t["Away"])) != set(games):
        return None
    return {team: int(d) for h, a, d in zip(t["Home"], t["Away"], t["day"]) for team in (h, a)}


# ---------------------------------------------------------------- l'intérêt d'une affiche (faits publics)
def thanksgiving_week(year, shift=0):
    """Semaine de saison régulière qui contient le quatrième jeudi de novembre."""
    nov = dt.date(int(year), 11, 1)
    fourth = nov + dt.timedelta(days=(3 - nov.weekday()) % 7 + 21)
    return (fourth - CAL.week1(year, shift)).days // 7 + 1


def _pct(w, n):
    return (w + 1.0) / (n + 2.0)


def _table(year, upto=None):
    """{équipe: (victoires, matchs)} de la saison régulière de cette année."""
    rp, sp = f"Games/{year}/season_results.csv", f"Games/{year}/schedule.csv"
    if not (os.path.exists(rp) and os.path.exists(sp)):
        return {}
    out = {}
    for r in pd.read_csv(rp).itertuples():
        for t, d in ((r.Home, r.Home_Score - r.Away_Score), (r.Away, r.Away_Score - r.Home_Score)):
            w, n = out.get(t, (0.0, 0))
            out[t] = (w + (1.0 if d > 0 else 0.5 if d == 0 else 0.0), n + 1)
    return out


def _stars():
    """Nombre de joueurs de chaque équipe cités à l'All-Pro la saison passée."""
    from Game import hall_of_fame as HOF
    from Game.personas import _teams
    g = HOF._history()
    if g.empty:
        return {}
    g = g[g["year"] == g["year"].max()]
    ids, where, out = set(g[g["rank"] <= g["position"].map(HOF.ALLPRO_SLOTS).fillna(1)]["player_id"].astype(str)), _teams(), {}
    for p in ids:
        if p in where:
            out[where[p]] = out.get(where[p], 0) + 1
    return out


def _context(save):
    """Ce qui rend une équipe intéressante avant tout match : son bilan passé, ses stars, le titre."""
    from Game import hall_of_fame as HOF, memories, rivalries
    year = int(save["year"])
    before = _table(year - 1)
    strength = {}
    if not before:                                                     # première saison : le classement des effectifs par la presse
        from Game.season import _roster_players
        p = _roster_players(save)
        s = p[p["starter"]].groupby("team_name")["grade"].mean().rank(pct=True)
        strength = {t: 0.25 + 0.5 * float(v) for t, v in s.items()}
    champs = HOF._read(HOF.CHAMPIONS, ["year", "champion", "runner_up"])
    last = champs[champs["year"] == year - 1]
    shared = {}
    for m in (memories.load() if memories.enabled(save) else []):
        if m["opponent"] and year - m["year"] <= 6:
            k = frozenset((m["team"], m["opponent"]))
            shared[k] = shared.get(k, 0) + 1
    return {"base": strength or {t: _pct(w, n) for t, (w, n) in before.items()}, "champion": last["champion"].iloc[0] if len(last) else None, "stars": _stars(), "shared": shared, "rivals": memories.safe(rivalries.by_teams, save) or {}, "year": year}


def appeal(home, away, kind, ctx, now=None, dead=()):
    """Intérêt d'un match (de 1 à 4 environ) ; `now` : bilans de la saison en cours, qui remplacent peu à peu ceux de l'an passé."""
    def s(t):
        w, n = (now or {}).get(t, (0.0, 0))
        k = n / (n + 5.0)
        return (1 - k) * ctx["base"].get(t, 0.5) + k * _pct(w, n)
    a, b = s(home), s(away)
    v = a + b + 1.2 * min(a, b) + 0.25 * (kind == "Division") + 0.35 * (ctx["champion"] in (home, away))
    v += 0.06 * min(4, ctx["stars"].get(home, 0) + ctx["stars"].get(away, 0)) + 0.12 * min(2, ctx["shared"].get(frozenset((home, away)), 0)) + 0.18 * ctx.get("rivals", {}).get(frozenset((home, away)), 0)
    return v - 0.5 * len({home, away} & set(dead))


# ---------------------------------------------------------------- programme de la saison
class _Board:
    """Attribue les créneaux d'une saison en respectant les limites par équipe."""

    def __init__(self, rows):
        self.rows = rows                                               # liste de dict (Week, GameId, Home, Away, slot, day, time, flexed, v)

    def of(self, team, week):
        return next((r for r in self.rows if r["Week"] == week and team in (r["Home"], r["Away"])), None)

    def count(self, team, slots=PRIME, skip=None):
        return sum(r["slot"] in slots and team in (r["Home"], r["Away"]) for r in self.rows if r is not skip)

    def fits(self, r, day, cap=CAP, thursdays=THURSDAYS, prime=True):
        """Cette affiche peut-elle passer ce jour-là : repos de quatre jours au moins, pas trop de soirées ni de jeudis."""
        for t in (r["Home"], r["Away"]):
            before, after = self.of(t, r["Week"] - 1), self.of(t, r["Week"] + 1)
            if before and 7 + day - before["day"] < 4 or after and 7 + after["day"] - day < 4:
                return False
            if prime and self.count(t, skip=r) >= cap:
                return False
            if day == CAL.THURSDAY and self.count(t, ("tnf", "kickoff", "thanksgiving"), skip=r) >= thursdays:
                return False
        return True

    @staticmethod
    def put(r, slot, time=None):
        r["slot"], r["day"], r["time"] = slot, SLOTS[slot][1], time or SLOTS[slot][2]


def _legacy(year, week, games):
    """Jours d'une semaine déjà jouée sans programme : le tirage d'avant ce fichier, pour que le repos déjà compté reste vrai."""
    return CAL.drawn_days(year, week, games)


def build(save, done=0):
    """Programme complet de la saison ; les semaines jusqu'à `done` gardent les jours qu'elles ont eus."""
    year = int(save["year"])
    sched = pd.read_csv(f"Games/{year}/schedule.csv")
    ctx, rng = _context(save), random.Random(f"slate|{year}")
    kinds = sched["Type"] if "Type" in sched.columns else [""] * len(sched)
    rows = [{"Week": int(w), "GameId": g, "Home": h, "Away": a, "slot": "early", "day": CAL.SUNDAY, "time": "1:00 PM", "flexed": 0, "v": appeal(h, a, k, ctx) + rng.gauss(0, NOISE)}
            for w, g, h, a, k in zip(sched["Week"], sched["GameId"], sched["Home"], sched["Away"], kinds)]
    board, turkey = _Board(rows), thanksgiving_week(year, int(save.get("season_start_shift", 0) or 0))
    for week in range(1, int(sched["Week"].max()) + 1):
        games = sorted((r for r in rows if r["Week"] == week), key=lambda r: -r["v"])
        if week <= done:
            old = _legacy(year, week, [(r["Home"], r["Away"]) for r in games])
            for r in games:
                board.put(r, {CAL.THURSDAY: "tnf", CAL.MONDAY: "mnf"}.get(old[r["Home"]], "early"))
        elif week < LAST:
            _fill_week(board, games, week, turkey, ctx)
        if week <= done:
            for r in [r for r in games if r["slot"] == "early"][:1]:
                board.put(r, "snf")
        for r in [r for r in games if r["slot"] == "early"][:LATE_GAMES if week < LAST else 0]:
            board.put(r, "late")
    _write(year, pd.DataFrame(rows))
    return load(year)


def _fill_week(board, games, week, turkey, ctx):
    free = lambda: [r for r in games if r["slot"] == "early"]                      # noqa: E731
    def best(slot, key=lambda r: r["v"], time=None, **kw):
        for strict in (kw, {**kw, "cap": CAP_FLEX}):
            ok = [r for r in free() if board.fits(r, SLOTS[slot][1], **strict)]
            if ok:
                return board.put(max(ok, key=key), slot, time)
    lonely = lambda r: r["v"] + 0.45 * sum(board.count(t) == 0 for t in (r["Home"], r["Away"]))      # le jeudi sert aussi à montrer ceux qu'on ne voit jamais      # noqa: E731
    if week == 1:                                                                                    # le champion ouvre la saison, chez lui si le calendrier le permet
        best("kickoff", lambda r: r["v"] + 9 * (r["Home"] == ctx["champion"]) + 6 * (r["Away"] == ctx["champion"]))
    elif week == turkey:
        for i, time in enumerate(TURKEY_TIMES):
            host = TURKEY_HOSTS[i] if i < len(TURKEY_HOSTS) else None
            best("thanksgiving", lambda r, host=host: r["v"] + 9 * (r["Home"] == host), time)
    best("snf")
    best("mnf")
    if week not in (1, turkey):
        best("tnf", lonely)
    if week in SATURDAYS:
        for time in SAT_TIMES:
            best("sat", time=time)


def enabled(save):
    return bool(save.get("prime_time", True))


def ensure(save):
    """Le programme de la saison en cours, créé au besoin (nouvelle saison, ou partie commencée avant cette version)."""
    year = int(save["year"])
    if not os.path.exists(f"Games/{year}/schedule.csv"):
        return None
    t = load(year)
    if t is None and not enabled(save):                             # réglage coupé : les jours sont tirés au sort comme avant
        return None
    if t is None:
        t = build(save, done=int(save.get("week") or 0) if save.get("phase") == "season" else LAST if save.get("phase") == "season_done" else 0)
    return t


# ---------------------------------------------------------------- déplacements d'affiches
def on_week(save, week):
    """Après une semaine : affiches déplacées pour les semaines à venir, et affiches de la dernière semaine."""
    t = ensure(save)
    if t is None:
        return []
    year, week = int(save["year"]), int(week)
    sched = pd.read_csv(f"Games/{year}/schedule.csv")
    kind = dict(zip(sched["GameId"], sched["Type"])) if "Type" in sched.columns else {}
    ctx, now, dead = _context(save), _table(year), save.get("dead_teams") or []
    rows = t.to_dict("records")
    for r in rows:
        r["v"] = appeal(r["Home"], r["Away"], kind.get(r["GameId"], ""), ctx, now, dead)
    board, moved = _Board(rows), []
    for slot, (first, last, notice) in FLEX.items():
        w = week + notice
        if not first <= w <= last or w == thanksgiving_week(year, int(save.get("season_start_shift", 0) or 0)) and slot == "tnf":
            continue
        until, most = FLEX_LIMIT.get(slot, (0, 99))
        if w <= until and sum(r["flexed"] == 1 and r["slot"] == slot and r["Week"] <= until for r in rows) >= most:
            continue
        old = next((r for r in rows if r["Week"] == w and r["slot"] == slot), None)
        if old is None or old["flexed"]:
            continue
        ok = [r for r in rows if r["Week"] == w and r["slot"] in ("early", "late") and r["v"] > old["v"] + MARGIN and board.fits(r, SLOTS[slot][1], CAP_FLEX, THURSDAYS)]
        if ok:
            new = max(ok, key=lambda r: r["v"])
            back = (new["slot"], new["time"])
            board.put(new, slot)
            board.put(old, back[0], back[1])
            new["flexed"], old["flexed"] = 1, 2                                            # 1 : monté en prime time, 2 : renvoyé au dimanche après-midi
            moved.append((new, old, slot))
    if week == LAST - 1:
        final = sorted((r for r in rows if r["Week"] == LAST), key=lambda r: -r["v"])
        for r, (slot, time) in zip(final, (("snf", None), ("sat", SAT_TIMES[1]), ("sat", SAT_TIMES[0]))):
            board.put(r, slot, time)
        for r in final[3:3 + 2 * LATE_GAMES]:
            board.put(r, "late")
        moved += [(r, None, r["slot"]) for r in final[:3]]
    if moved:
        _write(year, pd.DataFrame(rows))
        _tell(save, week, moved)
    return moved


def _tell(save, week, moved):
    me = save.get("team")
    for new, old, slot in moved:
        where = SLOTS[slot][0]
        for r in (new, old):
            if r is None or me not in (r["Home"], r["Away"]):
                continue
            opp = r["Away"] if r["Home"] == me else r["Home"]
            text = f"Your week {r['Week']} game against the {opp} moves to {where}." if r is new else f"Your week {r['Week']} game against the {opp} loses its prime time spot: back to Sunday, {r['time']}."
            save.setdefault("notices", []).append({"year": int(save["year"]), "week": int(week), "text": text})


# ---------------------------------------------------------------- lecture par le reste du jeu
def date_of(save, week, day):
    return CAL.week1(int(save["year"]), int(save.get("season_start_shift", 0) or 0)) + dt.timedelta(weeks=int(week) - 1, days=int(day) - CAL.THURSDAY)


def label(slot):
    return SLOTS[slot][0] if slot in PRIME else ""


def by_game(save):
    """{GameId (texte): {slot, label, day, date, time, prime, flexed}} de la saison en cours."""
    t = ensure(save)
    if t is None:
        return {}
    out = {}
    for r in t.itertuples():
        d = date_of(save, r.Week, r.day)
        tbd = r.Week == LAST and int(save.get("week") or 0) < LAST - 1 and not save.get("regular_done")
        out[str(r.GameId)] = {"slot": r.slot, "label": label(r.slot), "day": DAY_NAMES[int(r.day)], "date": f"{d:%b} {d.day}", "time": "TBD" if tbd else r.time, "prime": r.slot in PRIME, "flexed": int(r.flexed)}
    return out


def showcase(save):
    """Les affiches de prime time de la semaine à venir, dans l'ordre."""
    t = ensure(save)
    if t is None:
        return []
    week = int(save.get("week") or 0) + 1
    info, order = by_game(save), {"12:30 PM": 0, "1:00 PM": 1, "4:25 PM": 2, "4:30 PM": 3}
    rows = [r for r in t.itertuples() if r.Week == week and r.slot in PRIME]
    return [{"home": r.Home, "away": r.Away, "week": week, **info[str(r.GameId)]} for r in sorted(rows, key=lambda r: (int(r.day), order.get(r.time, 9)))]


def of_game(save, game_id):
    return by_game(save).get(str(game_id)) or {}
