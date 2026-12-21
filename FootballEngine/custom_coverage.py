"""
Couverture créée par le joueur : combien de défenseurs couvrent, et pour chacun sa mission (zone ou homme) et sa règle. La pression décide qui
rushe ; la couverture décide ce que font les autres. Un joueur envoyé en pression laisse sa mission vide ; un joueur sans mission qui ne rushe
pas se poste en zone courte devant le ballon.

Zones : règle « sit » (il reste dans sa zone) ou « match » (le premier receveur qui y entre est pris en individuelle jusqu'au bout).
Homme : règle « off » (avec coussin) ou « press ». Les receveurs se comptent de la ligne de touche vers l'intérieur, de chaque côté ; s'il n'y a
personne à ce numéro, le défenseur joue la zone courte de ce côté.

Aucun bonus caché (depth_strength à zéro) : la couverture vaut ce que les joueurs font sur le terrain. Elle part à 0 (knowledge.unworked).
"""
import hashlib
import json

from FootballEngine.custom_pressure import positions, slots
from FootballEngine.playbook import CUSTOM_COVERAGE_DEFS, CUSTOM_COVERAGES, Coverage, DEF_PERSONNEL

PREFIX = "custom:"
MAX_COVERAGES = 10
W = 53.3

# mission : (libellé, profondeur après la ligne, position en largeur en fraction du terrain ; côté gauche de l'attaque = grande valeur ; None = devant le ballon)
ZONES = {
    "deep_left_third": ("Deep third, offense left", 15.0, 0.84), "deep_middle": ("Deep middle", 16.0, 0.5), "deep_right_third": ("Deep third, offense right", 15.0, 0.16),
    "deep_half_left": ("Deep half, offense left", 17.0, 0.75), "deep_half_right": ("Deep half, offense right", 17.0, 0.25),
    "quarter_left_out": ("Deep quarter, far left", 15.0, 0.86), "quarter_left_in": ("Deep quarter, inside left", 16.0, 0.62),
    "quarter_right_in": ("Deep quarter, inside right", 16.0, 0.38), "quarter_right_out": ("Deep quarter, far right", 15.0, 0.14),
    "flat_left": ("Flat, offense left", 4.0, 0.88), "flat_right": ("Flat, offense right", 4.0, 0.12),
    "hook_left": ("Short zone, offense left", 8.0, 0.64), "hook_middle": ("Short zone, middle", 8.0, None), "hook_right": ("Short zone, offense right", 8.0, 0.36),
}
MEN = {**{f"man_{side}_{n}": f"Man on #{n}, offense {side}" for side in ("left", "right") for n in (1, 2, 3)}, "man_back": "Man on the running back"}
# règles de lecture du #2 : pour chaque cas, ce que prennent le défenseur extérieur et l'intérieur (« 1 », « 2 » ou « help » : aide profonde sur le #1)
READS = {f"read_{role}_{side}": f"Read #2, offense {side}: {name} defender" for side in ("left", "right") for role, name in (("out", "outside"), ("in", "inside"))}
CASES = {"vertical": "#2 goes vertical", "out": "#2 goes out early", "in": "#2 goes inside or stays"}
# trips : un troisième lecteur sur le #3 (table du côté), et le « poach » : le safety opposé prend le #3 s'il monte vertical
READS.update({f"read_third_{side}": f"Read #3, offense {side}: underneath defender" for side in ("left", "right")})
READS.update({f"poach_{side}": f"Poach: takes the offense {side} #3 if vertical" for side in ("left", "right")})
CASES3 = {"vertical": "#3 goes vertical", "out": "#3 goes out early", "in": "#3 goes inside or stays"}
TAKES3 = {"3": "takes #3", "2": "takes #2", "zone": "stays in the short zone"}
THREE = {"vertical": "3", "out": "3", "in": "zone"}
TAKES = {"1": "takes #1", "2": "takes #2", "help": "helps deep on #1"}
QUARTERS = {"vertical": ["1", "2"], "out": ["1", "help"], "in": ["1", "help"]}
PALMS = {"vertical": ["1", "2"], "out": ["2", "1"], "in": ["1", "help"]}
TRIPS = {**QUARTERS, "three": {"vertical": "zone", "out": "3", "in": "zone"}}        # le vertical du #3 est au poach
JOBS = {**{k: v[0] for k, v in ZONES.items()}, **MEN, **READS}
ZONE_RULES = {"sit": "Stay in the zone", "match": "Match the first receiver in"}
MAN_RULES = {"off": "With a cushion", "press": "Press at the line"}


