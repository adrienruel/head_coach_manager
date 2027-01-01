"""
Modèle des entraîneurs (logique pure) : attributs, rôles, philosophies, schémas, physio.

ATTRIBUTS (0-100)
  team_chemistry       moral de l'équipe
  play_calling         efficacité des jeux appelés
  gameplanning         préparation de la stratégie avant le match
  discipline           pénalités évitées
  teaching             vitesse d'apprentissage du playbook
  player_developpement progression des joueurs (nom historique du fichier, conservé)

RÔLES ET INFLUENCE (ROLE_WEIGHTS)
  HC        influence tout sauf player_developpement et play_calling
  COORD     (OC / DC) tout en faible quantité, sauf gameplanning et play_calling en grande quantité, pas de développement
  POSITION  (coachs de poste QB RB WR TE OL DL LB DB et coordinateur ST) beaucoup player_developpement et teaching, un peu
            discipline et team_chemistry, rien d'autre
Un coach peut tenir plusieurs rôles (HC + OC, DC + coach LB...) : les rôles inférieurs subissent MULTI_ROLE_PENALTY.
Chaque coach a un poste de prédilection (`position`) et éventuellement un second (`secondary position`, malus SECONDARY_PENALTY).

PHILOSOPHIES (0-100) : run_pass (0 = très course, 100 = très passe), aggressiveness (4e essais, 2 points), trick_plays,
blitz (0 = prudent, 100 = blitz permanent), man_zone (0 = zone, 100 = individuelle), tempo (rythme, hurry-up),
pass_depth (0 = passes courtes, 100 = jeu profond). Elles découlent du schéma (centre) avec une part personnelle.

POTENTIEL ET PROGRESSION
  Chaque attribut a un potentiel (`pot_<attribut>`) : plus le coach est jeune, plus l'écart est grand. Chaque saison le coach
  se rapproche de son potentiel ; la vitesse dépend du teaching de ses mentors : le head coach et, selon son rôle, le
  coordinateur de son côté du ballon (OC pour l'attaque, DC pour la défense) ; leur player development ne compte pas.
  Un coach sans mentor (head coach, sans emploi) progresse seul, nettement plus lentement : c'est le handicap d'un coach trop
  jeune sans entourage. Au-delà de 62 ans les attributs reculent légèrement.

PHYSIO : recovery, injury_prevention, cardio (endurance), team_chemistry.
"""
import zlib

import numpy as np
import pandas as pd

ATTRS = ["team_chemistry", "play_calling", "gameplanning", "discipline", "teaching", "player_developpement"]
ROLE_WEIGHTS = {
    "HC": {"team_chemistry": 1.0, "gameplanning": 1.0, "discipline": 1.0, "teaching": 1.0, "play_calling": 0.0, "player_developpement": 0.0},
    "COORD": {"play_calling": 3.0, "gameplanning": 3.0, "team_chemistry": 0.5, "discipline": 0.5, "teaching": 0.5, "player_developpement": 0.0},
    "POSITION": {"player_developpement": 3.0, "teaching": 3.0, "discipline": 0.5, "team_chemistry": 0.5, "play_calling": 0.0, "gameplanning": 0.0},
}
ROLE_OF = {"HC": "HC", "OC": "COORD", "DC": "COORD", "ST": "POSITION",
           **{p: "POSITION" for p in ("QB", "RB", "WR", "TE", "OL", "DL", "LB", "DB")}}
SPECIAL_ROLES = ("SCOUT", "PHYSIO")
ROLE_ORDER = {"HC": 0, "COORD": 1, "POSITION": 2}
MULTI_ROLE_PENALTY = 0.92          # multiplicateur des attributs sur un rôle inférieur cumulé avec un rôle supérieur
SECONDARY_PENALTY = 0.90           # multiplicateur quand un coach de poste entraîne son poste secondaire
OFFENSE_POSITIONS = ["QB", "RB", "WR", "TE", "OL"]
DEFENSE_POSITIONS = ["DL", "LB", "DB"]
PHILOSOPHY = ["run_pass", "aggressiveness", "trick_plays", "blitz", "man_zone", "tempo", "pass_depth"]
NEUTRAL = {k: 50.0 for k in PHILOSOPHY}

