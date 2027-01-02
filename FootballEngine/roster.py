"""Joueurs, coachs et équipes tels que le moteur les voit (aucune dépendance au reste du jeu hors lecture des CSV)."""
import os
from dataclasses import dataclass, field, replace
from typing import Dict, List, Optional

import numpy as np
import pandas as pd
from types import SimpleNamespace

from FootballEngine import knowledge, team_settings
from Players import roles

ATTRIBUTES = ["awareness", "accuracy", "arm_talent", "speed", "learning", "size", "durability", "trucking", "agility", "carrying",
              "stamina", "vision", "catching", "route running", "pass_block_footwork", "pass_block_strenght", "run_block_footwork",
              "run_block_strength", "tackle", "pass_rush_technique", "pass_rush_strength", "strength", "block_shedding",
              "man_coverage", "zone_coverage", "kick_accuracy", "kick_power", "long_snapping"]
OFFENSE_POS = ("QB", "RB", "FB", "WR", "TE", "OL")
DEFENSE_POS = ("DL", "LB", "CB", "S")


@dataclass
class Player:
    id: str
    name: str
    position: str
    grade: float
    a: Dict[str, float] = field(default_factory=dict)
    role: str = ""                # OT / G / C, DE / DT, ILB / OLB, RB / FB (voir Players/roles.py)
    # état propre à un match (copies créées par TeamSheet.fresh : le cache de la ligue n'est jamais modifié)
    energy: float = 100.0         # baisse à chaque action jouée, remonte sur le banc
    tired: float = 0.0            # points perdus sur tous les attributs à cause de la fatigue
    misfit: float = 0.0           # points perdus parce que le joueur n'est pas à son rôle (OT au centre, DT en bout de ligne...)
    boost: float = 0.0            # points gagnés grâce au coach de poste (teaching) et à la cohésion
    resting: bool = False         # sur le banc jusqu'à avoir récupéré
    out: bool = False             # blessé pendant le match
    # connaissance du playbook et attributs cachés (FootballEngine/knowledge.py)
    exp: float = 0.0              # saisons NFL (estimées depuis l'âge) : maîtrise par défaut des jeux jamais travaillés
    mastery: Dict[str, float] = field(default_factory=dict)      # jeu -> maîtrise 0-100 apprise (camp, entraînements, matchs)
    consistency: float = 68.0     # caché : régularité d'un match à l'autre
    clutch: float = 50.0          # caché : rendement dans les fins de match serrées
    morale_pts: float = 0.0       # points d'attributs liés au moral du joueur (voir Game/chemistry.py)
    sens: float = 50.0            # caché : sensibilité du moral (momentum en match)
    mom: float = 0.0              # points d'attributs liés au momentum de l'équipe en cours de match
    frag: float = 1.0             # multiplicateur du risque de blessure (zones du corps abîmées)
    body_pen: float = 0.0         # points perdus à cause de jambes / genoux abîmés
    wear: float = 0.0             # usure de la saison (Game/player_status.py) : retire quelques points d'attributs à l'entrée en match
    day_form: float = 0.0         # forme du jour (tirée au début du match selon consistency)
    play_adj: float = 0.0         # points de l'action en cours : maîtrise du jeu appelé + clutch
    job: str = ""                 # technique de l'action en cours (son tracé) : remplace la moyenne du jeu (knowledge.mastery_of)

    traits = ()                   # traits de jeu du match (Game/traits.py)
    slip = 1.0                    # ballon glissant (météo, Game/weather.py) : multiplie les chances de fumble

    def __getitem__(self, attr):
        return self.a.get(attr, 40.0) + self.boost - self.tired - self.misfit + self.day_form + self.play_adj + self.mom

    def mix(self, **weights) -> float:
        """Moyenne pondérée d'attributs : p.mix(speed=.4, catching=.6) (bonus de coach, fatigue, forme du jour et maîtrise du jeu inclus)."""
        a = self.a
        return (sum([a.get(k if "__" not in k else k.replace("__", " "), 40.0) * w for k, w in weights.items()]) / sum(weights.values()) + self.boost - self.tired - self.misfit
                + self.day_form + self.play_adj + self.mom)

    def copy(self) -> "Player":
        out = Player(self.id, self.name, self.position, self.grade, self.a, self.role, exp=self.exp, mastery=self.mastery,
                      consistency=self.consistency, clutch=self.clutch, wear=self.wear, frag=self.frag, body_pen=self.body_pen,
                      morale_pts=self.morale_pts, sens=self.sens)
        if self.traits:
            out.traits, out.slip = self.traits, self.slip
        return out


