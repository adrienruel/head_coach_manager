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
import itertools

import numpy as np
import pandas as pd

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


# ---------------------------------------------------------------------------------------------
# Recherche et application d'un échange
# ---------------------------------------------------------------------------------------------
def min_bundle(rnd):
    """Aux tours 1 à 3 un échange porte sur au moins 2 picks ; aux tours 4 à 7 un simple échange 1 contre 1 suffit."""
    return MIN_BUNDLE if int(rnd) <= 3 else 1


def _bundle(values, low, high, mode="max", min_k=MIN_BUNDLE):
    """
    Meilleur lot (indices) de MIN_BUNDLE à MAX_BUNDLE picks dont la somme est dans [low, high] :
    la plus grande somme (mode "max", ce que le vendeur retient) ou la plus petite (mode "min", l'offre la plus juste).
    Retourne (indices, somme) ou None.
    """
    best = None
    for k in range(min_k, MAX_BUNDLE + 1):
        combos = _combos(len(values), k)
        if len(combos) == 0:
            continue
        sums = values[combos].sum(axis=1)
        ok = (sums >= low) & (sums <= high)
        if not ok.any():
            continue
        j = int(np.argmax(np.where(ok, sums, -1))) if mode == "max" else int(np.argmin(np.where(ok, sums, np.inf)))
        total = float(sums[j])
        if best is None or (total > best[1] if mode == "max" else total < best[1]):
            best = (combos[j], total)
    return best


def _tolerance(base, skills, team):
    """Marge de perte qu'une équipe accepte : un GM talentueux en échanges (Teams/gm_model.py) en accepte moins, un GM faible davantage."""
    if not skills or team not in skills:
        return base
    from Teams.gm_model import trade_scale
    return base / trade_scale(skills[team])


PICK_HOARD_LIMIT = 0.08          # une équipe IA qui vend son pick n'accepte plus de paquet qui la ferait dépasser 8 % du capital de picks de la ligue (moyenne : ~3 %)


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

    seller_phil = philosophy.loc[seller] if seller in philosophy.index else {}
    asking = base * (1 + (8 - rnd) * EARLY_ROUND_BONUS) * hold_multiplier(seller_phil) * (1 + gaps.get(seller, 0) / 100)
    seller_gain = acquire_multiplier(seller_phil)
    tol = ROUND_TOLERANCE.get(int(rnd), max(ROUND_TOLERANCE.values()))
    seller_tol = min(0.9, _tolerance(tol, skills, seller))

    best, best_idx = None, None
    for buyer in philosophy.index:
        if buyer == seller or buyer in excluded_buyers or trade_counts.get(buyer, 0) >= MAX_TRADES_PER_TEAM:
            continue
        buyer_phil = philosophy.loc[buyer]
        willingness = base * acquire_multiplier(buyer_phil) * (1 + gaps.get(buyer, 0) / 100) * (1 + _tolerance(tol, skills, buyer)) + ABSOLUTE_SLACK
        low = max(0.0, asking / seller_gain * (1 - seller_tol) - ABSOLUTE_SLACK)   # valeur brute minimale pour que le vendeur y trouve son compte
        if willingness <= low:
            continue
        positions = owner_positions.get(buyer)
        if positions is None:
            continue
        positions = positions[positions != clock_pos]
        if len(positions) < min_bundle(rnd):
            continue
        found = _bundle(values_all[positions], low, willingness, "max", min_bundle(rnd))
        if found is not None and (best is None or found[1] > best["bundle_value"] + 1e-9):
            idx, total = found
            best_idx = positions[idx]
            best = {"buyer": buyer, "bundle_value": total, "asking": float(low), "willingness": float(willingness),
                    "pick_value": base}
    if best is None or (rng is not None and rng.random() >= trade_probability(rnd, seller_phil)):
        return None
    if seller not in excluded_buyers and hoard_share(draft_capital, seller, best["bundle_value"] - base) > PICK_HOARD_LIMIT:
        return None                                      # le vendeur IA accumule déjà trop de capital : pas de dynasties de picks
    best["picks"] = [pick_key(r) for _, r in draft_capital.iloc[best_idx].iterrows()]      # les clés ne sont construites que pour l'offre retenue
    return best


def best_bundle_under(values, limit, max_k=MAX_BUNDLE):
    """
    Plus grande valeur de lot (1 à max_k picks parmi `values`) qui ne dépasse pas `limit`.
    Retourne (indices, somme) ou None. Sert à calculer la meilleure offre en picks qu'une équipe peut faire.
    """
    values = np.asarray(values, dtype=float)
    if len(values) == 0 or limit <= 0:
        return None
    best = None
    for k in range(1, max_k + 1):
        combos = _combos(len(values), k)
        if len(combos) == 0:
            continue
        sums = values[combos].sum(axis=1)
        ok = sums <= limit + 1e-9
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
    dc = draft_capital[draft_capital["Year"] > year].copy()
    dc["Pick"] = (dc["Pick"] // 1000) * 1000
    latest = dc[dc["Year"] == dc["Year"].max()].copy()
    latest["Year"] += 1
    return pd.concat([dc, latest], ignore_index=True)


