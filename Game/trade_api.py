"""
Échanges de joueurs et de picks avec l'IA : contexte de valeurs, aperçu, évaluation et exécution.

Ce module fait partie de Game/engine.py (façade qui réexporte tout) : voir ce fichier pour la vue d'ensemble.
"""
import os
import zlib

import numpy as np
import pandas as pd
from Players.add_fullbacks import roster_minimum as _roster_minimum      # ce fichier lu avec la ligne FB, même s'il date d'avant le poste

from Game import cap_plan, economy, gm
from Game import player_trading as PT
from Draft import trading as DT
from Draft.trading import PICK_HOARD_LIMIT as PT_HOARD_LIMIT, PICK_COUNT_LIMIT as PT_COUNT_LIMIT
from Game import season, team_mode, trade_windows
from Game import roster_flags
from Game.core import (team_cap, OFFSEASON_ROSTER_LIMIT, POSITIONS, ROSTER_LIMIT, load_flags, load_status, market, teams_info, write_save, write_status)
from Game.season import season_progress


class TradeContext:
    """Données d'échange chargées une fois : tous les joueurs sous contrat avec leur équipe, salaire, durée et prix du marché."""

    def __init__(self, save):
        from Draft import trading
        self.save = save
        self.teams = teams_info()["Team"].tolist()
        ratings = pd.read_csv("Players/all_players_ratings.csv")
        self.ratings = ratings
        rt = pd.read_csv("Rosters/roster_table.csv")
        ct = pd.read_csv("Rosters/contracts.csv")
        self.rt = rt
        self.ct = ct
        ask = market(save, ratings)
        df = rt.merge(ratings[["player_id", "name", "position", "age", "grade", "durability"]], left_on="player", right_on="player_id")
        df = df.merge(ct.rename(columns={"Offer": "salary"})[["Player", "salary"]], left_on="player", right_on="Player", how="left")
        df["years"] = df["contract"]
        df["ask"] = df["player_id"].map(ask)
        df["salary"] = df["salary"].fillna(df["ask"])
        self.players = df.set_index("player_id", drop=False)
        self.free = ratings[~ratings["player_id"].isin(rt["player"])]
        self.eval = pd.read_csv("Teams/team_players_evaluation.csv")
        self.philosophy = pd.read_csv("Teams/draft_philosophy.csv").set_index("Team")
        from Game import guarantees
        self._guar = guarantees.stored()                           # garanties des contrats : leur qualité compte dans la valeur d'un joueur
        self.gms = gm.by_team()                                     # GM de chaque équipe IA (négociation, trading)
        dc = pd.read_csv("Rosters/draft_capital.csv")
        self.capital = trading.refresh_future_values(dc, save["year"], pd.read_csv("Draft/picks_value.csv"))
        self.trading = trading
        self._eval_cache = {}
        self._picks_cache = {}
        self._capital_keys = None
        from Game import conduct
        self.char = conduct.CharacterView(save["year"], self.teams)      # malus de caractère des équipes IA (philosophie de leur GM)
        status = load_status()
        st = status.drop_duplicates("player_id").set_index("player_id") if len(status) else None
        self.refusals = st["refuses_extension"].to_dict() if st is not None else {}
        self.injuries = st["injured_weeks"].to_dict() if st is not None else {}
        log = conduct.load_log()                                     # dossier PUBLIC : suspensions en cours, incidents connus de tous, niveau déjà appris
        self._incidents = log.groupby("player_id").size().to_dict() if len(log) else {}
        self._suspended = conduct.suspended_weeks()
        self._known_level = conduct.known_levels(set(log["player_id"]) | set(conduct.load_known()["player_id"])) if len(log) or len(conduct.load_known()) else {}
        self.on_clock = None
        if save["phase"] == "draft" and save.get("draft"):
            order = pd.read_csv("Draft/draft_order.csv")
            made = len(save["draft"]["picks"])
            if made < len(order):
                self.on_clock = int(order.iloc[made]["Pick"])

    def modes(self):
        """Mode (win now / reconstruction / équilibré) de chaque équipe, avec les éléments qui l'expliquent."""
        if getattr(self, "_modes", None) is not None:
            return self._modes
        year = self.save["year"]
        wins = {}
        path = f"Games/{year - 1}/season_standings.csv"
        if os.path.exists(path):
            st = pd.read_csv(path)
            for r in st.itertuples():
                g = r.Wins + r.Losses + r.Ties
                wins[r.Team] = ((r.Wins + 0.5 * r.Ties) / g if g else 0.5, f"{r.Wins}-{r.Losses}")
        if self.save.get("phase") == "season" and int(self.save.get("week", 0)) >= 3:    # bilan de la saison en cours
            try:
                for r in season_progress(self.save)["standings"]:
                    g = r["Wins"] + r["Losses"] + r["Ties"]
                    if g:
                        wins[r["Team"]] = ((r["Wins"] + 0.5 * r["Ties"]) / g, f"{r['Wins']}-{r['Losses']}")
            except Exception:  # noqa: BLE001
                pass
        pl = self.players.copy()
        pl["imp"] = pl["position"].map(PT.POSITION_IMPORTANCE).fillna(1.0)
        pl = pl.sort_values("grade", ascending=False)
        pl["starter"] = pl.groupby(["team", "position"]).cumcount() < pl["position"].map(PT.STARTERS).fillna(1)
        starters = pl[pl["starter"]]
        strength = starters.groupby("team").apply(lambda g: float((g["grade"] * g["imp"]).sum() / g["imp"].sum()))
        age = starters.groupby("team")["age"].mean()
        strength_pct = strength.rank(pct=True)
        strength_rank = strength.rank(ascending=False).astype(int)
        win_pct = pd.Series({t: wins.get(t, (0.5, ""))[0] for t in self.teams})
        win_rank_pct = win_pct.rank(pct=True)
        values = self.capital.groupby("Owner")["Value"].sum()
        total = float(values.sum())
        wealth = (values / total).to_dict() if total > 0 else {}
        mean_share = 1.0 / max(1, len(self.teams))
        out = {}
        for ti, team in enumerate(self.teams):
            phil = self.philosophy.loc[team]["Future_philosophy"] if team in self.philosophy.index and "Future_philosophy" in self.philosophy.columns else "Neutral"
            score = team_mode.mode_score(win_rank_pct[team], strength_pct.get(ti, 0.5), float(age.get(ti, 27.5)), phil)
            score = min(1.0, score + team_mode.hoard_push(wealth.get(team, 0.0) / mean_share))      # des années à thésauriser les picks : il est temps de les dépenser (win now)
            cap = max(1.0, float(team_cap(self.save, team)))
            score = min(1.0, score + 0.4 * team_mode.cap_push((cap - float(self.payroll(team))) / cap))       # une grosse marge salariale inutilisée pousse aussi à se renforcer
            mode = team_mode.classify(score)
            record = wins.get(team, (0.5, ""))[1]
            out[team] = {"mode": mode, "score": round(score, 2), "label": team_mode.LABELS[mode],
                         "detail": " · ".join(x for x in (team_mode.describe(mode, record or None, int(strength_rank.get(ti, 0)) or None), cap_plan.note(self.save, team)) if x)}
        self._modes = out
        return out

    def team_eval(self, team):
        if team not in self._eval_cache:
            ev = self.eval[self.eval["Team"] == team]
            if "player_id" in ev.columns:
                self._eval_cache[team] = ev.drop_duplicates("player_id").set_index("player_id")["Final Grade"]
            else:
                names = self.ratings.drop_duplicates("name").set_index("name")["player_id"]
                ev = ev.assign(player_id=ev["Player"].map(names)).dropna(subset=["player_id"])
                self._eval_cache[team] = ev.drop_duplicates("player_id").set_index("player_id")["Final Grade"]
        return self._eval_cache[team]

    def roster(self, team):
        """Joueurs sous contrat de `team`, notés selon l'évaluation de cette équipe : liste de dicts (mise en cache)."""
        cache = self.__dict__.setdefault("_roster_cache", {})
        if team not in cache:
            ti = self.teams.index(team)
            grades = self.team_eval(team)
            df = self.players[self.players["team"] == ti]
            cache[team] = [self.entry(r, grades, team) for r in df.to_dict("records")]
        return cache[team]

    def entry(self, r, grades, team=None):
        """Joueur vu par `team` : sa note selon ses scouts, moins le malus de caractère connu (jamais pour vous : à vous de juger)."""
        g = grades.get(r["player_id"])
        scouted = float(r["grade"] if pd.isna(g) else g)          # la note à afficher : le caractère n'y entre jamais
        grade = scouted                                            # la valeur que le GM met dans ses calculs
        if team is not None and team != self.save.get("team"):
            grade -= self.char.penalty(team, r["player_id"])
        from Game import guarantees, signing
        age_i, salary_f = int(r["age"]), float(r["salary"])
        pct = guarantees.pct_for(r["player_id"], salary_f, age_i, self.save["year"], self._guar)
        risk = float(signing.injury_risk(float(r["durability"]) if not pd.isna(r.get("durability")) else 70.0, age_i, injured_weeks=float(self.injuries.get(r["player_id"], 0))))
        return {"player_id": r["player_id"], "name": r["name"], "position": r["position"], "age": age_i,
                "grade": grade, "scouted": scouted, "years": int(r["years"]), "salary": salary_f,
                "ask": float(r["ask"]), "guarantee": pct, "risk": risk,
                # pendant les re-signatures, un joueur en fin de contrat ne peut pas être échangé
                "locked": bool(self.save["phase"] == "resign" and int(r["years"]) <= 1),
                "refuses": bool(self.refusals.get(r["player_id"], False) and int(r["years"]) <= 1),
                **self.flags(r["player_id"])}

    def flags(self, player_id):
        """Ce que tout le monde sait d'un joueur : blessure, suspension, incidents publics et caractère déjà appris (jamais le niveau caché)."""
        pid = str(player_id)
        return {"injured_weeks": int(self.injuries.get(player_id, 0)), "suspended_weeks": int(self._suspended.get(pid, 0)),
                "incidents": int(self._incidents.get(pid, 0)), "character": int(self._known_level.get(pid, 0))}

    def replacement(self, team):
        cache = self.__dict__.setdefault("_repl_cache", {})
        if team not in cache:
            grades = self.team_eval(team)
            fa = self.free.copy()
            fa["g"] = fa["player_id"].map(grades)
            out = {pos: g["g"].dropna().tolist() for pos, g in fa.groupby("position")}
            cache[team] = PT.replacement_levels(out)
        return cache[team]

    def payroll(self, team):
        ti = self.teams.index(team)
        return float(self.ct[self.ct["Team"] == ti]["Offer"].sum())      # salaires + masse salariale morte

    def trading_skill(self, team):
        """Talent de son GM en échanges (50 sans GM : équipe moyenne)."""
        g = self.gms.get(team)
        from Game import special_skills
        return float(g["trading"]) + (special_skills.AI_SHARK if special_skills.ai_has(self.save, team, "shark") else 0.0) if g else 50.0

    def picks(self, team):
        """
        Picks détenus, avec leur valeur : ceux de la draft en cours (position connue) et ceux des années suivantes.
        Le pick à l'horloge ne peut pas être cédé par vous (il est en train d'être joué) mais vous pouvez le demander
        à l'équipe adverse : c'est la proposition « à l'équipe qui est on the clock ».
        """
        key = (team, self.on_clock)
        cached = self._picks_cache.get(key)                       # le capital ne change pas pendant la vie du contexte : les picks d'une équipe se calculent une fois
        if cached is not None:
            return [dict(x) for x in cached]
        dc = self.capital
        year = self.save["year"]
        mine = dc[(dc["Owner"] == team) & (dc["Year"] >= year)].sort_values(["Year", "Round", "Pick"])
        out = []
        for r in mine.itertuples(index=False):
            current = int(r.Year) == year
            on_clock = current and self.on_clock is not None and int(r.Pick) == self.on_clock
            if on_clock and team == self.save["team"]:
                continue                                      # on ne cède pas son propre pick en train d'être joué
            origin = "" if r.Team == team else f" ({r.Team})"
            label = f"pick #{int(r.Pick)} (round {int(r.Round)}){origin}" if current \
                else f"{int(r.Year)} round {int(r.Round)}{origin}"
            out.append({"key": f"{int(r.Year)}-{int(r.Round)}-{r.Team}", "label": label, "value": round(float(r.Value)),
                        "current": bool(current), "on_clock": bool(on_clock)})
        self._picks_cache[key] = out
        return [dict(x) for x in out]

    def owned_pick_values(self):
        """Valeur des picks détenus par chaque équipe ({équipe: valeur}), comme la somme des valeurs de `picks(équipe)` mais en une passe."""
        dc = self.capital
        mine = dc[dc["Year"] >= self.save["year"]]
        if self.on_clock is not None:                             # le pick à l'horloge de votre équipe ne compte pas (vous ne pouvez pas le céder)
            mine = mine[~((mine["Owner"] == self.save["team"]) & (mine["Year"] == self.save["year"]) & (mine["Pick"] == self.on_clock))]
        return mine["Value"].astype(float).round().groupby(mine["Owner"]).sum().to_dict()

    CLOCK_PREMIUM = 1.25            # le pick à l'horloge vaut davantage : il se joue maintenant, on ne le cède pas au prix d'un pick ordinaire

    def pick_values(self, keys):
        if self._capital_keys is None:                             # {clé: [(ligne, valeur, pick à l'horloge ?)]} calculé une fois : le capital ne change pas pendant la vie du contexte
            dc, table = self.capital, {}
            hot = ((dc["Pick"] == self.on_clock) & (dc["Year"] == self.save["year"])).tolist() if self.on_clock is not None else [False] * len(dc)
            for i, (k, v, h) in enumerate(zip(self.trading.pick_keys(dc), dc["Value"].astype(float), hot)):
                table.setdefault(k, []).append((i, float(v), h))
            self._capital_keys = table
        table = self._capital_keys
        chosen = sorted(x for k in set(keys) for x in table.get(k, ()))
        value = float(np.nansum([v for _, v, _ in chosen])) if chosen else 0.0
        if self.on_clock is not None:
            value += (self.CLOCK_PREMIUM - 1.0) * float(np.nansum([v for _, v, h in chosen if h]) if chosen else 0.0)
        return value

    def _of_capital(self, name, *args, **kwargs):
        """Fonction de Draft/trading.py appliquée au capital de picks, gardée en mémoire : des milliers d'appels identiques par semaine d'échanges."""
        memo = self.__dict__.setdefault("_capital_memo", {})
        key = (name, args, tuple(kwargs.items()))
        if key not in memo:
            memo[key] = getattr(self.trading, name)(self.capital, *args, **kwargs)
        return memo[key]

    def home_value(self, keys, team):
        """Valeur brute, parmi `keys`, des picks dont `team` est l'équipe d'origine."""
        mine = [k for k in keys if str(k).endswith("-" + team) and int(str(k).split("-")[1]) > self.trading.PREMIUM_FREE_ROUNDS]       # tours 1-2 : pas d'attachement
        return self.pick_values(mine) if mine else 0.0

    def _player_row(self, player_id):
        rows = self.__dict__.get("_player_rows")
        if rows is None:
            rows = self._player_rows = {r["player_id"]: r for r in reversed(self.players.to_dict("records"))}
        return rows[player_id]

    def side(self, team, incoming_ids, outgoing_ids, pick_in_keys=(), pick_out_keys=()):
        """Variation de valeur pour `team` (selon ses propres notes) si elle reçoit/cède ces joueurs et ces picks."""
        grades = self.team_eval(team)
        roster = self.roster(team)
        by_id = {p["player_id"]: p for p in roster} if outgoing_ids else {}
        inc = [self.entry(self._player_row(i), grades, team) for i in incoming_ids]
        out = [by_id[i] for i in outgoing_ids]
        phils = self.__dict__.setdefault("_phils", {})
        if team not in phils:
            phils[team] = self.philosophy.loc[team] if team in self.philosophy.index else {}
        phil = phils[team]
        pick_in = self.pick_values(pick_in_keys) * self.trading.acquire_multiplier(phil)
        pick_out = self.pick_values(pick_out_keys) * (wealth_relief(self, team) if getattr(self, "ai_only", False) and team != self.save["team"] else 1.0)      # entre équipes IA seulement (jamais contre vous) : une équipe très riche en capital cède ses picks à meilleur prix
        if team != self.save["team"]:                               # attachement à ses propres picks : récupérer le sien vaut plus, le céder coûte plus (malus doux)
            pick_in += (self.trading.HOME_PICK_PREMIUM - 1.0) * self.home_value(pick_in_keys, team)
            pick_out += (self.trading.HOME_PICK_PREMIUM - 1.0) * self.home_value(pick_out_keys, team)
            own_out = [k for k in pick_out_keys if str(k).endswith("-" + team) and int(str(k).split("-")[1]) > self.trading.PREMIUM_FREE_ROUNDS]
            if own_out:                                              # il a déjà cédé beaucoup de ses propres picks : malus exponentiel sous 70 % gardés
                pick_out += (self._of_capital("retention_multiplier", team, giving_own=len(own_out)) - 1.0) * self.home_value(pick_out_keys, team)
        if team != self.save["team"] and len(pick_in_keys) > len(pick_out_keys):   # une équipe IA qui accumule les picks en valorise moins de nouveaux
            pick_in /= self._of_capital("glut_multiplier", team, receiving=len(pick_in_keys) - len(pick_out_keys))
        if team != self.save["team"]:                               # fourchette de 1ers / 2es tours (Draft/trading.TIER_BANDS) : ni vide, ni accumulation
            for tier in self.trading.TIER_BANDS:
                outs = [k for k in pick_out_keys if int(str(k).split("-")[1]) == tier]
                ins = [k for k in pick_in_keys if int(str(k).split("-")[1]) == tier]
                if len(outs) == len(ins):
                    continue
                after = self._of_capital("tier_count", team, tier) - len(outs) + len(ins)
                below, above = self.trading.tier_multipliers(after, tier)
                if len(outs) > len(ins) and below > 1.0:
                    pick_out += (below - 1.0) * self.pick_values(outs)
                if len(ins) > len(outs) and above > 1.0:
                    pick_in -= (1.0 - 1.0 / above) * self.pick_values(ins) * self.trading.acquire_multiplier(phil)
        net_out = len(pick_out_keys) - len(pick_in_keys)
        if team != self.save["team"] and (pick_out_keys or pick_in_keys):
            mult = 1.0
            own_keys = [k for k in pick_out_keys if str(k).endswith("-" + team)]       # pas de malus à nombre égal ni sur des picks acquis ailleurs
            if net_out > 0:                                          # une équipe IA à court de picks cède plus difficilement SES PROPRES picks (malus doux)
                mult = self._of_capital("scarcity_multiplier", team, giving=net_out)
            near = self.__dict__.setdefault("_near_year", None) or int(self.capital["Year"].min())
            self._near_year = near
            far_out = sum(1 for k in pick_out_keys if int(str(k).split("-")[0]) > near)
            far_in = sum(1 for k in pick_in_keys if int(str(k).split("-")[0]) > near)
            if far_out > far_in and self._of_capital("survivors", team) - far_out + far_in < self._of_capital("survivor_floor"):
                mult = self.trading.PICK_FORBIDDEN                  # il ne lui resterait pas assez de picks après la prochaine draft pour garder 14 picks sur 3 saisons
            if mult >= self.trading.PICK_FORBIDDEN:                  # plancher dur : sous le seuil, AUCUN pick ne part (même ceux acquis ailleurs)
                pick_out += (mult - 1.0) * self.pick_values(pick_out_keys)
            elif own_keys and mult > 1.0:
                pick_out += (mult - 1.0) * self.pick_values(own_keys)
        # l'équipe adverse (IA) évalue selon son mode ; vos propres valeurs affichées restent neutres
        mode = self.modes()[team]["mode"] if team != self.save["team"] else "balanced"
        return PT.trade_delta(roster, inc, out, self.replacement(team), pick_in, pick_out, mode=mode)


