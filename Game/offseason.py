"""
Re-signatures et free agency par enchères hebdomadaires.

Ce module fait partie de Game/engine.py (façade qui réexporte tout) : voir ce fichier pour la vue d'ensemble.
"""
import zlib
import numpy as np
import pandas as pd
from Players.add_fullbacks import roster_minimum as _roster_minimum      # ce fichier lu avec la ligne FB, même s'il date d'avant le poste
from Game import cap_plan, economy, team_mode
from Game import bidding_war as BW
from Game import signing as SG
from Game import free_agency as FA
from Game import chemistry, gm, gm_requests, guarantees, modes, resign_negotiation as RN
from Game import roster_flags
from Game.core import load_flags, load_status, DEAD_PREFIX, OFFSEASON_ROSTER_LIMIT, POSITIONS, ROSTER_LIMIT, _commit, _eval_for_team, _fmt, market, team_cap, team_caps, teams_info, write_save


def resign_asks(save, ratings, ids=None):
    """Prix de re-signature (par player_id) : le prix du marché x la loyauté du joueur envers son équipe (plus il est loyal, moins il demande). Retourne (marché, re-signature)."""
    from FootballEngine import knowledge
    raw = market(save, ratings)
    ids = list(raw.index) if ids is None else list(ids)
    factor = pd.Series(economy.loyalty_factor([knowledge.loyalty(str(p)) for p in ids]), index=ids)
    return raw, raw.reindex(ids) * factor


def resign_candidates(save):
    ti = save["team_index"]
    ratings = pd.read_csv("Players/all_players_ratings.csv")
    rt = pd.read_csv("Rosters/roster_table.csv")
    ct = pd.read_csv("Rosters/contracts.csv")
    mine = rt[(rt["team"] == ti) & (rt["contract"] <= 1)]
    raw, adjusted = resign_asks(save, ratings)
    ask = raw                                                     # franchise tag et option : sur le prix du marché, sans la remise de loyauté
    ev = _eval_for_team(save["team"])
    df = mine.merge(ratings[["player_id", "name", "position", "age", "exp"]], left_on="player", right_on="player_id")
    df = df.merge(ct[ct["Team"] == ti][["Player", "Offer"]], left_on="player", right_on="Player", how="left")
    df["market"] = df["player_id"].map(raw)
    df["ask"] = df["player_id"].map(adjusted)
    from FootballEngine import knowledge as KN
    df["loyalty"] = [KN.loyalty(str(p)) for p in df["player_id"]]
    df["loyalty_pct"] = ((df["ask"] / df["market"] - 1.0) * 100.0).round(1)
    df["grade"] = df["player_id"].map(ev["Grade"]).round(1)
    df["potential"] = df["player_id"].map(ev["Potential Grade"]).round(1)
    df["resigned"] = df["player_id"].isin(save.get("resigned", []))
    df = df.rename(columns={"Offer": "salary"})
    prices = _tag_prices(save, ratings, ask)
    df["tag_price"] = [economy.franchise_tag_price(prices.get(pos, []), a) for pos, a in zip(df["position"], df["market"])]
    from Game import contract_extras as CE
    first = save.get("first_round", {})
    df["option_price"] = [CE.option_price(a) if CE.option_available(first, p, save["year"], c) else None
                          for p, a, c in zip(df["player_id"], df["market"], df["contract"])]
    df["guarantee"] = df["player_id"].map(suggested_guarantees(save, ratings, list(df["player_id"]), raw))
    df["irritation"] = df["player_id"].map(lambda p: RN.view(save, p)["irritation"])
    df["mood"] = df["player_id"].map(lambda p: RN.view(save, p)["mood"])
    df["walked"] = df["player_id"].map(lambda p: RN.walked(save, p))
    out = _fmt(df[["player_id", "name", "position", "age", "exp", "grade", "potential", "salary", "ask", "market", "loyalty", "loyalty_pct", "resigned", "tag_price", "option_price", "guarantee", "irritation", "mood", "walked"]]
               .sort_values("ask", ascending=False))
    return {"players": out, "tag_used": bool(save.get("tag_used"))}


def _tag_prices(save, ratings, ask):
    """Salaires les plus élevés (prix de marché) par poste parmi les joueurs de référence : base du franchise tag."""
    ref = ratings[ratings["player_id"].isin(set(save.get("market_ref", [])))]
    return {pos: sorted(ask.reindex(g["player_id"]).dropna().tolist(), reverse=True)[:economy.TAG_TOP_N]
            for pos, g in ref.groupby("position")}


def tag_player(save, player_id):
    """Franchise tag : un joueur en fin de contrat est retenu un an à un salaire élevé ; un seul tag par intersaison."""
    if save.get("phase") != "resign":
        raise ValueError("The franchise tag is applied during re-signings.")
    if save.get("tag_used"):
        raise ValueError("You have already used your franchise tag this year.")
    ti = save["team_index"]
    ratings = pd.read_csv("Players/all_players_ratings.csv")
    rt = pd.read_csv("Rosters/roster_table.csv")
    ct = pd.read_csv("Rosters/contracts.csv")
    if rt[(rt["team"] == ti) & (rt["player"] == player_id) & (rt["contract"] <= 1)].empty:
        raise ValueError("This player is not on a contract expiring on your roster.")
    ask = market(save, ratings)
    position = ratings.set_index("player_id").loc[player_id, "position"]
    price = economy.franchise_tag_price(_tag_prices(save, ratings, ask).get(position, []), ask[player_id])
    expiring = rt[(rt["team"] == ti) & (rt["contract"] <= 1)]["player"]
    committed = ct[(ct["Team"] == ti) & ~ct["Player"].isin(expiring)]["Offer"].sum()
    if committed + price > team_cap(save, ti):
        return {"accepted": False, "price": price, "reason": "You do not have enough cap space for this tag."}
    _commit(ti, player_id, price, 2)                    # 1 an (décompté une fois au changement d'année)
    save.setdefault("resigned", []).append(player_id)
    save.setdefault("tagged", []).append(player_id)
    save["tag_used"] = True
    write_save(save)
    return {"accepted": True, "price": price}