# schéma -> centre des philosophies concernées (les autres restent neutres)
OFFENSE_SCHEMES = {
    "West Coast": {"run_pass": 62, "pass_depth": 25, "tempo": 50, "trick_plays": 40},
    "Air Coryell": {"run_pass": 72, "pass_depth": 88, "tempo": 50, "trick_plays": 55, "aggressiveness": 62},
    "Air Raid / Spread": {"run_pass": 82, "pass_depth": 62, "tempo": 82, "trick_plays": 55, "aggressiveness": 58},
    "Erhardt-Perkins": {"run_pass": 50, "pass_depth": 50, "tempo": 45, "trick_plays": 45},
    "Wide Zone (Shanahan)": {"run_pass": 40, "pass_depth": 55, "tempo": 50, "trick_plays": 62},
    "Power Run": {"run_pass": 22, "pass_depth": 40, "tempo": 30, "trick_plays": 35, "aggressiveness": 42},
    "Option / RPO": {"run_pass": 35, "pass_depth": 45, "tempo": 68, "trick_plays": 70},
    "Run n Shoot": {"run_pass": 82, "pass_depth": 58, "tempo": 60, "trick_plays": 42, "aggressiveness": 65},
}
DEFENSE_SCHEMES = {
    "4-3 Under": {"blitz": 45, "man_zone": 35},
    "3-4 Base": {"blitz": 60, "man_zone": 40},
    "Tampa 2": {"blitz": 22, "man_zone": 8},
    "Cover 3 (Seattle)": {"blitz": 35, "man_zone": 25},
    "Fangio (Cover 6)": {"blitz": 40, "man_zone": 45},
    "Press Man": {"blitz": 55, "man_zone": 92},
    "46 Pressure": {"blitz": 90, "man_zone": 65},
    "Multiple (Hybrid)": {"blitz": 50, "man_zone": 50},
}
ST_SCHEMES = {"Standard": {}}
SCHEMES = {"OFF": OFFENSE_SCHEMES, "DEF": DEFENSE_SCHEMES, "ST": ST_SCHEMES}
LEGACY_SCHEMES = {"Vertical Passing": "Air Coryell", "Option": "Option / RPO", "Power Running": "Power Run", "West Coast": "West Coast",
                  "Cover 3": "Cover 3 (Seattle)", "Man to Man": "Press Man", "Cover 2/4": "Tampa 2", "Heavy Blitz": "46 Pressure"}
PERSONAL_SD = 12.0
ATTRIBUTE_CEILING = 95             # plafond des attributs et des potentiels à la génération
POTENTIAL_COLUMNS = ["pot_" + a for a in ATTRS]
ALONE_RATE = 0.08                  # part de l'écart au potentiel comblée chaque année sans mentor
MENTOR_RATE = 0.30                 # part supplémentaire avec des mentors de teaching 100
DECLINE_AGE = 62
HC_MENTOR_SHARE = 0.6              # poids du head coach parmi les mentors (le reste : le coordinateur)
MAIN_COLUMNS = ["name", "age", "position", "secondary position", "scheme"] + ATTRS + POTENTIAL_COLUMNS + PHILOSOPHY
PHYSIO_ATTRS = ["recovery", "injury_prevention", "cardio", "team_chemistry"]


def side_of(position):
    return "OFF" if position in OFFENSE_POSITIONS else ("DEF" if position in DEFENSE_POSITIONS else "ST")


def role_rating(attrs, role):
    """Note d'un coach (dict / Series d'attributs) pour un rôle : moyenne pondérée par l'influence du rôle."""
    w = ROLE_WEIGHTS[ROLE_OF.get(role, role)]
    total = sum(w.values())
    return float(sum(float(attrs[a]) * w[a] for a in ATTRS) / total)