def league_team(save, team):
    """Effectif d'une équipe de la ligue vu par VOUS : notes selon votre évaluation (scouts), contrats, blessures, picks, mode et GM."""
    ctx = TradeContext(save)
    if team not in ctx.teams:
        raise ValueError("Unknown Team.")
    me = save["team"]
    mine = ctx.team_eval(me)
    ti = ctx.teams.index(team)
    rows = [ctx.entry(r, mine, me) for _, r in ctx.players[ctx.players["team"] == ti].iterrows()]
    rows.sort(key=lambda p: (POSITIONS.index(p["position"]) if p["position"] in POSITIONS else 99, -p["grade"]))
    modes = ctx.modes()
    gm_row = ctx.gms.get(team)
    return {"team": team, "players": rows, "payroll": ctx.payroll(team), "cap": team_cap(save, team), "mode": modes[team],
            "gm": ({"name": gm_row["name"], "negotiation": int(gm_row["negotiation"]), "trading": int(gm_row["trading"])} if gm_row else None),
            "picks": ctx.picks(team), "is_me": team == me}


def league_all(save, pos="", q="", sort="grade", desc=True, offset=0, limit=50):
    """Joueurs sous contrat de la ligue vus par VOUS (votre évaluation), filtrés, triés puis paginés : seule la page demandée est détaillée."""
    ctx = TradeContext(save)
    me = save["team"]
    mine = ctx.team_eval(me)
    df = ctx.players[ctx.players["team"].isin(range(len(ctx.teams)))].copy()
    df["team_name"] = df["team"].map(lambda i: ctx.teams[int(i)])
    ev = ctx.eval[ctx.eval["Team"] == me]
    if "player_id" not in ev.columns:
        names = ctx.ratings.drop_duplicates("name").set_index("name")["player_id"]
        ev = ev.assign(player_id=ev["Player"].map(names)).dropna(subset=["player_id"])
    ev = ev.drop_duplicates("player_id").set_index("player_id")
    df["my_final"] = df["player_id"].map(mine).fillna(df["grade"]).astype(float)
    df["my_grade"] = df["player_id"].map(ev["Grade"]).fillna(df["my_final"]).astype(float)
    df["my_potential"] = df["player_id"].map(ev["Potential Grade"]).fillna(df["my_grade"]).astype(float)
    if pos:
        df = df[df["position"] == pos]
    q = (q or "").strip().lower()
    if q:
        df = df[df["name"].str.lower().str.contains(q, regex=False) | df["team_name"].str.lower().str.contains(q, regex=False)]
    key = {"grade": "my_grade", "potential": "my_potential", "final": "my_final", "team": "team_name"}.get(sort, sort if sort in ("name", "position", "age", "salary", "years") else "my_grade")
    df = df.sort_values([key, "my_grade"], ascending=[not desc, False], kind="mergesort")
    total = len(df)
    page = df.iloc[max(0, int(offset)):max(0, int(offset)) + int(limit)]
    rows = [{**ctx.entry(r, mine, me), "team": r["team_name"], "grade": round(float(r["my_grade"]), 1), "potential": round(float(r["my_potential"]), 1),
             "final": round(float(r["my_final"]), 1)} for _, r in page.iterrows()]
    return {"players": rows, "total": total, "offset": int(offset), "limit": int(limit), "me": me}


