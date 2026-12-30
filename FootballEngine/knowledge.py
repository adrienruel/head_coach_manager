"""
Ce que le joueur sait et qui il est les jours de match (côté moteur, sans dépendance au reste du jeu) :

  - maîtrise du playbook : chaque joueur offensif a un niveau de maîtrise (0-100) de chaque jeu (courses et concepts de passe). Un jeu bien
    maîtrisé s'exécute mieux (points d'attributs en plus pendant l'action), un jeu mal connu moins bien. Les valeurs apprises sont dans
    Players/playbook_mastery.csv (écrites par Game/playbook_learning.py) ; sans ligne, la maîtrise par défaut dépend de l'expérience
    (concepts génériques vus en carrière) et de l'attribut learning.
  - attributs cachés (jamais affichés) : consistency (régularité d'un match à l'autre) et clutch (rendement dans les fins de match serrées).
    Valeurs stables tirées de l'identifiant du joueur (aucune donnée à migrer) ; Players/hidden_traits.csv peut les surcharger.
"""
import hashlib
import json
import os
import random
import time
from functools import lru_cache
from typing import Dict, Optional, Tuple

import numpy as np
import pandas as pd

from FootballEngine import assignments as AS

MASTERY_PATH = "Players/playbook_mastery.csv"
TRAITS_PATH = "Players/hidden_traits.csv"
OFFENSE_POSITIONS = ("QB", "RB", "FB", "WR", "TE", "OL")
DEFENSE_POSITIONS = ("DL", "LB", "CB", "S")

# --- modules coupés dans cette partie (versions Light et Custom, Game/versions.py) : écrits par le jeu, lus par le moteur ; sans fichier, tout est actif
MODULES_PATH = "Teams/modules.json"
PLAYBOOK, CHEMISTRY = "playbook_learning", "team_chemistry"
_OFF = {"key": None, "off": frozenset()}


def modules_off() -> frozenset:
    """Modules coupés, pour les 32 équipes : apprentissage du playbook, cohésion et moral."""
    path = os.path.abspath(MODULES_PATH)
    key = (path, os.stat(path).st_mtime_ns if os.path.exists(path) else 0)
    if _OFF["key"] != key:
        off = ()
        if key[1]:
            try:
                with open(path, encoding="utf-8") as f:
                    off = json.load(f).get("off", ())
            except (OSError, ValueError):
                off = ()
        _OFF.update(key=key, off=frozenset(off))
    return _OFF["off"]


def module_on(name: str) -> bool:
    return name not in modules_off()


# Sans apprentissage du playbook, chacun joue au niveau moyen de la ligue sur une saison (mesuré sur les jeux appelés aux semaines 4, 8 et 18 ; défense mesurée à 79, ramenée à 74 pour garder
# les yards par jeu). Sur 384 matchs, mêmes effectifs : 5,78 yards par jeu contre 5,75 avec le module, 24,3 points par équipe contre 25,2.
KNOWN_OFFENSE, KNOWN_DEFENSE = 55.0, 74.0
KNOWN = {"sit:": 57.0, "st:": 63.0, "nh:": 50.0, "motion:": 54.0}


class Known(dict):
    """Maîtrise d'un joueur quand le module est coupé : la même pour tous, quel que soit le jeu (y compris les vôtres)."""

    def __bool__(self):
        return True

    def level(self, key, position):
        for prefix, v in KNOWN.items():
            if key.startswith(prefix):
                return v
        return KNOWN_DEFENSE if position in DEFENSE_POSITIONS else KNOWN_OFFENSE

    def __deepcopy__(self, memo):
        return self


class _EveryoneKnows(dict):
    def __bool__(self):
        return True

    def get(self, pid, default=None):
        return EVERYONE


EVERYONE = Known()

# --- maîtrise du playbook
NEUTRAL = 66.0                # maîtrise « moyenne de la ligue » : aucun effet
NEUTRAL_OFFENSE = 55.0        # la même chose pour les jeux d'attaque : ils s'oublient dès qu'on les laisse, leur niveau moyen est plus bas et plus étalé
EXEC_SLOPE = 0.03             # points d'attributs par point de maîtrise
EXEC_MIN, EXEC_MAX = -1.4, 1.0
TECH_BASE, TECH_PER_YEAR = 28.0, 4.0      # techniques offensives (technique_default)


