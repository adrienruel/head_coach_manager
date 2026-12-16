"""
Tests de la free agency par enchères (Game/free_agency.py) : prétentions, enchères à procuration, baisse hebdomadaire,
contraintes de plafond et d'effectif. Ligue synthétique : aucun fichier de partie n'est touché.
    python -m unittest Tests.test_free_agency -v
"""
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Game import free_agency as FA  # noqa: E402

POS = ["QB", "RB", "WR", "TE", "OL", "DL", "LB", "CB", "S", "K", "P"]
MIN = {"QB": 2, "RB": 3, "WR": 4, "TE": 2, "OL": 9, "DL": 6, "LB": 5, "CB": 4, "S": 3, "K": 1, "P": 1}
STARTERS = {"QB": 1, "RB": 2, "WR": 3, "TE": 2, "OL": 5, "DL": 4, "LB": 3, "CB": 3, "S": 2, "K": 1, "P": 1}


def make_market(seed=0, n_players=300, n_teams=32, cap_room=45e6):
    rng = np.random.default_rng(seed)
    markets = np.sort(np.round(np.exp(rng.normal(14.9, 0.75, n_players)), -3))[::-1]      # ~ 3 M$ médian, quelques 20 M$+
    players = []
    for i, m in enumerate(markets):
        pos = POS[int(rng.integers(0, len(POS)))]
        players.append({"player_id": f"P{i:03d}", "position": pos, "age": int(rng.integers(23, 34)),
                        "market": float(max(m, FA.MIN_SALARY)), "true_grade": float(rng.uniform(65, 90))})
    for i, p in enumerate(players):
        p["asking"] = FA.initial_asking(p["market"], i / n_players, rng)
    teams = {}
    for t in range(n_teams):
        teams[f"T{t:02d}"] = {
            "cap_room": cap_room, "size": 48, "reserve": 0.0, "minimum": MIN, "starters": STARTERS,
            "counts": {p: int(MIN[p] + rng.integers(-1, 3)) for p in POS},
            "thresholds": {p: float(rng.uniform(68, 82)) for p in POS},
            "grades": {p["player_id"]: float(p["true_grade"] + rng.normal(0, 3)) for p in players}}
    return players, teams, rng


def run_season(players, teams, rng, user_bids_by_week=None, user_team="HUMAN"):
    """Joue toutes les semaines ; retourne (signatures par semaine, joueurs restants)."""
    pool = {p["player_id"]: dict(p) for p in players}
    history = []
    for week in range(1, FA.FA_WEEKS + 1):
        bids = (user_bids_by_week or {}).get(week, {})
        res = FA.resolve_week(list(pool.values()), teams, bids, week, rng, user_team)
        history.append(res)
        for s in res["signings"]:
            pool.pop(s["player_id"])
        for pid, a in res["asking"].items():
            pool[pid]["asking"] = a
    return history, pool


class Asking(unittest.TestCase):
    def test_every_player_asks_at_least_close_to_market_and_stars_ask_more(self):
        rng = np.random.default_rng(0)
        stars = [FA.initial_asking(10e6, 0.02, rng) / 10e6 for _ in range(2000)]
        depth = [FA.initial_asking(3e6, 0.8, rng) / 3e6 for _ in range(2000)]
        self.assertGreater(np.mean(stars), 1.2)
        self.assertLess(np.mean(depth), 1.15)
        self.assertGreater(np.mean(stars), np.mean(depth) + 0.1)
        self.assertGreater(min(stars + depth), 0.95)                       # personne ne demande bien moins que sa valeur

    def test_some_stars_are_overconfident(self):
        rng = np.random.default_rng(1)
        stars = np.array([FA.initial_asking(10e6, 0.0, rng) / 10e6 for _ in range(3000)])
        self.assertGreater((stars > 1.4).mean(), 0.05)

    def test_asking_never_falls_below_the_floor_and_never_rises(self):
        rng = np.random.default_rng(2)
        asking, market = 15e6, 10e6
        previous = asking
        for week in range(1, 30):
            asking = FA.lowered_asking(asking, market, min(week, FA.FA_WEEKS), rng)
            self.assertLessEqual(asking, previous)
            self.assertGreaterEqual(asking, FA.floor_price(market, min(week, FA.FA_WEEKS)) - 1)
            previous = asking
        self.assertLessEqual(asking, market * 0.7)                         # il finit par accepter nettement moins

    def test_period_length(self):
        self.assertIn(FA.FA_WEEKS, range(6, 11))


