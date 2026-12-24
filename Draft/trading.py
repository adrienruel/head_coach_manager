"""
Échanges de picks pendant la draft (logique pure, sans lecture/écriture de fichiers).

Principe (repris de Draft/draft.py) : l'équipe qui est "on the clock" (le vendeur) accepte de descendre si une
autre équipe (l'acheteur) lui offre un lot de picks de valeur suffisante.
  - le vendeur réclame  : valeur du pick x (bonus tours précoces) x philosophie de détention x (1 + écart de son tableau)
  - l'acheteur valorise : valeur du pick x philosophie d'acquisition x (1 + écart de son tableau)
    (l'écart = différence de note entre ses deux meilleurs prospects : plus il aime un joueur, plus il paie)
  - un lot de 2 à 3 picks de l'acheteur convient si, perçu par le vendeur, il vaut au moins ce que le vendeur
    réclame, et s'il ne coûte pas plus à l'acheteur que ce que le pick vaut pour lui.
  - parmi les acheteurs, le vendeur retient le lot de plus grande valeur.

Calage sur l'historique NFL (échanges le jour de la draft) :
  * record de 41 à 43 échanges au total en 2023 (40 en 2019), la majorité le jour 3 (tours 4 à 7) ;
  * 5,5 échanges impliquant un 1er tour par draft en moyenne (2016-2025) ; en 2021-2026, 6 à 13 picks de 1er tour
    ont changé de mains chaque année (9 en moyenne, soit 28 % des 32 picks, comptés des deux côtés d'un échange) ;
  * 142 picks échangés par draft en moyenne sur 5 ans (tous types confondus, picks futurs inclus).
  Sources : NFL Research / NFL.com (trade trackers 2023-2026), PFF, CBS Sports, ESPN, mockdraftscores.com.

Corrections par rapport à la première version :
  * la philosophie de l'acheteur n'est plus celle de la dernière équipe parcourue (variable qui "fuyait") ;
  * toutes les combinaisons de 2-3 picks sont testées (et plus seulement des fenêtres contiguës),
    et on garde la meilleure, pas la dernière trouvée ;
  * les picks sont identifiés par (année, tour, équipe d'origine) : les picks futurs d'un même tour/année
    portaient le même numéro pour les 32 équipes ;
  * le pick échangé change de propriétaire dans le capital de picks ;
  * un plafond d'échanges par équipe et par draft empêche les spirales ;
  * les picks futurs sont valorisés à la valeur moyenne de leur tour (le tour 1 futur valait 800 pour
    1158 une fois la position connue : arbitrage gratuit pour qui accumulait les 1ers tours futurs).
"""
import collections
import itertools
from collections import Counter

import numpy as np
import pandas as pd

TRADE_STATS = collections.Counter()      # compteurs de mesure (health check) : échanges et picks déplacés, à la draft et hors draft
MIN_BUNDLE = 2
MAX_BUNDLE = 3
MAX_TRADES_PER_TEAM = 4        # échanges (achat ou vente) par équipe et par draft (moyenne réelle ~2 ; les plus actifs en font 5-8)
FUTURE_DISCOUNT = 0.9          # décote par année d'avance sur les picks futurs
EARLY_ROUND_BONUS = 1 / 400    # le vendeur réclame un peu plus pour un pick de tour précoce

# Tolérance sur l'écart de valeur selon le tour : pour un pick de 5e tour (valeur ~35 sur 3000 pour le #1), quelques points
# de différence ne comptent pas, et ce sont des échanges très fréquents dans la réalité (le 1er échange du tour 4 de
# 2023 est arrivé avant même le premier pick). Sans cela les lots "exacts" de picks tardifs sont presque introuvables.
ROUND_TOLERANCE = {1: 0.0, 2: 0.015, 3: 0.03, 4: 0.06, 5: 0.10, 6: 0.15, 7: 0.20}
ABSOLUTE_SLACK = 4.0   # en unités de valeur (le pick #1 vaut 3000) : un pick de 7e tour vaut ~8, une différence de 4 ne compte pas