def exercise_option(save, player_id):
    """Option de 5e année d'un rookie de 1er tour : un an de plus à 90 % de son prix (voir Game/contract_extras.py)."""
    from Game import contract_extras as CE
    if save.get("phase") != "resign":
        raise ValueError("The option is available during re-signings.")
    ti = save["team_index"]
    ratings = pd.read_csv("Players/all_players_ratings.csv")
    rt = pd.read_csv("Rosters/roster_table.csv")
    ct = pd.read_csv("Rosters/contracts.csv")
    row = rt[(rt["team"] == ti) & (rt["player"] == player_id)]
    if row.empty or not CE.option_available(save.get("first_round", {}), player_id, save["year"], int(row.iloc[0]["contract"])):
        raise ValueError("This player is not eligible for the fifth-year option.")
    price = CE.option_price(market(save, ratings)[player_id])
    expiring = rt[(rt["team"] == ti) & (rt["contract"] <= 1)]["player"]
    if ct[(ct["Team"] == ti) & ~ct["Player"].isin(expiring)]["Offer"].sum() + price > team_cap(save, ti):
        return {"accepted": False, "price": price, "reason": "Not enough room under the cap to raise the option."}
    _commit(ti, player_id, price, 2)
    save.setdefault("resigned", []).append(player_id)
    save["first_round"].pop(player_id, None)
    write_save(save)
    return {"accepted": True, "price": price}


def restructure_contract(save, player_id):
    """Étire le contrat d'un an à montant total égal : le salaire annuel (et votre masse salariale) baisse."""
    from Game import contract_extras as CE
    if save.get("phase") in (None, "setup", "season_done") or not save.get("team"):
        raise ValueError("Restructuring is not possible at this stage.")
    ti = save["team_index"]
    rt = pd.read_csv("Rosters/roster_table.csv")
    ct = pd.read_csv("Rosters/contracts.csv")
    row = rt[(rt["team"] == ti) & (rt["player"] == player_id)]
    if row.empty:
        raise ValueError("This player is not on your roster.")
    done = save.setdefault("restructured", {})
    if done.get(player_id) == save["year"]:
        raise ValueError("This contract has already been restructured this season.")
    salary = float(ct[ct["Player"] == player_id]["Offer"].sum())
    terms = CE.restructure_terms(salary, int(row.iloc[0]["contract"]))
    if terms is None:
        raise ValueError("Only contracts remaining for 2 to 4 years can be restructured.")
    new_salary, years = terms
    rt.loc[rt["player"] == player_id, "contract"] = years
    ct.loc[ct["Player"] == player_id, "Offer"] = new_salary
    rt.to_csv("Rosters/roster_table.csv", index=False)
    ct.to_csv("Rosters/contracts.csv", index=False)
    done[player_id] = save["year"]
    write_save(save)
    return {"ok": True, "salary": new_salary, "years": years, "saved": int(salary - new_salary)}


def offer_resign(save, player_id, salary, years, guarantee=None):
    ti = save["team_index"]
    ratings = pd.read_csv("Players/all_players_ratings.csv")
    rt = pd.read_csv("Rosters/roster_table.csv")
    ct = pd.read_csv("Rosters/contracts.csv")
    row = rt[(rt["team"] == ti) & (rt["player"] == player_id) & (rt["contract"] <= 1)]
    if row.empty:
        raise ValueError("This player is not on a contract expiring on your roster.")
    ask = float(resign_asks(save, ratings, [player_id])[1][player_id])          # prix du marché x loyauté
    salary, years = int(salary), int(years)
    if not 1 <= years <= 5:
        raise ValueError("Duration between 1 and 5 years.")
    expiring_ids = rt[(rt["team"] == ti) & (rt["contract"] <= 1)]["player"]
    committed = ct[(ct["Team"] == ti) & ~ct["Player"].isin(expiring_ids)]["Offer"].sum()
    if committed + salary > team_cap(save, ti):
        return {"accepted": False, "reason": "You don't have enough room under the cap.", "ask": ask}
    if RN.walked(save, player_id):
        return {"accepted": False, "walked": True, "ask": ask, **RN.view(save, player_id),
                "reason": "He has had enough of the negotiation: he will test free agency (only the franchise tag can keep him)."}
    g, credit = _offer_guarantee(save, ratings, player_id, guarantee, years)
    needed = ask * 0.97 * gm.user_negotiation_factor(save, player_id)                 # un bon négociateur obtient son joueur pour moins cher ; garantie et durée comptent pour lui
    if salary * credit < needed:
        from FootballEngine import knowledge
        irritation, gained, quit_ = RN.refuse(save, player_id, 1.0 - salary * credit / needed, knowledge.loyalty(str(player_id)))
        write_save(save)
        reason = f"Offer insufficient: player demands approx {ask / credit:,.0f} $ with this guarantee and length. ".replace(",", " ")
        reason += "That was too much: he walks away from the table, he will test free agency." if quit_ else f"His patience drops (+{gained:.0f}): {RN.mood(irritation).lower()}."
        return {"accepted": False, "reason": reason, "ask": ask, "credit": credit, "walked": quit_, "gain": gained, **RN.view(save, player_id)}
    _commit(ti, player_id, salary, years + 1, g)
    save.setdefault("resigned", []).append(player_id)
    write_save(save)
    return {"accepted": True, "ask": ask}


def rookie_reserve(save):
    """{équipe: salaires de rookies à prévoir} d'après les picks que chaque équipe détient dans la draft de l'année (barème de rookies)."""
    import os
    if not os.path.exists("Rosters/draft_capital.csv"):
        return {}
    dc = pd.read_csv("Rosters/draft_capital.csv")
    dc = dc[(dc["Year"] == int(save["year"])) & (dc["Pick"] < 1000)]
    return {team: float(sum(economy.rookie_salary(int(p), int(save["year"])) for p in g["Pick"])) for team, g in dc.groupby("Owner")}