@dataclass
class Coach:
    name: str = "?"
    play_calling: float = 65.0
    gameplanning: float = 65.0
    discipline: float = 65.0
    run_pass: float = 50.0            # 0 = très course, 100 = très passe
    aggressiveness: float = 50.0
    blitz: float = 50.0               # 0 = prudent, 100 = blitz permanent
    man_zone: float = 50.0            # 0 = zone, 100 = individuelle
    tempo: float = 50.0
    pass_depth: float = 50.0          # 0 = courtes, 100 = profondes
    teaching: float = 65.0
    team_chemistry: float = 65.0
    scheme: str = ""
    trick_plays: float = 50.0         # goût des jeux truqués (reverse, flea flicker) et des fausses courses
    youth: float = 50.0               # préférence du head coach : 0 = vétérans, 100 = jeunes (choix des titulaires à talent proche)
    st_focus: float = 50.0            # philosophie du head coach : 0 = tout pour l'attaque et la défense (équipes spéciales négligées), 100 = les équipes spéciales d'abord
    book: str = ""                    # à qui est le playbook qu'il fait jouer ; vide : le sien (voir playbook_choice)
    design: Optional[dict] = None     # playbook créé par le joueur (FootballEngine/playbook_design.py)


POSITION_COACH_TEACHING = 0.17          # points d'attributs du groupe pour +10 de teaching du coach de poste (0,35 : les coachs expliquaient un tiers de la variance de talent entre équipes)
HC_CHEM_SLOPE = 0.28            # points d'attributs de toute l'équipe pour +10 de cohésion du head coach
HIDDEN_BONUS_CAP = 1.0          # plafond du bonus caché d'un joueur (coach de poste + head coach + cohésion + moral), en + comme en - : au-delà, les écarts entre équipes et l'effet boule de neige deviennent énormes


@dataclass
class TeamSheet:
    name: str
    players: Dict[str, List[Player]]                 # poste -> joueurs, du titulaire au remplaçant
    hc: Coach = field(default_factory=Coach)
    oc: Coach = field(default_factory=Coach)
    dc: Coach = field(default_factory=Coach)
    position_coaches: Dict[str, Coach] = field(default_factory=dict)      # QB RB WR TE OL DL LB DB ST
    st_ready: float = 75.0                           # préparation des équipes spéciales (Game/training.py : temps d'entraînement ST)
    chem_pts: float = 0.0                            # points d'attributs de la cohésion d'équipe (Game/chemistry.py)
    lead: float = 50.0                               # leadership des capitaines : amortit le momentum adverse
    sit_ready: Dict[str, float] = field(default_factory=dict)      # préparation au football de situation par côté {offense, defense} (Game/training.py)
    sit_focus: Optional[str] = None                  # situation travaillée en priorité cette semaine (FootballEngine/situations.py)
    fb_order: List[str] = field(default_factory=list)      # composition de l'emplacement fullback choisie par le joueur : identifiants dans l'ordre, FB mais aussi RB ou TE sans pénalité de poste

    def at(self, position: str, n: int) -> List[Player]:
        return self.players.get(position, [])[:n]

    def best(self, position: str) -> Optional[Player]:
        lst = self.players.get(position, [])
        return lst[0] if lst else None

    def staff_bonus(self, position: str) -> float:
        """Points d'attributs apportés par l'encadrement et la cohésion à un poste (avant moral et plafond)."""
        chem = HC_CHEM_SLOPE * (self.hc.team_chemistry - 70.0) / 10.0 + self.chem_pts
        c = self.position_coaches.get({"CB": "DB", "S": "DB", "FB": "RB"}.get(position, position))
        return chem + (POSITION_COACH_TEACHING * (c.teaching - 70.0) / 10.0 + 0.10 * (c.team_chemistry - 70.0) / 10.0 if c else 0.0)

    def fresh(self) -> "TeamSheet":
        """Copie pour UN match : joueurs neufs (énergie pleine), bonus des coachs de poste et de la cohésion appliqués."""
        players = {}
        for pos, lst in self.players.items():
            boost = self.staff_bonus(pos)
            players[pos] = []
            for p in lst:
                q = p.copy()
                q.boost = max(-HIDDEN_BONUS_CAP, min(HIDDEN_BONUS_CAP, boost + p.morale_pts)) - knowledge.wear_penalty(p.wear) - p.body_pen      # usure et corps : physiques, hors plafond
                q.energy = 100.0 - knowledge.endurance_loss(p.wear)                                                                              # usé : moins d'endurance dès le coup d'envoi
                players[pos].append(q)
        return TeamSheet(self.name, players, self.hc, self.oc, self.dc, self.position_coaches, self.st_ready, self.chem_pts, self.lead, dict(self.sit_ready), self.sit_focus, list(self.fb_order))

    def rating(self) -> float:
        """Note moyenne des titulaires (indicateur pour les tests d'équilibrage)."""
        count = {"QB": 1, "RB": 1, "WR": 3, "TE": 1, "OL": 5, "DL": 4, "LB": 3, "CB": 3, "S": 2, "K": 1, "P": 1}
        grades = [p.grade for pos, n in count.items() for p in self.at(pos, n)]
        return sum(grades) / max(1, len(grades))


