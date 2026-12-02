"""
Vocabulaire tactique. Tout est dans des registres (dicts) : ajouter un concept de passe, une couverture ou un blitz = ajouter une entrée.
Les valeurs d'adéquation sont en « points de notes » : elles s'ajoutent aux écarts de niveau entre joueurs (échelle ~0-100).
"""
from dataclasses import dataclass, field
from typing import Dict, Optional, Tuple

# ----------------------------------------------------------------------------- personnels
@dataclass(frozen=True)
class OffPersonnel:
    code: str            # « 11 » = 1 RB, 1 TE (donc 3 WR)
    rb: int
    te: int

    @property
    def wr(self):
        return 5 - self.rb - self.te


OFF_PERSONNEL: Dict[str, OffPersonnel] = {c: OffPersonnel(c, int(c[0]), int(c[1])) for c in ("10", "11", "12", "13", "20", "21", "22")}


@dataclass(frozen=True)
class DefPersonnel:
    id: str
    dl: int
    lb: int
    cb: int
    s: int


DEF_PERSONNEL: Dict[str, DefPersonnel] = {
    "4-3": DefPersonnel("4-3", 4, 3, 2, 2), "3-4": DefPersonnel("3-4", 3, 4, 2, 2),
    "nickel": DefPersonnel("nickel", 4, 2, 3, 2), "dime": DefPersonnel("dime", 4, 1, 4, 2),
}

# ----------------------------------------------------------------------------- jeux de course
@dataclass(frozen=True)
class RunPlay:
    id: str
    name: str
    gap: str             # inside / outside
    side: str            # left / center / right
    fit: Dict[str, float] = field(default_factory=dict)      # points pour l'attaque selon le personnel défensif vu (« blitz » : si la défense blitze)
    carrier: str = "RB"  # « QB » : le quarterback porte le ballon
    max_yards: int = 0   # plafond de gain (0 = aucun) : le sneak ne donne que quelques yards
    bonus: float = 0.0   # points d'exécution propres au jeu


RUN_PLAYS: Dict[str, RunPlay] = {p.id: p for p in (
    RunPlay("inside_left", "Inside run gauche", "inside", "left"), RunPlay("inside_center", "Inside run centre", "inside", "center"),
    RunPlay("inside_right", "Inside run droite", "inside", "right"), RunPlay("outside_left", "Outside run gauche", "outside", "left"),
    RunPlay("outside_right", "Outside run droite", "outside", "right"),
    RunPlay("draw", "Draw", "inside", "center", {"dime": 4.0, "nickel": 2.0, "4-3": -1.0, "3-4": -2.0, "blitz": 3.0}),
    RunPlay("counter_left", "Counter gauche", "inside", "left", {"blitz": 2.5, "3-4": 1.0}),
    RunPlay("counter_right", "Counter droite", "inside", "right", {"blitz": 2.5, "3-4": 1.0}),
    RunPlay("qb_sneak", "QB sneak", "inside", "center", {}, "QB", 3, 4.0))}

# formation de l'attaque : ajustement des courses selon le jeu / le gap, et de la pression sur les passes
FORMATIONS: Dict[str, Dict] = {
    "under_center": {"label": "Sous le centre", "run": {"inside": 1.5, "outside": 0.5, "draw": -1.5}, "pressure": 0.8, "play_action": 2.0},
    "shotgun": {"label": "Shotgun", "run": {"inside": -1.0, "outside": 0.3, "draw": 1.5}, "pressure": -1.0, "play_action": 0.0},
    "pistol": {"label": "Pistol", "run": {"inside": 0.8, "outside": 0.8, "draw": 0.5}, "pressure": -0.5, "play_action": 1.0},
}

# ----------------------------------------------------------------------------- passes
DEPTHS = ("short", "intermediate", "deep")


@dataclass(frozen=True)
class PassConcept:
    id: str
    name: str
    depth: str
    reads: Tuple[Tuple[str, int], ...]                       # progression : (poste, rang parmi les joueurs sur le terrain)
    fit: Dict[str, float] = field(default_factory=dict)      # couverture -> points pour l'attaque (positif = favorable)
    yac: float = 0.0                                         # yards après la réception en plus (écrans)
    air_scale: float = 1.0                                   # part des yards en l'air (écran : très court)
    play_action: bool = False                                # fausse remise : profite de la menace de la course
    fit_blitz: float = 0.0                                   # points pour l'attaque quand la défense blitze