def trade_overview(save, other):
    ctx = TradeContext(save)
    me, them = save["team"], other
    my_repl, their_repl = ctx.replacement(me), ctx.replacement(them)
    my_roster, their_roster = ctx.roster(me), ctx.roster(them)

    def annotate(roster, owner, viewer, owner_repl, viewer_repl, viewer_roster):
        rows = []
        owner_mode = ctx.modes()[owner]["mode"] if owner != me else "balanced"
        viewer_mode = ctx.modes()[viewer]["mode"] if viewer != me else "balanced"
        for p in roster:
            lost = PT.trade_delta(roster, [], [p], owner_repl, mode=owner_mode)["given"]
            gain = PT.trade_delta(viewer_roster, [p | {"grade": ctx.team_eval(viewer).get(p["player_id"], p["scouted" if viewer == me else "grade"])}], [], viewer_repl,
                                  mode=viewer_mode)["delta"]
            rows.append({**p, "grade": p["scouted"], "owner_cost": round(lost), "viewer_gain": round(gain)})      # le malus reste dans les valeurs, pas dans la note
        return rows

    mine = annotate(my_roster, me, them, my_repl, their_repl, their_roster)
    theirs = annotate(their_roster, them, me, their_repl, my_repl, my_roster)
    # pour chaque joueur : "ce qu'il me coûte / m'apporte" (pour moi) et "ce qu'il leur coûte / leur apporte" (pour eux)
    for p in mine:
        p["my_value"] = p["owner_cost"]
        p["their_value"] = p["viewer_gain"]
    for p in theirs:
        p["my_value"] = p["viewer_gain"]
        p["their_value"] = p["owner_cost"]
    from Game import rookie_reveal
    for rows in (mine, theirs):                                  # rookies de la classe pas encore entièrement connus : lettre au lieu de la note
        rookie_reveal.mask_rows(save, rows, ("grade",))
    win = trade_windows.window(save["phase"], int(save.get("week", 0)))
    modes = ctx.modes()
    return {"team": them, "allowed": win["open"], "window": win, "cap": team_cap(save, me), "their_cap": team_cap(save, them),
            "their_mode": modes[them], "my_mode": modes[me],
            "their_gm": ({"name": ctx.gms[them]["name"], "negotiation": int(ctx.gms[them]["negotiation"]), "trading": int(ctx.gms[them]["trading"]),
                         "character_stance": __import__("Game.conduct", fromlist=["x"]).team_stance(them)}
                         if them in ctx.gms else None),
            "my_payroll": ctx.payroll(me), "their_payroll": ctx.payroll(them),
            "mine": sorted(mine, key=lambda r: (r["position"], -(r["grade"] if r["grade"] is not None else -1))),
            "theirs": sorted(theirs, key=lambda r: (r["position"], -(r["grade"] if r["grade"] is not None else -1))),
            "my_picks": ctx.picks(me), "their_picks": ctx.picks(them)}


