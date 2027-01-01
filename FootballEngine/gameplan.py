"""
Plan de match de la semaine : quelques « focus » stratégiques travaillés par le staff. Un focus est un pari sur ce qui va se passer : il rapporte quand
cela arrive, il coûte quand cela n'arrive pas, et il vaut zéro contre une équipe moyenne (voir `bet`). L'efficacité dépend de la qualité du coordinateur concerné (play_calling / gameplanning).
"""
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

MAX_FOCUS = 2                 # par côté du ballon

OFFENSE_FOCUS: Dict[str, str] = {
    "run_inside": "Inside runs", "run_outside": "Outside runs", "pass_short": "Short passes", "pass_intermediate": "Intermediate passes",
    "pass_deep": "Deep passes", "beat_man": "Beat the man", "beat_zone": "Beat the zone", "protection": "QB Protection",
}
DEFENSE_FOCUS: Dict[str, str] = {
    "stop_inside": "Stop inside runs", "stop_outside": "Stop outside runs", "cover_short": "Cover short",
    "cover_intermediate": "Cover the intermediate", "cover_deep": "Cover deep", "pass_rush": "Pressure the QB",
    "press_man": "Man coverage", "zone_discipline": "Zone discipline",
}

# ce que chaque focus parie, montré au joueur : (il paie quand, il coûte quand)
FOCUS_HELP: Dict[str, Tuple[str, str]] = {
    "run_inside": ("your inside runs are crisper", "everything else gets fewer reps"), "run_outside": ("your outside runs are crisper", "everything else gets fewer reps"),
    "pass_short": ("your short passes are crisper", "everything else gets fewer reps"), "pass_intermediate": ("your intermediate passes are crisper", "everything else gets fewer reps"),
    "pass_deep": ("your deep shots are crisper", "everything else gets fewer reps"),
    "beat_man": ("they play man: your receivers shake their man", "they sit in zone: your routes run into it"),
    "beat_zone": ("they play zone: your receivers find the windows", "they play man: nobody separates"),
    "protection": ("they blitz: your line and your backs are ready", "they do not: blockers stay home for nothing"),
    "stop_inside": ("they run inside: your linebackers shoot the gap", "they do anything else: play action and outside runs fool them"),
    "stop_outside": ("they run outside: your edge is set early", "they do anything else: your defenders are stretched"),
    "cover_short": ("they throw short: your corners jump the route", "they do anything else, most of all deep: beaten over the top"),
    "cover_intermediate": ("they throw intermediate: the window closes early", "they do anything else: you are out of position"),
    "cover_deep": ("they throw deep: your safeties are already there", "they do anything else: the underneath is open"),
    "pass_rush": ("they pass: your rush gets home", "they run: your front runs itself out of the play"),
    "press_man": ("you call man: tighter coverage", "you call zone: it was not rehearsed"),
    "zone_discipline": ("you call zone: tighter coverage", "you call man: it was not rehearsed"),
}


@dataclass(frozen=True)
class Plan:
    offense: Tuple[str, ...] = ()
    defense: Tuple[str, ...] = ()
    quality_off: float = 1.0
    quality_def: float = 1.0
    weights: Dict[str, float] = field(default_factory=dict)      # poids de chaque focus (entraînements accumulés) ; absent = 1,0
    double_rushers: Tuple[str, ...] = ()                         # attaque : rushers adverses (id) que l'on aide à bloquer (double team), MAX_DOUBLE au plus
    double_receivers: Tuple[str, ...] = ()                       # défense : receveurs adverses (id) que l'on double (bracket), MAX_DOUBLE au plus
    auto: bool = False                                           # plan choisi par le staff IA : il peut le revoir à la mi-temps
    matchups: Tuple[Tuple[str, str], ...] = ()                   # défense en man : (corner, receveur adverse) ; ce corner le suit où qu'il se place, MAX_MATCHUPS au plus
    perks: Tuple[str, ...] = ()                                  # arbres de stratégie du head coach (Game/strategy_perks.py) : off_mind, off_good, off_safe, off_master, et def_*

    def to_dict(self):
        return {"offense": list(self.offense), "defense": list(self.defense), "weights": dict(self.weights),
                "double_rushers": list(self.double_rushers), "double_receivers": list(self.double_receivers), "matchups": [list(m) for m in self.matchups]}

    def w(self, focus: str) -> float:
        return self.weights.get(focus, 1.0)


def quality(coach_value: float) -> float:
    """0,6 (coordinateur faible) à 1,0 (excellent) selon la note du coordinateur."""
    return max(0.6, min(1.0, 0.6 + 0.4 * (coach_value - 40.0) / 60.0))


def validate(offense, defense):
    off, dfn = tuple(offense or ()), tuple(defense or ())
    if len(off) > MAX_FOCUS or len(dfn) > MAX_FOCUS:
        raise ValueError(f"At most {MAX_FOCUS} focus by side of ball.")
    if len(set(off)) != len(off) or len(set(dfn)) != len(dfn):
        raise ValueError("Focus on double.")
    for f in off:
        if f not in OFFENSE_FOCUS:
            raise ValueError(f"Unknown offensive focus : {f}")
    for f in dfn:
        if f not in DEFENSE_FOCUS:
            raise ValueError(f"Unknown defensive focus : {f}")
    return off, dfn


MAX_MATCHUPS = 3              # corners dont le joueur désigne le receveur en man to man
MAX_DOUBLE = 2                # joueurs adverses que l'on peut désigner par côté (double team contre un rusher, bracket sur un receveur)