# Même quand un lot convenable existe, une équipe ne bouge pas à chaque pick : probabilité de conclure l'échange.
# Calée sur l'historique NFL (voir l'en-tête du fichier) par simulation de 14 drafts : ~36 échanges par draft,
# 5 à 6 au tour 1 (réel : 5,5), 4 à 5 aux tours 2 et 3, 6 à 7 au tour 4, 4 à 5 ensuite ; ~57 % des échanges le jour 3.
TRADE_PROBABILITY = {1: 0.20, 2: 0.14, 3: 0.15, 4: 0.20, 5: 0.18, 6: 0.17, 7: 0.18}
TRADE_PROBABILITY_LATE = 0.18
TENDENCY_FACTOR = {"Heavy_Trader": 1.3, "Light_Trader": 0.7}
DIRECTION_FACTOR = {"Trade_Down": 1.25, "Trade_Up": 0.75}


def trade_probability(rnd, phil):
    """Probabilité qu'une équipe `phil` (la philosophie du vendeur) conclue un échange pour son pick du tour `rnd`."""
    p = TRADE_PROBABILITY.get(int(rnd), TRADE_PROBABILITY_LATE)
    p *= TENDENCY_FACTOR.get(phil.get("Trading_tendency"), 1.0) * DIRECTION_FACTOR.get(phil.get("Trading_direction"), 1.0)
    return min(0.9, p)

_COMBOS = {}   # (n picks) -> {taille du lot: indices des combinaisons}, rempli à la demande


def _combos(n, k):
    cache = _COMBOS.setdefault(n, {})
    if k not in cache:
        cache[k] = np.array(list(itertools.combinations(range(n), k)), dtype=int).reshape(-1, k)
    return cache[k]


# ---------------------------------------------------------------------------------------------
# Valeur des picks
# ---------------------------------------------------------------------------------------------
def pick_key(row):
    return f"{int(row['Year'])}-{int(row['Round'])}-{row['Team']}"


def pick_keys(dc):
    """Clés de tous les picks d'un DataFrame (vectorisé : bien plus rapide que `dc.apply(pick_key, axis=1)`)."""
    return dc["Year"].astype(int).astype(str) + "-" + dc["Round"].astype(int).astype(str) + "-" + dc["Team"].astype(str)


def round_mean_values(picks_value):
    """Valeur moyenne réalisée d'un pick de chaque tour (positions 1..224), d'après picks_value.csv."""
    pv = picks_value[picks_value["Pick"] <= 224].copy()
    pv["Round"] = (pv["Pick"] - 1) // 32 + 1
    return pv.groupby("Round")["Value"].mean().to_dict()


def refresh_future_values(draft_capital, current_year, picks_value):
    """
    Les picks de la draft en cours gardent leur valeur exacte ; les picks futurs valent la moyenne de leur tour,
    décotée de FUTURE_DISCOUNT par année d'avance. Évite que la valeur d'un pick "gonfle" en devenant courant.
    """
    means = round_mean_values(picks_value)
    dc = draft_capital.copy()
    future = dc["Year"] > current_year
    years_ahead = dc.loc[future, "Year"] - current_year
    dc.loc[future, "Value"] = dc.loc[future, "Round"].map(means).values * FUTURE_DISCOUNT ** years_ahead.values
    return dc


# ---------------------------------------------------------------------------------------------
# Philosophies
# ---------------------------------------------------------------------------------------------
def acquire_multiplier(phil):
    """Valeur accordée à ce qu'une équipe reçoit (pick convoité par l'acheteur, picks reçus par le vendeur)."""
    m = {"Heavy_Trader": 1.002, "Light_Trader": 0.998}.get(phil.get("Trading_tendency"), 1.0)
    m *= {"Trade_Down": 0.998, "Trade_Up": 1.002}.get(phil.get("Trading_direction"), 1.0)
    return m


def hold_multiplier(phil):
    """Prix demandé par le vendeur pour son pick (un Trade_Down accepte de descendre pour moins)."""
    m = {"Heavy_Trader": 0.998, "Light_Trader": 1.002}.get(phil.get("Trading_tendency"), 1.0)
    m *= {"Trade_Down": 0.995, "Trade_Up": 1.005}.get(phil.get("Trading_direction"), 1.0)
    return m


def board_gap(board):
    """Écart de note entre les deux meilleurs prospects du tableau d'une équipe (meilleur 'Final Grade' d'abord)."""
    top = board.sort_values("Final Grade", ascending=False).head(2)
    if len(top) < 2:
        return 0.0
    return float(top.iloc[0]["Grade"] - top.iloc[1]["Grade"])