def default_mastery(exp: float, learning: float) -> float:
    """Maîtrise d'un jeu jamais travaillé (aucune ligne dans le fichier) : basse, un vétéran en sait un peu plus qu'un rookie (learning aide un peu).
    Ce qui compte vraiment s'apprend : camp, entraînements de la semaine, snaps."""
    return max(15.0, min(50.0, 30.0 + 1.5 * min(max(exp, 0.0), 8.0) + 0.2 * (learning - 70.0)))


def technique_default(exp: float, learning: float) -> float:
    """Niveau d'une technique offensive jamais travaillée ici : ce que la carrière a appris (rookie 28, vétéran de 8 ans 60, learning aide un peu)."""
    return max(15.0, min(85.0, TECH_BASE + TECH_PER_YEAR * min(max(exp, 0.0), 8.0) + 0.25 * (learning - 70.0)))


@lru_cache(maxsize=200_000)
def technique_talent(player_id: str, key: str) -> float:
    """Points forts et faibles propres au joueur sur chaque tracé (stables, tirés de son identifiant) : -14 à +14."""
    if not player_id or not key.startswith(AS.PREFIX + "route:"):
        return 0.0
    h = int(hashlib.sha1(f"route-{player_id}-{key}".encode()).hexdigest()[:12], 16)
    return max(-14.0, min(14.0, random.Random(h).gauss(0.0, 7.0)))


def unworked(exp: float, learning: float, position: str, key: str, player_id: str = "") -> float:
    """Maîtrise d'une clé sans ligne : 0 pour un jeu d'attaque (un poste qui a des techniques), le niveau de carrière pour une technique."""
    if key.startswith(("front:custom:", "blitz:custom:", "cov:custom:")):    # front, pression ou couverture créés par le joueur
        return 0.0
    if position in OFFENSE_POSITIONS:
        if AS.is_play(key):
            return 0.0
        if key.startswith(AS.PREFIX) and key != AS.MOTION_SKILL:
            return technique_default(exp, learning) + technique_talent(player_id, key)
    return default_mastery(exp, learning)


_CONCEPT: Dict[str, str] = {}


def concept_key(play: str) -> str:
    """Un concept se travaille et s'apprend d'un seul bloc : « Wham à droite » = « Wham à gauche » (côté fort / faible), l'inside run au centre = l'inside run sur un côté.
    La clé du concept est le jeu de côté fort (`*_left`) ; tout autre jeu est sa propre clé."""
    if not _CONCEPT:
        from FootballEngine.playbook import RUN_PLAYS
        _CONCEPT.update({p: p[:-6] + "_left" for p in RUN_PLAYS if p.endswith("_right") and p[:-6] + "_left" in RUN_PLAYS})
        _CONCEPT["inside_center"] = "inside_left"
    return _CONCEPT.get(play, play)


def own_mastery(player, key: str) -> float:
    """Maîtrise propre à un jeu, une technique ou un élément d'appel."""
    key = concept_key(key)
    m = getattr(player, "mastery", None)
    if m:
        if type(m) is Known:
            return m.level(key, getattr(player, "position", ""))
        v = m.get(key)
        if v is not None:
            return v
    return unworked(getattr(player, "exp", 0.0), player.a.get("learning", 70.0), getattr(player, "position", ""), key, str(getattr(player, "id", "")))


# En attaque, la connaissance du jeu creuse l'écart autour de ce que donnent les techniques : un jeu inconnu se joue mal même avec une bonne technique, un jeu appris
# s'exécute mieux. (maîtrise propre du jeu, multiplicateur) : réglé pour que la moyenne des actions d'un match reste à peu près la même.
FAMILIARITY = ((0.0, 0.6), (15.0, 0.9), (60.0, 1.08), (100.0, 1.15))


def familiarity(position: str, play: str, own: float) -> float:
    """Multiplicateur de la maîtrise d'un jeu d'attaque selon ce que le joueur connaît du jeu lui-même (1 en défense et hors jeux d'attaque)."""
    if position not in OFFENSE_POSITIONS or not AS.is_play(play):
        return 1.0
    x0, y0 = FAMILIARITY[0]
    for x1, y1 in FAMILIARITY[1:]:
        if own < x1:
            return y0 + (y1 - y0) * max(0.0, own - x0) / (x1 - x0)
        x0, y0 = x1, y1
    return y0