_R = lambda *r: tuple(r)  # noqa: E731
PASS_CONCEPTS: Dict[str, PassConcept] = {c.id: c for c in (
    # génériques (choisis quand on ne précise que la profondeur)
    PassConcept("short", "Passe courte", "short", _R(("WR", 1), ("TE", 0), ("RB", 0), ("WR", 0))),
    PassConcept("intermediate", "Passe intermédiaire", "intermediate", _R(("WR", 0), ("TE", 0), ("WR", 1), ("RB", 0))),
    PassConcept("deep", "Passe longue", "deep", _R(("WR", 0), ("WR", 1), ("WR", 2), ("TE", 0), ("RB", 0))),
    # concepts nommés
    PassConcept("slant", "Slant", "short", _R(("WR", 0), ("WR", 1), ("TE", 0), ("RB", 0)),
                {"cover_1": 4, "man": 6, "cover_2": -3, "cover_3": 1, "cover_4": 2}),
    PassConcept("mesh", "Mesh", "short", _R(("TE", 0), ("WR", 1), ("WR", 2), ("RB", 0)),
                {"cover_1": 5, "man": 7, "cover_2": -2, "cover_3": -4, "cover_4": -3}),
    PassConcept("curl", "Curl", "intermediate", _R(("WR", 0), ("WR", 1), ("TE", 0), ("RB", 0)),
                {"cover_1": -1, "man": -3, "cover_2": 1, "cover_3": 5, "cover_4": 0}),
    PassConcept("dig", "Dig", "intermediate", _R(("WR", 1), ("TE", 0), ("WR", 0), ("RB", 0)),
                {"cover_1": 2, "man": 1, "cover_2": 5, "cover_3": 1, "cover_4": -3}),
    PassConcept("post", "Post", "deep", _R(("WR", 0), ("WR", 1), ("TE", 0), ("RB", 0)),
                {"cover_1": 3, "man": 4, "cover_2": 6, "cover_3": -4, "cover_4": -5}),
    PassConcept("verticals", "Verticals", "deep", _R(("WR", 0), ("WR", 1), ("WR", 2), ("TE", 0), ("RB", 0)),
                {"cover_1": 1, "man": 2, "cover_2": 5, "cover_3": -3, "cover_4": -7}),
    PassConcept("screen", "Écran", "short", _R(("RB", 0), ("WR", 2), ("WR", 1), ("TE", 0)),
                {"cover_1": 1, "man": 2, "cover_2": 2, "cover_3": 3, "cover_4": 3}, yac=3.5, air_scale=0.3, fit_blitz=6.0),
    PassConcept("hitch", "Hitch", "short", _R(("WR", 0), ("WR", 1), ("TE", 0), ("RB", 0)),
                {"cover_1": 0, "man": -2, "cover_2": -1, "cover_3": 4, "cover_4": -1}),
    PassConcept("out", "Out", "intermediate", _R(("WR", 1), ("WR", 0), ("TE", 0), ("RB", 0)),
                {"cover_1": 2, "man": 3, "cover_2": -3, "cover_3": 2, "cover_4": 1}),
    PassConcept("flood", "Flood", "intermediate", _R(("WR", 0), ("TE", 0), ("RB", 0), ("WR", 1)),
                {"cover_1": -2, "man": -2, "cover_2": 3, "cover_3": 4, "cover_4": 0}),
    PassConcept("corner", "Corner", "deep", _R(("WR", 0), ("WR", 1), ("TE", 0)),
                {"cover_1": 2, "man": 3, "cover_2": 6, "cover_3": 1, "cover_4": -5}),
    PassConcept("pa_post", "Play action post", "deep", _R(("WR", 0), ("WR", 1), ("TE", 0), ("RB", 0)),
                {"cover_1": 3, "man": 4, "cover_2": 4, "cover_3": -1, "cover_4": -3}, play_action=True),
    PassConcept("pa_boot", "Play action boot", "intermediate", _R(("TE", 0), ("WR", 1), ("WR", 0), ("RB", 0)),
                {"cover_1": 0, "man": -1, "cover_2": 2, "cover_3": 3, "cover_4": 1}, play_action=True),
)}


def register_pass_concept(concept: PassConcept):
    PASS_CONCEPTS[concept.id] = concept


# ----------------------------------------------------------------------------- défense
@dataclass(frozen=True)
class Coverage:
    id: str
    name: str
    family: str                      # man / zone
    depth_strength: Dict[str, float]  # points en faveur de la défense, par profondeur de passe
    run_support: float               # part des safeties qui aident contre la course
    pressure: float = 0.0            # bonus de pression (couvertures agressives)


COVERAGES: Dict[str, Coverage] = {c.id: c for c in (
    Coverage("cover_1", "Cover 1", "man", {"short": 0, "intermediate": 0, "deep": 4}, 0.9),
    Coverage("cover_2", "Cover 2", "zone", {"short": 3, "intermediate": -3, "deep": -1}, 0.7),
    Coverage("cover_3", "Cover 3", "zone", {"short": -3, "intermediate": 1, "deep": 4}, 0.85),
    Coverage("cover_4", "Cover 4", "zone", {"short": -1, "intermediate": 3, "deep": 8}, 0.55),
    Coverage("man", "Man (Cover 0)", "man", {"short": 1, "intermediate": 0, "deep": -7}, 1.0, pressure=1.0),
    Coverage("cover_6", "Cover 6", "zone", {"short": 0, "intermediate": 2, "deep": 5}, 0.75),
    Coverage("two_man", "2-Man", "man", {"short": 4, "intermediate": -1, "deep": 5}, 0.7),
)}
PRESS_DEPTH = {"short": 3.0, "intermediate": 1.0, "deep": -4.0}      # press coverage (man) : gêne les routes courtes, expose derrière


