"""
Tests des échanges de picks (Draft/trading.py) : règles de valeur, intégrité du capital de picks et dérive
à long terme (équipe qui accumule trop de capital, équipe qui fait n'importe quoi).

Lancer depuis la racine du projet :
    python -m unittest Tests.test_trading -v
Ces tests utilisent une ligue synthétique : ils ne lisent ni n'écrivent aucun CSV de partie.
"""
import os
import sys
import unittest

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from Draft import trading as T  # noqa: E402

PICKS_VALUE = pd.read_csv(os.path.join(ROOT, "Draft", "picks_value.csv"))
SLOT_VALUE = PICKS_VALUE[PICKS_VALUE["Pick"] <= 224].set_index("Pick")["Value"]
TENDENCIES = ["Heavy_Trader", "Light_Trader", "Neutral"]
DIRECTIONS = ["Trade_Down", "Trade_Up", "Neutral"]
TEAMS = [f"T{i:02d}" for i in range(32)]
START_YEAR = 2028


def make_philosophy(seed=0, tendencies=None, directions=None):
    rng = np.random.default_rng(seed)
    return pd.DataFrame({
        "Trading_tendency": tendencies or list(rng.choice(TENDENCIES, len(TEAMS))),
        "Trading_direction": directions or list(rng.choice(DIRECTIONS, len(TEAMS))),
    }, index=pd.Index(TEAMS, name="Team"))


def initial_capital(year=START_YEAR):
    rows = [(t, r, y, t, 1000 * r, 0.0) for t in TEAMS for r in range(1, 8) for y in range(year, year + 3)]
    return pd.DataFrame(rows, columns=["Team", "Round", "Year", "Owner", "Pick", "Value"])


def set_draft_year(dc, year, rng):
    """Attribue des positions à la draft de `year` (classement aléatoire) et valorise tous les picks."""
    dc = dc.copy()
    rank = list(rng.permutation(TEAMS))
    for n, (r, t) in enumerate(((r, t) for r in range(1, 8) for t in rank), start=1):
        dc.loc[(dc["Team"] == t) & (dc["Round"] == r) & (dc["Year"] == year), "Pick"] = n
    dc = T.refresh_future_values(dc, year, PICKS_VALUE)
    cur = dc["Year"] == year
    dc.loc[cur, "Value"] = dc.loc[cur, "Pick"].map(SLOT_VALUE)
    order = (dc[cur].sort_values("Pick")[["Owner", "Round", "Pick"]]
             .rename(columns={"Owner": "Teams"}).reset_index(drop=True))
    return dc, order


def run_draft(dc, year, rng, philosophy, human=None, human_accepts=True, mean_gap=1.2, gate=True):
    """
    Une draft avec échanges. `human` : équipe qui ne peut pas se faire acheter ses picks sans accord ;
    elle accepte (human_accepts=True) ou refuse toute offre. Retourne (capital de l'année suivante, journal).
    """
    dc, order = set_draft_year(dc, year, rng)
    counts, log = {}, []
    for i in range(len(order)):
        sel, rnd, owner = int(order.loc[i, "Pick"]), int(order.loc[i, "Round"]), order.loc[i, "Teams"]
        gaps = {t: float(min(6, rng.exponential(mean_gap))) for t in TEAMS}
        trade = T.find_trade(sel, rnd, owner, dc, philosophy, gaps, counts, year,
                             excluded_buyers=(human,) if human else (), rng=rng if gate else None)
        if trade and (owner != human or human_accepts):
            before_total = dc["Value"].sum()
            order, dc = T.apply_trade(order, dc, sel, owner, trade, year)
            assert abs(dc["Value"].sum() - before_total) < 1e-6
            counts[owner] = counts.get(owner, 0) + 1
            counts[trade["buyer"]] = counts.get(trade["buyer"], 0) + 1
            log.append({"year": year, "pick": sel, "seller": owner, "buyer": trade["buyer"], "n": len(trade["picks"]),
                        "bundle": trade["bundle_value"], "pick_value": trade["pick_value"],
                        "asking": trade["asking"], "willingness": trade["willingness"]})
        dc = T.consume_pick(dc, sel, year)
    dc = dc.copy()
    dc["Pick"] = 1000 * dc["Round"]
    latest = dc[dc["Year"] == dc["Year"].max()].copy()
    latest["Year"] += 1
    latest["Owner"] = latest["Team"]
    return pd.concat([dc, latest], ignore_index=True), pd.DataFrame(log), counts