def mastery_of(player, play: str) -> float:
    """
    Maîtrise d'un jeu par un joueur. Les postes qui ont des assignations partagées (FootballEngine/assignments.py : blocs et protections des OL, tâches des DL)
    mélangent la moyenne de leurs assignations pour ce jeu et leur maîtrise propre du jeu ; les autres postes lisent seulement la maîtrise du jeu.
    """
    own = own_mastery(player, play)
    if ":custom:" in play:                                    # front, couverture ou pression créés par le joueur
        if play.startswith("front:custom:") and getattr(player, "position", "") == "LB":   # pas de technique de LB : le front de base en tient lieu
            return 0.7 * own_mastery(player, "front:base") + 0.3 * own
        proxy = {"LB": "blitz:lb", "CB": "blitz:corner", "S": "blitz:safety"}.get(getattr(player, "position", ""))
        if play.startswith("cov:custom:") and getattr(player, "position", "") in ("LB", "CB", "S"):     # la base de sa famille sert de technique
            from FootballEngine.playbook import COVERAGES
            base = "cov:cover_1" if COVERAGES[play[4:]].family == "man" else "cov:cover_3"
            return 0.7 * own_mastery(player, base) + 0.3 * own
        if play.startswith("blitz:custom:") and proxy:            # pas de technique pour eux : leur blitz du livre en tient lieu
            return 0.7 * own_mastery(player, proxy) + 0.3 * own
    job = getattr(player, "job", "")
    skills = [job] if job and AS.is_play(play) else AS.known_skills(getattr(player, "position", ""), play)
    if not skills:
        return own
    w = AS.WEIGHTS[player.position]
    mixed = w * sum([own_mastery(player, s) for s in skills]) / len(skills) + (1.0 - w) * own
    if type(getattr(player, "mastery", None)) is Known:       # module coupé : tout le monde au même niveau
        return mixed
    return min(100.0, familiarity(player.position, play, own) * mixed)


def def_keys(front, coverage, blitz) -> list:
    """Clés de maîtrise d'un appel défensif : front, couverture et blitz (pas de clé sans blitz). Même fichier que l'attaque, clés préfixées."""
    keys = [f"front:{front or 'base'}", f"cov:{coverage}"]
    if blitz and blitz != "none":
        keys.append(f"blitz:{blitz}")
    return keys


def call_mastery(player, keys) -> float:
    """Maîtrise moyenne d'un joueur sur les composantes d'un appel (défense : front + couverture + blitz)."""
    if getattr(player, "position", "") == "DL":            # la ligne défensive ne dépend pas de la couverture appelée
        keys = [k for k in keys if not k.startswith("cov:")] or keys
    if getattr(player, "position", "") in ("CB", "S"):     # un front du joueur ne concerne pas les arrières
        keys = [k for k in keys if not k.startswith("front:custom:")] or keys
    return sum([mastery_of(player, k) for k in keys]) / max(1, len(keys))


def exec_points(mastery: float, neutral: float = NEUTRAL) -> float:
    """Points d'attributs pendant l'action selon la maîtrise du jeu appelé (environ -2,4 à +2,3). `neutral` : NEUTRAL_OFFENSE pour un jeu d'attaque."""
    return max(EXEC_MIN, min(EXEC_MAX + (NEUTRAL - neutral) * EXEC_SLOPE, (mastery - neutral) * EXEC_SLOPE))


def learn_factor(learning: float) -> float:
    """Vitesse d'apprentissage : x0,7 à learning 60, x1 à 75, x1,5 à 99."""
    return (max(learning, 30.0) / 75.0) ** 1.5


VOLUME_MID, VOLUME_POWER = 9.0, 1.8       # jeux sus à fond qu'un joueur au learning moyen (62) garde en tête, et effet du learning


def play_volume(learning: float) -> float:
    """Capacité : nombre de jeux qu'un joueur peut savoir à fond en même temps. 5 à learning 45, 9 à 62, 13 à 75, 18 à 90. Il peut en connaître le double à moitié."""
    return max(3.0, VOLUME_MID * (max(learning, 0.0) / 62.0) ** VOLUME_POWER)


