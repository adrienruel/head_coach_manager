"""
Réputations (Specs/spec_personnages_vivants.md, lot 3) : tags, rachat et rechute, surnoms.

Un tag dit ce qu'on a OBSERVÉ d'un joueur, jamais un trait caché tout seul : le trait doit être marqué ET des preuves doivent s'être accumulées (fins de match serrées, capitanat,
prolongation, blessures...). Il donne le ton des articles et du commentaire, sans aucun bonus. Seul le rachat change quelque chose : le risque d'incident (Game/conduct.py).

État de la partie : Players/personas.csv (player_id, name, data en JSON), repris dans les sauvegardes et les presets. Une sauvegarde sans ce fichier démarre vide : seuls les
joueurs déjà suspendus sont repris du journal de conduite. Se désactive : save["personas"] = False (Season > Settings), ou PERSONAS=off.
"""
import json
import os
import random

import pandas as pd

from FootballEngine.events import fumble_roles
from Game import nicknames

PATH = "Players/personas.csv"
SHOWN = 2                                       # tags affichés au plus

# id -> (libellé, ton good / bad / neutral, ce que la presse peut en dire). L'ordre est celui de l'affichage.
TAGS = {
    "relapsed": ("Back in trouble", "bad", "broke his promises after a clean stretch"),
    "troubled": ("Troubled", "bad", "his name comes with a file"),
    "comeback": ("Comeback story", "good", "came all the way back from a long injury"),
    "settled": ("Settled down", "good", "left his troubles behind years ago"),
    "reformed": ("Turned the page", "good", "says he is a different man, and has behaved like one"),
    "clutch": ("Ice in his veins", "good", "is at his best when a close game is about to end"),
    "shrinks": ("Shrinks late", "bad", "disappears when a close game is about to end"),
    "leader": ("Locker room boss", "good", "runs the locker room"),
    "glass": ("Made of glass", "bad", "cannot stay on the field"),
    "loyal": ("One-team man", "good", "chose to stay when he could have left"),
    "mercenary": ("Hired gun", "bad", "goes where the money is"),
    "metronome": ("Metronome", "good", "gives the same game every Sunday"),
    "streaky": ("Hot and cold", "neutral", "is brilliant one week and invisible the next"),
    "worker": ("First one in", "good", "outworks everybody in the building"),
    "coaster": ("Coasting", "bad", "lives off his talent"),
    "thin": ("Thin-skinned", "neutral", "takes everything to heart"),
}
CONDUCT = ("troubled", "reformed", "relapsed", "settled")

# seuils des traits cachés et preuves demandées (calés sur des saisons simulées : quelques tags par équipe, pas plus)
CLUTCH, SHRINKS, LATE_GOOD, LATE_BAD = 70.0, 32.0, 6, 5          # points de fins de match serrées : voir late_plays
LEADER, LEADER_EXP = 84.0, 4
METRONOME, STREAKY = 91.0, 45.0
WORKER, WORKER_GAIN, COASTER, COASTER_GAIN = 86.0, 1.5, 38.0, 0.3
LOYAL, MERCENARY = 78.0, 22.0
THIN, THIN_STEP, THIN_SWINGS = 76.0, 12.0, 4                       # un mouvement de moral de THIN_STEP points = une saute d'humeur
INJURY_WEEKS, GLASS_COUNT, GLASS_YEARS = 3, 3, 3                   # blessure qui compte : 3 matchs ou plus
LONG_INJURY, COMEBACK_YEARS = 8, 2                                 # longue blessure ; le tag s'efface après deux saisons
FULL_SEASON_MISSED = 3                                             # « saison pleine » : au plus 3 matchs manqués

# rachat et rechute
REFORM_BASE, REFORM_AGE, REFORM_CAP = 0.16, 0.03, 0.55             # chance par saison sans incident ; monte avec l'âge, les capitaines et la discipline du head coach
AFTER_RELAPSE = 0.5                                                # un second rachat est deux fois plus dur
SETTLE_YEARS = 3
RISK = {"troubled": 1.0, "settled": 0.12}                          # multiplicateur du risque d'incident ; repenti : 0,5 en moyenne selon sa sincérité
RELAPSE_RISK, RELAPSE_CAP = 1.25, 1.6

