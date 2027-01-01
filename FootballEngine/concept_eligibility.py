"""
Quels concepts une formation permet. Le noyau d'un concept est décrit par la position réelle (côté, #1 / #2 / #3 depuis la touche, backs),
pas par l'étiquette (X, Z, SL) : il reste juste sur une formation créée par le joueur.

Ajouter un concept = écrire une règle et l'inscrire dans RULES. Une règle reçoit le Look et rend (options, raison du refus).
"""
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Sequence, Tuple

from FootballEngine import custom_formation as CF

MESH_MAX_SPLIT = 12.0      # au-delà, un drag met trop de temps à atteindre le croisement
WIDE_SPLIT = 10.0          # à partir d'ici, un receveur a la place de jouer vers la touche ou vers le poteau
RUB_MAX_GAP = 7.0          # écart maximal entre deux receveurs pour qu'un croisement gêne la défense
EDGE_MAX = 9.0             # un TE ou H-back jusqu'à cette largeur bloque le bord
BACKFIELD_QB = ("shotgun", "pistol")
ASSIGNMENTS = ("carry", "lead", "block", "fake", "wham", "crack")     # tâches du noyau qui ne sont pas des routes
SIDES = ("left", "right")


@dataclass
class Option:
    side: str                      # « left », « right » ou « both »
    core: Dict[str, str]           # étiquette -> route obligatoire
    free: List[str]                # joueurs hors noyau (tracé modifiable)
    plays: Tuple[str, ...] = ()    # courses du livre à qui ce noyau appartient (vide : tous les jeux du concept)


@dataclass
class Eligibility:
    options: List[Option] = field(default_factory=list)
    reason: str = ""               # rempli quand il n'y a aucune option

    @property
    def eligible(self) -> bool:
        return bool(self.options)


@dataclass
class Look:
    spots: Dict[str, CF.Spot]
    report: CF.Report
    snap: str = "shotgun"

    def runners(self) -> List[str]:
        """Les running backs dans le champ arrière, le plus profond d'abord (le porteur ; le suivant mène le bloc)."""
        return sorted((b for b in self.report.backs if self.spots[b].group == "RB"), key=lambda b: self.spots[b].dx)

    def leads(self) -> List[str]:
        """Qui mène le bloc : le fullback (le second back), à défaut un TE ou H-back en retrait (le « sniffer »)."""
        sniffers = [b for b in self.report.backs if self.spots[b].group == "TE"]
        return self.runners()[1:2] or sorted(sniffers, key=lambda b: self.spots[b].dx)[:1]

    def edge(self, side: str) -> List[str]:
        """TE ou H-back collé à la ligne de ce côté (un joueur couvert bloque aussi), hors backs."""
        sign = 1 if side == "left" else -1
        return [lab for lab, s in self.spots.items()
                if s.group != "WR" and lab not in self.report.backs and CF.TACKLE_BOX <= sign * s.dy <= EDGE_MAX]

    def flats(self, side: str) -> List[str]:
        """Qui peut aller au flat de ce côté : le #3, sinon un back (un back dans l'axe sort des deux côtés, un back décalé seulement du sien)."""
        sign = 1 if side == "left" else -1
        return self.report.numbers[side][2:3] or [b for b in self.report.backs if sign * self.spots[b].dy >= 0]

    def width(self, label: str) -> float:
        return abs(self.spots[label].dy)

    def option(self, side: str, core: Dict[str, str], plays: Tuple[str, ...] = ()) -> Option:
        return Option(side, core, [label for label in self.spots if label not in core], plays)


def _mesh(look: Look) -> Tuple[List[Option], str]:
    inside = {}
    for side in SIDES:
        near = [lab for lab in look.report.numbers[side] if abs(look.spots[lab].dy) <= MESH_MAX_SPLIT]
        if not near:
            return [], f"no receiver close enough to the line's middle on the {side} side to run a drag"
        inside[side] = near[-1]
    return [look.option("both", {inside["left"]: "drag", inside["right"]: "drag"})], ""