def _inactive():
    """Joueurs à l'IR ou à l'équipe d'entraînement : ils ne comptent pas dans les 53."""
    return {p for p, f in load_flags().items() if f in roster_flags.FLAGS}


def _season_roster_issues(ctx, team_idx, outgoing, incoming):
    """Effectif de `team_idx` après l'échange : au plus 53 joueurs et le minimum à chaque poste.
    Un échange joueur contre joueur (pas plus de reçus que de cédés) n'est jamais refusé pour effectif plein."""
    pl = ctx.players
    mine = pl[(pl["team"] == team_idx) & ~pl["player_id"].isin(outgoing) & ~pl["player_id"].isin(_inactive())]
    positions = list(mine["position"]) + [pl.loc[i, "position"] for i in incoming]
    minimum = _roster_minimum().set_index("position")
    issues = []
    if len(positions) > ROSTER_LIMIT and len(incoming) > len(outgoing):
        issues.append(f"Your roster would {len(positions)} players (maximum {ROSTER_LIMIT}) : cut or release a player.")
    for p in POSITIONS:
        n = positions.count(p)
        if n < int(minimum.loc[p, "minimum"]):
            issues.append(f"After the trade, you would have {n} player(s) at position {p} (minimum {int(minimum.loc[p, 'minimum'])}).")
    return issues


def evaluate_player_trade(save, other, give, get, give_picks=(), get_picks=()):
    """`give` : joueurs que vous cédez ; `get` : joueurs que vous recevez (de `other`)."""
    me = save["team"]
    win = trade_windows.window(save["phase"], int(save.get("week", 0)))
    if not win["open"]:
        raise ValueError(win["label"] + ".")
    from Game import deadline_day
    deadline_day.assert_open(save)
    if other == me:
        raise ValueError("Choose another team.")
    ctx = TradeContext(save)
    mi, oi = ctx.teams.index(me), ctx.teams.index(other)
    pl = ctx.players
    if not all(i in pl.index and pl.loc[i, "team"] == mi for i in give):
        raise ValueError("A released player is not on your roster.")
    if not all(i in pl.index and pl.loc[i, "team"] == oi for i in get):
        raise ValueError("A requested player is not on the opposing roster.")
    locked = [i for i in list(give) + list(get) if ctx.entry(pl.loc[i], ctx.team_eval(me))["locked"]]
    if locked:
        raise ValueError("A player whose contract is expiring cannot be traded during re-signings.")
    dc = ctx.capital
    keys = ctx.trading.pick_keys(dc)
    available = {p["key"] for p in ctx.picks(me) + ctx.picks(other)}
    for k in list(give_picks) + list(get_picks):
        if k not in available:
            raise ValueError("One pick is not tradeable (already used or at the clock).")
    for k in give_picks:
        if not ((keys == k) & (dc["Owner"] == me)).any():
            raise ValueError("A traded pick is not yours.")
    for k in get_picks:
        if not ((keys == k) & (dc["Owner"] == other)).any():
            raise ValueError("A requested pick does not belong to the opposing team.")
    if not (give or get or give_picks or get_picks):
        raise ValueError("The trade is empty.")

    ai = ctx.side(other, give, get, give_picks, get_picks)
    mine = ctx.side(me, get, give, get_picks, give_picks)
    issues = []
    out_me, in_me = pl.loc[list(give), "salary"].sum(), pl.loc[list(get), "salary"].sum()
    if ctx.payroll(me) - out_me + in_me > team_cap(save, me):
        issues.append("Your payroll would exceed the cap.")
    if ctx.payroll(other) - in_me + out_me > team_cap(save, other):
        issues.append("The opposing team's payroll would exceed the cap.")
    n_me = int((pl["team"] == mi).sum()) - len(give) + len(get)
    n_other = int((pl["team"] == oi).sum()) - len(get) + len(give)
    if max(n_me, n_other) > OFFSEASON_ROSTER_LIMIT:
        issues.append(f"A roster would exceed {OFFSEASON_ROSTER_LIMIT} players.")
    if save["phase"] == "season":
        # en saison votre effectif doit rester jouable ; l'IA ajuste le sien (signatures/coupes) après l'échange
        issues += _season_roster_issues(ctx, mi, give, get)
    skill, mine_skill = ctx.trading_skill(other), gm.user_trading_skill(save)
    accepted = PT.ai_accepts(ai, skill, mine_skill) and not issues
    shortfall = max(0.0, PT.required_gain(ai["given"], skill, mine_skill) - ai["delta"])
    return {"accepted": bool(accepted), "issues": issues, "ai": ai, "me": mine, "shortfall": round(shortfall),
            "reason": ("" if accepted else (issues[0] if issues else
                       f"The {other} refuse: they are missing about {round(shortfall)} value points."))}


