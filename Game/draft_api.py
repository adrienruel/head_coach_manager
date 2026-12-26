"""
Draft côté jeu : préparation, état pour l'interface, choix de l'utilisateur, simulation et clôture.

Ce module fait partie de Game/engine.py (façade qui réexporte tout) : voir ce fichier pour la vue d'ensemble.
"""
import os
import pandas as pd
from Draft.session import DraftSession as _DraftSession
from Game.core import _fmt, write_save
from Game.lifecycle import _prepare_pick_order


MOCK_PICKS = 32


def prepare_draft(save, progress):
    """Génère la classe de prospects, les tableaux de draft de chaque équipe et l'ordre de sélection."""
    import Draft.draft_preparation as draft_preparation
    import Draft.draftboard as draftboard
    import Draft.generate_all_prospects as generate_all_prospects
    import Draft.generate_prospects_potential as generate_prospects_potential
    import Teams.team_needs_generate as team_needs_generate
    import warnings
    warnings.filterwarnings("ignore")
    year = save["year"]
    progress("Draft: prospect class...")
    from Draft import college_season, legends
    if college_season.ensure_class(year, progress, legends.enabled(save)):          # déjà générée au début de la saison : on la garde (et sa saison universitaire)
        from Game import memories, personas
        memories.safe(personas.on_class, save)
    college_season.finish_season()
    progress("Draft: team needs...")
    team_needs_generate.main()
    progress("Draft: draft boards for each team (scouting)...")
    draftboard.main()
    draft_preparation.main()
    _prepare_pick_order(year)
    save["draft"] = {"picks": [], "finished": False, "mock": _espn_mock()}
    save["phase"] = "draft"
    write_save(save)
    _draft_day_player_trades(save)
    from Game import news
    news.on_draft_open(save)                                   # actualités : preview finale de la draft


DRAFT_PLAYER_TRADES = (0, 4)          # [min, max[ d'échanges joueur contre picks conclus avant la draft (~5 % des ~25 échanges de la journée, le reste = picks seuls)


def _draft_day_player_trades(save):
    """Quelques équipes IA vendent un joueur contre des picks le jour de la draft (les échanges de picks seuls restent la grande majorité)."""
    import numpy as np
    from Game import trade_api
    rng = np.random.default_rng()
    n = int(rng.integers(*DRAFT_PLAYER_TRADES))
    if n:
        trade_api.ai_trade_round(save, rng, attempts=150, max_trades=n, kinds=("pick_player",))


def _espn_scores():
    from Draft import espn
    prospects = pd.read_csv("Draft/all_prospects_ratings.csv")
    pot = pd.read_csv("Draft/all_prospects_potentials.csv") if os.path.exists("Draft/all_prospects_potentials.csv") else None
    return espn.espn_scores(prospects, pot), prospects


def _espn_mock():
    """Mock draft ESPN généré une fois, avant la première sélection (classement des médias + besoins des équipes)."""
    from Draft import espn
    scores, prospects = _espn_scores()
    order = pd.read_csv("Draft/draft_order.csv")
    needs_df = pd.read_csv("Teams/team_needs.csv", index_col=0)
    needs = {t: {p: needs_df.loc[t, p] for p in needs_df.columns if p not in ("Team",)} for t in needs_df.index}
    p = prospects.drop_duplicates("player_id").set_index("player_id")
    return espn.mock_draft(order, scores, p["position"].to_dict(), p["name"].to_dict(), needs)


def DraftSession(save):
    """Séance de draft du jeu : même logique que la simulation sans interface (Draft/session.py), sauvegarde en plus."""
    return _DraftSession(save, persist=write_save)


def _clock_info(ds):
    c = ds.draft.get("clock")
    if ds.finished or not c:
        return None
    limit = c["events"]["limit"]
    return {"elapsed": round(c["elapsed"], 3), "limit": limit, "remaining": round(max(0.0, limit - c["elapsed"]), 3),
            "speed": ds.draft.get("speed", 3.0)}


def _shop_view(save, ds):
    """Offres trouvées par « Shop this pick », tant qu'elles concernent le pick en cours."""
    shop = save["draft"].get("shop")
    if not shop or ds.finished or int(ds.order.iloc[ds.current]["Pick"]) != int(shop["selection"]):
        return None
    return {"selection": shop["selection"], "offers": [{k: o[k] for k in ("buyer", "received", "bundle_value", "pick_value")} for o in shop["offers"]]}