def effective_attributes(attrs, roles_held, role):
    """
    Attributs réellement apportés par un coach sur `role` quand il tient `roles_held` (ex. ["HC", "OC"]) : le rôle le plus
    élevé est tenu normalement, les rôles inférieurs avec MULTI_ROLE_PENALTY.
    """
    kinds = sorted({ROLE_OF.get(r, r) for r in roles_held}, key=lambda k: ROLE_ORDER[k])
    penalty = 1.0 if not kinds or ROLE_OF.get(role, role) == kinds[0] else MULTI_ROLE_PENALTY
    return {a: float(attrs[a]) * penalty for a in ATTRS}


def specialty_multiplier(position, primary, secondary):
    """1,0 sur le poste de prédilection, SECONDARY_PENALTY sur le second, 0,8 sur un autre poste du même côté du ballon."""
    if position == primary:
        return 1.0
    if secondary and position == secondary:
        return SECONDARY_PENALTY
    return 0.8 if side_of(position) == side_of(primary) else 0.6


def fit_multiplier(role, primary, secondary):
    """
    Adéquation d'un coach à un rôle : poste de prédilection / secondaire pour un coach de poste, bon côté du ballon pour un
    coordinateur. Les scouts ne coachent pas et les coachs ne scoutent pas (-1 : candidat exclu).
    """
    if role in SPECIAL_ROLES or primary in SPECIAL_ROLES:          # scout, physio : ni coachs ni interchangeables
        return 1.0 if role == primary else -1.0
    if role in OFFENSE_POSITIONS + DEFENSE_POSITIONS:
        return specialty_multiplier(role, primary, secondary)
    if role == "OC":
        return 1.0 if side_of(primary) == "OFF" else 0.6
    if role == "DC":
        return 1.0 if side_of(primary) == "DEF" else 0.6
    if role == "ST":
        return 1.0 if primary == "ST" else 0.6
    return 1.0                                                      # head coach : n'importe quel profil


def fit_rating(attrs, role, primary, secondary, roles_held=()):
    """Note d'un coach pour un rôle : note pondérée du rôle (avec malus de cumul) x adéquation au poste."""
    if role == "SCOUT":
        from Coaches import scout_model
        return scout_model.overall(attrs)
    if role == "PHYSIO":
        from Coaches import scout_model
        return scout_model.physio_overall(attrs)
    held = list(roles_held)
    effective = effective_attributes(attrs, held + [role], role) if held else attrs
    return float(role_rating(effective, role) * fit_multiplier(role, primary, secondary))


# --- Motivation d'un coach et marché de l'emploi
MOTIVATIONS = ["money", "winning", "fit", "security"]          # argent, niveau de l'équipe, philosophie proche, contrat long
MOTIVATION_LABELS = {"money": "Money", "winning": "Winning team", "fit": "Philosophy", "security": "Safety"}
MAIN_WEIGHT, OTHER_WEIGHT = 0.55, 0.15
PLAYED_PRO_RATE = 0.45             # part des coachs inventés qui ont été joueurs professionnels (les retraités le sont tous)
ROLE_SALARY = {"HC": (2.0e6, 14.0e6), "OC": (0.8e6, 5.0e6), "DC": (0.8e6, 5.0e6), "ST": (0.4e6, 1.6e6), "SCOUT": (0.4e6, 1.8e6), "PHYSIO": (0.3e6, 1.4e6)}
POSITION_SALARY = (0.35e6, 2.0e6)
# Un coach de poste vaut ce qu'il apporte à la progression de son groupe, donc ce que pèse ce groupe : points par match pour +5 d'attributs sur tout le groupe, mesurés
# dans le moteur (QB 2,8 ; RB 1,9 ; WR 1,8 ; TE 0,6 ; OL 5,0 ; DL 3,0 ; LB 4,1 ; DB 4,0, moyenne des deux moteurs). Le salaire suit la racine du rapport à la moyenne (2,8).
POSITION_IMPORTANCE = {"QB": 2.8, "RB": 1.9, "WR": 1.8, "TE": 0.6, "OL": 5.0, "DL": 3.0, "LB": 4.1, "DB": 4.0}
IMPORTANCE_MEAN = 2.8