def finish_resign(save):
    """Les équipes IA re-signent leurs joueurs, puis les contrats avancent d'un an et les non-signés partent."""
    import Rosters.rosters_functions as rf
    from FootballEngine import knowledge
    ratings = pd.read_csv("Players/all_players_ratings.csv")
    rt = pd.read_csv("Rosters/roster_table.csv")
    ct = pd.read_csv("Rosters/contracts.csv")
    ev = pd.read_csv("Teams/team_players_evaluation.csv")
    teams = teams_info()
    cap_plan.ensure(save)                              # qui économise cette année, qui dépense son report
    caps = cap_plan.limits(save, team_caps(save))
    neg_factors = gm.negotiation_factors()
    rookies = rookie_reserve(save)                     # les rookies de la draft arrivent sans condition : on leur garde de la place
    ask = market(save, ratings)
    risks = _injury_risks(ratings)
    tag_prices = _tag_prices(save, ratings, ask)
    minimum = _roster_minimum().set_index("position")
    pos = ratings.set_index("player_id")["position"]
    rng = np.random.default_rng()
    new_rows, new_ct, kept_expiring, new_guar = [], [], set(), {}
    gms, min_sal, age_of = gm.by_team(), economy.min_salary(save["year"]), ratings.drop_duplicates("player_id").set_index("player_id")["age"]
    status_now = load_status()
    production = status_now.drop_duplicates("player_id").set_index("player_id")["production"] if len(status_now) else pd.Series(dtype=float)
    salary_now = ct.drop_duplicates("Player").set_index("Player")["Offer"]
    morale = status_now.drop_duplicates("player_id").set_index("player_id")["morale"] if len(status_now) and "morale" in status_now.columns and chemistry.on() else pd.Series(dtype=float)

    ai_for_user = not modes.handles(save, "contracts")             # mode Coach : un GM IA re-signe vos joueurs
    from Game import conduct
    char = conduct.CharacterView(save["year"], list(teams["Team"]))      # malus de caractère selon la philosophie du GM
    for ti, team in enumerate(teams["Team"]):
        if ti == save["team_index"] and not ai_for_user:
            continue
        cap = caps[team] - rookies.get(team, 0.0)
        ev_t = ev[ev["Team"] == team].drop_duplicates("player_id").set_index("player_id") if "player_id" in ev.columns else None
        team_rt = rt[rt["team"] == ti]
        under_contract = team_rt[team_rt["contract"] > 1]
        committed = ct[(ct["Team"] == ti) & ct["Player"].isin(under_contract["player"])]["Offer"].sum()
        expiring = team_rt[team_rt["contract"] <= 1]
        scored = []
        wanted = gm_requests.requests_of(save) if (ai_for_user and ti == save["team_index"]) else {"keep": [], "let_go": [], "draft_positions": []}
        for pid in expiring["player"]:
            if pid in wanted["let_go"]:
                continue                                         # vous avez demandé à votre GM de le laisser partir
            pen = char.penalty(team, pid)
            if pen >= conduct.RESIGN_REFUSAL and pid not in wanted["keep"]:
                continue                                         # joueur à problèmes connu : l'équipe ne le re-signe pas
            if pid not in wanted["keep"] and rng.random() < SG.resign_leave_probability(knowledge.loyalty(str(pid)), float(ask.get(pid, 0)), float(salary_now.get(pid, 0)),
                                                                                       production.get(pid), morale.get(pid)):
                continue                                         # le joueur préfère tester le marché (peu loyal, sous-payé, en forme) : il ne re-signe pas
            quote = float(ask.get(pid, 0)) * float(economy.loyalty_factor(knowledge.loyalty(str(pid))))
            adjust = SG.resign_adjustment(float(risks.get(pid, 0.0)), float(ask.get(pid, 0)), quote)       # risque de blessure et rapport qualité / prix de son prix de re-signature
            scored.append(((float(ev_t["Final Grade"].get(pid, 0)) if ev_t is not None else 0.0) - pen + adjust + SG.resign_performance_points(production.get(pid)), pid))
        if len(expiring) and rng.random() < 0.4:                     # franchise tag sur le joueur le plus cher à garder
            star = max(expiring["player"], key=lambda p: float(ask.get(p, 0)))
            price = economy.franchise_tag_price(tag_prices.get(pos.get(star), []), ask[star])
            if committed + price <= cap:
                committed += price
                new_rows.append([ti, star, 2])
                new_ct.append([ti, star, price])
                kept_expiring.add(star)
                scored = [x for x in scored if x[1] != star]
        for grade_val, pid in sorted(scored, reverse=True):
            position = pos.get(pid)
            if position is None:
                continue
            same_pos = [g for g, p2 in scored if pos.get(p2) == position]
            depth_ok = sum(1 for g in same_pos if g > grade_val) < int(minimum.loc[position, "for_ratings"]) + 1 or pid in wanted["keep"]
            price = float(ask[pid]) * float(economy.loyalty_factor(knowledge.loyalty(str(pid)))) * rng.uniform(0.95, 1.05) * neg_factors.get(team, 1.0)         # le GM négocie le contrat ; un joueur loyal coûte moins
            if depth_ok and int(minimum.loc[position, "for_ratings"]) == 1 and pid not in wanted["keep"]:         # poste à un seul titulaire : le remplaçant ne coûte pas le prix d'un titulaire
                better = [float(ask.get(p2, 0)) for g, p2 in scored if pos.get(p2) == position and g > grade_val]
                if better and price > FA.BACKUP_RATIO * max(better):
                    depth_ok = False
            age_p, mk_p, risk_p, gm_t = int(age_of.get(pid, 27)), float(ask.get(pid, 0)), float(risks.get(pid, 0.0)), gms.get(team)
            years_p = guarantees.offer_years(int(rng.integers(2, 6)), age_p, mk_p, min_sal, gm_t, risk_p)              # durée et garantie selon le GM et le risque de blessure
            guar_p = guarantees.offer_pct(age_p, mk_p, min_sal, risk_p, gm_t)
            price = max(min_sal, price / guarantees.credit(guar_p, years_p, age_p, risk_p))                              # plus de garantie et de durée : salaire annuel plus bas (comme en free agency)
            if depth_ok and committed + price <= cap:
                committed += price
                new_guar[pid] = guar_p
                new_rows.append([ti, pid, years_p + 1])
                new_ct.append([ti, pid, int(price)])
                kept_expiring.add(pid)

    if kept_expiring:
        guarantees.drop_many(kept_expiring)                        # franchise tag et contrats sans taux : par défaut
        guarantees.set_many(new_guar)
        rt = rt[~rt["player"].isin(kept_expiring)]
        ct = ct[~ct["Player"].isin(kept_expiring)]
        rt = pd.concat([rt, pd.DataFrame(new_rows, columns=rt.columns)], ignore_index=True)
        ct = pd.concat([ct, pd.DataFrame(new_ct, columns=ct.columns)], ignore_index=True)
        rt.to_csv("Rosters/roster_table.csv", index=False)
        ct.to_csv("Rosters/contracts.csv", index=False)

    rf.update_contracts()          # -1 an pour tous, les contrats arrivés à 0 partent sur le marché
    ct = pd.read_csv("Rosters/contracts.csv")                    # la masse salariale morte de la saison est soldée
    ct[~ct["Player"].astype(str).str.startswith(DEAD_PREFIX)].to_csv("Rosters/contracts.csv", index=False)
    save["tagged"], save["tag_used"] = [], False
    save["phase"] = "free_agency"
    _fa_init(save)
    write_save(save)
    from Game import news
    news.on_free_agency_start(save)                              # actualités : preview de la free agency