def _player(row, mastery=None, traits=None, wear=None, body=None, morale=None) -> Player:
    attrs = {}
    for k in ATTRIBUTES:
        v = row.get(k)
        if v is not None and v == v:                          # ni absent, ni NaN
            attrs[k] = float(v)
    if str(row["position"]) == "QB":                           # courbe du QB : pente réduite au-dessus de la moyenne, renforcée en dessous (knowledge.qb_curve)
        attrs = {k: (knowledge.qb_curve(k, v) if k in knowledge.QB_PIVOTS else v) for k, v in attrs.items()}
    attrs = {k: knowledge.engine_curve(str(row["position"]), k, v) for k, v in attrs.items()}
    role = row.get("role")
    pid = str(row["player_id"])
    exp, age = row.get("exp"), row.get("age")
    exp = 0.0 if exp is None or pd.isna(exp) else float(exp)
    if exp <= 0 and age is not None and not pd.isna(age):
        exp = max(0.0, float(age) - 22.0)                         # colonne exp non tenue à jour : saisons estimées depuis l'âge
    consistency, clutch = knowledge.hidden_traits(pid, traits)
    frag, body_pen = 1.0, 0.0
    if body and pid in body:                                      # zones du corps abîmées par d'anciennes blessures
        ratings = knowledge.body_ratings(pid, attrs.get("durability", 75.0), body[pid])
        frag, body_pen = knowledge.fragility(ratings), knowledge.body_penalty(ratings)
    return Player(pid, str(row["name"]), str(row["position"]), float(row["grade"]), attrs, "" if role is None or pd.isna(role) else str(role),
                  exp=exp, mastery=(mastery or {}).get(pid, {}), consistency=consistency, clutch=clutch, wear=(wear or {}).get(pid, 0.0),
                  frag=frag, body_pen=body_pen, sens=knowledge.sensitivity(pid),
                  morale_pts=(((morale or {}).get(pid, knowledge.MORALE_NEUTRAL) - knowledge.MORALE_NEUTRAL) * knowledge.MORALE_SLOPE))


def _default_st_focus(name) -> float:
    """Priorité aux équipes spéciales par défaut d'un head coach sans valeur enregistrée : stable (tirée du nom, autre graine que la jeunesse), de 15 à 85."""
    import zlib
    return 15.0 + zlib.crc32(("st:" + str(name)).encode("utf-8")) % 71


def _default_youth(name) -> float:
    """Préférence jeunes / vétérans par défaut d'un coach sans valeur enregistrée : stable (tirée du nom), de 20 à 80, moyenne 50."""
    import zlib
    return 20.0 + zlib.crc32(str(name).encode("utf-8")) % 61


def _coach(row) -> Coach:
    def val(key, default):
        v = row.get(key)
        return default if v is None or pd.isna(v) else float(v)
    scheme = row.get("scheme")
    return Coach(str(row.get("name", "?")), val("play_calling", 65), val("gameplanning", 65), val("discipline", 65), val("run_pass", 50),
                 val("aggressiveness", 50), val("blitz", 50), val("man_zone", 50), val("tempo", 50), val("pass_depth", 50),
                 val("teaching", 65), val("team_chemistry", 65), "" if scheme is None or pd.isna(scheme) else str(scheme),
                 val("trick_plays", 50), val("youth", _default_youth(row.get("name"))), val("st_focus", _default_st_focus(row.get("name"))))


def _records(df: pd.DataFrame) -> List[dict]:
    """Lignes sous forme de dicts, comme DataFrame.to_dict("records") mais bien plus rapide (to_dict convertit cellule par cellule)."""
    cols = list(df.columns)
    return [dict(zip(cols, row)) for row in df.to_numpy(dtype=object)]


BASE_OFFENSE_PATH = "Teams/base_offense.csv"          # écrit par Game/playbook_learning.py : jeux de base de chaque attaque
BASE_DEFENSE_PATH = "Teams/base_defense.csv"          # écrit par Game/playbook_learning.py : fronts, couvertures et blitzes de base de chaque défense
PLAYBOOK_SELECTION = 1.65                          # poids de la maîtrise du playbook dans le choix des titulaires par le staff (1 = ses seuls points d'exécution ; au-delà : il court aussi ses routes trop court)


