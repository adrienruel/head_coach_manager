"""
Concept de course créé par le joueur (même cycle de vie que custom_concept : montage sur une formation, maîtrise partant de 0).

Le joueur choisit le trou visé, le schéma de bloc (la technique travaillée), les linemen qui tirent, l'action du champ arrière, le porteur,
et la tâche de chaque joueur placé. Il peut aussi nommer le joueur lu : le concept devient une option, le QB lit ce défenseur (laissé sans bloqueur)
et garde le ballon ou le donne au back, choisir une option complète (run_schemes.OPTIONS) ou y accrocher une passe rapide (RPO). Les courses du livre s'ouvrent ici
comme point de départ (book_concept).
"""
from dataclasses import replace
from statistics import median
from typing import Dict, List, Optional, Tuple

from FootballEngine import assignments as AS, block_rules as BR, concept_eligibility as CE, custom_formation as CF, plays2d, resolve as R
from FootballEngine import run_schemes as RSC
from FootballEngine.playbook import RUN_PLAYS, RunPlay

# point d'attaque du back, de l'intérieur vers l'extérieur : (nom, course intérieure ou extérieure, yards depuis le ballon, largeur du couloir)
HOLES = {"mid": ("Straight ahead (behind the center)", "inside", 0.0, 1.4), "a": ("A gap (next to the center)", "inside", 1.3, 1.2), "guard": ("Outside leg of the guard", "inside", 2.6, 1.6),
         "b": ("B gap (guard / tackle)", "inside", 3.2, 1.6), "c": ("C gap (off tackle)", "inside", 5.8, 1.8), "off": ("Outside leg of the tight end", "outside", 8.8, 2.3),
         "edge": ("Edge (wide)", "outside", 11.5, 2.5), "numbers": ("The numbers (very wide)", "outside", 14.0, 2.7)}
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
GIVES = {"handoff": "Handoff", "quick": "Quick handoff (dive)", "sneak": "Quarterback sneak", "toss": "Toss (pitched wide)", "jet": "Jet (handed to a man running across)", "reverse": "Reverse (fake to the back first)"}
GIVE_WHY = {"handoff": "The quarterback puts the ball in his belly, close to the line.",
            "quick": "The ball is in his belly right after the snap. No time to read anything: it hits before the linebackers move.",
            "sneak": "The quarterback pushes behind his center for a yard or two. Three yards at most.",
            "toss": "The ball flies to a back already running wide: he gets to the edge sooner, but he catches it deep and the defense sees it.",
            "jet": "He crosses in front of the quarterback at full speed and takes the ball on the move. Draw his motion if you want to choose where he is at the snap.",
            "reverse": "The quarterback fakes to the back, then hands off to a man coming the other way. Slow, but the defense has already started to run."}
IN_BACKFIELD = -2.0       # une remise ou un toss : le porteur doit être au moins à cette profondeur au snap
ACROSS = 1.0              # un jet ou un reverse : au snap, le porteur ne peut pas être plus large que ça du côté où il va
JOBS = {"block": "Block the box", "lead": "Lead through the hole", "kick": "Kick out the end", "kick_back": "Cross and kick out the backside end", "kick_dt": "Trap the tackle (wham)", "kick_force": "Kick out the force player", "hinge": "Hinge step (close the back side)", "crack": "Crack block inside", "stalk": "Block the defensive back", "runoff": "Run off (decoy)", "fake": "Fake an inside run", "fake_away": "Fake a run to the other side"}
JOB_WHY = {"block": "He takes the nearest free man in the box: a linebacker, or a safety who came down.",
           "lead": "He runs through the hole ahead of the ball and hits the first linebacker who fills it.",
           "kick": BR.WHY["kick_end"],
           "kick_back": BR.WHY["kick_back"], "kick_dt": BR.WHY["kick_dt"], "kick_force": BR.WHY["kick_force"],
           "hinge": "He steps inside, then swings back to shut the back side behind the pullers.",
           "fake": "He runs into the line as if he had the ball. Linebackers who read slowly step up with him.",
           "fake_away": "He runs the other way as if he had the ball. Linebackers who read slowly leave the side the play goes to.",
           "crack": "He comes back inside on a linebacker or an end who does not see him coming. It seals the edge, but his cornerback is left free to fill.",
           "stalk": "He gets under control in front of his defensive back and stays between him and the ball.",
           "runoff": "He runs deep to take his defender away. Free against man coverage, useless against a corner who stays to watch the run."}
