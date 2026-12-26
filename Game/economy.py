"""
Économie du jeu calée sur la NFL (plafond, salaires par poste, contrats de rookies) avec inflation naturelle.

Repères 2025 (APY = salaire annuel moyen, en millions de dollars, arrondis) :
  * plafond salarial 2025 : 279,2 M$ (208,2 en 2022, 224,8 en 2023, 255,4 en 2024) : +7 % par an en moyenne
    depuis 2013 (123 M$) ; le jeu prolonge cette croissance de 7 %/an ;
  * meilleurs contrats par poste : QB ~60, DL (edge/DT) ~45, WR ~40, CB ~30, OL ~27, LB ~24, RB ~21, S ~20, TE ~19,
    K ~6,4, P ~4,2 ;
  * un titulaire "médian" gagne nettement moins que la vedette : QB ~22, DL ~11, WR ~12, OL ~11, CB ~9, S ~6,5, LB ~6,
    TE ~6, RB ~4,5, K ~3,4 ; minimum de la ligue ~1,0 ;
  * pick n°1 de la draft : ~12 M$/an (4 ans), n°32 : ~3,6, n°64 : ~2,2, derniers picks : ~1,0.
Le prix d'un joueur dépend de son rang à son poste (parmi les joueurs de référence de la ligue), de son âge, de sa
production récente et de son état de santé. Tous les montants suivent l'inflation du plafond.
"""
import numpy as np
import pandas as pd

CAP_2025 = 279_200_000
CAP_GROWTH = 0.07
MIN_SALARY_2025 = 1_000_000
ROOKIE_YEARS = 4
TEAMS = 32

# Points de la courbe de salaire par poste (2025, $M) : rang relatif parmi les titulaires de la ligue q = 0 (meilleur)
# ... 1 (dernier titulaire). Interpolation log-linéaire entre les points.
Q_POINTS = [0.0, 0.25, 0.5, 0.75, 1.0]
SALARY_CURVE = {
    "QB": [60.0, 46.0, 26.0, 10.0, 3.0],
    "RB": [21.0, 8.0, 5.0, 2.5, 1.1],
    "FB": [5.5, 3.2, 2.2, 1.6, 1.0],
    "WR": [40.0, 22.0, 13.0, 5.0, 1.3],
    "TE": [19.0, 10.0, 6.5, 3.0, 1.2],
    "OL": [27.0, 17.0, 12.0, 6.0, 1.4],
    "DL": [45.0, 22.0, 12.0, 6.0, 1.4],
    "LB": [24.0, 11.0, 6.5, 3.5, 1.2],
    "CB": [30.0, 16.0, 10.0, 4.5, 1.3],
    "S": [20.0, 10.0, 7.0, 3.5, 1.2],
    "K": [6.4, 4.5, 3.4, 2.4, 1.3],
    "P": [4.2, 3.4, 2.6, 1.9, 1.2],
    "LS": [1.6, 1.3, 1.1, 1.0, 1.0],
}
# Les courbes ci-dessus donnent, sur la ligue du jeu, une masse salariale moyenne ~6 % au-dessus du plafond ; ce facteur
# la ramène à ~98 % du plafond (part du budget par poste proche de la NFL : QB ~12 %, OL ~19 %, DL ~19 %, WR ~13 %).
CALIBRATION = 0.92

# Importance de chaque poste dans le moteur (points par match pour +5 d'attributs, PAR JOUEUR : effet du groupe / nombre de titulaires ; mesuré dans le moteur de ligue) :
# le salaire demandé doit refléter ce que le joueur apporte, pas seulement le marché NFL. ENGINE_BLEND = part de l'écart (en échelle géométrique) entre l'importance relative
# du poste dans le moteur et son prix de marché que l'on corrige : 0 = marché NFL pur, 1 = salaires entièrement dictés par le moteur.
ENGINE_IMPORTANCE = {"QB": 1.93, "RB": 1.47, "WR": 1.41, "TE": 0.68, "OL": 0.85, "DL": 1.38, "LB": 1.41, "CB": 0.98, "S": 1.11}
ENGINE_BLEND = 0.5
_POSITION_FACTOR = {}


def _market_level(position):
    """Niveau de salaire de marché d'un poste (moyenne géométrique des trois premiers points de la courbe)."""
    return float(np.exp(np.mean(np.log(SALARY_CURVE[position][:3]))))


DURABILITY_BLEND = 0.5            # part de la durabilité (blessures, usure, déclin) dans le prix d'un poste : la valeur d'un joueur est ce qu'il apporte x ce qu'il est disponible et performant sur la durée