def load_base_offense(path: str = BASE_OFFENSE_PATH) -> Dict[str, List[str]]:
    if not os.path.exists(path):
        return {}
    df = pd.read_csv(path)
    return {t: list(g["play"]) for t, g in df.groupby("team", sort=False)}


def load_base_defense(path: str = BASE_DEFENSE_PATH) -> Dict[str, List[str]]:
    """{équipe: clés de la base défensive} (clés « front:... », « cov:... », « blitz:... », voir knowledge.def_keys)."""
    if not os.path.exists(path):
        return {}
    df = pd.read_csv(path)
    return {t: list(g["key"]) for t, g in df.groupby("team", sort=False)}


def effective_grades(g: pd.DataFrame, mastery, plays) -> pd.Series:
    """
    Note « de composition » d'un joueur d'attaque : sa note + les points d'attributs que lui rapporte (ou lui coûte) sa maîtrise des jeux de base
    de l'équipe, exactement comme le moteur les applique en match (knowledge.exec_points). Un rookie très talentueux qui ne connaît pas le
    playbook peut donc passer derrière un vétéran moins doué qui le maîtrise : le staff arbitre entre talent et connaissance.
    """
    return pd.Series(_effective_grades(_records(g), mastery, plays), index=g.index)


def _effective_grades(rows: List[dict], mastery, plays) -> List[float]:
    mastery = mastery or {}
    out = []
    for r in rows:
        pid = str(r["player_id"])
        exp, age, learn = r.get("exp"), r.get("age"), r.get("learning")
        exp = 0.0 if exp is None or pd.isna(exp) else float(exp)
        if exp <= 0 and age is not None and not pd.isna(age):
            exp = max(0.0, float(age) - 22.0)
        learn = 70.0 if learn is None or pd.isna(learn) else float(learn)
        known = mastery.get(pid, {})
        pos = str(r.get("position") or "")
        player = SimpleNamespace(mastery=known, exp=exp, a={"learning": learn}, position=pos)
        default = knowledge.default_mastery(exp, learn)
        vals = [knowledge.mastery_of(player, pl) for pl in plays] if plays else (list(known.values()) or [default])
        out.append(float(r["grade"]) + PLAYBOOK_SELECTION * knowledge.exec_points(sum(vals) / len(vals)))
    return out


PHILOSOPHY_SELECTION = 5.0       # poids de l'écart (note selon la philosophie de l'équipe - note équilibrée) dans le choix des titulaires par le staff
PHILOSOPHY_SELECTION_AT = {"QB": 2.0}      # les profils de QB sont plus tranchés que les autres : à 5, un bras ou des jambes suffisaient à faire jouer un QB nettement moins bon
MORALE_SELECTION = 3.0           # le moral compte dans le choix des titulaires : points de sélection par point d'attribut de moral (cf. knowledge.MORALE_SLOPE)
YOUTH_SELECTION = 4.0            # préférence jeunes / vétérans du staff : points de sélection (±) à l'extrême ; sert surtout à départager des joueurs proches
# Courbe d'âge de la préférence « jeunes » (1 = le plus favorisé quand le staff aime les jeunes) : les rookies ne sont pas les plus visés, ce sont les joueurs de 1 à 3 ans d'expérience (23-25 ans) ;
# au-delà de 28 ans la courbe devient négative (les vétérans cèdent la place) ; à 27 ans elle est nulle.
YOUTH_CURVE_AGES = (21.0, 22.0, 23.0, 24.0, 25.0, 26.0, 27.0, 28.0, 30.0, 33.0)
YOUTH_CURVE = (0.0, 0.2, 0.7, 1.0, 1.0, 0.7, 0.0, -0.3, -0.8, -1.0)
PHILOSOPHY_PATH = "Teams/team_players_philosophy.csv"
WEIGHTS_PATH = "Players/Players_weights.csv"


_PHILO = {"key": None, "table": {}}


def philosophy_weights(path=PHILOSOPHY_PATH, weights_path=WEIGHTS_PATH):
    """{équipe: {poste: (pondérations de la philosophie, pondérations équilibrées)}} ; {} si les fichiers manquent. Gardé tant que les deux fichiers ne changent pas (relu des centaines de fois par saison)."""
    if not (os.path.exists(path) and os.path.exists(weights_path)):
        return {}
    key = tuple((os.path.abspath(p), os.stat(p).st_mtime_ns, os.stat(p).st_size) for p in (path, weights_path))
    if _PHILO["key"] != key:
        _PHILO.update(key=key, table=_philosophy_weights(path, weights_path))
    return _PHILO["table"]