def position_salary_factor(role):
    imp = POSITION_IMPORTANCE.get(role)
    return 1.0 if imp is None else float(np.sqrt(imp / IMPORTANCE_MEAN))
STAFF_BUDGET_2025 = 32.0e6
CAP_GROWTH = 0.07
PHILOSOPHY_DIMS = {"OFF": ["run_pass", "tempo", "pass_depth", "aggressiveness"], "DEF": ["blitz", "man_zone", "aggressiveness"],
                   "ST": ["aggressiveness", "trick_plays"]}


def motivation_weights(main):
    """Poids des quatre motivations d'un coach : une dominante (55 %), les autres à 15 %."""
    return {m: (MAIN_WEIGHT if m == main else OTHER_WEIGHT) for m in MOTIVATIONS}


def assign_motivation(rng):
    return str(rng.choice(MOTIVATIONS, p=[0.30, 0.30, 0.20, 0.20]))


def inflation(year):
    return (1 + CAP_GROWTH) ** (int(year) - 2025)


def ask_salary(rating, role, year):
    """Salaire annuel demandé pour un rôle d'après la note du coach (inflation comprise)."""
    lo, hi = ROLE_SALARY.get(role, POSITION_SALARY)
    if role not in ROLE_SALARY:
        lo, hi = lo * position_salary_factor(role), hi * position_salary_factor(role)
    x = float(np.clip((float(rating) - 45.0) / 50.0, 0.0, 1.0)) ** 1.5
    return float(round((lo + (hi - lo) * x) * inflation(year), -3))


def staff_budget(year):
    return float(round(STAFF_BUDGET_2025 * inflation(year), -3))


def alignment(coach, reference, role):
    """Proximité (0 à 1) des philosophies d'un coach avec celles d'un coach de référence (le head coach de l'équipe)."""
    if reference is None or role in SPECIAL_ROLES:
        return 0.5
    if role == "OC" or role in OFFENSE_POSITIONS:
        dims = PHILOSOPHY_DIMS["OFF"]
    elif role == "DC" or role in DEFENSE_POSITIONS:
        dims = PHILOSOPHY_DIMS["DEF"]
    else:
        dims = PHILOSOPHY_DIMS["ST"]
    gap = np.mean([abs(float(coach[d]) - float(reference[d])) for d in dims])
    return float(np.clip(1.0 - gap / 60.0, 0.0, 1.0))


def utility(motivation, salary, ask, years, appeal, align):
    """
    Attrait d'une offre pour un coach (0 à 1) : argent (0 à 70 % sous la demande, 1 à 150 %), niveau de l'équipe (`appeal`),
    philosophie proche du head coach (`align`) et durée du contrat, pondérés par sa motivation.
    """
    w = motivation_weights(motivation)
    money = float(np.clip((float(salary) / max(float(ask), 1.0) - 0.7) / 0.8, 0.0, 1.0))
    security = (int(years) - 1) / 4.0
    return float(w["money"] * money + w["winning"] * float(appeal) + w["fit"] * float(align) + w["security"] * security)


def reservation(rating, round_no):
    """Seuil d'attrait en dessous duquel un coach refuse : plus exigeant s'il est bon, plus souple à chaque tour."""
    base = 0.38 + 0.22 * float(np.clip((float(rating) - 50.0) / 45.0, 0.0, 1.0))
    return float(base - 0.05 * (int(round_no) - 1))


def refusal_reason(motivation):
    return {"money": "wants a better salary", "winning": "prefers a more competitive team",
            "fit": "doesn't believe in your playing philosophy", "security": "wants a longer contract"}[motivation]