def _smash(look: Look) -> Tuple[List[Option], str]:
    out = [look.option(side, {nums[0]: "hitch", nums[1]: "corner"})
           for side, nums in ((s, look.report.numbers[s]) for s in SIDES) if len(nums) >= 2]
    return out, "" if out else "needs two receivers on the same side"


def _stick(look: Look) -> Tuple[List[Option], str]:
    out = []
    for side in SIDES:
        nums = look.report.numbers[side]
        if len(nums) < 2:
            continue
        out += [look.option(side, {nums[1]: "stick", flat: "flat"}) for flat in look.flats(side)]
    return out, "" if out else "needs two receivers on one side plus a third receiver or a back to that side"


def _verticals(look: Look) -> Tuple[List[Option], str]:
    left, right = (look.report.numbers[s] for s in SIDES)
    if not left or not right or len(left) + len(right) < 4:
        return [], "needs four receivers split out, with at least one on each side"
    core = {nums[0]: "go" for nums in (left, right)}                       # les deux #1 à l'extérieur
    inner = sorted(left[1:] + right[1:], key=lambda lab: abs(look.spots[lab].dy))
    core.update({lab: "seam" for lab in inner[:2]})
    return [look.option("both", core)], ""


def _per_side(look: Look, build: Callable[[str, List[str]], List[Dict[str, str]]], reason: str) -> Tuple[List[Option], str]:
    out = [look.option(side, core) for side in SIDES for core in build(side, look.report.numbers[side])]
    return out, "" if out else reason


def _slant(look):
    # slant / flat : le #1 rentre, un partenaire (#2 ou back) attire le défenseur vers la touche
    return _per_side(look, lambda side, n: [{n[0]: "slant", f: "flat"} for f in (n[1:2] or look.flats(side))] if n else [],
                     "needs a receiver plus a second receiver or a back to the same side")


def _hitch_curl(look):
    left, right = (look.report.numbers[s] for s in SIDES)
    if not left or not right:
        return [], "needs a receiver on each side"
    return [look.option("both", {left[0]: "curl", right[0]: "curl"})], ""


def _out_routes(look):
    return _per_side(look, lambda side, n: [{n[0]: "deep_out"}] if n and look.width(n[0]) >= WIDE_SPLIT else [],
                     "needs a receiver split wide")


def _texas(look):
    def build(side, n):
        sign = 1 if side == "left" else -1
        backs = [b for b in look.report.backs if sign * look.spots[b].dy >= 0]
        return [{b: "angle", n[-1]: "seam"} for b in backs] if n else []
    return _per_side(look, build, "needs a back and a receiver to the same side")


def _hi_lo(look):
    return _per_side(look, lambda side, n: [{n[0]: "curl", n[1]: "flat"}] if len(n) >= 2 else [],
                     "needs two receivers on the same side")


def _option_routes(look):
    def build(side, n):
        inside = [lab for i, lab in enumerate(n) if i > 0 or look.width(lab) <= MESH_MAX_SPLIT]
        return [{lab: "y_opt"} for lab in inside]
    return _per_side(look, build, "needs an inside receiver")


def _run_shoot(look):
    return _per_side(look, lambda side, n: [{n[0]: "fade_option", n[1]: "seam_option"}] if len(n) >= 2 and look.width(n[0]) >= WIDE_SPLIT else [],
                     "needs two receivers on the same side, the outside one split wide")


def _rub(look):
    return _per_side(look, lambda side, n: [{n[0]: "out", n[1]: "slant"}]
                     if len(n) >= 2 and look.width(n[0]) - look.width(n[1]) <= RUB_MAX_GAP else [],
                     "needs two receivers close together on the same side")


def _yankee(look):
    def build(side, n):
        other = look.report.numbers["right" if side == "left" else "left"]
        return [{n[0]: "post", other[-1]: "deep_cross"}] if n and other and look.width(n[0]) >= WIDE_SPLIT else []
    return _per_side(look, build, "needs a wide receiver for the post and a receiver on the other side to cross")


