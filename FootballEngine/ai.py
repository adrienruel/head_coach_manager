"""
Choix des appels. L'attaque choisit personnel, jeu et tag ; la défense choisit son personnel, sa couverture, son blitz et ses tags
SANS connaître le jeu : elle voit le personnel de l'attaque, la situation et les tendances observées (jeux déjà vus du match).
La qualité des coordinateurs (play_calling, gameplanning) et leur philosophie orientent ces choix.
"""
import math
from collections import defaultdict
from dataclasses import dataclass
from typing import Dict, Optional, Tuple

from FootballEngine import gameplan as GP
from FootballEngine import coach_book as CB
from FootballEngine import schemes as SCH
from FootballEngine import show_blitz as SHOW
from FootballEngine.playbook import COVERAGES, DEF_FRONTS, DEPTHS, DEF_PERSONNEL, FORMATIONS, HEAVY_PERSONNEL, OFF_PERSONNEL, PASS_CONCEPTS, RUN_PLAYS, canonical_formation, formation_allowed, front_allowed
from FootballEngine.resolve import COUNTERS, clip
from FootballEngine.roster import Coach


@dataclass
class State:
    """Situation vue par les IA."""
    down: int
    distance: int
    yard_line: int            # yards parcourus depuis son en-but
    quarter: int
    clock: int                # secondes restantes dans le quart
    diff: int                 # score offense - défense
    aggressiveness: float = 50.0   # du head coach de l'attaque : avance ou retarde le passage en 2-minute offense quand on est mené

    def mode(self) -> Optional[str]:
        return clock_mode(self.quarter, self.clock, self.diff, self.aggressiveness, self.yard_line)

    def seconds_left_half(self) -> int:
        return self.clock + (900 if self.quarter in (1, 3) else 0)

    def bucket(self) -> str:
        d = "short" if self.distance <= 3 else "medium" if self.distance <= 7 else "long"
        return f"{self.down}-{d}"


@dataclass
class OffCall:
    personnel: str
    kind: str                 # run / pass
    play: str                 # id d'un RunPlay ou PassConcept
    tag: Optional[str] = None
    formation: Optional[str] = None      # under_center / shotgun / pistol / split_back / heavy / trips / bunch (None = l'IA choisit)
    motion: Optional[str] = None         # identifiant d'une motion (FootballEngine/motions.py) : un joueur bouge avant le snap ; None = aucune
    no_huddle: Optional[bool] = None     # choix de l'attaque : True = sans huddle, False = au huddle, None = le moteur décide (IA). Jamais sans huddle en 5-minute offense
    custom: Optional[object] = None      # custom_play.CustomPlay : jeu personnalisé (formation et tracés joués par le moteur 2D seulement)
    strength: Optional[str] = None       # « left » / « right » : côté fort de la formation (les joueurs éligibles changent de côté, pas la ligne) ; None = l'alignement habituel (moteur 2D seulement)
    leak: Optional[str] = None           # « RB », « TE » ou « RB TE » : il bloque d'abord, cogne le rusher du bord, puis sort dans sa route (moteur 2D seulement)


@dataclass
class DefCall:
    personnel: str
    coverage: str
    blitz: str = "none"
    tags: Tuple[Optional[str], Optional[str]] = (None, None)
    press: bool = False                  # press coverage (couvertures individuelles)
    pass_est: float = 0.5                # probabilité de passe estimée par la défense (sert à la rotation de la ligne)
    front: Optional[str] = None          # front défensif (playbook.DEF_FRONTS) ; None = le front de base du package
    show: bool = False                   # montre le blitz avant le snap (show_blitz) : vrai blitz si `blitz`, bluff sinon


def validate_off_call(call: OffCall):
    if call.kind in ("spike", "delay", "fg", "punt"):      # ballon jeté au sol, play clock tombée à zéro, coup de pied avant la 4e tentative (rien d'autre à vérifier)
        return
    from FootballEngine.playbook import OFF_PERSONNEL, OFFENSE_TAGS
    if call.personnel not in OFF_PERSONNEL:
        raise ValueError(f"Offensive staff unknown: {call.personnel}")
    table = RUN_PLAYS if call.kind == "run" else PASS_CONCEPTS
    if call.kind not in ("run", "pass") or call.play not in table:
        raise ValueError(f"Unknown play: {call.kind} / {call.play}")
    if call.tag and (call.kind != "pass" or call.tag not in OFFENSE_TAGS):
        raise ValueError(f"Invalid offensive tag: {call.tag}")
    if call.strength not in (None, "left", "right"):
        raise ValueError(f"Invalid formation strength: {call.strength}")
    if call.custom is not None:                            # la légalité de la formation du joueur remplace formation_allowed
        from FootballEngine import custom_play
        cp = call.custom
        if (cp.play, cp.kind, cp.personnel, cp.snap, cp.motion) != (call.play, call.kind, call.personnel, call.formation, call.motion):
            raise ValueError("Custom play does not match the call (play, personnel, formation = snap, motion)")
        built = custom_play.build(cp)
        if not built.legal:
            raise ValueError("Illegal custom play: " + "; ".join(built.errors))
        return
    if call.formation and call.formation not in FORMATIONS:
        raise ValueError(f"Unknown formation: {call.formation}")
    if call.motion:
        from FootballEngine import motions
        ok, why = motions.compatible(call.motion, call.formation, call.personnel, call.kind)
        if not ok:
            raise ValueError(why)
    if call.formation and not formation_allowed(call.formation, call.personnel, call.kind):
        raise ValueError(f"Formation {call.formation} is impossible with personnel {call.personnel} on a {call.kind}.")


def validate_def_call(call: DefCall):
    from FootballEngine.playbook import BLITZES, CUSTOM_BLITZES, CUSTOM_PRESSURES, CUSTOM_COVERAGE_DEFS, CUSTOM_COVERAGES, DEFENSE_TAGS1, DEFENSE_TAGS2
    if call.personnel not in DEF_PERSONNEL or call.coverage not in COVERAGES and call.coverage not in CUSTOM_COVERAGES or call.blitz not in BLITZES and call.blitz not in CUSTOM_BLITZES:
        raise ValueError(f"Invalid defensive call: {call}")
    if call.blitz in CUSTOM_PRESSURES and CUSTOM_PRESSURES[call.blitz]["personnel"] != call.personnel:
        raise ValueError(f"This pressure is designed for the {CUSTOM_PRESSURES[call.blitz]['personnel']} personnel.")
    if call.coverage in CUSTOM_COVERAGE_DEFS and CUSTOM_COVERAGE_DEFS[call.coverage]["personnel"] != call.personnel:
        raise ValueError(f"This coverage is designed for the {CUSTOM_COVERAGE_DEFS[call.coverage]['personnel']} personnel.")
    if call.front is not None:
        from FootballEngine.playbook import front_allowed
        if not front_allowed(call.front, call.personnel):
            raise ValueError(f"The {call.front.replace(chr(95), chr(32))} front does not exist with {call.personnel} personnel.")
    tag1, tag2 = call.tags or (None, None)
    if tag1 and tag1 not in DEFENSE_TAGS1:
        raise ValueError(f"Invalid defensive tag: {tag1}")
    if tag2 and (not tag1 or tag2 not in DEFENSE_TAGS2[tag1]):
        raise ValueError(f"Invalid second defensive tag: {tag2}")



def coverage_prior(dc: Coach) -> Dict[str, float]:
    """Ce que l'on sait d'un coordinateur défensif avant le match : répartition probable de ses couvertures (philosophie man/zone + schéma)."""
    scheme = SCH.defense_scheme(dc.scheme)
    man = clip(0.04 + 0.32 * dc.man_zone / 100, 0.03, 0.75)
    base = {"cover_1": man * 0.66, "two_man": man * 0.18, "man": man * 0.10, "cover_3": (1 - man) * 0.38, "cover_2": (1 - man) * 0.26,
            "cover_4": (1 - man) * 0.22, "cover_6": (1 - man) * 0.14}
    table = {c: w * scheme.get("coverage", {}).get(c, 1.0) for c, w in base.items()}
    tot = sum(table.values())
    return {c: w / tot for c, w in table.items()}


def expected_coverage(tend: "Tendencies", opp_name: str, opp_dc: Coach, quality: float = 1.0) -> Dict[str, float]:
    """
    Couvertures attendues de l'adversaire : ses habitudes observées (match en cours + scouting de la saison) mêlées à ce que sa philosophie et son schéma laissent prévoir.
    Plus les habitudes sont nombreuses, plus elles comptent ; `quality` (0-1, le coordinateur offensif) diminue le crédit donné à ces lectures.
    """
    prior = coverage_prior(opp_dc)
    n = sum(tend.cov[opp_name][c] for c in ("man", "zone"))
    if not n:
        return prior
    w = n * (0.4 + 0.6 * quality)
    cv = tend.cov[opp_name]
    counts = {c: cv[c] for c in prior}
    counts["man"] = max(0, cv["man"] - cv["cover_1"] - cv["two_man"])          # la clé « man » sert aussi de famille : on en retire les couvertures individuelles connues
    tot_c = sum(counts.values())
    if tot_c <= 0:
        return prior
    n = min(n, tot_c) if tot_c < n else n
    obs = {c: counts[c] / tot_c for c in prior}
    k = 6.0                                                    # poids du prior (équivalent de 6 snaps)
    mix = {c: (prior[c] * k + obs[c] * w) / (k + w) for c in prior}
    tot = sum(mix.values())
    return {c: v / tot for c, v in mix.items()}




SPECIAL_TOP_FREE = 0.20          # part du jeu le plus appelé en 2-minute / 5-minute offense au-delà de laquelle l'attaque devient prévisible
SPECIAL_MIN_PLAYS = 6            # jeux vus avant que la défense s'y fie
SPECIAL_PASS_WEIGHT = 0.9        # poids du scouting de la situation sur la probabilité de passe estimée (devant le scouting général)


NH_OUT = 0.12                    # poids d'un jeu hors du paquet no huddle quand l'attaque joue sans huddle


