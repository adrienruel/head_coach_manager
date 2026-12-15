"""
Développement des joueurs : l'effet des coachs et de la mentalité sur la trajectoire.

Rien n'est "étiqueté" : un bust ou un gem est un joueur dont la trajectoire réelle s'écarte de ce qu'on
attendait de lui à son arrivée dans la ligue. Les causes sont des mécanismes réels, cumulés année après année :
  - coach : qualité du staff de l'équipe pour son poste (coach de poste, coordinateur, head coach)
  - drive : état d'esprit / éthique de travail du joueur (trait caché, invisible pour les scouts)
  - luck  : aléa (blessures, opportunités, rôle...)
Chaque année, la somme pondérée de ces trois termes (`dev`) :
  1. déplace le potentiel des jeunes joueurs (leur plafond monte ou s'érode) ;
  2. amplifie ou réduit leurs progressions positives.
`bust_gem_report` relit ensuite les cumuls pour dire *pourquoi* un joueur a déçu ou surpris.
"""
import numpy as np
import pandas as pd

FIXED_TRAITS = ("size", "durability")          # jamais de progression ni de potentiel (voir Players/players_progression.FIXED_TRAITS)

# --- pondérations des trois composantes (chacune ~ N(0,1) avant pondération)
COACH_W = 0.50
DRIVE_W = 0.10                # le drive pèse peu sur le plafond : son rôle principal est la vitesse de progression (DRIVE_SPEED)
LUCK_W = 0.50

# --- effets
POTENTIAL_SHIFT_SCALE = 3.5   # points de potentiel par unité de dev et par an (fenêtre de développement)
GROWTH_SENSITIVITY = 0.30     # +30 % de progression par unité de dev
DRIVE_SPEED = 0.70            # +35 % de progression par écart-type de drive (drive 90 : x1,7 ; drive 30 : x0,5, plancher du multiplicateur), en plus de l'effet de dev
GROWTH_MIN_MULT, GROWTH_MAX_MULT = 0.3, 2.2   # bornes du multiplicateur de progression : le drive est le facteur dominant (drive 90 : x2,2 ; drive 30 : x0,3)
UNSIGNED_COACH_TERM = -0.5    # pas d'équipe = pas de staff qui développe le joueur
CATEGORY_SCALE = {"physical": 0.5, "technical": 1.0, "mental": 1.0}

# --- bust / gem
EXPECTED_REALIZATION = 0.7    # part de l'écart actuel -> potentiel qu'on s'attend à voir réalisée
EXPECTED_YEARS = 4            # nombre d'années pour réaliser cet écart
MIN_YEARS_FOR_REPORT = 2
MIN_CAUSE_STRENGTH = 0.4      # sous ce cumul (en unités de dev), aucune cause ne ressort : "unclear"

HIDDEN_COLUMNS = ["drive", "dev_coach_cum", "dev_drive_cum", "dev_luck_cum"]

_DEF_POSITIONS = {"DL", "LB", "CB", "S"}
_POSITION_GROUP = {"CB": "DB", "S": "DB", "K": "ST", "P": "ST", "LS": "ST"}


def generate_drive(n):
    """Trait caché 'drive' (état d'esprit), moyenne 60."""
    return np.clip(np.random.normal(60, 15, n), 20, 99).round().astype(int)


def ensure_hidden_columns(ratings):
    """Ajoute les colonnes cachées manquantes (joueurs créés avant l'introduction du développement)."""
    if "drive" not in ratings.columns:
        ratings["drive"] = generate_drive(len(ratings))
    missing = ratings["drive"].isna()
    if missing.any():
        ratings.loc[missing, "drive"] = generate_drive(missing.sum())
    for col in HIDDEN_COLUMNS[1:]:
        if col not in ratings.columns:
            ratings[col] = 0.0
        ratings[col] = ratings[col].fillna(0.0)
    return ratings


def window(age):
    """Fenêtre de développement : plein effet jusqu'à 23 ans, moitié à 24-25, rien ensuite."""
    age = np.asarray(age)
    return np.where(age <= 23, 1.0, np.where(age <= 25, 0.5, 0.0))