def make_plan(offense, defense, oc_quality: float, dc_quality: float, weights: Optional[Dict[str, float]] = None,
              double_rushers=(), double_receivers=()) -> Plan:
    """`weights` (focus -> poids) vient de la semaine d'entraînement : il autorise plus de 2 focus par côté (voir week_focus)."""
    off, dfn = (tuple(offense or ()), tuple(defense or ())) if weights else validate(offense, defense)
    if weights:
        validate(off[:MAX_FOCUS], dfn[:MAX_FOCUS])
        for f in off + dfn:
            if f not in OFFENSE_FOCUS and f not in DEFENSE_FOCUS:
                raise ValueError(f"Unknown focus : {f}")
    dr, dv = tuple(str(x) for x in (double_rushers or ())), tuple(str(x) for x in (double_receivers or ()))
    if len(dr) > MAX_DOUBLE or len(dv) > MAX_DOUBLE:
        raise ValueError(f"At most {MAX_DOUBLE} players to double team by side of ball.")
    return Plan(off, dfn, quality(oc_quality), quality(dc_quality), dict(weights or {}), dr, dv)


# --- Semaine d'entraînement : le focus stratégique du lundi + un focus par jour (mercredi, jeudi, vendredi) et par côté s'accumulent
BASE_WEIGHT = 1.0             # un focus choisi (au meeting ou à l'entraînement) vaut un focus plein : multiplicateur x1,0
DAY_WEIGHT = 0.35             # chaque jour d'entraînement sur ce focus ajoute +0,35 au multiplicateur (1 jour : x1,35)
MAX_WEIGHT = 1.6
FILM_WEIGHT = 0.05            # chaque séance de vidéo sur l'adversaire (créneau du soir) ajoute +0,05 à tous les focus choisis : une séance vaut un septième de jour d'entraînement
FILM_MAX_SESSIONS = 3         # au-delà de 3 séances par semaine, la vidéo n'ajoute plus rien (+0,15 au plus, moins d'une demi-journée d'entraînement)
TRAINING_DAYS = ("wed", "thu", "fri")


def week_focus(monday_off, monday_def, training: List[Dict], film_sessions: int = 0) -> Tuple[Tuple[str, ...], Tuple[str, ...], Dict[str, float]]:
    """
    Combine le plan du lundi et les entraînements [{offense: focus|None, defense: focus|None}, ...] :
    renvoie (focus offensifs, focus défensifs, poids de chaque focus). Les jours répétés sur le même focus s'accumulent (plafonné).
    `film_sessions` : séances de vidéo sur l'adversaire de la semaine ; petit bonus à chaque focus choisi.
    """
    weights: Dict[str, float] = {f: BASE_WEIGHT for f in list(monday_off or ()) + list(monday_def or ())}
    off, dfn = list(monday_off or ()), list(monday_def or ())
    for day in training or ():
        for side, table, bucket in (("offense", OFFENSE_FOCUS, off), ("defense", DEFENSE_FOCUS, dfn)):
            f = day.get(side)
            if not f:
                continue
            if f not in table:
                raise ValueError(f"Unknown focus : {f}")
            weights[f] = weights.get(f, BASE_WEIGHT) + DAY_WEIGHT          # le premier jour donne x1,35 (base 1,0 + 0,35)
            if f not in bucket:
                bucket.append(f)
    bonus = FILM_WEIGHT * max(0, min(int(film_sessions or 0), FILM_MAX_SESSIONS))
    return tuple(off), tuple(dfn), {k: round(min(MAX_WEIGHT, v + bonus), 2) for k, v in weights.items()}


def play_in_focus(focus: str, play_id: str) -> bool:
    """Le jeu relève-t-il de ce focus offensif ? (le plan de match oriente les appels du coordinateur, pas seulement l'exécution)"""
    from FootballEngine.playbook import PASS_CONCEPTS, RUN_PLAYS
    run, concept = RUN_PLAYS.get(play_id), PASS_CONCEPTS.get(play_id)
    if focus in ("run_inside", "run_outside"):
        return bool(run) and run.gap == focus[4:]
    if concept is None:
        return False
    if focus.startswith("pass_"):
        return concept.depth == focus[5:]
    if focus == "beat_man":
        return concept.fit.get("man", 0.0) >= 3.0
    if focus == "beat_zone":
        return (concept.fit.get("cover_2", 0.0) + concept.fit.get("cover_3", 0.0) + concept.fit.get("cover_4", 0.0)) / 3.0 >= 2.5
    if focus == "protection":
        return concept.play_action or concept.fit_blitz >= 3.0
    return False


# --- Le plan est un pari sur ce que l'adversaire va faire -------------------------------------------------------------------------------------------------
# Un focus gagne B × (1 − part) quand ce qu'il prépare arrive, et perd B × part quand il n'arrive pas ; `part` est la moyenne de la ligue. Il vaut donc zéro contre une
# équipe moyenne, et ce que la salle vidéo (Game/film_room.py) montre de l'adversaire contre les autres. Rien ne dépend de notes cachées.
#   ce que la défense LIT (stop_*, cover_*)   : les défenseurs reconnaissent le jeu ou mordent (les `known` / `baited` des deux moteurs : ils partent tôt, ou du mauvais côté)
#   ce que l'attaque prépare contre la défense (beat_*, protection) et la pression (pass_rush)          : points d'exécution
#   ce qu'on TRAVAILLE soi-même (run_*, pass_*, press_man, zone_discipline)   : ces jeux mieux exécutés, les autres un peu moins
SHARE = {"run_inside": .32, "run_outside": .09, "pass_short": .35, "pass_intermediate": .17, "pass_deep": .07,            # part de chaque famille dans les jeux d'une attaque
         "stop_inside": .32, "stop_outside": .09, "cover_short": .35, "cover_intermediate": .17, "cover_deep": .07, "pass_rush": .59,
         "beat_man": .40, "beat_zone": .60, "protection": .33, "press_man": .40, "zone_discipline": .60}                   # part des passes : individuelle, zone, blitz