class Tendencies:
    """Ce que chaque équipe a montré pendant le match (les IA l'utilisent pour deviner)."""

    def __init__(self):
        self.off = defaultdict(lambda: defaultdict(int))     # équipe -> (bucket, type) -> compte
        self.cov = defaultdict(lambda: defaultdict(int))     # équipe en défense -> famille ou couverture -> compte
        self.blitz = defaultdict(lambda: defaultdict(int))   # équipe en défense -> (down, blitz ou non) -> compte
        self.depth = defaultdict(lambda: defaultdict(int))   # équipe en attaque -> profondeur des passes (short / intermediate / deep) -> compte
        self.detail = defaultdict(lambda: defaultdict(int))  # idem, avec les courses (inside / outside) : ce que la défense peut parier avec ses tags
        self.special = defaultdict(lambda: defaultdict(lambda: defaultdict(int)))   # équipe en attaque -> 2-minute / 5-minute offense -> « kind », « play:<id> », « pers:<code> » -> compte
        self.dogs = defaultdict(int)                          # équipe en défense -> green dogs vus (le défenseur en homme part sur le QB si son vis-à-vis bloque)
        self.shows = defaultdict(lambda: [0, 0])             # équipe en défense -> [vrais blitz, total] parmi les blitz montrés
        self.looks = defaultdict(lambda: defaultdict(lambda: defaultdict(int)))     # équipe en attaque -> procédure (formation+motion) -> jeu vu -> compte

    def record_look(self, team, look, entry):
        self.looks[team][look][entry] += 1

    def seed_looks(self, team, looks, scale: float = 1.0):
        """Film de la saison : {procédure: {jeu: n}} ; le poids d'une procédure est plafonné."""
        from FootballEngine.looks import CAP
        for look, plays in (looks or {}).items():
            total = sum(plays.values()) or 1
            f = min(1.0, CAP / total) * scale
            for entry, n in plays.items():
                if round(n * f):
                    self.looks[team][look][entry] += int(round(n * f))

    def record_show(self, team, real: bool):
        self.shows[team][0] += int(real)
        self.shows[team][1] += 1

    def record_off(self, team, bucket, kind):
        self.off[team][(bucket, kind)] += 1

    def record_def(self, team, family, coverage=None, blitz=False, down=1, dog=False):
        self.dogs[team] += int(dog)
        self.cov[team][family] += 1
        if coverage:
            self.cov[team][coverage] += 1
        self.blitz[team][(down, blitz)] += 1

    def seed(self, team, off=None, cov=None, blitz=None, scale: float = 1.0, cap: int = 40):
        """
        Initialise ce que l'on sait de `team` avant le match avec l'historique de la saison (scouting) : off {"bucket|kind": n},
        cov {couverture ou famille: n}, blitz {"down|0/1": n}. `scale` = qualité du coordinateur qui s'en sert ; `cap` limite le poids.
        """
        for key, n in (off or {}).items():
            bucket, kind = key.split("|")
            self.off[team][(bucket, kind)] += int(round(min(n, cap) * scale))
        for key, n in (cov or {}).items():
            self.cov[team][key] += int(round(min(n, cap * 2) * scale))
        for key, n in (blitz or {}).items():
            down, yes = key.split("|")
            self.blitz[team][(int(down), bool(int(yes)))] += int(round(min(n, cap) * scale))

    def record_special(self, team, situation, kind, play, personnel):
        """Un jeu appelé en 2-minute offense (`two_minute`) ou en 5-minute offense (`five_minute`) : ce que l'adversaire peut scouter de ces situations."""
        c = self.special[team][situation]
        c[kind] += 1
        c[f"play:{play}"] += 1
        c[f"pers:{personnel}"] += 1

    def special_view(self, team, situation) -> Tuple[float, int, float]:
        """(part de passes, nombre de jeux vus, prévisibilité 0..1) de `team` dans cette situation. Prévisibilité : part du jeu le plus appelé, normalisée."""
        c = self.special[team][situation]
        n = c["pass"] + c["run"]
        if not n:
            return 0.5, 0, 0.0
        plays = [v for k, v in c.items() if k.startswith("play:")]
        top = max(plays) / n if plays else 0.0
        return c["pass"] / n, n, max(0.0, min(1.0, (top - SPECIAL_TOP_FREE) / (1.0 - SPECIAL_TOP_FREE)))

    def special_top(self, team, situation):
        c = self.special[team][situation]
        plays = {k[5:]: v for k, v in c.items() if k.startswith("play:")}
        return (max(plays, key=plays.get) if plays else None), sum(plays.values())

    def seed_special(self, team, special, scale: float = 1.0, cap: int = 30):
        """Scouting de la saison : {situation: {« pass », « run », « play:<id> », « pers:<code> » : n}}."""
        for sit, counts in (special or {}).items():
            tot = (counts.get("pass", 0) + counts.get("run", 0)) or 1
            f = min(1.0, cap / tot) * scale
            for k, v in counts.items():
                self.special[team][sit][k] += int(round(v * f))

    def blitz_rate(self, team, down=None) -> Tuple[float, int]:
        counts = self.blitz[team]
        yes = sum(v for (d, b), v in counts.items() if b and (down is None or d == down))
        no = sum(v for (d, b), v in counts.items() if not b and (down is None or d == down))
        return (yes / (yes + no) if yes + no else 0.2), yes + no

    def coverage_rate(self, team, coverage) -> Tuple[float, int]:
        total = sum(self.cov[team][c] for c in ("man", "zone"))
        return (self.cov[team][coverage] / total if total else 0.0), total

    def pass_rate(self, team, bucket) -> Tuple[float, int]:
        passes, runs = self.off[team][(bucket, "pass")], self.off[team][(bucket, "run")]
        return (passes / (passes + runs) if passes + runs else 0.5), passes + runs

    def record_depth(self, team, depth):
        self.depth[team][depth] += 1
        self.detail[team][depth] += 1

    def record_gap(self, team, gap):
        self.detail[team][gap] += 1

    def detail_shares(self, team) -> Tuple[Dict[str, float], int]:
        """Part de chaque détail de jeu vu pour `team` (profondeur des passes, côté des courses) : ce que la défense peut parier."""
        counts = self.detail[team]
        n = sum(counts.values())
        return ({d: c / n for d, c in counts.items()} if n else {}), n

    def depth_shares(self, team) -> Tuple[Dict[str, float], int]:
        counts = self.depth[team]
        n = sum(counts.values())
        return ({d: c / n for d, c in counts.items()} if n else {}), n

    def man_rate(self, team) -> Tuple[float, int]:
        man, zone = self.cov[team]["man"], self.cov[team]["zone"]
        return (man / (man + zone) if man + zone else 0.4), man + zone


# part de passes : de base, et par point de philosophie « run_pass » du coordinateur (0,57 / 0,0016 : des équipes à 45 passes par match, meilleur QB à plus de 6 000 yards)
PASS_BASE, RUN_PASS_SLOPE = 0.57, 0.0007
HURRY_Q2, HURRY_Q4, MILK_Q4 = 120, 300, 300          # secondes restantes : 2-minute drill de la mi-temps, urgence du 4e quart (mené), « 5-minute offense » (devant)


HURRY_BASE, HURRY_PER_POINT, HURRY_MAX = 120, 18, 600       # fenêtre de la 2-minute offense en 4e quart quand on est mené : 2:00 + 18 s par point de retard (10 points : 5:00)


def hurry_window(deficit: int, aggressiveness: float = 50.0) -> int:
    """Secondes restantes à partir desquelles une équipe menée de `deficit` points active sa 2-minute offense : plus le retard est grand, plus tôt ;
    un head coach agressif s'y met plus tôt, un prudent plus tard (+-30 %)."""
    w = (HURRY_BASE + HURRY_PER_POINT * max(0, deficit)) * (1.0 + 0.3 * (aggressiveness - 50.0) / 50.0)
    return int(max(HURRY_BASE, min(HURRY_MAX, w)))


MILK_FREE, MILK_PER_POINT, MILK_MAX = 7, 45, 1500          # avance qui ne change pas la fenêtre, secondes de plus par point au-delà, au plus (le milieu du 3e quart)


def milk_window(lead: int, aggressiveness: float = 50.0) -> int:
    """Secondes restantes à partir desquelles une équipe qui mène use l'horloge : 5:00 jusqu'à 7 points, plus tôt quand l'avance est grande ; un head coach prudent
    s'y met plus tôt, un agressif continue d'attaquer (+-30 %)."""
    w = MILK_Q4 + MILK_PER_POINT * max(0, lead - MILK_FREE)
    return int(min(MILK_MAX, MILK_Q4 + (w - MILK_Q4) * (1.0 - 0.3 * (aggressiveness - 50.0) / 50.0)))


LEAD_EARLY, LEAD_LATE, LEAD_CUT = 0.004, 0.013, 0.30


def lead_cut(quarter: int, clock: int, lead: int, aggressiveness: float = 50.0, run_pass: float = 50.0) -> float:
    """Part de passes en moins pour l'équipe qui mène en 2e mi-temps : elle grandit avec l'avance et avec le temps écoulé. Un écart d'un touchdown ne change rien au début
    du 3e quart. Le head coach décide quand il gère (prudent : plus), le coordinateur de l'ampleur (un passeur court moins)."""
    if quarter not in (3, 4) or lead <= 0:
        return 0.0
    gone = 1.0 - (clock + (900 if quarter == 3 else 0)) / 1800.0
    safe = max(0.0, lead - 7.0 * (1.0 - gone))
    taste = (1.0 - 0.5 * (aggressiveness - 50.0) / 50.0) * (1.0 - 0.3 * (run_pass - 50.0) / 50.0)
    return min(LEAD_CUT, (LEAD_EARLY + LEAD_LATE * gone) * safe * max(0.3, taste))


CHEW_Q4, CHEW_YARD = 240, 65     # à égalité ou menée de 2 points au plus, ballon déjà à portée (field goal d'environ 52 yards) : on écoule et on botte à la fin


def chew_clock(quarter: int, clock: int, diff: int, yard_line: int) -> bool:
    return quarter == 4 and -2 <= diff <= 0 and yard_line >= CHEW_YARD and clock <= CHEW_Q4


def clock_mode(quarter: int, clock: int, diff: int, aggressiveness: float = 50.0, yard_line: int = 0) -> Optional[str]:
    """Gestion de l'horloge de l'attaque (`diff` : son avance) : « hurry » = 2-minute drill (no-huddle, sorties de terrain, temps morts, spike),
    « milk » = 5-minute offense (course, rester dans le terrain, écouler chaque seconde de l'horloge de jeu), None = jeu normal."""
    if chew_clock(quarter, clock, diff, yard_line):                                          # un field goal suffit : pas la peine de se presser
        return "milk"
    if quarter == 2 and clock <= HURRY_Q2 and diff <= 10:
        return "hurry"
    if quarter == 4 and diff < 0 and clock <= hurry_window(-diff, aggressiveness):          # 2-minute offense : une appellation, pas l'horloge ; menée de 10 points elle démarre à 5:00
        return "hurry"
    if diff > 0 and (quarter == 4 and clock <= milk_window(diff, aggressiveness) or quarter == 3 and clock + 900 <= milk_window(diff, aggressiveness)):                                       # 5-minute offense : seulement l'équipe qui mène (à égalité, on ne cherche pas à user l'horloge)
        return "milk"
    return None