def _spacing(look):
    return _per_side(look, lambda side, n: [{n[0]: "corner", n[1]: "out", f: "flat"} for f in look.flats(side)] if len(n) >= 2 else [],
                     "needs three receiving threats to the same side")


def _crossers(look):
    return _per_side(look, lambda side, n: [{n[0]: "dig", n[1]: "drag"}] if len(n) >= 2 else [],
                     "needs two receivers on the same side")


def _dig(look):
    return _per_side(look, lambda side, n: [{n[0]: "dig", n[1]: "seam"}] if len(n) >= 2 else [],
                     "needs two receivers on the same side")


def _post(look):
    return _per_side(look, lambda side, n: [{n[0]: "post"}] if n and look.width(n[0]) >= WIDE_SPLIT else [],
                     "needs a receiver split wide")


def _backs(look):
    out = [look.option("both", {back: "flat"}) for back in look.report.backs]
    return out, "" if out else "needs a back in the backfield"


# ----------------------------------------------------------------------------- courses
# Chaque course a son noyau. Les OL sont toujours dans le noyau (la zone, le guard qui tire) : ils sont décrits par `RunCore` (mêmes mots que custom_run :
# trou, schéma de bloc, linemen qui tirent, action du champ arrière, porteur). Les cinq joueurs placés ont leur tâche dans `Option.core` quand le jeu en demande une
# (le fullback qui mène, le TE qui scelle le bord, le receveur qui crack) ; les autres sont libres.
NO_BACK = "needs a running back in the backfield"


@dataclass(frozen=True)
class RunCore:
    hole: str            # custom_run.HOLES : a / b / c / edge
    scheme: str          # custom_run.SCHEMES
    pullers: str         # custom_run.PULLERS
    action: str          # straight / counter / draw / pitch / sneak
    carrier: str         # back / qb / wr
    tasks: Tuple[str, ...] = ()      # tâches des joueurs placés dans le noyau (voir _task) ; « ? » : seulement s'il y a le joueur


_S, _C, _D = "straight", "counter", "draw"
RUN_CORES: Dict[str, RunCore] = {
    # inside zone, short yardage
    "inside": RunCore("b", "inside_zone", "none", _S, "back", ("lead?",)),
    "inside_center": RunCore("a", "inside_zone", "none", _S, "back", ("lead?",)),
    "zone_slice": RunCore("b", "inside_zone", "none", _S, "back", ("lead?",)),
    "dive": RunCore("a", "inside_zone", "none", _S, "back"),
    "qb_sneak": RunCore("a", "inside_zone", "none", "sneak", "qb"),
    # outside zone
    "outside": RunCore("edge", "outside_zone", "none", _S, "back", ("lead?",)),
    "stretch": RunCore("edge", "outside_zone", "none", _S, "back", ("lead?",)),
    "lead_stretch": RunCore("edge", "outside_zone", "none", _S, "back", ("lead",)),
    # gap : un lineman tire, ou deux linemen doublent sans tirer
    "power": RunCore("c", "gap_power", "backside_guard", _S, "back", ("lead?",)),      # down-blocks, combo au point d'attaque, kick-out et pull : tout est dans la ligne
    "power_1b": RunCore("c", "gap_power", "backside_guard", _S, "back"),
    "buck": RunCore("c", "gap_power", "backside_guard", _S, "back"),
    "pin_pull": RunCore("edge", "gap_power", "backside_guard", _S, "back"),
    "trap": RunCore("b", "gap_power", "backside_guard", _S, "back"),
    "wham": RunCore("b", "gap_power", "none", _S, "back", ("wham",)),
    "duo": RunCore("b", "gap_power", "none", _S, "back"),
    "iso": RunCore("b", "gap_lead", "none", _S, "back", ("lead",)),
    # counter, draw
    "counter": RunCore("b", "counter_pull", "backside_guard", _C, "back", ("helper",)),
    "gt_counter": RunCore("b", "counter_pull", "guard_tackle", _C, "back"),
    "counter_lead": RunCore("b", "counter_pull", "backside_guard", _C, "back", ("lead",)),
    "draw": RunCore("b", "draw", "none", _D, "back"),
    # le ballon au bord
    "toss": RunCore("edge", "outside_zone", "none", "pitch", "back", ("outer",)),
    "crack_toss": RunCore("edge", "outside_zone", "none", "pitch", "back", ("crack",)),
    "jet_sweep": RunCore("edge", "outside_zone", "none", "pitch", "wr"),
    "reverse": RunCore("edge", "outside_zone", "none", "pitch", "wr"),
    # le quarterback porte
    "qb_power": RunCore("c", "gap_power", "backside_guard", _S, "qb"),
    "qb_draw": RunCore("b", "draw", "none", _D, "qb"),
}


