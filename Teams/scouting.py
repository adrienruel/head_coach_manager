"""Briques communes de scouting : erreur d'évaluation des joueurs (ligue et draft)."""
import numpy as np
import zlib
import pandas as pd

# ---------------------------------------------------------------------------
# Paramètres du scouting
# ---------------------------------------------------------------------------
# Écart-type de l'erreur d'évaluation d'un attribut pour un scout de niveau 5.
# Plus un attribut est "subjectif", plus l'erreur est grande : mental > technique > physique.
BASE_SD = {"mental": 5.0, "technical": 3.0, "physical": 1.5}
# L'estimation du potentiel est encore plus incertaine que celle du niveau actuel.
POTENTIAL_SD_MULT = 2.0
# Part de l'erreur qui persiste d'une saison à l'autre pour un (équipe, joueur) :
# une équipe garde sa "lecture" d'un joueur au lieu de la retirer au hasard chaque année.
PERSISTENT_SHARE = 0.7
# Part de l'erreur commune à tous les attributs d'une même catégorie
# ("ce scout aime ce joueur") ; le reste est propre à chaque attribut.
CATEGORY_SHARE = 0.36

CATEGORIES = ["physical", "technical", "mental"]
# Les attributs mentaux (awareness...) restent flous même après beaucoup de scouting : l'erreur ne descend pas sous ce facteur
MENTAL_MIN_FACTOR = 0.6
# Drive (éthique de travail, caché) : lu en « interview », avec une grosse erreur ; un scouting poussé l'affine un peu (jamais sous DRIVE_MIN_FACTOR)
DRIVE_SD = 16.0
DRIVE_MIN_FACTOR = 0.5


def scout_scale(level):
    """Niveau de scout (1 = mauvais ... 5 = très bon, 6 = excellent) -> multiplicateur d'erreur."""
    level = min(max(float(level), 1), 6)
    return (7 - level) / 2   # 5 -> 1.0 ; 3 -> 2.0 ; 1 -> 3.0 ; 6 -> 0.5


def ponderate_need(grade, need, philo):
    modifier = {"Need": 1.5, "": 0.5}.get(philo, 1)
    if need == "Heavy Need":
        grade += 2 * modifier
    elif need == "Need":
        grade += 1 * modifier
    elif need == "Filled":
        grade -= 2 * modifier
    return grade


def _persistent_normals(team, player_ids, n_attr):
    """
    Normales N(0,1) déterministes par (équipe, joueur) : [catégories (3) | attributs (n_attr)]
    pour le niveau actuel, puis les mêmes pour le potentiel. Stables d'une exécution à l'autre
    (crc32, contrairement à hash() qui est salé par processus).
    """
    width = 2 * (3 + n_attr)
    team_key = zlib.crc32(team.encode())
    out = np.empty((len(player_ids), width))
    for i, pid in enumerate(player_ids):
        rng = np.random.default_rng([team_key, zlib.crc32(str(pid).encode())])
        out[i] = rng.standard_normal(width)
    return out


def _mixed_noise(z_cat, z_att, fresh):
    """Combine erreur persistante (commune à la catégorie + propre à l'attribut) et erreur annuelle."""
    persistent = np.sqrt(CATEGORY_SHARE) * z_cat + np.sqrt(1 - CATEGORY_SHARE) * z_att
    return np.sqrt(PERSISTENT_SHARE) * persistent + np.sqrt(1 - PERSISTENT_SHARE) * fresh

# Un joueur déjà dans l'effectif est mieux connu : son erreur est réduite.
OWN_PLAYER_SD_FACTOR = 0.6