def situation_pass_prob(s: State, run_pass: float = 50.0) -> float:
    """Probabilité de passe d'après la situation seule (aucune information sur le jeu)."""
    if chew_clock(s.quarter, s.clock, s.diff, s.yard_line) and s.down < 4:          # field goal de la gagne en poche : on court, une passe ratée arrêterait l'horloge
        return 0.30 if s.down == 3 and s.distance >= 5 and s.clock > 60 else 0.08
    p = PASS_BASE + RUN_PASS_SLOPE * (run_pass - 50)
    if s.down == 1:
        p -= 0.05
    elif s.down == 2:
        p += 0.12 if s.distance >= 7 else (-0.20 if s.distance <= 3 else 0.0)
    else:
        p += 0.28 if s.distance >= 7 else (-0.20 if s.distance <= 2 else 0.05 if s.distance <= 5 else 0.15)
    if s.yard_line >= 97:
        p -= 0.18
    if (s.quarter == 4 and s.diff < 0 and s.clock < 150) or (s.quarter == 2 and s.clock < 90):
        p += 0.22
    if s.quarter == 4 and s.diff < 0:
        p += min(0.20, 0.012 * (-s.diff) + (0.12 if s.clock < 300 else 0.0))
    cut = lead_cut(s.quarter, s.clock, s.diff, s.aggressiveness, run_pass)
    if s.quarter == 4 and s.diff > 0 and s.clock < 420:
        cut = max(cut, min(0.30, 0.02 * s.diff + 0.12))
    p -= cut
    if s.mode() == "milk" and s.quarter == 4 and s.clock <= 420:                  # 5-minute offense : on court pour garder le ballon
        p -= 0.10
    if s.quarter == 3 and s.diff < 0:                                      # menée dès le 3e quart : on lance plus
        p += min(-0.006 * s.diff, 0.08)
    return clip(p, 0.08, 0.95)


OFF_PERSONNEL_RUN = {"11": .36, "12": .22, "21": .20, "22": .08, "13": .04, "10": .03, "20": .07, "12j": .012, "21j": .008, "22j": .006, "12t": .012, "22t": .006}      # six linemen : rare hors du jeu court
OWN_SHARE = 0.055            # part des passes que prend un jeu inventé une fois bien su (environ deux par match)
WORN_AWAY = 1.6              # un coordinateur parfait évite les jeux que l'adversaire connaît par le film
WEAK_SIDE_SHARE = 0.6        # les jeux se nomment par rapport au côté fort de la formation (strong = « _left », weak = « _right ») : environ 62 % des courses vont du côté fort
HEAVY_SHORT = {"12j": .06, "21j": .05, "22j": .06, "12t": .07, "22t": .05}                  # à 2 yards ou moins, les équipes qui aiment le jeu physique sortent le sixième lineman
OFF_PERSONNEL_PASS = {"11": .58, "10": .17, "12": .12, "20": .03, "21": .06, "22": .01, "13": .01}
SPAM_FROM, SPAM_MIN_PLAYS = 0.50, 8      # un détail de jeu (profondeur, côté) au-delà de 50 % des jeux vus, après 8 jeux : la défense mise dessus avec ses tags
DEPTH_NORMAL = {"short": 0.525, "intermediate": 0.355, "deep": 0.12}     # répartition des passes d'une attaque ordinaire (mesurée sur trois ligues simulées)


def depth_fit(coverage, shares: Dict[str, float]) -> float:
    """
    Points qu'une couverture gagne contre CETTE attaque par rapport à une attaque ordinaire : seul l'écart à DEPTH_NORMAL compte. Les poids de base des couvertures
    tiennent déjà compte d'une attaque normale ; comparer aux parts brutes multipliait la cover 4 par sept contre tout le monde (45 % des appels de la ligue).
    """
    return sum((shares.get(d, 0.0) - normal) * coverage.depth_strength.get(d, 0.0) for d, normal in DEPTH_NORMAL.items())


DEPTH_ADAPT = 1.2                     # force de l'adaptation des couvertures aux profondeurs de passe observées (exp(DEPTH_ADAPT x confiance x gain en points))
# 3e / 4e essai (au moins THIRD_FOCUS_FROM yards à faire) : la défense pense passe d'abord (part de l'incertitude retirée vers la passe :
# plus de nickel / dime) ; son plan de 3e essai (gameplan.third_down_points) défend la ligne du 1er essai
THIRD_FOCUS_FROM, THIRD_PASS_SHIFT = 3, 0.35
RUN_LEAN_FRONT, RUN_LEAN_BOX = 0.45, 1.2     # course attendue : ce que ça pèse sur le choix d'un front de course et d'une couverture à un seul safety profond
PASS_LIKELIHOOD = {"10": 3.0, "11": 1.25, "20": 1.3, "12": 0.6, "13": 0.35, "21": 0.45, "22": 0.25}   # P(passe | personnel) relatif à la moyenne


def _weighted(rng, table: Dict[str, float]):
    keys = list(table)
    return rng.choices(keys, [table[k] for k in keys])[0]


# situations : multiplicateurs de poids par jeu (zone rouge, ligne de but, dos au mur, 2 minutes, coups de poker, tenir le ballon)
RZ_PASS = {"smash": 1.5, "double_smash": 1.6, "fade": 1.8, "fade_stop": 1.6, "stick": 1.5, "stick_nod": 1.5, "snag": 1.6, "mesh": 1.4, "slant": 1.4,
           "pa_cross": 1.4, "corner": 1.3, "hi_lo": 1.4, "texas": 1.4, "sprint_out": 1.3, "pa_drive": 1.4, "all_curls": 1.2}
GOAL_PASS = {"fade": 2.6, "fade_stop": 2.2, "slant": 1.8, "mesh": 1.8, "snag": 1.6, "stick": 1.6, "stick_nod": 1.6, "pa_cross": 1.5, "texas": 1.4, "pa_texas": 1.4, "waggle": 1.5, "pa_wheel": 1.3, "pa_drive": 1.5, "pa_sprint": 1.3, "pa_power_cross": 1.3}
TWO_MIN_PASS = {"sail": 1.6, "y_option": 1.4, "out": 1.8, "deep_out": 1.8, "comeback": 1.8, "fade_stop": 1.8, "dagger": 1.3, "curl": 1.4, "spacing": 1.3, "switch": 1.3}
SHOT_PASS = {"pa_te_corner": 2.2, "pa_power_cross": 1.5, "yankee": 2.5, "deep_cross": 1.6, "pa_wheel": 1.5, "bang8": 1.8, "pa_shot": 3.0, "pa_post": 1.8, "double_move": 1.8, "dagger": 1.3, "verticals": 1.3}
LEAK_BASE = {"short": 0.03, "intermediate": 0.08, "deep": 0.15}          # back qui bloque puis sort : part d'ordinaire, selon la profondeur du jeu
LEAK_TE = {"short": 0.02, "intermediate": 0.10, "deep": 0.12}           # ... et le tight end
LEAK_MAN, LEAK_DOG, LEAK_MAX = 0.4, 0.18, 0.6                             # ... en plus par point d'individuelle attendue, par green dog déjà vu (coordinateur lucide), et au plus
LEAK_NEVER = frozenset({"rb_delay", "sprint_out", "swing", "flea_flicker"})
SCREENS = ("screen", "tunnel_screen", "slip_screen", "middle_screen", "bubble_screen", "swing")
FIT_WEIGHT = 0.4              # poids, dans le choix de l'IA, de ce que le jeu bat (points mesurés, 3 par yard) contre les couvertures attendues
COUNTER = 0.5          # le coordinateur sort la feinte (double move après l'out, sluggo après la slant) quand la défense a assez vu la route de base pour la sauter
TASTE_PULL, CALL_NOISE, STALE = 1.0, 1.2, 1.3          # ce que pèse le goût du système, le hasard du choix, et l'usure d'un concept déjà appelé : une équipe a des jeux préférés, pas un jeu unique
FIT_CAP = 3.0                 # ... et ce qu'une seule couverture peut compter, en points : un jeu qui punit la cover 3 reste un jeu parmi d'autres, pas un appel sur cinq
SCREEN_TASTE = {"screen": 0.3, "tunnel_screen": 0.6, "slip_screen": 0.6, "middle_screen": 0.55, "bubble_screen": 0.6}          # part des écrans : 11 % des passes en NFL, 17,5 % mesurés avant


PA_LONG = 0.25                    # play action sur 3e et 6 ou plus : ~6 % des passes en NFL, contre une sur cinq en temps normal

PASS_DEPTHS = {"short": 0.72, "intermediate": 0.19, "deep": 0.09}      # profondeur des passes d'un coordinateur neutre dans une situation normale (0,52 / 0,32 / 0,16 : 8,5 yards en l'air par passe réussie, contre 6 en NFL)

DEPTH_TASTE = 0.16                # ce que la philosophie du coordinateur (pass_depth) déplace, du plus court au plus long
DEPTH_LEAN = (0.75, 1.5)          # ce que le plan et la maîtrise réunis peuvent faire à une profondeur


def distance_depths(s: State) -> Dict[str, float]:
    """
    Ce que la distance à faire change aux profondeurs de passe. Une 1re et 10 est une situation NORMALE : la traiter comme « 10 yards ou plus à faire » donnait
    30 % de passes courtes ; en 2e et 10 on cherche d'abord à revenir à une distance jouable ; en 3e et long il faut vraiment les yards.
    """
    if s.distance >= 10 and s.down >= 3 or s.distance > 12:
        return {"short": 0.5, "intermediate": 1.4, "deep": 1.4}
    if s.distance >= 10 and s.down == 2:
        return {"short": 0.8, "intermediate": 1.15, "deep": 1.15}
    if s.distance <= 4:
        return {"short": 1.6, "intermediate": 1.0, "deep": 0.6}
    return {}


