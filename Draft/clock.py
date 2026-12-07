"""
Chrono de draft (logique pure). Les durées sont en minutes de jeu ; l'interface les convertit en secondes réelles
(Game : `speed` = secondes réelles par minute de jeu).

Pour chaque pick, des événements sont tirés au hasard :
  - équipe IA "on the clock" :
      * `proposal` : une offre de l'IA à l'utilisateur apparaît (son pick contre un lot de picks de l'utilisateur) ;
      * `trade`    : entre 2 et 5 min, l'IA accepte la meilleure offre d'une autre équipe IA, s'il y en a une ;
      * `pick`     : l'IA sélectionne son joueur.
  - utilisateur "on the clock" :
      * `offer`    : entre 2 et 5 min, une équipe IA lui propose un lot pour son pick (`offer2` : seconde offre, rare) ;
      * `deadline` : à la fin du chrono, le staff choisit à sa place.
"""

# chrono réel de la NFL : tour 1 = 10 min, tour 2 = 7, tour 3 = 5, tours 4 à 7 = 4
CLOCK_MINUTES = {1: 10.0, 2: 7.0, 3: 5.0}
DEFAULT_CLOCK = 4.0
TRADE_WINDOW = (2.0, 5.0)
PROPOSAL_PROBABILITY = 0.6

# --- anti-spam : l'IA ne doit pas vous harceler d'offres
MAX_OFFERS_PER_PICK = 2              # offres pendant VOTRE pick (la 2e est rare et espacée)
SECOND_OFFER_PROBABILITY = 0.35
SECOND_OFFER_GAP = (2.0, 3.0)        # minutes de jeu après la première offre
MAX_PROMPTS_PER_DRAFT = 10           # offres + propositions adressées à l'utilisateur, au total
MIN_PICKS_BETWEEN_PROPOSALS = 3      # picks entre deux propositions faites sur le pick d'une autre équipe
FATIGUE_PER_DECLINE = 0.6            # chaque refus (ou offre ignorée) réduit la fréquence des suivantes


def fatigue(declines):
    """Multiplicateur de fréquence des offres : 1 au départ, x0.6 par refus consécutif, remis à 1 après un accord."""
    return FATIGUE_PER_DECLINE ** max(0, int(declines))


def prompt_allowed(prompts, current_index, kind, pending):
    """
    L'IA peut-elle vous adresser une offre (kind='offer') ou une proposition (kind='proposal') maintenant ?
    prompts : {"count", "declines", "last_pick_idx"} ; pending : une offre ou proposition attend déjà votre réponse.
    """
    if pending or prompts.get("count", 0) >= MAX_PROMPTS_PER_DRAFT:
        return False
    if kind == "proposal" and current_index - prompts.get("last_pick_idx", -999) < MIN_PICKS_BETWEEN_PROPOSALS:
        return False
    return True


def clock_limit(rnd):
    return CLOCK_MINUTES.get(int(rnd), DEFAULT_CLOCK)


def schedule(rng, rnd, user_on_clock, declines=0, limit=None):
    """
    Événements d'un pick : dict {nom: minute de jeu}.
    `declines` : refus consécutifs de l'utilisateur ; ils rendent les offres plus rares (anti-spam).
    """
    limit = limit if limit else clock_limit(rnd)
    lo, hi = TRADE_WINDOW
    hi = min(hi, 0.8 * limit)
    t_trade = float(rng.uniform(lo, max(lo, hi)))
    f = fatigue(declines)
    if user_on_clock:
        events = {"limit": limit, "deadline": limit}
        if rng.random() < f:
            events["offer"] = t_trade
            t2 = t_trade + float(rng.uniform(*SECOND_OFFER_GAP))
            if MAX_OFFERS_PER_PICK > 1 and rng.random() < SECOND_OFFER_PROBABILITY * f and t2 < limit - 0.5:
                events["offer2"] = t2
        return events
    t_pick = float(rng.uniform(0.4 * limit, 0.9 * limit))
    t_pick = min(limit, max(t_pick, t_trade + 0.3))
    events = {"limit": limit, "trade": t_trade, "pick": t_pick}
    if rng.random() < PROPOSAL_PROBABILITY * f:
        events["proposal"] = float(rng.uniform(0.5, max(0.6, t_trade - 0.2)))
    return events


def next_event(events, fired, elapsed):
    """Prochain événement non déclenché : (nom, minute) ou None."""
    pending = [(t, name) for name, t in events.items() if name != "limit" and name not in fired and t >= elapsed - 1e-9]
    if not pending:
        return None
    t, name = min(pending)
    return name, t
