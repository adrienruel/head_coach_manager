"""
La vie du vestiaire : une équipe qui coule essaie de casser la spirale, une équipe qui survole a ses propres ennuis. Le moral ne suit donc plus tout droit les résultats.

  En bas    réunion entre joueurs, capitaine qui prend la parole, titulaire remis en cause, match piège contre un gros
  En haut   suffisance avant un petit, ego d'une vedette, coordinateur courtisé, fatigue

Pour les équipes IA, le staff choisit (d'autant mieux que son head coach sait tenir un groupe). Pour la vôtre, c'est un moment à trancher (Game/moments.py), deux par mois au plus ;
sans réponse, ou si le vestiaire est confié à vos adjoints, le staff tranche. Chaque choix peut marcher ou se retourner contre vous : les capitaines et le coach font la différence.
Un effet « match » ne vaut que pour le prochain match : il est rendu la semaine suivante (save["locker_undo"]).
"""
import os
import zlib

import numpy as np
import pandas as pd

from Game import memories, moments

EVERY = 2                                  # semaines au moins entre deux événements d'une même équipe : deux par mois au plus
CHANCE = 0.55                              # par semaine, quand le vestiaire s'y prête
LOW, HIGH = 53.0, 66.0                     # moral moyen des titulaires : la spirale, l'euphorie
BIG = 6.0                                  # écart de points par match entre deux équipes : gros contre petit
ASLEEP = 6.5                               # moral du prochain match perdu par une équipe qui se croit déjà gagnante ; bien secouée, elle le retrouve
BELOW = 7.0                                # points de forme sous le niveau attendu d'un titulaire de sa note : en dessous, tout le vestiaire le voit
HELP = 0.6                                 # part de l'effet quand le staff tranche à votre place


def _rng(save, week, team):
    return np.random.default_rng(zlib.crc32(f"locker-life-{save['year']}-{week}-{team}".encode()))


def _opt(key, text, odds, good, bad, line, sour, hint):
    """`odds` : chance que ça marche ; `good` / `bad` : effets ; `line` / `sour` : ce qu'on voit ; `hint` : ce qu'on sait avant de choisir (« + » ou « - » devant)."""
    return {"key": key, "text": text, "odds": float(np.clip(odds, 0.05, 0.95)), "good": good, "bad": bad, "line": line, "sour": sour, "hint": hint}


def _margins(year):
    path, out = f"Games/{year}/season_results.csv", {}
    if os.path.exists(path):
        for r in pd.read_csv(path).itertuples(index=False):
            d = float(r.Home_Score) - float(r.Away_Score)
            out.setdefault(r.Home, []).append(d)
            out.setdefault(r.Away, []).append(-d)
    return out


def _next(year, week):
    path = f"Games/{year}/schedule.csv"
    if not os.path.exists(path):
        return {}
    s = pd.read_csv(path)
    out = {}
    for r in s[s["Week"] == int(week) + 1].itertuples(index=False):
        out[r.Home], out[r.Away] = r.Away, r.Home
    return out


def _units(year):
    """{équipe: (rang à l'attaque, rang en défense)} aux points par match."""
    path = f"Games/{year}/season_results.csv"
    if not os.path.exists(path):
        return {}
    r = pd.read_csv(path)
    a = r.rename(columns={"Home": "t", "Home_Score": "f", "Away_Score": "a"})[["t", "f", "a"]]
    b = r.rename(columns={"Away": "t", "Away_Score": "f", "Home_Score": "a"})[["t", "f", "a"]]
    m = pd.concat([a, b]).groupby("t").mean()
    f, d = m["f"].rank(ascending=False, method="min").astype(int), m["a"].rank(method="min").astype(int)
    return {t: (int(f[t]), int(d[t])) for t in m.index}


def _courted(units, team, coaches):
    """(côté, rang, nom) du coordinateur que les autres équipes veulent : celui d'une des huit meilleures attaques ou défenses, ou None."""
    rank = units.get(team)
    if not rank or min(rank) > 8:
        return None
    side, role = ("offensive", "OC") if rank[0] <= rank[1] else ("defensive", "DC")
    coach = (coaches.get(team) or {}).get(role)
    return (side, min(rank), memories.nice(coach.name)) if coach else None