def draft_state(save, limit=600, tick_seconds=None):
    ds = DraftSession(save)
    if tick_seconds and not ds.finished and not save["draft"].get("finished"):
        dt_real = min(float(tick_seconds), 2.5)           # un navigateur en pause ne fait pas avancer le temps
        ds.tick(dt_real / float(save["draft"].get("speed", 3.0)))
    if not ds.finished:
        ds._ensure_clock()
    mine_next = [int(r.Pick) for r in ds.order.iloc[ds.current:].itertuples() if r.Teams == save["team"]]
    prop = save["draft"].get("proposal")
    out = {"finished": ds.finished, "current_pick": None, "my_next_picks": mine_next[:10],
           "recent": ds.picks[-12:][::-1], "my_picks": [p for p in ds.picks if p["team"] == save["team"]],
           "total_picks": len(ds.order), "made": ds.current, "offer": save["draft"].get("offer"),
           "proposal": prop, "shop": _shop_view(save, ds), "trades": save["draft"].get("trades", [])[::-1][:15], "clock": _clock_info(ds),
           "speed": save["draft"].get("speed", 3.0), "initial": bool(save["draft"].get("initial")), "no_trades": bool(save["draft"].get("no_trades"))}
    from Game import news
    out["commentary"] = news.draft_feed(save)                # commentaires en direct (rédigés en tâche de fond)
    done = {p["pick"]: p for p in ds.picks}
    out["mock"] = [{**m, "mine": m["team"] == save["team"], "actual": ({"name": done[m["pick"]]["name"], "player_id": done[m["pick"]]["player_id"],
                                                                         "team": done[m["pick"]]["team"], "hit": done[m["pick"]]["player_id"] == m["player_id"]}
                                                                        if m["pick"] in done else None)}
                   for m in save["draft"].get("mock", [])]
    from Draft import legends
    out["stories"] = legends.public_class(ds.prospects["player_id"])                       # personnages emblématiques de la classe
    if ds.finished:
        return out
    cur = ds.order.iloc[ds.current]
    out["current_pick"] = {"pick": int(cur["Pick"]), "round": int(cur["Round"]), "team": cur["Teams"],
                           "mine": cur["Teams"] == save["team"]}
    if True:                                        # votre tableau est consultable à tout moment ; on ne peut choisir que « on the clock »
        board = ds.team_board(save["team"]).head(limit)
        pr = ds.prospects.set_index("player_id")
        from Draft import espn
        espn_score = espn.espn_ranks(_espn_scores()[0])
        board = board.assign(
            age=board["player_id"].map(pr["age"]), college=board["player_id"].map(pr.get("college")),
            production=board["player_id"].map(pr.get("production")), espn_rank=board["player_id"].map(espn_score),
            type=board["player_id"].map(pr["type"]))
        board["rank"] = range(1, len(board) + 1)
        board = board.round({"Grade": 1, "Potential Grade": 1, "Final Grade": 1, "production": 0, "espn_rank": 0})
        if save["draft"].get("initial"):                    # draft initiale : tous les joueurs sont connus (notes visibles)
            board = board.assign(letter=None, pot_letter=None, tier=5, known=True)
        else:
            from Game import prospect_view                  # prospects jamais scoutés : lettre à la place des notes
            board = prospect_view.mask_board(save, board)
        board["rank"] = range(1, len(board) + 1)
        for col in ("tier", "pot_letter"):
            if col not in board.columns:
                board[col] = 5 if col == "tier" else None
        out["board"] = _fmt(board[["rank", "player_id", "Player", "Position", "age", "college", "production",
                                   "espn_rank", "Grade", "Potential Grade", "Final Grade", "type", "letter", "pot_letter", "tier", "known"]])
    return out


def _check_user_turn(ds, save):
    if ds.finished or ds.order.iloc[ds.current]["Teams"] != save["team"]:
        raise ValueError("It's not your turn to pick.")
    if save["draft"].get("offer"):
        raise ValueError("Respond to the pending trade offer first.")


def user_pick(save, player_id):
    ds = DraftSession(save)
    _check_user_turn(ds, save)
    if player_id not in set(ds.board["player_id"]):
        raise ValueError("This player is no longer available.")
    ds.make_pick(player_id)


def user_auto_pick(save):
    ds = DraftSession(save)
    _check_user_turn(ds, save)
    ds.make_pick(ds.staff_pick(save["team"]), auto=True)


def respond_trade_offer(save, accept):
    DraftSession(save).respond_to_offer(bool(accept))


def shop_pick(save):
    """Cherche des acheteurs pour votre pick en cours (offres d'équipes IA, à accepter ou ignorer)."""
    return {"offers": DraftSession(save).shop_pick()}


def accept_shop(save, index):
    DraftSession(save).accept_shop(index)


def respond_trade_proposal(save, accept):
    DraftSession(save).respond_to_proposal(bool(accept))


def skip_to_my_pick(save):
    DraftSession(save).skip_to_user()