def board_gaps(board):
    """{équipe: board_gap} de toutes les équipes, en un seul tri."""
    codes, teams = pd.factorize(board["Team"], sort=True)
    final, grade = board["Final Grade"].to_numpy(dtype=float), board["Grade"].to_numpy(dtype=float)
    order = np.lexsort((-final, codes))
    starts = np.searchsorted(codes[order], np.arange(len(teams)))
    sizes = np.bincount(codes, minlength=len(teams))
    return {t: float(grade[order[s]] - grade[order[s + 1]]) if n >= 2 else 0.0 for t, s, n in zip(teams, starts, sizes)}


# ---------------------------------------------------------------------------------------------
# Recherche et application d'un échange
# ---------------------------------------------------------------------------------------------
def min_bundle(rnd):
    """Aux tours 1 à 3 un échange porte sur au moins 2 picks ; aux tours 4 à 7 un simple échange 1 contre 1 suffit."""
    return MIN_BUNDLE if int(rnd) <= 3 else 1


def _bundle(values, low, high, mode="max", min_k=MIN_BUNDLE, cost=None, bonus=None, max_k=None, far=None, max_far=None):
    """
    Meilleur lot (indices) de MIN_BUNDLE à MAX_BUNDLE picks dont la somme est dans [low, high] :
    la plus grande somme (mode "max", ce que le vendeur retient) ou la plus petite (mode "min", l'offre la plus juste).
    Retourne (indices, somme) ou None.
    """
    best = None
    for k in range(min_k, (MAX_BUNDLE if max_k is None else min(MAX_BUNDLE, max_k)) + 1):
        combos = _combos(len(values), k)
        if len(combos) == 0:
            continue
        sums = values[combos].sum(axis=1)
        paid = sums if cost is None else cost[combos].sum(axis=1)       # coût perçu par l'acheteur (ses propres picks lui coûtent davantage)
        ok = (sums >= low) & (paid <= high)
        if max_far is not None and far is not None:                     # le lot ne doit pas vider les picks que l'acheteur garde au-delà de la prochaine draft
            ok &= far[combos].sum(axis=1) <= max_far
        if not ok.any():
            continue
        score = sums if bonus is None else sums + bonus[combos].sum(axis=1)     # à valeur proche, le vendeur retient le lot qui lui rend ses propres picks
        j = int(np.argmax(np.where(ok, score, -1))) if mode == "max" else int(np.argmin(np.where(ok, sums, np.inf)))
        total = float(sums[j])
        if best is None or (score[j] > best[2] if mode == "max" else total < best[1]):
            best = (combos[j], total, float(score[j]))
    return None if best is None else best[:2]


def _tolerance(base, skills, team):
    """Marge de perte qu'une équipe accepte : un GM talentueux en échanges (Teams/gm_model.py) en accepte moins, un GM faible davantage."""
    if not skills or team not in skills:
        return base
    from Teams.gm_model import trade_scale
    return base / trade_scale(skills[team])


PICK_WINDOW = 3                  # années de picks échangeables : la draft en cours + 2 suivantes (en NFL : 3 drafts à la fois)
PICK_COUNT_LIMIT = 1.6           # plafond dur en NOMBRE de picks : une équipe ne détient jamais plus de 1,6 x la moyenne de la ligue (~34 picks sur 3 ans pour une moyenne de 21)
PICK_HOARD_LIMIT = 0.08          # une équipe IA qui vend son pick n'accepte plus de paquet qui la ferait dépasser 8 % du capital de picks de la ligue (moyenne : ~3 %)


CURRENT_YEAR_PREFERENCE = 0.5   # à valeur proche, le vendeur retient le lot payé en picks de la draft en cours (bonus de classement, pas de valeur)
PREMIUM_FREE_ROUNDS = 2          # tours 1 et 2 : ni prime de propriétaire ni malus de rétention (en NFL les 1ers tours circulent : ~5 à 10 changent de main par saison)
HOME_PICK_PREMIUM = 1.35         # un pick qu'une équipe a elle-même créé compte x1,35 pour elle : on paie avec les picks des autres, on rachète les siens (malus doux)
PICK_COMFORT_RATIO = 0.95        # sous 20 picks sur 3 saisons (base 21 ; 7 par saison), une équipe IA devient très réticente à en céder (malus exponentiel) ; en NFL, le minimum actuel sur 3 saisons est 16
PICK_SCARCITY_RATE = 6.0         # exp(6 x ratio manquant) : x1,7 à 18 picks, x4 à 16, x13 à 14 (plafond 20 à 13), le seuil dur ci-dessous interdit d'aller plus bas
PICK_SCARCITY_CAP = 20.0
PICK_FLOOR = 14                  # seuil dur : une équipe ne descend jamais sous 14 picks sur 3 saisons (base 21 ; minimum NFL actuel : 16) ; proportionnel à la moyenne de la ligue (14 / 21)
PICK_FLOOR_RATIO = PICK_FLOOR / 21.0
PICK_FORBIDDEN = 1e6             # multiplicateur prohibitif sous le seuil