def rules(job: str) -> dict:
    return MAN_RULES if job in MEN else {"read": "Follows the side's rule"} if job in READS else ZONE_RULES


def _clean_reads(reads, players) -> dict:
    """Règle de chaque côté qui a des lecteurs (Quarters par défaut)."""
    reads = reads if isinstance(reads, dict) else {}
    out = {}
    for side in ("left", "right"):
        jobs = {r["job"] for r in players}
        pair, third = jobs & {f"read_out_{side}", f"read_in_{side}"}, f"read_third_{side}" in jobs
        if not pair and not third:
            continue
        rule = reads.get(side) or QUARTERS
        out[side] = {}
        if third:
            three = {case: str((rule.get("three") or {}).get(case) or THREE[case]) for case in CASES3}
            if any(x not in TAKES3 for x in three.values()):
                raise ValueError(f"Invalid #3 rule: {three}")
            out[side]["three"] = three
        for case in CASES if pair else ():
            takes = [str(x) for x in (rule.get(case) or QUARTERS[case])]
            if len(takes) != 2 or any(x not in TAKES for x in takes):
                raise ValueError(f"Invalid rule for {CASES[case]}: {takes}")
            out[side][case] = takes
    return out


def _preset(personnel: str, deep, under=(), men=()):
    """Modèle : les missions profondes vont aux DB, le reste aux autres."""
    p = DEF_PERSONNEL[personnel]
    cbs, ss, lbs = [f"cb{i + 1}" for i in range(p.cb)], [f"s{i + 1}" for i in range(p.s)], [f"lb{i + 1}" for i in range(p.lb)]
    out = {}
    for job, order in deep:
        for group in order:
            pool = {"cb": cbs, "s": ss, "lb": lbs}[group]
            if pool:
                out[pool.pop(0)] = job
                break
    free = cbs + lbs + ss
    ys = {spot[0]: spot[3] for spot in positions(personnel)}
    for job in list(men) + list(under):                       # le joueur libre le mieux placé en largeur (ordre CB, LB, S à égalité)
        if not free:
            break
        if job in ZONES:
            frac = ZONES[job][2]
            aim = 0.0 if frac is None else W * frac - W / 2
        else:
            aim = 0.0 if job == "man_back" else (1 if "_left_" in job else -1) * (20.0 if job.endswith("_1") else 9.0)
        who = min(free, key=lambda w: abs(ys[w] - aim))
        free.remove(who)
        out[who] = job
    return [{"who": w, "job": j, "rule": next(iter(rules(j)))} for w, j in out.items()]


def side_style(personnel: str, side: str, style: str) -> list:
    """Missions du corner et du safety d'un côté pour un style (man, zone, palms, quarters)."""
    i = 1 if side == "left" else 2
    cb, s = f"cb{i}", f"s{i}"
    if style == "man":
        jobs = ((cb, f"man_{side}_1", "off"), (s, f"man_{side}_2", "off"))
    elif style == "zone":
        jobs = ((cb, f"flat_{side}", "sit"), (s, f"deep_half_{side}", "sit"))
    else:
        jobs = ((cb, f"read_out_{side}", "read"), (s, f"read_in_{side}", "read"))
    have = set(slots(personnel))
    return [{"who": w, "job": j, "rule": r} for w, j, r in jobs if w in have]


def _read_preset(personnel: str, style: str) -> list:
    lbs = [f"lb{i + 1}" for i in range(DEF_PERSONNEL[personnel].lb)]
    ys = {spot[0]: spot[3] for spot in positions(personnel)}
    under = [{"who": w, "job": j, "rule": "sit"} for w, j in zip(sorted(lbs, key=lambda w: -ys[w]), ("hook_left", "hook_middle", "hook_right"))]
    return side_style(personnel, "left", style) + side_style(personnel, "right", style) + under