def run_base(play_id: str) -> str:
    return play_id.replace("_left", "").replace("_right", "")


def _task(look: Look, task: str, side: str) -> List[Dict[str, str]]:
    """Les façons de donner cette tâche aux joueurs placés de ce côté (liste vide : impossible)."""
    other = "right" if side == "left" else "left"
    sign = 1 if side == "left" else -1
    second = look.leads()
    if task == "lead?":
        return [{lab: "lead" for lab in second}]
    if task == "lead":                                  # le fullback mène : il fait partie du noyau
        return [{lab: "lead" for lab in second}] if second else []
    if task == "wham":                                  # le TE ou le H-back du côté faible, sinon le fullback
        return [{lab: "wham"} for lab in (look.edge(other)[:1] or second)]
    if task == "helper":                                # le bloqueur qui accompagne le guard : H-back / TE du côté opposé, ou le champ arrière
        return [{lab: "lead"} for lab in (second or look.edge(other)[:1])]
    if task == "outer":                                 # toss : le joueur le plus proche de la ligne bloque
        backs = look.runners()
        blockers = [lab for lab, s in look.spots.items() if sign * s.dy >= CF.TACKLE_BOX and lab not in backs]
        return [{min(blockers, key=look.width): "block"}] if blockers else []
    if task == "crack":                                 # le receveur le plus large du côté crack vers l'intérieur
        wide = [lab for lab, s in look.spots.items() if sign * s.dy >= CF.TACKLE_BOX and lab not in look.report.backs]
        return [{max(wide, key=look.width): "crack"}] if wide else []
    raise ValueError(task)


def _run_options(look: Look, base: str) -> Tuple[List[Option], str]:
    """Les montages possibles d'une course : un noyau par côté (porteur, plus ce que ses tâches demandent)."""
    spec = RUN_CORES[base]
    if spec.carrier == "qb" and spec.action != "sneak" and look.snap not in BACKFIELD_QB:
        return [], "the quarterback must be in shotgun or pistol"
    backs = look.runners()
    if spec.carrier == "back" and not backs:
        return [], NO_BACK
    from FootballEngine.playbook import RUN_PLAYS
    out = []
    for side in (("both",) if base == "draw" else SIDES):
        other = "right" if side == "left" else "left"
        carriers = {"back": [{backs[0]: "carry"}] if backs else [], "qb": [{}],
                    "wr": [{lab: "carry"} for lab in look.report.numbers[other] if look.spots[lab].group == "WR"]}[spec.carrier]
        cores = carriers
        for task in spec.tasks:
            cores = [{**c, **more} for c in cores for more in (_task(look, task, side) or ([] if not task.endswith("?") else [{}]))]
        play = f"{base}_{side}" if f"{base}_{side}" in RUN_PLAYS else base
        out += [look.option(side, core, (play,)) for core in cores]
    return out, "" if out else f"{base}: nobody can do the job its blocking asks for"