def perceived_values(position, pos_df, pot, weights, scouts, attribute_cat, z_by_id, sd_factor=None):
    """
    Évaluation d'une équipe pour les joueurs `pos_df` (un poste).
    Retourne (grade perçu, gain de potentiel perçu) : deux tableaux numpy.
    `pot` : potentiels alignés sur pos_df ; `sd_factor` : multiplicateur d'erreur par joueur (optionnel).
    """
    attrs = list(attribute_cat["Attribute"])
    n_attr = len(attrs)
    cat_of = dict(zip(attribute_cat["Attribute"], attribute_cat["Category"]))
    z = z_by_id.loc[pos_df["player_id"]].values
    n = len(pos_df)
    if sd_factor is None:
        sd_factor = np.ones(n)

    grade = np.zeros(n)
    potential_gain = np.zeros(n)
    for att, w in weights.items():
        cat = cat_of.get(att, "technical")
        j = attrs.index(att)
        c = CATEGORIES.index(cat)
        cat_factor = np.maximum(sd_factor, MENTAL_MIN_FACTOR) if cat == "mental" else sd_factor
        sd = BASE_SD[cat] * scout_scale(scouts.get(f"{position}_{cat}", 5)) * cat_factor

        true_val = pos_df[att].values.astype(float)
        noise = sd * _mixed_noise(z[:, c], z[:, 3 + j], np.random.standard_normal(n))
        grade += w * np.clip(true_val + noise, 0, 99)

        true_gap = np.nan_to_num(pot[att].values.astype(float) - true_val, nan=0.0).clip(min=0)
        pot_sd = BASE_SD[cat] * scout_scale(scouts.get("potential", scouts.get(f"{position}_{cat}", 5))) * cat_factor    # flair du scout pour le potentiel
        pot_noise = POTENTIAL_SD_MULT * pot_sd * _mixed_noise(
            z[:, 3 + n_attr + c], z[:, 6 + n_attr + j], np.random.standard_normal(n))
        potential_gain += w * (true_gap + pot_noise)   # non borné : estimation non biaisée
    return grade, potential_gain


_WEIGHTS = {"table": None, "engine": None, "rows": {}}


def coach_part(player_philo):
    """Part (0-1) du profil recherché que fixent les coachs ; 1 pour un fichier sans vision de GM (anciennes parties)."""
    value = player_philo["Coach_weight"].values[0] if "Coach_weight" in player_philo.columns and len(player_philo) else 1.0
    return 1.0 if pd.isna(value) else float(value)


def coach_say(player_philo):
    """Multiplicateur du besoin de schéma (Teams/scheme_need.py), demandé par les coordinateurs : 1 pour un head coach moyen, moins pour un inconnu, plus pour un grand nom."""
    part = coach_part(player_philo)
    return 1.0 if part >= 1.0 else 0.5 + part


def _gm_kind(position, player_philo):
    column = "GM_" + position
    kind = player_philo[column].values[0] if column in player_philo.columns else None
    return kind if isinstance(kind, str) and kind else None


def team_weights(position, player_philo, player_weights, columns, fit=0.0):
    """Pondérations normalisées de l'équipe pour un poste (selon sa philosophie) ; `fit` : part du jugement qui suit le moteur de match (Teams/engine_fit.py)."""
    pos_philo = player_philo[position].values[0] if position in player_philo.columns else "Balanced"
    from Teams import engine_fit
    engine = engine_fit.engine_weights() if fit > 0 else _WEIGHTS["engine"]
    if _WEIGHTS["table"] is not player_weights or _WEIGHTS["engine"] is not engine:          # même table relue du disque : ce qui est calculé reste bon (trois évaluations de la ligue par intersaison)
        same = _WEIGHTS["table"] is not None and _WEIGHTS["engine"] is engine and _WEIGHTS["table"].equals(player_weights)
        _WEIGHTS.update(table=player_weights, engine=engine, rows=_WEIGHTS["rows"] if same and len(_WEIGHTS["rows"]) < 5000 else {})
    gm_philo, part = _gm_kind(position, player_philo), coach_part(player_philo)
    if gm_philo is None or gm_philo == pos_philo:
        gm_philo, part = None, 1.0
    key = (position, pos_philo, gm_philo, part, float(fit), getattr(fit, "sigma", 0.0), getattr(fit, "key", ""), tuple(columns))          # chaque GM a ses propres erreurs de lecture (engine_fit.Eye)
    if key not in _WEIGHTS["rows"]:
        _WEIGHTS["rows"][key] = _team_weights(position, pos_philo, player_weights, columns, fit, gm_philo, part)
    return _WEIGHTS["rows"][key]