def situation_mult(kind: str, pid: str, s: State) -> float:
    """Pondération situationnelle d'un jeu (>1 = favorisé). Ne lit rien du jeu adverse."""
    m = 1.0
    red, goal, backed = s.yard_line >= 80, s.yard_line >= 95, s.yard_line <= 10
    two_min = s.quarter in (2, 4) and s.clock < 120 and (s.diff < 0 or s.quarter == 2)
    if kind == "pass":
        if red:
            m *= RZ_PASS.get(pid, 1.0) * (0.5 if pid in SCREENS else 1.0)
        if goal:
            m *= GOAL_PASS.get(pid, 1.0)
        if backed and (pid in SCREENS or pid in ("verticals", "pa_shot", "dagger")):
            m *= 0.4                                                      # dos au mur : pas de jeu à risque
        if two_min:
            m *= TWO_MIN_PASS.get(pid, 1.0) * (0.4 if pid in SCREENS else 1.0)
        if (s.down == 1 or (s.down == 2 and s.distance <= 6)) and 30 <= s.yard_line < 78 and not two_min:
            m *= SHOT_PASS.get(pid, 1.0)                                  # coup de poker sur down favorable, hors zone rouge
        if s.down >= 3 and s.distance >= 8 and pid in SCREENS:
            m *= 0.6
        if s.down >= 3 and s.distance >= 6 and pid in PASS_CONCEPTS and PASS_CONCEPTS[pid].play_action:
            m *= PA_LONG                                                  # feindre la course quand personne n'y croit fait perdre du temps au QB
        return m
    play = RUN_PLAYS.get(pid)
    if play is None:
        return m
    if goal:
        m *= 1.6 if play.gap == "inside" else 0.5
        m *= 1.5 if pid in ("dive", "iso_left", "iso_right", "qb_power_left", "qb_power_right", "duo_left", "duo_right") else 1.0
    elif red and play.option:
        m *= 1.25
    if s.quarter == 4 and s.clock < 420 and s.diff > 0:                   # tenir le ballon : courses intérieures
        m *= 1.4 if play.gap == "inside" else 0.7
    if backed and play.gap == "outside":
        m *= 0.7
    if s.down == 3 and s.distance >= 6 and pid == "draw":
        m *= 1.4
    return m


MASTERY_LEAN = 0.7              # poids de ce que les joueurs savent dans les appels du coordinateur (0 = il ignore leur maîtrise)
DEPTH_BEST = 8                  # concepts comptés pour juger ce qu'on sait jouer à une profondeur : la moyenne de TOUS pénalisait le court d'un quart, parce qu'il a plus de concepts jamais travaillés
MASTERY_NEUTRAL = 55.0           # maîtrise « moyenne de la ligue » d'un jeu d'attaque (FootballEngine.knowledge.NEUTRAL_OFFENSE)
MASTERY_NEUTRAL_DEF = 66.0       # la même chose pour un appel défensif (knowledge.NEUTRAL)


def mastery_mult(coach_quality: float, mastery: Optional[float], neutral: float = MASTERY_NEUTRAL) -> float:
    """Poids d'un jeu selon ce que les joueurs en savent : un bon coordinateur s'appuie sur ce qu'ils maîtrisent et évite ce qu'ils ne connaissent pas."""
    if mastery is None or MASTERY_LEAN <= 0:
        return 1.0
    q = clip((coach_quality - 40.0) / 50.0, 0.25, 1.0)
    return math.exp(MASTERY_LEAN * q * clip((mastery - neutral) / 20.0, -2.0, 2.0))


FORMATION_TASTE = 0.75        # exposant du goût du playbook pour une formation quand on la tire dans la table d'un jeu (0,5 : trop dilué pour un système tranché)