SPREAD = {"stop_inside": .079, "stop_outside": .077, "cover_short": .055, "cover_intermediate": .043, "cover_deep": .042, "pass_rush": .085,
          "beat_man": .30, "beat_zone": .30, "protection": .19}                                                            # écart-type entre équipes : ce qui est vraiment inhabituel
READ_BET = {"stop_inside": .75, "stop_outside": .75, "cover_short": 1.0, "cover_intermediate": 1.0, "cover_deep": 1.0}       # chance de reconnaître (ou de mordre) en jeu, staff et semaine moyens
POINT_BET = {"beat_man": 10.0, "beat_zone": 10.0, "protection": 10.0, "pass_rush": 9.0, "stop_inside": 11.0, "stop_outside": 11.0, "cover_short": 12.0, "cover_intermediate": 12.0, "cover_deep": 12.0,
             "run_inside": 4.0, "run_outside": 4.0, "pass_short": 4.0, "pass_intermediate": 4.0, "pass_deep": 4.0, "press_man": 4.0, "zone_discipline": 4.0}
READ_TOP = 0.85
# Mordre coûte plus de terrain que reconnaître n'en rapporte (mesuré dans les deux moteurs : 0,38 yard contre 0,26 en 2D, 0,66 contre 0,53 dans le rapide), et une ligne lancée sur le
# quarterback perd plus sur une course qu'elle ne gagne sur une passe : sans ces facteurs un focus défensif perdrait contre une équipe moyenne.
BITE, RUSH_ON_RUN = 0.65, 0.55

MIND_GAIN, GOOD_READ, SAFE_READ, MASTER_READ = 1.15, 1.30, 0.50, 1.25      # arbres de stratégie : plan 15 % plus puissant ; une bonne lecture vaut 30 % de plus ; une mauvaise coûte moitié moins ; le sommet : bonne lecture encore 25 % de plus


def mind(plan: Optional["Plan"], side: str) -> float:
    """Puissance du plan d'un côté (« off » ou « def ») avec l'arbre de stratégie du head coach."""
    return MIND_GAIN if plan is not None and f"{side}_mind" in plan.perks else 1.0


def bet(plan: Optional["Plan"], side: str, focus: str, happened: bool, size: float) -> float:
    """Ce que rapporte (> 0) ou coûte (< 0) un focus sur une action : 0 s'il n'est pas dans le plan."""
    if plan is None or focus not in (plan.offense if side == "off" else plan.defense):
        return 0.0
    v = size * (plan.quality_off if side == "off" else plan.quality_def) * mind(plan, side) * plan.w(focus)
    if happened:
        return v * (1.0 - SHARE[focus]) * (GOOD_READ if f"{side}_good" in plan.perks else 1.0) * (MASTER_READ if f"{side}_master" in plan.perks else 1.0)
    return -v * SHARE[focus] * (SAFE_READ if f"{side}_safe" in plan.perks else 1.0)


def defense_read(dfn: Optional["Plan"], family: str) -> float:
    """
    Ce que la semaine de la défense change sur ce jeu (`family` : inside, outside, short, intermediate, deep) : > 0, elle l'attendait et le reconnaît ; < 0, elle en attendait
    un autre et mord. À passer à `with_read`.
    """
    v = [bet(dfn, "def", f, f in (f"stop_{family}", f"cover_{family}"), READ_BET[f]) for f in READ_BET]
    return sum(x if x > 0.0 else BITE * x for x in v)


def defense_exec(dfn: Optional["Plan"], family: str) -> float:
    """Points d'exécution de la défense sur ce jeu : elle joue mieux ce qu'elle a répété, moins bien ce qu'elle n'attendait pas."""
    return sum(bet(dfn, "def", f, f in (f"stop_{family}", f"cover_{family}"), POINT_BET[f]) for f in READ_BET)


def with_read(known: float, baited: float, read: float) -> Tuple[float, float]:
    """(reconnu, trompé) une fois la semaine de préparation comptée : elle s'ajoute à ce que la défense sait déjà, ou s'en retire, et au-delà elle la trompe."""
    if read >= 0.0:
        return max(known, min(READ_TOP, 1.0 - (1.0 - known) * (1.0 - min(1.0, read)))), baited
    left = known + read
    return max(0.0, left), max(baited, min(READ_TOP, 1.0 - (1.0 - baited) * (1.0 + left))) if left < 0.0 else baited


def run_points(off: Optional[Plan], dfn: Optional[Plan], gap: str) -> Tuple[float, float]:
    """(points pour l'attaque, points pour la défense) sur une course inside / outside. La lecture de la défense est à part (defense_read)."""
    a = sum(bet(off, "off", f, f == f"run_{gap}", POINT_BET[f]) for f in ("run_inside", "run_outside", "pass_short", "pass_intermediate", "pass_deep"))
    return a, defense_exec(dfn, gap) + RUSH_ON_RUN * bet(dfn, "def", "pass_rush", False, POINT_BET["pass_rush"])           # une ligne lancée sur le quarterback laisse des trous