def coach_quality_by_player(ratings, roster_table, teams_info, team_coaches, coaches):
    """
    Qualité de développement dont bénéficie chaque joueur (NaN si sans contrat) :
    50 % coach de poste (développement), 20 % coach de poste (pédagogie),
    15 % coordinateur (pédagogie), 15 % head coach (discipline + cohésion).
    roster_table['team'] est l'index de l'équipe dans team_info.
    """
    names = teams_info["Team"].tolist()
    rt = roster_table.copy()
    rt["Team"] = rt["team"].astype(int).map(lambda i: names[i] if 0 <= i < len(names) else None)

    c = coaches.drop_duplicates("coach_id").set_index("coach_id")
    tc = team_coaches.copy()
    tc["dev"] = tc["Coach"].map(c["player_developpement"])
    tc["teach"] = tc["Coach"].map(c["teaching"])
    tc["hc"] = (tc["Coach"].map(c["discipline"]) + tc["Coach"].map(c["team_chemistry"])) / 2
    lookup = {(r.Team, r.Position): r for r in tc.itertuples()}

    pos = ratings.set_index("player_id")["position"]
    team_of = rt.drop_duplicates("player").set_index("player")["Team"]
    quality = pd.Series(np.nan, index=ratings["player_id"])
    for pid, position in pos.items():
        team = team_of.get(pid)
        if team is None or pd.isna(team):
            continue
        group = _POSITION_GROUP.get(position, position)
        coord = "ST" if group == "ST" else ("DC" if position in _DEF_POSITIONS else "OC")
        pc, co, hc = lookup.get((team, group)), lookup.get((team, coord)), lookup.get((team, "HC"))
        parts = [(0.50, pc.dev if pc else np.nan), (0.20, pc.teach if pc else np.nan),
                 (0.15, co.teach if co else np.nan), (0.15, hc.hc if hc else np.nan)]
        parts = [(w, v) for w, v in parts if not pd.isna(v)]
        if parts:
            quality[pid] = sum(w * v for w, v in parts) / sum(w for w, _ in parts)
    return quality


def development_scores(ratings, quality):
    """DataFrame (index = ratings) : coach_term, drive_term, luck_term (N(0,1)) et dev pondéré."""
    q = quality.reindex(ratings["player_id"]).values
    signed = ~np.isnan(q)
    coach_term = np.full(len(ratings), UNSIGNED_COACH_TERM)
    if signed.sum() > 1 and np.nanstd(q) > 0:
        coach_term[signed] = np.clip((q[signed] - np.nanmean(q)) / np.nanstd(q), -2.5, 2.5)
    drive_term = np.clip((ratings["drive"].values - 60) / 15, -2.5, 2.5)
    luck_term = np.random.standard_normal(len(ratings))
    out = pd.DataFrame({"coach_term": coach_term, "drive_term": drive_term, "luck_term": luck_term},
                       index=ratings.index)
    out["dev"] = COACH_W * out["coach_term"] + DRIVE_W * out["drive_term"] + LUCK_W * out["luck_term"]
    return out


def shift_potentials(ratings, potentials, attributes, scores):
    """
    Déplace le potentiel (par attribut) des joueurs dans leur fenêtre de développement et enregistre
    les contributions cumulées (coach / drive / luck). Le potentiel ne descend jamais sous le niveau actuel.
    """
    w = window(ratings["age"].values)
    ratings["dev_coach_cum"] += w * COACH_W * scores["coach_term"].values
    ratings["dev_drive_cum"] += w * (DRIVE_W + DRIVE_SPEED / GROWTH_SENSITIVITY) * scores["drive_term"].values     # plafond + vitesse
    ratings["dev_luck_cum"] += w * LUCK_W * scores["luck_term"].values

    pot = potentials.set_index("player_id", drop=False).reindex(ratings["player_id"])
    active = (w > 0) & pot["position"].notna().values
    if not active.any():
        return potentials
    raw_base = POTENTIAL_SHIFT_SCALE * w * scores["dev"].values
    for attr, cat in zip(attributes["Attribute"], attributes["Category"]):
        if attr not in ratings.columns or attr not in pot.columns or attr in FIXED_TRAITS:
            continue
        applicable = active & (ratings[attr].values > 10) & pot[attr].notna().values
        if not applicable.any():
            continue
        raw = raw_base[applicable] * CATEGORY_SCALE.get(cat, 1.0)
        base = np.floor(raw)
        shift = base + (np.random.rand(applicable.sum()) < (raw - base))   # arrondi stochastique
        new_pot = pot[attr].values.copy()
        cur = ratings[attr].values
        new_pot[applicable] = np.clip(np.maximum(new_pot[applicable] + shift, cur[applicable]), 0, 99)
        pot[attr] = new_pot
    out = potentials.copy().set_index("player_id", drop=False)
    for attr in attributes["Attribute"]:
        if attr in pot.columns and attr in out.columns:
            out.loc[pot.index, attr] = pot[attr].values
    return out.reset_index(drop=True)