_MASTERY = {"key": None, "levels": {}, "teams": {}, "written": None}          # dernier fichier des maîtrises lu ou écrit par ce processus (100 000 à 200 000 lignes, relues plusieurs fois par semaine)
_MASTERY_FRESH_NS = 20_000_000                               # un fichier écrit à l'instant est relu : la date ne suffit pas encore à distinguer deux écritures


def _mastery_key(path):
    st = os.stat(path)
    return os.path.abspath(path), st.st_mtime_ns, st.st_size


def mastery_rows(path: str = MASTERY_PATH):
    """({(joueur, jeu): maîtrise}, {joueur: équipe}) du fichier des maîtrises, dans l'ordre du fichier. À ne pas modifier : partagés tant que le fichier ne change pas."""
    if not os.path.exists(path):
        return {}, {}
    key = _mastery_key(path)
    if _MASTERY["key"] != key or time.time_ns() - key[1] < _MASTERY_FRESH_NS:
        df = pd.read_csv(path, dtype={"player_id": str})
        concept_key("")
        if df["play"].isin(list(_CONCEPT)).any():                                # fichier d'avant les concepts : les deux côtés d'un jeu se rejoignent (le meilleur niveau reste)
            df["play"] = df["play"].map(concept_key)
            df = df.groupby(["player_id", "play"], sort=False, as_index=False).agg(mastery=("mastery", "max"), **({"team": ("team", "first")} if "team" in df.columns else {}))
        pids = df["player_id"].tolist()
        _MASTERY.update(key=key, levels=dict(zip(zip(pids, df["play"].tolist()), df["mastery"].astype(float).tolist())), teams=dict(zip(pids, df["team"].tolist())) if "team" in df.columns else {})
    return _MASTERY["levels"], _MASTERY["teams"]


def write_mastery(levels, team_of, path: str = MASTERY_PATH):
    """
    Écrit le fichier des maîtrises (player_id, play, mastery au dixième, team), trié par joueur puis par jeu, et le garde en mémoire pour la prochaine lecture.
    levels : {(joueur, jeu): maîtrise} ; team_of : {joueur: équipe}. Une maîtrise absente (NaN) n'est pas écrite.
    """
    pairs = sorted(k for k, v in levels.items() if v == v)
    values = np.round(np.array([levels[k] for k in pairs], dtype=float), 1).tolist()
    names, teams = {}, {}                                    # texte déjà prêt par joueur : « identifiant, » et « ,équipe »
    for p in {p for p, _ in pairs}:
        t = team_of.get(p)
        teams[p] = t if isinstance(t, str) else None
        names[p] = (_csv_text(p) + ",", "," + (_csv_text(t) if isinstance(t, str) else "") + os.linesep)
    plays = {j: _csv_text(j) + "," for j in {j for _, j in pairs}}
    lines = ["player_id,play,mastery,team" + os.linesep]
    for (p, j), v in zip(pairs, values):
        a, b = names[p]
        lines.append(f"{a}{plays[j]}{v!r}{b}")
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write("".join(lines))
    key = _mastery_key(path)
    _MASTERY.update(key=key, levels=dict(zip(pairs, values)), teams=teams, written=key)


def written_mastery(path: str = MASTERY_PATH):
    """Empreinte du fichier des maîtrises si c'est bien `write_mastery` qui l'a écrit (donc trié), à transmettre aux processus de match (`trust_mastery`) ; None sinon."""
    return _MASTERY["written"] if _MASTERY["written"] and os.path.exists(path) and _mastery_key(path) == _MASTERY["written"] else None


_TRUSTED = {"key": None}


def trust_mastery(key):
    """Processus de match : ce fichier est trié, on peut n'y lire que les joueurs du match au lieu de ses 100 000 à 200 000 lignes."""
    _TRUSTED["key"] = tuple(key) if key else None