ARRIVAL_SHARE = 0.10                                               # part des prospects qui arrivent avec un surnom
_CACHE = {"key": None, "rows": {}, "names": {}}


# ---------------------------------------------------------------- stockage
def enabled(save=None):
    return os.environ.get("PERSONAS", "").lower() != "off" and bool((save or {}).get("personas", True))


def load():
    """{player_id: données} (ne pas modifier : passer par edit)."""
    try:
        key = (os.getcwd(), os.stat(PATH).st_mtime_ns)
    except OSError:
        return {}
    if _CACHE["key"] != key:
        df = pd.read_csv(PATH, dtype=str, keep_default_na=False)
        _CACHE.update(key=key, rows={p: json.loads(d) for p, d in zip(df["player_id"], df["data"])}, names=dict(zip(df["player_id"], df["name"])))
    return _CACHE["rows"]


def _store(rows, names):
    rows = {p: d for p, d in rows.items() if any(v not in (0, None, "", [], {}) for v in d.values())}
    old = dict(_CACHE["names"]) if _CACHE["key"] else {}
    pd.DataFrame([{"player_id": p, "name": names.get(p) or old.get(p, ""), "data": json.dumps(d, ensure_ascii=False, separators=(",", ":"))} for p, d in rows.items()],
                 columns=["player_id", "name", "data"]).to_csv(PATH, index=False)
    _CACHE["key"] = None


class edit:
    """with edit() as S : S[pid] rend les données d'un joueur (créées si besoin) ; tout est écrit à la sortie."""

    def __enter__(self):
        self.rows = {p: dict(d) for p, d in load().items()}
        self.names = {}
        if not os.path.exists(PATH):
            _from_log(self)
        return self

    def __getitem__(self, pid):
        return self.rows.setdefault(str(pid), {})

    def __exit__(self, kind, *_):
        if kind is None:
            _store(self.rows, self.names)


def _from_log(S):
    """Première fois : les joueurs que la ligue a déjà suspendus pour des faits sérieux ont déjà une réputation."""
    from Game import conduct
    log = conduct.load_log()
    for r in log[(log["level"] >= 2) & (log["games"] > 0)].itertuples():
        S[r.player_id].update(state="troubled", since=int(r.year), last=int(r.year), why=r.incident)
        S.names[str(r.player_id)] = r.name


# ---------------------------------------------------------------- lecture
def _give(d, tag, year, why):
    """Ajoute un tag (une fois). Retourne True s'il est nouveau."""
    tags = [t for t in d.get("tags", [])]
    if any(t["id"] == tag for t in tags):
        return False
    d["tags"] = tags + [{"id": tag, "year": int(year), "why": why}]
    return True


def tags_of(player_id, limit=SHOWN, rows=None):
    """Tags connus de tous, les plus parlants d'abord : [{id, label, tone, text, why, year}]."""
    d = (load() if rows is None else rows).get(str(player_id))
    if not d:
        return []
    mine = {t["id"]: t for t in d.get("tags", [])}
    if d.get("state"):
        mine[d["state"]] = {"id": d["state"], "year": None, "why": _conduct_why(d)}                  # l'année est déjà dans la phrase
    out = [{"id": k, "label": TAGS[k][0], "tone": TAGS[k][1], "text": TAGS[k][2], "why": mine[k]["why"], "year": mine[k]["year"]} for k in TAGS if k in mine]
    return out[:limit] if limit else out


def _conduct_why(d):
    if d["state"] == "troubled":
        return f"{d.get('why') or 'Suspended'} ({d.get('last')})"
    if d["state"] == "relapsed":
        return f"{d.get('why') or 'Suspended'} ({d.get('last')}), after he had turned the page"
    return f"No incident since {d.get('last')}"