class OffenseAI:
    def __init__(self, oc: Coach, hc: Coach, rng):
        self.oc, self.hc, self.rng = oc, hc, rng
        self.know = None                       # play_id -> maîtrise moyenne des titulaires de l'attaque (posé par le match) ; None = ignorée
        self.book = CB.of("off", oc)                     # ses favoris, ses formations, ses habitudes (coach_book)
        self.scheme = CB.offense(oc, self.book)
        self.sit = None                                  # moment du match (coach_book.situation), posé par le jeu avant l'appel
        self.worn = None                                 # jeu -> 0..1 : à quel point l'adversaire connaît ce jeu par le film ; un bon coordinateur s'en méfie
        self.plan = None                       # gameplan.Plan de la semaine : le coordinateur y oriente ses appels (selon l'adaptabilité de son schéma)
        self.called = {}                       # concept de passe -> nombre d'appels dans ce match : la défense l'a sur son film, il perd de l'intérêt
        self.nh_package = None                 # jeux du paquet no huddle quand le prochain snap se joue sans huddle (posé par le match) ; None = huddle
        self.motion_rng = None                 # flux aléatoire à part pour les motions (posé par le match) : choisir une motion ne décale pas les autres tirages ; None = aucune motion

    def _known(self, play_id: str) -> float:
        """Poids du jeu d'après ce que les joueurs en savent (gardé pour le match : `know` ne change pas)."""
        if not self.know:
            return 1.0
        memo = self._memo("known", self.know, self.oc.play_calling)
        v = memo.get(play_id)
        if v is None:
            v = memo[play_id] = mastery_mult(self.oc.play_calling, self.know(play_id))
        return v

    def _memo(self, name, *depends) -> dict:
        """Petit dictionnaire de résultats, vidé dès que ce dont ils dépendent est remplacé."""
        kept = self.__dict__.setdefault("_kept", {}).get(name)
        if kept is None or any(a is not b and a != b for a, b in zip(kept[0], depends)):
            kept = self._kept[name] = (depends, {})
        return kept[1]

    def hide(self, share: float):
        """Présaison : il garde une partie de son vrai jeu pour la saison (coach_book.veil)."""
        self.book = CB.veil(self.book, share)
        self.scheme = CB.offense(self.oc, self.book)

    def _drawn_play(self, s: State, kind: str):
        """Playbook fait par le joueur : un de ses dessins, aussi souvent que sa place parmi les jeux de ce genre (toujours, sans formation du catalogue)."""
        design = self.book["design"]
        if not self.book.get("own"):
            return None
        plays = [(cp, key) for cp, key in CB.own_plays(self.book) if cp.kind == kind]
        if not plays:
            return None
        listed = len(design.get("runs" if kind == "run" else "concepts", ()))
        share = len(plays) / (len(plays) + listed) if design.get("formations") else 1.0
        if share < 1.0 and (s.mode() or self.nh_package is not None or s.distance > 14 or self.rng.random() >= share):
            return None
        weights = [clip(self.know(key) / 60.0, 0.1, 1.2) if self.know and self.know(key) is not None else 0.6 for _, key in plays]
        return self.rng.choices([cp for cp, _ in plays], weights)[0]

    def _own_play(self, s: State, expected: dict, kind: str = "pass"):
        """Un jeu qu'il a inventé (coach_lab), quand ses joueurs commencent à le connaître et que la situation s'y prête."""
        if self.book.get("design"):
            return self._drawn_play(s, kind)
        if kind != "pass" or not self.book.get("own") or s.mode() or self.nh_package is not None or s.yard_line >= 82 or s.distance > 14:
            return None
        r = self.rng.random()
        from FootballEngine import coach_lab
        for (cp, key), own in zip(CB.own_plays(self.book), self.book["own"]):
            ready = clip(self.know(key) / 60.0, 0.1, 1.2) if self.know and self.know(key) is not None else 0.6
            p = OWN_SHARE * ready * coach_lab.fits(own, expected, self.oc.play_calling) * (1.0 - self.book.get("hide", 0.0)) * (math.exp(-WORN_AWAY * CB.quality(self.oc) * self.worn(key)) if self.worn else 1.0)
            if r < p:
                return cp
            r -= p
        return None

    def _own_habit(self, s: State) -> Optional[str]:
        """Le jeu que ce coordinateur sort par habitude à ce moment du match, ou None. Une action trop particulière (fin de match, 4e essai long) casse l'habitude."""
        h = next((h for h in self.book.get("habits", ()) if h["when"] == self.sit), None)
        if h is None or s.mode() or s.down == 4 or self.nh_package is not None:
            return None
        play = h["play"]
        if play in PASS_CONCEPTS:
            if PASS_CONCEPTS[play].depth == "deep" and s.yard_line >= 85:
                return None
        elif play not in RUN_PLAYS or RUN_PLAYS[play].min_rb > 1 or RUN_PLAYS[play].rpo:
            return None
        return play if self.rng.random() < h["p"] * (1.0 - 0.6 * CB.quality(self.oc) * (self.worn(play) if self.worn else 0.0)) else None

    def _taste(self, table: str, play_id: str) -> float:
        """Place du jeu dans le playbook du schéma x goût du coordinateur."""
        memo = self._memo("taste", self.oc, self.scheme)
        v = memo.get((table, play_id))
        if v is None:
            v = SCH.play_weight(self.scheme, table, play_id) * self._style(play_id)
            if self.worn is not None:
                v *= math.exp(-WORN_AWAY * CB.quality(self.oc) * self.worn(play_id))
            design = self.book.get("design")
            if design and table == "concepts" and PASS_CONCEPTS[play_id].play_action:        # sa part de fausses remises (50 : comme le système)
                v *= 2.5 ** ((design.get("play_action", 50.0) - 50.0) / 50.0)
            memo[(table, play_id)] = v
        return v

    def _nh_mult(self, play_id: str) -> float:
        """En no huddle, l'OC reste dans le paquet qu'il a travaillé : un jeu hors paquet est rarement appelé."""
        return 1.0 if self.nh_package is None or play_id in self.nh_package else NH_OUT

    def _set_up(self, concept_id: str) -> float:
        """Combien de fois (au-delà de la première) la défense a vu les routes dont ce concept est la feinte."""
        return min(4.0, max([self.called.get(c, 0) - 1 for c in COUNTERS.get(concept_id, ())] + [0]))

    def _plan_mult(self, play_id: str) -> float:
        """Poids supplémentaire d'un jeu qui relève d'un focus du plan de match. L'adaptabilité vient du schéma (« plan_adapt » : l'Erhardt-Perkins
        refait son plan chaque semaine, le Power Run garde son identité) et de la qualité de lecture du coordinateur."""
        if not self.plan or not self.plan.offense:
            return 1.0
        memo = self._memo("plan", self.plan, self.scheme)
        m = memo.get(play_id)
        if m is None or "custom" in play_id:                    # un jeu créé par le joueur peut changer en cours de partie
            gain = self.scheme.get("plan_adapt", 0.4) * self.plan.quality_off
            m = 1.0
            for f in self.plan.offense:
                if GP.play_in_focus(f, play_id):
                    m *= 1.0 + gain * self.plan.w(f)
            memo[play_id] = m
        return m

    def _motion(self, kind: str, personnel: str, formation: str, s: State, tend: Tendencies, opp_name: str, opp_dc: Coach) -> Optional[str]:
        """Motion appelée avec le jeu (None = sans). Le schéma fixe le taux et le vocabulaire ; le coordinateur, d'autant mieux qu'il lit le jeu, prend la motion qui colle à la
        couverture qu'il attend et à ce que ses joueurs savent faire."""
        rng = self.motion_rng
        from FootballEngine import motions as MO
        if rng is None or s.yard_line >= MO.NO_MOTION_AFTER:
            return None
        use = MO.SCHEME_USE.get(self.oc.scheme or "")
        if not use or rng.random() >= MO.choice_rate(self.oc.scheme, self.oc.trick_plays, self.oc.tempo):
            return None
        man_rate, n = tend.man_rate(opp_name)
        man_expect = (man_rate * n + 0.30 + 0.45 * opp_dc.man_zone / 100 * 3) / (n + 3) if n else 0.30 + 0.45 * opp_dc.man_zone / 100
        q = clip((self.oc.play_calling - 50.0) / 50.0, 0.0, 1.0)
        weights = {}
        for mid, w in use["weights"].items():
            if not MO.compatible(mid, formation, personnel, kind)[0]:
                continue
            weights[mid] = w * max(0.1, 1.0 + q * MO.expected_gain(mid, kind, man_expect)) * self._known(MO.mastery_key(mid))
        if not weights:
            return None
        return rng.choices(list(weights), list(weights.values()))[0]

    def _formation(self, kind: str, s: State, personnel: str) -> str:
        """Formation selon le type de jeu, la situation, le personnel (trips / bunch : 3 receveurs ; heavy : 3 blocs ; split backs : 2 backs) et le schéma."""
        if kind == "pass":
            base = {"under_center": 0.15, "shotgun": 0.72, "pistol": 0.13, "split_back": 0.05, "heavy": 0.03, "trips": 0.10, "bunch": 0.04,
                    "off_balanced": 0.05, "empty": 0.08, "doubles": 0.05, "ace": 0.08, "offset_i": 0.07, "wing": 0.05, "trey": 0.09, "i_form": 0.04, "weak_i": 0.02, "twins": 0.07, "six_ol": 0.5, "tackle_over": 0.5}
        else:
            base = {"under_center": 0.42, "shotgun": 0.36, "pistol": 0.22, "split_back": 0.10, "heavy": 0.06,
                    "off_balanced": 0.09, "ace": 0.11, "offset_i": 0.11, "wing": 0.08, "trey": 0.08, "i_form": 0.10, "weak_i": 0.05, "twins": 0.06, "six_ol": 0.5, "tackle_over": 0.5}
        if kind == "run" and s.distance <= 2:
            base["under_center"] += 0.35
            base["heavy"] += 0.15
        if kind == "pass" and (s.distance >= 8 or s.mode() == "hurry"):
            base["shotgun"] += 0.25
            base["trips"] += 0.05
        listed, other = self.scheme.get("formations", {}), self.scheme.get("formation_other", 1.0)      # une formation absente du playbook : `formation_other` (1,0 sans table)
        for f in base:
            base[f] *= listed.get(f, other) if listed else 1.0
        table = {f: w for f, w in base.items() if formation_allowed(f, personnel, kind)}
        return _weighted(self.rng, self._in_book(table, personnel))

    def _in_book(self, table: dict, personnel: str) -> dict:
        """Playbook fait de zéro : seulement ses formations (sous le centre à deux backs, c'est un I : il doit l'avoir choisi)."""
        design = self.book.get("design")
        if not design or design["mode"] != "scratch":
            return table
        return {f: w for f, w in table.items() if canonical_formation(f, personnel) in design["formations"]} or table

    def _play_formation(self, play: str, personnel: str, kind: str, default: str) -> str:
        """Formation d'un jeu : le plus souvent tirée dans sa table (plusieurs alignements possibles, pondérés par le goût du playbook), sinon celle
        choisie d'après la situation. L'attaque n'a donc pas un seul visuel par jeu."""
        table = {f: w * self.scheme.get("formations", {}).get(f, self.scheme.get("formation_other", 0.7)) ** FORMATION_TASTE for f, w in SCH.play_formations(play).items() if formation_allowed(f, personnel, kind)}
        table = self._in_book(table, personnel) if table else table
        if not table or self.rng.random() > self.scheme.get("formation_variety", 0.75):
            return default
        return _weighted(self.rng, table)

    def _leak(self, concept, personnel: str, tag, man_expect: float, blitz_exp: float, dogs: int) -> Optional[str]:
        """
        Le back, le tight end ou les deux bloquent puis sortent (« RB », « TE », « RB TE ») : il cogne le rusher du bord, et le linebacker qui l'a cru resté bloquer l'a lâché. Un coordinateur lucide l'appelle quand il attend de
        l'individuelle, surtout s'il a déjà vu un défenseur partir sur le QB dans le dos de son back, et sur un jeu assez long pour qu'il ait le temps de sortir. Le tight end, lui, cogne
        surtout contre un rush à quatre : face à un blitz, il manque à la sortie courte du QB.
        """
        if concept.play_action or concept.rollout or concept.id in SCREENS or concept.id in LEAK_NEVER or tag == "blitz_beater":
            return None
        skill = clip((self.oc.play_calling - 50.0) / 40.0, 0.0, 1.0)
        odds = LEAK_BASE[concept.depth] + skill * (LEAK_MAN * max(0.0, man_expect - 0.35) + LEAK_DOG * min(3, dogs))
        te = (LEAK_TE[concept.depth] + skill * LEAK_MAN * 0.5 * max(0.0, man_expect - 0.35)) * clip(1.5 - 2.0 * blitz_exp, 0.0, 1.0) + skill * LEAK_DOG * min(3, dogs)
        out = [who for who, share, ok in (("RB", odds, personnel[0] == "1" and ("RB", 0) not in concept.reads[:2]), ("TE", te, personnel[1] != "0" and ("TE", 0) not in concept.reads[:1]))
               if ok and self.rng.random() < min(share, LEAK_MAX)]
        return " ".join(out) or None

    def _style(self, play_id: str) -> float:
        """Goût du coordinateur pour ce jeu (philosophie : run_pass, tempo, agressivité, trick plays) : multiplicateur du poids du jeu."""
        return SCH.philosophy_weight(self.oc, play_id)

    def call(self, s: State, tend: Tendencies, opp_name: str, opp_dc: Coach, side_strength: Dict[str, float]) -> OffCall:
        rng = self.rng
        known, taste = self._memo("known", self.know, self.oc.play_calling), self._memo("taste", self.oc, self.scheme)
        know_of = lambda pid: known[pid] if pid in known else self._known(pid)      # noqa: E731
        taste_of = lambda table, pid: taste[(table, pid)] if (table, pid) in taste else self._taste(table, pid)      # noqa: E731
        design = self.book.get("design") or {}
        own_rate = design.get("pass_by", {}).get(self.sit)          # sa part de passes à ce moment du match, s'il l'a réglée
        p_pass = (own_rate / 100.0 if own_rate is not None and not s.mode() else situation_pass_prob(s, self.oc.run_pass)) - getattr(self, "weather_passing", 0.0)
        kind = "pass" if rng.random() < p_pass else "run"
        forced = self._own_habit(s)
        if design.get("mode") == "scratch" and not design["formations"]:      # tout se joue dans ses dessins
            forced = None
        if forced:
            kind = "run" if forced in RUN_PLAYS else "pass"
        table = dict(OFF_PERSONNEL_PASS if kind == "pass" else OFF_PERSONNEL_RUN)
        if kind == "run" and s.distance <= 2:
            table.update({"22": .22, "13": .10, "21": .26, "12": .26, "11": .12, "10": 0.0, "20": 0.02, **HEAVY_SHORT})
        mode = s.mode()
        if kind == "run" and mode == "milk":
            table.update({"11": .24, "12": .27, "21": .27, "22": .12, "13": .05, "10": 0.0, "20": 0.01, "12j": .02, "21j": .02, "22j": .015, "12t": .02, "22t": .01})
        if kind == "pass" and (s.distance >= 8 or (mode == "hurry" and s.clock < 150)):
            table.update({"11": .50, "10": .34, "12": .06, "21": .02, "22": 0.0, "13": 0.0, "12j": 0.0, "21j": 0.0, "22j": 0.0, "12t": 0.0, "22t": 0.0})
        for code, m in self.scheme.get("personnel", {}).items():          # le schéma a ses personnels favoris
            if code in table:
                table[code] *= m
        for code in HEAVY_PERSONNEL:                                        # six linemen : seulement dans le playbook de la philosophie (Erhardt-Perkins, Power Run) ; les autres doivent le créer
            if code in table and code not in self.scheme.get("personnel", {}):
                del table[code]
        if design.get("mode") == "scratch" and design["formations"]:      # seulement les personnels qui vont dans ses formations
            for code in table:
                if not any(formation_allowed(f, code, kind) and canonical_formation(f, code) in design["formations"] for f in FORMATIONS):
                    table[code] *= 1e-6
        personnel = _weighted(rng, table)
        formation = self._formation(kind, s, personnel)
        pc = self.oc.play_calling
        if kind == "run":
            drawn = self._own_play(s, {}, "run") if design and not forced else None
            if drawn is not None:
                return OffCall(drawn.personnel, "run", drawn.play, None, drawn.snap, drawn.motion, custom=drawn)
            weights = {pid: (0.30 if pid == "inside_center" else 0.17 if pid.startswith("inside") else 0.18) for pid in ("inside_left", "inside_center", "inside_right", "outside_left", "outside_right")}
            weights.update({"draw": 0.05 + (0.08 if s.down >= 2 and 4 <= s.distance <= 8 else 0.0), "counter_left": 0.05, "counter_right": 0.05,
                            "qb_sneak": 0.9 if s.distance <= 1 else 0.0,
                            "power_left": 0.07, "power_right": 0.07, "toss_left": 0.04, "toss_right": 0.04,
                            "read_option_left": 0.04, "read_option_right": 0.04, "reverse": 0.015,
                            "dive": 0.06, "trap_left": 0.03, "trap_right": 0.03, "iso_left": 0.05, "iso_right": 0.05,
                            "stretch_left": 0.05, "stretch_right": 0.05, "buck_left": 0.03, "buck_right": 0.03,
                            "triple_option_left": 0.03, "triple_option_right": 0.03, "qb_power_left": 0.03, "qb_power_right": 0.03,
                            "jet_sweep_left": 0.02, "jet_sweep_right": 0.02,
                            "speed_option_left": 0.02, "speed_option_right": 0.02, "counter_read_left": 0.02, "counter_read_right": 0.02,
                            "power_read_left": 0.03, "power_read_right": 0.03, "qb_draw": 0.03 if s.distance > 3 else 0.0,
                            "rpo_bubble_left": 0.03, "rpo_bubble_right": 0.03, "rpo_slant_left": 0.03, "rpo_slant_right": 0.03,
                            "rpo_stick_left": 0.03, "rpo_stick_right": 0.03,
                            "zone_slice_left": 0.04, "zone_slice_right": 0.04, "lead_stretch_left": 0.03, "lead_stretch_right": 0.03,
                            "duo_left": 0.05, "duo_right": 0.05, "crack_toss_left": 0.03, "crack_toss_right": 0.03, "pin_pull_left": 0.03, "pin_pull_right": 0.03,
                            "wham_left": 0.03, "wham_right": 0.03, "gt_counter_left": 0.03, "gt_counter_right": 0.03, "power_1b_left": 0.04, "power_1b_right": 0.04,
                            "counter_lead_left": 0.03, "counter_lead_right": 0.03,
                            "inside_veer_left": 0.02, "inside_veer_right": 0.02, "midline_left": 0.015, "midline_right": 0.015, "load_option_left": 0.015, "load_option_right": 0.015,
                            "rpo_glance_left": 0.03, "rpo_glance_right": 0.03, "rpo_pop_left": 0.03, "rpo_pop_right": 0.03})
            if OFF_PERSONNEL[personnel].wr < 2:                                       # RPO : demande au moins deux receveurs pour la passe rapide
                for pid in weights:
                    if RUN_PLAYS[pid].rpo:
                        weights[pid] = 0.0
            if OFF_PERSONNEL[personnel].rb < 2:                                       # iso, stretch avec fullback : demandent un fullback
                for pid in ("iso_left", "iso_right", "lead_stretch_left", "lead_stretch_right", "counter_lead_left", "counter_lead_right"):
                    weights[pid] = 0.0
            if s.distance <= 3:
                for pid in weights:
                    if pid != "qb_sneak":
                        weights[pid] *= 1.5 if RUN_PLAYS[pid].gap == "inside" else 0.5
                weights["draw"] *= 0.3
            for pid in weights:
                weights[pid] *= taste_of("runs", pid) * situation_mult("run", pid, s) * self._plan_mult(pid) * know_of(pid) * self._nh_mult(pid)
                if pid.endswith("_right"):                                  # un jeu côté faible (« _right ») : les attaques courent surtout vers le côté fort
                    weights[pid] *= WEAK_SIDE_SHARE
                if pid != "qb_sneak":                                       # un bon coordinateur cible le côté fort de sa ligne
                    weights[pid] *= math.exp(0.05 * (pc - 50) / 50 * side_strength.get(RUN_PLAYS[pid].side, 0.0))
            play = forced or _weighted(rng, weights)
            form = canonical_formation(self._play_formation(play, personnel, "run", formation), personnel)
            return OffCall(personnel, "run", play, None, form, self._motion("run", personnel, form, s, tend, opp_name, opp_dc))
        own = None if forced else self._own_play(s, expected_coverage(tend, opp_name, opp_dc, clip((self.oc.gameplanning - 40.0) / 50.0, 0.0, 1.0)) if self.book.get("own") else {})
        if own is not None:
            return OffCall(own.personnel, "pass", own.play, None, own.snap, own.motion, custom=own)
        # passe : profondeur selon la distance et la philosophie, puis concept, puis tag
        deep_bias = (self.oc.pass_depth - 50) / 100
        weights = {"short": PASS_DEPTHS["short"] - DEPTH_TASTE * deep_bias, "intermediate": PASS_DEPTHS["intermediate"], "deep": max(0.02, PASS_DEPTHS["deep"] + DEPTH_TASTE * deep_bias)}
        for d, m in distance_depths(s).items():
            weights[d] *= m
        if s.quarter in (2, 4) and s.clock < 40 and s.diff < 0:
            weights["deep"] *= 1.8
        if s.yard_line >= 80:                                         # peu de terrain derrière la défense
            weights["deep"] *= 0.35 if s.yard_line < 95 else 0.1
        elif s.yard_line <= 10:
            weights["deep"] *= 0.6
        lean = dict.fromkeys(weights, 1.0)
        if self.plan and self.plan.offense:                      # le plan de match oriente d'abord la profondeur des passes
            gain = self.scheme.get("plan_adapt", 0.4) * self.plan.quality_off
            for d in weights:
                if f"pass_{d}" in self.plan.offense:
                    lean[d] *= 1.0 + gain * self.plan.w(f"pass_{d}")
        if self.know:                                                 # la profondeur suit aussi ce que l'attaque sait jouer (ses concepts les mieux connus)
            for d in weights:
                memo = self._memo("depth", self.know, self.oc.play_calling, len(PASS_CONCEPTS))
                if d not in memo:
                    ms = sorted((know_of(c.id) for c in PASS_CONCEPTS.values() if c.depth == d), reverse=True)[:DEPTH_BEST]
                    memo[d] = sum(ms) / len(ms) if ms else 1.0
                lean[d] *= memo[d]
        usual = sum(weights[d] * lean[d] for d in weights) / sum(weights.values())          # plan et maîtrise ne se multiplient pas sans fin : une équipe taillée pour le long lance long une passe sur quatre, pas une sur deux
        for d in weights:
            weights[d] *= clip(lean[d] / usual, *DEPTH_LEAN)
        if design.get("mode") == "scratch" and design["concepts"]:       # aucune passe de cette profondeur dans son livre : il ne la cherche pas
            have = {PASS_CONCEPTS[c].depth for c in design["concepts"]}
            for d in weights:
                if d not in have:
                    weights[d] *= 1e-6
        depth = _weighted(rng, weights)
        exp_cov = expected_coverage(tend, opp_name, opp_dc, clip((self.oc.gameplanning - 40.0) / 50.0, 0.0, 1.0))
        man_rate, n = tend.man_rate(opp_name)
        man_expect = (man_rate * n + 0.30 + 0.45 * opp_dc.man_zone / 100 * 3) / (n + 3) if n else 0.30 + 0.45 * opp_dc.man_zone / 100
        blitz_obs, nb = tend.blitz_rate(opp_name, s.down)
        blitz_exp = (blitz_obs * nb + 0.2 + 0.3 * opp_dc.blitz / 100 * 3) / (nb + 3) if nb else 0.2 + 0.3 * opp_dc.blitz / 100
        concepts = [c for c in PASS_CONCEPTS.values() if c.depth == depth and (c.id != "bubble_screen" or sum(map(int, personnel[:2])) <= 2)]          # une bulle sans troisième receveur n'a personne devant elle
        if self.nh_package is not None:                              # sans huddle : seulement le paquet (les passes génériques y sont toujours)
            concepts = [c for c in concepts if c.id in self.nh_package] or concepts
        if rng.random() < clip(0.15 + 0.6 * (pc - 40) / 60 + self.scheme.get("tailor", 0.0), 0.1, 0.9):      # reconnaît la faille probable de la défense
            def expected_fit(c):
                fit = sum(clip(c.fit.get(cid, 0.0), -FIT_CAP, FIT_CAP) * exp_cov.get(cid, 0.0) for cid in COVERAGES) * FIT_WEIGHT
                return fit + FIT_WEIGHT * clip(c.fit_blitz, -FIT_CAP, FIT_CAP) * blitz_exp + TASTE_PULL * math.log(taste_of("concepts", c.id) * SCREEN_TASTE.get(c.id, 1.0) * (0.2 if c.trick else 1.0)
                                                                    * situation_mult("pass", c.id, s) * self._plan_mult(c.id) * know_of(c.id) * self._nh_mult(c.id))
            concept = max(concepts, key=lambda c: expected_fit(c) - STALE * math.log(1.0 + self.called.get(c.id, 0)) + COUNTER * self._set_up(c.id) + rng.gauss(0, CALL_NOISE))
        else:
            cw = [taste_of("concepts", c.id) * (0.35 if c.play_action else 1.0) * (SCREEN_TASTE.get(c.id, 1.0))
                  * (0.2 if c.trick else 1.0) * situation_mult("pass", c.id, s) * self._plan_mult(c.id) * know_of(c.id) * self._nh_mult(c.id) / (1.0 + 0.6 * self.called.get(c.id, 0)) for c in concepts]
            concept = rng.choices(concepts, cw)[0]
        if forced:
            concept, depth = PASS_CONCEPTS[forced], PASS_CONCEPTS[forced].depth
        self.called[concept.id] = self.called.get(concept.id, 0) + 1
        if design.get("mode") == "scratch":
            formation = self._play_formation(concept.id, personnel, "pass", formation)
        elif concept.play_action and formation == "empty":             # pas de fausse remise sans back dans le champ arrière
            formation = "under_center" if formation_allowed("under_center", personnel, "pass") else "shotgun"
        elif concept.play_action and formation in ("shotgun", "trips", "bunch") and rng.random() < 0.3:
            formation = "under_center"
        else:
            formation = self._play_formation(concept.id, personnel, "pass", formation)
        tag = None
        if rng.random() < clip(0.10 + 0.5 * (pc - 50) / 50 + 0.12 * (self.oc.gameplanning - 60) / 40 + 0.5 * self.scheme.get("tailor", 0.0), 0.0, 0.7):
            if blitz_exp > 0.33 and rng.random() < 0.6:
                tag = "blitz_beater"                                   # on s'attend au blitz : protection renforcée
        form = canonical_formation(formation, personnel)
        motion = self._motion("pass", personnel, form, s, tend, opp_name, opp_dc)
        return OffCall(personnel, "pass", concept.id, tag, form, motion, leak=self._leak(concept, personnel, tag, man_expect, blitz_exp, tend.dogs[opp_name]))