def simulate(years=12, seed=0, philosophy=None, **kwargs):
    rng = np.random.default_rng(seed)
    philosophy = make_philosophy(seed) if philosophy is None else philosophy
    dc, logs, all_counts = initial_capital(), [], []
    for k in range(years):
        dc, log, counts = run_draft(dc, START_YEAR + k, rng, philosophy, **kwargs)
        logs.append(log)
        all_counts.append(counts)
        keys = T.pick_keys(dc)
        assert keys.is_unique, "a duplicate pick exists"
        assert len(dc) == 32 * 7 * 3, "the number of picks has changed"
    return dc, pd.concat(logs, ignore_index=True), all_counts, philosophy


def net_gain(log):
    """Gain (en valeur brute) cumulé de chaque équipe grâce aux échanges."""
    net = {}
    for r in log.itertuples():
        g = r.bundle - r.pick_value
        net[r.seller] = net.get(r.seller, 0) + g
        net[r.buyer] = net.get(r.buyer, 0) - g
    return pd.Series(net).reindex(TEAMS).fillna(0)


AVG_TEAM_YEAR_VALUE = SLOT_VALUE.sum() / 32      # valeur annuelle moyenne des picks d'une équipe


class PickValues(unittest.TestCase):
    def test_future_pick_does_not_gain_value_when_it_becomes_current(self):
        """Un pick futur vaut la moyenne de son tour (décotée) : pas d'arbitrage à les accumuler."""
        means = T.round_mean_values(PICKS_VALUE)
        dc = T.refresh_future_values(initial_capital(), START_YEAR, PICKS_VALUE)
        for rnd in range(1, 8):
            one_year = dc[(dc["Year"] == START_YEAR + 1) & (dc["Round"] == rnd)]["Value"].iloc[0]
            appreciation = means[rnd] / one_year       # gain quand le pick devient "courant"
            self.assertLessEqual(appreciation, 1 / T.FUTURE_DISCOUNT + 1e-9, f"tour {rnd}")
            self.assertGreaterEqual(appreciation, 1.0)

    def test_current_year_picks_keep_exact_value(self):
        dc, _ = set_draft_year(initial_capital(), START_YEAR, np.random.default_rng(0))
        cur = dc[dc["Year"] == START_YEAR]
        self.assertTrue(np.allclose(cur["Value"].values, cur["Pick"].map(SLOT_VALUE).values))