def _fa_init(save):
    """Ouvre la free agency : les meilleurs agents libres arrivent avec leur prix minimum (au-dessus de leur valeur)."""
    FA.MIN_SALARY = economy.min_salary(save["year"])
    ratings = pd.read_csv("Players/all_players_ratings.csv")
    rt = pd.read_csv("Rosters/roster_table.csv")
    market_values_ = market(save, ratings)
    pool = ratings[~ratings["player_id"].isin(rt["player"])].copy()
    pool["market"] = pool["player_id"].map(market_values_)
    pool = pool.sort_values("market", ascending=False)
    rng = np.random.default_rng(zlib.crc32(f"fa-{save['year']}".encode()))
    asking = {}
    n = len(pool)
    for rank, (pid, m) in enumerate(zip(pool["player_id"], pool["market"])):
        if rank < FA.POOL_SIZE:
            asking[pid] = FA.initial_asking(float(m), rank / FA.POOL_SIZE, rng)
        else:
            asking[pid] = float(max(FA.MIN_SALARY, round(m * 0.9, -3)))      # hors enchères : prix fixe
    save["fa"] = {"week": 1, "weeks": FA.FA_WEEKS, "asking": asking, "initial": dict(asking), "auction": list(pool["player_id"][:FA.POOL_SIZE]),
                  "bids": {}, "last": None, "over": False}


def _fa_over(save, fa):
    """La période d'enchères est terminée (ou on est déjà après : « roster fill » de l'avant-saison)."""
    return bool(fa["over"]) or save["phase"] != "free_agency"


def _fa(save):
    if not save.get("fa"):
        _fa_init(save)
    return save["fa"]


def free_agents(save, position=None, search=None, limit=300):
    fa = _fa(save)
    ratings = pd.read_csv("Players/all_players_ratings.csv")
    rt = pd.read_csv("Rosters/roster_table.csv")
    pool = ratings[~ratings["player_id"].isin(rt["player"])].copy()
    mk = market(save, ratings)
    pool["market"] = pool["player_id"].map(mk)
    pool["asking"] = pool["player_id"].map(fa["asking"]).fillna(pool["market"] * 0.9)
    pool["initial"] = pool["player_id"].map(fa["initial"]).fillna(pool["asking"])
    pool["auction"] = pool["player_id"].isin(set(fa["auction"]))
    ev = _eval_for_team(save["team"])
    pool["my_grade"] = pool["player_id"].map(ev["Grade"]).round(1)
    pool["my_potential"] = pool["player_id"].map(ev["Potential Grade"]).round(1)
    bids = fa["bids"]
    pool["bid"] = pool["player_id"].map(lambda p: bids[p]["max"] if p in bids else None)
    pool["bid_years"] = pool["player_id"].map(lambda p: bids[p]["years"] if p in bids else None)
    if position:
        pool = pool[pool["position"] == position]
    if search:
        pool = pool[pool["name"].str.contains(search, case=False, na=False)]
    pool = pool.sort_values("market", ascending=False).head(limit)
    sug = suggested_guarantees(save, ratings, list(pool["player_id"]), mk)
    pool["bid_guarantee"] = pool["player_id"].map(lambda p: bids[p].get("guarantee") if p in bids else sug.get(p))
    cols = ["player_id", "name", "position", "age", "exp", "my_grade", "my_potential", "market", "asking", "initial", "auction", "bid", "bid_years", "bid_guarantee"]
    return {"week": fa["week"], "weeks": fa["weeks"], "over": _fa_over(save, fa), "last": fa["last"],
            "reserved": float(sum(b["max"] for b in bids.values())), "pending": len(bids), "calls": None if _fa_over(save, fa) else fa_calls_view(save, fa, ratings, ev),
            "players": __import__("Game.rookie_reveal", fromlist=["x"]).mask_rows(save, _fmt(pool[cols]), ("my_grade", "my_potential"))}


def place_fa_bid(save, player_id, max_salary, years, guarantee=None):
    """Offre maximale (enchère à procuration) : vous payez le prix minimum du joueur ou la 2e meilleure offre + 2 %."""
    fa = _fa(save)
    if _fa_over(save, fa):
        raise ValueError("The bidding period is over: sign the player directly at their price.")
    _no_war(save, fa)
    rt = pd.read_csv("Rosters/roster_table.csv")
    if (rt["player"] == player_id).any():
        raise ValueError("This player is already under contract.")
    max_salary, years = int(max_salary), int(years)
    if not 1 <= years <= 5:
        raise ValueError("Duration between 1 and 5 years.")
    asking = _asking_for(save, fa, player_id)
    ratings = pd.read_csv("Players/all_players_ratings.csv")
    g, credit = _offer_guarantee(save, ratings, player_id, guarantee, years)
    low = max_salary * credit < asking
    if low and (not BW.enabled(save) or max_salary * credit < BW.LOWBALL * asking):
        tail = f"His agent listens from {BW.LOWBALL * asking / credit:,.0f} $." if BW.enabled(save) else "He will lower his asking price if he remains without an offer."
        return {"accepted": False, "reason": f"Below his minimum price ({asking / credit:,.0f} $ with this guarantee and length): he would refuse. {tail}".replace(",", " ")}
    reason = _offer_blocked(save, fa, rt, player_id, max_salary)
    if reason:
        return {"accepted": False, "reason": reason}
    fa["bids"][player_id] = {"max": max_salary, "years": years, "guarantee": g}
    write_save(save)
    return {"accepted": True, "asking": asking, "low": low}