def nickname(player_id, rows=None):
    """Surnom porté : gagné ou choisi, sinon celui d'arrivée, sinon celui de sa fiche de personnage emblématique."""
    d = (load() if rows is None else rows).get(str(player_id)) or {}
    if "nick" in d:
        return d["nick"] or None
    from Draft import legends
    card = legends.card_of(player_id)
    return (card["nickname"] or None) if card is not None else None


def nicknames_of(player_ids):
    """{player_id: surnom} pour un groupe de joueurs."""
    rows, here = load(), {str(p) for p in player_ids}
    out = {p: d["nick"] for p, d in rows.items() if p in here and d.get("nick")}
    from Draft import legends
    s, pool = legends.seen(), legends.cards()
    for p, i in zip(s["player_id"], s["legend_id"]):
        if p in here and i in pool.index and "nick" not in rows.get(p, {}) and pool.loc[i, "nickname"]:
            out[p] = pool.loc[i, "nickname"]
    return out


def quoted(name, nick):
    """« Travion Quick » -> « Travion "No Relation" Quick »."""
    first, _, last = str(name).partition(" ")
    return f'{first} "{nick}" {last}' if nick and last else str(name)


def view(player_id, save=None):
    """Bloc de la fiche joueur."""
    return {"tags": tags_of(player_id), "nickname": nickname(player_id), "origin": (load().get(str(player_id)) or {}).get("nick_why", "")}


def press_note(player_id, rows=None):
    """Ce qu'un article peut dire de lui : {nickname, reputation}, {} s'il n'a rien de particulier."""
    rows = load() if rows is None else rows
    out, tags = {}, tags_of(player_id, 1, rows)
    nick = nickname(player_id, rows)
    if nick:
        out["nickname"] = nick
    if tags:
        out["reputation"] = tags[0]["text"]
    return out


def hint(player_id, team, year, drive=60.0):
    """Prospect très bien scouté : ce que vos scouts croient avoir compris de lui. Seulement si un trait est marqué, et faux une fois sur quatre."""
    from FootballEngine import knowledge as KN
    pid = str(player_id)
    cons, clutch = KN.hidden_traits(pid)
    found = [(clutch - CLUTCH, "clutch"), (SHRINKS - clutch, "shrinks"), (cons - METRONOME, "metronome"), (STREAKY - cons, "streaky"), (KN.leadership(pid) - 62.0, "leader"),
             (KN.loyalty(pid) - LOYAL, "loyal"), (MERCENARY - KN.loyalty(pid), "mercenary"), (float(drive) - WORKER, "worker"), (COASTER - float(drive), "coaster")]
    r = random.Random(f"hint-{team}-{pid}-{year}")
    best = max(found)
    tag = best[1] if best[0] >= 0 else None
    if r.random() < (0.25 if tag else 0.08):
        tag = r.choice([t for _, t in found if t != tag])
    return {"label": TAGS[tag][0], "tone": TAGS[tag][1], "text": f"One of your scouts is convinced that he {TAGS[tag][2]}."} if tag else None


# ---------------------------------------------------------------- surnoms
def _taken(S=None):
    """Surnoms déjà portés par des joueurs en activité, des prospects ou des head coachs, et ceux des personnages emblématiques."""
    from Draft import legends
    active = set()
    for path, col in (("Rosters/roster_table.csv", "player"), ("Draft/all_prospects_ratings.csv", "player_id"), ("Coaches/team_coaches.csv", "Coach")):
        if os.path.exists(path):
            active |= set(pd.read_csv(path, usecols=[col])[col].astype(str))
    rows = S.rows if S is not None else load()
    pool = legends.cards()
    return {d["nick"] for p, d in rows.items() if d.get("nick") and p in active} | (set(pool["nickname"]) - {""} if len(pool) else set())


