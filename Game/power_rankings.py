"""
Power rankings : les 32 équipes classées par la presse, une première fois quand la présaison est finie, puis après chaque semaine (et chaque ronde de playoffs).

Une note en points d'écart sur terrain neutre : au départ l'effectif titulaire valide, le bilan de l'an passé et un peu la présaison ; puis les résultats prennent le dessus
(écarts de points plafonnés, corrigés de l'adversaire, les matchs récents pèsent plus) et le bilan. Un titulaire blessé compte tout de suite, surtout un QB.
Avis de journalistes : aucun effet sur le jeu, et jamais une note chiffrée de joueur. Gardé dans save["power_rankings"] ; réglage dans My Profile > Game version.
Sans club suivi (Health check, ligue simulée seule), rien n'est calculé.
"""
import os
import zlib

import numpy as np
import pandas as pd

from Game.core import load_status, teams_info

POSITION = {"QB": 3.0, "WR": 1.3, "RB": 0.9, "FB": 0.3, "TE": 1.0, "OL": 1.2, "DL": 1.4, "LB": 1.1, "CB": 1.3, "S": 1.0, "K": 0.4, "P": 0.3}      # même poids que l'objectif du propriétaire
ROSTER_PTS = 4.5                  # points par écart-type d'effectif
LAST_YEAR = 5.0                   # points entre une saison à 0 et une saison à 50 % de victoires
PRESEASON_W = 0.25                # poids d'un match de présaison
PRIOR_W = 5.0                     # l'avis de départ vaut cinq matchs
FADE = 0.95                       # un match pèse 5 % de moins chaque semaine qui passe
CAP, HOME_PTS = 21.0, 1.8         # écart plafonné, avantage du terrain
RECORD_PTS = 7.0                  # le bilan compte aussi : une équipe qui gagne serré reste devant
UNITS = {"QB": ("quarterback play", ("QB",)), "RB": ("backfield", ("RB",)), "REC": ("receiving corps", ("WR", "TE")), "OL": ("offensive line", ("OL",)), "DL": ("pass rush", ("DL",)),
         "LB": ("linebackers", ("LB",)), "DB": ("secondary", ("CB", "S"))}
PLAYOFFS = (("wildcard_round_results", "Wild card round"), ("divisional_round_results", "Divisional round"), ("conference_round_results", "Conference championships"), ("super_bowl_result", "Super Bowl"))


def enabled(save):
    return bool(save.get("rankings", True))


# ---------------------------------------------------------------- faits
def _games(year):
    """Matchs joués cette saison, dans l'ordre : (semaine, domicile, extérieur, points, points). Les playoffs suivent la saison régulière."""
    path = f"Games/{year}/season_results.csv"
    out = []
    if not os.path.exists(path):
        return out
    res, sched = pd.read_csv(path), pd.read_csv(f"Games/{year}/schedule.csv")
    out = [(int(w), r.Home, r.Away, int(r.Home_Score), int(r.Away_Score)) for r, w in zip(res.itertuples(), sched["Week"])]
    last = int(sched["Week"].max())
    for i, (f, _) in enumerate(PLAYOFFS):
        if os.path.exists(f"Games/{year}/{f}.csv"):
            out += [(last + 1 + i, r.Home, r.Away, int(r.Home_Score), int(r.Away_Score)) for r in pd.read_csv(f"Games/{year}/{f}.csv").itertuples()]
    return out


def _last_regular(year):
    path = f"Games/{year}/schedule.csv"
    return int(pd.read_csv(path)["Week"].max()) if os.path.exists(path) else 18