def _profile_weights(position, kind, player_weights, columns):
    weights = player_weights[(player_weights["Position"] == position) & (player_weights["Philosophy"] == kind)].drop(columns=["Position", "Philosophy"]).iloc[0].astype(float)
    weights = weights.where(weights.index.isin(columns), 0.0)
    return weights / weights.sum()


def _team_weights(position, pos_philo, player_weights, columns, fit, gm_philo=None, coach_part=1.0):
    weights = _profile_weights(position, pos_philo, player_weights, columns)
    if gm_philo:                                                 # le profil des coachs et celui du GM, selon le poids du head coach
        weights = coach_part * weights + (1.0 - coach_part) * _profile_weights(position, gm_philo, player_weights, columns)
    weights = weights[weights > 0]
    if fit > 0:
        from Teams import engine_fit
        weights = engine_fit.blend(weights, position, fit)
        weights = weights[weights.index.isin(columns)]
        weights = weights / weights.sum()
    return weights


_NORMALS = {}                      # {équipe: (n_attr, {joueur: ligne}, tableau)} de la dernière évaluation : ces valeurs ne changent jamais, seuls les nouveaux joueurs se calculent


def team_normals(team, player_ids, n_attr):
    ids = list(dict.fromkeys(player_ids))
    kept = _NORMALS.get(team)
    row_of, old = (kept[1], kept[2]) if kept and kept[0] == n_attr else ({}, np.empty((0, 2 * (3 + n_attr))))
    z = np.empty((len(ids), 2 * (3 + n_attr)))
    known = np.array([row_of.get(p, -1) for p in ids], dtype=int)
    z[known >= 0] = old[known[known >= 0]]
    fresh = np.flatnonzero(known < 0)
    z[fresh] = _persistent_normals(team, [ids[i] for i in fresh], n_attr)
    if len(ids) > 1000:                                          # la ligue entière, pas une classe de draft
        _NORMALS[team] = (n_attr, {p: i for i, p in enumerate(ids)}, z)
    return pd.DataFrame(z, index=ids)


_SPLIT = {"of": (None, None), "parts": {}}


def by_position(players, potentials):
    """{poste: (joueurs, leurs potentiels alignés)} : le même découpage pour les 32 équipes, fait une fois."""
    if _SPLIT["of"][0] is not players or _SPLIT["of"][1] is not potentials:
        pot = potentials.drop_duplicates("player_id").set_index("player_id")
        parts = {}
        for pos in players["position"].unique():
            rows = players[players["position"] == pos]
            parts[pos] = (rows, pot.reindex(rows["player_id"]))
        _SPLIT.update(of=(players, potentials), parts=parts)
    return _SPLIT["parts"]


def _gain_noise(n, rng=np.random.default_rng()):
    """Petit bruit positif sur le potentiel perçu : évite que beaucoup de joueurs aient exactement potentiel = niveau."""
    return rng.uniform(0.0, 2.5, n)


def perceived_drive(team, prospects, scouts, sd_factor=None):
    """
    Drive perçu (interview) de chaque prospect par `team` : vraie valeur + erreur persistante (propre à l'équipe et au joueur), grande, que le
    niveau du scout (« <poste>_mental ») et les séances de scouting réduisent sans l'annuler. Tableau numpy aligné sur `prospects`.
    """
    n = len(prospects)
    sd_factor = np.ones(n) if sd_factor is None else np.maximum(np.asarray(sd_factor, dtype=float), DRIVE_MIN_FACTOR)
    team_key = zlib.crc32((team + "|drive").encode())
    z = np.array([np.random.default_rng([team_key, zlib.crc32(str(pid).encode())]).standard_normal() for pid in prospects["player_id"]])
    scale = np.array([scout_scale(scouts.get(f"{pos}_mental", 5)) for pos in prospects["position"]])
    true = prospects["drive"].fillna(60).values.astype(float) if "drive" in prospects.columns else np.full(n, 60.0)
    return np.clip(true + DRIVE_SD * 0.5 * scale * sd_factor * z, 20, 99)
