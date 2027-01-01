"""
Concept de passe créé par le joueur : jusqu'à cinq rôles, listés dans l'ordre de lecture du QB.

Un rôle désigne un joueur par sa position (« n1 » = #1 du côté du concept, « bs1 » = #1 à l'opposé, « back », « te »...), jamais par son
étiquette : le concept vaut pour toute formation qui peut le monter. Il a un tracé obligatoire (préréglé, dessiné, ou « block ») et une
exigence d'alignement facultative.

Le moteur 2D joue le concept tel quel. Il part avec la maîtrise d'un jeu jamais travaillé, et toute modification de fond (rôles, tracés,
options) en fait un concept neuf à réapprendre.
"""
import hashlib
import json
from statistics import median
from typing import Dict, List, Optional, Tuple

from FootballEngine import assignments as AS, concept_eligibility as CE, custom_formation as CF, custom_run as RUN, geometry as G, plays2d, protections as PROT
from FootballEngine.playbook import DEPTHS, PASS_CONCEPTS, PassConcept

PREFIX = "custom:"
MAX_ROLES = 5
WHO = {"n1": "#1 (outside)", "n2": "#2", "n3": "#3", "back": "Running back", "back2": "Second back", "te": "Tight end / H-back on the edge", "te2": "Tight end / H-back on the back side",
       "bs1": "Backside #1", "bs2": "Backside #2"}
NEEDS = {"any": "anywhere", "wide": "split wide", "tight": "close to the formation", "near": "next to the first role (within 7 yards)"}


def routes() -> List[str]:
    """Les tracés qu'on peut donner à un joueur, par ordre alphabétique (les écrans ont leur propre mécanique dans le moteur)."""
    return sorted(r for r in G.ROUTES if r not in plays2d.SCREEN_ROUTES)


def allowed(route: str) -> bool:
    return route in routes() or G.valid_path(route)


def clean(d: dict) -> dict:
    """Définition normalisée, ou ValueError avec la raison."""
    if not isinstance(d, dict):
        raise ValueError("Invalid concept.")
    name = str(d.get("name") or "").strip()[:30]
    if not name or ":" in name:
        raise ValueError("Give your concept a name (without ':').")
    roles_in = [dict(r) for r in d.get("roles") or [] if isinstance(r, dict)]
    if roles_in and roles_in[0].get("need") == "near":            # le premier rôle n'a personne à côté de qui se placer : sans effet, on le remet à « partout »
        roles_in[0]["need"] = "any"
    d = {**d, "roles": roles_in}
    if d.get("kind") == "run":
        return RUN.clean(d, name, WHO, NEEDS)
    roles = [{"who": str(r.get("who")), "route": str(r.get("route")), "need": str(r.get("need") or "any")} for r in d.get("roles") or []]
    if not 1 <= len(roles) <= MAX_ROLES:
        raise ValueError(f"A concept has 1 to {MAX_ROLES} roles.")
    for r in roles:
        if r["who"] not in WHO or r["need"] not in NEEDS or not allowed(r["route"]):
            raise ValueError(f"Invalid role: {r['who']} {r['route']} {r['need']}")
    if len({r["who"] for r in roles}) != len(roles):
        raise ValueError("Each role must be a different player.")
    if all(r["route"] == "block" for r in roles):
        raise ValueError("At least one role must run a route.")
    depth, others = str(d.get("depth") or "auto"), str(d.get("others") or "default")
    if depth != "auto" and depth not in DEPTHS:
        raise ValueError(f"Unknown depth: {depth}")
    if others != "default" and not allowed(others):
        raise ValueError(f"Route not allowed: {others}")
    out = {"name": name, "depth": depth, "play_action": bool(d.get("play_action")), "rollout": bool(d.get("rollout")), "others": others, "roles": roles}
    boot = str(d.get("boot") or "both")                            # de quel côté le QB peut sortir ; absent : celui où le concept est joué
    if boot not in ("both", "left", "right"):
        raise ValueError(f"Unknown rollout side: {boot}")
    if boot != "both" and out["rollout"]:
        out["boot"] = boot
    protection = str(d.get("protection") or "auto")
    if protection != "auto":                                       # absente quand elle est automatique : les concepts déjà créés gardent leur maîtrise
        spec = PROT.parse(protection)                              # ValueError si elle n'existe pas
        if not spec.custom:
            _label, _note, needs_rollout, needs_fake = PROT.SCHEMES[protection]
            if needs_rollout and not out["rollout"]:
                raise ValueError(f"{PROT.SCHEMES[protection][0]} protects a quarterback who leaves the pocket: turn on the rollout.")
            if needs_fake and not out["play_action"]:
                raise ValueError(f"{PROT.SCHEMES[protection][0]} relies on the play fake: turn on play action.")
        else:
            used = {r["who"] for r in roles}
            for who, job, key in (("back", spec.back, "back"), ("te", spec.te, "tight end")):
                if job == "stay" and who in used:
                    raise ValueError(f"The {key} is told to stay in and block: he cannot also run a route in this concept.")
        out["protection"] = protection
    return out