def _lines(year):
    """Statistiques de la saison par joueur (somme des matchs joués)."""
    path = f"Games/{year}/player_stats.csv"
    if not os.path.exists(path):
        return None
    df = pd.read_csv(path)
    df["player_id"] = df["player_id"].astype(str)
    num = df.select_dtypes("number").columns
    out = df.groupby("player_id")[list(num)].sum()
    out["n"], out["position"] = df.groupby("player_id").size(), df.groupby("player_id")["position"].first()
    return out


def _numbers(lines, pid):
    """Ses vrais chiffres, entre virgules (« , 31 catches for 340 yards in 9 games »), ou rien pour un poste sans chiffre parlant."""
    if lines is None or pid not in lines.index:
        return ""
    r = lines.loc[pid]
    v = lambda k: int(r.get(k, 0) or 0)      # noqa: E731
    text = {"QB": f"{v('pass_yds')} yards, {v('pass_td')} touchdowns and {v('int_thrown')} interceptions", "RB": f"{v('rush_yds')} yards on {v('rush_att')} carries",
            "WR": f"{v('rec')} catches for {v('rec_yds')} yards", "TE": f"{v('rec')} catches for {v('rec_yds')} yards", "OL": f"{v('press_allowed')} pressures and {v('sacks_allowed')} sacks allowed",
            "DL": f"{v('tackles')} tackles and {v('sacks')} sacks", "LB": f"{v('tackles')} tackles and {v('tfl')} for loss", "CB": f"{v('cov_yds')} yards allowed on {v('cov_targets')} targets",
            "S": f"{v('tackles')} tackles, {v('cov_yds')} yards allowed"}.get(str(r["position"]))
    return f" ({text} in {int(r['n'])} games)" if text else ""


def _streak(m):
    n = 0
    for d in reversed(m):
        if d == 0 or n and (d > 0) != (n > 0):
            break
        n += 1 if d > 0 else -1
    return n