def _run_family(cid: str) -> Callable[[Look], Tuple[List[Option], str]]:
    """Règle d'une famille de courses : les noyaux de chacune de ses courses, étiquetés par la course."""
    def rule(look: Look) -> Tuple[List[Option], str]:
        from FootballEngine import concepts as C
        out, reasons = [], []
        for base in dict.fromkeys(run_base(p) for p in C.CONCEPTS[cid].plays):
            found, why = _run_options(look, base)
            out += found
            if not found:
                reasons.append(why)
        return out, "" if out else (reasons[0] if reasons else "")
    return rule


def _option(look):
    backs = look.runners()
    if not backs:
        return [], NO_BACK
    if look.snap not in BACKFIELD_QB and len(backs) < 2:          # sous le centre avec un seul back : la read option seulement, il n'y a personne pour le pitch
        return [look.option(side, {backs[0]: "carry"}, (f"read_option_{side}",)) for side in SIDES], ""
    return [look.option(side, {backs[0]: "carry"}) for side in SIDES], ""


# ----------------------------------------------------------------------------- écrans, play action, rollout, trick, passes de base
def _screens(look):
    # écran au back (le back dans le champ arrière), ou bulle / tunnel à un receveur avec un bloqueur devant lui
    out = [look.option("both", {back: "rb_screen"}) for back in look.runners()]
    for side in SIDES:
        n = look.report.numbers[side]
        if len(n) >= 2:
            out.append(look.option(side, {n[1]: "bubble", n[0]: "block"}))
            out.append(look.option(side, {n[0]: "tunnel", n[1]: "block"}))
    return out, "" if out else "needs a back, or two receivers on the same side"


def _play_action(look):
    backs = look.runners()
    if not backs:
        return [], "no running back to fake the handoff to"
    return _per_side(look, lambda side, n: [{backs[0]: "fake", n[0]: "post"}] if n and look.width(n[0]) >= WIDE_SPLIT else [],
                     "needs a receiver split wide for the deep route")


def _rollout(look):
    # le QB sort de la poche : une route haute et une route basse du côté où il court
    return _per_side(look, lambda side, n: [{n[0]: "corner", f: "flat"} for f in (n[1:2] or look.flats(side))] if n else [],
                     "needs two receiving threats to the rollout side")


def _trick_pass(look):
    # flea flicker : remise, pitch retour au QB, bombe
    backs = look.runners()
    if not backs:
        return [], "no running back for the pitch back"
    return _per_side(look, lambda side, n: [{backs[0]: "fake", n[0]: "go"}] if n and look.width(n[0]) >= WIDE_SPLIT else [],
                     "needs a receiver split wide to throw deep to")


def _basic_pass(look):
    return [look.option("both", {})], ""                    # appel générique : le moteur choisit les routes


RULES: Dict[str, Callable[[Look], Tuple[List[Option], str]]] = {
    "mesh": _mesh, "smash": _smash, "stick": _stick, "verticals": _verticals, "slant": _slant, "hitch_curl": _hitch_curl,
    "out_routes": _out_routes, "texas": _texas, "hi_lo": _hi_lo, "option_routes": _option_routes, "rub": _rub, "run_shoot": _run_shoot, "yankee": _yankee,
    "spacing": _spacing, "crossers": _crossers, "dig": _dig, "post": _post, "backs": _backs,
    **{cid: _run_family(cid) for cid in ("inside_zone", "outside_zone", "power", "counter", "draw", "sweep", "qb_run")}, "option": _option,
    "screens": _screens, "play_action": _play_action, "rollout": _rollout, "trick_pass": _trick_pass, "basic_pass": _basic_pass,
}


def eligibility(spots: Sequence[CF.Spot], personnel: str, snap: str) -> Dict[str, Eligibility]:
    """Éligibilité de chaque concept ; une formation illégale n'en permet aucun."""
    report = CF.validate(spots, personnel, snap)
    if not report.legal:
        return {cid: Eligibility(reason="illegal formation: " + "; ".join(report.errors)) for cid in RULES}
    look = Look({s.label: s for s in spots}, report, snap)
    return {cid: Eligibility(*rule(look)) for cid, rule in RULES.items()}