def move_assets(save, player_moves, pick_moves):
    """
    Applique des transferts : player_moves {player_id: nouvelle équipe (nom)}, pick_moves {clé de pick: nouveau propriétaire}.
    Met à jour effectifs, contrats, capital de picks, ordre de la draft en cours, forme (refus de prolonger remis à zéro).
    """
    teams = teams_info()["Team"].tolist()
    from Game import memories
    memories.safe(memories.on_trade, save, player_moves, pick_moves)      # échange géant : la ligue s'en souviendra
    if pick_moves or player_moves:
        DT.TRADE_STATS["other_trades"] += 1
        DT.TRADE_STATS["other_picks"] += len(pick_moves)
        if not player_moves:
            DT.TRADE_STATS["other_pick_pick"] += 1
        elif not pick_moves:
            DT.TRADE_STATS["other_player_player"] += 1
        elif not (set(player_moves.values()) & set(pick_moves.values())):
            DT.TRADE_STATS["other_pick_player"] += 1
        else:
            DT.TRADE_STATS["other_mixed"] += 1
        for key in pick_moves:
            DT.TRADE_STATS[f"round{int(str(key).split('-')[1])}_moved"] += 1
    if player_moves:
        try:                                              # mesure (health check) : âge des joueurs échangés (les équipes win now achètent des vétérans)
            ages = pd.read_csv("Players/all_players_ratings.csv", usecols=["player_id", "age"]).drop_duplicates("player_id").set_index("player_id")["age"]
            moved_ages = [float(ages[p]) for p in player_moves if p in ages.index]
            DT.TRADE_STATS["moved_players"] += len(moved_ages)
            DT.TRADE_STATS["moved_age_sum"] += sum(moved_ages)
        except (OSError, ValueError, KeyError):
            pass
        rt = pd.read_csv("Rosters/roster_table.csv")
        ct = pd.read_csv("Rosters/contracts.csv")
        for pid, team in player_moves.items():
            rt.loc[rt["player"] == pid, "team"] = teams.index(team)
            ct.loc[ct["Player"] == pid, "Team"] = teams.index(team)
        rt.to_csv("Rosters/roster_table.csv", index=False)
        ct.to_csv("Rosters/contracts.csv", index=False)
        status = load_status()
        if len(status):                  # un joueur qui refusait de prolonger repart de zéro avec son nouvel employeur
            moved = status["player_id"].isin(list(player_moves))
            if moved.any():                                  # pandas 3 refuse d'affecter une liste vide
                rng = np.random.default_rng()
                status.loc[moved, "refuses_extension"] = [bool(rng.random() < 0.10) for _ in range(int(moved.sum()))]
                write_status(status)
    if pick_moves:
        from Draft import trading
        dc = pd.read_csv("Rosters/draft_capital.csv")
        keys = trading.pick_keys(dc)
        for key, owner in pick_moves.items():
            dc.loc[keys == key, "Owner"] = owner
        dc.to_csv("Rosters/draft_capital.csv", index=False)
        order = pd.read_csv("Draft/draft_order.csv")       # l'ordre de la draft en cours suit la propriété des picks
        cur = dc[dc["Year"] == save["year"]].set_index("Pick")["Owner"]
        order["Teams"] = order["Pick"].map(cur).fillna(order["Teams"])
        order.to_csv("Draft/draft_order.csv", index=False)
    import Rosters.rosters_functions as rf
    rf.create_full_table()


def _take_over_clock(save):
    """Vous avez obtenu le pick à l'horloge : c'est à vous de choisir, avec le temps qu'il restait."""
    draft = save.get("draft") or {}
    c = draft.get("clock")
    if c:
        limit = c["events"]["limit"]
        c["events"] = {"limit": limit, "deadline": limit}
        c["fired"] = []
    draft["offer"] = None
    draft["proposal"] = None
    write_save(save)


def execute_player_trade(save, other, give, get, give_picks=(), get_picks=()):
    result = evaluate_player_trade(save, other, give, get, give_picks, get_picks)
    if not result["accepted"]:
        return result
    me = save["team"]
    clock_keys = {p["key"] for p in TradeContext(save).picks(other) if p.get("on_clock")} if save["phase"] == "draft" else set()
    move_assets(save, {**{p: other for p in give}, **{p: me for p in get}},
                {**{k: other for k in give_picks}, **{k: me for k in get_picks}})
    if clock_keys & set(get_picks):
        _take_over_clock(save)
    from Game import special_skills
    special_skills.on_trade(save)                                             # requin : les autres GM se méfient un peu plus
    if save["phase"] == "season":
        import Rosters.rosters_functions as rf
        rf.fill_roster(other)
        theirs = pd.read_csv("Rosters/roster_table.csv")
        flagged = len(_inactive() & set(theirs[theirs["team"] == teams_info()["Team"].tolist().index(other)]["player"]))
        rf.roster_cuts(ROSTER_LIMIT + flagged, other)                 # comme pour vous : IR et équipe d'entraînement hors des 53
    return result


# ---------------------------------------------------------------------------------------------
# Offres de l'IA : marché des transferts, offres spontanées, échanges entre équipes IA
# ---------------------------------------------------------------------------------------------
def _best_picks(ctx, team, limit):
    """Meilleur lot (<= 3 picks) de `team` dont la valeur brute ne dépasse pas `limit` : (clés, étiquettes, valeur) ou None."""
    picks = ctx.picks(team)
    if not picks or limit <= 0:
        return None
    weights = [ctx.trading.HOME_PICK_PREMIUM if str(p["key"]).endswith("-" + team) and int(str(p["key"]).split("-")[1]) > ctx.trading.PREMIUM_FREE_ROUNDS else 1.0 for p in picks]      # on paie d'abord avec les picks des autres
    found = ctx.trading.best_bundle_under([p["value"] for p in picks], limit, weights=weights)
    if found is None:
        return None
    idx, total = found
    return [picks[i]["key"] for i in idx], [picks[i]["label"] for i in idx], float(total)


def _can_afford(ctx, save, team, incoming_salary, outgoing_salary=0.0):
    known = ctx.__dict__.setdefault("_room", {})                  # effectif et salaires d'une équipe : ils ne changent pas pendant la vie du contexte
    if team not in known:
        known[team] = (int((ctx.players["team"] == ctx.teams.index(team)).sum()), ctx.payroll(team))
    size, payroll = known[team]
    return payroll - outgoing_salary + incoming_salary <= cap_plan.limit(save, team, team_cap(save, team)) and size < OFFSEASON_ROSTER_LIMIT


def offer_for_player(ctx, save, team, player_id):
    """La meilleure offre en picks de `team` pour `player_id` (qu'elle accepterait d'exécuter), ou None."""
    p = ctx.players.loc[player_id]
    if not _can_afford(ctx, save, team, float(p["salary"])):
        return None
    d0 = ctx.side(team, [player_id], [])["delta"]
    mode = ctx.modes()[team]["mode"]
    limit = PT.payable_limit(d0, team_mode.pick_multiplier(mode), ctx.trading_skill(team)) * 0.98
    best = _best_picks(ctx, team, limit)
    if best is None:
        return None
    keys, labels, total = best
    if not PT.ai_accepts(ctx.side(team, [player_id], [], pick_out_keys=keys), ctx.trading_skill(team)):
        return None
    return {"team": team, "mode": ctx.modes()[team]["label"], "picks": keys, "labels": labels, "value": round(total)}


def _my_value(ctx, save, player_id):
    me = save["team"]
    roster = ctx.roster(me)
    p = next(x for x in roster if x["player_id"] == player_id)
    return round(PT.trade_delta(roster, [], [p], ctx.replacement(me))["given"])


SWAP_CANDIDATES = 6                 # joueurs adverses étudiés par équipe pour un échange joueur contre joueur
SWAP_MIN_GAIN = 40                  # gain minimal (pour vous) pour qu'un échange vaille d'être proposé