def philosophy_for(scheme, side, rng):
    """Philosophies d'un coach : centre du schéma + part personnelle (écart-type PERSONAL_SD)."""
    centers = dict(NEUTRAL)
    centers.update(SCHEMES.get(side, {}).get(scheme, {}))
    return {k: float(np.clip(round(v + rng.normal(0, PERSONAL_SD)), 0, 100)) for k, v in centers.items()}


def _attributes(age, rng):
    """Attributs de base (moyenne ~65), un profil dominant (enseignant, tacticien, meneur d'hommes) et un peu d'expérience."""
    base = rng.normal(64, 14, size=len(ATTRS))
    base += 0.15 * (age - 50)
    kind = rng.choice(["teacher", "tactician", "leader", "none"], p=[0.25, 0.25, 0.25, 0.25])
    boost = {"teacher": ["player_developpement", "teaching"], "tactician": ["play_calling", "gameplanning"],
             "leader": ["team_chemistry", "discipline"], "none": []}[kind]
    for i, a in enumerate(ATTRS):
        if a in boost:
            base[i] += rng.uniform(8, 16)
    return {a: int(np.clip(round(v), 25, ATTRIBUTE_CEILING)) for a, v in zip(ATTRS, base)}


def potential_gap(age, rng):
    """Écart entre l'attribut actuel et son potentiel : grand chez un jeune coach, presque nul après 55 ans."""
    if age <= 35:
        return float(rng.uniform(10, 28))
    if age <= 45:
        return float(rng.uniform(5, 18))
    if age <= 55:
        return float(rng.uniform(2, 10))
    return float(rng.uniform(0, 4))


def potentials_for(attrs, age, rng):
    return {"pot_" + a: int(min(ATTRIBUTE_CEILING, round(float(attrs[a]) + potential_gap(age, rng)))) for a in ATTRS}


def mentor_teaching(role, mentors):
    """
    Teaching des mentors d'un coach : `mentors` = {"HC": teaching ou None, "OC": ..., "DC": ...} (hors lui-même).
    Retourne None s'il n'en a pas (il progresse seul). Le coordinateur compte pour 40 % (OC pour l'attaque, DC pour la défense).
    """
    coord = "OC" if role in OFFENSE_POSITIONS or role == "OC" else ("DC" if role in DEFENSE_POSITIONS or role == "DC" else None)
    if role == "HC":
        return None
    parts = []
    if mentors.get("HC") is not None:
        parts.append((HC_MENTOR_SHARE, float(mentors["HC"])))
    if coord and role not in ("OC", "DC") and mentors.get(coord) is not None:
        parts.append((1 - HC_MENTOR_SHARE, float(mentors[coord])))
    if not parts:
        return None
    total = sum(w for w, _ in parts)
    return sum(w * v for w, v in parts) / total


def progress_attributes(attrs, pots, age, mentor_teach, rng):
    """
    Attributs de l'année suivante : chaque attribut comble une part de l'écart à son potentiel (ALONE_RATE seul, jusqu'à
    ALONE_RATE + MENTOR_RATE avec des mentors de teaching 100), avec du hasard, sans jamais dépasser le potentiel.
    Au-delà de DECLINE_AGE les attributs reculent de 0 à 2 points.
    """
    rate = ALONE_RATE + (0.0 if mentor_teach is None else MENTOR_RATE * float(np.clip(mentor_teach, 0, 100)) / 100.0)
    out = {}
    for a in ATTRS:
        cur, pot = float(attrs[a]), float(pots["pot_" + a])
        gain = max(0.0, pot - cur) * rate * float(rng.uniform(0.5, 1.5)) * ceiling_factor(cur)
        value = cur + int(gain) + (1 if rng.random() < gain - int(gain) else 0)
        if age >= DECLINE_AGE:
            value -= int(rng.integers(0, 3))
        out[a] = int(np.clip(value, 20, min(99, max(pot, cur))))
    return out