PRESS_TRUST = 0.012          # chance de presser en plus par point de force et de couverture homme de ses corners au-dessus de la ligue


class DefenseAI:
    def __init__(self, dc: Coach, hc: Coach, rng):
        self.dc, self.hc, self.rng = dc, hc, rng
        self.book = CB.of("def", dc)
        self.scheme = CB.defense(dc, self.book)
        self.sit = None
        self.press_corners = 0.0               # ce que valent ses corners à la presse, par rapport à la ligue (posé par le match)
        self.know = None                       # clé de maîtrise (« front:... », « cov:... », « blitz:... ») -> maîtrise moyenne des défenseurs concernés

    def hide(self, share: float):
        self.book = CB.veil(self.book, share)
        self.scheme = CB.defense(self.dc, self.book)

    def _known(self, key: str) -> float:
        return mastery_mult(self.dc.play_calling, self.know(key), MASTERY_NEUTRAL_DEF) if self.know else 1.0

    def estimate_pass(self, s: State, off_personnel: str, tend: Tendencies, opp_name: str, opp_oc: Coach) -> float:
        """Probabilité de passe estimée : situation + personnel vu + tendances adverses. Le jeu réel n'est jamais lu."""
        p = situation_pass_prob(s, opp_oc.run_pass * 0.5 + 25)                     # connaissance partielle de la philosophie adverse
        odds = p / (1 - p) * PASS_LIKELIHOOD.get(off_personnel, 1.0) ** 0.8
        p = odds / (1 + odds)
        obs, n = tend.pass_rate(opp_name, s.bucket())
        p = (p * 8 + obs * n) / (8 + n)
        mode = s.mode()
        if mode:                                                                   # 2-minute / 5-minute offense : ce que cette attaque y a déjà montré
            sp, sn, _ = tend.special_view(opp_name, "two_minute" if mode == "hurry" else "five_minute")
            if sn >= SPECIAL_MIN_PLAYS:
                w = SPECIAL_PASS_WEIGHT * sn / (sn + 10.0) * (0.5 + 0.5 * clip((self.dc.gameplanning - 40.0) / 50.0, 0.0, 1.0))
                p = (1.0 - w) * p + w * sp
        sd = clip(0.20 - 0.0016 * (self.dc.gameplanning - 40), 0.04, 0.22)
        return clip(p + self.rng.gauss(0, sd), 0.03, 0.97)

    def call(self, s: State, off_personnel: str, tend: Tendencies, opp_name: str, opp_oc: Coach) -> DefCall:
        rng, scheme = self.rng, self.scheme
        habit_call = next((h["play"] for h in self.book.get("habits", ()) if h["when"] == self.sit and rng.random() < h["p"]), None)
        p_pass = self.estimate_pass(s, off_personnel, tend, opp_name, opp_oc)
        third = s.down >= 3 and s.distance >= THIRD_FOCUS_FROM          # 3e / 4e essai à jouer : la défense se prépare d'abord à la passe
        if third:
            p_pass += THIRD_PASS_SHIFT * (1.0 - p_pass)
        # personnel
        if off_personnel in ("10", "20"):
            pers = "dime" if (p_pass > 0.75 and s.distance >= 6 and rng.random() < 0.6) else "nickel"
        elif off_personnel == "11":
            if rng.random() < clip(0.35 + 0.8 * (p_pass - 0.4), 0.2, 0.9) * scheme.get("personnel", {}).get("nickel", 1.0) ** 0.5:
                pers = "nickel"
            else:
                pers = None
        else:
            pers = None
        if pers is None:                                                  # front de base : 4-3 ou 3-4 selon le schéma
            m = scheme.get("personnel", {})
            pref34 = 0.45 * m.get("3-4", 1.0) * (1.4 if self.dc.blitz > 55 else 1.0)
            pers = "3-4" if rng.random() < pref34 / (pref34 + m.get("4-3", 1.0)) else "4-3"
        if p_pass > 0.85 and s.distance >= 8 and pers == "nickel" and rng.random() < 0.35 * scheme.get("personnel", {}).get("dime", 1.0) ** 0.5:
            pers = "dime"
        # front d'abord (la liste de fronts de la défense, choisie selon la situation), puis la tactique : couverture et blitz compatibles avec ce front
        front = self._choose_front(pers, s, p_pass, scheme)
        # couverture : famille (man / zone) d'après la philosophie et la situation, puis couverture selon le schéma et le front
        man = clip(0.04 + 0.32 * self.dc.man_zone / 100 + (0.10 if s.distance <= 3 else 0.0) + (0.08 if s.yard_line >= 90 else 0.0), 0.03, 0.75)
        within_man = {"cover_1": 0.66, "two_man": 0.18, "man": 0.16 if p_pass > 0.5 else 0.04}
        zone = {"cover_3": 0.38, "cover_2": 0.26, "cover_4": 0.22, "cover_6": 0.14}
        if s.distance >= 9 or (s.quarter == 4 and s.diff > 0 and s.clock < 300):
            zone.update({"cover_4": 0.40, "cover_3": 0.32, "cover_2": 0.12, "cover_6": 0.16})
        if s.yard_line >= 90:
            zone.update({"cover_2": 0.30, "cover_3": 0.40, "cover_4": 0.14, "cover_6": 0.16})
        table = {}
        for cid, w in within_man.items():
            table[cid] = man * w * scheme.get("coverage", {}).get(cid, 1.0) * SCH.front_coverage(front, cid)
        for cid, w in zone.items():
            table[cid] = (1 - man) * w * scheme.get("coverage", {}).get(cid, 1.0) * SCH.front_coverage(front, cid)
        for cid in table:
            table[cid] *= self._known(f"cov:{cid}")
        for cid in ("cover_1", "cover_3", "man"):                    # course attendue : un seul safety derrière, l'autre descend dans la boîte (la passe après feinte de course devient plus dangereuse)
            table[cid] *= math.exp(RUN_LEAN_BOX * self._run_lean(p_pass))
        depth_shares, n_seen = tend.depth_shares(opp_name)           # le coordinateur voit où l'attaque lance : il choisit les couvertures qui défendent ces profondeurs
        if n_seen:
            conf = n_seen / (n_seen + 12.0) * (0.4 + 0.6 * clip((self.dc.gameplanning - 40.0) / 60.0, 0.0, 1.0))
            for cid in table:
                table[cid] *= math.exp(DEPTH_ADAPT * conf * depth_fit(COVERAGES[cid], depth_shares))
        if habit_call in table:                                      # son habitude à ce moment du match
            table[habit_call] *= 12.0
        cov = _weighted(rng, table)
        press = COVERAGES[cov].family == "man" and rng.random() < clip(0.12 + 0.35 * self.dc.man_zone / 100 + scheme.get("press", 0.0) * 0.6 + PRESS_TRUST * self.press_corners, 0.0, 0.9)
        # blitz
        p_blitz = clip((0.08 + 0.30 * self.dc.blitz / 100 + (0.08 if s.down == 3 else 0.0) + (0.05 if cov in ("man", "cover_1", "two_man") else 0.0)
                        + 0.30 * max(0.0, p_pass - 0.65) / 0.32)             # une passe quasi certaine (attaque qui ne court plus) : on envoie la pression
                       * scheme.get("blitz", 1.0), 0.02, 0.7)
        blitz = "none"
        if habit_call == "blitz" or rng.random() < p_blitz:
            blitz = self._choose_blitz(front, cov, scheme)
        # tags : plus un coordinateur est fort, plus il ose parier
        tags: Tuple[Optional[str], Optional[str]] = (None, None)
        habit, share, n_detail = self._habit(tend, opp_name)
        mode = s.mode()
        if mode:                                                                   # le jeu qu'elle appelle le plus dans cette situation devient son « habitude »
            sit = "two_minute" if mode == "hurry" else "five_minute"
            top, n_top = tend.special_top(opp_name, sit)
            _, sn, pred = tend.special_view(opp_name, sit)
            if top and sn >= SPECIAL_MIN_PLAYS and pred > 0:
                spam_s = pred * sn / (sn + 6.0)
                if spam_s > 0.0:
                    d = PASS_CONCEPTS[top].depth if top in PASS_CONCEPTS else (RUN_PLAYS[top].gap if top in RUN_PLAYS else None)
                    if d and spam_s > share * n_detail / (n_detail + 6.0):
                        habit, share, n_detail = d, SPAM_FROM + (1.0 - SPAM_FROM) * spam_s, max(n_detail, sn)
        spam = clip((share - SPAM_FROM) / (1.0 - SPAM_FROM), 0.0, 1.0) * n_detail / (n_detail + 6.0) if habit else 0.0     # l'attaque répète le même type de jeu
        p_tag = clip(0.10 + 0.5 * (self.dc.gameplanning - 40) / 60, 0.0, 0.55)
        p_tag = max(p_tag, spam * (0.55 + 0.4 * clip((self.dc.gameplanning - 40) / 60, 0.0, 1.0)))     # elle finit par la lire : plus elle répète, plus la défense mise dessus
        if habit and rng.random() < p_tag and rng.random() < 0.35 + 0.6 * spam:
            tags = ("pass" if habit in DEPTHS else "run", habit)
        elif rng.random() < p_tag:
            clear = abs(p_pass - 0.5) > 0.2
            tag1 = "pass" if p_pass > 0.5 else "run"
            tag2 = None
            if clear and rng.random() < 0.45:
                if tag1 == "run":
                    tag2 = "inside" if rng.random() < 0.6 else "outside"
                else:
                    tag2 = "deep" if s.distance >= 12 else "short" if s.distance <= 4 else "intermediate"
            tags = (tag1, tag2)
        show = rng.random() < SHOW.call_rate(blitz != "none", self.dc, scheme, p_pass, tend.shows["own"])
        return DefCall(pers, cov, blitz, tags, press, p_pass, front, show)

    @staticmethod
    def _habit(tend: "Tendencies", opp_name: str):
        """(détail le plus répété, sa part, nombre de jeux vus) si l'attaque abuse d'un type de jeu ; sinon (None, 0, n)."""
        shares, n = tend.detail_shares(opp_name)
        if n < SPAM_MIN_PLAYS or not shares:
            return None, 0.0, n
        top = max(shares, key=shares.get)
        return (top, shares[top], n) if shares[top] >= SPAM_FROM else (None, 0.0, n)

    @staticmethod
    def _run_lean(p_pass: float) -> float:
        """À quel point la course est attendue (personnel lourd, situation, habitudes) : 0 si c'est équilibré ou plutôt la passe, 1 si la course est certaine."""
        return clip(2.0 * (0.5 - p_pass), 0.0, 1.0)

    def _choose_front(self, personnel: str, s: State, p_pass: float, scheme: dict) -> str:
        """Front : pris dans la liste de la défense (poids du schéma), légal avec le package ; la situation le pousse vers les fronts de course
        (ligne de but, yards courts, course attendue) ou de rush (passe attendue)."""
        table = {}
        for f, w in SCH.defense_fronts(scheme).items():
            if not front_allowed(f, personnel):
                continue
            d = DEF_FRONTS[f]
            situ = math.exp(0.45 * ((1.0 - p_pass) * d.run + p_pass * d.rush) + RUN_LEAN_FRONT * self._run_lean(p_pass) * (d.run - d.rush))
            if f == "goal_line":
                situ = 4.0 if (s.yard_line >= 95 and s.distance <= 3) else 0.05 if s.yard_line < 95 or s.distance > 3 else 1.0
            table[f] = w * situ * self._known(f"front:{f}")
        return _weighted(self.rng, table) if table else "base"

    def _choose_blitz(self, front: str, coverage: str, scheme: dict) -> str:
        """Type de blitz une fois le front et la couverture connus : dog et blitz de corner derrière une individuelle, fire zone derrière une zone,
        double A-gap et cross depuis les fronts qui les cachent ; la défense a ses blitzes favoris (« blitz_types »)."""
        man = COVERAGES[coverage].family == "man"
        base = {"lb": .22, "db": .06, "zone": .26, "dog": .12, "double_a": .06, "corner": .07, "safety": .06, "cross": .06, "all_out": .08 if coverage == "man" else 0.0, "green_dog": .14 if man else 0.0}
        compat = {"zone": 0.25 if man else 1.6, "dog": 2.2 if man else 0.2, "corner": 1.6 if man else 0.5, "safety": 1.2 if man else 0.9}
        table = {b: w * compat.get(b, 1.0) * SCH.blitz_fronts(b).get(front, 1.0) * scheme.get("blitz_types", {}).get(b, 1.0) * self._known(f"blitz:{b}") for b, w in base.items()}
        return _weighted(self.rng, table)