def survivor_floor(draft_capital):
    """
    Picks qu'une équipe doit garder AU-DELÀ de la prochaine draft pour ne pas passer sous PICK_FLOOR sur 3 saisons : la prochaine draft consomme les picks de la première année,
    il ne reste que les suivants, auxquels s'ajoute une année de ses propres picks. Le total des picks ne suffit donc pas (une équipe peut en avoir 21 dont 14 de la saison qui vient).
    """
    mean = len(draft_capital) / max(1, draft_capital["Team"].nunique())
    per_year = mean / max(1, draft_capital["Year"].nunique())
    return max(0.0, (PICK_FLOOR - 2) * (mean - per_year) / max(1e-9, mean - per_year))   # 12 survivants sur ~14 : la fenêtre n'a pas d'année en plus avant l'intersaison suivante


def survivors(draft_capital, team):
    """Picks de `team` des années suivant la prochaine draft."""
    return int(((draft_capital["Owner"] == team) & (draft_capital["Year"] > draft_capital["Year"].min())).sum())


def scarcity_multiplier(draft_capital, team, giving=0):
    """
    Multiplicateur de valeur des picks que `team` cède : 1 si elle en garde assez, jusqu'à PICK_SCARCITY_CAP si elle en manque.
    Mesuré en nombre de picks (sur les années du capital) rapporté à la moyenne des équipes, après avoir cédé `giving` picks.
    """
    teams = max(1, draft_capital["Team"].nunique())
    mean = len(draft_capital) / teams
    if mean <= 0:
        return 1.0
    if int(giving) <= 0:                                         # le nombre de picks ne baisse pas (échange à nombre égal) : pas de malus
        return 1.0
    after = int((draft_capital["Owner"] == team).sum()) - int(giving)
    if after < PICK_FLOOR_RATIO * mean:
        return PICK_FORBIDDEN
    return min(PICK_SCARCITY_CAP, float(np.exp(PICK_SCARCITY_RATE * max(0.0, PICK_COMFORT_RATIO - after / mean))))


RETAIN_COMFORT = 0.70            # une équipe qui a déjà cédé plus de 30 % de ses propres picks devient très réticente à en céder d'autres
RETAIN_RATE = 3.5                # malus exponentiel : exp(3,5 x manque) ; x1,4 à 60 % gardés, x2 à 50 %, x3 à 40 %, x8 (plafond) vers 0 %
RETAIN_CAP = 8.0


def retention_multiplier(draft_capital, team, giving_own=0):
    """Multiplicateur de ce que `team` exige pour céder `giving_own` de ses propres picks : 1 tant qu'elle en garde au moins 70 %, exponentiel en dessous."""
    own = draft_capital["Team"] == team
    return _retention(int(own.sum()), int((own & (draft_capital["Owner"] == team)).sum()) - int(giving_own))


def _retention(total, kept):
    if total <= 0:
        return 1.0
    return min(RETAIN_CAP, float(np.exp(RETAIN_RATE * max(0.0, RETAIN_COMFORT - kept / total))))


# Fourchette de 1ers et 2es tours détenus (sur les 3 années du capital, 3 picks par tour d'origine) : sous le minimum, l'équipe vend très cher ; au-dessus
# du maximum, elle n'en veut plus. Empêche les équipes sans aucun 1er tour d'un côté et celles qui en ont 4 de l'autre, sans figer le marché.
TIER_BANDS = {1: (2, 4), 2: (2, 5)}      # tour -> (minimum conservé, maximum détenu)
TIER_FLOOR = {1: 1, 2: 1}                 # plancher ABSOLU : jamais moins (un seul 1er tour sur 3 ans reste admissible pour un coup de poker, zéro non)
TIER_RATE = 0.7                           # exp(0.7 x écart à la fourchette) : x2 à un pick sous le minimum (permis, mais cher)
TIER_RATE_ABOVE = 2.0                     # au-dessus du maximum : x7 par pick en trop
TIER_CAP = 10.0
TIER_FORBIDDEN = 1e6                      # multiplicateur prohibitif sous le plancher


