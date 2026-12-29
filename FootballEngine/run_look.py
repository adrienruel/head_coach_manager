"""
Une course contre un front : qui bloque qui, qui tire, qui est couvert, qui reste libre. Rien n'est recalculé ici : c'est le moteur (plays2d.run_2d) qui pose les blocs puis
s'arrête avant le snap, donc ce que l'éditeur montre est ce qui sera joué. Sert à l'éditeur de jeux (Game/play_designer).
"""
import random
from typing import Dict, List, Optional, Tuple

from FootballEngine import block_rules as BR, plays2d, resolve as R, roster
from FootballEngine.playbook import COVERAGES, DEF_FRONTS, DEF_PERSONNEL, OFF_PERSONNEL

LOS = 40.0
PULLING = ("lead", "sweep_kick", "sweep_wall", "kick")
BOX = 8.5                 # profondeur jusqu'à laquelle un défenseur compte dans la boîte
# fronts proposés, dans l'ordre : (personnel défensif, front) ; les quatre premiers servent à la comparaison
FRONTS: Tuple[Tuple[str, str], ...] = (("4-3", "over"), ("4-3", "under"), ("3-4", "base"), ("4-3", "bear"), ("4-3", "base"), ("4-3", "wide_9"), ("4-3", "stack_46"), ("4-3", "goal_line"),
                                       ("3-4", "tite"), ("3-4", "okie"), ("3-4", "eagle"), ("nickel", "base"), ("nickel", "over"), ("nickel", "under"), ("nickel", "mug"))
COMPARED = 4


def key(front: Tuple[str, str]) -> str:
    return f"{front[0]}:{front[1]}"


def label(front: Tuple[str, str]) -> str:
    name = DEF_FRONTS[front[1]].name
    return f"{front[0].capitalize()} {'base' if front[1] == 'base' else name}"


def parse(value: Optional[str]) -> Tuple[str, str]:
    return next((f for f in FRONTS if key(f) == value), FRONTS[0])


def _how(b, w) -> Optional[BR.Block]:
    """La mission que le moteur a donnée à ce joueur, dite avec les mots de block_rules."""
    i, man = b.info, b.info.get("target")
    if i.get("runoff"):
        return None
    if i.get("sweep"):
        return BR.Block("sweep_kick" if i["sweep"] == "kick" else "sweep_wall")
    if i.get("kick") and man is not None:
        return BR.Block("kick", man)
    if i.get("pull_to") is not None or i.get("lead"):
        return BR.Block("lead", man)
    if i.get("hinge"):
        return BR.Block("hinge", man)
    if man is None:
        return BR.Block("climb")
    if i.get("combo"):
        return BR.Block("combo", man)
    if i.get("climb") or man.x > w.los + 2.2:
        return BR.Block("climb", man)
    toward = 1.0 if b.y < w.ball_y - 0.5 else -1.0 if b.y > w.ball_y + 0.5 else 0.0
    if i.get("fan"):
        return BR.Block("out", man)
    if i.get("reach"):
        return BR.Block("reach", man)
    return BR.Block("down" if toward * (man.y - b.y) > 0.7 else "base", man)


def look(play, at: Dict[str, Tuple[float, float]], snap: str, personnel: str, team: str, front: Tuple[str, str] = FRONTS[0]) -> dict:
    """`play` : RunPlay du livre ou concept monté ; `at` : places des joueurs au snap (étiquette -> profondeur, largeur). Largeurs rendues par rapport au ballon."""
    me = roster.load_team(team)
    off = R.build_off_unit(me.fresh(), OFF_PERSONNEL[personnel], "run")
    dfn = R.build_def_unit(me.fresh(), DEF_PERSONNEL[front[0]])
    dfn.front = None if front[1] == "base" else front[1]
    w = plays2d.run_2d(off, dfn, play, COVERAGES["cover_3"], (None, None), 70, 70, random.Random(7), formation=snap, los=LOS, record=False, spots=dict(at), plan_only=True)
    toward = 1.0 if w.aim >= w.ball_y else -1.0
    line = [b for b in w.off if b.group in ("OL", "TE") and b.x0 > LOS - 1.6]
    edge = max((b.y0 for b in line if toward * (b.y0 - w.ball_y) > 0), key=lambda y: toward * y, default=w.ball_y + 4.2 * toward)
    blocks, on = {}, {}
    for b in w.off:
        if b is w.runner or b.group == "QB":
            continue
        got = _how(b, w)
        if got is None:
            continue
        kind, pts, text = BR.sketch(b, got, toward, w.ball_y, LOS, w.aim, edge)
        if got.how == "lead" and b.group != "OL":
            text = "leads through the hole onto a linebacker" if abs(w.aim - w.ball_y) < 6.0 else "leads around the edge and takes the first man who shows"
        if b.group == "WR" and got.man is not None and got.how in ("climb", "base"):
            text = "blocks " + got.man.label
        elif got.man is not None and got.how != "lead":
            text += f" ({got.man.label})"
        blocks[b.label] = {"how": got.how, "man": None if got.man is None or got.how == "lead" else got.man.label, "kind": kind, "text": text, "pts": [[x, y - w.ball_y] for y, x in pts]}
        if blocks[b.label]["man"]:
            on.setdefault(blocks[b.label]["man"], []).append(b.label)
    defense: List[dict] = []
    for d in w.dfn:
        read = d.info.get("kept") is d
        box = d.x < LOS + BOX and abs(d.y - w.ball_y) < 10.5 and d.group in ("DL", "LB", "S")
        defense.append({"label": d.label, "group": d.group, "x": round(d.x - LOS, 2), "y": round(d.y - w.ball_y, 2), "by": on.get(d.label, []), "read": read,
                        "free": bool(box and not read and not on.get(d.label))})
    front_men = [d for d in w.dfn if d.group in ("DL", "LB") and d.x < LOS + 2.2]
    covered = [b.label for b in line if any(abs(d.y - b.y) <= BR.COVER for d in front_men)]
    order = lambda labs: [b.label for b in sorted(w.off, key=lambda b: -b.y0) if b.label in labs]      # noqa: E731   (de gauche à droite)
    return {"front": key(front), "label": label(front), "aim": round(w.aim - w.ball_y, 2), "blocks": blocks, "defense": defense, "covered": order(covered),
            "pulls": order([lab for lab, b in blocks.items() if b["how"] in PULLING and lab in {o.label for o in line if o.group == "OL"}]), "free": [d["label"] for d in defense if d["free"]]}


def compare(play, at, snap: str, personnel: str, team: str) -> List[dict]:
    """La même course contre les quatre fronts de référence : ce qui change d'un front à l'autre."""
    return [{k: v for k, v in look(play, at, snap, personnel, team, f).items() if k in ("front", "label", "covered", "pulls", "free")} for f in FRONTS[:COMPARED]]