def pass_points(off: Optional[Plan], dfn: Optional[Plan], depth: str, family: str, blitz: bool = False) -> Tuple[float, float, float]:
    """(points attaque, points défense, points de pression) sur une passe de cette profondeur contre cette famille de couverture (man / zone), avec ou sans blitz."""
    a = sum(bet(off, "off", f, f == f"pass_{depth}", POINT_BET[f]) for f in ("run_inside", "run_outside", "pass_short", "pass_intermediate", "pass_deep"))
    a += bet(off, "off", "beat_man", family == "man", POINT_BET["beat_man"]) + bet(off, "off", "beat_zone", family == "zone", POINT_BET["beat_zone"])
    guard = bet(off, "off", "protection", blitz, POINT_BET["protection"])
    p = -max(0.0, guard) + bet(dfn, "def", "pass_rush", True, POINT_BET["pass_rush"])
    a += min(0.0, guard)                                                             # pas de blitz : des bloqueurs gardés pour rien, moins de receveurs
    d = bet(dfn, "def", "press_man", family == "man", POINT_BET["press_man"]) + bet(dfn, "def", "zone_discipline", family == "zone", POINT_BET["zone_discipline"])
    d += defense_exec(dfn, depth)
    return a, d, p


# --- Mentalité de 3e essai : sur 3e / 4e essai avec au moins THIRD_FROM yards à faire, la défense joue la passe et la ligne du 1er essai
# (comme un focus de plan de match qui ne s'applique qu'à ces actions). Elle gagne des points sur les passes et en perd un peu sur les courses.
THIRD_FROM = 3
THIRD_PASS_POINTS = {"short": 10.0, "intermediate": 6.0, "deep": 3.0}     # par profondeur de la passe : la défense se place à hauteur de la ligne du 1er essai
THIRD_RUN_COST = 1.5
SHORT_RUN_POINTS, SHORT_PASS_COST = 3.0, 1.5       # 3e / 4e et court (moins de THIRD_FROM yards) : la défense se resserre contre la course


def third_down_points(dc_quality: float, down: int, distance: int, kind: str, depth: str = "short") -> float:
    """Points pour la défense (négatifs quand elle a joué l'autre option) selon la mentalité de 3e essai ; l'exécution dépend du coordinateur défensif."""
    if down < 3:
        return 0.0
    q = quality(dc_quality)
    if distance < THIRD_FROM:
        return q * SHORT_RUN_POINTS if kind == "run" else -q * SHORT_PASS_COST
    return q * THIRD_PASS_POINTS.get(depth, 0.0) if kind == "pass" else -q * THIRD_RUN_COST


# --- Plan de l'IA : philosophie du staff + forces et faiblesses de l'équipe + adversaire ; la qualité de lecture dépend des coachs
LEAGUE_MEAN, LEAGUE_SPREAD = 70.0, 12.0


def _z(players, attrs, n: int) -> float:
    """Écart (en écarts-types de ligue) de la note moyenne des n premiers joueurs sur ces attributs ; None si le poste est vide (profil neutre)."""
    vals = [p.a[a] for p in players[:n] for a in attrs if a in p.a]
    return (sum(vals) / len(vals) - LEAGUE_MEAN) / LEAGUE_SPREAD if vals else None


# moyenne et dispersion (entre équipes) de chaque unité dans la ligue : une unité est « forte » ou « faible » par rapport aux autres équipes
UNIT_LEAGUE = {"run_block": (1.17, 0.25), "pass_block": (1.12, 0.27), "rb": (1.78, 0.35), "qb": (1.41, 0.43), "qb_arm": (1.38, 0.65), "qb_acc": (1.42, 0.63),
               "route": (1.15, 0.46), "speed": (1.53, 0.36), "te": (0.75, 0.55), "dl_run": (1.36, 0.26), "rush": (1.0, 0.47), "lb": (1.23, 0.31),
               "man_cov": (1.35, 0.29), "zone_cov": (1.08, 0.26), "deep_cov": (1.56, 0.25)}


def unit_profile(team) -> Dict[str, float]:
    """Forces (> 0) et faiblesses (< 0) d'une équipe par unité, en écarts-types par rapport aux autres équipes de la ligue (bornés à ±2,5)."""
    raw = _raw_profile(team)
    return {k: (0.0 if v is None else max(-2.5, min(2.5, (v - UNIT_LEAGUE[k][0]) / UNIT_LEAGUE[k][1]))) for k, v in raw.items()}


def _raw_profile(team) -> Dict[str, float]:
    g = lambda pos: team.players.get(pos, [])
    ol, dl, lb, cb, s_, wr = g("OL"), g("DL"), g("LB"), g("CB"), g("S"), g("WR")
    return {
        "run_block": _z(ol, ("run_block_strength", "run_block_footwork"), 5), "pass_block": _z(ol, ("pass_block_strenght", "pass_block_footwork"), 5),
        "rb": _z(g("RB"), ("carrying", "vision", "speed"), 1), "qb": _z(g("QB"), ("accuracy", "arm_talent", "awareness"), 1),
        "qb_arm": _z(g("QB"), ("arm_talent",), 1), "qb_acc": _z(g("QB"), ("accuracy", "awareness"), 1),
        "route": _z(wr, ("route running", "catching"), 3), "speed": _z(wr, ("speed",), 3), "te": _z(g("TE"), ("catching", "route running", "run_block_strength"), 1),
        "dl_run": _z(dl, ("block_shedding", "strength", "tackle"), 4), "rush": _z(dl, ("pass_rush_strength", "pass_rush_technique"), 4),
        "lb": _z(lb, ("tackle", "block_shedding", "zone_coverage"), 3), "man_cov": _z(cb + s_, ("man_coverage", "speed"), 4), "zone_cov": _z(cb + s_, ("zone_coverage", "awareness"), 5),
        "deep_cov": _z(cb + s_, ("speed", "zone_coverage"), 4),
    }


