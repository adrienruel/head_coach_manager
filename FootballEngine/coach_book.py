"""
Le playbook personnel d'un coordinateur. Deux coachs du même système n'appellent pas les mêmes jeux : chacun a ses favoris (8 à 12 jeux, ou 2 couvertures et une
pression pour un coordinateur défensif), ses formations et 2 ou 3 habitudes (« 3e et court : Power »). Tout se voit : au scouting à force de film (film.py), et sur
le terrain. Aucun point ici : les favoris sortent plus souvent, donc l'équipe les maîtrise mieux et les adversaires les connaissent mieux.

Un playbook naît du nom, du système et des goûts du coach ; il est ensuite enregistré dans Teams/coach_books.json quand le coach se renouvelle (`renew`) : il lâche
les favoris que la ligue a trop vus et les habitudes qui le trahissent. Un bon coordinateur s'en rend compte plus vite.
"""
import json
import math
import os
import random

from FootballEngine import schemes as SCH
from FootballEngine.playbook import COVERAGES, FORMATIONS, PASS_CONCEPTS, RUN_PLAYS, run_family

PATH = "Teams/coach_books.json"
FAV, FORM = 1.9, 1.5                       # combien de fois plus souvent sortent un jeu favori, une formation favorite
FAV_COV, FAV_BLITZ = 1.5, 1.8
HIDE = {"hide": 0.90, "normal": 0.55, "show": 0.0}      # votre consigne de présaison : cacher ses jeux (ils ne se rodent pas en match), ou les jouer (tout le monde les voit)
SIDES = ("_left", "_right", "_center")
SITUATIONS = ("after_turnover", "after_sack", "third_short", "third_long", "red_zone", "backed_up", "second_long", "first_ten")
OFF_HABITS = {
    "third_short": ("power", "inside", "dive", "duo", "trap", "power_1b", "slant", "mesh", "stick", "sprint_out", "snag"),
    "third_long": ("levels", "dagger", "dig", "drive", "curl", "y_cross", "mills", "screen", "draw", "comeback", "flood"),
    "second_long": ("screen", "draw", "stick", "drive", "counter", "swing", "curl", "shallow"),
    "red_zone": ("fade", "smash", "slant", "power", "corner", "pa_boot", "shallow", "rub_pick"),
    "after_turnover": ("post", "pa_post", "verticals", "double_move", "pa_shot", "yankee", "deep"),
    "after_sack": ("screen", "draw", "hitch", "bubble_screen", "swing", "slip_screen"),
    "backed_up": ("inside", "power", "dive", "hitch", "duo", "slant"),
    "first_ten": ("outside", "inside", "pa_boot", "power", "pa_cross", "curl", "stretch"),
}
RARE = {"first_ten": 0.35, "second_long": 0.75, "red_zone": 0.6, "third_long": 0.75}     # une situation fréquente trahirait tout le match : l'habitude y est moins forte
DEF_HABITS = {
    "third_long": ("blitz", "cover_2", "cover_4", "cover_1", "two_man"),
    "third_short": ("blitz", "cover_1", "man", "cover_3"),
    "red_zone": ("blitz", "cover_1", "cover_2", "cover_3"),
    "second_long": ("cover_3", "cover_4", "cover_6", "blitz"),
    "backed_up": ("blitz", "cover_1", "cover_3"),
    "after_turnover": ("blitz", "cover_3", "cover_1"),
}
_CACHE = {"key": None, "books": {}, "born": {}}


def situation(down: int, dist: int, yard: int, after_turnover: bool = False, after_sack: bool = False):
    """Moment du match où un coordinateur a ses habitudes, ou None."""
    if after_turnover:
        return "after_turnover"
    if after_sack:
        return "after_sack"
    if down >= 3:
        return "third_short" if dist <= 2 else "third_long" if dist >= 7 else None
    if yard >= 80:
        return "red_zone"
    if yard <= 10:
        return "backed_up"
    if down == 2:
        return "second_long" if dist >= 8 else None
    return "first_ten" if dist == 10 else None


def quality(coach) -> float:
    return max(0.0, min(1.0, (0.5 * (coach.play_calling + coach.gameplanning) - 45.0) / 45.0))