def swap_offers(ctx, save, my_players, teams, limit=4):
    """
    Échanges joueur contre joueur proposés par des équipes IA : pour chacun de vos joueurs `my_players`, un joueur d'une équipe
    de `teams` qui vous améliore, que cette équipe accepte de céder contre le vôtre (selon son GM et son mode), sans dépasser le
    plafond. Retourne les meilleures offres [{give, get, team, ...}] triées par gain pour vous.
    """
    me = save["team"]
    my_roster, my_repl = ctx.roster(me), ctx.replacement(me)
    my_best = {}
    for p in my_roster:
        my_best[p["position"]] = max(my_best.get(p["position"], 0.0), p["grade"])
    mine_by_id = {p["player_id"]: p for p in my_roster}
    out = []
    for team in teams:
        theirs = [p for p in ctx.roster(team) if not p["locked"]]
        mygrades = ctx.team_eval(me)
        ranked = sorted(theirs, key=lambda p: -(mygrades.get(p["player_id"], p["grade"]) - my_best.get(p["position"], 0.0)))
        for g in my_players:
            mine = mine_by_id.get(g["player_id"])
            if mine is None:
                continue
            for want in ranked[:SWAP_CANDIDATES]:
                if want["position"] == mine["position"] and mygrades.get(want["player_id"], want["grade"]) <= mine["grade"]:
                    continue
                if not (_can_afford(ctx, save, team, mine["salary"], want["salary"]) and
                        ctx.payroll(me) - mine["salary"] + want["salary"] <= team_cap(save, me)):
                    continue
                theirs_side = ctx.side(team, [mine["player_id"]], [want["player_id"]])
                if not PT.ai_accepts(theirs_side, ctx.trading_skill(team)):
                    continue
                my_side = ctx.side(me, [want["player_id"]], [mine["player_id"]])
                if my_side["delta"] < SWAP_MIN_GAIN:
                    continue
                out.append({"team": team, "mode": ctx.modes()[team]["label"], "give": mine["player_id"], "give_name": mine["name"],
                            "give_position": mine["position"], "give_age": mine["age"], "give_grade": round(mine["grade"], 1), "give_salary": mine["salary"],
                            "get": want["player_id"], "get_name": want["name"], "get_position": want["position"],
                            "get_age": want["age"], "get_salary": want["salary"], "get_flags": ctx.flags(want["player_id"]), "get_grade": round(float(mygrades.get(want["player_id"], want["scouted"])), 1),
                            "my_gain": round(my_side["delta"])})
    out.sort(key=lambda o: -o["my_gain"])
    seen, best = set(), []
    for o in out:
        if (o["give"], o["team"]) in seen:
            continue
        seen.add((o["give"], o["team"]))
        best.append(o)
    return best[:limit]


def trade_offers(save, max_per_player=3):
    """
    Offres reçues : (1) pour vos joueurs « sur le marché » (marché des transferts), (2) offres spontanées d'équipes IA pour
    d'autres joueurs, tirées au hasard (différentes à chaque fenêtre d'échanges), en nombre limité.
    """
    win = trade_windows.window(save["phase"], int(save.get("week", 0)))
    out = {"window": win, "block": [], "unsolicited": [], "league": list(reversed(save.get("ai_trades", [])[-8:]))}
    from Game import modes
    if modes.controls_gm(save) and not modes.handles(save, "trades"):                # offres confiées à votre GM IA : il les refuse, rien ne vous arrive
        return out
    if not win["open"]:
        return out
    ctx = TradeContext(save)
    me = save["team"]
    mine = {p["player_id"]: p for p in ctx.roster(me)}
    ai_teams = [t for t in ctx.teams if t != me]
    block = [pid for pid in save.get("block", []) if pid in mine]
    out["block_ids"] = block
    for pid in block:
        offers = [o for o in (offer_for_player(ctx, save, t, pid) for t in ai_teams) if o]
        offers.sort(key=lambda o: -o["value"])
        p = mine[pid]
        out["block"].append({"player_id": pid, "name": p["name"], "position": p["position"], "age": p["age"], "grade": round(p["grade"], 1), "my_value": _my_value(ctx, save, pid),
                             "offers": offers[:max_per_player]})
    seed = zlib.crc32(f"offers-{save['year']}-{save['phase']}-{save.get('week', 0)}".encode())
    rng = np.random.default_rng(seed)
    active = list(rng.choice(ai_teams, size=min(10, len(ai_teams)), replace=False))     # équipes qui téléphonent cette fois
    candidates = sorted((p for p in mine.values() if not p["locked"] and p["player_id"] not in block), key=lambda p: -p["ask"])[:14]
    for p in candidates:
        mv = _my_value(ctx, save, p["player_id"])
        best = None
        for t in active:
            o = offer_for_player(ctx, save, t, p["player_id"])
            if o and (best is None or o["value"] > best["value"]):
                best = o
        if best and best["value"] >= 1.1 * mv + 60:
            out["unsolicited"].append({"player_id": p["player_id"], "name": p["name"], "position": p["position"], "age": p["age"], "grade": round(p["grade"], 1),
                                       "my_value": mv, **best})
    out["unsolicited"] = sorted(out["unsolicited"], key=lambda o: -(o["value"] - o["my_value"]))[:4]
    # échanges joueur contre joueur : vos joueurs sur le marché, sinon vos plus chers
    swap_pool = [mine[pid] for pid in block] or sorted(mine.values(), key=lambda p: -p["ask"])[:4]
    out["swaps"] = swap_offers(ctx, save, [p for p in swap_pool if not p["locked"]], [str(t) for t in active])
    return out


def shop_player(save, player_id, max_offers=8):
    """
    « Shop player » : propose immédiatement un de vos joueurs à toute la ligue (en saison comme en intersaison, fenêtre d'échanges ouverte).
    Seules les équipes qui ont la place sous leur plafond pour son salaire peuvent faire une offre (picks) ou proposer un échange joueur
    contre joueur. Retourne les offres, les échanges possibles et le nombre d'équipes écartées faute de marge salariale.
    """
    win = trade_windows.window(save["phase"], int(save.get("week", 0)))
    if not win["open"]:
        return {"window": win, "error": "Trades are closed: it is impossible to offer a player now."}
    ctx = TradeContext(save)
    me = save["team"]
    mine = {p["player_id"]: p for p in ctx.roster(me)}
    p = mine.get(player_id)
    if p is None:
        raise ValueError("This player is not on your roster.")
    if p["locked"]:
        raise ValueError("This player is under contract expiration: he cannot be traded during re-signings.")
    ai_teams = [t for t in ctx.teams if t != me]
    with_room = [t for t in ai_teams if _can_afford(ctx, save, t, float(p["salary"]))]
    offers = [o for o in (offer_for_player(ctx, save, t, player_id) for t in with_room) if o]
    for o in offers:
        o["cap_room"] = round(team_cap(save, o["team"]) - ctx.payroll(o["team"]))
    offers.sort(key=lambda o: -o["value"])
    swaps = swap_offers(ctx, save, [p], with_room, limit=max_offers)
    return {"window": win, "player": {"player_id": player_id, "name": p["name"], "position": p["position"], "age": p["age"], "salary": p["salary"],
                                      "my_value": _my_value(ctx, save, player_id)},
            "offers": offers[:max_offers], "swaps": swaps, "teams_checked": len(ai_teams), "teams_without_room": len(ai_teams) - len(with_room)}


def league_block(save, limit=60):
    """
    Joueurs rendus disponibles par les équipes IA (refus de prolonger, surplus, reconstruction, plafond, blessure...), triés
    par ce qu'ils vous apporteraient. Chaque ligne indique l'équipe, son mode, les raisons et la valeur pour vous.
    """
    win = trade_windows.window(save["phase"], int(save.get("week", 0)))
    if not win["open"]:
        return {"window": win, "players": []}
    ctx = TradeContext(save)
    me = save["team"]
    my_roster, my_repl = ctx.roster(me), ctx.replacement(me)
    minimum = economy.min_salary(save["year"])
    modes = ctx.modes()
    rows = []
    for team in ctx.teams:
        if team == me:
            continue
        roster = ctx.roster(team)
        ranks = {}
        for pos in {p["position"] for p in roster}:
            for i, p in enumerate(sorted((x for x in roster if x["position"] == pos), key=lambda x: -x["grade"])):
                ranks[p["player_id"]] = i
        ratio = ctx.payroll(team) / team_cap(save, team)
        for p in roster:
            reasons = PT.block_reasons(p, ranks[p["player_id"]], modes[team]["mode"], ratio, minimum)
            if reasons:
                rows.append((team, p, reasons))
    out = []
    for team, p, reasons in rows:
        mine_view = {**p, "grade": ctx.team_eval(me).get(p["player_id"], p["scouted"])}
        gain = PT.trade_delta(my_roster, [mine_view], [], my_repl)["delta"]
        out.append({"player_id": p["player_id"], "name": p["name"], "position": p["position"], "age": p["age"], "grade": round(p["scouted"], 1),
                    "my_grade": round(float(mine_view["grade"]), 1), "flags": ctx.flags(p["player_id"]), "salary": p["salary"], "years": p["years"], "team": team,
                    "mode": modes[team]["label"], "reasons": [PT.BLOCK_REASONS[r] for r in reasons], "my_value": round(gain)})
    out.sort(key=lambda r: -r["my_value"])
    return {"window": win, "players": out[:limit], "total": len(out)}


