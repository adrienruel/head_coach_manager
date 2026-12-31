"""
Le laboratoire d'un coordinateur offensif : les jeux qu'il invente (coach_book, clé « own »). Rien ne sort tout fait du livre : il part de ce qu'il aime, il dessine un nouveau
tracé, il le répète contre les couvertures de la ligue dans le moteur 2D, et il ne garde que ce qui marche.

  double     un jeu que tout le monde connaît chez lui, dont la première lecture casse puis repart (la défense qui saute dessus se fait prendre)
  mariage    le côté fort d'un de ses jeux, le côté opposé d'un autre
  retouche   un de ses jeux, avec un tracé changé pour un receveur

Un jeu inventé est un concept neuf (custom_concept) : ses joueurs partent de zéro et doivent l'apprendre, et personne n'a de film dessus.
"""
import random

from FootballEngine import custom_concept as CC, custom_play as CP, geometry as G
from FootballEngine.playbook import OFF_PERSONNEL, PASS_CONCEPTS, formation_allowed

MAX_OWN = 3                                # jeux inventés gardés en même temps
REPS = 14                                  # répétitions contre chaque couverture avant de juger
COVERS = ("cover_1", "cover_3", "cover_2", "cover_4", "man")
GOOD = 7.3                                 # yards par action (interception comptée) à partir desquels l'idée vaut le coup, pour une attaque qui a répété (un bon jeu du livre fait 6,5 à 10)
DOUBLE = {"slant": "slant_go", "stick": "stick_go", "quick_out": "fade_stop", "out": "wheel", "hitch": "stick_go", "curl": "stick_go", "fade": "fade_stop", "flat": "wheel", "drag": "whip", "comeback": "double_move",
          "dig": "double_move", "deep_out": "double_move", "corner": "double_move", "post": "double_move"}
TOUCH = ("slant", "out", "curl", "dig", "post", "corner", "drag", "deep_cross", "whip", "comeback", "go", "seam", "wheel", "stick", "hitch")
SHAPES = (("trips", "11"), ("shotgun", "11"), ("doubles", "11"), ("bunch", "11"), ("twins", "12"), ("under_center", "12"), ("trey", "12"), ("under_center", "21"))
ROLE = {"n1": "Z", "n2": "SR", "te": "Y", "bs1": "X", "back": "RB"}


def _routes(play: str) -> dict:
    table = G.CONCEPT_ROUTES[play]
    return {who: table.get(lab, "checkdown") for who, lab in ROLE.items()}


def _usable(play: str) -> bool:
    c = PASS_CONCEPTS.get(play)
    return c is not None and not c.trick and not c.rollout and play in G.CONCEPT_ROUTES and all(r in CC.routes() or r == "block" for r in _routes(play).values())


def idea(rng, fav, worn) -> tuple:
    """(nom, tracés par rôle dans l'ordre de lecture, feinte de course)."""
    mine = [p for p in fav if _usable(p)]
    if not mine:
        return None
    base = rng.choice([p for p in mine if p in worn] or mine)
    r, title, lead = _routes(base), PASS_CONCEPTS[base].name.split(" (")[0].replace("Play action", "PA").replace("Intermediate pass", "Mid pass"), "n1"
    ways = ["touch"] + (["double"] * 2 if any(r[w] in DOUBLE for w in ("n1", "n2")) else []) + (["blend"] * 2 if len(mine) > 1 else [])
    way = rng.choice(ways)
    if way == "double":
        lead = rng.choice([w for w in ("n1", "n2") if r[w] in DOUBLE])
        r[lead] = DOUBLE[r[lead]]
        name = f"{title} double"
    elif way == "blend":
        other = rng.choice([p for p in mine if p != base])
        r["bs1"], r["back"] = _routes(other)["bs1"], _routes(other)["back"]
        name = f"{title} / {PASS_CONCEPTS[other].name.split(' (')[0].replace('Play action', 'PA')}"
    else:
        lead = rng.choice(("n1", "n2", "te"))
        r[lead] = rng.choice([x for x in TOUCH if x != r[lead]])
        name = f"{title} {r[lead].replace('_', ' ')}"
    order = [lead] + [w for w in ("n1", "n2", "te", "bs1", "back") if w != lead]
    return name, [(w, r[w]) for w in order], PASS_CONCEPTS[base].play_action


def draw(rng, coach, forms, fav, worn):
    """Un jeu dessiné et légal, ou None."""
    got = idea(rng, fav, worn)
    if got is None:
        return None
    name, roles, fake = got
    shapes = sorted(SHAPES, key=lambda s: (s[0] not in forms, rng.random()))
    for form, personnel in shapes:
        if not formation_allowed(form, personnel, "pass"):
            continue
        spots = CP.from_formation(form, personnel)
        snap = {"under_center": "under_center"}.get(form, "shotgun")
        keep = [(w, r) for w, r in roles if not (w == "back" and OFF_PERSONNEL[personnel].rb == 0)]
        for side in rng.sample(("left", "right"), 2):
            there = CC.players(spots, personnel, snap, side)
            used, final = set(), []
            for w, route in keep:                                        # le tight end est parfois aussi le #2 : un seul rôle par joueur
                if w in there and there[w] not in used:
                    used.add(there[w])
                    final.append({"who": w, "route": route, "need": "any"})
            if len(final) < 4:
                continue
            try:
                d = CC.clean({"name": f"{name[:20].strip()} {coach.name.split()[0].capitalize()[:8]}", "roles": final, "play_action": fake})
                cp = CP.CustomPlay(CC.base_play(d), personnel, snap, spots, side, concept=d)
            except ValueError:
                continue
            if CP.build(cp).legal:
                return cp
    return None


def rehearse(cp, seed: int) -> float:
    """Rendement moyen à l'entraînement, attaque qui connaît le jeu, contre les couvertures les plus courantes."""
    from FootballEngine import play_lab as L
    out = []
    for i, cov in enumerate(COVERS):
        out += L._short(L.sample(cp.play, (cov, "none"), REPS, seed=seed + 1000 * i, drill=60.0, custom=cp))
    return sum(out) / len(out)


def invent(coach, book: dict, worn, rng: random.Random, tries: int = 1):
    """La meilleure de ses idées si elle vaut le coup ({play: jeu, yards}), sinon None."""
    best = None
    for _ in range(tries):
        cp = draw(rng, coach, book.get("forms", ()), book.get("fav", ()), worn)
        if cp is None:
            continue
        y = rehearse(cp, rng.randint(0, 10 ** 6))
        if y >= GOOD and (best is None or y > best["yards"]):
            best = {"play": CP.to_dict(cp), "key": CC.concept_id(cp.concept), "yards": round(y, 1)}
    return best