def _roster(save):
    """({équipe: force de l'effectif valide, en écarts-types}, {équipe: {unité: rang dans la ligue}}, {équipe: [titulaires blessés importants]})."""
    from Game.season import _roster_players
    p = _roster_players(save)
    status = load_status()
    hurt = set(status[status["injured_weeks"] > 0]["player_id"]) if len(status) else set()
    out = {t: [(r.position, " ".join(str(r.name).split())) for r in g.itertuples(index=False)] for t, g in p[p["starter"] & p["player_id"].isin(hurt)].rename_axis(None).groupby("team_name")}
    from Game import economy
    fit = p[~p["player_id"].isin(hurt)].sort_values("grade", ascending=False)
    fit = fit[fit.groupby(["team_name", "position"]).cumcount() < fit["position"].map(economy.STARTERS).fillna(1)]
    w = fit["position"].map(POSITION).fillna(0.5)
    level = (fit["grade"] * w).groupby(fit["team_name"]).sum() / w.groupby(fit["team_name"]).sum()
    level = (level - level.mean()) / (level.std() or 1.0)
    ranks = {}
    for k, (_, pos) in UNITS.items():
        for t, r in fit[fit["position"].isin(pos)].groupby("team_name")["grade"].mean().rank(ascending=False, method="first").items():
            ranks.setdefault(t, {})[k] = int(r)
    return level.to_dict(), ranks, out


def _last_year(year):
    path = f"Games/{int(year) - 1}/season_standings.csv"
    if not os.path.exists(path):
        return {}
    return {r.Team: (int(r.Wins), int(r.Losses)) for r in pd.read_csv(path).itertuples()}


# ---------------------------------------------------------------- note
def rate(teams, prior, games, now):
    """{équipe: note en points}. games : [(semaine, domicile, extérieur, points, points)] ; `now` : la dernière semaine jouée."""
    at = {t: i for i, t in enumerate(teams)}
    base = np.array([prior.get(t, 0.0) for t in teams])
    r = base.copy()
    W, L = np.zeros(len(teams)), np.zeros(len(teams))
    rows = []
    for week, h, a, hs, as_ in games:
        if h not in at or a not in at:
            continue
        m = float(np.clip(hs - as_ - HOME_PTS, -CAP, CAP))
        rows.append((at[h], at[a], m, FADE ** max(0, now - week)))
        W[at[h]] += 1.0 if hs > as_ else 0.5 if hs == as_ else 0.0
        W[at[a]] += 1.0 if as_ > hs else 0.5 if hs == as_ else 0.0
        L[at[h]] += 1
        L[at[a]] += 1
    for _ in range(40):
        num, den = PRIOR_W * base, np.full(len(teams), PRIOR_W)
        for h, a, m, w in rows:
            num[h] += w * (m + r[a])
            num[a] += w * (r[h] - m)
            den[h] += w
            den[a] += w
        r = num / den
    n = L
    pct = np.where(n > 0, W / np.maximum(n, 1), 0.5)
    return dict(zip(teams, r + RECORD_PTS * (pct - 0.5) * n / (n + 4.0)))


# ---------------------------------------------------------------- une phrase par équipe
def _say(options, *seed):
    return options[zlib.crc32("|".join(map(str, seed)).encode()) % len(options)]


def _streak(mine):
    n = 0
    for d in reversed(mine):
        if d == 0 or n and (d > 0) != (n > 0):
            break
        n += 1 if d > 0 else -1
    return n


def _unit_text(units, year, team, week, good):
    if not units:
        return ""
    ranked = sorted(units.items(), key=lambda x: x[1])
    k, r = ranked[0] if good else ranked[-1]
    name = UNITS[k][0]
    if good and r <= 6:
        return _say([f"Nobody wants to face that {name}." if r <= 2 else f"The {name} carries them.", f"The {name} ranks among the best in the league.", f"It starts with the {name}."], year, team, week, "u") if k != "LB" \
            else _say(["The linebackers clean up everything.", "It starts with the linebackers."], year, team, week, "u")
    if not good and r >= 26:
        return _say([f"The {name} still looks thin.", f"Questions remain about the {name}.", f"The {name} will cost them games."], year, team, week, "u") if k != "LB" \
            else _say(["The linebackers still look thin.", "Questions remain about the linebackers."], year, team, week, "u")
    return ""