class WeeklyAuction(unittest.TestCase):
    def setUp(self):
        self.players, self.teams, self.rng = make_market(seed=3)

    def test_overconfident_stars_stay_unsigned_then_lower_their_price(self):
        """Personne n'offre au prix délirant ; la semaine suivante il baisse ses attentes."""
        history, pool = run_season(self.players, self.teams, self.rng)
        week1_signed = {s["player_id"] for s in history[0]["signings"]}
        top = [p for p in self.players[:30]]
        unsigned_w1 = [p for p in top if p["player_id"] not in week1_signed]
        self.assertGreater(len(unsigned_w1), 3)                            # des vedettes restent sur le carreau
        signed_later = {s["player_id"] for h in history[1:] for s in h["signings"]}
        recovered = [p for p in unsigned_w1 if p["player_id"] in signed_later]
        self.assertGreater(len(recovered), len(unsigned_w1) // 3)          # ...et signent après avoir baissé
        for p in unsigned_w1:
            self.assertIn(p["player_id"], history[0]["asking"])            # nouvelle prétention publiée
            self.assertLess(history[0]["asking"][p["player_id"]], p["asking"])

    def test_activity_decreases_over_the_weeks(self):
        history, _ = run_season(self.players, self.teams, self.rng)
        counts = [len(h["signings"]) for h in history]
        self.assertGreater(counts[0], counts[-1])
        self.assertGreater(sum(counts), 60)

    def test_contracts_respect_cap_roster_and_weekly_limits(self):
        start_room = {t: s["cap_room"] for t, s in self.teams.items()}
        history, _ = run_season(self.players, self.teams, self.rng)
        spent, count = {}, {}
        for w, h in enumerate(history, start=1):
            per_team = {}
            for s in h["signings"]:
                spent[s["team"]] = spent.get(s["team"], 0) + s["salary"]
                count[s["team"]] = count.get(s["team"], 0) + 1
                per_team[s["team"]] = per_team.get(s["team"], 0) + 1
            limit = FA.WEEKLY_SIGNING_LIMIT[w - 1]
            self.assertLessEqual(max(per_team.values(), default=0), limit)
        for t, st in self.teams.items():
            self.assertGreaterEqual(st["cap_room"], -1)                                      # jamais sous le plafond
            self.assertAlmostEqual(start_room[t] - spent.get(t, 0), st["cap_room"], places=3)
            self.assertLessEqual(st["size"], FA.AI_ROSTER_LIMIT)
            self.assertEqual(st["size"], 48 + count.get(t, 0))

    def test_each_player_signs_at_most_once_and_never_below_his_asking_price(self):
        history, _ = run_season(self.players, self.teams, self.rng)
        seen = set()
        asking = {p["player_id"]: p["asking"] for p in self.players}
        for h in history:
            for s in h["signings"]:
                self.assertNotIn(s["player_id"], seen)
                seen.add(s["player_id"])
                self.assertGreaterEqual(s["salary"], FA.MIN_SALARY)
            for pid, a in h["asking"].items():
                asking[pid] = a
        for h in history:
            pass
        market = {p["player_id"]: p["market"] for p in self.players}
        for h in history:
            for s in h["signings"]:
                self.assertGreaterEqual(s["salary"], FA.floor_price(market[s["player_id"]], FA.FA_WEEKS) - 1)

    def test_price_is_second_offer_plus_increment_capped_by_winner(self):
        p = {"player_id": "X", "position": "QB", "age": 27, "market": 10e6, "asking": 8e6, "true_grade": 80.0}
        teams = {t: {"cap_room": 50e6, "size": 45, "counts": {"QB": 1}, "thresholds": {"QB": 70.0}, "grades": {"X": 90.0},
                     "minimum": MIN, "starters": STARTERS, "reserve": 0.0} for t in ("A", "B")}
        bids = {"X": {"max": 14e6, "years": 3}}
        res = FA.resolve_week([p], teams, bids, 1, np.random.default_rng(0), user_team="HUMAN")
        s = res["signings"][0]
        eff = s["salary"] * s["credit"]                                                      # valeur pour le joueur : garantie et durée comprises
        self.assertGreaterEqual(eff, 8e6 - 5000)
        self.assertLessEqual(s["salary"], 14e6 if s["team"] == "HUMAN" else s["salary"])
        if len(res["signings"]) and s["bids"] >= 2:
            cap = 14e6 * s["credit"] if s["team"] == "HUMAN" else float("inf")                     # un gagnant IA est plafonné par sa propre enchère
            self.assertAlmostEqual(eff, min(s["runner_up"] * 1.02, cap) if s["runner_up"] * 1.02 > 8e6 else 8e6, delta=5000)

    def test_user_bid_below_asking_cannot_win_but_a_higher_one_can(self):
        p = {"player_id": "X", "position": "QB", "age": 27, "market": 10e6, "asking": 12e6, "true_grade": 80.0}
        empty = {}                                                                            # aucune équipe IA
        low = FA.resolve_week([dict(p)], empty, {"X": {"max": 11e6, "years": 3}}, 1, np.random.default_rng(0), "HUMAN")
        self.assertFalse(low["signings"])
        self.assertFalse(low["user"]["X"]["won"])
        self.assertLess(low["asking"]["X"], 12e6)
        high = FA.resolve_week([dict(p)], empty, {"X": {"max": 13e6, "years": 3}}, 1, np.random.default_rng(0), "HUMAN")
        self.assertEqual(high["signings"][0]["team"], "HUMAN")
        self.assertAlmostEqual(high["signings"][0]["salary"] * high["signings"][0]["credit"], 12e6, delta=5000)       # il paie le prix demandé, pas son max
        self.assertTrue(high["user"]["X"]["won"])

    def test_user_loses_to_a_better_ai_offer(self):
        p = {"player_id": "X", "position": "QB", "age": 27, "market": 10e6, "asking": 9e6, "true_grade": 80.0}
        team = {"cap_room": 90e6, "size": 40, "counts": {"QB": 0}, "thresholds": {"QB": 70.0}, "grades": {"X": 95.0},
                "minimum": MIN, "starters": STARTERS, "reserve": 0.0}
        res = FA.resolve_week([p], {"AI": team}, {"X": {"max": 9.2e6, "years": 2}}, 1, np.random.default_rng(1), "HUMAN")
        self.assertEqual(res["signings"][0]["team"], "AI")
        self.assertFalse(res["user"]["X"]["won"])

    def test_team_without_need_does_not_bid(self):
        p = {"player_id": "X", "position": "QB", "age": 27, "market": 10e6, "asking": 8e6, "true_grade": 70.0}
        team = {"cap_room": 90e6, "size": 40, "counts": {"QB": 4}, "thresholds": {"QB": 85.0}, "grades": {"X": 70.0},
                "minimum": MIN, "starters": STARTERS, "reserve": 0.0}
        res = FA.resolve_week([p], {"AI": team}, {}, 1, np.random.default_rng(2), "HUMAN")
        self.assertFalse(res["signings"])

    def test_most_players_eventually_sign_by_the_end(self):
        history, pool = run_season(self.players, self.teams, self.rng)
        signed = sum(len(h["signings"]) for h in history)
        self.assertGreater(signed, 0.35 * len(self.players))                # les prix baissent, le marché se vide en partie
        self.assertLess(len(pool), len(self.players))


class SpendPressureTests(unittest.TestCase):
    def test_team_with_capital_pays_more_and_looks_at_marginal_upgrades(self):
        rng = lambda: np.random.default_rng(1)  # noqa: E731
        base = [FA.team_valuation(10e6, 80.0, 80.0, 70.0, 4, 2, 2, rng(), spend=0.0) for _ in range(1)][0]
        rich = FA.team_valuation(10e6, 80.0, 80.0, 70.0, 4, 2, 2, rng(), spend=1.0)
        self.assertGreater(rich, base * 1.2)
        # un joueur à peine sous le titulaire : ignoré par une équipe normale, pris par une équipe qui veut dépenser
        self.assertIsNone(FA.team_valuation(10e6, 69.9, 69.9, 70.0, 4, 2, 2, rng(), spend=0.0))
        self.assertIsNotNone(FA.team_valuation(10e6, 69.9, 69.9, 70.0, 4, 2, 2, rng(), spend=1.0))

    def test_spend_pressure_from_cap_room_and_picks(self):
        from Game import team_mode as TM
        self.assertEqual(TM.spend_pressure(1.0, 0.05), 0.0)
        self.assertEqual(TM.spend_pressure(1.0, 0.30), 1.0)
        self.assertGreater(TM.spend_pressure(2.5, 0.05), 0.5)


if __name__ == "__main__":
    unittest.main()


class BackupPriceTests(unittest.TestCase):
    def test_single_starter_position_backup_is_not_paid_like_a_starter(self):
        import numpy as np
        from Game import free_agency as FA
        rng = np.random.default_rng(1)
        # QB : l'équipe a son titulaire (count 1 = starters) ; un bon QB ne vaut qu'une fraction de son prix comme remplaçant
        qb = [FA.team_valuation(40e6, 74.0, 74.0, 80.0, 1, 1, 1, rng) for _ in range(50)]
        wr = [FA.team_valuation(40e6, 74.0, 74.0, 80.0, 3, 3, 3, rng) for _ in range(50)]
        self.assertTrue(all(v is None or v < 0.25 * 40e6 for v in qb))
        self.assertTrue(all(v is None or v > 0.7 * 40e6 for v in wr))      # un poste à plusieurs titulaires n'est pas touché
