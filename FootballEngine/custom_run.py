"""
Concept de course créé par le joueur (même cycle de vie que custom_concept : montage sur une formation, maîtrise partant de 0).

Le joueur choisit le trou visé, le schéma de bloc (la technique travaillée), les linemen qui tirent, l'action du champ arrière, le porteur,
et la tâche de chaque joueur placé. Il peut aussi nommer le joueur lu : le concept devient une option, le QB lit ce défenseur (laissé sans bloqueur)
et garde le ballon ou le donne au back. Pas de RPO.
"""
from statistics import median
from typing import Dict, List, Optional, Tuple

from FootballEngine import assignments as AS, block_rules as BR, concept_eligibility as CE, custom_formation as CF, plays2d, resolve as R
from FootballEngine.playbook import RUN_PLAYS, RunPlay

HOLES = {"a": ("A gap (next to the center)", "inside", 1.3, 1.2), "b": ("B gap (guard / tackle)", "inside", 3.2, 1.6),
         "c": ("C gap (off tackle)", "inside", 5.8, 1.8), "edge": ("Edge (wide)", "outside", 11.5, 2.5)}
SCHEMES = {"inside_zone": "Inside zone", "outside_zone": "Outside zone (reach)", "gap_power": "Gap / power", "counter_pull": "Counter",
           "gap_lead": "Lead (fullback)", "draw": "Draw"}
# jeu du livre de référence : il porte les statistiques de la ligue et la comparaison du banc de test
BASE_PLAY = {"inside_zone": "inside", "outside_zone": "outside", "gap_power": "power", "counter_pull": "counter", "gap_lead": "power", "draw": "draw"}
PULLERS = {"none": "Nobody", "backside_guard": "Backside guard", "playside_guard": "Playside guard", "backside_tackle": "Backside tackle",
           "guard_tackle": "Backside guard and tackle"}
# ce que fait chaque façon de bloquer, montré dans l'éditeur ; le moteur les joue vraiment différemment (run_schemes.custom)
NOTES = {"inside_zone": "Everyone steps the same way and takes the man in his zone. The back reads the line and hits the first crease.",
         "outside_zone": "Everyone runs sideways and hooks his man's outside shoulder. The back presses wide, then cuts back inside if the edge is closed.",
         "gap_power": "The play side blocks down, toward the center, to wall off the hole. Pullers go through the hole onto a linebacker. Give someone the kick-out to open it.",
         "counter_pull": "The play side blocks down. The first puller kicks out the end, the second one leads through the hole. Pair it with the counter step.",
         "gap_lead": "The line blocks man on man and leaves the linebacker in the hole to the lead blocker: one against one. Give a back the lead task.",
         "draw": "The line shows pass, lets the rush come upfield, then blocks. Pair it with the late handoff."}
ACTIONS = {"straight": "Straight", "counter": "Counter step", "draw": "Draw (late handoff)"}
CARRIERS = {"back": "Running back", "qb": "Quarterback", "back2": "Second back / fullback", "te": "Playside tight end", "te2": "Backside tight end",
            "n1": "#1 receiver, play side", "n2": "#2 receiver, play side", "n3": "#3 receiver, play side", "bs1": "#1 receiver, back side", "bs2": "#2 receiver, back side"}
BACKS = ("back", "back2")
# comment le ballon arrive au porteur ; un receveur ou un tight end prend un jet ou un reverse, un back une remise ou un toss
GIVES = {"handoff": "Handoff", "toss": "Toss (pitched wide)", "jet": "Jet (handed to a man running across)", "reverse": "Reverse (fake to the back first)"}
GIVE_WHY = {"handoff": "The quarterback puts the ball in his belly, close to the line.",
            "toss": "The ball flies to a back already running wide: he gets to the edge sooner, but he catches it deep and the defense sees it.",
            "jet": "He crosses in front of the quarterback at full speed and takes the ball on the move. Draw his motion if you want to choose where he is at the snap.",
            "reverse": "The quarterback fakes to the back, then hands off to a man coming the other way. Slow, but the defense has already started to run."}