def _philosophy_weights(path, weights_path):
    philo, table = pd.read_csv(path, index_col=0), pd.read_csv(weights_path, sep=";")

    rows = {}

    def row(position, kind):
        if (position, kind) not in rows:
            rows[(position, kind)] = _row(position, kind)
        return rows[(position, kind)]

    def _row(position, kind):
        r = table[(table["Position"] == position) & (table["Philosophy"] == kind)]
        return None if r.empty else r.iloc[0].drop(["Position", "Philosophy"]).dropna().astype(float)

    out = {}
    for r in philo.itertuples(index=False):
        team = {}
        for pos in ("QB", "RB", "WR", "TE", "OL", "DL", "LB", "CB", "S"):          # le fullback n'a pas de profil d'Ã©quipe : ses poids sont ceux du poste
            mine, balanced = row(pos, getattr(r, pos)), row(pos, "Balanced")
            if mine is not None and balanced is not None and getattr(r, pos) != "Balanced":
                team[pos] = (mine, balanced)
        out[r.Team] = team
    return out


YOUTH_PATH = "Rosters/team_youth.csv"       # Team, youth : préférence de composition automatique (0 vétérans ... 100 jeunes) : équipes en reconstruction, réglage du joueur
REBUILD_YOUTH = 85.0


def team_youth(path=YOUTH_PATH) -> Dict[str, float]:
    """{équipe: préférence jeunes / vétérans} des équipes qui en ont une (sinon c'est celle du head coach)."""
    if not os.path.exists(path):
        return {}
    df = pd.read_csv(path)
    return {r.Team: float(r.youth) for r in df.itertuples() if pd.notna(r.youth)}


def youth_bonus(ages, youth: float) -> pd.Series:
    """Points de sélection selon l'âge et la préférence du coach (youth 0 = vétérans, 100 = jeunes) : un coach « jeunes » pousse les moins de 27 ans, un coach « vétérans » les plus âgés."""
    return pd.Series(_youth_points(ages.astype(float), youth), index=ages.index)


def _youth_points(ages, youth: float) -> np.ndarray:
    return YOUTH_SELECTION * (float(youth) - 50.0) / 50.0 * np.interp(np.asarray(ages, dtype=float), YOUTH_CURVE_AGES, YOUTH_CURVE)


def philosophy_delta(g: pd.DataFrame, weights) -> pd.Series:
    """Note du joueur selon la philosophie de l'équipe moins sa note équilibrée (points ; > 0 : le profil colle à ce que le coordinateur recherche)."""
    data = _Position(g)
    rows = np.arange(len(g))
    return pd.Series(data.grade(weights[0], rows) - data.grade(weights[1], rows), index=g.index)


_COEF = {}


class _Position:
    """Joueurs d'un poste (toute la ligue, ou une équipe) : leur note selon chaque philosophie n'est calculée qu'une fois, puis partagée par les équipes qui l'appliquent."""

    def __init__(self, g: pd.DataFrame):
        self.g, self._grades, self._columns = g, {}, tuple(g.columns)

    def grade(self, w, rows) -> np.ndarray:
        """Note pondérée des lignes `rows` d'une équipe, au dernier chiffre près celle de DataFrame.sum(axis=1) : il départage deux joueurs interchangeables (garde droit ou gauche)."""
        if id(w) not in self._grades:
            key = (id(w), self._columns)
            if key not in _COEF:                              # la même pondération sert à toutes les équipes et à tous les chargements
                if len(_COEF) > 2000:
                    _COEF.clear()
                cols = [c for c in w.index if c in self.g.columns]
                _COEF[key] = (w, cols, w[cols].to_numpy(dtype=float), w[cols].sum())
            _, cols, coef, total = _COEF[key]
            points = self.g[cols].to_numpy(dtype=float) * coef
            missing = np.isnan(points)
            points = np.ascontiguousarray(np.where(missing, 0.0, points))
            seq = points[:, 0].copy() if points.shape[1] else np.zeros(len(points))
            for j in range(1, points.shape[1]):               # addition colonne par colonne (équipe complète) ...
                seq += points[:, j]
            self._grades[id(w)] = (w, seq / total, points.sum(axis=1) / total, missing.any(axis=1))      # ... ou ligne par ligne (joueur seul, valeurs absentes)
        _, seq, alone, missing = self._grades[id(w)]
        return alone[rows] if len(rows) == 1 or missing[rows].any() else seq[rows]


def _best_first(sel) -> np.ndarray:
    """Ordre décroissant, comme DataFrame.sort_values(ascending=False) (mêmes ex aequo), sans construire de DataFrame."""
    sel = np.asarray(sel, dtype=float)
    ok = np.flatnonzero(~np.isnan(sel))[::-1]
    return np.concatenate([ok[sel[ok].argsort(kind="quicksort")][::-1], np.flatnonzero(np.isnan(sel))])