def is_run(d: dict) -> bool:
    return d.get("kind") == "run"


def base_play(d: dict) -> str:
    """Jeu du livre qui accompagne le concept (statistiques, comparaison) : passe générique de même profondeur ou course de même famille."""
    return RUN.base_play(d) if is_run(d) else depth_of(d)


def concept_id(d: dict) -> str:
    """Clé de maîtrise : le nom plus une empreinte du contenu, pour qu'un concept redessiné se réapprenne."""
    body = {k: v for k, v in d.items() if k != "name"}
    key = f"{PREFIX}{d['name']}:{hashlib.sha1(json.dumps(body, sort_keys=True).encode()).hexdigest()[:8]}"
    if is_run(d):
        RUN.register(key, d)
    else:
        AS.register_concept(key, [r["route"] for r in d["roles"]], d["play_action"], protection=d.get("protection", ""))      # ses techniques : celles de ses tracés
    return key


def label_of(key: str) -> str:
    return key[len(PREFIX):].rsplit(":", 1)[0]


def depth_of(d: dict) -> str:
    """Profondeur choisie, sinon celle de la première lecture (son point de rupture) : elle règle le drop du QB et la précision du lancer."""
    if d["depth"] != "auto":
        return d["depth"]
    first = next(r["route"] for r in d["roles"] if r["route"] != "block")
    pts = G.route_shape(first)[0]
    reach = pts[min(1, len(pts) - 1)][0]
    return "short" if reach < 9.0 else "intermediate" if reach < 20.0 else "deep"


def context_points(depth: str, play_action: bool) -> float:
    """Recalage du moteur : la médiane des jeux existants de même profondeur. Rien n'est ajusté au concept : ses tracés font la différence."""
    values = [plays2d.T2.CONCEPT_ADJ.get(c.id, 0.0) for c in PASS_CONCEPTS.values()
              if c.depth == depth and c.play_action == play_action and c.id not in ("short", "intermediate", "deep", "screen")]
    return float(median(values)) if values else 0.0


def _who(look: CE.Look, side: str, who: str) -> Optional[str]:
    other = "right" if side == "left" else "left"
    pool, i = {"n1": (look.report.numbers[side], 0), "n2": (look.report.numbers[side], 1), "n3": (look.report.numbers[side], 2),
               "bs1": (look.report.numbers[other], 0), "bs2": (look.report.numbers[other], 1),
               "back": (sorted(look.report.backs, key=lambda b: look.spots[b].dx), 0),
               "back2": (sorted(look.report.backs, key=lambda b: look.spots[b].dx), 1), "te": (look.edge(side), 0), "te2": (look.edge(other), 0)}[who]
    return pool[i] if i < len(pool) else None