LINE = {"pt": "Playside tackle", "pg": "Playside guard", "c": "Center", "bg": "Backside guard", "bt": "Backside tackle"}
RULED = {**LINE, "te": "Playside tight end", "te2": "Backside tight end"}          # ceux à qui on peut donner une règle de bloc (block_rules)
LINE_JOBS = ("hinge", "block")            # un lineman qui tire se choisit avec « Pull » ; les autres tâches demandent de partir du champ arrière ou du large
OPTIONS = {"": "Simple read (same hole)", **{k: o.label for k, o in RSC.OPTIONS.items()}}
OPTION_WHY = {"": "The quarterback reads the defender you choose and keeps or gives. Both run to the same side.", **{k: o.why for k, o in RSC.OPTIONS.items()}}
RPOS = {"": "No pass", "bubble": "Bubble screen", "slant": "Slant", "stick": "Stick", "glance": "Glance (deep slant)", "pop": "Pop pass to the tight end"}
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
    opt, rpo = str(d.get("opt") or ""), str(d.get("rpo") or "")
    if opt not in OPTIONS or rpo not in RPOS:
        raise ValueError(f"Unknown option: {opt or rpo}")
    if opt:                                                               # option complète : qui est lu et où court le QB font partie de sa façon de jouer
        if out["carrier"] != "back" or out["action"] == "draw":
            raise ValueError("An option is given to the running back, or kept by the quarterback.")
        out["opt"], o = opt, RSC.OPTIONS[opt]
        out.pop("read", None)
        if (o.sweep or o.pitch) != (HOLES[out["hole"]][1] == "outside"):
            raise ValueError("On this option the back runs wide: pick an outside hole." if o.sweep or o.pitch else "On this option the back hits inside: pick an inside hole.")
    if rpo:
        if out["carrier"] != "back" or opt or read != "none" or out["action"] != "straight" or HOLES[out["hole"]][1] != "inside":
            raise ValueError("A run-pass option goes with a simple inside handoff to the back.")
        out["rpo"] = rpo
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
    if give == "sneak" and out["carrier"] != "qb":
        raise ValueError("Only the quarterback runs a sneak.")
    if out["carrier"] == "qb" and give != "sneak":
        give = "handoff"                                                  # il garde le ballon : rien à donner
    if give == "toss" and HOLES[out["hole"]][1] == "inside":
        raise ValueError("A toss goes wide: pick the edge.")
    if (opt or rpo) and give != "handoff":
        raise ValueError("The quarterback decides who has the ball: choose a handoff.")
    if give != "handoff" and out["action"] != "straight":
        raise ValueError("The counter step and the late handoff go with a handoff.")
    if give != "handoff":                                                 # absent pour une remise : les concepts déjà créés gardent leur maîtrise
        out["give"] = give
    if out["action"] == "draw" and out["carrier"] == "qb":
        raise ValueError("A draw is handed to a running back.")
    out["roles"] = roles
    return out


def base_play(d: dict) -> str:
    if d.get("rpo"):
        return f"rpo_{d['rpo']}_left"
    if d.get("opt"):
        return {"zone_read": "read_option_left", "veer": "inside_veer_left", "midline": "midline_left", "power_read": "power_read_left", "counter_read": "counter_read_left", "speed": "speed_option_left",
                "load": "load_option_left", "triple": "triple_option_left"}[d["opt"]]
    if d.get("read"):
        return "inside_veer_left" if HOLES[d["hole"]][1] == "inside" else "speed_option_left"
    if d.get("give"):                                                     # la course du livre qui donne le ballon de la même façon : elle sert de repère
        return {"toss": "toss_left", "jet": "jet_sweep_left", "reverse": "reverse", "quick": "dive", "sneak": "qb_sneak"}[d["give"]]
    family = BASE_PLAY[d["scheme"]]
    if family == "draw":
        return "draw"
    return f"{family}_left"


DEFINED = set()                            # clés des courses créées déjà montées (film.is_pass)