IN_BACKFIELD = -2.0       # une remise ou un toss : le porteur doit être au moins à cette profondeur au snap
ACROSS = 1.0              # un jet ou un reverse : au snap, le porteur ne peut pas être plus large que ça du côté où il va
JOBS = {"block": "Block the box", "lead": "Lead through the hole", "kick": "Kick out the end", "kick_back": "Cross and kick out the backside end", "hinge": "Hinge step (close the back side)", "crack": "Crack block inside", "stalk": "Block the defensive back", "runoff": "Run off (decoy)", "fake": "Fake an inside run", "fake_away": "Fake a run to the other side"}
JOB_WHY = {"block": "He takes the nearest free man in the box: a linebacker, or a safety who came down.",
           "lead": "He runs through the hole ahead of the ball and hits the first linebacker who fills it.",
           "kick": BR.WHY["kick_end"],
           "kick_back": BR.WHY["kick_back"],
           "hinge": "He steps inside, then swings back to shut the back side behind the pullers.",
           "fake": "He runs into the line as if he had the ball. Linebackers who read slowly step up with him.",
           "fake_away": "He runs the other way as if he had the ball. Linebackers who read slowly leave the side the play goes to.",
           "crack": "He comes back inside on a linebacker or an end who does not see him coming. It seals the edge, but his cornerback is left free to fill.",
           "stalk": "He gets under control in front of his defensive back and stays between him and the ball.",
           "runoff": "He runs deep to take his defender away. Free against man coverage, useless against a corner who stays to watch the run."}
LINE = {"pt": "Playside tackle", "pg": "Playside guard", "c": "Center", "bg": "Backside guard", "bt": "Backside tackle"}
RULED = {**LINE, "te": "Playside tight end", "te2": "Backside tight end"}          # ceux à qui on peut donner une règle de bloc (block_rules)
LINE_JOBS = ("hinge", "block")            # un lineman qui tire se choisit avec « Pull » ; les autres tâches demandent de partir du champ arrière ou du large
READS = {"none": "No read (handed to the back)", **{k: v[0] for k, v in R.READS.items()}}
MAX_ROLES = 5
KICK_AIM = 3.8          # point visé le plus large d'une course intérieure quand quelqu'un sort l'ailier


def clean(d: dict, name: str, who: dict, needs: dict) -> dict:
    out = {"kind": "run", "name": name}
    for key, table, default in (("hole", HOLES, "b"), ("scheme", SCHEMES, "inside_zone"), ("pullers", PULLERS, "none"),
                                ("action", ACTIONS, "straight"), ("carrier", CARRIERS, "back")):
        out[key] = str(d.get(key) or default)
        if out[key] not in table:
            raise ValueError(f"Unknown {key}: {out[key]}")
    read = str(d.get("read") or "none")
    if read not in READS:
        raise ValueError(f"Unknown read: {read}")
    if read != "none":                                                    # absent quand il n'y a pas de lecture : les concepts déjà créés gardent leur maîtrise
        if out["carrier"] != "back" or out["action"] == "draw":
            raise ValueError("A read play is run by the back (the quarterback keeps it if the read says so), and a draw has nothing to read.")
        out["read"] = read
    roles = [{"who": str(r.get("who")), "job": str(r.get("job")), "need": str(r.get("need") or "any")} for r in d.get("roles") or []]
    if len(roles) > MAX_ROLES:
        raise ValueError(f"A concept has at most {MAX_ROLES} roles.")
    for r in roles:
        if r["who"] not in {**who, **LINE} or r["need"] not in needs or r["job"] not in JOBS:
            raise ValueError(f"Invalid role: {r['who']} {r['job']} {r['need']}")
        if r["who"] in LINE:
            r["need"] = "any"
            if r["job"] not in LINE_JOBS:
                raise ValueError("A lineman can take the hinge step or block. To make him pull, use Pull.")
    line = {str(w): str(r) for w, r in (d.get("line") or {}).items() if r and r != "auto"}
    for w, r in line.items():
        if w not in RULED or r not in BR.RULES:
            raise ValueError(f"Invalid blocking rule: {w} {r}")
        if any(x["who"] == w for x in roles):
            raise ValueError(f"The {RULED[w].lower()} has a blocking rule and a task: keep one of them.")
    if line:                                                              # absent quand tout suit la façon de bloquer : les concepts déjà créés gardent leur maîtrise
        out["line"] = line
    if len({r["who"] for r in roles}) != len(roles):
        raise ValueError("Each role must be a different player.")
    give = str(d.get("give") or ("handoff" if out["carrier"] in (*BACKS, "qb") else "jet"))
    if give not in GIVES:
        raise ValueError(f"Unknown give: {give}")
    if out["carrier"] == "qb":
        give = "handoff"                                                  # il garde le ballon : rien à donner
    if give == "toss" and HOLES[out["hole"]][1] == "inside":
        raise ValueError("A toss goes wide: pick the edge.")
    if give != "handoff" and out["action"] != "straight":
        raise ValueError("The counter step and the late handoff go with a handoff.")
    if give != "handoff":                                                 # absent pour une remise : les concepts déjà créés gardent leur maîtrise
        out["give"] = give
    if out["action"] == "draw" and out["carrier"] == "qb":
        raise ValueError("A draw is handed to a running back.")
    out["roles"] = roles
    return out


