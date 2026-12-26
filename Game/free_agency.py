"""
Free agency par enchères hebdomadaires (logique pure, sans fichiers).

Chaque agent libre arrive avec un prix minimum ("asking") au-dessus de sa valeur de marché : plus c'est une vedette,
plus il est confiant. Chaque semaine :
  * les équipes (IA et vous) enchérissent avec une offre maximale ;
  * il signe avec la plus haute offre qui atteint son prix minimum ; il paie max(prix minimum, 2e offre + 2 %),
    jamais plus que son offre maximale (enchère à procuration) ;
  * si personne n'atteint son prix minimum, il baisse ses prétentions pour la semaine suivante.
Les vedettes trop confiantes restent donc sur le marché quelques semaines. La période dure FA_WEEKS semaines.
"""
from Game import guarantees as GU
from Game import signing as SG
from Players.spread import K as SPREAD_K
import numpy as np

FA_WEEKS = 8                       # la free agency réelle s'étale sur ~6 semaines avant la draft puis des semaines de queue
MIN_SALARY = 1_000_000
POOL_SIZE = 300                    # nombre d'agents libres mis aux enchères (les meilleurs selon la valeur de marché)
OUTBID_INCREMENT = 0.02            # le prix payé dépasse la 2e offre de 2 %
FLOOR_RATIO = 0.65                 # un joueur n'accepte jamais moins de 65 % de sa valeur de marché
LATE_FLOOR_RATIO = 0.55            # ...et 55 % en fin de période
DROP_RANGE = (0.07, 0.13)          # baisse hebdomadaire des prétentions d'un joueur non signé
WEEKLY_SIGNING_LIMIT = [5, 4, 3, 3, 2, 2, 2, 2]     # signatures max par équipe IA et par semaine
STAR_MARKET = 9_000_000             # valeur de marché à partir de laquelle un joueur est suivi par toutes les équipes
ATTENTION = 0.40                   # chance qu'une équipe étudie un joueur donné une semaine donnée (moins pour les vedettes : tout le monde les suit)
STAR_ATTENTION = 0.85
AI_ROSTER_LIMIT = 62               # une équipe IA ne dépasse pas ce nombre de joueurs pendant la free agency


def initial_asking(market, rank_fraction, rng):
    """
    Prétention initiale d'un joueur : valeur de marché x (1 + confiance). `rank_fraction` : 0 = meilleur du marché,
    1 = dernier. Les vedettes demandent en moyenne +30 % (parfois +50 %), les joueurs de rotation +10 %.
    """
    star = max(0.0, 1.0 - rank_fraction / 0.35)          # 1 pour le haut du marché, 0 au-delà des 35 % meilleurs
    confidence = np.clip(rng.normal(0.08 + 0.22 * star, 0.10), -0.03, 0.55)
    return float(max(MIN_SALARY, round(market * (1 + confidence), -3)))


def floor_price(market, week):
    ratio = LATE_FLOOR_RATIO if week >= FA_WEEKS - 2 else FLOOR_RATIO
    return float(max(MIN_SALARY, round(market * ratio, -3)))


def lowered_asking(asking, market, week, rng):
    """Prétention de la semaine suivante pour un joueur resté sans offre."""
    drop = rng.uniform(*DROP_RANGE)
    return float(max(floor_price(market, week), round(asking * (1 - drop), -3)))


def contract_years(age, rng):
    if age <= 25:
        return int(rng.integers(3, 6))
    if age <= 28:
        return int(rng.integers(3, 5))
    if age <= 31:
        return int(rng.integers(2, 4))
    return int(rng.integers(1, 3))


SPEND_BOOST = 0.30                 # une équipe qui a du capital à dépenser (marge salariale, picks) paie jusqu'à 30 % de plus pour un joueur qui la renforce
SPEND_MARGINAL = 0.9              # ... et s'intéresse aux joueurs un peu sous son titulaire (écart en points de spread) quand elle veut se renforcer


BACKUP_RATIO = 0.2        # poste à un seul titulaire (QB, K, P, LS) : un remplaçant vaut une fraction de ce que vaut un titulaire sur le marché