def accept_swap(save, team, give_id, get_id):
    return execute_player_trade(save, team, [give_id], [get_id], [], [])


def set_block(save, player_id, on):
    block = [p for p in save.get("block", []) if p != player_id]
    if on:
        block.append(player_id)
    save["block"] = block[-8:]
    write_save(save)
    return {"block": save["block"]}


def accept_offer(save, team, player_id, pick_keys):
    return execute_player_trade(save, team, [player_id], [], [], list(pick_keys))


PICK_HOARD_LIMIT = PT_HOARD_LIMIT          # une équipe IA n'accepte plus de picks au-delà de 8 % du capital de picks de la ligue (moyenne : ~3 %)


def _would_hoard(ctx, team, incoming_value, limit=PICK_HOARD_LIMIT, incoming_count=0):
    """Vrai si `team` dépasserait `limit` du capital de picks de la ligue (en valeur) ou le plafond en nombre de picks en recevant `incoming_count` picks pour `incoming_value`."""
    owned, counts = _pick_stats(ctx)
    total = sum(owned.get(t, 0.0) for t in ctx.teams)
    if total > 0 and (owned.get(team, 0.0) + incoming_value) / total > limit:
        return True
    mean = sum(counts.values()) / max(1, len(counts))
    return mean > 0 and counts.get(team, 0) + incoming_count > PT_COUNT_LIMIT * mean


WEALTH_RELIEF = 0.0              # une équipe IA au-dessus de PICK_DRAIN_FROM du capital de picks valorise ses propres picks de moins en moins (jusqu'à /1,5) : elle les dépense plus volontiers
RICH_GAIN_MIN, GAIN_MIN = 50.0, 100.0         # gain minimum (valeur) d'un joueur pour qu'une équipe lui offre des picks ; plus bas pour une équipe riche


def wealth_relief(ctx, team):
    """Facteur (<= 1) appliqué à la valeur des picks que `team` cède, selon son excédent de capital par rapport à PICK_DRAIN_FROM."""
    owned, _ = _pick_stats(ctx)
    total = sum(owned.values())
    if total <= 0:
        return 1.0
    excess = owned.get(team, 0.0) / total - PICK_DRAIN_FROM
    if excess <= 0:
        return 1.0
    return 1.0 / (1.0 + WEALTH_RELIEF * min(1.0, excess / PICK_DRAIN_FROM))


PICK_DRAIN_FROM = 0.055          # une équipe IA au-dessus de cette part du capital de picks est préférée comme acheteuse (elle paie en picks) : le capital se redistribue
PICK_DRAIN_CHANCE = 0.5
RICH_COUNT, POOR_COUNT = 1.25, 0.8      # au-delà de 1,25 x la moyenne de la ligue en NOMBRE de picks, une équipe est « riche » ; sous 0,8 x, « pauvre » : elle vend ses joueurs contre des picks en priorité


def _pick_stats(ctx):
    """({équipe: valeur des picks}, {équipe: nombre de picks}) : calculé une fois par contexte (le capital ne change pas pendant sa vie ; chaque échange en crée un nouveau)."""
    cached = getattr(ctx, "_pick_stats_cache", None)
    if cached is None:
        if hasattr(ctx, "capital"):
            dc = ctx.capital
            counts = dc[dc["Year"] >= ctx.save["year"]].groupby("Owner").size().to_dict()
            owned = ctx.owned_pick_values()
            counts = {t: int(counts.get(t, 0)) for t in ctx.teams}
            owned = {t: float(owned.get(t, 0.0)) for t in ctx.teams}
        else:                                                   # contexte simplifié (tests) : on passe par les listes de picks
            lists = {t: ctx.picks(t) for t in ctx.teams}
            owned = {t: sum(p["value"] for p in lst) for t, lst in lists.items()}
            counts = {t: len(lst) for t, lst in lists.items()}
        cached = ctx._pick_stats_cache = (owned, counts)
    return cached


def _rich_teams(ctx, candidates, threshold=PICK_DRAIN_FROM):
    """Équipes parmi `candidates` dont la part du capital de picks de la ligue dépasse `threshold`, ou qui détiennent bien plus de picks que la moyenne."""
    owned, counts = _pick_stats(ctx)
    total = sum(owned.values())
    mean = sum(counts.values()) / max(1, len(counts))
    return [t for t in candidates if (total > 0 and owned.get(t, 0.0) / total > threshold) or (mean > 0 and counts.get(t, 0) > RICH_COUNT * mean)]


def _poor_teams(ctx, candidates):
    """Équipes parmi `candidates` qui détiennent nettement moins de picks que la moyenne de la ligue."""
    _, counts = _pick_stats(ctx)
    mean = sum(counts.values()) / max(1, len(counts))
    return [t for t in candidates if mean > 0 and counts.get(t, 0) < POOR_COUNT * mean]


def _position_minimum(position):
    df = _roster_minimum()
    return int(df["minimum"].to_numpy()[df["position"].to_numpy() == position][0])


AI_SWAP_CANDIDATES = 5        # joueurs les plus chers de chaque équipe étudiés


def _ai_swap(ctx, save, a, b):
    """
    Échange joueur contre joueur entre deux équipes IA : chacune juge selon son propre gain marginal (le joueur qui arrive contre celui qui part,
    par rapport au remplaçant disponible à ce poste), son mode et son GM. On retient l'échange qui satisfait le mieux les deux. None s'il n'y en a pas.
    """
    ra = sorted((p for p in ctx.roster(a) if not p["locked"]), key=lambda p: -p["ask"])[:AI_SWAP_CANDIDATES]
    rb = sorted((p for p in ctx.roster(b) if not p["locked"]), key=lambda p: -p["ask"])[:AI_SWAP_CANDIDATES]
    counts = {t: pd.Series([p["position"] for p in ctx.roster(t)]).value_counts() for t in (a, b)}
    best = None
    for p in ra:
        for q in rb:
            if p["position"] != q["position"]:
                if counts[a].get(p["position"], 0) <= _position_minimum(p["position"]) or counts[b].get(q["position"], 0) <= _position_minimum(q["position"]):
                    continue                                  # un poste ne passe jamais sous son minimum
            if not (_can_afford(ctx, save, b, p["salary"], q["salary"]) and _can_afford(ctx, save, a, q["salary"], p["salary"])):
                continue
            side_a = ctx.side(a, [q["player_id"]], [p["player_id"]])
            side_b = ctx.side(b, [p["player_id"]], [q["player_id"]])
            if not (PT.ai_accepts(side_a, ctx.trading_skill(a)) and PT.ai_accepts(side_b, ctx.trading_skill(b))):
                continue
            score = side_a["delta"] + side_b["delta"]
            if best is None or score > best[0]:
                best = (score, p, q)
    return best


# Répartition cible des échanges IA hors draft : picks contre joueur / joueur contre joueur / le reste (picks contre picks)
TRADE_MIX = {"pick_player": 0.60, "player_player": 0.15, "pick_pick": 0.25}
_KIND_STATS = {k: [1.0, 10.0] for k in TRADE_MIX}      # [réussites, tentatives] (a priori faible), pour corriger la fréquence de tirage de chaque type