def sided(family: str, side: str = "_left") -> str:
    """Un jeu réel pour cette famille de courses (« power » -> « power_left »)."""
    return family if family in RUN_PLAYS else next((family + s for s in (side,) + SIDES if family + s in RUN_PLAYS), family)


def _pool(coach) -> dict:
    """{famille de course ou concept: goût} : ce que son système et sa philosophie l'amènent à aimer."""
    scheme, out = SCH.offense_scheme(coach.scheme), {}
    sig = set(scheme.get("signature", ()))
    for kind, table in (("runs", RUN_PLAYS), ("concepts", PASS_CONCEPTS)):
        for pid in table:
            if "custom" in pid or pid.startswith("my") or pid == "qb_sneak" or getattr(table[pid], "trick", False):
                continue
            w = SCH.play_weight(scheme, kind, pid)
            if w >= 0.9:
                k = run_family(pid) if kind == "runs" else pid
                out[k] = max(out.get(k, 0.0), w * SCH.philosophy_weight(coach, pid) * (1.5 if pid in sig else 1.0))
    return out


def _draw(rng, weights: dict, n: int) -> list:
    keys = sorted(weights, key=lambda k: (-rng.random() ** (1.0 / max(1e-6, weights[k])), k))
    return keys[:n]


def _is_run(k: str) -> bool:
    return k not in PASS_CONCEPTS


def _habit(rng, coach, when, plays, pool, side, worn=()):
    w = {p: pool.get(p, 0.35) for p in plays if (p in PASS_CONCEPTS or sided(p) in RUN_PLAYS) and p not in worn}
    if not w:
        return None
    p = _draw(rng, w, 1)[0]
    return {"when": when, "play": sided(p, side) if _is_run(p) else p, "p": round((0.62 - 0.27 * quality(coach)) * RARE.get(when, 1.0), 2)}


def owner(coach) -> str:
    """À qui est le playbook que ce coach fait jouer : le sien, ou celui de son head coach (roster._with_playbook_choice)."""
    return getattr(coach, "book", "") or coach.name


def born(side: str, coach) -> dict:
    """Le playbook personnel d'un coach avant tout renouvellement (toujours le même pour le même coach)."""
    rng = random.Random(f"{side}|{owner(coach)}|{coach.scheme}")
    if side == "off":
        pool = _pool(coach)
        runs, passes = {k: v for k, v in pool.items() if _is_run(k)}, {k: v for k, v in pool.items() if not _is_run(k)}
        size = rng.randint(8, 12)
        n_runs = max(2, min(5, round(size * (0.55 - 0.35 * coach.run_pass / 100.0))))
        fav = _draw(rng, runs, n_runs) + _draw(rng, passes, size - n_runs)
        forms = {f: w for f, w in SCH.offense_scheme(coach.scheme).get("formations", {}).items() if f in FORMATIONS and w >= 0.8}
        strong = "_left" if rng.random() < 0.6 else "_right"
        when = _draw(rng, {s: 1.0 for s in OFF_HABITS}, rng.choice((2, 3, 3)))
        return {"fav": fav, "forms": _draw(rng, forms, 2), "habits": [h for h in (_habit(rng, coach, s, OFF_HABITS[s], pool, strong) for s in when) if h], "new": []}
    scheme = SCH.defense_scheme(coach.scheme)
    cov = {c: scheme.get("coverage", {}).get(c, 1.0) for c in COVERAGES if not c.startswith("custom")}
    cov = {c: w for c, w in cov.items() if w >= 0.8} or cov
    blitz = {b: w for b, w in scheme.get("blitz_types", {}).items() if w > 0}
    when = _draw(rng, {s: 1.0 for s in DEF_HABITS}, rng.choice((1, 2, 2)))
    habits = []
    for s in when:
        opts = {c: (0.4 + 0.012 * coach.blitz) if c == "blitz" else scheme.get("coverage", {}).get(c, 1.0) for c in DEF_HABITS[s]}
        habits.append({"when": s, "play": _draw(rng, opts, 1)[0], "p": round((0.60 - 0.25 * quality(coach)) * RARE.get(s, 1.0), 2)})
    return {"fav": _draw(rng, cov, 2), "blitz": _draw(rng, blitz, 1), "habits": habits, "new": []}