def decision_quality(team, side: str) -> float:
    """0 à 1 : à quel point le staff lit bien l'adversaire et sa propre équipe (gameplanning, play-calling du coordinateur, gameplanning du head coach)."""
    c = team.oc if side == "offense" else team.dc
    hc = getattr(team, "hc", None)
    base = (0.45 * c.gameplanning + (0.30 * c.play_calling if side == "offense" else 0.30 * c.gameplanning) + 0.25 * (hc.gameplanning if hc else c.gameplanning))
    return max(0.0, min(1.0, (base - 40.0) / 50.0))


def _shares(pass_pct: float, outside_share: float, depth: Dict[str, float]) -> Dict[str, float]:
    """Part de chaque famille (inside, outside, short, intermediate, deep) dans tous les jeux d'une attaque, en % : ce que la salle vidéo compte."""
    n = sum(depth.get(k, 0) for k in ("short", "intermediate", "deep")) or 1
    run = 100.0 - pass_pct
    return {"inside": run * (1.0 - outside_share / 100.0), "outside": run * outside_share / 100.0, **{k: pass_pct * depth.get(k, 0) / n for k in ("short", "intermediate", "deep")}}


def philosophy_tendencies(opponent) -> Dict[str, float]:
    """Avant d'avoir du film : ce que la philosophie connue des coordinateurs laisse attendre."""
    oc, dc = opponent.oc, opponent.dc
    pp = max(40.0, min(75.0, 59.0 + 0.25 * (oc.run_pass - 50.0)))
    deep = max(4.0, 12.0 + 0.15 * (oc.pass_depth - 50.0))
    return {"pass_pct": pp, **_shares(pp, 22.0, {"deep": deep, "intermediate": 29.0, "short": 71.0 - deep}), "man_pct": max(0.0, min(100.0, 40.0 + 1.0 * (dc.man_zone - 50.0))),
            "blitz_pct": max(0.0, min(100.0, 33.0 + 0.6 * (dc.blitz - 50.0)))}


def tendencies_from_history(h: Optional[dict]) -> Dict[str, float]:
    """Habitudes d'une équipe d'après les compteurs de la saison (FootballEngine.season_tendencies) : le scouting dont dispose un staff IA en ligue."""
    out: Dict[str, float] = {}
    if not h:
        return out
    off, cov, blitz, misc = h.get("off") or {}, h.get("cov") or {}, h.get("blitz") or {}, h.get("misc") or {}
    n_pass = sum(v for k, v in off.items() if k.endswith("|pass"))
    n_run = sum(v for k, v in off.items() if k.endswith("|run"))
    if n_pass + n_run >= 60:
        out["pass_pct"] = 100.0 * n_pass / (n_pass + n_run)
        depth = h.get("depth") or {}
        if sum(depth.values()) >= 30:
            out["deep_share"] = 100.0 * depth.get("deep", 0) / sum(depth.values())
        gap = h.get("gap") or {}
        if sum(gap.values()) >= 30:
            out["outside_share"] = 100.0 * gap.get("outside", 0) / sum(gap.values())
        if n_pass:
            out["sack_pct"] = 100.0 * misc.get("sacks", 0) / n_pass
        if sum(gap.values()) >= 30 and sum(depth.values()) >= 30:
            out.update(_shares(out["pass_pct"], out["outside_share"], depth))
        if misc.get("runs", 0) >= 30:
            out["off_ypc"] = misc.get("run_yds", 0) / misc["runs"]
    n_man, n_zone = cov.get("man", 0), cov.get("zone", 0)
    if n_man + n_zone >= 60:
        out["man_pct"] = 100.0 * n_man / (n_man + n_zone)
        n_b = sum(v for k, v in blitz.items() if k.endswith("|1"))
        n_all = sum(blitz.values())
        out["blitz_pct"] = 100.0 * n_b / n_all if n_all else 25.0
        if misc.get("runs_ag", 0) >= 30:
            out["ypc_allowed"] = misc.get("run_yds_ag", 0) / misc["runs_ag"]
    return out


def tendencies_from_events(events, opp: str, min_plays: int = 20) -> Dict[str, float]:
    """Ce que l'adversaire `opp` a fait dans le match en cours (PlayEvent) : mêmes clés que `_opp_tendencies`, pour la révision de la mi-temps."""
    from FootballEngine.playbook import PASS_CONCEPTS, RUN_PLAYS
    snaps = [e for e in events if e.type in ("run", "pass", "sack")]
    off = [e for e in snaps if e.situation.offense == opp]
    dfn = [e for e in snaps if e.situation.defense == opp and e.defense_call.get("coverage")]
    out: Dict[str, float] = {}
    if len(off) >= min_plays:
        passes = [e for e in off if e.type in ("pass", "sack")]
        out["pass_pct"] = 100.0 * len(passes) / len(off)
        depths = [PASS_CONCEPTS[e.offense_call.get("play")].depth for e in off if e.type == "pass" and e.offense_call.get("play") in PASS_CONCEPTS]
        if len(depths) >= 8:
            out["deep_share"] = 100.0 * sum(1 for d in depths if d == "deep") / len(depths)
        runs = [e for e in off if e.type == "run" and e.offense_call.get("play") in RUN_PLAYS]
        if len(runs) >= 6:
            out["outside_share"] = 100.0 * sum(1 for e in runs if RUN_PLAYS[e.offense_call["play"]].gap == "outside") / len(runs)
            out["off_ypc"] = sum(e.yards for e in runs) / len(runs)
        if len(depths) >= 8 and len(runs) >= 6:
            out.update(_shares(out["pass_pct"], out["outside_share"], {k: depths.count(k) for k in ("short", "intermediate", "deep")}))
        if passes:
            out["sack_pct"] = 100.0 * sum(1 for e in passes if e.type == "sack") / len(passes)
    if len(dfn) >= min_plays:
        from FootballEngine.playbook import COVERAGES
        out["man_pct"] = 100.0 * sum(1 for e in dfn if COVERAGES[e.defense_call["coverage"]].family == "man") / len(dfn)
        out["blitz_pct"] = 100.0 * sum(1 for e in dfn if e.defense_call.get("blitz", "none") != "none") / len(dfn)
        druns = [e for e in dfn if e.type == "run"]
        if len(druns) >= 6:
            out["ypc_allowed"] = sum(e.yards for e in druns) / len(druns)
    return out