def fourth_down_choice(s: State, hc: Coach, fg_probability: float, fg_distance: int) -> str:
    """« go », « fg » ou « punt » selon la situation et l'agressivité du head coach."""
    agg = hc.aggressiveness
    left = s.clock                                                       # temps restant dans le match (seul le 4e quart compte ici)
    desperate = s.quarter == 4 and s.diff < 0 and (left < 240 or (s.diff <= -9 and left < 420))
    if s.quarter >= 5 and s.diff < 0:                                     # prolongation, menée : dégager revient à perdre
        return "fg" if s.diff >= -3 and fg_probability >= 0.45 else "go"
    if chew_clock(s.quarter, s.clock, s.diff, s.yard_line) and (left <= 40 or fg_probability >= 0.75) and fg_probability >= 0.3:
        return "fg"                                                       # le field goal donne la victoire : même à 1 yard du but, on le prend
    if desperate and s.diff <= -4:
        return "go" if s.distance <= 12 or fg_probability < 0.3 else "fg"
    if s.quarter == 4 and s.diff == -3 and left < 120 and fg_probability > 0.3:
        return "fg"
    to_goal = 100 - s.yard_line
    if s.distance <= 2 and (s.yard_line >= 45 and agg >= 40 or s.yard_line >= 60 and agg >= 25):
        return "go"
    if s.distance <= 1 and s.yard_line >= 30 and agg >= 55:
        return "go"
    if s.distance <= 4 and s.yard_line >= 55 and agg >= 75:
        return "go"
    if fg_distance <= 56 and fg_probability >= 0.5:
        return "fg"
    if s.quarter == 4 and -3 <= s.diff < 0 and (left < 120 or (left < 240 and (s.distance <= 5 or s.yard_line >= 50))):
        return "go"                                                       # menée d'un field goal en fin de match, hors de portée : on ne rend pas le ballon
    return "go" if (to_goal <= 3 and fg_probability < 0.5) else "punt"