def draft_sim(save, mode, pick=None):
    """
    Options de simulation de la draft :
      one        : avance d'un seul pick (si c'est votre tour, le staff choisit à votre place) ;
      to_pick    : va jusqu'au pick #`pick` (s'arrête avant votre propre pick) ;
      next_round : va jusqu'au début du tour suivant (s'arrête avant votre pick) ;
      mine       : va jusqu'à votre prochain pick.
    """
    ds = DraftSession(save)
    if ds.finished:
        raise ValueError("The draft is over.")
    order = ds.order
    if mode == "one":
        ds.sim_step()
        return {"simulated": 1, "stopped_at_mine": False}
    if mode == "to_pick":
        target = int(pick)
        if target <= int(order.iloc[ds.current]["Pick"]):
            raise ValueError(f"Pick #{target} has already passed or is in progress.")
        idx = order.index[order["Pick"] == target]
        if len(idx) == 0:
            raise ValueError(f"Pick #{target} does not exist.")
        n = ds.sim_until(lambda i: i >= int(idx[0]))
    elif mode == "next_round":
        rnd = int(order.iloc[ds.current]["Round"])
        n = ds.sim_until(lambda i: int(order.iloc[i]["Round"]) > rnd)
    elif mode == "mine":
        ds.sim_until(lambda i: False)
        n = None
    else:
        raise ValueError("Unknown simulation mode.")
    stopped = (not ds.finished) and order.iloc[ds.current]["Teams"] == save["team"]
    return {"simulated": n, "stopped_at_mine": bool(stopped)}


def set_draft_speed(save, seconds_per_minute):
    save["draft"]["speed"] = max(0.2, min(120.0, float(seconds_per_minute)))
    write_save(save)


def sim_draft_rest(save):
    """Laisse le staff choisir à votre place jusqu'à la fin (les offres d'échange sont refusées)."""
    ds = DraftSession(save)
    with ds.batch():
        while not ds.finished:
            ds.sim_step()


def finish_draft(save, progress):
    import Teams.team_needs_generate as team_needs_generate
    import Teams.team_players_eval as team_players_eval
    ds = DraftSession(save)
    if not ds.finished:
        raise ValueError("The draft is not finished.")
    if save["phase"] != "draft" or save["draft"].get("finished"):
        raise ValueError("The draft is already closed.")
    if save.get("team") and not save["draft"].get("initial"):             # bilan de la draft (Game/reviews.py) : figé ici, quelle que soit la façon dont la draft s'est terminée
        try:
            from Game import reviews
            snap = reviews.snapshot_from_session(save, ds)
            if snap:
                save["draft_review"] = snap
        except Exception:
            import traceback
            traceback.print_exc()
    year = save["year"]
    progress("Draft: updating picks and needs...")
    from Draft import trading
    trading.rollover_capital(ds.capital, year).to_csv("Rosters/draft_capital.csv", index=False)
    ds.recap().to_csv("Draft/draft_recap.csv", index=False)
    progress("Team evaluations (including rookies)...")
    team_players_eval.main()
    team_needs_generate.main()
    save.setdefault("first_round", {}).update({p["player_id"]: year for p in ds.picks if p["round"] == 1})
    save["draft"]["finished"] = True
    from Game import memories
    memories.safe(memories.on_draft, save)                  # la classe sera jugée avec le recul (steals, flops)
    from Game import stories
    memories.safe(stories.on_draft, save)                   # premier chapitre des personnages emblématiques
    if not save["draft"].get("initial"):
        from Game import rookie_reveal
        rookie_reveal.snapshot(save)                       # votre niveau de connaissance des rookies (draftés ou non) : il se précise semaine après semaine
    if save["draft"].get("initial"):
        from Game import initial_league
        initial_league.close(save)
    save["phase"] = "preseason"
    if not save["draft"].get("initial"):                   # non-draftés : vous signez par lots de 3 (Game/udfa.py) ; sans utilisateur, seules les équipes IA jouent
        from Game import udfa
        udfa.open_window(save)
        if not save.get("team"):
            progress("Undrafted free agents...")
            udfa.finish(save)
    from Game import trade_api, news
    trade_api.ai_trade_round(save, max_trades=3)           # échanges entre équipes IA après la draft
    if not save["draft"].get("initial"):
        from Game import memories, pressroom, rituals
        memories.safe(news.on_draft_finished, save, ds.picks)                       # actualités : bilan de la draft
        memories.safe(rituals.on_rookies, save, ds.picks)            # les anciens attendent les rookies à la porte
        memories.safe(pressroom.on_draft, save, ds.picks)            # la presse a une question sur votre premier choix
    write_save(save)