def _saved() -> dict:
    key = (os.path.abspath(PATH), os.path.getmtime(PATH)) if os.path.exists(PATH) else (os.path.abspath(PATH), 0)
    if _CACHE["key"] != key:
        books = {}
        if key[1]:
            with open(PATH, encoding="utf-8") as f:
                books = json.load(f)
        _CACHE.update(key=key, books=books)
    return _CACHE["books"]


def of(side: str, coach) -> dict:
    """Playbook personnel actuel ; vide pour un coach sans nom (bancs d'essai)."""
    if coach is None or coach.name in ("?", "", None):
        return {"fav": [], "forms": [], "habits": [], "new": []}
    if getattr(coach, "design", None):                              # un playbook créé par le joueur
        from FootballEngine import playbook_design as PD
        return PD.as_book(coach.design, quality(coach))
    b = _saved().get(f"{side}|{owner(coach)}")
    if b and b.get("scheme") == coach.scheme:
        return b
    k = (side, owner(coach), coach.scheme, coach.run_pass, coach.blitz, coach.play_calling, coach.gameplanning)
    if k not in _CACHE["born"]:
        _CACHE["born"][k] = born(side, coach)
    return _CACHE["born"][k]


def write(books: dict):
    if not books:
        return
    data = {**_saved(), **books}
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    with open(PATH + ".tmp", "w", encoding="utf-8") as f:
        json.dump(data, f)
    os.replace(PATH + ".tmp", PATH)
    _CACHE["key"] = None


def hidden(coach, choice=None) -> float:
    """Présaison : part de son vrai jeu que le coach garde pour la saison (0 à 1). Un bon coordinateur en montre moins ; `choice` : votre consigne (HIDE)."""
    return HIDE.get(choice, 0.30 + 0.50 * quality(coach))


def veil(book: dict, share: float) -> dict:
    """Le playbook montré en présaison : ses favoris sortent moins, ses habitudes se taisent."""
    return {**book, "hide": share, "habits": [{**h, "p": h["p"] * (1.0 - share)} for h in book.get("habits", ())]}


def offense(coach, book=None) -> dict:
    """Les tables du système vues par ce coach : ses favoris et ses formations pèsent plus."""
    book = book or of("off", coach)
    if book.get("design"):
        from FootballEngine import playbook_design as PD
        return PD.offense_tables(book["design"], book)
    scheme = dict(SCH.offense_scheme(coach.scheme))
    boost = lambda b: b * (1.0 - book.get("hide", 0.0)) + 0.35 * book.get("hide", 0.0)      # noqa: E731
    fav = set(book.get("fav", ()))
    if not fav:
        return scheme
    for kind, table in (("runs", RUN_PLAYS), ("concepts", PASS_CONCEPTS)):
        mine = {pid: SCH.play_weight(scheme, kind, pid) * boost(FAV) for pid in table if (run_family(pid) if kind == "runs" else pid) in fav}
        scheme[kind] = {**scheme.get(kind, {}), **mine}
    if scheme.get("formations"):
        scheme["formations"] = {f: w * (boost(FORM) if f in book.get("forms", ()) else 1.0) for f, w in scheme["formations"].items()}
    return scheme


_BUILT = {}


def own_plays(book: dict) -> list:
    """[(jeu personnalisé, clé de maîtrise)] : les jeux inventés par ce coach (coach_lab)."""
    from FootballEngine import custom_concept as CC, custom_play as CP
    out = []
    for o in book.get("own", ()):
        mark = (o["key"], json.dumps(o["play"], sort_keys=True))
        if mark not in _BUILT:
            cp = CP.from_dict(o["play"])
            _BUILT[mark] = (cp, CC.concept_id(cp.concept) if cp.concept else o["key"])      # un jeu du livre joué d'une formation dessinée garde sa maîtrise
        out.append(_BUILT[mark])
    return out