FG_LAST_PLAY = 8                 # secondes : en dessous, un jeu de plus peut faire sonner la fin sans avoir botté
FG_NO_TIMEOUT = 24               # ... sans temps mort : un jeu arrêté dans le terrain laisse filer l'horloge


def kick_before_fourth(s: State, timeouts: int, fg_probability: float, fg_distance: int) -> bool:
    """
    Field goal dès la 1re, 2e ou 3e tentative quand il ne reste plus le temps de rejouer : fin de la 1re mi-temps, ou fin de match quand trois points égalisent ou font gagner.
    Au-delà d'une chance sur cinq (dernière action) ou deux (encore quelques secondes), on préfère jouer.
    """
    if s.down >= 4 or s.quarter not in (2, 4, 5, 6, 7, 8) or s.clock > (FG_LAST_PLAY if timeouts > 0 else FG_NO_TIMEOUT):
        return False
    if s.quarter >= 4 and not -3 <= s.diff <= 0:
        return False
    return fg_distance <= 66 and fg_probability >= (0.2 if s.clock <= FG_LAST_PLAY else 0.5)


FIRST_ODDS = {1: 0.68, 2: 0.55, 3: 0.40, 4: 0.40}          # chance d'obtenir un 1er essai à 10 (essais 1 et 2) ou 7 yards (3 et 4) de distance


def field_value(yard: float) -> float:
    """Ce que vaut, en points, une 1re et 10 à `yard` yards de son en-but (environ −1 sur son 1, 2 au milieu, 5,5 devant l'en-but adverse)."""
    return -0.9 + 0.055 * yard + (0.02 * (yard - 80.0) if yard > 80.0 else 0.0)


SHORT_GAIN = {1: 8.0, 2: 7.0, 3: 6.0}          # yards pris quand le 1er essai ne vient pas


def _kick_value(yard: float) -> float:
    """4e essai : le meilleur du punt et du field goal."""
    to_goal = 100.0 - yard
    punt = -0.15 - field_value(clip(to_goal - 40.0, 10.0, 80.0))
    make = clip(1.25 - 0.0195 * (to_goal + 17.0) + 0.35, 0.0, 0.98)
    return max(punt, make * (3.0 - field_value(30.0)) - (1.0 - make) * field_value(min(80.0, to_goal + 7.0))) if to_goal <= 42 else punt


def down_value(down: int, distance: float, yard: float) -> float:
    """Valeur en points d'une situation : la chance de garder le ballon, sinon le coup de pied."""
    if yard >= 100.0:
        return 6.9
    if yard <= 0.0:
        return -2.0 - field_value(35.0)
    if down > 3:
        return _kick_value(yard)
    p = clip(FIRST_ODDS[down] + (0.035 if down < 3 else 0.05) * ((10.0 if down < 3 else 7.0) - distance), 0.12, 0.95)
    to_goal = 100.0 - yard
    gain = 6.9 if distance >= to_goal else field_value(min(99.0, yard + max(distance, 6.0)))
    return p * gain + (1.0 - p) * _kick_value(min(99.0, yard + min(distance - 1.0, SHORT_GAIN[down])))


def penalty_worth(situation: dict) -> float:
    """Valeur pour l'attaque d'une des deux suites d'une faute ({"touchdown"}, {"lost", "yard"} : ballon à l'adversaire, ou {"down", "distance", "yard"})."""
    if situation.get("touchdown"):
        return 6.9
    if situation.get("lost"):
        return -field_value(100.0 - situation["yard"])
    return down_value(situation["down"], situation["distance"], situation["yard"])


def two_point_choice(diff_after_td: int, quarter: int, clock: int, hc: Coach) -> bool:
    """Tableau simplifié : on tente deux points quand cela change le nombre de possessions nécessaires, tard dans le match."""
    late = quarter == 4 or (quarter == 3 and hc.aggressiveness > 70)
    if not late or (quarter == 4 and clock > 900):
        return False
    return diff_after_td in (-2, -5, -10, 5) or (diff_after_td == -1 and hc.aggressiveness > 60) or (diff_after_td == 1 and quarter == 4 and clock < 360)


RUNAWAY_YARDS, RUNAWAY_FIRSTS, RUNAWAY_AT = 60, 5, 75          # une série vraiment subie : cinq premiers essais, et l'adversaire à 25 yards de votre en-but


def staff_timeout(game, team: str) -> bool:
    """
    Head coach de l'équipe du joueur (coordinateur, délégation) : un temps mort pour casser une série adverse qui s'emballe. Seulement en 1re mi-temps (en 2e, les trois
    servent à la fin du match), avec trois temps morts en main, quand l'adversaire vient d'enchaîner RUNAWAY_FIRSTS premiers essais et RUNAWAY_YARDS yards et approche de votre en-but.
    """
    if game.offense == team or game.timeouts.get(team, 0) < 3 or game.quarter > 2 or game.yard < RUNAWAY_AT:
        return False
    yards = firsts = 0
    for e in reversed(game.events):
        if e.type in ("timeout", "injury"):
            continue
        if e.type not in ("run", "pass", "sack") or e.situation.offense == team or e.turnover:
            break
        yards, firsts = yards + (e.yards or 0), firsts + bool(e.first_down)
    return yards >= RUNAWAY_YARDS and firsts >= RUNAWAY_FIRSTS and game.rng.random() < 0.3


def garbage_tier(quarter: int, clock: int, diff: int, now: int = 0) -> int:
    """
    Match plié : quelle garde faire jouer (0 titulaires, 1 deuxième, 2 troisième) selon l'écart et le temps restant ? `diff` : score de l'équipe moins celui de l'adversaire,
    `now` : garde déjà sur le terrain. L'équipe devant repose ses titulaires plus tôt que celle qui court après le score ; ils reviennent si l'écart fond d'un touchdown.
    """
    if quarter not in (3, 4):
        return 0
    left, lead = clock + 900 * (4 - quarter), abs(diff)
    steps = ((240, 17), (480, 22), (900, 28), (1200, 35)) if diff > 0 else ((120, 17), (300, 24), (600, 29), (900, 36))
    need = next((n for limit, n in steps if left <= limit), None)
    if need is None:
        return 0
    if lead < (need - 7 if now else need):
        return 0
    return 2 if lead >= (30 if now == 2 else 35) and left <= 420 else 1


TIMEOUT_RUNOFF, TIMEOUT_HURRY = 27, 13          # secondes que l'action a fait couler pour qu'un temps mort en vaille la peine ; en attaque pressée, elle en perd moins


def timeout_choice(quarter: int, clock: int, diff: int, on_offense: bool, yard_line: int, timeouts: int, runoff: int, aggressiveness: float, rng) -> bool:
    """
    Faut-il appeler un temps mort juste après une action qui a fait tourner l'horloge ? `diff` : score de l'équipe qui décide moins celui
    de l'adversaire. Les équipes ne s'en servent qu'en fin de mi-temps / de match : pour arrêter l'horloge quand elles ont besoin de temps,
    ou pour garder une fenêtre de jeu à la mi-temps quand le score est serré.
    """
    late = quarter == 4 and diff < 0 and on_offense         # menée avec le ballon : même en 2-minute drill (14 à 24 secondes entre deux snaps), un temps mort en rend une dizaine
    if timeouts <= 0 or runoff < (TIMEOUT_HURRY if late else TIMEOUT_RUNOFF) or clock <= 0:
        return False
    if quarter == 4:
        if diff < 0:                                        # menée : la défense arrête l'horloge dans les 3 dernières minutes (4 s'il faut deux possessions),
            window = 120 if on_offense else 165 if diff >= -8 else 220     # l'attaque garde les siens pour la toute fin
        elif not on_offense and chew_clock(4, clock, -diff, 100 - yard_line):          # devant d'un ou deux points (ou à égalité), l'adversaire fait couler l'horloge à portée de field goal : garder du temps pour répondre
            window = 150
        else:
            window = 100 if diff == 0 else 0                # à égalité en fin de match : on préserve le dernier tir
    elif quarter == 2:
        window = 110 if diff <= 3 else 0
        if not on_offense and diff >= -3:
            window = 100
    else:
        return False
    if clock > window:
        return False
    p = 0.55 + 0.004 * (aggressiveness - 50)
    if clock <= 60 or (quarter == 4 and diff < 0 and clock <= 180):
        p += 0.35
    if quarter == 2 and on_offense and yard_line < 30:
        p -= 0.30                                          # trop loin du but : on laisse tourner
    return rng.random() < clip(p, 0.0, 0.97)