class SingleTrade(unittest.TestCase):
    def setUp(self):
        self.rng = np.random.default_rng(1)
        self.dc, self.order = set_draft_year(initial_capital(), START_YEAR, self.rng)
        self.phil = make_philosophy(1)

    def _find(self, gaps=None, **kw):
        """Cherche un échange sur chaque pick jusqu'à en trouver un."""
        for i in range(60):
            sel, rnd, owner = int(self.order.loc[i, "Pick"]), int(self.order.loc[i, "Round"]), self.order.loc[i, "Teams"]
            g = gaps or {t: float(self.rng.exponential(1.5)) for t in TEAMS}
            trade = T.find_trade(sel, rnd, owner, self.dc, self.phil, g, year=START_YEAR, **kw)
            if trade:
                return sel, owner, trade
        self.fail("no trades found on 60 picks")

    def test_trade_value_window(self):
        sel, owner, t = self._find()
        self.assertGreaterEqual(t["bundle_value"], t["asking"] - 1e-9)       # le vendeur y trouve son compte
        self.assertLessEqual(t["bundle_value"], t["willingness"] + 1e-9)      # l'acheteur ne paie pas trop

    def test_bundle_composition(self):
        sel, owner, t = self._find()
        rnd = int(self.order[self.order["Pick"] == sel]["Round"].iloc[0])
        self.assertTrue(T.min_bundle(rnd) <= len(t["picks"]) <= T.MAX_BUNDLE)
        self.assertEqual(len(set(t["picks"])), len(t["picks"]))
        for key in t["picks"]:
            y, r, team = key.split("-", 2)
            row = self.dc[(self.dc["Year"] == int(y)) & (self.dc["Round"] == int(r)) & (self.dc["Team"] == team)]
            self.assertEqual(row.iloc[0]["Owner"], t["buyer"])               # le lot appartient bien à l'acheteur
            self.assertFalse(int(y) == START_YEAR and int(row.iloc[0]["Pick"]) <= sel)   # pas de pick déjà passé

    def test_apply_trade_moves_exactly_the_right_picks(self):
        sel, owner, t = self._find()
        order2, dc2 = T.apply_trade(self.order, self.dc, sel, owner, t, START_YEAR)
        changed = dc2[dc2["Owner"] != self.dc["Owner"]]
        self.assertEqual(len(changed), len(t["picks"]) + 1)
        self.assertEqual(dc2[(dc2["Pick"] == sel) & (dc2["Year"] == START_YEAR)]["Owner"].iloc[0], t["buyer"])
        self.assertEqual(order2.loc[order2["Pick"] == sel, "Teams"].iloc[0], t["buyer"])
        # cohérence capital <-> ordre de la draft en cours
        cur = dc2[dc2["Year"] == START_YEAR].set_index("Pick")["Owner"]
        self.assertTrue((order2.set_index("Pick")["Teams"] == cur.reindex(order2["Pick"]).values).all())
        self.assertAlmostEqual(dc2["Value"].sum(), self.dc["Value"].sum())

    def test_future_picks_with_same_round_and_year_do_not_collide(self):
        """Régression : un acheteur qui détient deux picks 'tour 1 2029' (le sien + un acquis) n'en cède qu'un."""
        dc = self.dc.copy()
        other = "T05" if self.order.loc[0, "Teams"] != "T05" else "T06"
        buyer = "T01" if self.order.loc[0, "Teams"] != "T01" else "T02"
        mask = (dc["Team"] == other) & (dc["Round"] == 1) & (dc["Year"] == START_YEAR + 1)
        dc.loc[mask, "Owner"] = buyer
        own = (dc["Team"] == buyer) & (dc["Round"] == 1) & (dc["Year"] == START_YEAR + 1)
        key_own = T.pick_key(dc[own].iloc[0])
        trade = {"buyer": buyer, "picks": [key_own, T.pick_key(dc[(dc["Team"] == buyer) & (dc["Round"] == 2) & (dc["Year"] == START_YEAR + 1)].iloc[0])]}
        seller = self.order.loc[0, "Teams"]
        _, dc2 = T.apply_trade(self.order, dc, 1, seller, trade, START_YEAR)
        self.assertEqual(dc2[mask]["Owner"].iloc[0], buyer)                   # le pick acquis est resté chez l'acheteur
        self.assertEqual(dc2[own]["Owner"].iloc[0], seller)

    def test_excluded_buyer_never_buys(self):
        phil = make_philosophy(2)
        for i in range(80):
            sel, rnd, owner = int(self.order.loc[i, "Pick"]), int(self.order.loc[i, "Round"]), self.order.loc[i, "Teams"]
            gaps = {t: float(self.rng.exponential(1.5)) for t in TEAMS}
            t = T.find_trade(sel, rnd, owner, self.dc, phil, gaps, year=START_YEAR, excluded_buyers=("T03",))
            if t:
                self.assertNotEqual(t["buyer"], "T03")

    def test_a_buyer_at_the_pick_floor_never_pays_with_more_picks_than_it_receives(self):
        """Plancher dur de 14 picks : même en payant avec des picks acquis ailleurs, un acheteur proche du seuil ne descend jamais dessous."""
        dc = self.dc.copy()
        buyer = "T03"
        mine = dc.index[dc["Owner"] == buyer]
        dc.loc[mine[15:], "Owner"] = "T04"                            # il ne lui reste que 15 picks (moyenne 21 : seuil à 14)
        phil = make_philosophy(2, ["Aggressive"] * 32, ["Up"] * 32)
        floor = T.PICK_FLOOR_RATIO * len(dc) / dc["Team"].nunique()
        for i in range(120):
            sel, rnd, owner = int(self.order.loc[i, "Pick"]), int(self.order.loc[i, "Round"]), self.order.loc[i, "Teams"]
            owner = dc.loc[dc["Pick"] == sel, "Owner"].iloc[0]
            gaps = {t: 8.0 if t == buyer else 0.0 for t in TEAMS}
            t = T.find_trade(sel, rnd, owner, dc, phil, gaps, year=START_YEAR)
            if t and t["buyer"] == buyer:
                self.assertGreaterEqual(15 - (len(t["picks"]) - 1), floor - 1e-9, t)

    def test_a_buyer_never_gives_so_many_future_picks_that_it_ends_below_the_floor_after_the_next_draft(self):
        """La prochaine draft consomme la première année : il doit rester assez de picks lointains (12 sur 14) pour qu'avec l'année ajoutée l'équipe garde 14 picks."""
        dc = self.dc.copy()
        buyer = "T03"
        far = dc.index[(dc["Owner"] == buyer) & (dc["Year"] > dc["Year"].min())]
        dc.loc[far[13:], "Owner"] = "T04"                              # 13 picks lointains seulement (seuil : 12) ; il garde tous ses picks de l'année proche
        phil = make_philosophy(2, ["Aggressive"] * 32, ["Up"] * 32)
        floor = T.survivor_floor(dc)
        near = dc["Year"].min()
        for i in range(120):
            sel, rnd, owner = int(self.order.loc[i, "Pick"]), int(self.order.loc[i, "Round"]), self.order.loc[i, "Teams"]
            owner = dc.loc[dc["Pick"] == sel, "Owner"].iloc[0]
            gaps = {t: 8.0 if t == buyer else 0.0 for t in TEAMS}
            t = T.find_trade(sel, rnd, owner, dc, phil, gaps, year=START_YEAR)
            if t and t["buyer"] == buyer:
                given_far = sum(1 for k in t["picks"] if int(k.split("-")[0]) > near)
                self.assertGreaterEqual(13 - given_far, floor - 1e-9, t)

    def test_no_trade_when_everybody_values_the_pick_the_same(self):
        """Mêmes écarts de tableau et philosophies neutres : personne ne paie la prime du vendeur (tour 1 : sans tolérance)."""
        phil = make_philosophy(0, ["Neutral"] * 32, ["Neutral"] * 32)
        gaps = {t: 1.0 for t in TEAMS}
        for i in range(32):
            sel, rnd, owner = int(self.order.loc[i, "Pick"]), int(self.order.loc[i, "Round"]), self.order.loc[i, "Teams"]
            self.assertIsNone(T.find_trade(sel, rnd, owner, self.dc, phil, gaps, year=START_YEAR))

    def test_team_at_trade_limit_is_skipped(self):
        counts = {t: T.MAX_TRADES_PER_TEAM for t in TEAMS}
        for i in range(60):
            sel, rnd, owner = int(self.order.loc[i, "Pick"]), int(self.order.loc[i, "Round"]), self.order.loc[i, "Teams"]
            gaps = {t: float(self.rng.exponential(1.5)) for t in TEAMS}
            self.assertIsNone(T.find_trade(sel, rnd, owner, self.dc, self.phil, gaps, counts, START_YEAR))