def build_team(name: str, roster: pd.DataFrame, depth: Optional[pd.DataFrame] = None, coaches: Optional[Dict[str, Coach]] = None,
               mastery=None, traits=None, wear=None, body=None, morale=None, base_plays=None, philo=None, base_def=None, youth: Optional[float] = None) -> TeamSheet:
    """roster : lignes de l'équipe (player_id, name, position, grade + attributs). depth : composition choisie (position, rank, player_id)."""
    groups = {pos: (_Position(g), np.arange(len(g)), _records(g)) for pos, g in roster.groupby("position")}
    return _build_team(name, groups, depth, coaches, mastery, traits, wear, body, morale, base_plays, philo, base_def, youth)


def _build_team(name, groups, depth, coaches, mastery, traits, wear, body, morale, base_plays, philo, base_def, youth) -> TeamSheet:
    """groups : {poste: (_Position, lignes de l'équipe dans ce poste, ces lignes sous forme de dicts)}."""
    order = {}
    if depth is not None and len(depth) and "team" in depth.columns:
        for pos, g in depth[depth["team"] == name].groupby("position"):
            order[pos] = {pid: i for i, pid in enumerate(g.sort_values("rank")["player_id"])}
    players = {}
    hc = (coaches or {}).get("HC")
    pref = youth if youth is not None else (getattr(hc, "youth", 50.0) if hc is not None else 50.0)       # préférence de l'équipe (reconstruction, réglage du joueur) ou, à défaut, celle du head coach
    for pos, (data, where, rows) in groups.items():
        if pos in order:                                              # composition choisie : son ordre, puis la note
            rows = sorted(rows, key=lambda r: (order[pos].get(r["player_id"], 10_000), -r["grade"] if r["grade"] == r["grade"] else np.inf))
            players[pos] = [_player(r, mastery, traits, wear, body, morale) for r in rows]
            continue
        if pos in OFFENSE_POS or pos in DEFENSE_POS and base_def:     # composition automatique : talent ET maîtrise du playbook (base offensive, ou fronts, couvertures et blitzes de base)
            sel = np.array(_effective_grades(rows, mastery, (base_plays or []) if pos in OFFENSE_POS else base_def), dtype=float)
        else:
            sel = np.array([r["grade"] for r in rows], dtype=float)
        if philo and pos in philo:                                    # + philosophie de l'équipe (playbook des coordinateurs) et moral
            sel = sel + PHILOSOPHY_SELECTION_AT.get(pos, PHILOSOPHY_SELECTION) * (data.grade(philo[pos][0], where) - data.grade(philo[pos][1], where))
        if "age" in data.g.columns and pref != 50.0:
            sel = sel + _youth_points([r["age"] for r in rows], pref)
        if morale:
            sel = sel + MORALE_SELECTION * np.array([(morale.get(str(r["player_id"]), knowledge.MORALE_NEUTRAL) - knowledge.MORALE_NEUTRAL) * knowledge.MORALE_SLOPE for r in rows])
        best = _best_first(sel)
        if pos in roles.SLOTS and "role" in data.g.columns:           # composition automatique : chaque rôle à son emplacement
            picks = roles.auto_order(pos, [{"grade": float(sel[i]), "role": rows[i]["role"], "row": rows[i]} for i in best])      # l'ordre suit la note de sélection, le joueur garde sa vraie note
            rows = [p["row"] for p in picks]
        else:
            rows = [rows[i] for i in best]
        players[pos] = [_player(r, mastery, traits, wear, body, morale) for r in rows]
    coaches = coaches or {}
    extra = {k: v for k, v in coaches.items() if k not in ("HC", "OC", "DC")}
    return TeamSheet(name, players, coaches.get("HC", Coach()), coaches.get("OC", Coach()), coaches.get("DC", Coach()), extra, fb_order=list(order.get("FB", {})))


class _LazyTeams(dict):
    """{équipe: TeamSheet} dont les effectifs ne sont construits qu'à la première lecture (les clés, elles, sont connues d'emblée : sorted() et len() fonctionnent)."""

    def __init__(self, names, make):
        super().__init__({t: None for t in names})
        self._make = make

    def __getitem__(self, t):
        v = super().__getitem__(t)
        if v is None:
            v = self._make(t)
            super().__setitem__(t, v)
        return v

    def values(self):
        return [self[t] for t in self]

    def items(self):
        return [(t, self[t]) for t in self]


_LEAGUE = {"key": None, "teams": {}}
ST_READY_PATH = "Teams/st_readiness.csv"         # écrit par Game/training.py (préparation des équipes spéciales)
SIT_READY_PATH = "Teams/situational_readiness.csv"     # écrit par Game/training.py (préparation au football de situation, par côté)
SIT_FOCUS_PATH = "Teams/situational_focus.csv"         # écrit par Game/training.py (situation travaillée en priorité cette semaine, par équipe)