def _offer_blocked(save, fa, rt, player_id, max_salary):
    """Raison pour laquelle cette offre ne tient pas (plafond, taille d'effectif), avec les autres offres encore en jeu ; None si elle tient."""
    cases = (_war(fa) or {}).get("cases", {})
    others = {p: b for p, b in fa["bids"].items() if p != player_id and cases.get(p, {}).get("status") != "lost"}
    ti = save["team_index"]
    ct = pd.read_csv("Rosters/contracts.csv")
    payroll = float(ct[ct["Team"] == ti]["Offer"].sum())
    if payroll + sum(b["max"] for b in others.values()) + max_salary > team_cap(save, ti):
        return "Your pending offers (maximum reserved amounts) would exceed the salary cap."
    if int((rt["team"] == ti).sum()) + len(others) + 1 > OFFSEASON_ROSTER_LIMIT:
        return "Too many offers for the size of your roster."
    return None


# --- surenchères : les agents rappellent avant la fin de la semaine (Game/bidding_war.py)
def _war(fa):
    war = fa.get("war")
    return war if war and war.get("week") == fa["week"] else None


def _no_war(save, fa):
    if _war(fa):
        raise ValueError("The agents are on the phone: answer them, then finish the week.")


def _fa_credit(save, p, bid):
    """Crédit de votre offre aux yeux du joueur : garantie, durée et ce que vous lui avez promis (même calcul que free_agency.resolve_week)."""
    from Game import special_skills
    return guarantees.credit(float(bid["guarantee"]), int(bid["years"]), p["age"], p["inj_risk"]) * float(special_skills.bid_credit(save, p["player_id"]))


def _open_war(save, fa, players, states):
    """Ouvre les appels pour vos offres de la semaine, du joueur le plus cher au moins cher ; une rivale en tête quelque part a déjà engagé cet argent."""
    week, cases, signed = fa["week"], {}, {}
    from Game import skill_tree
    raises = BW.RAISES + int(skill_tree.owns(save, "one_more_call"))
    for p in sorted((p for p in players if p["player_id"] in fa["bids"]), key=lambda x: -x["market"]):
        pid, bid = p["player_id"], fa["bids"][p["player_id"]]
        rng = BW.rng_for(save, week, pid)
        case = BW.open_case(p, bid, _fa_credit(save, p, bid), FA.team_offers(p, states, week, rng, save["team"], signed), week, rng, raises)
        case["terms"] = BW.credit_terms(p["age"], p["inj_risk"], _fa_credit(save, p, bid) / guarantees.credit(float(bid["guarantee"]), int(bid["years"]), p["age"], p["inj_risk"]))
        case["age"], case["inj_risk"], case["bids"] = p["age"], p["inj_risk"], len(case["rivals"]) + 1
        if case["standing"]:
            top = next(o for o in case["rivals"] if o["team"] == case["standing"]["team"])
            st = states[top["team"]]
            st["cap_room"] -= top["real"]
            st["size"] += 1
            signed[top["team"]] = signed.get(top["team"], 0) + 1
        cases[pid] = case
    fa["war"] = {"week": week, "cases": cases}


def answer_fa_call(save, player_id, action, salary=None, years=None, guarantee=None):
    """Votre réponse à l'agent d'un joueur : « raise » (surenchère ou contre-proposition acceptée) ou « walk » (vous laissez filer)."""
    fa = _fa(save)
    case = (_war(fa) or {}).get("cases", {}).get(player_id)
    if not case or case["status"] != "open":
        raise ValueError("His agent is not waiting for an answer.")
    if action == "walk":
        BW.walk_away(case)
        fa["bids"].pop(player_id, None)
        write_save(save)
        return {"accepted": True, "status": case["status"]}
    if action != "raise":
        raise ValueError("Unknown answer.")
    salary, years = int(salary), int(years)
    if not 1 <= years <= 5:
        raise ValueError("Duration between 1 and 5 years.")
    if guarantee is None:
        guarantee = fa["bids"][player_id]["guarantee"]
    bid = {"max": salary, "years": years, "guarantee": float(np.clip(float(guarantee), 0.0, guarantees.MAX_PCT)), "firm": True}
    credit = _fa_credit(save, {"player_id": player_id, "age": case["age"], "inj_risk": case["inj_risk"]}, bid)
    if salary * credit < BW.needed(case) - 1000:                      # au millier près : l'interface arrondit
        return {"accepted": False, "reason": f"Not enough: his agent wants at least {BW.needed(case) / credit:,.0f} $ with this guarantee and length.".replace(",", " ")}
    reason = _offer_blocked(save, fa, pd.read_csv("Rosters/roster_table.csv"), player_id, salary)
    if reason:
        return {"accepted": False, "reason": reason}
    BW.raise_offer(case, salary * credit, BW.rng_for(save, fa["week"], player_id, f"raise{case['left']}"))
    fa["bids"][player_id] = bid
    write_save(save)
    return {"accepted": True, "status": case["status"], "text": case["log"][-1]}


def fa_calls_view(save, fa, ratings, ev):
    """Les appels en cours pour l'interface ; les limites des rivales n'en sortent jamais."""
    war = _war(fa)
    if not war:
        return None
    by = ratings.drop_duplicates("player_id").set_index("player_id")
    from Game import skill_tree
    rows, spy = [], skill_tree.owns(save, "inside_man")
    for pid, c in war["cases"].items():
        bid, st = fa["bids"].get(pid), c["standing"]
        row = {"player_id": pid, "name": by.loc[pid, "name"], "position": by.loc[pid, "position"], "age": c["age"], "my_grade": round(float(ev["Grade"].get(pid, 0) or 0), 1),
               "status": c["status"], "kind": c["kind"], "left": c["left"], "asking": c["asking"], "firm": c["firm"], "log": c["log"], "terms": c["terms"],
               "bid": bid and {"salary": bid["max"], "years": bid["years"], "guarantee": bid["guarantee"]}, "rival": None, "needed": None, "read": c["read"], "others": 0,
               "stop": BW.inside(c, BW.rng_for(save, fa["week"], pid, "inside")) if spy and c["status"] == "open" else None}
        if st:
            top = next(o for o in c["rivals"] if o["team"] == st["team"])
            row["rival"] = {"team": st["team"], "salary": round(st["value"] / top["credit"], -3), "years": top["years"], "guarantee": round(top["guarantee"], 2)}
            row["others"] = sum(1 for o in c["rivals"] if o["team"] != st["team"] and o["max"] > c["value"])
        if c["status"] == "open":
            row["needed"] = BW.needed(c)
        rows.append(row)
    return {"open": len(BW.pending(war)), "raises": BW.RAISES, "cases": __import__("Game.rookie_reveal", fromlist=["x"]).mask_rows(save, rows, ("my_grade",))}