# ---------------------------------------------------------------- les événements
def _scene(t, rng):
    """Ce qui arrive cette semaine dans ce vestiaire, ou None. `t` : état de l'équipe (voir on_week)."""
    lead, hc = t["lead"], t["hc"]                                            # -1 à 1 : les capitaines, la main du head coach
    cap, opp, low, high, pool = t["captain"], t["next"], t["morale"] < LOW, t["morale"] > HIGH, []
    all_, one = t["all"], lambda p, v: {p: v}      # noqa: E731
    if low or t["streak"] <= -3:
        pool.append((1.2, "meeting", "Closed door", f"{cap} has asked for the meeting room after practice. Players only. The assistants are looking at their shoes, and then at you.", [
            _opt("let", "Let them talk. It is their team too.", 0.55 + 0.30 * lead, {"morale": 7.0, "chem": 4.0}, {"morale": -3.5, "chem": -3.0},
                 f"It lasts an hour. {cap} comes out last and closes the door gently. Practice is loud the next day.", "It lasts ten minutes. Two groups come out, by two different doors.", "+Works with strong captains"),
            _opt("in", "Walk in and say it yourself.", 0.50 + 0.30 * hc, {"morale": 5.0, "chem": 1.0}, {"morale": -4.0},
                 "You say what everybody was thinking, starting with your own mistakes. Nobody looks at the clock.", "They listen politely. That is the worst part.", "+Works if the head coach holds his group"),
            _opt("no", "No meeting. We answer on the field.", 0.8, {"morale": 0.5}, {"morale": -2.0}, "The door stays open. The problem too, but it is Wednesday and there is work.", "They hold it anyway, in a parking lot.", "+Little risk, little to gain")]))
    if low and t["slump"]:
        p, name = t["slump"]
        pool.append((0.8, "bench", "A starter under fire", f"{name} has been below his level for weeks{t['slump_line']}, and the room knows it. Some are waiting to see whether the rules are the same for everybody.", [
            _opt("sit", "Somebody else takes the first reps this week.", 0.55 + 0.20 * hc + 0.15 * lead, {"morale": 4.0, "players": one(p, -9.0)}, {"morale": -2.5, "players": one(p, -14.0)},
                 "He takes it standing up, and the others work a little faster that day.", "He was their friend before he was a starter.", "-He will not like it"),
            _opt("back", "He is my guy. I say it in front of everybody.", 0.55, {"morale": 1.0, "players": one(p, 12.0)}, {"morale": -3.0, "players": one(p, 6.0)},
                 "He does not say thank you. He stays an hour after practice.", "The ones who play well for nothing took note.", "+He will remember it"),
            _opt("quiet", "A word in my office, nobody needs to know.", 0.7, {"players": one(p, 5.0)}, {"players": one(p, -3.0)}, "He nods. We will see on Sunday.", "By noon everybody knows.", "+Little risk")]))
    if (low or t["streak"] <= -2) and opp and t["gap"] <= -BIG:
        pool.append((1.5, "trap", f"Nobody expects us to beat the {opp}", f"The {opp} are next, and the papers have already counted the win. {cap} pinned the article above the water fountain.", [
            _opt("circle", "Circle the date. This is our season, right there.", 0.55 + 0.20 * lead + 0.15 * hc, {"match": 13.0, "chem": 2.0}, {"match": -3.0, "morale": -2.0},
                 "Nobody jokes this week. You have not seen a practice like that since August.", "By Friday they are more nervous than angry.", "+One big push for this game"),
            _opt("loose", "Nothing to lose. Let's have fun and try things.", 0.65, {"match": 7.0}, {"match": -1.0}, "The music is back in the locker room. The special plays come out of the drawer.", "They had fun. That was about it.", "+A lighter push, less risk"),
            _opt("plain", "One game like the others.", 0.9, {"morale": 0.5}, {"morale": -0.5}, "Same schedule, same words. It reassures some of them.", "Same schedule, same words.", "+No risk")]))
    if low and not pool:
        pool.append((1.0, "captain", f"{cap} speaks up", f"{cap} stood up at the end of practice, helmet in hand. He said it was not the plays, it was them. Now they are looking at you.", [
            _opt("follow", "He said it better than I would. Practice is over.", 0.60 + 0.30 * lead, {"morale": 5.0, "chem": 2.0}, {"morale": -2.0}, "They leave together. That had not happened in a month.", "A few of them think he should look at his own film first.", "+Works with strong captains"),
            _opt("add", "Good. Then we run it again until it is clean.", 0.50 + 0.30 * hc, {"morale": 3.0, "match": 4.0}, {"morale": -4.0}, "Twenty more minutes, and nobody walks.", "Twenty more minutes. You lost them after five.", "+Works if the head coach holds his group")]))
    if high and opp and t["gap"] >= BIG and t["streak"] >= 2:
        pool.append((1.6, "sleep", "Too easy", f"The {opp} are next. Somebody already asked what time the plane lands on Sunday night. Practice was clean, and half asleep.", [
            _opt("hard", "Full pads on Thursday. All of you.", 0.60 + 0.25 * hc, {"morale": -1.5, "match": ASLEEP}, {"morale": -4.0, "match": 0.5 * ASLEEP}, "They hate you until Saturday. Then they are ready.", "They hate you, and they are tired.", "-They will complain"),
            _opt("tape", "Show them the last favorite that fell.", 0.50 + 0.35 * lead, {"match": ASLEEP}, {}, f"{cap} turns the lights back on himself. \"Seen enough?\"", "Somebody laughs during the film.", "+Works with strong captains"),
            _opt("enjoy", "They earned it. Let them smile.", 0.35, {"morale": 1.5, "match": ASLEEP}, {"match": -ASLEEP}, "They smile, and they know what day it is.", "On Sunday, the first drive looks like a walkthrough.", "-They may not show up on Sunday")]))
    if high and t["star"]:
        p, name = t["star"]
        pool.append((0.9, "ego", f"{name} wants more", f"{name} waited for the room to empty. The team is winning, but his numbers are not what they should be{t['star_line']}, and his agent can count.", [
            _opt("feed", "We will get you the ball. You have my word.", 0.60, {"players": one(p, 8.0), "morale": -1.0}, {"players": one(p, 3.0), "morale": -3.0}, "He leaves with a smile. The others saw the smile.", "By Friday three more players want to see you.", "+He will be happy"),
            _opt("team", "The team wins. That is your number.", 0.45 + 0.25 * hc + 0.20 * lead, {"players": one(p, -3.0), "chem": 2.0}, {"players": one(p, -13.0), "chem": -1.5}, "He takes a second. \"Fair enough, coach.\"", "He says yes, coach. He does not say it to the reporters.", "-He may take it badly"),
            _opt("friend", f"Ask {cap} to have a word with him.", 0.50 + 0.40 * lead, {"chem": 1.0}, {"players": one(p, -7.0), "chem": -1.0}, "They had dinner. Nobody heard about it again.", "Now it is a problem between two players.", "+Works with strong captains")]))
    if high and t["wins"] >= 6 and t["week"] >= 9 and t["unit"]:
        side = t["unit"][0]
        pool.append((0.7, "courted", "Everybody wants our coordinator", f"Your {side[:-3]}se ranks #{t['unit'][1]} in points {"scored" if side == "offensive" else "allowed"}, and two teams have asked about {t['unit'][2]}, your {side} coordinator. He told you before you read it, which is to his credit. He has not slept much either.", [
            _opt("talk", "Listen to them. You have earned it.", 0.60, {"chem": 2.0}, {"match": -8.0}, "He takes one call, then goes back to his film.", "He is on the phone during the walkthrough.", "-He may have his mind elsewhere this week"),
            _opt("wait", "In January. Until then you are ours.", 0.55 + 0.30 * hc, {"morale": 0.5}, {"chem": -4.0}, "\"January, then.\" He shakes your hand.", "He stays, a little further down the hall.", "-He may resent it")]))
    if high and t["streak"] >= 4 and t["worn"]:
        pool.append((0.8, "tired", "Heavy legs", f"{t['streak']} wins in a row, and everybody wants to beat you now. The physio has a list, and it is longer than last week's.", [
            _opt("rest", "Two days off. Go home, see your kids.", 0.75, {"wear": -5.0, "chem": 1.0}, {"wear": -5.0, "match": -7.0}, "They come back with their legs and their appetite.", "They come back on Wednesday as if it were Monday.", "+Legs recover"),
            _opt("push", "We rest in February.", 0.35 + 0.30 * hc + 0.20 * lead, {"chem": 1.0}, {"morale": -6.0}, "Nobody complains out loud. Winning helps.", "The room is quieter than it should be after a win.", "-The group may pay for it")]))
    if not pool:
        return None
    w = np.array([x[0] for x in pool])
    _, key, title, text, options = pool[int(rng.choice(len(pool), p=w / w.sum()))]
    return {"key": key, "title": title, "text": text, "options": options, "base": {"match": -ASLEEP} if key == "sleep" else {}}