def tier_count(draft_capital, team, rnd):
    return int(((draft_capital["Owner"] == team) & (draft_capital["Round"] == rnd)).sum())


def tier_multipliers(count_after, rnd):
    """(multiplicateur du prix de vente si l'équipe tombe sous son minimum, diviseur de la valeur d'achat si elle dépasse son maximum) pour le tour `rnd`."""
    lo, hi = TIER_BANDS[rnd]
    if count_after < TIER_FLOOR.get(rnd, 0):
        return (TIER_FORBIDDEN, min(TIER_CAP, float(np.exp(TIER_RATE_ABOVE * max(0, count_after - hi)))))
    return (min(TIER_CAP, float(np.exp(TIER_RATE * max(0, lo - count_after)))), min(TIER_CAP, float(np.exp(TIER_RATE_ABOVE * max(0, count_after - hi)))))


PICK_HOARD_COUNT_RATIO = 1.3     # au-delà de 1,15 x le nombre moyen de picks (~24 sur 3 saisons), une équipe IA devient réticente à en recevoir de nouveaux
PICK_HOARD_COUNT_RATE = 4.0      # malus EXPONENTIEL : exp(4 x excès) ; x3 à 30 picks sur 3 saisons (10 par saison), x12 (plafond) vers 37
PICK_HOARD_CAP = 12.0


def _glut(owned, receiving, mean):
    if receiving <= 0:                                           # le nombre de picks n'augmente pas (échange à nombre égal) : pas de malus
        return 1.0
    after = owned + receiving
    return min(PICK_HOARD_CAP, float(np.exp(PICK_HOARD_COUNT_RATE * max(0.0, after / mean - PICK_HOARD_COUNT_RATIO)))) if mean > 0 else 1.0


def glut_multiplier(draft_capital, team, receiving=0):
    """Multiplicateur de ce que `team` exige pour recevoir `receiving` picks de plus : 1 tant qu'elle en a un nombre normal, jusqu'à x2 si elle en accumule."""
    mean = len(draft_capital) / max(1, draft_capital["Team"].nunique())
    return _glut(int((draft_capital["Owner"] == team).sum()), int(receiving), mean)


def _scarcity(owned, giving, mean):
    if giving <= 0:
        return 1.0
    after = owned - giving
    if mean > 0 and after < PICK_FLOOR_RATIO * mean:
        return PICK_FORBIDDEN
    return min(PICK_SCARCITY_CAP, float(np.exp(PICK_SCARCITY_RATE * max(0.0, PICK_COMFORT_RATIO - after / mean)))) if mean > 0 else 1.0


def overstocked(draft_capital, team, extra=0):
    """Vrai si `team` détiendrait plus de PICK_COUNT_LIMIT x la moyenne de la ligue en recevant `extra` picks de plus (le plafond en valeur ne voit pas les piles de picks de fin de tour)."""
    counts = draft_capital["Owner"].value_counts()
    mean = float(len(draft_capital)) / max(1, draft_capital["Team"].nunique())
    return mean > 0 and int(counts.get(team, 0)) + extra > PICK_COUNT_LIMIT * mean


def trim_window(draft_capital, year):
    """Retire les picks au-delà de la fenêtre échangeable (draft de `year` et PICK_WINDOW - 1 suivantes)."""
    return draft_capital[draft_capital["Year"] <= year + PICK_WINDOW - 1].copy()


def hoard_share(draft_capital, team, extra=0.0):
    """Part du capital de picks de la ligue détenue par `team` après avoir reçu `extra` de valeur (plus tout ce qu'elle possède déjà)."""
    values = draft_capital["Value"].astype(float)
    total = float(values.sum())
    return (float(values[draft_capital["Owner"] == team].sum()) + extra) / total if total > 0 else 0.0