@dataclass(frozen=True)
class Blitz:
    id: str
    name: str
    extra_rushers: int
    coverage_penalty: float          # points perdus en couverture (moins de défenseurs en retrait)


BLITZES: Dict[str, Blitz] = {b.id: b for b in (
    Blitz("none", "Aucun blitz", 0, 0.0), Blitz("lb", "Blitz de linebacker", 1, 3.0), Blitz("db", "Blitz de défensif", 1, 5.0),
    Blitz("zone", "Zone blitz", 1, 1.5), Blitz("all_out", "Tout le monde", 2, 8.0),
)}

# ----------------------------------------------------------------------------- tags (anti-défense)
OFFENSE_TAG_BONUS, OFFENSE_TAG_MALUS = 4.0, 3.0
DEFENSE_TAG1_BONUS, DEFENSE_TAG1_MALUS = 3.0, 3.0
DEFENSE_TAG2_BONUS, DEFENSE_TAG2_MALUS = 5.0, 6.0        # le 2e tag est plus risqué et plus rémunérateur
DEFENSE_TAGS1 = ("run", "pass")
DEFENSE_TAGS2 = {"run": ("inside", "outside"), "pass": DEPTHS}


OFFENSE_SPECIFIC_BONUS, OFFENSE_SPECIFIC_SAME_FAMILY, OFFENSE_SPECIFIC_MALUS = 6.0, 1.0, 3.0
OFFENSE_TAGS = ("man_beater", "zone_beater", "cover_1_beater", "cover_2_beater", "cover_3_beater", "cover_4_beater", "blitz_beater")
# blitz_beater : protection renforcée (RB / TE restent bloquer) -> moins de pression, surtout face au blitz, mais seulement 2 lectures
BLITZ_PROTECT_BONUS, BLITZ_PROTECT_VS_BLITZ = 7.0, 5.0
BLITZ_PROTECT_OPENNESS_COST = 2.0


def offense_tag_points(tag: Optional[str], coverage: Coverage) -> float:
    """
    « man_beater » / « zone_beater » (famille) : bonus si la défense joue cette famille, malus sinon.
    « cover_2_beater » / « cover_3_beater »... (zone précise) : bonus plus fort si c'est exactement cette couverture, petit bonus si c'est une
    autre zone, malus sinon. « blitz_beater » n'agit pas sur les receveurs (voir resolve_pass : protection).
    """
    if not tag or tag == "blitz_beater":
        return 0.0
    target = tag[:-len("_beater")] if tag.endswith("_beater") else tag
    if target in ("man", "zone"):
        return OFFENSE_TAG_BONUS if target == coverage.family else -OFFENSE_TAG_MALUS
    if target == coverage.id:
        return OFFENSE_SPECIFIC_BONUS
    covered = COVERAGES.get(target)
    if covered is not None and covered.family == coverage.family:
        return OFFENSE_SPECIFIC_SAME_FAMILY
    return -OFFENSE_SPECIFIC_MALUS


TRICK_RUN_GUESS_MALUS = 4.0      # défense qui devine « course » face à une play action : les linebackers mordent à fond
TRICK_PASS_GUESS_MALUS = 4.0     # défense qui devine « passe » face à un écran : la ligne défensive est piégée


def defense_tag_points(tags: Tuple[Optional[str], Optional[str]], play_type: str, detail: str, trick: Optional[str] = None) -> float:
    """
    tags = (tag1, tag2) : tag1 « run » / « pass », tag2 = précision (inside / outside, short / intermediate / deep).
    play_type : « run » / « pass » réellement joué ; detail : gap (inside/outside) ou profondeur de la passe.
    trick : « play_action » / « screen » si la passe jouée est un faux jeu ; malus supplémentaire quand la défense a deviné le piège à l'envers
    (course devinée contre une play action, passe devinée contre un écran) ; une passe classique ne coûte qu'un léger malus. Points pour la défense.
    """
    tag1, tag2 = tags if tags else (None, None)
    if not tag1:
        return 0.0
    if tag1 != play_type:
        extra = TRICK_RUN_GUESS_MALUS if trick == "play_action" and tag1 == "run" else 0.0
        return -DEFENSE_TAG1_MALUS * (2.0 if tag2 else 1.0) - extra     # un 2e tag sur la mauvaise famille aggrave l'erreur
    if trick == "screen" and tag1 == "pass":
        return -TRICK_PASS_GUESS_MALUS - (DEFENSE_TAG2_MALUS if tag2 else 0.0)
    points = DEFENSE_TAG1_BONUS
    if tag2:
        points += DEFENSE_TAG2_BONUS if tag2 == detail else -DEFENSE_TAG2_MALUS
    return points