def _worth(fx):
    return fx.get("morale", 0.0) + 0.5 * fx.get("match", 0.0) + 0.5 * fx.get("chem", 0.0) - 0.3 * fx.get("wear", 0.0) + 0.05 * sum((fx.get("players") or {}).values())


def _staff_pick(options, hc, rng):
    """Le choix d'un staff : le meilleur pari, vu plus ou moins clairement."""
    noise = 3.0 * (1.0 - 0.6 * hc)
    return max(options, key=lambda o: o["odds"] * _worth(o["good"]) + (1.0 - o["odds"]) * _worth(o["bad"]) + rng.normal(0.0, noise))


# ---------------------------------------------------------------- la semaine
def on_week(save, week, players, staff=None, playoffs=False):
    """Après les matchs de la semaine : rend les effets d'un seul match, puis fait vivre chaque vestiaire. `players` : effectifs (player_id, team_name, starter, grade, position, name)."""
    from Game import chemistry, delegation, modes
    if not chemistry.on():
        return
    settle(save, players)
    if playoffs:
        return
    status = chemistry.load_status()
    if status.empty or "morale" not in status.columns:
        return
    st = status.assign(player_id=status["player_id"].astype(str)).drop_duplicates("player_id").set_index("player_id")
    morale, form = st["morale"].fillna(chemistry.MORALE_START).to_dict(), st["production"].fillna(50.0).to_dict() if "production" in st.columns else {}
    chem = chemistry.load().set_index("Team") if len(chemistry.load()) else None
    margins, following = _margins(save["year"]), _next(save["year"], week)
    level = {t: float(np.sum(v)) / (len(v) + 3.0) for t, v in margins.items()}
    last = dict(save.get("locker_life") or {})
    mine = save.get("team") if modes.controls_coach(save) and not delegation.is_delegated(save, "locker") and not save.get("unemployed") else None
    from FootballEngine import roster
    from Game import player_status as PS
    coaches, units, lines = roster.coach_table(), _units(save["year"]), _lines(save["year"])
    played = st["games"].fillna(0).to_dict() if "games" in st.columns else {}
    wear = st["wear"].fillna(0.0).to_dict() if "wear" in st.columns else {}
    everyone, log = {"players": {}, "chem": {}, "wear": {}}, []
    frame = players.drop_duplicates("player_id").assign(player_id=lambda d: d["player_id"].astype(str))
    on = frame[frame["starter"].astype(bool)]
    by = on.groupby("position")["grade"].agg(["mean", "std"]).replace(0, 1).fillna(1)
    par = {p: 50.0 + PS.PRODUCTION_SKILL_WEIGHT * (float(g) - by["mean"][pos]) / by["std"][pos] for p, g, pos in zip(on["player_id"], on["grade"], on["position"])}
    wear_mean = float(np.mean([wear.get(p, 0.0) for p in on["player_id"]])) if len(on) else 0.0
    for team, squad in frame.groupby("team_name"):
        if int(week) - last.get(team, -99) < EVERY or not margins.get(team):
            continue
        rng = _rng(save, week, team)
        if rng.random() >= CHANCE:
            continue
        starters = squad[squad["starter"].astype(bool)]
        if starters.empty:
            continue
        mood = [morale.get(p, 60.0) for p in starters["player_id"]]
        ids, names = squad["player_id"].tolist(), squad.set_index("player_id")["name"].to_dict()
        under = {p: form.get(p, 50.0) - par.get(p, 50.0) for p in starters["player_id"]}                # forme mesurée sur ses matchs, contre ce que vaut un joueur de son niveau
        worst = min(starters["player_id"], key=lambda p: (under[p], p))
        slump = form.get(worst, 50.0) < 43.0 and under[worst] < -BELOW and played.get(worst, 0) >= 4
        stars = starters[starters["position"].isin(("WR", "RB", "TE"))].sort_values("grade", ascending=False)["player_id"].tolist()[:2]
        lead = float(chem["leaders"].get(team, 65.0)) if chem is not None and team in chem.index else 65.0
        opp = following.get(team)
        caps = _captain(save, team, starters)
        t = {"all": ids, "morale": float(np.mean(mood)), "streak": _streak(margins[team]), "wins": sum(d > 0 for d in margins[team]), "week": int(week), "next": opp, "pick": float(rng.random()),
             "gap": level.get(team, 0.0) - level.get(opp, 0.0), "lead": float(np.clip((lead - 65.0) / 25.0, -1.0, 1.0)), "hc": float(np.clip((staff or {}).get(team, {}).get("chemistry", 0.0) / 1.5, -1.0, 1.0)),
             "captain": memories.nice(names.get(caps, "The captain")), "slump": (worst, memories.nice(names[worst])) if slump else None, "slump_line": _numbers(lines, worst) if slump else "",
             "unit": _courted(units, team, coaches), "worn": float(np.mean([wear.get(p, 0.0) for p in starters["player_id"]])) > wear_mean + 1.0,
             "star": next(((p, memories.nice(names[p])) for p in stars if under[p] < -4.0 and played.get(p, 0) >= 4), None)}
        t["star_line"] = _numbers(lines, t["star"][0]) if t["star"] else ""
        scene = _scene(t, rng)
        if scene is None:
            continue
        last[team] = int(week)
        for o in scene["options"]:
            o["ok"] = bool(rng.random() < o["odds"])
        if scene["base"]:                                                     # sans rien faire, elle entre sur le terrain endormie
            _spread(everyone, team, ids, scene["base"], 1.0, save)
        if team == mine and moments.push(save, _moment(save, week, scene)):
            log.append((team, scene["key"], "yours", ""))
            continue
        o = _staff_pick(scene["options"], t["hc"], rng)
        _spread(everyone, team, ids, _fx(o), 1.0 if team != mine else HELP, save)
        log.append((team, scene["key"], o["key"], int(o["ok"])))
    save["locker_life"] = last
    _write(everyone)
    if log and os.path.isdir(f"Games/{save['year']}"):                        # journal (mesure du health check)
        path = f"Games/{save['year']}/locker_life.csv"
        pd.DataFrame(log, columns=["Team", "Event", "Choice", "Worked"]).assign(Week=int(week)).to_csv(path, mode="a", header=not os.path.exists(path), index=False)