def register(key: str, d: dict):
    DEFINED.add(key)
    AS.register_concept(key, ["go"] if any(r["job"] == "runoff" for r in d["roles"]) else [], False,
                        run="option_read" if d.get("read") or d.get("opt") else d["scheme"], qb="option" if d.get("read") or d.get("opt") or d.get("rpo") else "keep" if d["carrier"] == "qb" else "handoff")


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
    if d["scheme"] == "gap_power" and "kick" not in jobs and not d.get("opt") and not d.get("read") and not rules & {"kick_dt", "kick_force", "combo_out", "combo_in"} and "kick_dt" not in jobs:
        out.append("Nobody kicks out the end: give the task to a back or a tight end, or the widest lineman blocks him where he stands.")
    if d["scheme"] == "gap_lead" and "lead" not in jobs:
        out.append("Nobody leads: a fullback does it on his own if there is one, otherwise the linebacker is free.")
    if d["pullers"] in ("backside_tackle", "guard_tackle") and not jobs & {"hinge", "kick_back"} and not d.get("read") and not d.get("opt"):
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
    if d.get("give") in (None, "toss", "quick") and look.spots[lab].dx > IN_BACKFIELD:
        return f"{lab} is on the line: give him the ball on a jet or a reverse, or bring him into the backfield in motion"
    if d.get("give") in ("jet", "reverse") and look.spots[lab].on_line:
        return f"{lab} is on the line of scrimmage: he cannot be in motion at the snap. Move him a yard back"
    if d.get("give") in ("jet", "reverse") and (1 if side == "left" else -1) * look.spots[lab].dy > ACROSS:
        return f"{lab} is already on the side the play goes to: give the ball to a man coming from the other side, or send him in motion"
    return ""


def needs_of_snap(d: dict, snap: str) -> str:
    if d.get("rpo") and snap not in CE.BACKFIELD_QB:
        return "the quarterback must be in shotgun or pistol to throw off the run"
    if d.get("read") and snap not in CE.BACKFIELD_QB:
        return "the quarterback must be in shotgun or pistol to read a defender"
    if d["carrier"] == "qb" and d.get("give") != "sneak" and snap not in CE.BACKFIELD_QB:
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
    rules = {lab: job[5:] if job.startswith("rule:") else job for lab, job in jobs.items() if job.startswith("rule:") or job in ("kick_back", "kick_dt", "kick_force")}      # un receveur ou un back peut aussi traverser (slice)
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
    if d.get("opt"):                                             # le côté du jeu est celui où court le QB (et où vont les linemen qui tirent) ; le back va au trou choisi, du même côté ou à l'opposé
        o = RSC.OPTIONS[d["opt"]]
        base = RUN_PLAYS[base_play(d)]
        return RunPlay(key, d["name"], base.gap, side, dict(base.fit), carrier=base.carrier, style=base.style, bonus=base.bonus, option=True, aim=sign * o.keep, width=width,
                       pullers=pullers, jobs=dict(jobs), rules=rules, ctx_adj=plays2d.T2.RUN_ADJ.get(base.id, 0.0), read=base.read, front=front, kick=kick, opt=d["opt"], give_aim=(-1.0 if o.away else 1.0) * max(offset, 1.2))
    if d.get("give") == "sneak":
        return replace(RUN_PLAYS["qb_sneak"], id=key, name=d["name"], aim=0.01 * sign, width=1.5, jobs=dict(jobs), rules=rules, front=front, kick=kick, ctx_adj=plays2d.T2.RUN_ADJ.get("qb_sneak", 0.0))
    return RunPlay(key, d["name"], gap, side, fit, carrier="QB" if d["carrier"] == "qb" else "RB" if d["carrier"] in BACKS else "WR", style=style, runner="" if d["carrier"] in ("qb", "back") else runner, give=d.get("give", ""),
                   aim=sign * max(offset, 0.01), width=width, pullers=pullers, jobs=dict(jobs), rules=rules, ctx_adj=adj, front=front, kick=kick)