def _pick_kind(rng, kinds=None):
    """Type d'échange à tenter : tirage pondéré par cible / taux de réussite, pour que les échanges CONCLUS respectent TRADE_MIX (`kinds` restreint les types)."""
    kinds = list(kinds or TRADE_MIX)
    weights = np.array([TRADE_MIX[k] / max(0.02, _KIND_STATS[k][0] / _KIND_STATS[k][1]) for k in kinds])
    return str(rng.choice(kinds, p=weights / weights.sum()))


def _ai_pick_swap(ctx, a, b):
    """Picks contre picks entre deux équipes IA (monter / descendre dans un tour, ou changer d'année) : valeurs proches, chacune doit y gagner selon son mode."""
    pa, pb = ctx.picks(a), ctx.picks(b)
    best = None
    for x in pa:
        for y in pb:
            if not (0.8 <= x["value"] / max(1.0, y["value"]) <= 1.25) or x["on_clock"] or y["on_clock"]:
                continue
            side_a = ctx.side(a, [], [], pick_in_keys=[y["key"]], pick_out_keys=[x["key"]])
            side_b = ctx.side(b, [], [], pick_in_keys=[x["key"]], pick_out_keys=[y["key"]])
            if not (PT.ai_accepts(side_a, ctx.trading_skill(a)) and PT.ai_accepts(side_b, ctx.trading_skill(b))):
                continue
            score = side_a["delta"] + side_b["delta"]
            if best is None or score > best[0]:
                best = (score, x, y)
    return best


def ai_trade_round(save, rng=None, attempts=70, max_trades=3, kinds=None):
    """
    Échanges entre équipes IA, selon TRADE_MIX : picks contre joueur (une équipe vend un joueur dont une autre a davantage besoin), joueur contre joueur,
    ou picks contre picks. Les deux camps doivent y trouver leur compte selon leur propre évaluation et leur mode (win now / reconstruction).
    Retourne la liste des échanges conclus.
    """
    rng = rng or np.random.default_rng()
    ctx = TradeContext(save)
    ctx.ai_only = True
    teams = [t for t in ctx.teams if t != save.get("team")]
    done = []
    base = {"year": save["year"], "phase": save["phase"], "week": int(save.get("week", 0))}
    for _ in range(attempts):
        if len(done) >= max_trades:
            break
        a, b = (str(x) for x in rng.choice(teams, size=2, replace=False))
        rich = _rich_teams(ctx, teams)
        if rich:
            owned, _ = _pick_stats(ctx)
            total = sum(owned.values()) or 1.0
            excess = np.array([max(0.0, owned.get(t, 0.0) / total - PICK_DRAIN_FROM) + 0.002 for t in rich])
            chance = min(0.97, PICK_DRAIN_CHANCE * 0.6 + 12.0 * float(excess.max()))        # plus le capital est haut, plus l'équipe est poussée à échanger
        if rich and rng.random() < chance:         # une équipe qui accumule les picks achète : elle les dépense
            b = str(rng.choice(rich, p=excess / excess.sum()))          # la plus riche est tirée le plus souvent
            poor = [t for t in _poor_teams(ctx, teams) if t != b]
            a = str(rng.choice(poor if poor and rng.random() < 0.6 else [t for t in teams if t != b]))          # les picks vont de préférence vers les équipes qui en manquent
        roster_a = ctx.roster(a)
        if not roster_a:
            continue
        kind = _pick_kind(rng, kinds)
        _KIND_STATS[kind][1] += 1
        entry = None
        if kind == "player_player":
            swap = _ai_swap(ctx, save, a, b)
            if swap is not None:
                _, p, q = swap
                move_assets(save, {p["player_id"]: b, q["player_id"]: a}, {})
                entry = {**base, "from": a, "to": b, "player": f"{p['name']} ⇄ {q['name']}", "position": p["position"], "picks": [], "value": 0, "kind": kind}
        elif kind == "pick_pick":
            swap = _ai_pick_swap(ctx, a, b)
            if swap is not None and not _would_hoard(ctx, a, 0.0):
                _, x, y = swap
                move_assets(save, {}, {x["key"]: b, y["key"]: a})
                entry = {**base, "from": a, "to": b, "player": "", "position": "", "picks": [x["label"], "⇄ " + y["label"]], "value": round(x["value"]), "kind": kind}
        else:
            for i in rng.choice(len(roster_a), size=min(6, len(roster_a)), replace=False):
                p = roster_a[int(i)]
                if p["locked"]:
                    continue
                pid = p["player_id"]
                if not _can_afford(ctx, save, b, p["salary"], 0.0):
                    continue
                if sum(1 for q in roster_a if q["position"] == p["position"]) <= _position_minimum(p["position"]):
                    continue                                    # le vendeur garde le minimum de joueurs à ce poste (3 RB, etc.)
                gain_b = ctx.side(b, [pid], [])["delta"]
                relief = wealth_relief(ctx, b)
                if gain_b < (RICH_GAIN_MIN if relief < 1.0 else GAIN_MIN):
                    continue
                limit = PT.payable_limit(gain_b, team_mode.pick_multiplier(ctx.modes()[b]["mode"]), ctx.trading_skill(b)) * 0.95 / relief
                accepted_a = accepted_b = False
                for shrink in (1.0, 0.7, 0.5, 0.35, 0.22):         # le meilleur lot à la limite brute peut être refusé (prime de ses propres picks, fourchette de 1ers tours) : on essaie des lots plus petits
                    best = _best_picks(ctx, b, limit * shrink)
                    if best is None:
                        break
                    keys, labels, total = best
                    accepted_b = PT.ai_accepts(ctx.side(b, [pid], [], pick_out_keys=keys), ctx.trading_skill(b))
                    accepted_a = PT.ai_accepts(ctx.side(a, [], [pid], pick_in_keys=keys), ctx.trading_skill(a))
                    if accepted_a and accepted_b:
                        break
                if not (accepted_a and accepted_b):
                    continue
                if _would_hoard(ctx, a, total, incoming_count=len(keys)):                 # le vendeur accumule déjà trop de picks : pas de dynasties de capital
                    continue
                move_assets(save, {pid: b}, {k: a for k in keys})
                entry = {**base, "from": a, "to": b, "player": p["name"], "position": p["position"], "picks": labels, "value": round(total), "kind": kind}
                break
        if entry is not None:
            _KIND_STATS[kind][0] += 1
            done.append(entry)
            try:                                              # mesure (health check) : mode de l'acheteur (équipe qui reçoit le joueur) et du vendeur
                modes = ctx.modes()
                DT.TRADE_STATS[f"buy_{modes[entry['to']]['mode']}"] += 1
                DT.TRADE_STATS[f"sell_{modes[entry['from']]['mode']}"] += 1
            except (KeyError, TypeError):
                pass
            ctx = TradeContext(save)                            # effectifs et picks ont changé
            ctx.ai_only = True
    if done:
        save.setdefault("ai_trades", []).extend(done)
        save["ai_trades"] = save["ai_trades"][-60:]
        write_save(save)
    return done


def _weekly_ai_trades(save, week):
    """Crochet de saison : avant la deadline, quelques échanges entre équipes IA par semaine."""
    if trade_windows.window("season", week)["open"]:
        rng = np.random.default_rng(zlib.crc32(f"ai-trades-{save['year']}-{week}".encode()))
        if week == trade_windows.TRADE_DEADLINE_WEEK - 1:          # dernière fenêtre : la moitié des échanges de la saison se font à la deadline (33 à 60 % dans la NFL)
            if save.get("team"):
                from Game import deadline_day
                deadline_day.prepare(save)                         # joueur humain : les échanges tombent un par un pendant le chrono de la Deadline Day
                return
            ai_trade_round(save, rng, attempts=300, max_trades=int(rng.integers(6, 11)))
        else:
            ai_trade_round(save, rng, max_trades=int(rng.integers(0, 3)))


season.WEEK_HOOKS[:] = [h for h in season.WEEK_HOOKS if getattr(h, "__name__", "") != "_weekly_ai_trades"] + [_weekly_ai_trades]