def find_trade(selection, rnd, seller, draft_capital, philosophy, gaps, trade_counts=None, year=None,
               excluded_buyers=(), rng=None, skills=None):
    """
    Meilleure offre pour le pick `selection` détenu par `seller`, ou None.
    draft_capital : colonnes Team, Round, Year, Owner, Pick, Value ; philosophy : index = équipe ;
    gaps : {équipe: écart de tableau} ; trade_counts : {équipe: échanges déjà faits dans cette draft} ;
    excluded_buyers : équipes qui ne peuvent pas acheter (l'équipe humaine ne se fait jamais prendre ses picks sans accord) ;
    rng : si fourni, l'échange n'est conclu qu'avec la probabilité `trade_probability` (sinon toujours : mode déterministe).
    Retourne {"buyer", "picks": [clés], "bundle_value", "asking", "willingness"}.
    """
    trade_counts = trade_counts or {}
    if trade_counts.get(seller, 0) >= MAX_TRADES_PER_TEAM:
        return None
    on_clock = draft_capital[(draft_capital["Pick"] == selection) & ((draft_capital["Year"] == year) if year else True)]
    if on_clock.empty:
        return None
    base = float(on_clock.iloc[0]["Value"])
    clock_pos = draft_capital.index.get_loc(on_clock.index[0])
    values_all = draft_capital["Value"].to_numpy(dtype=float)
    owner_positions = draft_capital.groupby("Owner").indices       # {équipe: positions de ses picks}, calculé une seule fois
    years_all = draft_capital["Year"].to_numpy()
    far_all = years_all > years_all.min()                           # picks qui survivront à la prochaine draft
    survivor_floor_value = survivor_floor(draft_capital)
    clock_far = int(far_all[clock_pos])
    teams_all, rounds_all, owners_all = (draft_capital[c].to_numpy() for c in ("Team", "Round", "Owner"))
    issued = Counter(teams_all.tolist())                              # comptes de la ligue, faits une fois pour les 32 acheteurs
    kept_own = Counter(teams_all[teams_all == owners_all].tolist())
    in_tier = {tier: Counter(owners_all[rounds_all == tier].tolist()) for tier in TIER_BANDS}
    survivors_buyer = lambda t: int(far_all[owner_positions.get(t, [])].sum())      # noqa: E731

    seller_phil = philosophy.loc[seller] if seller in philosophy.index else {}
    asking = base * (1 + (8 - rnd) * EARLY_ROUND_BONUS) * hold_multiplier(seller_phil) * (1 + gaps.get(seller, 0) / 100)
    if str(on_clock.iloc[0]["Team"]) == seller and int(rnd) > PREMIUM_FREE_ROUNDS:
        asking *= retention_multiplier(draft_capital, seller, giving_own=1)          # il a déjà cédé beaucoup de ses propres picks : il ne brade pas celui-ci
    if int(rnd) in TIER_BANDS:                                    # le vendeur qui n'aurait plus assez de 1ers / 2es tours ne brade pas celui-ci
        asking *= tier_multipliers(tier_count(draft_capital, seller, int(rnd)) - 1, int(rnd))[0]
    seller_gain = acquire_multiplier(seller_phil)
    tol = ROUND_TOLERANCE.get(int(rnd), max(ROUND_TOLERANCE.values()))
    seller_tol = min(0.9, _tolerance(tol, skills, seller))
    mean_picks = len(draft_capital) / max(1, draft_capital["Team"].nunique())
    seller_glut = _glut(len(owner_positions.get(seller, [])), min_bundle(rnd) - 1, mean_picks)      # le vendeur qui accumule déjà exige davantage pour en recevoir encore

    best, best_idx = None, None
    for buyer in philosophy.index:
        if buyer == seller or buyer in excluded_buyers or trade_counts.get(buyer, 0) >= MAX_TRADES_PER_TEAM:
            continue
        buyer_phil = philosophy.loc[buyer]
        willingness = base * acquire_multiplier(buyer_phil) * (1 + gaps.get(buyer, 0) / 100) * (1 + _tolerance(tol, skills, buyer)) + ABSOLUTE_SLACK
        low = max(0.0, asking / seller_gain * (1 - seller_tol) * seller_glut - ABSOLUTE_SLACK)   # valeur brute minimale pour que le vendeur y trouve son compte
        if willingness <= low:
            continue
        positions = owner_positions.get(buyer)
        if positions is None:
            continue
        owned = len(positions)
        positions = positions[positions != clock_pos]
        if len(positions) < min_bundle(rnd):
            continue
        # plancher dur : donner k picks pour un seul ne doit pas faire tomber l'acheteur sous PICK_FLOOR_RATIO x la moyenne (quels que soient les picks donnés, les siens ou non)
        max_k = max(1, int(np.floor(owned - PICK_FLOOR_RATIO * mean_picks + 1 + 1e-9)))
        if max_k < min_bundle(rnd):
            continue
        max_far = max(0, int(np.floor(survivors_buyer(buyer) + clock_far - survivor_floor_value + 1e-9)))     # picks lointains que l'acheteur peut encore donner
        vals = values_all[positions]
        # malus de l'acheteur (rétention : il a déjà dispersé ses propres picks ; rareté : il en manque et le lot en réduit le nombre) : seulement sur
        # SES PROPRES picks du lot (payer avec des picks acquis ailleurs ne coûte rien de plus) et seulement si le nombre de picks baisse (k > 1)
        buyer_own = (teams_all[positions] == buyer) & (rounds_all[positions] > PREMIUM_FREE_ROUNDS)
        penalty = _retention(issued[buyer], kept_own[buyer]) * _scarcity(len(positions) + 1, min_bundle(rnd), mean_picks)
        cost = vals * np.where(buyer_own, penalty, 1.0)
        rounds_p = rounds_all[positions]
        for tier in TIER_BANDS:                                   # ses propres 1ers / 2es tours coûtent plus cher à l'acheteur s'il tombe sous son minimum ; trop en recevoir l'en dissuade
            after = in_tier[tier][buyer] + (1 if int(rnd) == tier else 0)
            cost = cost * np.where(rounds_p == tier, tier_multipliers(after - 1, tier)[0], 1.0)
        if int(rnd) in TIER_BANDS:
            willingness /= tier_multipliers(in_tier[int(rnd)][buyer] + 1, int(rnd))[1]
            if willingness <= low:
                continue
        home = np.where((teams_all[positions] == seller) & (rounds_all[positions] > PREMIUM_FREE_ROUNDS),
                        HOME_PICK_PREMIUM - 1.0, 0.0) * vals
        if year:                                                      # les picks de cette draft disparaissent aussitôt : ils déplacent moins de capital futur que des picks futurs
            home = home + np.where(years_all[positions] == year, CURRENT_YEAR_PREFERENCE, 0.0) * vals
        found = _bundle(vals, low, willingness, "max", min_bundle(rnd), cost=cost, bonus=home, max_k=max_k, far=far_all[positions], max_far=max_far)
        if found is not None and (best is None or found[1] > best["bundle_value"] + 1e-9):
            idx, total = found
            best_idx = positions[idx]
            best = {"buyer": buyer, "bundle_value": total, "asking": float(low), "willingness": float(willingness),
                    "pick_value": base}
    if best is None or (rng is not None and rng.random() >= trade_probability(rnd, seller_phil)):
        return None
    if seller not in excluded_buyers and (hoard_share(draft_capital, seller, best["bundle_value"] - base) > PICK_HOARD_LIMIT
                                          or overstocked(draft_capital, seller, len(best_idx) - 1)):
        return None                                      # le vendeur IA accumule déjà trop de capital ou de picks : pas de dynasties de picks
    best["picks"] = [pick_key(r) for _, r in draft_capital.iloc[best_idx].iterrows()]      # les clés ne sont construites que pour l'offre retenue
    return best