def players(spots, personnel: str, snap: str, side: str) -> Dict[str, str]:
    """Rôle possible -> étiquette du joueur sur cette formation, pour ce côté."""
    report = CF.validate(spots, personnel, snap)
    if not report.legal:
        return {}
    look = CE.Look({s.label: s for s in spots}, report, snap)
    found = {who: _who(look, side, who) for who in WHO}
    return {**{who: lab for who, lab in found.items() if lab}, **{who: RUN.lineman(who, side) for who in RUN.LINE}}


def _assign(d: dict, look: CE.Look, side: str) -> Tuple[Optional[Dict[str, str]], str]:
    core: Dict[str, str] = {}
    first = None
    for who, rule in (d.get("line") or {}).items() if is_run(d) else ():          # règles de bloc : les linemen sont toujours là, un tight end pas toujours
        lab = RUN.lineman(who, side) if who in RUN.LINE else _who(look, side, who)
        if lab is None:
            return None, f"no {RUN.RULED[who].lower()}"
        core[lab] = "rule:" + rule
    carrier = RUN.carrier_of(d, look, side) if is_run(d) else None
    if is_run(d) and RUN.cannot_carry(d, look, side):
        return None, RUN.cannot_carry(d, look, side)
    if carrier in core:
        return None, f"{carrier} carries the ball: he cannot have a blocking rule"
    for r in d["roles"]:
        if r["who"] in RUN.LINE:                                         # lineman : toujours là, sauf s'il tire
            lab = RUN.lineman(r["who"], side)
            if lab in RUN._pullers(d, side):
                return None, f"the {RUN.LINE[r['who']].lower()} already pulls"
            core[lab] = r["job"]
            continue
        lab = _who(look, side, r["who"])
        title = WHO[r["who"]].lower()
        if lab is None:
            return None, f"no {title} on the {side} side"
        if lab == carrier:
            return None, f"{title} is the ball carrier"
        if lab in core:
            return None, f"{title} and another role are the same player ({lab})"
        if lab in look.report.covered and r.get("route", "block") != "block":
            return None, f"{lab} is covered and cannot run a route"
        if r["need"] == "wide" and look.width(lab) < CE.WIDE_SPLIT:
            return None, f"{lab} must be split wide"
        if r["need"] == "tight" and look.width(lab) > CE.MESH_MAX_SPLIT:
            return None, f"{lab} must be close to the formation"
        if r["need"] == "near" and first and abs(look.spots[lab].dy - look.spots[first].dy) > CE.RUB_MAX_GAP:
            return None, f"{lab} is too far from {first}"
        first = first or lab
        core[lab] = r["job"] if is_run(d) else r["route"]
    return core, ""


def eligibility(d: dict, spots, personnel: str, snap: str) -> CE.Eligibility:
    """Côtés où la formation permet le concept ; les tracés du noyau sont rendus dans l'ordre de lecture."""
    report = CF.validate(spots, personnel, snap)
    if not report.legal:
        return CE.Eligibility(reason="; ".join(report.errors))
    look = CE.Look({s.label: s for s in spots}, report, snap)
    if is_run(d):
        why = RUN.needs_of_snap(d, snap)
        if why:
            return CE.Eligibility(reason=why)
    if d.get("play_action") and not look.runners():
        return CE.Eligibility(reason="play action needs a running back to fake to")
    out, reason = [], ""
    for side in CE.SIDES:
        if d.get("rollout") and d.get("boot") not in (None, "both", side):      # le QB sort vers le côté du concept, si son dessin l'y autorise
            continue
        core, why = _assign(d, look, side)
        if core is None:
            reason = reason or why
        else:
            out.append(look.option(side, core))
    return CE.Eligibility(out, "" if out else reason)


def pass_concept(d: dict, read_labels: Tuple[str, ...]) -> PassConcept:
    """Le concept tel que le moteur le joue."""
    depth = depth_of(d)
    return PassConcept(concept_id(d), d["name"], depth, PASS_CONCEPTS[depth].reads, {}, play_action=d["play_action"],
                       read_labels=read_labels, rollout=d["rollout"], ctx_adj=context_points(depth, d["play_action"]),
                       protection=d.get("protection", ""))