def on_class(save):
    """Une nouvelle classe de prospects vient d'arriver : environ un sur dix a déjà un surnom. Un identifiant qui a servi à un prospect jamais signé repart de zéro."""
    if not enabled(save):
        return 0
    from Draft import legends
    pros = pd.read_csv("Draft/all_prospects_ratings.csv", usecols=["player_id", "name", "position"], dtype={"player_id": str})
    known = set(legends.public_class(pros["player_id"]))
    n = 0
    with edit() as S:
        for p in pros["player_id"]:
            S.rows.pop(p, None)
        taken = _taken(S)
        for r in pros.itertuples():
            if r.player_id in known or random.random() >= ARRIVAL_SHARE:
                continue
            nick = nicknames.arrival(r.position, str(r.name).split()[-1], taken, random)
            if nick:
                taken.add(nick)
                S[r.player_id].update(nick=nick, nick_from="arrival", nick_why="He brought it from college")
                S.names[r.player_id] = r.name
                n += 1
    return n


def _earn(S, save, pid, name, team, trigger, why):
    """Un surnom gagné remplace celui d'arrivée ; on n'en gagne qu'un dans une carrière, et jamais à la place de celui que vous avez choisi."""
    d = S[pid]
    if d.get("nick_from") in ("earned", "user"):
        return None
    nick = nicknames.earned(trigger, _taken(S), random)
    if not nick:
        return None
    d.update(nick=nick, nick_from="earned", nick_why=why)
    S.names[str(pid)] = name
    _tell(save, team, f"A nickname is born: they now call {name} “{nick}”. {why}.")
    return nick


def on_memories(save, new):
    """Souvenirs qui viennent d'être écrits : le héros d'une victoire de playoffs, l'auteur d'un trick play réussi et le coach qui l'a appelé peuvent y gagner un surnom."""
    if not enabled(save) or not new:
        return
    with edit() as S:
        for m in new:
            good = [p for p in m["people"] if p["side"] == "good"]
            hero = next((p for p in good if p["position"] not in ("HC", "GM")), None)
            coach = next((p for p in good if p["position"] == "HC"), None)
            if m["kind"] == "playoff" and hero:
                _earn(S, save, hero["id"], hero["name"], hero["team"], "playoff", hero["text"] or m["headline"])
            elif m["kind"] == "trick" and good:
                if hero:
                    _earn(S, save, hero["id"], hero["name"], hero["team"], "trick", hero["text"] or m["headline"])
                if coach:
                    _earn(S, save, coach["id"], coach["name"], coach["team"], "coach", coach["text"] or m["headline"])


def rename(save, player_id, text):
    """Vous baptisez un joueur de votre équipe (texte vide : plus de surnom)."""
    from Game.core import teams_info
    pid, nick = str(player_id), nicknames.clean(text)
    rt = pd.read_csv("Rosters/roster_table.csv")
    mine = rt[(rt["player"].astype(str) == pid)]
    if mine.empty or teams_info()["Team"].tolist()[int(mine.iloc[0]["team"])] != save.get("team"):
        raise ValueError("You can only nickname players on your roster.")
    if nick and nick != nickname(pid) and nick.lower() in {n.lower() for n in _taken()}:
        raise ValueError("Someone in the league already goes by that name.")
    with edit() as S:
        S[pid].update(nick=nick, nick_from="user", nick_why="You gave it to him" if nick else "")
    return {"nickname": nick or None}