def _captain(save, team, starters):
    if team == save.get("team") and save.get("captains"):
        c = next((str(p) for p in save["captains"] if str(p) in set(starters["player_id"])), None)
        if c:
            return c
    from FootballEngine import knowledge as KN
    return max(starters["player_id"], key=lambda p: (KN.leadership(p, 5.0), p))


def _fx(o):
    return o["good"] if o["ok"] else o["bad"]


def _moment(save, week, scene):
    opts = [{"tone": o["key"], "text": o["text"], "fx": _fx(o), "line": o["line"] if o["ok"] else o["sour"], "hints": [{"text": o["hint"][1:].strip(), "good": o["hint"][0] == "+", "big": False}],
             "odds": round(o["odds"], 2)} for o in scene["options"]]
    return {"id": f"locker-{save['year']}-{int(week)}", "kind": "ritual", "topic": "locker", "title": scene["title"], "place": "Locker room", "steps": [{"by": "", "text": scene["text"], "options": opts}]}


def _spread(out, team, ids, fx, scale, save):
    """Range les effets d'un choix : moral de chacun, cohésion, usure, et ce qu'il faudra rendre après le match."""
    push = float(fx.get("match", 0.0)) * scale
    for p in ids:
        v = (float(fx.get("morale", 0.0)) + float((fx.get("players") or {}).get(p, 0.0))) * scale + push
        if v:
            out["players"][p] = out["players"].get(p, 0.0) + v
        if fx.get("wear"):
            out["wear"][p] = float(fx["wear"]) * scale
    if fx.get("chem"):
        out["chem"][team] = float(fx["chem"]) * scale
    if push:
        undo = save.setdefault("locker_undo", {})
        undo[team] = round(undo.get(team, 0.0) + push, 2)