def base_play(d: dict) -> str:
    if d.get("read"):
        return "inside_veer_left" if HOLES[d["hole"]][1] == "inside" else "speed_option_left"
    if d.get("give"):                                                     # la course du livre qui donne le ballon de la même façon : elle sert de repère
        return {"toss": "toss_left", "jet": "jet_sweep_left", "reverse": "reverse"}[d["give"]]
    family = BASE_PLAY[d["scheme"]]
    if family == "draw":
        return "draw"
    return f"{family}_left"


def register(key: str, d: dict):
    AS.register_concept(key, ["go"] if any(r["job"] == "runoff" for r in d["roles"]) else [], False,
                        run="option_read" if d.get("read") else d["scheme"], qb="option" if d.get("read") else "keep" if d["carrier"] == "qb" else "handoff")


def _pullers(d: dict, side: str):
    opposite, same = ("R", "L") if side == "left" else ("L", "R")
    ruled = {lineman(w, side) for w in d.get("line") or {} if w in LINE}          # la règle donnée à un lineman remplace le choix d'ensemble
    return tuple(x for x in {"none": (), "backside_guard": (f"{opposite}G",), "playside_guard": (f"{same}G",), "backside_tackle": (f"{opposite}T",),
            "guard_tackle": (f"{opposite}G", f"{opposite}T")}[d["pullers"]] if x not in ruled)


def lineman(who: str, side: str) -> str:
    """L'étiquette du lineman nommé par son rôle, pour un jeu de ce côté."""
    same = "L" if side == "left" else "R"
    return "C" if who == "c" else (same if who[0] == "p" else "R" if same == "L" else "L") + who[1].upper()


def flipped(lab: str) -> str:
    """Étiquette d'un lineman quand le jeu se retourne : le guard gauche devient le guard droit ; les autres joueurs gardent la leur."""
    return {"LT": "RT", "RT": "LT", "LG": "RG", "RG": "LG"}.get(lab, lab)


def advice(d: dict) -> List[str]:
    """Ce qui manque pour que la façon de bloquer choisie ait du sens."""
    out, line = [], d.get("line") or {}
    rules = set(line.values())
    jobs = {r["job"] for r in d["roles"]} | {{"kick_end": "kick", "pull": "lead", "hinge": "hinge"}.get(r, "") for r in rules}
    gone = [RULED[w].lower() for w, r in line.items() if r in BR.PULLS]
    if len(gone) > 3:
        out.append(f"{len(gone)} blockers leave the line: nobody is left to block the front.")
    if "pin_pull" in rules and HOLES[d["hole"]][1] == "inside":
        out.append("Pin and pull sends blockers around the edge: it fits the wide hole.")
    if "kick_force" in rules and HOLES[d["hole"]][1] == "inside":
        out.append("The force player is outside the line: kicking him out opens the wide hole, not an inside one.")
    if line.get("bt") in BR.PULLS and "hinge" not in jobs and not d.get("read"):
        out.append("The backside tackle leaves and nobody closes behind him: the end can chase the back down. Give a tight end or a back on that side the hinge step.")
    if d["scheme"] == "counter_pull" and d["pullers"] == "none" and not gone:
        out.append("A counter needs a puller: nobody kicks out the end.")
    if d["scheme"] == "gap_power" and "kick" not in jobs:
        out.append("Nobody kicks out the end: give the task to a back or a tight end, or the widest lineman blocks him where he stands.")
    if d["scheme"] == "gap_lead" and "lead" not in jobs:
        out.append("Nobody leads: a fullback does it on his own if there is one, otherwise the linebacker is free.")
    if d["pullers"] in ("backside_tackle", "guard_tackle") and "hinge" not in jobs and not d.get("read"):
        out.append("The backside tackle leaves and nobody closes behind him: the end can chase the back down. Give a tight end or a back on that side the hinge step.")
    if d["pullers"] in ("none", "playside_guard") and "hinge" in jobs and not any(line.get(w) in BR.PULLS for w in ("bg", "bt")):
        out.append("The hinge step closes the gap of a lineman who left on the back side: here nobody pulls from there, a normal block does more.")
    if d["scheme"] in ("inside_zone", "outside_zone") and d["pullers"] != "none":
        out.append("A zone line moves together: a puller leaves a gap behind him.")
    if d["scheme"] == "outside_zone" and HOLES[d["hole"]][1] == "inside":
        out.append("Outside zone stretches the defense sideways: it fits the wide hole.")
    if d.get("give") in ("jet", "reverse") and HOLES[d["hole"]][1] == "inside":
        out.append("A man running across at full speed gets to the edge: an inside hole makes him stop and turn.")
    if d.get("give") == "toss" and "crack" not in jobs and not gone:
        out.append("On a toss the back needs someone in front: a crack block from a receiver, or a lineman who pulls.")
    if d["scheme"] == "draw" and d["action"] != "draw":
        out.append("The line shows pass, but the ball is handed off right away: choose the late handoff.")
    return out