def _opp_tendencies(report: Optional[dict]) -> Dict[str, float]:
    """Habitudes de l'adversaire d'après le scouting (vide si moins de 3 matchs observés ou rapport partiel)."""
    out: Dict[str, float] = {}
    if not report or (report.get("games") or 0) < 2:
        return out
    off, dfn = report.get("offense") or {}, report.get("defense") or {}
    if off.get("plays", 0) >= 60:
        out["pass_pct"] = off["pass_pct"]
        depth = {d["name"] if "name" in d else d.get("label"): d.get("share", d.get("pct", 0)) for d in off.get("pass_depth") or [] if isinstance(d, dict)}
        out["deep_share"] = depth.get("deep", depth.get("profonde", 0.0))
        gaps = {d.get("name") or d.get("label"): d.get("share", d.get("pct", 0)) for d in off.get("run_gaps") or [] if isinstance(d, dict)}
        out["outside_share"] = gaps.get("outside", gaps.get("outside", 0.0))
        if sum(depth.get(k, 0) or 0 for k in ("short", "intermediate", "deep")):
            out.update(_shares(out["pass_pct"], out["outside_share"], depth))
        out["sack_pct"] = off.get("sack_pct", 0.0)
        out["off_ypc"] = off.get("ypc", 4.2)
    if dfn:
        out["man_pct"], out["blitz_pct"] = dfn.get("man_pct", 0.0), dfn.get("blitz_pct", 0.0)
        out["ypc_allowed"], out["press_pct"] = dfn.get("ypc_allowed", 4.2), dfn.get("pressure_pct", 0.0)
    return out


FILM_KEY = {"stop_inside": "inside", "stop_outside": "outside", "cover_short": "short", "cover_intermediate": "intermediate", "cover_deep": "deep", "pass_rush": "pass_pct",
            "beat_man": "man_pct", "beat_zone": "man_pct", "protection": "blitz_pct"}


def unusual(t: Dict[str, float], focus: str) -> float:
    """Ce que le film montre d'inhabituel pour ce focus, en écarts-types de la ligue (0 : équipe moyenne, ou rien de vu)."""
    seen = t.get(FILM_KEY[focus])
    if seen is None:
        return 0.0
    share = (100.0 - seen if focus == "beat_zone" else seen) / 100.0
    return max(-2.5, min(2.5, (share - SHARE[focus]) / SPREAD[focus]))


def _offense_scores(team, opp_prof: Optional[Dict[str, float]], t: Dict[str, float], wopp: float) -> Dict[str, float]:
    oc, me = team.oc, unit_profile(team)
    pp = (oc.run_pass - 50.0) / 50.0                  # + : philosophie passe
    depth = (oc.pass_depth - 50.0) / 50.0              # + : jeu en profondeur
    mz = (oc.man_zone - 50.0) / 50.0
    o = opp_prof or {}
    rd = lambda k: o.get(k, 0.0)
    sc = {
        "run_inside": -1.3 * pp + 0.7 * me["run_block"] + 0.35 * me["rb"] + wopp * (-0.9 * rd("dl_run") - 0.5 * rd("lb")),
        "run_outside": -1.0 * pp - 0.3 * depth + 0.25 * me["run_block"] + 0.6 * me["rb"] + 0.25 * me["speed"] + wopp * (-0.6 * rd("lb") - 0.4 * rd("dl_run") - 0.3 * rd("deep_cov")),
        "pass_short": 0.6 * pp - 1.0 * depth + 0.55 * me["qb_acc"] + 0.5 * me["route"] + wopp * (0.8 * rd("rush") - 0.5 * rd("zone_cov") - 0.5 * rd("lb")),
        "pass_intermediate": 0.5 * pp - 0.1 * abs(depth) + 0.35 * me["qb"] + 0.35 * me["route"] + 0.2 * me["te"] + wopp * (-0.6 * rd("zone_cov") - 0.3 * rd("lb")),
        "pass_deep": 0.4 * pp + 1.0 * depth + 0.6 * me["qb_arm"] + 0.55 * me["speed"] + 0.3 * me["pass_block"] + wopp * (-0.8 * rd("deep_cov") - 0.5 * rd("rush")),
        "beat_man": 0.25 * me["route"] + 0.2 * me["speed"] + wopp * unusual(t, "beat_man"),                       # ce que l'adversaire fait vraiment : sa part de couverture individuelle
        "beat_zone": 0.2 * me["qb"] + 0.15 * me["te"] + wopp * unusual(t, "beat_zone"),
        "protection": 0.3 * pp - 0.9 * me["pass_block"] + wopp * (unusual(t, "protection") + 0.3 * rd("rush")),      # et de blitz
    }
    if t:
        sc["run_inside"] += wopp * 0.25 * (t.get("ypc_allowed", 4.2) - 4.2)
        sc["pass_deep"] -= wopp * 0.015 * (t.get("press_pct", 25.0) - 25.0)
    return sc