# ---------------------------------------------------------------- preuves de la semaine
def late_plays(events):
    """
    Fins de match serrées : {player_id: [points réussis, points ratés]}. Compte 2 pour ce qui décide (touchdown, field goal, ballon pris ou perdu, 4e tentative),
    1 pour un premier essai ou un sack ; trois dernières minutes ou prolongation, un score d'écart au plus.
    """
    out = {}

    def add(p, k, v):
        if p and p.get("id"):
            out.setdefault(str(p["id"]), [0, 0])[k] += v
    for e in events:
        s = e["situation"]
        if s["quarter"] < 4 or s["quarter"] == 4 and s["clock"] > 180 or len(s["score"]) < 2:
            continue
        a, b = s["score"].values()
        if abs(a - b) > 8:
            continue
        P, res = e.get("players") or {}, e.get("result")
        runner = P.get("carrier") or P.get("qb")
        if e["type"] == "field_goal":
            if res != "blocked":                             # bloqué : ce n'est pas le kicker qui a craqué
                add(P.get("kicker"), 0 if res == "good" else 1, 2)
        elif res in ("interception", "fumble") and e["type"] in ("run", "pass", "sack"):
            lost, forced = ("qb", "defender") if res == "interception" else fumble_roles(e)
            add(P.get(lost) or runner, 1, 2)
            add(P.get(forced), 0, 2)
        elif e["type"] in ("run", "pass"):
            v = 2 if e.get("touchdown") else 1 if e.get("first_down") else 0
            if v:
                for p in ([P.get("qb"), P.get("target")] if e["type"] == "pass" else [runner]):
                    add(p, 0, v)
            elif s["down"] == 4:
                add(P.get("qb") if e["type"] == "pass" else runner, 1, 2)
        elif e["type"] == "sack":
            add(P.get("defender"), 0, 1)
            add(P.get("qb"), 1, 1)
    return out


def _tell(save, team, text):
    if save.get("team") and save["team"] == team:
        save.setdefault("notices", []).append({"year": int(save["year"]), "week": int(save.get("week") or 0), "text": text})


def _portrait(save, pid, team, state, d, name, rank=None):
    """Article sur un changement de vie : joueurs de votre équipe et grands noms seulement."""
    if team != save.get("team") and (rank is None or rank > 8):
        return
    from Game import news
    news.enqueue(save, "portrait", f"{state}-{pid}-{save['year']}", ctx={"player_id": pid, "name": name, "team": team, "state": state, "why": d.get("why"), "last": d.get("last"), "falls": d.get("falls", 0)})


def on_week(save, week, players, injuries, incidents, logs):
    """
    Après une semaine de matchs : fins de match serrées, blessures, sautes de moral, incidents. `players` : joueurs sous contrat (player_id, name, team_name, starter, exp...) ;
    `logs` : journaux des matchs de la semaine.
    """
    if not enabled(save):
        return
    from FootballEngine import knowledge as KN
    year = int(save["year"])
    info = players.drop_duplicates("player_id").set_index(players.drop_duplicates("player_id")["player_id"].astype(str))
    rank = info.groupby("position")["grade"].rank(ascending=False) if "grade" in info.columns else pd.Series(dtype=float)
    morale = {}
    if os.path.exists("Players/player_status.csv"):
        st = pd.read_csv("Players/player_status.csv", usecols=lambda c: c in ("player_id", "morale"), dtype={"player_id": str})
        morale = dict(zip(st["player_id"], st["morale"])) if "morale" in st.columns else {}
    with edit() as S:
        for events in logs:
            for pid, (good, bad) in late_plays(events).items():
                clutch = KN.hidden_traits(pid)[1]
                if clutch < CLUTCH and clutch > SHRINKS:                     # rien à prouver : on ne tient pas de compte
                    continue
                d = S[pid]
                d["good"], d["bad"] = d.get("good", 0) + good, d.get("bad", 0) + bad
                if clutch >= CLUTCH and d["good"] >= LATE_GOOD and d["good"] >= 2 * d["bad"]:
                    _give(d, "clutch", year, "Made the difference at the end of several close games")
                elif clutch <= SHRINKS and d["bad"] >= LATE_BAD and d["bad"] >= 0.5 * d["good"]:
                    _give(d, "shrinks", year, "Let several close games slip away at the end")
        for i in injuries:
            weeks = int(i.get("weeks") or 0)
            if weeks < 1:
                continue
            d = S[i["player_id"]]
            hist = dict(d.get("hurt", {}))
            n, total = hist.get(str(year), [0, 0])
            hist[str(year)] = [n + (weeks >= INJURY_WEEKS), total + weeks]
            d["hurt"] = hist
        for pid in info.index:
            m = morale.get(pid)
            if m is None or pd.isna(m) or KN.sensitivity(pid) < THIN or not info.loc[pid, "starter"]:
                continue
            d = S[pid]
            ref = d.get("mood", m)
            if "mood" not in d or abs(m - ref) >= THIN_STEP:
                d["mood"] = round(float(m), 1)
                if abs(m - ref) >= THIN_STEP:
                    d["swings"] = d.get("swings", 0) + 1
                    if d["swings"] >= THIN_SWINGS:
                        _give(d, "thin", year, "His mood follows every result")
        for e in incidents:
            if e["level"] < 2 or not e["games"]:
                continue
            pid, d = str(e["player_id"]), S[e["player_id"]]
            fell = d.get("state") in ("reformed", "settled")
            d.update(last=year, why=e["incident"])
            if fell:
                d.update(state="relapsed", since=year, falls=d.get("falls", 0) + 1)
                _tell(save, e["team"], f"{e['name']} had turned the page. Not anymore: {e['incident']}.")
                _portrait(save, pid, e["team"], "relapsed", d, e["name"], rank.get(pid))
            elif d.get("state") not in ("troubled", "relapsed"):
                d.update(state="troubled", since=year)
            S.names[pid] = e["name"]
        if week == 10 and "starter" in info.columns:
            _leaders(save, S, players)