def carrier_of(d: dict, look: CE.Look, side: str = "left") -> Optional[str]:
    if d["carrier"] == "qb":
        return "QB"
    if d["carrier"] == "back":
        backs = look.runners()
        return backs[0] if backs else None
    from FootballEngine.custom_concept import _who
    return _who(look, side, d["carrier"])


def cannot_carry(d: dict, look: CE.Look, side: str) -> str:
    """Pourquoi ce porteur ne peut pas avoir le ballon de ce côté ; vide s'il peut."""
    lab = carrier_of(d, look, side)
    if lab is None:
        return "needs a running back in the backfield" if d["carrier"] in BACKS else f"no {CARRIERS[d['carrier']].lower()}"
    if lab == "QB":
        return ""
    if d.get("give") in (None, "toss") and look.spots[lab].dx > IN_BACKFIELD:
        return f"{lab} is on the line: give him the ball on a jet or a reverse, or bring him into the backfield in motion"
    if d.get("give") in ("jet", "reverse") and look.spots[lab].on_line:
        return f"{lab} is on the line of scrimmage: he cannot be in motion at the snap. Move him a yard back"
    if d.get("give") in ("jet", "reverse") and (1 if side == "left" else -1) * look.spots[lab].dy > ACROSS:
        return f"{lab} is already on the side the play goes to: give the ball to a man coming from the other side, or send him in motion"
    return ""


def needs_of_snap(d: dict, snap: str) -> str:
    if d.get("read") and snap not in CE.BACKFIELD_QB:
        return "the quarterback must be in shotgun or pistol to read a defender"
    if d["carrier"] == "qb" and snap not in CE.BACKFIELD_QB:
        return "the quarterback must be in shotgun or pistol"
    if d["action"] == "draw" and snap != "shotgun":
        return "a draw needs a shotgun snap"
    return ""


def play(d: dict, key: str, side: str, jobs: Dict[str, str], runner: str = "") -> RunPlay:
    """Le concept monté d'un côté, tel que le moteur le joue."""
    _label, gap, offset, width = HOLES[d["hole"]]
    sign = 1 if side == "left" else -1
    pullers = _pullers(d, side)
    front = d["scheme"]
    rules = {lab: job[5:] if job.startswith("rule:") else job for lab, job in jobs.items() if job.startswith("rule:") or job == "kick_back"}      # un receveur ou un back peut aussi traverser (slice)
    jobs = {lab: job for lab, job in jobs.items() if lab not in rules}
    kick = next((lab for lab, job in jobs.items() if job == "kick"), "")
    if kick and rules:                                                   # la ligne a ses règles : le kick-out aussi, il prend le premier homme qu'elles laissent dehors
        rules[kick] = "kick_end"
        del jobs[kick]
    if (kick or front == "counter_pull" and pullers or "kick_end" in rules.values()) and gap == "inside":                                 # l'ailier est sorti : on passe à l'intérieur de ce bloc
        offset, width = min(offset, KICK_AIM), min(width, 1.5)
    style = "sneak" if d["carrier"] == "qb" else {"straight": "base", "counter": "counter", "draw": "draw"}[d["action"]]
    draw = RUN_PLAYS["draw"]                 # la surprise d'un draw dépend du personnel adverse : mêmes points que celui du livre
    fit, adj = (dict(draw.fit), plays2d.T2.RUN_ADJ.get("draw", 0.0)) if d["scheme"] == "draw" else ({}, 0.0)               # aucun point caché : ce que vaut le dessin vient du terrain
    read = d.get("read", "")
    if read:                                                     # option : le QB lit, le style se règle sur sa décision (il garde : il porte)
        book = [p for p in RUN_PLAYS.values() if p.option and p.gap == gap and p.carrier == "QB" and not p.style]
        fit = dict(book[0].fit) if book else {}
        style = "counter" if d["action"] == "counter" else ""
        return RunPlay(key, d["name"], gap, side, fit, carrier="RB", style=style, bonus=float(median(p.bonus for p in book)) if book else 0.0, option=True,
                       aim=sign * offset, width=width, pullers=pullers, jobs=dict(jobs), rules=rules, ctx_adj=adj, read=read, front=front, kick=kick)
    return RunPlay(key, d["name"], gap, side, fit, carrier="QB" if d["carrier"] == "qb" else "RB" if d["carrier"] in BACKS else "WR", style=style, runner="" if d["carrier"] in ("qb", "back") else runner, give=d.get("give", ""),
                   aim=sign * offset, width=width, pullers=pullers, jobs=dict(jobs), rules=rules, ctx_adj=adj, front=front, kick=kick)