def _defense_scores(team, opp_prof: Optional[Dict[str, float]], t: Dict[str, float], wopp: float) -> Dict[str, float]:
    dc, me = team.dc, unit_profile(team)
    bl = (dc.blitz - 50.0) / 50.0
    mz = (dc.man_zone - 50.0) / 50.0
    o = opp_prof or {}
    rd = lambda k: o.get(k, 0.0)
    sc = {
        "stop_inside": 0.3 * me["dl_run"] + 0.15 * me["lb"] - 0.1 * bl + wopp * unusual(t, "stop_inside"),            # une lecture ne vaut que par ce que l'adversaire appelle
        "stop_outside": 0.2 * me["lb"] + 0.15 * me["deep_cov"] + wopp * unusual(t, "stop_outside"),
        "cover_short": 0.15 * me["lb"] + 0.15 * me["zone_cov"] + wopp * unusual(t, "cover_short"),
        "cover_intermediate": 0.15 * me["zone_cov"] + 0.1 * me["lb"] + wopp * unusual(t, "cover_intermediate"),
        "cover_deep": 0.3 * me["deep_cov"] + wopp * unusual(t, "cover_deep"),
        "pass_rush": 0.7 * me["rush"] + 1.0 * bl + wopp * (unusual(t, "pass_rush") - 0.3 * rd("pass_block")),
        "press_man": 1.2 * mz + 0.6 * me["man_cov"],                                                                      # son propre travail : ce qu'il appelle
        "zone_discipline": -1.2 * mz + 0.6 * me["zone_cov"],
    }
    return sc


EXCLUSIVE = {frozenset(("beat_man", "beat_zone")), frozenset(("press_man", "zone_discipline"))}


def _pick(scores: Dict[str, float], k: int = MAX_FOCUS) -> list:
    """Les k meilleurs focus compatibles entre eux (pas deux plans qui se contredisent : battre la man ET la zone, man coverage ET discipline en zone)."""
    chosen: list = []
    for f, _ in sorted(scores.items(), key=lambda kv: -kv[1]):
        if all(frozenset((f, c)) not in EXCLUSIVE for c in chosen):
            chosen.append(f)
        if len(chosen) == k:
            break
    return chosen


# --- Semaine de l'IA : entraînements, double team / bracket, révision à la mi-temps
def ai_training_days(q: float) -> int:
    """Jours d'entraînement (sur 3) qu'un staff IA consacre à ses focus : un bon staff prépare toute la semaine, un faible presque pas."""
    return int(q > 0.2) + int(q > 0.45) + int(q > 0.7)


def plan_quality(oc_gameplanning: float, oc_play_calling: float, dc_gameplanning: float, hc_gameplanning: float) -> float:
    """Qualité moyenne de lecture du staff (attaque et défense) : sert aussi, côté saison, à fixer les jours d'entraînement de chaque IA."""
    off = (0.45 * oc_gameplanning + 0.30 * oc_play_calling + 0.25 * hc_gameplanning - 40.0) / 50.0
    dfn = (0.75 * dc_gameplanning + 0.25 * hc_gameplanning - 40.0) / 50.0
    return max(0.0, min(1.0, (off + dfn) / 2.0))


def _training(chosen: Dict[str, list], q_off: float, q_def: float) -> List[Dict]:
    """Un jour sur le 1er focus, un sur le 2e, un sur le 1er (mercredi, jeudi, vendredi), dans la limite des jours que le staff y consacre."""
    days = []
    n_off, n_def = ai_training_days(q_off), ai_training_days(q_def)
    for i in range(3):
        day = {}
        for side, n in (("offense", n_off), ("defense", n_def)):
            foci = chosen[side]
            if i < n and foci:
                day[side] = foci[(0, 1, 0)[i] if len(foci) > 1 else 0]
        days.append(day)
    return days


def _rating(p, attrs) -> float:
    vals = [p.a[a] for a in attrs if a in p.a]
    return sum(vals) / len(vals) if vals else 0.0


STAR_RECEIVER, STAR_RUSHER = 93.5, 91.5          # note à partir de laquelle un adversaire vaut un bracket / un double team (environ les 20 % meilleurs de la ligue)


def _ai_doubles(team, opponent, q_off: float, q_def: float, me: Dict[str, float], opp: Dict[str, float]) -> Tuple[Tuple[str, ...], Tuple[str, ...]]:
    """Double team (attaque, contre un rusher adverse) et bracket (défense, sur un receveur adverse) choisis d'après l'effectif adverse."""
    rushers: Tuple[str, ...] = ()
    receivers: Tuple[str, ...] = ()
    if opponent is None:
        return rushers, receivers
    need = opp.get("rush", 0.0) - 0.5 * me.get("pass_block", 0.0)               # un rush redoutable face à une ligne fragile
    n = 0 if need < 0.5 or q_off < 0.3 else 1 if need < 1.6 or q_off < 0.6 else 2
    if n:
        dl = sorted(opponent.players.get("DL", [])[:5], key=lambda p: -_rating(p, ("pass_rush_technique", "pass_rush_strength")))
        rushers = tuple(p.id for p in dl[:n] if _rating(p, ("pass_rush_technique", "pass_rush_strength")) >= STAR_RUSHER)
    targets = sorted(opponent.players.get("WR", [])[:4] + opponent.players.get("TE", [])[:1],
                     key=lambda p: -_rating(p, ("route running", "catching", "speed")))
    stars = [p for p in targets if _rating(p, ("route running", "catching", "speed")) >= STAR_RECEIVER]
    n = 0 if not stars or q_def < 0.3 else 1 if q_def < 0.65 else 2
    receivers = tuple(p.id for p in stars[:n])
    return rushers, receivers


WOPP_BASE, WOPP_GAIN = 0.3, 2.7        # poids de l'adversaire dans le choix : le gain d'un focus ne dépend que de ce qu'il concède, un bon staff vise donc surtout cela