def _asking_for(save, fa, player_id):
    """Prix minimum d'un agent libre (hors enchères : 90 % de sa valeur de marché)."""
    if player_id in fa["asking"]:
        return float(fa["asking"][player_id])
    ratings = pd.read_csv("Players/all_players_ratings.csv")
    return float(market(save, ratings)[player_id] * 0.9)


def cancel_fa_bid(save, player_id):
    fa = _fa(save)
    _no_war(save, fa)
    fa["bids"].pop(player_id, None)
    write_save(save)
    return {"ok": True}


def sign_free_agent(save, player_id, salary, years, guarantee=None):
    """
    Signature directe au prix minimum : seulement une fois la période d'enchères terminée (restes du marché). Pendant la
    free agency, toute signature passe par une offre résolue en fin de semaine, en concurrence avec les équipes IA.
    """
    fa = _fa(save)
    if not _fa_over(save, fa):
        raise ValueError("During free agency, place an offer: the player signs (or not) at the end of the week.")
    ti = save["team_index"]
    ratings = pd.read_csv("Players/all_players_ratings.csv")
    rt = pd.read_csv("Rosters/roster_table.csv")
    ct = pd.read_csv("Rosters/contracts.csv")
    if (rt["player"] == player_id).any():
        raise ValueError("This player is already under contract.")
    salary, years = int(salary), int(years)
    if not 1 <= years <= 5:
        raise ValueError("Duration between 1 and 5 years.")
    asking = float(fa["asking"].get(player_id, market(save, ratings)[player_id] * 0.9)) * gm.user_negotiation_factor(save, player_id)
    reserved = sum(b["max"] for pid, b in fa["bids"].items() if pid != player_id)
    payroll = ct[ct["Team"] == ti]["Offer"].sum()
    if payroll + reserved + salary > team_cap(save, ti):
        return {"accepted": False, "reason": "Not enough room under the salary cap (including pending offers).", "ask": asking}
    limit = ROSTER_LIMIT if save["phase"] == "season" else OFFSEASON_ROSTER_LIMIT
    size = int((rt["team"] == ti).sum())
    if limit == ROSTER_LIMIT:                                   # en saison, l'IR et l'équipe d'entraînement ne comptent pas dans les 53
        size = roster_flags.active_count(rt[rt["team"] == ti]["player"], load_flags())
    if size >= limit:
        return {"accepted": False, "reason": f"Full Roster ({limit} max players" + ("" if limit == ROSTER_LIMIT else " during the offseason") + ")( : drop a player first.", "ask": asking}
    g, credit = _offer_guarantee(save, ratings, player_id, guarantee, years)
    if salary * credit < asking:
        return {"accepted": False, "reason": f"Player demands {asking / credit:,.0f} $ minimum with this guarantee and length.".replace(",", " "), "ask": asking, "credit": credit}
    _commit(ti, player_id, salary, years, g)
    fa["bids"].pop(player_id, None)
    fa["asking"].pop(player_id, None)
    write_save(save)
    filled = len(roster_fill_round(save)) if save["phase"] == "preseason" else 0        # roster fill : chaque équipe peut signer 1 joueur
    return {"accepted": True, "ask": asking, "ai_signed": filled}


def roster_fill_round(save):
    """
    Roster fill : chaque équipe IA signe au plus un agent libre (postes sous le minimum d'abord, puis la meilleure
    amélioration d'un titulaire) au prix demandé. Appelé après chacune de vos signatures de l'avant-saison.
    """
    FA.MIN_SALARY = economy.min_salary(save["year"])
    fa = _fa(save)
    ratings = pd.read_csv("Players/all_players_ratings.csv")
    rt = pd.read_csv("Rosters/roster_table.csv")
    ct = pd.read_csv("Rosters/contracts.csv")
    ev = pd.read_csv("Teams/team_players_evaluation.csv")
    mk = market(save, ratings)
    taken = set(rt["player"])
    pool = ratings[~ratings["player_id"].isin(taken)].copy()
    pool["market"] = pool["player_id"].map(mk)
    pool = pool.sort_values("market", ascending=False).head(250)
    cands = [{"pid": r.player_id, "pos": r.position, "age": int(r.age), "market": float(r.market), "true": float(r.grade),
              "ask": _asking_for(save, fa, r.player_id)} for r in pool.itertuples()]
    states = _fa_team_states(save, ratings, rt, ct, ev, [c["pid"] for c in cands])
    rng = np.random.default_rng(zlib.crc32(f"fill-{save['year']}-{len(rt)}".encode()))
    teams = teams_info()["Team"].tolist()
    names = list(states)
    rng.shuffle(names)
    new_rt, new_ct, log, gone = [], [], [], set()
    for team in names:
        st = states[team]
        if st["size"] >= ROSTER_LIMIT + 5:
            continue
        best = None
        for c in cands:
            if c["pid"] in gone or c["pid"] not in st["grades"]:
                continue
            g, pos = st["grades"][c["pid"]], c["pos"]
            if c["ask"] > st["cap_room"] - st.get("reserve", 0) or pos in st.get("skip", ()):
                continue
            bid = FA.team_valuation(c["market"], g, c["true"], st["thresholds"].get(pos, -1e9), st["counts"].get(pos, 0),
                                    st["minimum"].get(pos, 0), st["starters"].get(pos, 1), rng)
            if bid is None or bid < c["ask"]:
                continue
            need = st["counts"].get(pos, 0) < st["minimum"].get(pos, 0)
            score = (1000 if need else 0) + g - st["thresholds"].get(pos, 0)
            if best is None or score > best[0]:
                best = (score, c)
        if best is None:
            continue
        c = best[1]
        gone.add(c["pid"])
        years = int(FA.contract_years(c["age"], rng))
        price = float(max(FA.MIN_SALARY, round(c["ask"], -3)))
        ti = teams.index(team)
        new_rt.append([ti, c["pid"], years])
        new_ct.append([ti, c["pid"], int(price)])
        st["cap_room"] -= price
        st["size"] += 1
        st["counts"][c["pos"]] = st["counts"].get(c["pos"], 0) + 1
        fa["asking"].pop(c["pid"], None)
        log.append({"team": team, "player_id": c["pid"], "position": c["pos"], "salary": int(price)})
    guarantees.drop_many([c["player_id"] for c in log])                      # remplaçants au minimum : taux par défaut
    if new_rt:
        pd.concat([rt, pd.DataFrame(new_rt, columns=rt.columns)], ignore_index=True).to_csv("Rosters/roster_table.csv", index=False)
        pd.concat([ct, pd.DataFrame(new_ct, columns=ct.columns)], ignore_index=True).to_csv("Rosters/contracts.csv", index=False)
    fa["fill_log"] = log
    write_save(save)
    return log