def durability():
    """
    Durabilité relative de chaque poste (1 = poste moyen) tirée des règles du moteur : risque de blessure en match (INJURY_FACTOR), blessure d'usure
    (WEAR_RISK), charge d'usure (WEAR_LOAD) et courbe de déclin (POSITION_DECLINE : début plus tôt et pente plus raide = carrière plus courte).
    Un poste plus exposé et qui décline plus tôt (le RB) vaut moins qu'un poste durable à importance égale.
    """
    from FootballEngine.rotation import INJURY_FACTOR
    from Game.player_status import WEAR_LOAD, WEAR_RISK
    from Players.players_progression import POSITION_DECLINE
    positions = list(ENGINE_IMPORTANCE)
    risk = {p: INJURY_FACTOR.get(p, 1.0) * WEAR_RISK.get(p, 1.0) * WEAR_LOAD.get(p, 7.0) / 7.0 for p in positions}
    mean_risk = float(np.mean(list(risk.values())))
    out = {}
    for p in positions:
        shift, speed = POSITION_DECLINE.get(p, (0, 1.0))
        career = float(np.clip((1.0 + 0.06 * shift) / speed, 0.6, 1.4))                 # RB : (1 - 0,12) / 1,2 = 0,73
        out[p] = float(((mean_risk / risk[p]) ** 0.35 * career ** 0.5) ** DURABILITY_BLEND)
    return out


def position_factor(position):
    """
    Multiplicateur de salaire d'un poste selon son importance dans le moteur : (importance relative / prix de marché relatif) ^ ENGINE_BLEND, ramené à une moyenne de 1 pondérée
    par la masse salariale (la masse salariale de la ligue ne change pas : le facteur déplace l'argent d'un poste à l'autre). Postes non mesurés (K, P, LS) : 1.
    """
    key = (ENGINE_BLEND, DURABILITY_BLEND, tuple(sorted(ENGINE_IMPORTANCE.items())))
    if _POSITION_FACTOR.get("key") != key:
        ref = ENGINE_IMPORTANCE["OL"] / _market_level("OL")
        dur = durability()
        raw = {p: (ENGINE_IMPORTANCE[p] / _market_level(p) / ref) ** ENGINE_BLEND * dur[p] for p in ENGINE_IMPORTANCE}
        weight = {p: STARTERS[p] * float(np.mean(SALARY_CURVE[p][:4])) for p in raw}
        norm = sum(weight[p] * raw[p] for p in raw) / sum(weight.values())
        _POSITION_FACTOR.clear()
        _POSITION_FACTOR.update({"key": key, **{p: raw[p] / norm for p in raw}})
    return _POSITION_FACTOR.get(position, 1.0)
STARTERS = {"QB": 1, "RB": 2, "FB": 1, "WR": 3, "TE": 2, "OL": 5, "DL": 4, "LB": 3, "CB": 3, "S": 2, "K": 1, "P": 1, "LS": 1}

# prix d'un rookie selon son numéro de pick (2025, $M par an)
ROOKIE_POINTS = [(1, 12.2), (5, 9.7), (10, 7.5), (32, 3.6), (64, 2.2), (100, 1.5), (150, 1.2), (224, 1.0)]


def salary_cap(year):
    return int(CAP_2025 * (1 + CAP_GROWTH) ** (year - 2025))


def inflation(year):
    """Multiplicateur de tous les montants par rapport à 2025."""
    return (1 + CAP_GROWTH) ** (year - 2025)


def min_salary(year):
    return float(round(MIN_SALARY_2025 * inflation(year), -3))


def rookie_salary(pick, year, max_pick=224):
    """Salaire annuel d'un rookie (barème de rookies de la NFL) pour un numéro de pick, inflaté."""
    picks, values = zip(*ROOKIE_POINTS)
    value = float(np.exp(np.interp(min(pick, max_pick), picks, np.log(values))))
    return int(round(value * 1_000_000 * inflation(year), -3))


def curve_value(position, q, year):
    """Salaire de marché (en $) d'un joueur au rang relatif q (0 = meilleur titulaire de la ligue à ce poste, 1 = dernier titulaire)."""
    points = SALARY_CURVE.get(position, SALARY_CURVE["LB"])
    if q <= 1.0:
        v = float(np.exp(np.interp(q, Q_POINTS, np.log(points))))
    else:                                    # remplaçants : décroissance jusqu'au minimum
        v = points[-1] * (0.92 ** ((q - 1.0) * 40))
    return max(min_salary(year), v * position_factor(position) * CALIBRATION * 1e6 * inflation(year))


def age_factor(age):
    """Les vétérans de plus de 29 ans sont moins bien payés (déclin attendu)."""
    return np.where(np.asarray(age) > 29, np.clip(1 - 0.06 * (np.asarray(age) - 29), 0.5, 1.0), 1.0)


VET_PREMIUM = 0.30             # les vétérans en pleine force (29-32 ans) demandent 30 % de plus à rang égal (avant la remise à l'échelle qui garde la masse salariale de la ligue)
VET_RAMP = (25, 29)            # le supplément monte linéairement entre ces deux âges
VET_HOLD_UNTIL = 32            # puis il reste en place jusqu'à cet âge ; au-delà le déclin attendu fait baisser le prix
VET_FALL = 0.08                # perte de prix par année au-delà de VET_HOLD_UNTIL (plancher : 60 % du prix en pleine force)
LOYALTY_SLOPE = 0.15           # un joueur à loyauté 99 demande ~15 % de moins à son équipe pour re-signer, un joueur à loyauté 5 ~13 % de plus (50 : le prix du marché)