def _trips_preset(personnel: str) -> list:
    """Contre trips à gauche : lecture Quarters sur #1-#2, un linebacker lit le #3, le safety opposé « poach », homme sur le receveur isolé."""
    lbs = sorted((f"lb{i + 1}" for i in range(DEF_PERSONNEL[personnel].lb)), key=lambda w: -{s[0]: s[3] for s in positions(personnel)}[w])
    out = side_style(personnel, "left", "quarters")
    have = set(slots(personnel))
    wanted = [("cb2", "man_right_1", "off"), ("s2", "poach_left", "read")]
    wanted += [(w, j, r) for w, (j, r) in zip(lbs, (("read_third_left", "read"), ("hook_middle", "sit"), ("hook_right", "sit")))]
    return out + [{"who": w, "job": j, "rule": r} for w, j, r in wanted if w in have]


def presets(personnel: str) -> dict:
    cb, s = ("cb", "s", "lb"), ("s", "cb", "lb")
    under = ("flat_left", "flat_right", "hook_left", "hook_right", "hook_middle")
    man = ("man_left_1", "man_right_1", "man_left_2", "man_right_2", "man_back")
    return {
        "Cover 3": _preset(personnel, (("deep_left_third", cb), ("deep_right_third", cb), ("deep_middle", s)), under[:4]),
        "Cover 2": _preset(personnel, (("deep_half_left", s), ("deep_half_right", s)), under),
        "Quarters": _read_preset(personnel, "quarters"),
        "Palms": _read_preset(personnel, "palms"),
        "Trips": _trips_preset(personnel),
        "Man, one deep": _preset(personnel, (("deep_middle", s),), ("hook_middle",), man),
    }


def clean(d: dict) -> dict:
    if not isinstance(d, dict):
        raise ValueError("Invalid coverage.")
    name = str(d.get("name") or "").strip()[:30]
    if not name or ":" in name:
        raise ValueError("Give your coverage a name (without ':').")
    personnel = str(d.get("personnel"))
    if personnel not in DEF_PERSONNEL:
        raise ValueError(f"Unknown personnel: {personnel}")
    order = slots(personnel)
    players = []
    for r in d.get("players") or []:
        who, job = str(r.get("who")), str(r.get("job"))
        if who not in order or job not in JOBS:
            raise ValueError(f"Invalid assignment: {who} {job}")
        rule = str(r.get("rule") or "")
        players.append({"who": who, "job": job, "rule": rule if rule in rules(job) else next(iter(rules(job)))})
    if len({r["who"] for r in players}) != len(players):
        raise ValueError("A player can only have one assignment.")
    out = {"name": name, "personnel": personnel, "players": sorted(players, key=lambda r: order.index(r["who"]))}
    reads = _clean_reads(d.get("reads"), players)
    if reads:
        out["reads"] = reads
    return out


def mirror(d: dict) -> dict:
    """La même couverture en miroir (gauche <-> droite)."""
    swap = lambda s: s.replace("left", "\0").replace("right", "left").replace("\0", "right")  # noqa: E731
    who = {"cb1": "cb2", "cb2": "cb1", "s1": "s2", "s2": "s1"}
    out = {**d, "players": [{**r, "who": who.get(r["who"], r["who"]), "job": swap(r["job"])} for r in d["players"]]}
    if d.get("reads"):
        out["reads"] = {swap(side): rule for side, rule in d["reads"].items()}
    return clean(out)


def family(d: dict) -> str:
    men = sum(1 for r in d["players"] if r["job"] in MEN)
    return "man" if men and men * 2 >= len(d["players"]) else "zone"


def coverage_id(d: dict) -> str:
    """Identifiant joué en match (clé « cov:<id> ») ; modifier la couverture en fait une neuve à apprendre."""
    body = {k: v for k, v in d.items() if k != "name"}
    key = f"{PREFIX}{d['name']}:{hashlib.sha1(json.dumps(body, sort_keys=True).encode()).hexdigest()[:8]}"
    CUSTOM_COVERAGES[key] = Coverage(key, d["name"], family(d), {"short": 0, "intermediate": 0, "deep": 0}, 0.8)
    CUSTOM_COVERAGE_DEFS[key] = d
    return key
