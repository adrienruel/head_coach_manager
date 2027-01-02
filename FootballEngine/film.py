"""
Le film : ce que la ligue a vu de chaque coordinateur, match après match et saison après saison (Teams/film.json, une fiche par coach : elle le suit s'il change
d'équipe, et repart de zéro avec un nouveau coordinateur). Plus un jeu sort et plus il marche, plus les adversaires le préparent ; un coach qui gagne est étudié de plus
près. En match, un jeu connu est reconnu (resolve.familiarity) : le couvreur saute sur la route, le linebacker file au trou. La parade : changer d'habitudes, jouer la
feinte, installer un jeu neuf. La moitié s'oublie à chaque intersaison.
"""
import json
import os

from FootballEngine import coach_book as CB
from FootballEngine.playbook import PASS_CONCEPTS, RUN_PLAYS, run_family

PATH = "Teams/film.json"
FILM_MAX = 0.45                            # ce que le film seul apprend, au mieux, à un coordinateur parfait
HALF_PASS, HALF_RUN = 24.0, 45.0           # snaps vus pour la moitié de ce maximum (un favori sort 2 à 3 fois par match : effets sensibles après 4 à 6 matchs)
PRESEASON = 0.5                            # poids d'une action de présaison : les titulaires jouent peu, et chacun cache son jeu (coach_book.hidden)
VETERAN_AGE = 42                           # nouvelle partie : un coordinateur de cet âge a déjà un passé que la ligue connaît ; un plus jeune est un novice (seule sa philosophie est connue)
OFFSEASON_KEPT = 0.5                       # part du film qui compte encore la saison suivante
NORMAL = {"pass": 6.0, "run": 4.3}         # yards d'un jeu ordinaire : au-dessus, on l'étudie davantage
TELL_MIN, TELL_SHARE = 5, 0.34             # une habitude se lit après tant d'actions dans cette situation, si le même jeu y sort au moins cette part du temps
TELL_LIFT = 0.12                           # et nettement plus souvent que d'ordinaire
TOLD, FOOLED = 0.75, 0.35                  # à confiance 1 : jeu reconnu quand l'habitude sort, défense trompée quand autre chose sort
_CACHE = {"key": None, "data": {}}


def is_pass(key: str) -> bool:
    if key.startswith("custom:"):
        from FootballEngine import custom_run
        return key not in custom_run.DEFINED
    return key in PASS_CONCEPTS


def play_key(play_id: str) -> str:
    return run_family(play_id) if play_id in RUN_PLAYS else play_id


def load() -> dict:
    key = (os.path.abspath(PATH), os.path.getmtime(PATH)) if os.path.exists(PATH) else (os.path.abspath(PATH), 0)
    if _CACHE["key"] != key:
        data = {}
        if key[1]:
            with open(PATH, encoding="utf-8") as f:
                data = json.load(f)
        _CACHE.update(key=key, data=data)
    return _CACHE["data"]


def _write(data: dict):
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    with open(PATH + ".tmp", "w", encoding="utf-8") as f:
        json.dump(data, f)
    os.replace(PATH + ".tmp", PATH)
    _CACHE["key"] = None


def card(side: str, coach, data=None) -> dict:
    """Fiche d'un coordinateur : {plays: {jeu: [vus, yards]}, sits: {moment: {jeu: n}}, g, w}."""
    return ((load() if data is None else data).get(f"{side}|{coach.name}") if coach is not None else None) or {}


def add_match(events, coaches: dict, data: dict, weight: float = 1.0, counts: bool = True):
    """Ajoute un match (événements en dicts) aux fiches. `coaches` : {équipe: {"OC": coach, "DC": coach}}."""
    snaps = [e for e in events if e["type"] in ("run", "pass", "sack") and e.get("result") != "scramble"]
    if not snaps:
        return
    score = events[-1]["situation"]["score"]
    for team in score:
        for side, role in (("off", "OC"), ("def", "DC")):
            coach = (coaches.get(team) or {}).get(role)
            if coach is None or coach.name in ("?", ""):
                continue
            c = data.setdefault(f"{side}|{coach.name}", {"plays": {}, "sits": {}, "g": 0, "w": 0.0})
            c["seen"] = c.get("seen", 0) + 1                                  # matchs filmés en tout : date la première apparition d'un jeu
            if counts:
                c["g"] += 1
                mine, his = score[team], max(v for t, v in score.items() if t != team)
                c["w"] += 1.0 if mine > his else 0.5 if mine == his else 0.0
            for e in snaps:
                if e["situation"]["offense" if side == "off" else "defense"] != team:
                    continue
                oc, dc = e.get("offense_call") or {}, e.get("defense_call") or {}
                keys = [oc.get("concept") or oc.get("play")] if side == "off" else [dc.get("coverage")] + (["blitz"] if dc.get("blitz", "none") != "none" else [])
                sit = oc.get("sit")
                for k in keys:
                    if not k:
                        continue
                    if k != "blitz":
                        n = c["plays"].setdefault(play_key(k), [0, 0])
                        c.setdefault("first", {}).setdefault(play_key(k), c["seen"])
                        n[0] += weight
                        n[1] += weight * int(e.get("yards") or 0) if e.get("result") != "interception" else 0
                    if sit:
                        s = c["sits"].setdefault(sit, {})
                        s[k] = s.get(k, 0) + weight
                if sit and side == "def":
                    c["sits"][sit]["snaps"] = c["sits"][sit].get("snaps", 0) + weight