def _text(team, rank, prev, year, week, last, streak, units, hurt, before, final):
    """Une ou deux phrases, tirées des faits."""
    out = []
    qb = any(p == "QB" for p, _ in hurt)
    if final:
        out.append(final)
    elif last:
        opp, us, them, home = last
        d = us - them
        if d == 0:
            out.append(f"A {us}-{them} tie with the {opp} settled nothing.")
        elif d >= 17:
            out.append(_say([f"They took the {opp} apart, {us}-{them}.", f"{us}-{them} against the {opp}, and it was not that close."], year, team, week))
        elif d > 0:
            out.append(_say([f"Beat the {opp} {us}-{them}.", f"Got past the {opp}, {us}-{them}.", f"{us}-{them} over the {opp}{'' if home else ' on the road'}."], year, team, week))
        elif d <= -17:
            out.append(_say([f"Run off the field by the {opp}, {them}-{us}.", f"The {opp} put {them} on them. Ugly."], year, team, week))
        else:
            out.append(_say([f"Lost {them}-{us} to the {opp}.", f"The {opp} got them, {them}-{us}.", f"Came up short against the {opp}, {them}-{us}."], year, team, week))
        if abs(streak) >= 3:
            out.append(f"That is {abs(streak)} straight {'wins' if streak > 0 else 'losses'}.")
    elif week and not final:
        out.append("A week off to heal and think.")
    elif before:
        w, lo = before
        out.append(_say([f"{w}-{lo} last year, and expectations to match.", f"They went {w}-{lo} last season."], year, team) if w >= 10 else
                   _say([f"A {w}-{lo} season is behind them.", f"{w}-{lo} last year. They think they are better than that."], year, team) if w >= 6 else
                   _say([f"{w}-{lo} last year. It can only go up.", f"Last season's {w}-{lo} still hurts."], year, team))
    if qb and not final:
        out.append("Their starting quarterback is out, and it shows." if week else "Their starting quarterback is hurt.")
    elif len(out) < 2 and not final:
        extra = _unit_text(units, year, team, week, rank <= 16) or (_unit_text(units, year, team, week, rank > 16) if not last else "")
        if extra:
            out.append(extra)
        elif not last and rank <= 5:
            out.append("A complete team, with few holes.")
    return " ".join(out[:2])


def _january(team, year, now, mine, last_regular):
    """Pendant les playoffs, une équipe qui n'a pas joué cette semaine : éliminée, au repos, ou devant la télévision. "" si elle a joué."""
    if now <= last_regular or not mine or mine[-1][5] == now:
        return ""
    if mine[-1][5] > last_regular:                                            # elle a joué un tour, puis plus rien
        return f"Their run ended in the {PLAYOFFS[mine[-1][5] - last_regular - 1][1].lower().rstrip('s')}."
    path = f"Games/{year}/playoffs_seeding.csv"
    if now == last_regular + 1 and os.path.exists(path) and team in set(pd.read_csv(path)["Team"]):
        return "They earned the bye, and a week to rest."
    return _say(["They watched the playoffs on television.", "No playoffs. The work for next year has started.", "Their season ended early, and they know why."], year, team)


# ---------------------------------------------------------------- classement
def _finals(year):
    """Après le Super Bowl : {champion, finaliste}."""
    path = f"Games/{year}/super_bowl_result.csv"
    if not os.path.exists(path):
        return {}
    r = pd.read_csv(path).iloc[0]
    won = r["Home"] if r["Home_Score"] > r["Away_Score"] else r["Away"]
    lost = r["Away"] if won == r["Home"] else r["Home"]
    return {won: "Champions. There is nothing left to argue about.", lost: "One win short of everything."}