def _leaders(save, S, players):
    """Capitaines dont la parole porte vraiment : reconnus en milieu de saison."""
    from Game import chemistry
    frame = chemistry._frame(players, pd.read_csv("Players/all_players_ratings.csv"))
    lead, exp = frame.set_index("player_id")["leadership"], frame.set_index("player_id")["exp"]
    for team in frame["team_name"].unique():
        for pid in chemistry.captains(save, team, frame):
            if lead[pid] >= LEADER and exp[pid] >= LEADER_EXP:
                _give(S[pid], "leader", save["year"], f"Captain of the {team}")


# ---------------------------------------------------------------- fin de saison
def _grades(year):
    from Game import hall_of_fame as HOF
    g = HOF._history()
    return (g[g["year"] == year].drop_duplicates("player_id").set_index("player_id"), g[g["year"] == year - 1].drop_duplicates("player_id").set_index("player_id"),
            g[g["year"] == year - 2].drop_duplicates("player_id").set_index("player_id"))


def on_season_end(save, rng=None):
    """Avec une saison de recul : régularité, travail, corps fragile, retours de blessure ; puis rachats et vies rangées."""
    if not enabled(save):
        return
    from FootballEngine import knowledge as KN
    rng = rng or random
    year = int(save["year"])
    now, before, older = _grades(year)
    ratings = pd.read_csv("Players/all_players_ratings.csv", usecols=lambda c: c in ("player_id", "name", "age", "drive", "position"), dtype={"player_id": str}).drop_duplicates("player_id").set_index("player_id")
    with edit() as S:
        for pid, d in list(S.rows.items()):                                      # ce qui s'efface avec le temps
            if any(t["id"] == "comeback" and year - t["year"] >= COMEBACK_YEARS for t in d.get("tags", [])):
                d["tags"] = [t for t in d["tags"] if t["id"] != "comeback"]
            hurt = {y: v for y, v in d.get("hurt", {}).items() if int(y) > year - GLASS_YEARS}
            if "hurt" in d:
                d["hurt"] = hurt
            count = sum(v[0] for v in hurt.values())
            if count >= GLASS_COUNT and pid in now.index and now.loc[pid, "starter"]:
                _give(d, "glass", year, f"{count} injuries in {GLASS_YEARS} seasons")
            elif not count:
                d["tags"] = [t for t in d.get("tags", []) if t["id"] != "glass"]
            d["swings"] = 0
        for r in now[now["starter"].astype(bool)].itertuples():
            pid = str(r.Index)
            if pid not in ratings.index:
                continue
            info = ratings.loc[pid]
            missed = S.rows.get(pid, {}).get("hurt", {}).get(str(year), [0, 0])[1]
            cons, drive, age = KN.hidden_traits(pid)[0], float(info["drive"]) if not pd.isna(info["drive"]) else 60.0, int(info["age"])
            gain = float(r.grade - before.loc[r.Index, "grade"]) if r.Index in before.index else None
            if missed <= FULL_SEASON_MISSED:
                if cons >= METRONOME:
                    _give(S[pid], "metronome", year, "A full season without a bad day")
                elif cons <= STREAKY:
                    _give(S[pid], "streaky", year, "A full season of highs and lows")
            if gain is not None and drive >= WORKER and gain >= WORKER_GAIN and age <= 29:
                _give(S[pid], "worker", year, "Got better again, and the staff knows why")
            elif gain is not None and drive <= COASTER and gain < COASTER_GAIN and age <= 27:
                _give(S[pid], "coaster", year, "Has stopped getting better, and the staff knows why")
            last = S.rows.get(pid, {}).get("hurt", {}).get(str(year - 1), [0, 0])[1]
            ref = older if r.Index in older.index else before
            if last >= LONG_INJURY and missed <= FULL_SEASON_MISSED and r.Index in ref.index and r.grade >= ref.loc[r.Index, "grade"] - 1.0:
                if _give(S[pid], "comeback", year, f"Out {last} games in {year - 1}, back at his level in {year}"):
                    name = _nice(info["name"])
                    _tell(save, r.team, f"{name} missed {last} games last season. This year he was back at his level.")
                    if float(r.rank) <= 40:
                        _earn(S, save, pid, name, r.team, "comeback", f"Came back from {last} missed games")
        _redemption(save, S, year, ratings, now, rng)