def load_sit_focus(path: str = SIT_FOCUS_PATH) -> Dict[str, str]:
    if not os.path.exists(path):
        return {}
    df = pd.read_csv(path).dropna()
    return dict(zip(df["Team"], df["situation"]))


def load_sit_readiness(path: str = SIT_READY_PATH) -> Dict[str, Dict[str, float]]:
    """{équipe: {offense: préparation, defense: préparation}} (vide si le fichier n'existe pas encore)."""
    if not os.path.exists(path):
        return {}
    df = pd.read_csv(path)
    out: Dict[str, Dict[str, float]] = {}
    for t, side, v in zip(df["Team"], df["side"], df["readiness"]):
        out.setdefault(t, {})[side] = float(v)
    return out


def load_team(name: str, roster_path="Rosters/full_roster.csv", coaches_dir="Coaches", depth_path="Rosters/depth_chart.csv", frame=None, alone=False) -> TeamSheet:
    """Charge (et met en cache) toutes les équipes depuis les CSV du jeu ; `clear_cache()` après un changement d'effectif.
    `frame` : effectif complet déjà en mémoire (coupes de la ligue, Rosters/rosters_functions.held_table), lu à la place du fichier.
    `alone` : ne prépare que cette équipe (l'appelant ne lira pas les autres avant que l'effectif ne change encore)."""
    mtime = lambda path: os.path.getmtime(path) if os.path.exists(path) else 0  # noqa: E731
    key = (name if alone else None, roster_path if frame is None else ("memory", frame.attrs.get("version", id(frame))), mtime(roster_path), mtime(depth_path), mtime(os.path.join(coaches_dir, "team_coaches.csv")), mtime(os.path.join(coaches_dir, "coaches.csv")), mtime(team_settings.PATH),
           mtime(knowledge.MASTERY_PATH), mtime(knowledge.TRAITS_PATH), mtime(ST_READY_PATH), mtime(SIT_READY_PATH), mtime(SIT_FOCUS_PATH), mtime(knowledge.STATUS_PATH), mtime(knowledge.CHEMISTRY_PATH), mtime(BASE_OFFENSE_PATH), mtime(BASE_DEFENSE_PATH), mtime(PHILOSOPHY_PATH), mtime(YOUTH_PATH), mtime("Rosters/st_depth.csv"), knowledge.modules_off())
    if _LEAGUE["key"] != key:
        from Players import spread
        frame = pd.read_csv(roster_path) if frame is None else frame
        wide = spread.is_wide(frame["grade"]) if "grade" in frame.columns else False               # l'échelle des notes se reconnaît sur toute la ligue
        frame = spread.engine_frame(roles.add_roles(frame[frame["Team"] == name] if alone else frame), wide)                  # même échelle de notes que l'ancien moteur
        depth = pd.read_csv(depth_path) if os.path.exists(depth_path) else None
        team_col = "Team"
        coaches = {t: {pos: replace(c) for pos, c in staff.items()} for t, staff in coach_table(coaches_dir).items()}      # des copies : un outil qui modifie un coach ne change pas la table
        mastery, traits, wear, body = knowledge.load_mastery(), knowledge.load_trait_overrides(), knowledge.load_wear(), knowledge.load_body()
        morale = knowledge.load_morale()
        base = load_base_offense()
        base_def = load_base_defense()
        philo = philosophy_weights()
        youth = team_youth()
        st_ready = dict(zip(*(lambda st: (st["Team"], st["readiness"]))(pd.read_csv(ST_READY_PATH)))) if os.path.exists(ST_READY_PATH) else {}
        sit_ready = load_sit_readiness()
        sit_focus = load_sit_focus()
        chem_all = knowledge.load_team_chemistry()
        records = _records(frame)
        groups: Dict[str, dict] = {t: {} for t in sorted(frame[team_col].dropna().unique())}
        for pos, g in frame.reset_index(drop=True).groupby("position"):
            data, rows_of = _Position(g), {}
            for j, t in enumerate(g[team_col]):
                rows_of.setdefault(t, []).append(j)
            for t, js in rows_of.items():
                if t in groups:
                    groups[t][pos] = (data, np.array(js), [records[g.index[j]] for j in js])

        def make(t):
            sheet = _build_team(t, groups[t], depth, coaches.get(t), mastery, traits, wear, body, morale, base.get(t), philo.get(t), base_def.get(t), youth.get(t))
            if t in st_ready:
                sheet.st_ready = float(st_ready[t])
            if t in sit_ready:
                sheet.sit_ready = dict(sit_ready[t])
            sheet.sit_focus = sit_focus.get(t)
            if t in chem_all:
                chem, lead = chem_all[t]
                sheet.chem_pts = max(-1.0, min(1.0, (chem - knowledge.CHEM_NEUTRAL) * knowledge.CHEM_SLOPE))
                sheet.lead = lead
            elif not knowledge.module_on(knowledge.CHEMISTRY):
                sheet.lead = knowledge.LEAD_AVERAGE
            return sheet

        _LEAGUE["teams"] = _LazyTeams(groups, make)             # une équipe n'est construite que quand on la demande (un match n'en utilise que deux sur 32)
        _LEAGUE["key"] = key
    return _LEAGUE["teams"][name]