# --- le potentiel finit par rejoindre le niveau : un joueur de 30 ans n'a plus de marge, même s'il était un grand espoir (il décline)
POTENTIAL_HEADROOM = {25: 8, 26: 6, 27: 4, 28: 3, 29: 2}      # points de marge maximale par attribut au-dessus du niveau actuel, selon l'âge
POTENTIAL_HEADROOM_OLD = 0                                     # à partir de 30 ans : potentiel = niveau


def potential_headroom(age):
    """Marge maximale (points par attribut) entre potentiel et niveau pour un joueur de cet âge ; None = pas de limite (24 ans et moins)."""
    age = int(age)
    if age <= 24:
        return None
    return POTENTIAL_HEADROOM.get(age, POTENTIAL_HEADROOM_OLD)


def align_potentials(ratings, potentials, attributes):
    """
    Ramène le potentiel (par attribut) vers le niveau actuel quand le joueur vieillit : potentiel <= niveau + marge(âge), jamais sous le niveau.
    Sans cela un ancien espoir qui décline garde un potentiel de jeune. Retourne une copie de `potentials` (alignée par player_id).
    """
    out = potentials.copy()
    cur = ratings.drop_duplicates("player_id").set_index("player_id")
    ids = out["player_id"].values
    age = cur["age"].reindex(ids).values
    room = np.array([np.nan if (a is None or pd.isna(a) or potential_headroom(a) is None) else potential_headroom(a) for a in age], dtype=float)
    limited = ~np.isnan(room)
    for attr in attributes["Attribute"]:
        if attr not in out.columns or attr not in cur.columns:
            continue
        level = cur[attr].reindex(ids).values.astype(float)
        pot = out[attr].values.astype(float)
        applicable = limited & ~np.isnan(pot) & ~np.isnan(level) & (level > 10)
        capped = np.minimum(pot, level + room)
        out[attr] = np.where(applicable, np.maximum(capped, level), pot)
    return out


def growth_multiplier(dev, drive_term=0.0):
    """Multiplicateur des progressions positives d'un joueur : développement (coach, chance...) + vitesse due au drive."""
    return float(np.clip(1 + GROWTH_SENSITIVITY * dev + DRIVE_SPEED * drive_term, GROWTH_MIN_MULT, GROWTH_MAX_MULT))


def bust_gem_report(ratings):
    """
    Joueurs repêchés dont la trajectoire s'écarte de celle de leurs pairs, avec la cause principale.
    Attendu = niveau à l'arrivée + 70 % de l'écart vers le potentiel d'arrivée, réalisé sur 4 ans ;
    l'écart `delta` est mesuré par rapport à la médiane des joueurs ayant le même nombre d'années dans la ligue
    (un bust est un joueur qui déçoit *par rapport aux autres*, pas par rapport à une norme arbitraire).
    Colonnes : delta, status ('bust' / 'gem'), main_cause ('coach' / 'drive' / 'luck' / 'unclear').
    """
    needed = {"entry_grade", "entry_potential_grade", "entry_age"}
    if not needed.issubset(ratings.columns):
        return pd.DataFrame()
    df = ratings.dropna(subset=list(needed)).copy()
    df["years"] = df["age"] - df["entry_age"]
    df = df[df["years"] >= MIN_YEARS_FOR_REPORT]
    if df.empty:
        return df
    progress = np.minimum(1.0, df["years"] / EXPECTED_YEARS)
    gap = df["entry_potential_grade"] - df["entry_grade"]
    df["expected_grade"] = df["entry_grade"] + EXPECTED_REALIZATION * progress * gap
    raw = df["grade"] - df["expected_grade"]
    df["delta"] = raw - raw.groupby(df["years"]).transform("median")
    threshold = max(1.5, df["delta"].std())
    df["status"] = np.where(df["delta"] <= -threshold, "bust", np.where(df["delta"] >= threshold, "gem", ""))

    causes = df[["dev_coach_cum", "dev_drive_cum", "dev_luck_cum"]].rename(
        columns=lambda c: c.replace("dev_", "").replace("_cum", ""))
    sign = np.where(df["delta"] < 0, -1.0, 1.0)
    pushed = causes.mul(sign, axis=0)
    df["main_cause"] = np.where(pushed.max(axis=1) >= MIN_CAUSE_STRENGTH, pushed.idxmax(axis=1), "unclear")
    return df[df["status"] != ""].sort_values("delta")