def vet_factor(age):
    """Prix selon l'âge : un vétéran expérimenté demande plus qu'un jeune (prime d'expérience), puis le déclin attendu le fait baisser vers la fin de carrière."""
    a = np.asarray(age, dtype=float)
    lo, hi = VET_RAMP
    ramp = 1.0 + VET_PREMIUM * np.clip((a - lo) / (hi - lo), 0.0, 1.0)
    fall = np.clip(1.0 - VET_FALL * np.maximum(0.0, a - VET_HOLD_UNTIL), 0.6, 1.0)
    return ramp * fall


def loyalty_factor(loyalty):
    """Multiplicateur du prix de re-signature selon la loyauté du joueur (0-100) : plus il est loyal, moins il coûte."""
    return 1.0 - LOYALTY_SLOPE * (np.asarray(loyalty, dtype=float) - 50.0) / 50.0


def performance_factor(production, injured_weeks=0):
    """
    Effet de la production récente (50 = attendu) et de l'état de santé sur le prix : +/- 20 % au plus pour la production,
    -3 % par semaine d'absence restante (jusqu'à -30 %).
    """
    prod = np.clip(1 + 0.004 * (np.nan_to_num(np.asarray(production, dtype=float), nan=50.0) - 50), 0.8, 1.25)
    health = np.clip(1 - 0.03 * np.asarray(injured_weeks, dtype=float), 0.70, 1.0)
    return prod * health


def market_values(ratings, reference_ids, year, production=None, injured_weeks=None):
    """
    Valeur de marché (salaire annuel demandé) de chaque joueur, Series indexée par player_id.
    Le rang d'un joueur à son poste est mesuré parmi les joueurs de référence (sous contrat en début d'intersaison).
    production / injured_weeks : Series (index player_id) optionnelles pour tenir compte de la forme et de la santé.
    """
    df = ratings[["player_id", "position", "grade", "age"]].copy().reset_index(drop=True)
    ref = df[df["player_id"].isin(reference_ids)]
    q = np.full(len(df), 1.0)
    for pos, group in df.groupby("position"):
        ref_grades = np.sort(ref[ref["position"] == pos]["grade"].values)[::-1]       # meilleur d'abord
        n_start = max(2, TEAMS * STARTERS.get(pos, 1))
        if len(ref_grades) == 0:
            continue
        rank = np.searchsorted(-ref_grades, -group["grade"].values, side="left")      # nombre de joueurs de référence meilleurs
        q[group.index] = rank / max(1, n_start - 1)
    base = np.array([curve_value(p, qq, year) for p, qq in zip(df["position"], q)])
    prod = production.reindex(df["player_id"]).values if production is not None else np.full(len(df), 50.0)
    inj = injured_weeks.reindex(df["player_id"]).fillna(0).values if injured_weeks is not None else np.zeros(len(df))
    rel = base * performance_factor(prod, inj)
    value = rel * vet_factor(df["age"].values)
    in_ref = df["player_id"].isin(reference_ids).values
    if in_ref.any() and value[in_ref].sum() > 0:
        value = value * (rel * age_factor(df["age"].values))[in_ref].sum() / value[in_ref].sum()      # la prime des vétérans est prise aux autres : la masse salariale de la ligue ne bouge pas (plafond)
    value = np.maximum(min_salary(year), np.round(value, -3))
    return pd.Series(value, index=df["player_id"].values)


# --- coupures et franchise tag
DEAD_CAP_RATE = 0.25            # part du salaire annuel qui reste à charge, par année de contrat restante
DEAD_CAP_MAX_YEARS = 3
DEAD_CAP_THRESHOLD = 1.5        # un contrat inférieur à 1,5 x le minimum ne laisse pas de masse salariale morte
TAG_PREMIUM = 1.20              # le tag ne coûte jamais moins de 120 % du prix de marché du joueur
TAG_TOP_N = 5                   # ...ni moins que la moyenne des 5 salaires les plus élevés de son poste (règle NFL)


def dead_cap(salary, years, year):
    """Masse salariale morte quand on coupe un joueur : 25 % du salaire par année restante (3 ans max), 0 pour les petits contrats."""
    if years <= 0 or salary <= DEAD_CAP_THRESHOLD * min_salary(year):
        return 0
    return int(round(salary * DEAD_CAP_RATE * min(int(years), DEAD_CAP_MAX_YEARS), -3))


def franchise_tag_price(position_asks, player_ask):
    """Prix du franchise tag : moyenne des 5 plus hauts salaires du poste, au moins 120 % du prix de marché du joueur."""
    top = sorted(position_asks, reverse=True)[:TAG_TOP_N]
    avg = float(np.mean(top)) if top else 0.0
    return int(round(max(avg, TAG_PREMIUM * float(player_ask)), -3))