def best_bundle_under(values, limit, max_k=MAX_BUNDLE, weights=None):
    """
    Plus grande valeur de lot (1 à max_k picks parmi `values`) qui ne dépasse pas `limit`.
    Retourne (indices, somme) ou None. Sert à calculer la meilleure offre en picks qu'une équipe peut faire.
    """
    values = np.asarray(values, dtype=float)
    if len(values) == 0 or limit <= 0:
        return None
    eff = values * np.asarray(weights, dtype=float) if weights is not None else values      # `weights` : coût perçu (picks d'origine plus chers à céder)
    best = None
    for k in range(1, max_k + 1):
        combos = _combos(len(values), k)
        if len(combos) == 0:
            continue
        sums = values[combos].sum(axis=1)
        ok = eff[combos].sum(axis=1) <= limit + 1e-9
        if not ok.any():
            continue
        j = int(np.argmax(np.where(ok, sums, -1.0)))
        if best is None or sums[j] > best[1] + 1e-9:
            best = (combos[j], float(sums[j]))
    return best


def find_proposal(selection, rnd, seller, buyer, draft_capital, philosophy, gaps, trade_counts=None, year=None):
    """
    Offre qu'une équipe IA (`seller`, on the clock) fait à `buyer` (l'utilisateur) : son pick contre un lot de picks
    du buyer. On propose le lot le plus juste (le moins cher) qui satisfait le vendeur. None s'il n'y en a pas.
    """
    trade_counts = trade_counts or {}
    if trade_counts.get(seller, 0) >= MAX_TRADES_PER_TEAM or trade_counts.get(buyer, 0) >= MAX_TRADES_PER_TEAM:
        return None
    on_clock = draft_capital[(draft_capital["Pick"] == selection) & ((draft_capital["Year"] == year) if year else True)]
    if on_clock.empty:
        return None
    base = float(on_clock.iloc[0]["Value"])
    seller_phil = philosophy.loc[seller] if seller in philosophy.index else {}
    asking = base * (1 + (8 - rnd) * EARLY_ROUND_BONUS) * hold_multiplier(seller_phil) * (1 + gaps.get(seller, 0) / 100)
    tol = ROUND_TOLERANCE.get(int(rnd), max(ROUND_TOLERANCE.values()))
    low = max(0.0, asking / acquire_multiplier(seller_phil) * (1 - tol) - ABSOLUTE_SLACK)
    willingness = base * (1 + gaps.get(buyer, 0) / 100) * (1 + tol) + ABSOLUTE_SLACK
    picks = draft_capital[(draft_capital["Owner"] == buyer) & (draft_capital.index != on_clock.index[0])]
    if len(picks) < min_bundle(rnd):
        return None
    found = _bundle(picks["Value"].values.astype(float), low, max(willingness, low * 1.03), "min", min_bundle(rnd))
    if found is None:
        return None
    idx, total = found
    return {"buyer": buyer, "seller": seller, "picks": [pick_key(r) for _, r in picks.iloc[idx].iterrows()],
            "bundle_value": total, "asking": float(low), "willingness": float(willingness), "pick_value": base}


