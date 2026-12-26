"""
Séance de draft : sélections, échanges de picks et chrono, partagés par le jeu (Game/) et la simulation sans interface
(Draft/draft.py). Toutes les décisions de l'IA (tableaux, échanges) passent par ici : une seule implémentation.
"""
from Players.spread import K as SPREAD_K
import os
import zlib
from contextlib import contextmanager

import numpy as np
import pandas as pd
from Players.add_fullbacks import roster_minimum as _roster_minimum      # ce fichier lu avec la ligne FB, même s'il date d'avant le poste

from Draft import clock, trading
from Game import economy


class DraftSession:
    """
    État d'une draft, reconstruit depuis `save["draft"]` (picks effectués, échanges, chrono) et les CSV
    (ordre de sélection, capital de picks, tableaux de draft, prospects).

    Sert à la fois au jeu (une équipe humaine : `save["team"]`, sauvegarde via `persist`) et à la simulation sans
    interface (`save["team"] = None` : toutes les équipes sont gérées par l'IA, `persist` absent).
    """

    def __init__(self, save, persist=None):
        self.trading = trading
        self.clock = clock
        self.save = save
        self.persist_save = persist
        self.draft = save["draft"]
        self.initial = bool(self.draft.get("initial"))               # draft initiale (Game/initial_league.py) : 53 tours, contrats de barème, chrono court
        self.allow_trades = not self.draft.get("no_trades")           # False : aucune équipe n'échange de picks
        self.teams = pd.read_csv("Teams/team_info.csv", sep=";")["Team"].tolist()
        order = pd.read_csv("Draft/draft_order.csv")
        self.order = order[["Teams", "Round", "Pick"]].reset_index(drop=True)
        self.capital = pd.read_csv("Rosters/draft_capital.csv")
        self.philosophy = pd.read_csv("Teams/draft_philosophy.csv").set_index("Team")
        self.board = pd.read_csv("Draft/draftboards.csv")
        pool = "Draft/all_prospects_ratings.csv"
        if self.initial and self.draft.get("finished") and not os.path.exists(pool):
            pool = "Players/all_players_ratings.csv"                  # draft initiale terminée : le vivier était la ligue entière (son bilan reste consultable)
        self.prospects = pd.read_csv(pool)
        self._prospects_by_id = self.prospects.set_index("player_id")
        self.picks = self.draft["picks"]
        self.trade_counts = self.draft.setdefault("trade_counts", {})
        try:
            from Game import gm
            self.skills = gm.trading_skills()                         # talent des GM en échanges : marges de négociation des équipes
        except Exception:  # noqa: BLE001 - sans fichier de GM, toutes les équipes ont la même marge
            self.skills = {}
        self.draft.setdefault("trades", [])
        taken = {p["player_id"] for p in self.picks}
        self.board = self.board[~self.board["player_id"].isin(taken)]
        self._apply_user_requests()
        self._replay_penalties()
        self._apply_character_penalties()
        self._new_contracts = []                      # (équipe, joueur, années, salaire) en attente d'écriture
        self._batching = False

    def _apply_user_requests(self):
        """Mode Coach : les postes que vous avez demandés à votre GM IA sont privilégiés sur le tableau de votre équipe."""
        try:
            from Game import gm_requests, modes
            if self.save.get("team") and not modes.controls_gm(self.save):
                wanted = gm_requests.requests_of(self.save)["draft_positions"]
                self.board = gm_requests.prioritize_board(self.board, self.save["team"], wanted)
        except Exception:  # noqa: BLE001 - sans demande ou hors jeu (simulation sans interface) : rien à faire
            pass

    def _replay_penalties(self):
        """Réapplique d'un coup les pénalités de poste des picks déjà faits (un seul passage sur le tableau)."""
        penalty = {}
        for p in self.picks:
            key = (p["team"], p["position"])
            penalty[key] = penalty.get(key, 0.0) + SPREAD_K * 3 / p["round"]
        if penalty:
            self.board["Final Grade"] = self.board["Final Grade"] - [
                penalty.get(k, 0.0) for k in zip(self.board["Team"], self.board["Position"])]

    def _apply_character_penalties(self):
        """
        Malus d'évaluation des prospects à problèmes (blessures et incidents du dossier universitaire, + niveau caché si l'équipe l'a découvert),
        selon la philosophie du GM de chaque équipe (Game/conduct.py : Trouble_Averse / Neutral / Troublemaker_Risk_Taker). Les équipes que vous
        dirigez ne sont pas touchées : à vous de décider.
        """
        try:
            from Game import conduct, modes
            year = self.save.get("year", 0) + (1 if self.save.get("phase") in ("preseason", "season", "season_done") else 0)
            mine = self.save.get("team") if modes.controls_gm(self.save) else None
            dur = self.prospects.set_index("player_id")["durability"].to_dict() if "durability" in self.prospects.columns else {}
            records = {pid: conduct.college_record(pid, year, dur.get(pid, 70.0)) for pid in self.prospects["player_id"]}
            levels = {pid: conduct.character_level(pid) for pid in records}
            stances = {t: conduct.team_stance(t) for t in self.teams}
            adjust = []
            for team, pid in zip(self.board["Team"], self.board["player_id"]):
                if team == mine or pid not in records:
                    adjust.append(0.0)
                    continue
                adjust.append(conduct.draft_penalty(stances[team], records[pid], conduct.ai_knows_level(team, pid, year) if levels[pid] else 0))
            self.board["Final Grade"] = self.board["Final Grade"] - adjust
        except Exception:  # noqa: BLE001 - jamais de blocage de la draft pour un malus de confort
            import traceback
            traceback.print_exc()

    @contextmanager
    def batch(self):
        """Regroupe les écritures de fichiers : une seule à la sortie au lieu d'une par pick (simulation rapide)."""
        self._batching = True
        try:
            yield self
        finally:
            self._batching = False
            self._flush()

    # --- état
    @property
    def current(self):
        return len(self.picks)

    @property
    def finished(self):
        return self.current >= len(self.order)

    @property
    def year(self):
        return self.save["year"]

    def _penalize(self, team, position, rnd):
        """Une équipe qui vient de drafter un poste valorise moins ce poste (comme dans Draft/draft.py)."""
        mask = (self.board["Team"] == team) & (self.board["Position"] == position)
        self.board.loc[mask, "Final Grade"] -= SPREAD_K * 3 / rnd

    def team_board(self, team):
        return self.board[self.board["Team"] == team].sort_values("Final Grade", ascending=False)

    def staff_pick(self, team):
        """Le joueur que le staff de l'équipe choisit : le premier de son tableau ; à la draft initiale, parmi les postes que son effectif permet encore."""
        board = self.team_board(team)
        if self.initial:
            allowed = self._open_positions(team)
            fits = board[board["Position"].isin(allowed)]
            board = fits if len(fits) else board
        return board.iloc[0]["player_id"]

    def _open_positions(self, team):
        """
        Draft initiale : une équipe construit 53 joueurs de zéro. Elle ne prend plus un poste au maximum ; quand il lui reste juste assez de tours, elle comble ses
        minimums ; et elle laisse aux autres les postes rares (sinon des équipes finissaient avec 2 linebackers et sans botteur, sans agent libre pour les dépanner).
        """
        if not hasattr(self, "_limits"):
            self._limits = _roster_minimum().set_index("position")
            self._have = {t: {} for t in self.teams}
            self._counted = 0
        for p in self.picks[self._counted:]:
            self._have[p["team"]][p["position"]] = self._have[p["team"]].get(p["position"], 0) + 1
        self._counted = len(self.picks)
        low, high = self._limits["minimum"].astype(int), self._limits["maximum_active"].astype(int)
        have = self._have[team]
        lack = {p: max(0, low[p] - have.get(p, 0)) for p in low.index}
        left = int((self.order["Teams"].iloc[self.current:] == team).sum())
        must = [p for p, k in lack.items() if k]
        if must and sum(lack.values()) >= left:
            return must
        pool = self._prospects_by_id["position"].value_counts().to_dict()
        for h in self._have.values():
            for p, k in h.items():
                pool[p] = pool.get(p, 0) - k
        wanted = {p: sum(max(0, low[p] - h.get(p, 0)) for t, h in self._have.items() if t != team) for p in low.index}
        return [p for p in low.index if have.get(p, 0) < high[p] and (lack[p] or pool.get(p, 0) > wanted[p])]

    def mock_draft(self, n=32):
        """
        Mock draft : qui chaque équipe choisirait aux `n` prochains picks selon son propre tableau (sans échange), en tenant compte
        des joueurs déjà pris et du poste que l'équipe vient de renforcer. N'altère pas la draft. Liste de dicts.
        """
        board = self.board.copy()
        names = self._prospects_by_id["name"].to_dict()
        positions = self._prospects_by_id["position"].to_dict()
        out = []
        for i in range(self.current, min(len(self.order), self.current + int(n))):
            row = self.order.iloc[i]
            team, rnd = row["Teams"], int(row["Round"])
            mine = board[board["Team"] == team].sort_values("Final Grade", ascending=False)
            if mine.empty:
                break
            pick = mine.iloc[0]
            pid = pick["player_id"]
            out.append({"pick": int(row["Pick"]), "round": rnd, "team": team, "player_id": pid, "name": names.get(pid, pid),
                        "position": positions.get(pid, pick["Position"]), "grade": round(float(self._prospects_by_id.loc[pid, "grade"]), 1)})
            board = board[board["player_id"] != pid]
            mask = (board["Team"] == team) & (board["Position"] == pick["Position"])
            board.loc[mask, "Final Grade"] -= SPREAD_K * 3 / rnd
        return out

    def _gaps(self):
        return self.trading.board_gaps(self.board)

    def _flush(self):
        """Écrit contrats de rookies en attente, ordre de sélection, capital de picks et (si présente) la sauvegarde."""
        if self._new_contracts:
            rt = pd.read_csv("Rosters/roster_table.csv")
            ct = pd.read_csv("Rosters/contracts.csv")
            rows = self._new_contracts
            rt = pd.concat([rt, pd.DataFrame([[t, p, y] for t, p, y, _ in rows], columns=rt.columns)], ignore_index=True)
            ct = pd.concat([ct, pd.DataFrame([[t, p, int(s)] for t, p, _, s in rows], columns=ct.columns)], ignore_index=True)
            rt.to_csv("Rosters/roster_table.csv", index=False)
            ct.to_csv("Rosters/contracts.csv", index=False)
            self._new_contracts = []
        self.order.to_csv("Draft/draft_order.csv", index=False)
        self.capital.to_csv("Rosters/draft_capital.csv", index=False)
        if self.persist_save is not None:
            self.persist_save(self.save)

    def _persist(self):
        if not self._batching:
            self._flush()

    def _initial_ask(self):
        """Draft initiale : chaque joueur signe à 80 % de son salaire de marché (calculé une fois) : les premiers choisis restent sous le plafond."""
        if getattr(self, "_ask_cache", None) is None:
            from Game.core import market
            self._ask_cache = {k: int(0.8 * v) for k, v in market(self.save, pd.read_csv("Players/all_players_ratings.csv")).items()}
        return self._ask_cache

    # --- sélections
    def make_pick(self, player_id, auto=False):
        row = self.order.iloc[self.current]
        team, rnd, pick = row["Teams"], int(row["Round"]), int(row["Pick"])
        ti = self.teams.index(team)
        info = self._prospects_by_id.loc[player_id]
        self.picks.append({"pick": pick, "round": rnd, "team": team, "player_id": player_id, "name": info["name"],
                           "position": info["position"], "auto": bool(auto)})
        self.board = self.board[self.board["player_id"] != player_id]
        self._penalize(team, info["position"], rnd)
        years = 1 + zlib.crc32(str(player_id).encode()) % 4 if self.initial else economy.ROOKIE_YEARS
        self._new_contracts.append((ti, player_id, years, self._initial_ask().get(player_id, economy.rookie_salary(pick, self.year)) if self.initial else economy.rookie_salary(pick, self.year)))
        own = self.capital[(self.capital["Year"] == self.year) & (self.capital["Pick"] == pick)]                 # pick d'origine : les souvenirs jugent les échanges avec le recul
        if len(own):
            self.draft.setdefault("origins", {})[player_id] = self.trading.pick_key(own.iloc[0])
        self.capital = self.trading.consume_pick(self.capital, pick, self.year)
        if self.draft.get("offer") or self.draft.get("proposal"):
            self._note_answer(False)                    # offre ignorée = refus : on se fait plus discret
        self.draft["offer"] = None
        self.draft["proposal"] = None
        self.draft["shop"] = None
        self.draft["clock"] = None
        self._persist()
        if self.persist_save is not None and not self.initial:         # partie réelle (pas la simulation sans interface) : commentaire en direct
            from Game import news
            news.on_pick(self.save, self.picks[-1])

    # --- échanges
    def _describe(self, keys):
        out = []
        for k in keys:
            y, r, t = k.split("-", 2)
            row = self.capital[(self.capital["Year"] == int(y)) & (self.capital["Round"] == int(r)) & (self.capital["Team"] == t)]
            label = f"{y} round {r} ({t})"
            if not row.empty and int(row.iloc[0]["Year"]) == self.year:
                label = f"pick #{int(row.iloc[0]['Pick'])} ({y}, round {r})"
            out.append(label)
        return out

    def _find_offer(self):
        """Meilleure offre d'une équipe IA pour le pick en cours (l'utilisateur ne peut pas être acheteur ici)."""
        if not self.allow_trades:
            return None
        row = self.order.iloc[self.current]
        return self.trading.find_trade(int(row["Pick"]), int(row["Round"]), row["Teams"], self.capital,
                                       self.philosophy, self._gaps(), self.trade_counts, self.year,
                                       excluded_buyers=(self.save["team"],), rng=self._rng("gate"), skills=self.skills)

    SHOP_MAX_OFFERS = 3

    def shop_pick(self):
        """Vous cherchez des acheteurs pour votre pick (bouton « Shop this pick ») : jusqu'à SHOP_MAX_OFFERS offres d'équipes différentes, tout de suite,
        sans attendre les rappels du chrono. Seul le pick en cours est concerné ; aucune offre n'est conclue sans votre accord."""
        row = self.order.iloc[self.current]
        if self.finished or row["Teams"] != self.save["team"]:
            raise ValueError("Your pick must be on the clock to look for buyers.")
        if not self.allow_trades:
            raise ValueError("No team is trading picks in this draft.")
        if self.draft.get("offer"):
            raise ValueError("Respond to the pending trade offer first.")
        sel, rnd = int(row["Pick"]), int(row["Round"])
        excluded, offers = [self.save["team"]], []
        for _ in range(self.SHOP_MAX_OFFERS):
            offer = self.trading.find_trade(sel, rnd, row["Teams"], self.capital, self.philosophy, self._gaps(), self.trade_counts, self.year,
                                            excluded_buyers=tuple(excluded), rng=None, skills=self.skills)
            if offer is None:
                break
            offers.append({**offer, "selection": sel, "received": self._describe(offer["picks"])})
            excluded.append(offer["buyer"])
        self.draft["shop"] = {"selection": sel, "offers": offers}
        self._persist()
        return offers

    def accept_shop(self, index):
        """Accepte l'une des offres trouvées par shop_pick : même effet que d'accepter une offre reçue."""
        shop = self.draft.get("shop")
        row = self.order.iloc[self.current]
        if not shop or int(shop["selection"]) != int(row["Pick"]) or row["Teams"] != self.save["team"]:
            raise ValueError("These offers are no longer valid.")
        try:
            offer = shop["offers"][int(index)]
        except (IndexError, ValueError, TypeError):
            raise ValueError("Unknown offer.") from None
        self.draft["offer"] = offer
        if not self.draft.get("clock"):
            self._ensure_clock()                                   # le chrono du pick existe en partie normale ; ici on le crée au besoin
        self.respond_to_offer(True)

    def _execute(self, offer, seller):
        row = self.order.iloc[self.current]
        selection = int(row["Pick"])
        record = {"pick": selection, "round": int(row["Round"]), "seller": seller, "buyer": offer["buyer"],
                  "received": self._describe(offer["picks"]), "bundle_value": round(offer["bundle_value"]),
                  "pick_value": round(offer["pick_value"])}
        self.order, self.capital = self.trading.apply_trade(self.order, self.capital, selection, seller, offer, self.year)
        for t in (seller, offer["buyer"]):
            self.trade_counts[t] = self.trade_counts.get(t, 0) + 1
        self.draft["trades"].append(record)
        self.draft["offer"] = None
        self.draft["proposal"] = None
        self.draft["shop"] = None
        self._persist()
        return record

    # --- chrono
    def _prompts(self):
        """Suivi anti-spam des offres adressées à l'utilisateur."""
        return self.draft.setdefault("prompts", {"count": 0, "declines": 0, "last_team": None, "last_pick_idx": -999})

    def _note_prompt(self, team):
        p = self._prompts()
        p.update(count=p["count"] + 1, last_team=team, last_pick_idx=self.current)

    def _note_answer(self, accepted):
        p = self._prompts()
        p["declines"] = 0 if accepted else p["declines"] + 1

    def _rng(self, salt=""):
        row = self.order.iloc[self.current]
        return np.random.default_rng(zlib.crc32(f"{self.year}-{int(row['Pick'])}-{salt}".encode()))

    def _ensure_clock(self):
        row = self.order.iloc[self.current]
        sel = int(row["Pick"])
        c = self.draft.get("clock")
        if c and c["selection"] == sel:
            return c
        user_turn = row["Teams"] == self.save["team"]
        c = {"selection": sel, "elapsed": 0.0, "fired": [],
             "events": self.clock.schedule(self._rng(), int(row["Round"]), user_turn, self._prompts()["declines"], limit=1.5 if self.initial else None)}
        self.draft["clock"] = c
        return c

    def tick(self, game_minutes):
        """Fait avancer le chrono ; déclenche les événements (échanges, sélections IA, fin du temps)."""
        dt = float(game_minutes)
        while dt > 1e-9 and not self.finished:
            c = self._ensure_clock()
            nxt = self.clock.next_event(c["events"], c["fired"], c["elapsed"])
            if nxt is None or c["elapsed"] + dt < nxt[1]:
                c["elapsed"] += dt
                break
            name, t = nxt
            dt -= t - c["elapsed"]
            c["elapsed"] = t
            c["fired"].append(name)
            self._fire(name)
        self._persist()

    def _fire(self, name):
        user = self.save["team"]
        row = self.order.iloc[self.current]
        owner, sel, rnd = row["Teams"], int(row["Pick"]), int(row["Round"])
        c = self.draft["clock"]
        pending = bool(self.draft.get("offer") or self.draft.get("proposal"))
        if name == "proposal" and owner != user and self.allow_trades:
            if self.draft.get("proposal_declined") == sel or \
                    not self.clock.prompt_allowed(self._prompts(), self.current, "proposal", pending):
                return
            prop = self.trading.find_proposal(sel, rnd, owner, user, self.capital, self.philosophy, self._gaps(),
                                              self.trade_counts, self.year)
            if prop and owner != self._prompts().get("last_team"):
                has_ai_buyer = self._find_offer() is not None
                prop.update(selection=sel, round=rnd, received=self._describe(prop["picks"]),
                            expires=c["events"]["trade"] if has_ai_buyer else c["events"]["pick"])
                self.draft["proposal"] = prop
                self._note_prompt(owner)
        elif name == "trade" and owner != user:
            offer = self._find_offer()
            if offer is not None:
                self._execute(offer, owner)          # le pick change de main, le chrono continue
        elif name == "pick":
            self.make_pick(self.staff_pick(self.order.iloc[self.current]["Teams"]))
        elif name in ("offer", "offer2") and owner == user:
            if not self.clock.prompt_allowed(self._prompts(), self.current, "offer", pending):
                return
            offer = self._find_offer()
            if offer is not None and offer["buyer"] != self._prompts().get("last_team"):
                self.draft["offer"] = {**offer, "selection": sel, "received": self._describe(offer["picks"])}
                self._note_prompt(offer["buyer"])
        elif name == "deadline" and owner == user:
            self.make_pick(self.staff_pick(user), auto=True)

    def skip_to_user(self):
        """Fait jouer les équipes IA (échanges inclus) sans chrono jusqu'à votre prochain pick."""
        while not self.finished:
            row = self.order.iloc[self.current]
            if row["Teams"] == self.save["team"]:
                self._ensure_clock()
                self._persist()
                return
            offer = self._find_offer()
            if offer is not None:
                self._execute(offer, row["Teams"])
            self.make_pick(self.staff_pick(self.order.iloc[self.current]["Teams"]))

    def sim_step(self):
        """Résout le pick en cours (échange éventuel puis sélection). Le staff choisit pour vous si c'est votre tour."""
        row = self.order.iloc[self.current]
        if row["Teams"] != self.save["team"]:
            offer = self._find_offer()
            if offer is not None:
                self._execute(offer, row["Teams"])
        team = self.order.iloc[self.current]["Teams"]
        self.draft["offer"] = None
        self.draft["proposal"] = None
        self.make_pick(self.staff_pick(team), auto=(team == self.save["team"]))

    def sim_until(self, stop):
        """
        Fait avancer la draft tant que `stop(current_index)` est faux. S'arrête toujours avant VOTRE pick (vous devez
        choisir) sauf s'il s'agit du premier pick traité. Retourne le nombre de picks simulés.
        """
        done = 0
        while not self.finished and not stop(self.current):
            if self.order.iloc[self.current]["Teams"] == self.save["team"]:
                break
            self.sim_step()
            done += 1
        if not self.finished:
            self._ensure_clock()
            self._persist()
        return done

    # --- réponses de l'utilisateur
    def respond_to_offer(self, accept):
        """Offre d'une équipe IA pour VOTRE pick."""
        offer = self.draft.get("offer")
        if not offer:
            raise ValueError("No offers pending.")
        self._note_answer(bool(accept))
        if accept:
            self._execute(offer, self.save["team"])
            c = self.draft["clock"]
            limit = c["events"]["limit"]
            c["events"] = {"limit": limit, "pick": min(limit, c["elapsed"] + float(self._rng("after").uniform(0.3, max(0.31, limit - c["elapsed"] - 0.1))))}
            c["fired"] = []
        else:
            self.draft["offer"] = None
        self._persist()

    def respond_to_proposal(self, accept):
        """Proposition d'une équipe IA : son pick contre un lot de VOS picks."""
        prop = self.draft.get("proposal")
        if not prop:
            raise ValueError("No offers pending.")
        row = self.order.iloc[self.current]
        if int(row["Pick"]) != prop["selection"]:
            self.draft["proposal"] = None
            raise ValueError("This proposal has expired.")
        c = self.draft["clock"]
        self._note_answer(bool(accept))
        if accept:
            if c["elapsed"] > prop["expires"] + 1e-9:
                self.draft["proposal"] = None
                raise ValueError("This proposal has expired.")
            seller = row["Teams"]
            self._execute(prop, seller)
            limit = c["events"]["limit"]
            c["events"] = {"limit": limit, "deadline": limit}     # c'est maintenant à vous : le temps restant est le vôtre
            c["fired"] = []
        else:
            self.draft["proposal"] = None
            self.draft["proposal_declined"] = int(row["Pick"])
        self._persist()

    def recap(self):
        """Résultat de la draft (une ligne par pick) : picks, équipes, joueurs, postes."""
        return pd.DataFrame(self.picks)

    def simulate_all(self, narrate=None):
        """Fait jouer toute la draft par l'IA (échanges inclus). `narrate(pick_dict)` est appelé après chaque sélection."""
        with self.batch():
            while not self.finished:
                self.sim_step()
                if narrate:
                    narrate(self.picks[-1])