def update(events_list, coaches, preseason: bool = False):
    data = json.loads(json.dumps(load()))
    for events in events_list:
        add_match(events, coaches, data, PRESEASON if preseason else 1.0, counts=not preseason)
    _write(data)


def update_preseason(year, game_ids):
    """Un tour de présaison : la première idée qu'on se fait d'un coach novice, et des nouveautés des autres."""
    from FootballEngine import gamelog, roster
    found = [ev for ev in (gamelog.events(f"Games/{year}/GameLogs/{gid}_events.json") for gid in game_ids) if ev]
    if found:
        update(found, roster.coach_table(), preseason=True)


# actions d'une saison dans chaque moment du match, pour donner un passé à un coach d'expérience au début d'une partie
SEASON_SNAPS = {"after_turnover": 20, "after_sack": 25, "third_short": 45, "third_long": 110, "red_zone": 120, "backed_up": 45, "second_long": 170, "first_ten": 380}


def past(side: str, coach) -> dict:
    """Le film d'un coach d'expérience au début d'une partie : une saison ordinaire de son playbook, dont la moitié compte encore."""
    b = CB.of(side, coach)
    if side == "off":
        plays = {k: [(26.0 if k in PASS_CONCEPTS else 40.0) * OFFSEASON_KEPT] * 2 for k in b["fav"]}
    else:
        plays = {k: [n * OFFSEASON_KEPT, 0.0] for k, n in [(c, 330.0) for c in b["fav"]] + [("_other", 400.0)]}
    for k, v in plays.items():
        v[1] = v[0] * NORMAL["pass" if k in PASS_CONCEPTS else "run"]
    sits = {}
    for h in b["habits"]:
        n = SEASON_SNAPS[h["when"]] * OFFSEASON_KEPT
        sits[h["when"]] = {h["play"]: n * h["p"], **{f"_other{i}": n * (1.0 - h["p"]) / 6 for i in range(6)}, **({"snaps": n} if side == "def" else {})}
    return {"plays": plays, "sits": sits, "g": 17 * OFFSEASON_KEPT, "w": 8.5 * OFFSEASON_KEPT}


def ensure_past():
    """Première saison d'une partie (aucun film enregistré) : les coordinateurs d'expérience ont un passé, les novices n'en ont pas."""
    if os.path.exists(PATH) or not os.path.exists("Coaches/coaches.csv"):
        return
    import pandas as pd
    from FootballEngine import roster
    ages = pd.read_csv("Coaches/coaches.csv", usecols=["name", "age"]).drop_duplicates("name").set_index("name")["age"].to_dict()
    data = {}
    for table in roster.coach_table().values():
        for side, role in (("off", "OC"), ("def", "DC")):
            coach = table.get(role)
            if coach is not None and ages.get(coach.name, 0) >= VETERAN_AGE:
                data[f"{side}|{coach.name}"] = past(side, coach)
    _write(data)


def new_season(names=None):
    """Intersaison : la moitié du film ne sert plus. `names` : coachs encore en poste ou sur le marché (les autres fiches vides disparaissent)."""
    out = {}
    for k, c in load().items():
        plays = {p: [n * OFFSEASON_KEPT, y * OFFSEASON_KEPT] for p, (n, y) in c["plays"].items() if n * OFFSEASON_KEPT >= 0.5}
        sits = {s: {p: n * OFFSEASON_KEPT for p, n in t.items() if n * OFFSEASON_KEPT >= 0.5} for s, t in c["sits"].items()}
        if plays:
            out[k] = {"plays": plays, "sits": sits, "g": c["g"] * OFFSEASON_KEPT, "w": c["w"] * OFFSEASON_KEPT, "seen": c.get("seen", 0), "first": {p: n for p, n in c.get("first", {}).items() if p in plays}}
    if os.path.exists(PATH):
        _write(out)


def fresh(c: dict, key: str) -> bool:
    """Un jeu apparu au film ces trois derniers matchs, chez un coach qu'on suit depuis un moment : il a été joué, donc on l'a vu."""
    first, seen = c.get("first", {}).get(key), c.get("seen", 0)
    return first is not None and first > 5 and seen - first < 3


def studied(c: dict) -> float:
    """Combien la ligue l'étudie : un coach qui gagne tout, moitié plus qu'un coach qui perd tout."""
    g = c.get("g", 0)
    return 0.8 + 0.4 * ((c.get("w", 0.0) + 2.0) / (g + 4.0))