def apply_trade(order, draft_capital, selection, seller, trade, year):
    """
    Applique l'échange : le pick `selection` passe à l'acheteur, le lot passe au vendeur.
    order : DataFrame (Teams, Round, Pick) de la draft en cours ; renvoie (order, draft_capital) modifiés (copies).
    """
    order, dc = order.copy(), draft_capital.copy()
    buyer = trade["buyer"]
    TRADE_STATS["draft_trades"] += 1
    TRADE_STATS["draft_picks"] += 1 + len(trade["picks"])
    for key in trade["picks"]:                                   # picks déplacés par tour (health check : un 1er tour change-t-il de main ?)
        TRADE_STATS[f"round{int(key.split('-')[1])}_moved"] += 1
    sel_round = draft_capital.loc[(draft_capital["Pick"] == selection) & (draft_capital["Year"] == year), "Round"]
    if len(sel_round):
        TRADE_STATS[f"round{int(sel_round.iloc[0])}_moved"] += 1
    # pick échangé
    sel_mask = (dc["Pick"] == selection) & (dc["Year"] == year)
    dc.loc[sel_mask, "Owner"] = buyer
    order.loc[order["Pick"] == selection, "Teams"] = buyer
    # lot de picks
    keys = pick_keys(dc)
    in_bundle = keys.isin(trade["picks"])
    dc.loc[in_bundle, "Owner"] = seller
    current = dc[in_bundle & (dc["Year"] == year)]["Pick"].tolist()
    if current:
        order.loc[order["Pick"].isin(current), "Teams"] = seller
    return order, dc


def consume_pick(draft_capital, selection, year):
    """Retire du capital le pick qui vient d'être utilisé."""
    return draft_capital[~((draft_capital["Pick"] == selection) & (draft_capital["Year"] == year))]


def rollover_capital(draft_capital, year):
    """
    Fin de draft : les picks de `year` sont tous consommés ; les numéros de pick des années suivantes redeviennent
    génériques (1000 x tour) et une nouvelle année de picks est ajoutée (chaque équipe garde 3 ans d'avance).
    """
    dc = draft_capital[(draft_capital["Year"] > year) & (draft_capital["Year"] <= year + PICK_WINDOW)].copy()     # fenêtre de PICK_WINDOW drafts après celle-ci
    dc["Pick"] = (dc["Pick"] // 1000) * 1000
    if dc["Year"].max() >= year + PICK_WINDOW:
        return dc
    latest = dc[dc["Year"] == dc["Year"].max()].copy()
    latest["Year"] += 1
    latest["Owner"] = latest["Team"]                     # une nouvelle année de picks appartient d'abord à chaque équipe (ne pas hériter des propriétaires de l'année précédente : un club qui accumulait les picks lointains en recevait autant l'année suivante, sans rien payer)
    return pd.concat([dc, latest], ignore_index=True)