def _player_terms(ratings, player_id, guarantee, years):
    """(âge, risque de blessure, taux de garantie, crédit du joueur) d'une offre de l'utilisateur ; sans taux, celui d'une équipe neutre."""
    r = ratings[ratings["player_id"] == player_id].iloc[0]
    age = int(r["age"])
    return age, float(SG.injury_risk(float(r.get("durability", 70) or 70), age))


def _offer_guarantee(save, ratings, player_id, guarantee, years):
    age, risk = _player_terms(ratings, player_id, guarantee, years)
    mk = float(market(save, ratings)[player_id])
    g = guarantees.offer_pct(age, mk, economy.min_salary(save["year"]), risk) if guarantee is None else float(np.clip(float(guarantee), 0.0, guarantees.MAX_PCT))
    return g, guarantees.credit(g, years, age, risk)


def suggested_guarantees(save, ratings, ids, mk):
    """{player_id: taux de garantie que proposerait une équipe neutre} : valeur par défaut des champs de votre interface."""
    by = ratings.drop_duplicates("player_id").set_index("player_id")
    ms = economy.min_salary(save["year"])
    out = {}
    for pid in ids:
        if pid not in by.index or pid not in mk.index:
            continue
        r = by.loc[pid]
        age = int(r["age"])
        dur = float(r["durability"]) if "durability" in by.columns and not pd.isna(r["durability"]) else 70.0
        out[pid] = round(guarantees.offer_pct(age, float(mk[pid]), ms, float(SG.injury_risk(dur, age))), 2)
    return out


def _injury_risks(ratings):
    """Risque de blessure (0 à 1) de chaque joueur : séquelles par zone, durabilité, blessure en cours, historique, usure, âge (Game/signing.py)."""
    from FootballEngine import knowledge
    from Game.core import load_status
    return SG.injury_risks(ratings, load_status(), knowledge.load_body())


def _pick_wealth():
    """{équipe: capital de picks détenu / part moyenne} (1 = la moyenne de la ligue)."""
    import os
    if not os.path.exists("Rosters/draft_capital.csv"):
        return {}
    dc = pd.read_csv("Rosters/draft_capital.csv")
    values = dc.groupby("Owner")["Value"].sum()
    mean = float(values.sum()) / max(1, len(values))
    return (values / mean).to_dict() if mean > 0 else {}


def _fa_team_states(save, ratings, rt, ct, ev, fa_ids):
    """État de chaque équipe IA pour les enchères : marge salariale, effectif, effectif par poste, seuils de titulaire, notes."""
    teams = teams_info()["Team"].tolist()
    minimum = _roster_minimum().set_index("position")
    pos = ratings.set_index("player_id")["position"]
    payroll = ct.groupby("Team")["Offer"].sum().to_dict()
    rt_pos = rt.assign(position=rt["player"].map(pos))
    ai_for_user = not modes.handles(save, "free_agency")
    if not ai_for_user:
        ev = ev[ev["Team"] != save["team"]]
    ev_idx = {t: g.drop_duplicates("player_id").set_index("player_id")["Final Grade"] for t, g in ev.groupby("Team")} \
        if "player_id" in ev.columns else {}
    states = {}
    from Game import conduct
    char = conduct.CharacterView(save["year"], teams)           # un agent libre à problèmes connu est moins demandé, selon le GM de chaque équipe
    caps = cap_plan.limits(save, team_caps(save))               # une équipe qui économise s'arrête avant son plafond
    neg_factors = gm.negotiation_factors()
    gms = gm.by_team()
    rookies = rookie_reserve(save)
    wealth = _pick_wealth()
    least = {p: int(minimum.loc[p, "minimum"]) for p in POSITIONS}
    rated = {p: int(minimum.loc[p, "for_ratings"]) for p in POSITIONS}
    signed, sizes = {}, rt_pos["team"].value_counts().to_dict()                  # {équipe: {poste: joueurs}}
    for t, p, pid in zip(rt_pos["team"], rt_pos["position"], rt_pos["player"]):
        signed.setdefault(t, {}).setdefault(p, []).append(pid)
    for ti, team in enumerate(teams):
        if (team == save["team"] and not ai_for_user) or team not in ev_idx:
            continue
        grades = ev_idx[team]
        known = grades.to_dict()
        penalty = {pid: char.penalty(team, pid) for pid in fa_ids if pid in known}
        mine = signed.get(ti, {})
        size = sizes.get(ti, 0)
        counts, thresholds = {}, {}
        for p in POSITIONS:
            ids = mine.get(p, ())
            counts[p] = len(ids)
            g = sorted((v for v in map(known.get, ids) if v is not None and v == v), reverse=True)
            k = rated[p]
            thresholds[p] = g[k - 1] if len(g) >= k else -1e9
        from Game import fullback
        fb_min, fb_max, fb_start = fullback.limits(team)                       # le fullback dépend de la philosophie offensive de l'équipe
        states[team] = {"cap_room": caps[team] - float(payroll.get(ti, 0.0)), "size": size, "counts": counts,
                        "thresholds": thresholds, "minimum": {**least, "FB": fb_min},
                        "starters": {**rated, "FB": fb_start}, "skip": {"FB"} if counts.get("FB", 0) >= fb_max else set(),
                        "reserve": max(0, ROSTER_LIMIT - size) * FA.MIN_SALARY + rookies.get(team, 0.0), "neg_factor": neg_factors.get(team, 1.0), "gm": gms.get(team),
                        "spend": 0.0 if (cap_plan.of(save, team) or {}).get("phase") == "saving" else
                        max(cap_plan.push(save, team), team_mode.spend_pressure(wealth.get(team, 1.0), (caps[team] - float(payroll.get(ti, 0.0))) / max(1.0, caps[team]))),
                        "grades": {pid: float(known[pid]) - bad for pid, bad in penalty.items()},
                        "behavior": {pid: SG.behavior_risk(bad) for pid, bad in penalty.items()}}
    return states