def _reader(quality: float) -> float:
    return 0.6 + 0.4 * max(0.0, min(1.0, (quality - 40.0) / 50.0))


def known(c: dict, key: str, quality: float = 90.0) -> float:
    """À quel point un coordinateur de cette qualité (gameplanning) connaît ce jeu avant le match."""
    n, y = c.get("plays", {}).get(key, (0, 0))
    if not n:
        return 0.0
    kind = "pass" if is_pass(key) else "run"
    works = max(0.7, min(1.5, 1.0 + 0.15 * (y / n - NORMAL[kind]) * n / (n + 10.0)))
    e, half = n * works * studied(c), HALF_PASS if kind == "pass" else HALF_RUN
    if key.startswith("custom:"):                        # un jeu créé n'est dans aucun livre : un bon analyste le comprend en quelques actions, un mauvais met longtemps
        half *= 1.9 - 1.4 * max(0.0, min(1.0, (quality - 40.0) / 50.0))
    return FILM_MAX * _reader(quality) * e / (e + half)


def coverage_known(c: dict, cov: str, quality: float = 90.0) -> float:
    """Une couverture se connaît quand elle revient trop souvent : sa part, pas son nombre."""
    plays = c.get("plays", {})
    total = sum(n for n, _ in plays.values())
    if not total:
        return 0.0
    share = plays.get(cov, (0, 0))[0] / total
    return FILM_MAX * _reader(quality) * max(0.0, min(1.0, (share - 0.15) / 0.35)) * total / (total + 120.0) * studied(c)


def both(a: float, b: float, top: float = 0.85) -> float:
    """Le film et ce que la défense a vu dans le match s'ajoutent sans dépasser `top`."""
    return min(top, 1.0 - (1.0 - a) * (1.0 - b))


def _usual(c: dict, key: str, sit) -> float:
    """Part de ce jeu (couverture, blitz) dans les autres moments du match."""
    n = total = 0.0
    for s, counts in (c.get("sits") or {}).items():
        if s != sit:
            total += counts.get("snaps") or sum(v for k, v in counts.items() if k != "snaps")
            n += sum(v for k, v in counts.items() if k != "snaps" and play_key(k) == key)
    return n / total if total else 0.0


def tell(c: dict, sit, quality: float = 90.0, live=None):
    """Habitude lue pour ce moment : {play, share, n, conf} ou None. `live` : ce que le match en cours a déjà montré ({jeu: n})."""
    counts = dict((c.get("sits") or {}).get(sit) or {}) if sit else {}
    for k, n in (live or {}).items():
        counts[k] = counts.get(k, 0) + n
    total = counts.pop("snaps", None)
    fams, best = {}, {}
    for k, n in counts.items():
        f = play_key(k)
        fams[f] = fams.get(f, 0) + n
        if n > best.get(f, (0, ""))[0]:
            best[f] = (n, k)
    total = total or sum(fams.values())
    if total < TELL_MIN or not fams:
        return None
    top = max(sorted(fams), key=fams.get)
    share = fams[top] / total
    if share < TELL_SHARE or share - _usual(c, top, sit) < TELL_LIFT:                     # ce qu'il fait tout le temps n'est pas une habitude de ce moment-là
        return None
    return {"play": best[top][1], "key": top, "share": round(share, 2), "n": round(total),
            "conf": max(0.0, min(1.0, (share - 0.2) / 0.5)) * min(1.0, total / 12.0) * _reader(quality)}


def expected(found, key: str):
    """(reconnu, trompé) selon que l'habitude attendue sort ou non."""
    if not found:
        return 0.0, 0.0
    return (TOLD * found["conf"], 0.0) if play_key(key) == found["key"] else (0.0, FOOLED * found["conf"])


def renew(coaches: dict, seed, share: float = 1.0):
    """Tous les coordinateurs revoient leur playbook (coach_book.renew). Rend [(équipe, côté, coach, nouveaux jeux)]."""
    import random
    books, news = {}, []
    for team, table in sorted(coaches.items()):
        for side, role in (("off", "OC"), ("def", "DC")):
            coach = table.get(role)
            c = card(side, coach) if coach is not None else {}
            if not c:
                continue
            seen = (lambda k, c=c: known(c, k)) if side == "off" else (lambda k, c=c: coverage_known(c, k))
            told = lambda s, c=c: (tell(c, s) or {"conf": 0.0})["conf"]      # noqa: E731
            b = CB.renew(side, coach, seen, told, random.Random(f"{seed}|{side}|{coach.name}"), share, lambda k, c=c: tuple(c["plays"].get(k, (0, 0)))[::-1])
            if b:
                books[f"{side}|{CB.owner(coach)}"] = b
                news.append((team, side, coach.name, b["new"]))
    CB.write(books)
    return news