class LongTermDrift(unittest.TestCase):
    """Douze drafts consécutives avec échanges : le capital doit rester réparti de façon saine."""

    @classmethod
    def setUpClass(cls):
        cls.dc, cls.log, cls.counts, cls.phil = simulate(years=12, seed=11)

    def test_trades_happen_at_a_realistic_rate(self):
        per_draft = len(self.log) / 12
        self.assertGreater(per_draft, 20)
        self.assertLess(per_draft, 60)

    def test_trade_limit_per_team_per_draft(self):
        for counts in self.counts:
            self.assertLessEqual(max(counts.values(), default=0), T.MAX_TRADES_PER_TEAM)

    def test_trades_are_zero_sum_and_fair(self):
        self.assertAlmostEqual(net_gain(self.log).sum(), 0, places=6)
        self.assertTrue((self.log["bundle"] >= self.log["asking"] - 1e-9).all())
        self.assertTrue((self.log["bundle"] <= self.log["willingness"] + 1e-9).all())
        tol = ((self.log["pick"] - 1) // 32 + 1).map(lambda r: T.ROUND_TOLERANCE[min(r, 7)])
        gain = self.log["bundle"] - self.log["pick_value"]
        self.assertTrue((gain <= self.log["pick_value"] * (0.12 + tol) + T.ABSOLUTE_SLACK).all())   # prime plafonnée
        self.assertTrue((-gain <= self.log["pick_value"] * (0.02 + tol) + T.ABSOLUTE_SLACK).all())  # le vendeur perd très peu

    def test_no_team_accumulates_capital_through_trading(self):
        """Sur 12 drafts, le gain net d'une équipe ne dépasse pas une année de picks d'une équipe moyenne."""
        gain = net_gain(self.log) / AVG_TEAM_YEAR_VALUE
        self.assertLess(gain.max(), 1.0, gain.sort_values().tail(3).to_dict())
        self.assertGreater(gain.min(), -1.0, gain.sort_values().head(3).to_dict())

    def test_future_capital_is_not_concentrated(self):
        future = self.dc[self.dc["Year"] > START_YEAR + 11]
        share = future.groupby("Owner")["Value"].sum() / future["Value"].sum()
        self.assertLess(share.max(), 0.09, share.sort_values().tail(3).to_dict())     # équitable : 3,1 %
        self.assertGreater(share.reindex(TEAMS).fillna(0).min(), 0.008)

    def test_every_pick_has_a_valid_owner(self):
        self.assertTrue(self.dc["Owner"].isin(TEAMS).all())


class TradeFrequency(unittest.TestCase):
    """
    Fréquence calée sur l'historique NFL : record de 41-43 échanges en 2023 (40 en 2019), 5,5 échanges de 1er tour par
    draft en moyenne (2016-2025), majorité des échanges le jour 3 (tours 4 à 7).
    """

    @classmethod
    def setUpClass(cls):
        rng = np.random.default_rng(21)
        cls.phil = make_philosophy(21)
        cls.years = 12
        dc, logs = initial_capital(), []
        for k in range(cls.years):
            dc, log, _ = run_draft(dc, START_YEAR + k, rng, cls.phil)
            logs.append(log)
        cls.log = pd.concat(logs, ignore_index=True)
        cls.log["round"] = (cls.log["pick"] - 1) // 32 + 1
        cls.per_round = (cls.log.groupby("round").size() / cls.years).reindex(range(1, 8)).fillna(0)

    def test_first_round_trades_match_nfl_history(self):
        self.assertGreater(self.per_round[1], 3.5, self.per_round.round(1).to_dict())
        self.assertLess(self.per_round[1], 8.5, self.per_round.round(1).to_dict())     # réel : 5,5 en moyenne

    def test_total_trades_match_modern_drafts(self):
        per_draft = len(self.log) / self.years
        self.assertGreater(per_draft, 28, per_draft)
        self.assertLess(per_draft, 45, per_draft)                                       # records : 40 (2019), 41-43 (2023)

    def test_majority_of_trades_happen_on_day_three(self):
        share = self.per_round.loc[4:].sum() / self.per_round.sum()
        self.assertGreater(share, 0.45, share)

    def test_every_round_sees_trades(self):
        self.assertGreater(self.per_round.min(), 1.5, self.per_round.round(1).to_dict())

    def test_ungated_search_is_unchanged(self):
        """Sans rng, find_trade garde son comportement déterministe (c'est le filtre qui réduit la fréquence)."""
        rng = np.random.default_rng(5)
        dc, order = set_draft_year(initial_capital(), START_YEAR, rng)
        phil = make_philosophy(5)
        gaps = {t: float(rng.exponential(1.5)) for t in TEAMS}        # des écarts différents : sinon aucun acheteur n'existe
        found = sum(1 for i in range(32) if T.find_trade(int(order.loc[i, "Pick"]), 1, order.loc[i, "Teams"], dc, phil, gaps,
                                                          year=START_YEAR))
        gated = sum(1 for i in range(32) if T.find_trade(int(order.loc[i, "Pick"]), 1, order.loc[i, "Teams"], dc, phil, gaps,
                                                          year=START_YEAR, rng=np.random.default_rng(i)))
        self.assertGreater(found, 0)
        self.assertLess(gated, found)

    def test_gate_is_reproducible_for_a_given_seed(self):
        dc, order = set_draft_year(initial_capital(), START_YEAR, np.random.default_rng(6))
        rng6 = np.random.default_rng(66)
        phil, gaps = make_philosophy(6), {t: float(rng6.exponential(1.5)) for t in TEAMS}
        for i in range(32):
            args = (int(order.loc[i, "Pick"]), 1, order.loc[i, "Teams"], dc, phil, gaps)
            a = T.find_trade(*args, year=START_YEAR, rng=np.random.default_rng(100 + i))
            b = T.find_trade(*args, year=START_YEAR, rng=np.random.default_rng(100 + i))
            self.assertEqual(a is None, b is None)

    def test_probability_depends_on_round_and_philosophy(self):
        neutral = {"Trading_tendency": "Neutral", "Trading_direction": "Neutral"}
        eager = {"Trading_tendency": "Heavy_Trader", "Trading_direction": "Trade_Down"}
        reluctant = {"Trading_tendency": "Light_Trader", "Trading_direction": "Trade_Up"}
        self.assertGreater(T.trade_probability(1, eager), T.trade_probability(1, neutral))
        self.assertGreater(T.trade_probability(1, neutral), T.trade_probability(1, reluctant))
        for rnd in range(1, 8):
            self.assertLessEqual(T.trade_probability(rnd, eager), 0.9)
            self.assertGreater(T.trade_probability(rnd, reluctant), 0)


class ReckellsTeams(unittest.TestCase):
    """Équipes qui font n'importe quoi : la logique doit borner les dégâts."""

    def test_human_accepting_every_offer_cannot_bleed_or_hoard(self):
        for seed in (3, 4, 5):
            _, log, _, _ = simulate(years=10, seed=seed, human="T00", human_accepts=True)
            self.assertNotIn("T00", set(log["buyer"]))                                   # jamais acheteur sans accord
            gain = net_gain(log)["T00"] / AVG_TEAM_YEAR_VALUE
            self.assertGreater(gain, -0.05)      # un vendeur est payé au moins le prix demandé
            self.assertLess(gain, 0.8)           # et ne peut pas non plus s'enrichir sans fin

    def test_human_refusing_everything_keeps_its_picks(self):
        dc, log, _, _ = simulate(years=6, seed=6, human="T00", human_accepts=False)
        self.assertNotIn("T00", set(log["seller"]) | set(log["buyer"]))
        own = dc[dc["Team"] == "T00"]
        self.assertTrue((own["Owner"] == "T00").all())

    def test_extreme_philosophies_do_not_diverge(self):
        """Une équipe Light_Trader/Trade_Up face à 31 Heavy_Trader/Trade_Down : elle perd, mais de façon bornée."""
        phil = make_philosophy(0, ["Heavy_Trader"] * 31 + ["Light_Trader"], ["Trade_Down"] * 31 + ["Trade_Up"])
        _, log, _, _ = simulate(years=12, seed=7, philosophy=phil)
        gain = net_gain(log) / AVG_TEAM_YEAR_VALUE
        self.assertGreater(gain.min(), -1.0, gain.sort_values().head(3).to_dict())
        self.assertLess(gain.max(), 1.0)

    def test_all_teams_same_philosophy_is_stable(self):
        for tend, direc in (("Heavy_Trader", "Trade_Up"), ("Light_Trader", "Trade_Down")):
            phil = make_philosophy(0, [tend] * 32, [direc] * 32)
            dc, log, _, _ = simulate(years=8, seed=8, philosophy=phil)
            self.assertEqual(len(dc), 672)
            gain = net_gain(log) / AVG_TEAM_YEAR_VALUE
            self.assertLess(gain.abs().max(), 1.0)


class BundleUnderLimit(unittest.TestCase):
    def test_finds_the_largest_bundle_not_above_the_limit(self):
        values = [1000, 600, 300, 150, 80, 40]
        idx, total = T.best_bundle_under(values, 760)
        self.assertLessEqual(total, 760)
        self.assertEqual(total, 750)                                   # 600 + 150 : mieux que 1 pick seul ou 300+150+80
        self.assertEqual(sorted(values[i] for i in idx), [150, 600])

    def test_never_exceeds_and_handles_edge_cases(self):
        rng = np.random.default_rng(0)
        for _ in range(200):
            v = rng.integers(1, 1500, rng.integers(0, 12))
            limit = float(rng.integers(0, 2500))
            found = T.best_bundle_under(v, limit)
            if found is not None:
                self.assertLessEqual(found[1], limit + 1e-9)
                self.assertLessEqual(len(found[0]), T.MAX_BUNDLE)
        self.assertIsNone(T.best_bundle_under([], 100))
        self.assertIsNone(T.best_bundle_under([500, 600], 100))
        self.assertIsNone(T.best_bundle_under([500], 0))


class BoardGap(unittest.TestCase):
    def test_gap_is_difference_between_two_best_prospects(self):
        board = pd.DataFrame({"Final Grade": [80, 90, 85], "Grade": [78, 88, 84]})
        self.assertAlmostEqual(T.board_gap(board), 4.0)       # 88 - 84
        self.assertEqual(T.board_gap(board.head(1)), 0.0)



class GmTradingSkill(unittest.TestCase):
    def test_tolerance_shrinks_for_sharp_gms_and_grows_for_weak_ones(self):
        self.assertAlmostEqual(T._tolerance(0.2, {"A": 50}, "A"), 0.2)
        self.assertLess(T._tolerance(0.2, {"A": 100}, "A"), 0.2)
        self.assertGreater(T._tolerance(0.2, {"A": 0}, "A"), 0.2)
        self.assertEqual(T._tolerance(0.2, None, "A"), 0.2)
        self.assertEqual(T._tolerance(0.2, {"B": 100}, "A"), 0.2)

    def test_sharp_gms_make_fewer_draft_trades_than_weak_ones(self):
        counts = {}
        for label, skill in (("sharp", 100.0), ("weak", 0.0)):
            rng = np.random.default_rng(3)
            dc, order = set_draft_year(initial_capital(), START_YEAR, rng)
            phil = make_philosophy(1)
            skills = {t: skill for t in TEAMS}
            found = 0
            for i in range(80):
                sel, rnd, owner = int(order.loc[i, "Pick"]), int(order.loc[i, "Round"]), order.loc[i, "Teams"]
                gaps = {t: 1.0 for t in TEAMS}
                found += bool(T.find_trade(sel, rnd, owner, dc, phil, gaps, year=START_YEAR, skills=skills))
            counts[label] = found
        self.assertLessEqual(counts["sharp"], counts["weak"])

if __name__ == "__main__":
    unittest.main()