def team_valuation(market, team_grade, true_grade, threshold, count, minimum, starters, rng, spend=0.0):
    """
    Ce qu'une équipe est prête à payer au maximum pour un agent libre (None = pas intéressée).
    threshold : note du n-ième meilleur joueur de l'équipe à ce poste (n = nombre de titulaires).
    """
    if count < minimum:
        factor = 1.25                       # poste dégarni : il faut un joueur
    elif team_grade > threshold + 3 * SPREAD_K:
        factor = 1.15                       # amélioration nette d'un titulaire
    elif team_grade > threshold:
        factor = 1.02                       # titulaire marginal
    elif spend >= 0.5 and team_grade > threshold - SPEND_MARGINAL * SPREAD_K and count >= starters:
        factor = 0.95 * (BACKUP_RATIO if starters == 1 else 1.0)         # équipe qui doit dépenser : elle prend aussi un joueur à peine sous son titulaire (concurrence, profondeur de qualité)
    elif count < starters + 1:
        factor = 0.80 * (BACKUP_RATIO if starters == 1 else 1.0)         # remplaçant manquant : jamais le prix d'un titulaire sur un poste à un seul titulaire
    else:
        return None
    if spend > 0 and factor >= 1.0:
        factor *= 1 + SPEND_BOOST * spend                  # du capital à utiliser : on met le prix pour un joueur qui renforce l'équipe
    factor *= 1 + (team_grade - true_grade) / 100          # le scouting de l'équipe peut se tromper
    factor *= 1 + rng.normal(0, 0.05)
    value = market * factor
    return float(value) if value >= MIN_SALARY else None


def team_offers(p, teams, week, rng, user_team=None, signed=None):
    """Offres des équipes IA pour un joueur cette semaine : [{team, real (salaire), max (valeur pour le joueur), credit, years, guarantee, tiebreak}]."""
    limit = WEEKLY_SIGNING_LIMIT[min(week, len(WEEKLY_SIGNING_LIMIT)) - 1]
    signed = signed or {}
    pid, pos = p["player_id"], p["position"]
    offers = []
    for team, st in teams.items():
        if team == user_team or signed.get(team, 0) >= limit or st["size"] >= AI_ROSTER_LIMIT:
            continue
        g = st["grades"].get(pid)
        if pos in st.get("skip", ()):                      # poste que l'équipe ne joue pas (fullback d'une attaque spread) ou qu'elle a déjà au complet
            continue
        if g is None or rng.random() > min(1.0, (STAR_ATTENTION if p["market"] >= STAR_MARKET else ATTENTION) * (1.0 + 0.5 * st.get("spend", 0.0))):
            continue
        bid = team_valuation(p["market"], g, p["true_grade"], st["thresholds"].get(pos, -1e9),
                             st["counts"].get(pos, 0), st["minimum"].get(pos, 0), st["starters"].get(pos, 1), rng, st.get("spend", 0.0))
        if bid is not None:                                # risque de blessure, risque de comportement et rapport qualité / prix (Game/signing.py)
            bid *= SG.bid_factor(p.get("inj_risk", 0.0), st.get("behavior", {}).get(pid, 0.0), p["market"], p["asking"])
        if bid is None or bid < MIN_SALARY or bid > st["cap_room"] - st.get("reserve", 0):
            continue
        risk = p.get("inj_risk", 0.0)
        g = GU.offer_pct(p["age"], p["market"], MIN_SALARY, risk, st.get("gm"))                 # garantie et durée selon le GM et le risque de blessure
        years = GU.offer_years(contract_years(p["age"], rng), p["age"], p["market"], MIN_SALARY, st.get("gm"), risk)
        credit = GU.credit(g, years, p["age"], risk)
        offers.append({"team": team, "real": bid, "max": bid * credit, "credit": credit, "years": years, "guarantee": g, "tiebreak": rng.random()})
    return offers