def _teams():
    """{joueur sous contrat: équipe}."""
    from Game.core import teams_info
    if not os.path.exists("Rosters/roster_table.csv"):
        return {}
    names, rt = teams_info()["Team"].tolist(), pd.read_csv("Rosters/roster_table.csv", dtype={"player": str})
    return {p: names[int(t)] for p, t in zip(rt["player"], rt["team"])}


def _nice(name):
    from Game.memories import nice
    return nice(name)


def reform_chance(age, lead=50.0, discipline=50.0, falls=0):
    """Chance de tourner la page après une saison sans incident."""
    p = REFORM_BASE + REFORM_AGE * max(0, age - 23) + 0.0015 * (lead - 50.0) + 0.0015 * (discipline - 50.0)
    return max(0.03, min(REFORM_CAP, p)) * (AFTER_RELAPSE if falls else 1.0)


def _redemption(save, S, year, ratings, now, rng):
    """Un joueur à problèmes qui a tenu une saison peut tourner la page ; un repenti qui tient trois saisons de suite est rangé pour de bon."""
    lead, disc = {}, {}
    if os.path.exists("Teams/team_chemistry.csv"):
        tc = pd.read_csv("Teams/team_chemistry.csv")
        lead = dict(zip(tc["Team"], tc["lead"]))
    try:
        hc = pd.read_csv("Coaches/team_coaches.csv")
        hc = hc[hc["Position"] == "HC"].merge(pd.read_csv("Coaches/coaches.csv", usecols=["coach_id", "discipline"]), left_on="Coach", right_on="coach_id")
        disc = dict(zip(hc["Team"], hc["discipline"]))
    except (OSError, ValueError, KeyError):
        pass
    teams = _teams()
    for pid, d in S.rows.items():
        if not d.get("state") or pid not in ratings.index or d.get("last", year) >= year:
            continue
        name, team = _nice(ratings.loc[pid, "name"]), teams.get(pid, "")
        rank = float(now.loc[pid, "rank"]) if pid in now.index else None
        if d["state"] in ("troubled", "relapsed"):
            from Game import special_skills
            help_ = special_skills.talk_bonus(save, d, team, year)                        # le grand frère : une conversation qui a porté
            if rng.random() < reform_chance(int(ratings.loc[pid, "age"]), lead.get(team, 50.0), disc.get(team, 50.0), d.get("falls", 0)) + help_:
                d.update(state="reformed", since=year, sincere=round(rng.random(), 2))
                if team == save.get("team") and (d.get("talk") or {}).get("year") == year and d["talk"].get("ok"):
                    from Game import skill_tree
                    skill_tree.feat(save, "reformed")                                         # exploit de l'arbre Big Brother
                _tell(save, team, f"{name} says he has turned the page: no incident since {d['last']}.")
                _portrait(save, pid, team, "reformed", d, name, rank)
        elif d["state"] == "reformed" and year - d["since"] >= SETTLE_YEARS - 1:
            d.update(state="settled", since=year)
            _tell(save, team, f"{name} has been a model citizen for {SETTLE_YEARS} seasons. Nobody brings up his past anymore.")
            _portrait(save, pid, team, "settled", d, name, rank)