TARGET_MEAN = 67.0                 # moyenne visée de chaque attribut sur l'ensemble des coachs (entretenue chaque année)
MAX_NORMALIZATION_SHIFT = 2        # décalage maximal par an
SOFT_CEILING = 96                  # la progression ralentit en approchant de ce niveau
RETIREE_POSITION = {"QB": "QB", "RB": "RB", "WR": "WR", "TE": "TE", "OL": "OL", "DL": "DL", "LB": "LB", "CB": "DB", "S": "DB",
                    "K": "ST", "P": "ST"}


def ceiling_factor(value):
    """Ralentit la progression près du plafond : un attribut à 90 gagne ~4 fois moins vite qu'un attribut à 60."""
    return float(np.clip((SOFT_CEILING - float(value)) / 25.0, 0.15, 1.0))


def normalize_frame(df, rng):
    """
    Entretien annuel : ramène la moyenne de chaque attribut (et de son potentiel) vers TARGET_MEAN, de MAX_NORMALIZATION_SHIFT
    points au plus par an, pour que les coachs ne dérivent pas vers 99 (progression et potentiels pèsent toujours vers le haut).
    """
    df = df.copy()
    for a in ATTRS:
        shift = float(np.clip(TARGET_MEAN - df[a].mean(), -MAX_NORMALIZATION_SHIFT, MAX_NORMALIZATION_SHIFT))
        if abs(shift) < 0.05:
            continue
        base = np.floor(shift)
        move = base + (rng.random(len(df)) < shift - base)
        df[a] = np.clip(df[a] + move, 20, ATTRIBUTE_CEILING).astype(int)
        df["pot_" + a] = np.clip(np.maximum(df["pot_" + a] + move, df[a]), 20, ATTRIBUTE_CEILING).astype(int)
    return df


def progress_frame(df, mentor_by_id, rng):
    """Progression annuelle de tous les coachs puis normalisation. mentor_by_id : {coach_id: teaching des mentors ou None}."""
    df = df.copy()
    for i, c in df.iterrows():
        new = progress_attributes(c, c, int(c["age"]), mentor_by_id.get(c["coach_id"]), rng)
        for a, v in new.items():
            df.at[i, a] = v
    return normalize_frame(df, rng)


def coach_from_player(player, rng, coach_id=None):
    """
    Coach issu d'un joueur retraité (dict : name, position, age, grade, drive) : même poste (CB/S -> DB, K/P -> ST), âge du
    joueur. Un ancien joueur marquant (bien noté) a plus de team_chemistry, un joueur de caractère (drive) plus de discipline,
    un QB / LB / S plus de play_calling ; son enseignement n'est pas meilleur que celui des autres.
    """
    position = RETIREE_POSITION.get(player["position"], "ST")
    side = side_of(position)
    coach = generate_coach(side, rng, player["name"], coach_id)
    coach["position"] = position
    if coach["secondary position"] == position:
        coach["secondary position"] = ""
    coach["age"] = int(player["age"])
    bonus = {}
    grade = player.get("grade")
    if grade is not None and not pd.isna(grade):
        bonus["team_chemistry"] = float(np.clip((float(grade) - 70) * 0.5, 0, 8))
    drive = player.get("drive")
    if drive is not None and not pd.isna(drive):
        bonus["discipline"] = float(np.clip((float(drive) - 60) * 0.2, 0, 6))
    if player["position"] in ("QB", "LB", "S"):
        bonus["play_calling"] = 4.0
    for a, b in bonus.items():
        coach[a] = int(min(ATTRIBUTE_CEILING, coach[a] + round(b)))
        coach["pot_" + a] = int(min(ATTRIBUTE_CEILING, max(coach["pot_" + a], coach[a])))
    coach["former_player_id"] = str(player.get("player_id", ""))
    coach["played_pro"] = True
    return coach