# ----------------------------------------------------------------------------- les courses du livre, écrites comme un coach les dessinerait dans l'éditeur
# base de la course -> (personnel, formation, concept) ; les rôles suivis de « ? » ne sont mis que si la formation a ce joueur
_BUCK = {"pg": "kick_force", "bg": "pull"}
BOOK: Dict[str, Tuple[str, str, dict]] = {
    "inside": ("11", "under_center", dict(hole="guard", scheme="inside_zone")),
    "inside_center": ("11", "under_center", dict(hole="mid", scheme="inside_zone")),
    "outside": ("11", "under_center", dict(hole="edge", scheme="outside_zone")),
    "stretch": ("11", "under_center", dict(hole="off", scheme="outside_zone")),
    "lead_stretch": ("21", "i_form", dict(hole="off", scheme="outside_zone", roles=[("back2", "kick_force")])),
    "dive": ("21", "i_form", dict(hole="mid", scheme="inside_zone", give="quick")),
    "qb_sneak": ("11", "under_center", dict(hole="mid", scheme="inside_zone", carrier="qb", give="sneak")),
    "iso": ("21", "i_form", dict(hole="guard", scheme="gap_lead", roles=[("back2", "lead")])),
    "draw": ("11", "shotgun", dict(hole="mid", scheme="draw", action="draw")),
    "qb_draw": ("11", "shotgun", dict(hole="mid", scheme="gap_lead", carrier="qb", roles=[("back", "lead")])),
    "power": ("11", "under_center", dict(hole="b", scheme="gap_power", pullers="backside_guard", roles=[("te", "kick")])),
    "power_1b": ("11", "under_center", dict(hole="b", scheme="gap_power", pullers="backside_guard", roles=[("te", "kick")])),
    "qb_power": ("11", "shotgun", dict(hole="b", scheme="gap_power", pullers="backside_guard", carrier="qb", roles=[("te", "kick"), ("back", "lead")])),
    "duo": ("11", "under_center", dict(hole="guard", scheme="gap_power", line={"c": "combo_out", "pt": "combo_out"})),
    "trap": ("11", "under_center", dict(hole="a", scheme="gap_power", line={"bg": "kick_dt"})),
    "wham": ("21", "i_form", dict(hole="a", scheme="gap_power", roles=[("back2", "kick_dt")])),
    "buck": ("11", "under_center", dict(hole="off", scheme="gap_power", line=_BUCK)),
    "pin_pull": ("11", "under_center", dict(hole="off", scheme="outside_zone", line={k: "pin_pull" for k in ("te", "pt", "pg", "c", "bg")})),
    "zone_slice": ("11", "under_center", dict(hole="b", scheme="inside_zone", roles=[("te", "kick_back")])),
    "counter": ("11", "under_center", dict(hole="b", scheme="counter_pull", pullers="backside_guard", action="counter")),
    "gt_counter": ("21", "i_form", dict(hole="b", scheme="counter_pull", pullers="guard_tackle", action="counter", roles=[("back2", "kick_back")])),
    "counter_lead": ("21", "i_form", dict(hole="b", scheme="counter_pull", pullers="backside_guard", action="counter", roles=[("back2", "lead")])),
    "toss": ("11", "under_center", dict(hole="numbers", scheme="outside_zone", give="toss")),
    "crack_toss": ("11", "under_center", dict(hole="numbers", scheme="outside_zone", give="toss", line={"pt": "kick_force"}, roles=[("n1", "crack")])),
    "jet_sweep": ("11", "shotgun", dict(hole="numbers", scheme="outside_zone", carrier="bs2", give="jet")),
    "reverse": ("11", "under_center", dict(hole="numbers", scheme="outside_zone", carrier="bs1", give="reverse")),
    "read_option": ("11", "shotgun", dict(hole="guard", scheme="inside_zone", opt="zone_read")),
    "inside_veer": ("11", "shotgun", dict(hole="guard", scheme="inside_zone", opt="veer")),
    "midline": ("11", "shotgun", dict(hole="a", scheme="inside_zone", opt="midline")),
    "power_read": ("11", "shotgun", dict(hole="off", scheme="gap_power", pullers="backside_guard", opt="power_read")),
    "counter_read": ("11", "shotgun", dict(hole="off", scheme="counter_pull", pullers="guard_tackle", action="counter", opt="counter_read")),
    "speed_option": ("11", "shotgun", dict(hole="edge", scheme="inside_zone", opt="speed")),
    "load_option": ("21", "i_form", dict(hole="edge", scheme="inside_zone", opt="load", roles=[("back2", "kick")])),
    "triple_option": ("21", "i_form", dict(hole="edge", scheme="inside_zone", opt="triple")),
    **{f"rpo_{k}": ("11", "shotgun", dict(hole="guard", scheme="inside_zone", rpo=k)) for k in RPOS if k},
}


def book_concept(play_id: str) -> Tuple[str, str, dict]:
    """(personnel, formation, concept) d'une course du livre, prête à être retouchée. Le concept n'a pas le nom du jeu : une fois changé, c'est celui du joueur."""
    base = play_id if play_id in BOOK else RSC.base(play_id)
    personnel, formation, d = BOOK[base]
    out = {"kind": "run", "name": f"My {RUN_PLAYS[play_id].name.lower()}"[:30], "pullers": "none", "action": "straight", "carrier": "back", "read": "none", **{k: v for k, v in d.items() if k != "roles"},
           "roles": [{"who": who, "job": job, "need": "any"} for who, job in d.get("roles", ())]}
    if "line" in out:
        out["line"] = dict(out["line"])
    return personnel, formation, out