def risk(d):
    """Multiplicateur du risque d'incident pour cet état. Repenti : 0,25 (sincère) à 0,75 (façade), 0,5 en moyenne."""
    state = d.get("state")
    if state == "reformed":
        return 0.75 - 0.5 * d.get("sincere", 0.5)
    if state == "relapsed":
        return min(RELAPSE_CAP, RELAPSE_RISK ** max(1, d.get("falls", 1)))
    return RISK.get(state, 1.0)


def risks(save):
    """{player_id: multiplicateur} des joueurs dont le risque d'incident a changé (vide si désactivé)."""
    if not enabled(save):
        return {}
    out = {p: risk(d) for p, d in load().items() if d.get("state") in ("reformed", "relapsed", "settled")}
    from Game import skill_tree
    if skill_tree.owns(save, "family"):                                                       # chez vous, un repenti retombe rarement
        teams, rows = _teams(), load()
        out = {p: r * (skill_tree.FAMILY_RISK if teams.get(p) == save["team"] and rows[p]["state"] == "reformed" else 1.0) for p, r in out.items()}
    return out


# ---------------------------------------------------------------- contrats
def on_contracts(save):
    """Début de saison, effectifs faits : qui a prolongé dans son équipe, qui est parti au bout de son contrat depuis la saison dernière."""
    if not enabled(save):
        return
    from FootballEngine import knowledge as KN
    from Game.core import teams_info
    names, year = teams_info()["Team"].tolist(), int(save["year"])
    rt = pd.read_csv("Rosters/roster_table.csv", dtype={"player": str}).drop_duplicates("player")
    ratings = pd.read_csv("Players/all_players_ratings.csv", usecols=["player_id", "position", "grade", "exp"], dtype={"player_id": str}).drop_duplicates("player_id").set_index("player_id")
    ratings["rank"] = ratings[ratings.index.isin(rt["player"])].groupby("position")["grade"].rank(ascending=False)
    from Game.hall_of_fame import PRO_BOWL_SLOTS
    with edit() as S:
        for r in rt.itertuples():
            if r.player not in ratings.index:
                continue
            loyal = KN.loyalty(r.player)
            if MERCENARY < loyal < LOYAL:
                continue
            d, team = S[r.player], names[int(r.team)]
            old = d.get("deal")
            known = ratings.loc[r.player, "rank"] <= 12 * PRO_BOWL_SLOTS.get(ratings.loc[r.player, "position"], 1)            # un titulaire, pas un bout de banc
            if old and old[2] == year - 1 and known:
                if loyal >= LOYAL and old[0] == team and r.contract >= old[1] and r.contract > 1:
                    _give(d, "loyal", year, f"Signed again with the {team}")
                elif loyal <= MERCENARY and old[0] != team and old[1] <= 1:
                    _give(d, "mercenary", year, f"Left the {old[0]} for the {team} when his deal ran out")
            d["deal"] = [team, int(r.contract), year]