def resolve_week(players, teams, user_bids, week, rng, user_team=None):
    """
    Résout une semaine d'enchères.
    players   : liste de dicts {player_id, position, age, market, asking, true_grade}
    teams     : {équipe: {"cap_room", "size", "counts": {poste: n}, "thresholds": {poste: note}, "grades": {pid: note},
                           "minimum": {poste: n}, "starters": {poste: n}, "reserve": $ à garder pour compléter l'effectif}}
                (modifié en place : cap_room, size, counts)
    user_bids : {player_id: {"max": salaire max, "years": n}} (offres de l'utilisateur, déjà validées côté cap ; "firm" : surenchère, payée telle quelle)
    Un joueur qui a "rivals" (et "standing") a déjà eu ses surenchères : ses offres IA sont celles-là.
    Retourne {"signings": [...], "asking": {pid: nouvelle prétention}, "user": {pid: {...résultat}}}.
    """
    limit = WEEKLY_SIGNING_LIMIT[min(week, len(WEEKLY_SIGNING_LIMIT)) - 1]
    signed_this_week = {t: 0 for t in teams}
    signings, new_asking, user_results = [], {}, {}
    for p in sorted(players, key=lambda x: (x.get("rivals") is None, -x["market"])):
        pid, pos = p["player_id"], p["position"]
        if p.get("rivals") is not None:                       # surenchères déjà jouées (Game/bidding_war.py) : les rivales sont connues, il leur faut encore la place
            offers = [dict(o) for o in p["rivals"] if signed_this_week[o["team"]] < limit and o["real"] <= teams[o["team"]]["cap_room"] - teams[o["team"]].get("reserve", 0)]
        else:
            offers = team_offers(p, teams, week, rng, user_team, signed_this_week)
        mine = user_bids.get(pid)
        if mine is not None:
            risk = p.get("inj_risk", 0.0)
            g = mine.get("guarantee")
            g = GU.offer_pct(p["age"], p["market"], MIN_SALARY, risk) if g is None else float(g)
            credit = GU.credit(g, int(mine["years"]), p["age"], risk) * float(mine.get("charm", 1.0))
            offers.append({"team": user_team, "real": float(mine["max"]), "max": float(mine["max"]) * credit, "credit": credit, "years": int(mine["years"]), "guarantee": g, "tiebreak": 2.0})
        valid = sorted((o for o in offers if o["max"] >= p["asking"]), key=lambda o: (-o["max"], -o["tiebreak"]))
        if not valid:
            new_asking[pid] = lowered_asking(p["asking"], p["market"], week, rng)
            if mine is not None:
                user_results[pid] = {"won": False, "reason": "No one reached their minimum price this week."}
            continue
        winner = valid[0]
        runner = valid[1]["max"] if len(valid) > 1 else 0.0
        price = max(p["asking"], runner * (1 + OUTBID_INCREMENT))
        shown = p.get("standing")                                            # offre annoncée pendant les surenchères : elle tient
        if shown and shown["team"] == winner["team"]:
            price = max(price, shown["value"])
        price = float(min(winner["max"], round(price, -3)))                  # en valeur pour le joueur (garantie et durée comprises)
        price = float(max(MIN_SALARY, round(price / winner["credit"], -3)))   # salaire annuel réel
        if winner["team"] == user_team and mine.get("firm"):
            price = float(max(MIN_SALARY, round(mine["max"], -3)))            # une surenchère est ferme : vous payez ce que vous avez annoncé
        if winner["team"] != user_team:
            st = teams[winner["team"]]
            if not shown:
                price = float(max(p["asking"] * 0.95, round(price * st.get("neg_factor", 1.0), -3)))   # un bon négociateur signe sous le prix
            st["cap_room"] -= price
            st["size"] += 1
            st["counts"][pos] = st["counts"].get(pos, 0) + 1
            signed_this_week[winner["team"]] += 1
        signings.append({"player_id": pid, "team": winner["team"], "salary": price, "years": winner["years"], "guarantee": winner["guarantee"], "credit": winner["credit"],
                         "bids": max(len(valid), p.get("war_bids", 0)), "runner_up": runner})
        if mine is not None:
            user_results[pid] = ({"won": True, "price": price, "bids": len(valid)} if winner["team"] == user_team else
                                 {"won": False, "reason": f"The {winner['team']} made a better offer."})
    return {"signings": signings, "asking": new_asking, "user": user_results}
