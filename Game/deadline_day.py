"""
Deadline Day : le dernier jour des échanges de la saison, vécu comme un compte à rebours.

La fenêtre qui précède la semaine 9 concentre une grande part des échanges de la saison (33 à 60 % dans la NFL, ~17 échanges par saison en tout).
Quand vous jouez, ces échanges entre équipes IA ne sont donc pas faits d'un coup : ils tombent un par un pendant un chrono réel, de plus en plus
serrés vers la fin, pendant que vous pouvez vous-même proposer, accepter ou refuser des échanges. À zéro, la fenêtre se ferme.
Sans équipe humaine (health check), les échanges de la deadline sont faits d'un coup (Game/trade_api._weekly_ai_trades).
"""
import time
import zlib

import numpy as np

from Game import trade_api, trade_windows
from Game.core import write_save

DURATION = 240.0                  # secondes réelles de la journée
TRADES = (6, 10)                  # échanges entre équipes IA pendant la journée (min, max inclus)
OFFERS = (3, 5)                   # offres reçues pendant la journée (équipes IA qui vous appellent pour un de vos joueurs)
OFFER_LIFETIME = 50.0             # secondes pour répondre à une offre avant qu'elle ne soit retirée


def is_deadline(save):
    return save.get("phase") == "season" and int(save.get("week", 0)) == trade_windows.TRADE_DEADLINE_WEEK - 1


def _fresh(save):
    st = save.get("deadline_day")
    return st if st and st.get("year") == save.get("year") else None


def prepare(save):
    """Prépare la journée (appelé après la dernière semaine avant la deadline) : calendrier des échanges IA, chrono pas encore lancé."""
    rng = np.random.default_rng(zlib.crc32(f"deadline-day-{save['year']}".encode()))
    n = int(rng.integers(TRADES[0], TRADES[1] + 1))
    at = sorted(float(1.0 - (1.0 - u) ** 2) for u in rng.random(n))       # de plus en plus d'échanges vers la fin
    m = int(rng.integers(OFFERS[0], OFFERS[1] + 1))
    offers_at = sorted(float(0.08 + 0.85 * u) for u in rng.random(m))
    save["deadline_day"] = {"year": save["year"], "started": None, "duration": DURATION, "at": at, "done": 0, "feed": [], "closed": False,
                            "offers_at": offers_at, "offers_done": 0, "offers": [], "declined": 0}
    write_save(save)


def start(save):
    st = _fresh(save)
    if not st or not is_deadline(save):
        raise ValueError("The trade deadline is not open.")
    if st["started"] is None:
        st["started"] = time.time()
        write_save(save)
    return state(save)


def _run_due(save, st, elapsed):
    changed = False
    while st["done"] < len(st["at"]) and (elapsed >= st["duration"] or st["at"][st["done"]] * st["duration"] <= elapsed):
        rng = np.random.default_rng(zlib.crc32(f"deadline-{save['year']}-{st['done']}".encode()))
        for t in trade_api.ai_trade_round(save, rng, attempts=300, max_trades=1):
            st["feed"].append({**t, "minute": round(st["at"][st["done"]] * 100)})
        st["done"] += 1
        changed = True
    return changed


def _make_offer(save, st, k):
    """Une équipe IA appelle pour un de vos joueurs : meilleure offre de picks qu'elle accepterait d'exécuter, au-dessus de la valeur du joueur pour vous."""
    from Game import modes
    if not modes.handles(save, "trades"):
        return None
    rng = np.random.default_rng(zlib.crc32(f"deadline-offer-{save['year']}-{k}".encode()))
    ctx = trade_api.TradeContext(save)
    me = save["team"]
    mine = [p for p in ctx.roster(me) if not p["locked"]]
    if not mine:
        return None
    ai = [t for t in ctx.teams if t != me]
    taken = {o["player_id"] for o in st["offers"]}
    for _ in range(12):
        p = mine[int(rng.integers(0, len(mine)))] if rng.random() < 0.5 else sorted(mine, key=lambda q: -q["ask"])[int(rng.integers(0, min(8, len(mine))))]
        if p["player_id"] in taken:
            continue
        team = str(rng.choice(ai))
        o = trade_api.offer_for_player(ctx, save, team, p["player_id"])
        if o and o["value"] >= 0.9 * trade_api._my_value(ctx, save, p["player_id"]) + 30:
            return {"id": f"{save['year']}-{k}", "team": team, "mode": o["mode"], "player_id": p["player_id"], "name": p["name"], "position": p["position"],
                    "age": p["age"], "grade": round(p["grade"], 1), "picks": o["picks"], "labels": o["labels"], "value": o["value"], "my_value": trade_api._my_value(ctx, save, p["player_id"])}
    return None


def _run_offers(save, st, elapsed):
    changed = False
    while st["offers_done"] < len(st["offers_at"]) and st["offers_at"][st["offers_done"]] * st["duration"] <= elapsed:
        offer = _make_offer(save, st, st["offers_done"])
        if offer:
            offer["expires"] = st["started"] + st["offers_at"][st["offers_done"]] * st["duration"] + OFFER_LIFETIME
            st["offers"].append(offer)
        st["offers_done"] += 1
        changed = True
    return changed


def decline(save, offer_id):
    st = _fresh(save)
    if st:
        st["offers"] = [o for o in st["offers"] if o["id"] != offer_id]
        st["declined"] = st.get("declined", 0) + 1
        write_save(save)
    return state(save)


def state(save):
    """État de la journée : temps restant, échanges déjà conclus ; fait tomber les échanges dont l'heure est passée et ferme la fenêtre à zéro."""
    st = _fresh(save)
    if not st:
        return {"active": False}
    if st["started"] is None:
        if not is_deadline(save):                       # fenêtre passée sans lancer le chrono : plus de bandeau
            return {"active": False}
        return {"active": True, "started": False, "closed": False, "remaining": st["duration"], "duration": st["duration"], "feed": [], "planned": len(st["at"])}
    elapsed = time.time() - st["started"]
    changed = False
    if not st["closed"]:
        changed = _run_due(save, st, elapsed)
        changed = _run_offers(save, st, min(elapsed, st["duration"])) or changed
        if elapsed >= st["duration"]:
            st["closed"], changed = True, True
    if changed:
        write_save(save)
    return {"active": not st["closed"], "started": True, "closed": st["closed"], "duration": st["duration"],
            "remaining": max(0.0, st["duration"] - elapsed) if not st["closed"] else 0.0, "feed": list(reversed(st["feed"])), "planned": len(st["at"]),
            "offers": [] if st["closed"] else [{**o, "left": round(o["expires"] - time.time(), 1)} for o in st["offers"] if o["expires"] > time.time()]}


def finish(save):
    """Ferme la journée tout de suite (vous passez à la suite) : les échanges IA restants tombent maintenant."""
    st = _fresh(save)
    if st and not st["closed"]:
        _run_due(save, st, st["duration"])
        st["closed"] = True
        write_save(save)
    return state(save)


def assert_open(save):
    """Les échanges de la deadline sont refusés une fois la journée terminée."""
    st = _fresh(save)
    if st and st["closed"] and is_deadline(save):
        raise ValueError("The trade deadline has passed.")