def defense(coach, book=None) -> dict:
    book, scheme = book or of("def", coach), dict(SCH.defense_scheme(coach.scheme))
    boost = lambda b: b * (1.0 - book.get("hide", 0.0)) + 0.8 * book.get("hide", 0.0)      # noqa: E731
    if not book.get("fav"):
        return scheme
    scheme["coverage"] = {**scheme.get("coverage", {}), **{c: scheme.get("coverage", {}).get(c, 1.0) * boost(FAV_COV) for c in book["fav"]}}
    scheme["blitz_types"] = {**scheme.get("blitz_types", {}), **{b: scheme.get("blitz_types", {}).get(b, 1.0) * boost(FAV_BLITZ) for b in book.get("blitz", ())}}
    return scheme


def renew(side: str, coach, known, told, rng, share: float = 1.0, results=None) -> dict:
    """
    Le coach revoit son playbook. `known` (jeu -> 0..1) : à quel point la ligue connaît ce jeu chez lui ; `told` (moment -> 0..1) : à quel point une habitude est lue.
    Il remplace ses favoris usés par des jeux que personne n'attend de lui, de préférence la feinte d'un jeu usé ; les joueurs devront les apprendre. Rend le nouveau
    playbook, ou None s'il ne change rien. `share` : part du travail possible (une révision en cours de saison est plus légère que celle de l'intersaison).
    """
    from FootballEngine import resolve as R
    book, q = json.loads(json.dumps(of(side, coach))), quality(coach)
    if not book.get("fav") or book.get("design"):                    # un playbook créé par le joueur ne change que par lui
        return None
    awake = (0.25 + 0.75 * q) * share
    worn = [k for k in book["fav"] if rng.random() < awake * max(0.0, min(1.0, (known(k) - 0.15) / 0.30))]
    changed, new = False, []
    if side == "off":
        pool = _pool(coach)
    else:
        table = SCH.defense_scheme(coach.scheme).get("coverage", {})
        pool = {c: table.get(c, 1.0) for c in COVERAGES if not c.startswith("custom") and table.get(c, 1.0) >= 0.7}
    for old in worn:
        fresh = {k: w * math.exp(-4.0 * known(k)) * (3.0 if side == "off" and set(R.COUNTERS.get(k, ())) & set(book["fav"]) else 1.0) for k, w in pool.items()
                 if k not in book["fav"] and (side == "def" or _is_run(k) == _is_run(old))}
        if fresh:
            pick = _draw(rng, fresh, 1)[0]
            book["fav"][book["fav"].index(old)] = pick
            new.append(pick)
            changed = True
    if side == "off":                                                                # au tableau : un jeu à lui, que personne n'a jamais vu
        from FootballEngine import coach_lab
        own = [o for o in book.get("own", ()) if known(o["key"]) < 0.25              # un jeu inventé que tout le monde connaît a fait son temps
               and not (results and coach_lab.flopped(*results(o["key"])) and rng.random() < 0.2 + 0.8 * coach_lab.skill(coach.gameplanning))]          # ni un jeu qui ne marche pas, s'il sait lire son film
        changed = changed or len(own) < len(book.get("own", ()))
        if len(own) < coach_lab.MAX_OWN and rng.random() < 0.8 * awake:
            stale = [k for k in book["fav"] if known(k) > 0.12]
            made = coach_lab.invent(coach, book, stale, rng)
            if made:
                own.append(made)
                new.append(made["key"])
                changed = True
        book["own"] = own
    if side == "off":
        for i, h in enumerate(list(book["habits"])):                                 # une habitude lue : il en prend une autre au même moment
            if rng.random() < awake * told(h["when"]):
                other = _habit(rng, coach, h["when"], OFF_HABITS[h["when"]], pool, rng.choice(("_left", "_right")), worn=(h["play"], run_family(h["play"])))
                if other:
                    book["habits"][i], changed = other, True
    else:
        for i, h in enumerate(list(book["habits"])):
            opts = {c: 1.0 for c in DEF_HABITS[h["when"]] if c != h["play"]}
            if opts and rng.random() < awake * told(h["when"]):
                book["habits"][i], changed = {**h, "play": _draw(rng, opts, 1)[0]}, True
    if not changed:
        return None
    book["scheme"], book["new"] = coach.scheme, new
    return book