_COACHES = {"key": None, "table": {}}


def coach_table(coaches_dir="Coaches") -> Dict[str, Dict[str, Coach]]:
    """{équipe: {poste: Coach}} sans reconstruire les effectifs (load_team les rebuilt dès qu'un fichier de statut change) ; rechargé si les coachs changent."""
    paths = [os.path.join(coaches_dir, "team_coaches.csv"), os.path.join(coaches_dir, "coaches.csv")]
    key = tuple(os.path.getmtime(p) if os.path.exists(p) else 0 for p in paths + [team_settings.PATH])
    if _COACHES["key"] != key:
        _COACHES.update(key=key, table=_with_playbook_choice(_load_coaches(coaches_dir)))
    return _COACHES["table"]


# ce que le head coach impose avec son playbook : le système et les tendances ; le coordinateur garde son nom et ses compétences (il appelle et enseigne)
PLAYBOOK_SIDES = {"offense": ("OC", ("run_pass", "pass_depth", "trick_plays", "tempo")), "defense": ("DC", ("blitz", "man_zone"))}


def _with_playbook_choice(table):
    """Vous êtes head coach et avez choisi votre playbook d'un côté : le coordinateur fait jouer le vôtre. Un playbook que vous avez créé s'applique tant que
    son auteur (head coach ou coordinateur) est en poste."""
    for team, staff in table.items():
        cfg = team_settings.get(team)
        choice, designs = cfg.get("playbook_choice") or {}, cfg.get("playbook_design") or {}
        for side, (role, tendencies) in PLAYBOOK_SIDES.items():
            c, hc, coordinator = choice.get(side), staff.get("HC"), staff.get(role)
            if c and c.get("from") == "HC" and hc and coordinator and hc.name == c.get("hc"):
                staff[role] = replace(coordinator, scheme=c["scheme"], book=hc.name, **{k: getattr(hc, k) for k in tendencies})
            d, runs = designs.get(side), staff.get(role)
            if d and runs and d.get("owner") == (runs.book or runs.name):
                staff[role] = replace(runs, scheme=d["scheme"], design=d, **{k: v for k, v in d.get("tend", {}).items() if k in tendencies})
    return table


def clear_cache():
    _COACHES.update(key=None, table={})
    _LEAGUE.update(key=None, teams={})


def _load_coaches(folder) -> Dict[str, Dict[str, Coach]]:
    out: Dict[str, Dict[str, Coach]] = {}
    path_t, path_c = os.path.join(folder, "team_coaches.csv"), os.path.join(folder, "coaches.csv")
    if not (os.path.exists(path_t) and os.path.exists(path_c)):
        return out
    tc, cc = pd.read_csv(path_t), pd.read_csv(path_c).drop_duplicates("coach_id").set_index("coach_id")
    for r in tc[tc["Position"].isin(["HC", "OC", "DC", "QB", "RB", "WR", "TE", "OL", "DL", "LB", "DB", "ST"])].itertuples():
        if r.Coach in cc.index:
            out.setdefault(r.Team, {})[r.Position] = _coach(cc.loc[r.Coach].to_dict() | {"name": cc.loc[r.Coach].get("name", "?")})
    return out


DEFAULT_COLORS = ("#3b82f6", "#ef4444")


def team_colors(path="Teams/team_info.csv", static="utils/team_colors.csv") -> Dict[str, Dict[str, str]]:
    """
    Couleurs des équipes : {équipe: {primary, secondary}}. Elles vivent dans utils/team_colors.csv (les presets de partie remplacent
    Teams/team_info.csv, qui peut donc ne pas les avoir) ; les colonnes PrimaryColor / SecondaryColor de Teams/team_info.csv ont priorité si présentes.
    """
    out = {}
    for source in (static, path):
        if not os.path.exists(source):
            continue
        df = pd.read_csv(source, sep=";")
        if "PrimaryColor" not in df.columns:
            continue
        for r in df.to_dict("records"):
            p, s = r.get("PrimaryColor"), r.get("SecondaryColor")
            if isinstance(p, str) and p.startswith("#"):
                out[str(r["Team"])] = {"primary": p, "secondary": s if isinstance(s, str) and s.startswith("#") else "#ffffff"}
    return out