def advance_fa_week(save, calls=False):
    """
    Résout la semaine d'enchères en cours : signatures IA et vôtres, baisse des prétentions des invendus.
    calls=True (vous jouez la semaine vous-même) : si une de vos offres n'est pas en tête, les agents vous rappellent d'abord et la semaine reste ouverte ({"calls": n}).
    """
    fa = _fa(save)
    if fa["over"]:
        raise ValueError("Free agency is over.")
    week = fa["week"]
    FA.MIN_SALARY = economy.min_salary(save["year"])
    ratings = pd.read_csv("Players/all_players_ratings.csv")
    rt = pd.read_csv("Rosters/roster_table.csv")
    ct = pd.read_csv("Rosters/contracts.csv")
    ev = pd.read_csv("Teams/team_players_evaluation.csv")
    mk = market(save, ratings)
    signed = set(rt["player"])
    rating_by = ratings.set_index("player_id")
    risks = _injury_risks(ratings)
    players = []
    for pid in list(fa["auction"]) + [p for p in fa["bids"] if p not in set(fa["auction"])]:   # + joueurs hors enchères visés par vos offres
        if pid in signed or pid not in rating_by.index:
            continue
        r = rating_by.loc[pid]
        players.append({"player_id": pid, "position": r["position"], "age": int(r["age"]), "market": float(mk[pid]),
                        "asking": _asking_for(save, fa, pid), "true_grade": float(r["grade"]), "inj_risk": float(risks.get(pid, 0.0))})
    states = _fa_team_states(save, ratings, rt, ct, ev, [p["player_id"] for p in players])
    rng = np.random.default_rng(zlib.crc32(f"fa-{save['year']}-{week}".encode()))
    ai_for_user = not modes.handles(save, "free_agency")
    if calls and not ai_for_user and fa["bids"] and not _war(fa) and BW.enabled(save):
        _open_war(save, fa, players, {t: dict(st) for t, st in states.items()})
        write_save(save)
    war = None if ai_for_user else _war(fa)
    if calls and BW.pending(war):
        return {"calls": len(BW.pending(war))}
    for p in players if war else []:
        c = war["cases"].get(p["player_id"])
        if c:
            p.update(rivals=c["rivals"], standing=c["standing"], war_bids=c["bids"])
            if c["agreed"]:                                                                  # personne à son prix : il a accepté le vôtre
                p["asking"] = min(p["asking"], c["value"] * 0.999)
    from Game import special_skills
    mine = {p: {**b, "charm": special_skills.bid_credit(save, p)} for p, b in fa["bids"].items()}              # un joueur que vous avez convaincu vous préfère à offre égale
    res = FA.resolve_week(players, states, {} if ai_for_user else mine, week, rng, user_team=None if ai_for_user else save["team"])

    teams = teams_info()["Team"].tolist()
    new_rt, new_ct, log = [], [], []
    for s in res["signings"]:
        ti = save["team_index"] if s["team"] == save["team"] else teams.index(s["team"])
        new_rt.append([ti, s["player_id"], int(s["years"])])
        new_ct.append([ti, s["player_id"], int(s["salary"])])
        log.append({"player_id": s["player_id"], "name": rating_by.loc[s["player_id"], "name"],
                    "position": rating_by.loc[s["player_id"], "position"], "team": s["team"], "salary": int(s["salary"]),
                    "years": int(s["years"]), "bids": int(s["bids"]), "market": float(mk[s["player_id"]]),
                    "mine": s["team"] == save["team"]})
        fa["asking"].pop(s["player_id"], None)
    guarantees.set_many({s["player_id"]: s["guarantee"] for s in res["signings"]})
    if new_rt:
        pd.concat([rt, pd.DataFrame(new_rt, columns=rt.columns)], ignore_index=True).to_csv("Rosters/roster_table.csv", index=False)
        pd.concat([ct, pd.DataFrame(new_ct, columns=ct.columns)], ignore_index=True).to_csv("Rosters/contracts.csv", index=False)
    lowered = 0
    for pid, a in res["asking"].items():
        if a < fa["asking"].get(pid, a):
            lowered += 1
        fa["asking"][pid] = a
    user_log = []
    for pid, r in res["user"].items():
        user_log.append({"player_id": pid, "name": rating_by.loc[pid, "name"], **r})
    for pid, c in (war or {}).get("cases", {}).items():                                      # ceux que vous avez laissé filer
        if c["status"] == "out" and pid in rating_by.index:
            s = next((x for x in log if x["player_id"] == pid), None)
            user_log.append({"player_id": pid, "name": rating_by.loc[pid, "name"], "won": False, "walked": True,
                             "reason": f"You let him go: he signs with the {s['team']}." if s else "You let him go: he is still on the market."})
    log.sort(key=lambda x: -x["market"])
    fa["last"] = {"week": week, "signings": log, "user": user_log, "lowered": lowered,
                  "remaining": len([p for p in fa["auction"] if p not in signed and p not in {s["player_id"] for s in res["signings"]}])}
    fa["bids"] = {}
    fa.pop("war", None)
    fa["week"] = week + 1
    fa["over"] = fa["week"] > fa["weeks"]
    from Game import news
    news.on_fa_week(save, fa["last"], fa["weeks"], fa["over"])       # actualités : résumé de la semaine (puis bilan à la clôture)
    write_save(save)
    return fa["last"]


def finish_free_agency(save):
    """Joue les semaines restantes (sans offres de votre part) ; retourne le nombre de signatures IA."""
    fa = _fa(save)
    total = 0
    while not fa["over"]:
        total += len(advance_fa_week(save)["signings"])
    from Game import trade_api
    trade_api.ai_trade_round(save, max_trades=3)           # les équipes IA s'échangent aussi des joueurs après la free agency
    return total