def generate_coach(side, rng, name, coach_id=None):
    """Un coach de la `side` ("OFF", "DEF" ou "ST") : dict avec tous les champs de MAIN_COLUMNS (+ coach_id si fourni)."""
    age = int(rng.integers(30, 80))
    if side == "ST":
        position, secondary = "ST", ""
    else:
        pool = OFFENSE_POSITIONS if side == "OFF" else DEFENSE_POSITIONS
        position = str(rng.choice(pool))
        others = [p for p in pool if p != position]
        secondary = "" if rng.random() < 0.3 else str(rng.choice(others))       # un seul poste possible
    scheme = str(rng.choice(list(SCHEMES[side])))
    coach = {"name": name, "age": age, "position": position, "secondary position": secondary, "scheme": scheme,
             **_attributes(age, rng)}
    coach.update(potentials_for(coach, age, rng))
    coach.update(philosophy_for(scheme, side, rng))
    coach["motivation"] = assign_motivation(rng)
    coach["played_pro"] = bool(rng.random() < PLAYED_PRO_RATE)
    if coach_id:
        coach["coach_id"] = coach_id
    return coach


def generate_physio(rng, name, physio_id=None):
    """Un physio (poste "PHYSIO" du staff) : guérison, prévention, endurance et moral ; mêmes champs d'embauche que les coachs."""
    age = int(rng.integers(28, 70))
    base = rng.normal(64, 14, size=len(PHYSIO_ATTRS)) + 0.1 * (age - 45)
    out = {"name": name, "age": age, **{a: int(np.clip(round(v), 25, ATTRIBUTE_CEILING)) for a, v in zip(PHYSIO_ATTRS, base)}}
    if physio_id:
        out["physio_id"] = physio_id
        out["coach_id"] = physio_id
    out.update({"position": "PHYSIO", "secondary position": "", "scheme": "Physio", "motivation": assign_motivation(rng),
                "played_pro": False, "former_player_id": ""})
    return out


def upgrade_frame(df):
    """
    Passe d'anciens coachs au modèle complet, de façon reproductible (graine = coach_id) : anciens schémas convertis,
    gameplanning proche du jeu d'appel, philosophies tirées du schéma, potentiels selon l'âge. Idempotent.
    """
    df = df.copy()
    df = df.drop(columns=[c for c in df.columns if str(c).startswith("Unnamed")], errors="ignore")
    if not ("gameplanning" in df.columns and all(p in df.columns for p in PHILOSOPHY)):
        rows = []
        for _, r in df.iterrows():
            rng = np.random.default_rng(zlib.crc32(str(r["coach_id"]).encode()))
            side = side_of(r["position"])
            scheme = LEGACY_SCHEMES.get(r["scheme"], r["scheme"])
            if scheme not in SCHEMES[side]:
                scheme = str(rng.choice(list(SCHEMES[side])))
            gp = int(np.clip(round(0.6 * float(r["play_calling"]) + 0.4 * float(r["discipline"]) + rng.normal(0, 8)), 25, 99))
            rows.append({"scheme": scheme, "gameplanning": gp, **philosophy_for(scheme, side, rng)})
        new = pd.DataFrame(rows, index=df.index)
        for col in new.columns:
            df[col] = new[col]
    if "motivation" not in df.columns or "played_pro" not in df.columns:
        extra = []
        for _, r in df.iterrows():
            rng = np.random.default_rng(zlib.crc32(("mot" + str(r["coach_id"])).encode()))
            pro = bool(isinstance(r.get("former_player_id"), str) and r.get("former_player_id")) or bool(rng.random() < PLAYED_PRO_RATE)
            extra.append({"motivation": assign_motivation(rng), "played_pro": pro})
        extra = pd.DataFrame(extra, index=df.index)
        for col in extra.columns:
            if col not in df.columns:
                df[col] = extra[col]
    if "former_player_id" not in df.columns:
        df["former_player_id"] = ""
    df["former_player_id"] = df["former_player_id"].fillna("")
    if not all(c in df.columns for c in POTENTIAL_COLUMNS):
        rows = []
        for _, r in df.iterrows():
            rng = np.random.default_rng(zlib.crc32(("pot" + str(r["coach_id"])).encode()))
            rows.append(potentials_for(r, int(r["age"]), rng))
        pot = pd.DataFrame(rows, index=df.index)
        for col in pot.columns:
            df[col] = pot[col]
    return df