STAFF_BLUR, STAFF_BLUR_BAD = 0.85, 1.2        # erreur de lecture du film par le staff, en écarts-types de la ligue (gameplanning excellent, puis ce qu'ajoute un mauvais)


def _choose(team, opponent, tend: Dict[str, float], rng, bias: Optional[Dict[str, Dict[str, float]]] = None):
    """Focus de chaque côté : (focus, qualité de lecture, profil de l'adversaire, profil de l'équipe)."""
    opp_prof = unit_profile(opponent) if opponent is not None else None
    chosen, quals = {}, {}
    if opponent is not None:
        tend = {**philosophy_tendencies(opponent), **tend}
    for side, scorer in (("offense", _offense_scores), ("defense", _defense_scores)):
        q = decision_quality(team, side)
        wopp = WOPP_BASE + WOPP_GAIN * q                                  # un bon staff s'adapte à l'adversaire, un faible reste sur ses habitudes
        scores = scorer(team, opp_prof, tend if q > 0.15 else {}, wopp)
        for f, v in ((bias or {}).get(side) or {}).items():
            scores[f] = scores.get(f, 0.0) + v * (0.4 + 0.6 * q)         # le contexte (score) pèse selon la lecture du staff
        sd = 0.55 * (1.0 - q) ** 1.5                           # sa propre équipe, il la connaît : un mauvais staff s'y trompe un peu
        blur = wopp * (STAFF_BLUR + STAFF_BLUR_BAD * (1.0 - q))      # l'adversaire, il en survole le film : même bon, il ne voit pas tout ; mauvais, il passe souvent à côté
        scores = {f: v + rng.gauss(0.0, sd + (blur if f in FILM_KEY else 0.0)) for f, v in scores.items()}
        chosen[side], quals[side] = _pick(scores), q
    return chosen, quals, opp_prof


def ai_plan(team, opponent_report: Optional[dict] = None, opponent=None, history: Optional[dict] = None) -> Plan:
    """
    Plan choisi par le staff IA : philosophie des coordinateurs, forces et faiblesses de leur équipe, habitudes de l'adversaire et son effectif.
    Les habitudes viennent du rapport de scouting (votre équipe) ou, en ligue, des tendances de la saison (`history` : compteurs de l'adversaire).
    La semaine d'entraînement (mercredi à vendredi) renforce les focus selon la qualité du staff, et le staff désigne un rusher à doubler et un
    receveur à border quand l'adversaire en a un. Seuls des focus compatibles sont retenus. La qualité des coachs joue sur le poids donné à
    l'adversaire, le bruit de la lecture, la puissance du plan, les jours d'entraînement et le nombre de joueurs doublés.
    """
    import random
    import zlib
    seed = zlib.crc32(f"{team.name}|{getattr(opponent, 'name', '')}|{(opponent_report or {}).get('games', 0)}".encode())
    rng = random.Random(seed)
    tend = _opp_tendencies(opponent_report) or tendencies_from_history(history)
    chosen, quals, opp_prof = _choose(team, opponent, tend, rng)
    off, dfn, weights = week_focus(chosen["offense"], chosen["defense"], _training(chosen, quals["offense"], quals["defense"]))
    dr, dv = _ai_doubles(team, opponent, quals["offense"], quals["defense"], unit_profile(team), opp_prof or {})
    plan = make_plan(off, dfn, team.oc.play_calling, team.dc.gameplanning, weights, dr, dv)
    return Plan(plan.offense, plan.defense, plan.quality_off, plan.quality_def, plan.weights, plan.double_rushers, plan.double_receivers, True, plan.matchups)


def _score_bias(diff: int) -> Dict[str, Dict[str, float]]:
    """Ce que le score impose au plan de la 2e mi-temps : mené, on lance et on met la pression ; devant, on court et on protège la profondeur."""
    k = max(-1.0, min(1.0, diff / 14.0))                     # + : on mène
    return {"offense": {"pass_deep": -0.5 * k, "pass_intermediate": -0.3 * k, "protection": -0.3 * k, "run_inside": 0.6 * k, "run_outside": 0.4 * k},
            "defense": {"cover_deep": 0.5 * k, "cover_intermediate": 0.25 * k, "pass_rush": -0.4 * k, "stop_inside": -0.2 * k}}


def ai_replan(team, opponent, old: Plan, live: Dict[str, float], diff: int, history: Optional[dict] = None) -> Plan:
    """Plan de la 2e mi-temps d'un staff IA : ce que l'adversaire a montré (mêlé au scouting de la saison) et le score. Les entraînements de la semaine
    ne comptent que pour les focus conservés ; les autres repartent à 1,0. `diff` : points de l'équipe moins ceux de l'adversaire."""
    import random
    import zlib
    rng = random.Random(zlib.crc32(f"{team.name}|{getattr(opponent, 'name', '')}|half".encode()))
    base = tendencies_from_history(history)
    tend = {k: (0.5 * base[k] + 0.5 * v if k in base else v) for k, v in live.items()}
    tend = {**base, **tend}
    chosen, quals, opp_prof = _choose(team, opponent, tend, rng, _score_bias(diff))
    off, dfn = tuple(chosen["offense"]), tuple(chosen["defense"])
    weights = {f: old.weights.get(f, BASE_WEIGHT) for f in off + dfn}
    plan = make_plan(off, dfn, team.oc.play_calling, team.dc.gameplanning, weights, old.double_rushers, old.double_receivers)
    return Plan(plan.offense, plan.defense, plan.quality_off, plan.quality_def, plan.weights, plan.double_rushers, plan.double_receivers, True, old.matchups)