def _write(out):
    from Game import chemistry
    from Game.special_skills import _add_morale
    _add_morale(out["players"])
    if out["wear"]:
        st = chemistry.load_status()
        d = st["player_id"].astype(str).map(out["wear"]).fillna(0.0)
        if "wear" in st.columns:
            st["wear"] = (st["wear"].fillna(0.0).astype(float) + d).clip(lower=0.0).round(2)
            chemistry.write_status(st)
    if out["chem"]:
        c = chemistry.load()
        if len(c):
            c["chemistry"] = (c["chemistry"].astype(float) + c["Team"].map(out["chem"]).fillna(0.0)).clip(15.0, 95.0).round(1)
            c.to_csv(chemistry.CHEMISTRY_PATH, index=False)


def settle(save, players):
    """Le match est joué : l'élan (ou la suffisance) qui ne valait que pour lui s'en va."""
    undo = save.pop("locker_undo", None)
    if not undo:
        return
    from Game.special_skills import _add_morale
    teams = players.drop_duplicates("player_id")
    _add_morale({str(p): -undo[t] for p, t in zip(teams["player_id"], teams["team_name"]) if undo.get(t)})


def feel(save, fx, scale=1.0):
    """Vos choix (Game/moments.apply) : l'effet sur le prochain match et sur l'usure. Rend ce qu'on en voit."""
    out, seen, ids = {"players": {}, "chem": {}, "wear": {}}, [], [str(p) for p in moments._roster(save)]
    _spread(out, save["team"], ids, {k: fx[k] for k in ("match", "wear") if fx.get(k)}, scale, save)
    _write(out)
    if fx.get("match"):
        seen.append(("They are ready for this one" if fx["match"] > 0 else "Their minds are not on this game", fx["match"] > 0))
    if fx.get("wear"):
        seen.append(("Fresh legs" if fx["wear"] < 0 else "Heavy legs", fx["wear"] < 0))
    return seen


def skipped(save, m):
    """Personne n'a répondu : le staff a tranché comme il a pu (le match est déjà joué : rien de plus pour lui)."""
    opts = m["steps"][m["i"]]["options"]
    o = max(opts, key=lambda x: x.get("odds", 0.5))
    moments.apply(save, {k: v for k, v in o["fx"].items() if k != "match"}, HELP)