def build(save, old=None):
    """Classement du moment ; `old` : le précédent, pour les mouvements."""
    year, info = int(save["year"]), teams_info()
    teams = info["Team"].tolist()
    games = _games(year)
    now = max((g[0] for g in games), default=0)
    level, units, hurt = _roster(save)
    before = _last_year(year)
    prior = {t: ROSTER_PTS * level.get(t, 0.0) + (LAST_YEAR * 2 * (before[t][0] / max(1, sum(before[t])) - 0.5) * 0.5 if t in before else 0.0) for t in teams}
    for g in (save.get("preseason") or {}).get("games") or [] if (save.get("preseason") or {}).get("year") == year else []:
        d = float(np.clip(g.get("home_score", 0) - g.get("away_score", 0), -CAP, CAP)) * PRESEASON_W / 3
        if g.get("home") in prior and g.get("away") in prior:
            prior[g["home"]] += d
            prior[g["away"]] -= d
    score = rate(teams, prior, games, now)
    finals = _finals(year)
    order = sorted(teams, key=lambda t: (-(list(finals)[:1] == [t]), -score[t], t))
    old = old if old and old.get("year") == year else None
    prev = {r["team"]: r["rank"] for r in (old or {}).get("rows", [])}
    if old and old.get("week") == now:                                        # recalculé la même semaine : les mouvements restent ceux d'avant
        prev = {r["team"]: r["prev"] for r in old["rows"] if r.get("prev")}
    hist = {t: list(v) for t, v in ((old or {}).get("history") or {}).items()}
    last_regular = _last_regular(year)
    rows = []
    for i, t in enumerate(order):
        mine = [((h, a, hs, as_) if h == t else (a, h, as_, hs)) + (h == t, w) for w, h, a, hs, as_ in games if t in (h, a)]
        diffs = [m[2] - m[3] for m in mine]
        won = [d for d, m in zip(diffs, mine) if m[5] <= last_regular]                          # le bilan affiché : la saison régulière
        rec = [sum(d > 0 for d in won), sum(d < 0 for d in won), sum(d == 0 for d in won)]
        last = next(((m[1], m[2], m[3], m[4]) for m in reversed(mine) if m[5] == now), None)
        rows.append({"team": t, "rank": i + 1, "prev": prev.get(t), "record": f"{rec[0]}-{rec[1]}" + (f"-{rec[2]}" if rec[2] else "") if games else "",
                     "text": _text(t, i + 1, prev.get(t), year, now, last, _streak(diffs), units.get(t, {}), hurt.get(t, []), before.get(t) if not games else None,
                                   finals.get(t) or _january(t, year, now, mine, last_regular))})
        h = hist.setdefault(t, [])
        if not (old and old.get("week") == now):
            h.append(i + 1)
        elif h:
            h[-1] = i + 1
        else:
            h.append(i + 1)
    return {"year": year, "week": now, "label": _label(year, now, finals), "rows": rows, "history": hist}


def _label(year, now, finals):
    if finals:
        return f"Final rankings, {year}"
    if not now:
        return f"Preseason rankings, {year}"
    last = _last_regular(year)
    return f"After week {now}" if now <= last else f"After the {PLAYOFFS[now - last - 1][1].lower()}"


def update(save):
    """Après la présaison, puis après chaque semaine : range le nouveau classement dans la sauvegarde (écrite par l'appelant)."""
    if not (enabled(save) and save.get("team")):
        return None
    save["power_rankings"] = build(save, save.get("power_rankings"))
    return save["power_rankings"]


def _ready(save):
    """Y a-t-il un classement à montrer aujourd'hui ? (la première parution attend la fin de la présaison)"""
    if save.get("phase") == "season":
        return True
    from Game import preseason
    return save.get("phase") == "preseason" and preseason.step(save) >= len(preseason.STEPS)


def view(save):
    if not enabled(save):
        return {"on": False}
    d = save.get("power_rankings")
    if save.get("team") and _ready(save) and (not d or d["year"] != int(save["year"])):         # partie commencée avant cette nouveauté, ou présaison à peine finie
        d = build(save)
    if not d:
        return {"on": True, "rows": [], "team": save.get("team")}
    moved = [r for r in d["rows"] if r.get("prev") and r["prev"] != r["rank"]]
    up, down = max(moved, key=lambda r: r["prev"] - r["rank"], default=None), min(moved, key=lambda r: r["prev"] - r["rank"], default=None)
    pick = lambda r, s: {"team": r["team"], "by": abs(r["prev"] - r["rank"]), "rank": r["rank"]} if r and (r["prev"] - r["rank"]) * s > 0 else None      # noqa: E731
    return {"on": True, "team": save.get("team"), "year": d["year"], "week": d["week"], "label": d["label"], "rows": [{**r, "path": d["history"].get(r["team"], [])} for r in d["rows"]],
            "riser": pick(up, 1), "faller": pick(down, -1)}