class _SortedFile(dict):
    """{joueur: {jeu: maîtrise}} lu à la demande dans le fichier trié : chaque joueur y est retrouvé par dichotomie."""

    def __init__(self, data: bytes):
        super().__init__()
        self._data, self._start = data, data.index(b"\n") + 1

    def __bool__(self):
        return True

    def get(self, pid, default=None):
        if pid not in self:
            self[pid] = self._read(pid.encode("utf-8"))
        return super().get(pid) or default

    def _read(self, pid):
        data, lo, hi = self._data, self._start, len(self._data)
        while lo < hi:                                        # première ligne dont le joueur n'est pas avant celui-ci
            begin = data.rfind(b"\n", lo, (lo + hi) // 2) + 1 or lo
            if data[begin:data.index(b",", begin)] < pid:
                lo = data.index(b"\n", begin) + 1
            else:
                hi = begin
        out, head = {}, pid + b","
        while data.startswith(head, lo):
            end = data.index(b"\n", lo)
            _, play, level, _ = data[lo:end].decode("utf-8").split(",")
            out[play] = float(level)
            lo = end + 1
        return out


def _csv_text(value):
    """Un champ tel que le module csv l'écrit (guillemets seulement s'il en faut)."""
    s = str(value)
    return '"' + s.replace('"', '""') + '"' if any(c in s for c in ',"\n\r') else s


def load_mastery(path: str = MASTERY_PATH) -> Dict[str, Dict[str, float]]:
    if not module_on(PLAYBOOK):
        return _EveryoneKnows()
    if _TRUSTED["key"] and os.path.exists(path) and _mastery_key(path) == _TRUSTED["key"] != _MASTERY["key"]:
        with open(path, "rb") as f:
            data = f.read()
        if b'"' not in data:
            return _SortedFile(data)
    out: Dict[str, Dict[str, float]] = {}
    last, mine = None, None
    for (pid, play), m in mastery_rows(path)[0].items():
        if pid != last:
            last, mine = pid, out.setdefault(pid, {})
        mine[play] = m
    return out


STATUS_PATH = "Players/player_status.csv"


def load_wear(path: str = STATUS_PATH) -> Dict[str, float]:
    """Usure accumulée (0-100, voir Game/player_status.py) de chaque joueur : elle retire quelques points d'attributs en match."""
    if not os.path.exists(path):
        return {}
    df = pd.read_csv(path, dtype={"player_id": str})
    if "wear" not in df.columns:
        return {}
    return {p: float(w) for p, w in zip(df["player_id"], df["wear"].fillna(0.0)) if w > 0}


ENDURANCE_FROM = 55.0               # usure à partir de laquelle l'endurance baisse (un titulaire normal reste en dessous ; un effectif qui ne récupère pas, au-dessus)
ENDURANCE_MAX = 8.0                 # énergie de départ perdue à 100 d'usure


def endurance_loss(wear: float) -> float:
    """Énergie perdue avant même le coup d'envoi : un joueur usé s'essouffle plus vite (rotation.py)."""
    return max(0.0, min(1.0, (float(wear) - ENDURANCE_FROM) / (100.0 - ENDURANCE_FROM))) * ENDURANCE_MAX


def wear_penalty(wear: float) -> float:
    """Points d'attributs perdus à cause de l'usure : rien sous 35, jusqu'à 2,5 à 100."""
    return max(0.0, min(1.0, (float(wear) - 35.0) / 65.0)) * 2.5


# --- santé par partie du corps (voir Game/body.py) : note de chaque zone = base propre au joueur - séquelles accumulées
BODY_PARTS = ("head", "torso", "arms", "legs", "knees")
BODY_COLUMNS = {part: f"bd_{part}" for part in BODY_PARTS}


def body_baseline(player_id: str, durability: float, part: str) -> float:
    """Solidité d'origine d'une zone du corps (stable, propre au joueur) : autour de sa durabilité, avec des zones plus fragiles que d'autres."""
    return max(35.0, min(99.0, float(durability) + _body_part_luck(player_id, part)))


@lru_cache(maxsize=200_000)
def _body_part_luck(player_id: str, part: str) -> float:
    h = int(hashlib.sha1(f"body-{player_id}-{part}".encode()).hexdigest()[:12], 16)
    return random.Random(h).gauss(0.0, 9.0)


def body_ratings(player_id: str, durability: float, damage: Optional[Dict[str, float]] = None) -> Dict[str, float]:
    damage = damage or {}
    return {part: max(5.0, body_baseline(player_id, durability, part) - float(damage.get(part, 0.0))) for part in BODY_PARTS}


def fragility(ratings: Dict[str, float]) -> float:
    """Multiplicateur du risque de blessure : 1 si toutes les zones sont saines (>= 70), jusqu'à ~2,5 pour une zone en ruine."""
    return 1.0 + 1.5 * max(0.0, (70.0 - min(ratings.values())) / 70.0 * 1.6)


def body_penalty(ratings: Dict[str, float]) -> float:
    """Points d'attributs perdus en match : jambes et genoux abîmés (sous 60) ralentissent le joueur."""
    return 0.05 * max(0.0, 60.0 - min(ratings["legs"], ratings["knees"]))


def load_body(path: str = STATUS_PATH) -> Dict[str, Dict[str, float]]:
    """Séquelles par zone {player_id: {zone: points}} des joueurs qui en ont."""
    if not os.path.exists(path):
        return {}
    df = pd.read_csv(path, dtype={"player_id": str})
    cols = {part: c for part, c in BODY_COLUMNS.items() if c in df.columns}
    if not cols:
        return {}
    out = {}
    for row in df[["player_id", *cols.values()]].fillna(0.0).itertuples(index=False):
        dmg = {part: float(v) for part, v in zip(cols, row[1:]) if v > 0}
        if dmg:
            out[row[0]] = dmg
    return out


# --- vestiaire : leadership, sensibilité du moral, moral (voir Game/chemistry.py)
CHEMISTRY_PATH = "Teams/team_chemistry.csv"
MORALE_NEUTRAL = 60.0
MORALE_SLOPE = 1.0 / 40.0          # points d'attributs par point de moral (±1 pour 60 ± 40)
CHEM_SLOPE = 1.0 / 40.0            # idem pour la cohésion de l'équipe (55 = neutre)
CHEM_NEUTRAL = 55.0
LEAD_AVERAGE = 83.0                 # leadership moyen des capitaines de la ligue : celui de tout le monde quand la cohésion est coupée
MOMENTUM_SCALE = 0.6               # points d'attributs pour un momentum de +1 (joueur de sensibilité 50)


@lru_cache(maxsize=50_000)
def _drawn_leadership(player_id: str) -> float:
    h = int(hashlib.sha1(f"leader-{player_id}".encode()).hexdigest()[:12], 16)
    return random.Random(h).gauss(46.0, 16.0)


def leadership(player_id: str, exp: float = 0.0) -> float:
    """Leadership (caché, 5-99) : un trait stable + l'expérience (un vétéran porte plus facilement le vestiaire)."""
    fixed = fixed_trait(player_id, "leadership")
    return round(max(5.0, min(99.0, (_drawn_leadership(player_id) if fixed is None else fixed) + 1.8 * min(max(exp, 0.0), 10.0))), 1)


@lru_cache(maxsize=50_000)
def sensitivity(player_id: str) -> float:
    """Sensibilité du moral (caché, 10-95) : propension du moral à bouger (résultats, momentum, ambiance). 50 = moyenne."""
    h = int(hashlib.sha1(f"sens-{player_id}".encode()).hexdigest()[:12], 16)
    return round(max(10.0, min(95.0, random.Random(h).gauss(50.0, 20.0))), 1)


def load_morale(path: str = STATUS_PATH) -> Dict[str, float]:
    if not module_on(CHEMISTRY) or not os.path.exists(path):
        return {}
    df = pd.read_csv(path, dtype={"player_id": str})
    if "morale" not in df.columns:
        return {}
    return {p: float(m) for p, m in zip(df["player_id"], df["morale"]) if not pd.isna(m)}


def load_team_chemistry(path: str = CHEMISTRY_PATH) -> Dict[str, Tuple[float, float]]:
    """{équipe: (cohésion 0-100, leadership des capitaines 0-100)}."""
    if not module_on(CHEMISTRY) or not os.path.exists(path):
        return {}
    df = pd.read_csv(path)
    return {t: (float(c), float(l)) for t, c, l in zip(df["Team"], df["chemistry"], df["lead"])}


# --- attributs cachés
CLUTCH_SLOPE = 0.06           # points par point de clutch au-dessus / en dessous de 50 (environ ±3)
FORM_SD_MIN, FORM_SD_SPAN = 0.5, 5.0       # écart type de la forme du jour : 0,5 (consistency 100) à 5,5 (consistency 0)


_FIXED = {"key": None, "rows": {}, "until": 0.0}
_FIXED_CHECK = 0.005                       # secondes : lu joueur par joueur dans des boucles, le fichier n'est pas revérifié à chaque appel (l'écrivain, Draft/legends.py, prévient)


def forget_fixed_traits():
    _FIXED.update(key=None, rows={}, until=0.0)


def fixed_trait(player_id, trait: str) -> Optional[float]:
    """Trait caché imposé à ce joueur (personnages emblématiques, Draft/legends.py : Players/hidden_traits.csv), ou None : il découle alors de son identifiant."""
    if time.perf_counter() >= _FIXED["until"]:
        try:
            key = (os.getcwd(), os.stat(TRAITS_PATH).st_mtime_ns)
        except OSError:
            key = None
        if key is None:
            _FIXED.update(key=None, rows={})
        elif _FIXED["key"] != key:
            df = pd.read_csv(TRAITS_PATH, dtype={"player_id": str})
            _FIXED.update(key=key, rows={r["player_id"]: r for r in df.to_dict("records")})
        _FIXED["until"] = time.perf_counter() + _FIXED_CHECK
    row = _FIXED["rows"].get(str(player_id)) if _FIXED["rows"] else None
    if row is None:
        return None
    v = row.get(trait)
    return None if v is None or pd.isna(v) else float(v)


def loyalty(player_id: str) -> float:
    """Loyauté (5-99, stable, propre au joueur) : un joueur loyal demande moins cher à son équipe pour re-signer (voir Game/economy.loyalty_factor). 50 = moyenne."""
    fixed = fixed_trait(player_id, "loyalty")
    if fixed is not None:
        return fixed
    h = int(hashlib.sha1(f"loyal-{player_id}".encode()).hexdigest()[:12], 16)
    return round(max(5.0, min(99.0, random.Random(h).gauss(50.0, 18.0))), 1)


def hidden_traits(player_id: str, overrides: Optional[Dict[str, Tuple[float, float]]] = None) -> Tuple[float, float]:
    """(consistency, clutch) du joueur : stables d'une saison à l'autre, jamais affichés."""
    if overrides and player_id in overrides:
        return overrides[player_id]
    fixed = (fixed_trait(player_id, "consistency"), fixed_trait(player_id, "clutch")) if overrides is None else (None, None)
    if None not in fixed:
        return fixed
    return _own_traits(player_id)


@lru_cache(maxsize=50_000)
def _own_traits(player_id: str) -> Tuple[float, float]:
    h = int(hashlib.sha1(f"hidden-{player_id}".encode()).hexdigest()[:12], 16)
    r = random.Random(h)
    consistency = max(20.0, min(99.0, r.gauss(68.0, 13.0)))
    clutch = max(5.0, min(99.0, r.gauss(50.0, 15.0)))
    return round(consistency, 1), round(clutch, 1)


def load_trait_overrides(path: str = TRAITS_PATH) -> Dict[str, Tuple[float, float]]:
    if not os.path.exists(path):
        return {}
    df = pd.read_csv(path, dtype={"player_id": str})
    return {p: (float(c), float(k)) for p, c, k in zip(df["player_id"], df["consistency"], df["clutch"])}


def day_form(consistency: float, rng) -> float:
    """Forme du jour (points sur tous les attributs pour un match) : un joueur régulier varie peu, un irrégulier beaucoup."""
    return rng.gauss(0.0, FORM_SD_MIN + FORM_SD_SPAN * (1.0 - consistency / 100.0))


def clutch_points(clutch: float) -> float:
    return (clutch - 50.0) * CLUTCH_SLOPE


def is_clutch(quarter: int, overtime: bool, score_diff: int) -> bool:
    """Fin de match serrée : 4e quart-temps ou prolongation, écart d'une possession au plus."""
    return (quarter >= 4 or overtime) and abs(score_diff) <= 8


# --- courbe du quarterback : un QB moyen peut gagner, un grand QB tire l'équipe vers le haut sans écraser la ligue, un QB faible est très pénalisant
QB_PIVOTS = {"awareness": 84.0, "accuracy": 87.0, "arm_talent": 82.0}      # niveau moyen d'un QB titulaire
QB_WEAK_FROM, QB_STRONG_FROM = -6.0, 4.0                                    # écart au pivot : en dessous, la pente est forte ; au-dessus, elle est réduite
QB_WEAK_SLOPE, QB_STRONG_SLOPE = 1.6, 0.6


def qb_curve(attr: str, value: float) -> float:
    """Valeur d'attribut d'un QB une fois la courbe appliquée (pente 1 autour de la moyenne, QB_WEAK_SLOPE sous, QB_STRONG_SLOPE au-dessus)."""
    pivot = QB_PIVOTS.get(attr)
    if pivot is None:
        return value
    d = value - pivot
    if d < QB_WEAK_FROM:
        d = QB_WEAK_FROM + QB_WEAK_SLOPE * (d - QB_WEAK_FROM)
    elif d > QB_STRONG_FROM:
        d = QB_STRONG_FROM + QB_STRONG_SLOPE * (d - QB_STRONG_FROM)
    return pivot + d


# --- pente des notes dans le moteur : un point de plus à tous les joueurs d'une équipe valait un demi-yard par passe. Entre deux équipes de NFL l'écart est de 1 à 2 yards ;
# les notes gardent leur ordre et leur moyenne, l'écart entre un bon et un moyen est resserré autour du titulaire moyen de la ligue
ENGINE_SLOPE = 0.6
ENGINE_PIVOTS = {
    "QB": {"awareness": 81, "accuracy": 84, "arm_talent": 82, "speed": 71, "size": 83, "trucking": 45, "agility": 54},
    "RB": {"awareness": 80, "speed": 85, "size": 82, "trucking": 73, "agility": 78, "vision": 88, "catching": 75, "route running": 73, "pass_block_footwork": 59, "pass_block_strenght": 55, "run_block_footwork": 61, "run_block_strength": 55, "tackle": 34},
    "FB": {"awareness": 74, "speed": 56, "size": 86, "trucking": 70, "agility": 49, "vision": 61, "catching": 54, "route running": 40, "pass_block_footwork": 66, "pass_block_strenght": 65, "run_block_footwork": 82, "run_block_strength": 77, "tackle": 50, "strength": 53},
    "WR": {"awareness": 76, "speed": 83, "size": 79, "trucking": 39, "agility": 70, "catching": 84, "route running": 82, "pass_block_footwork": 45, "pass_block_strenght": 45, "run_block_footwork": 46, "run_block_strength": 45, "tackle": 33},
    "TE": {"awareness": 75, "speed": 78, "size": 81, "trucking": 56, "agility": 60, "catching": 83, "route running": 85, "pass_block_footwork": 58, "pass_block_strenght": 55, "run_block_footwork": 58, "run_block_strength": 54, "strength": 34},
    "OL": {"awareness": 75, "speed": 54, "size": 82, "pass_block_footwork": 78, "pass_block_strenght": 80, "run_block_footwork": 78, "run_block_strength": 80},
    "DL": {"awareness": 76, "speed": 68, "size": 83, "tackle": 83, "pass_rush_technique": 82, "pass_rush_strength": 75, "strength": 83, "block_shedding": 79},
    "LB": {"awareness": 76, "speed": 80, "size": 79, "catching": 58, "tackle": 86, "pass_rush_technique": 77, "pass_rush_strength": 69, "strength": 75, "block_shedding": 76, "man_coverage": 74, "zone_coverage": 76},
    "CB": {"awareness": 76, "speed": 84, "size": 78, "catching": 72, "tackle": 69, "pass_rush_technique": 37, "pass_rush_strength": 32, "strength": 68, "block_shedding": 64, "man_coverage": 81, "zone_coverage": 83},
    "S": {"awareness": 77, "speed": 84, "size": 79, "catching": 71, "tackle": 79, "pass_rush_technique": 55, "pass_rush_strength": 50, "strength": 77, "block_shedding": 70, "man_coverage": 74, "zone_coverage": 87},
}


def engine_curve(position: str, attr: str, value: float) -> float:
    """Note telle que le moteur de match la voit : ramenée vers le titulaire moyen de son poste."""
    pivot = ENGINE_PIVOTS.get("LB" if position == "OLB" else position, {}).get(attr)
    return value if pivot is None or value <= 15.0 else pivot + ENGINE_SLOPE * (value - pivot)
