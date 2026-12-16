"""
Tests de la séance de draft partagée (Draft/session.py) : simulation sans interface, contrats de rookies,
échanges, pénalités de poste, reprise après interruption et passage à l'année suivante.
Tout se passe dans un dossier temporaire avec une ligue synthétique.
    python -m unittest Tests.test_draft_session -v
"""
import os
import shutil
import sys
import tempfile
import unittest

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from Draft import trading as T  # noqa: E402
from Draft.session import DraftSession  # noqa: E402
from Game import economy  # noqa: E402
from Tests.test_trading import START_YEAR, TEAMS, initial_capital, make_philosophy, set_draft_year  # noqa: E402

POSITIONS = ["QB", "RB", "WR", "TE", "OL", "DL", "LB", "CB", "S", "K", "P"]


def build_league(seed=0):
    """Écrit les CSV nécessaires à une draft dans le dossier courant."""
    rng = np.random.default_rng(seed)
    for d in ("Teams", "Draft", "Rosters"):
        os.makedirs(d, exist_ok=True)
    shutil.copy(os.path.join(ROOT, "Draft", "picks_value.csv"), "Draft/picks_value.csv")
    pd.DataFrame({"Team": TEAMS, "City": TEAMS, "Conference": "AFC", "Division": "AFC East"}).to_csv("Teams/team_info.csv", sep=";", index=False)
    phil = make_philosophy(seed).reset_index()
    phil["Future_philosophy"] = "Neutral"
    phil.to_csv("Teams/draft_philosophy.csv", index=False)
    dc, order = set_draft_year(initial_capital(), START_YEAR, rng)
    dc.to_csv("Rosters/draft_capital.csv", index=False)
    order.to_csv("Draft/draft_order.csv", index=False)
    n = 320
    prospects = pd.DataFrame({"player_id": [f"R{i:04d}" for i in range(n)], "name": [f"Rookie {i}" for i in range(n)],
                              "position": rng.choice(POSITIONS, n), "grade": rng.normal(75, 5, n), "age": 22, "type": "x"})
    prospects.to_csv("Draft/all_prospects_ratings.csv", index=False)
    boards = []
    for t in TEAMS:
        b = prospects[["player_id", "name", "position", "grade"]].copy()
        b = b.rename(columns={"name": "Player", "position": "Position"})
        b["Grade"] = b["grade"] + rng.normal(0, 2, n)
        b["Potential Grade"] = b["Grade"] + 5
        b["Final Grade"] = b["Grade"] + 2
        b["Team"] = t
        boards.append(b.drop(columns="grade"))
    pd.concat(boards).to_csv("Draft/draftboards.csv", index=False)
    pd.DataFrame({"team": [0], "player": ["VET"], "contract": [3]}).to_csv("Rosters/roster_table.csv", index=False)
    pd.DataFrame({"Team": [0], "Player": ["VET"], "Offer": [5_000_000]}).to_csv("Rosters/contracts.csv", index=False)
    return prospects


def headless_save():
    return {"team": None, "year": START_YEAR, "draft": {"picks": [], "finished": False}}


class InTempLeague(unittest.TestCase):
    def setUp(self):
        self._cwd = os.getcwd()
        self.tmp = tempfile.TemporaryDirectory()
        os.chdir(self.tmp.name)
        self.prospects = build_league()

    def tearDown(self):
        os.chdir(self._cwd)
        self.tmp.cleanup()


class FullDraft(InTempLeague):
    def run_draft(self, trades=True):
        session = DraftSession(headless_save())
        session.allow_trades = trades
        session.simulate_all()
        return session

    def test_every_pick_is_made_by_a_different_prospect(self):
        s = self.run_draft()
        self.assertEqual(len(s.picks), 224)
        ids = [p["player_id"] for p in s.picks]
        self.assertEqual(len(set(ids)), 224)
        self.assertEqual([p["pick"] for p in s.picks], list(range(1, 225)))

    def test_rookies_get_the_nfl_rookie_scale_on_four_year_deals(self):
        s = self.run_draft()
        rt, ct = pd.read_csv("Rosters/roster_table.csv"), pd.read_csv("Rosters/contracts.csv")
        self.assertEqual(len(rt), 225)                                   # le vétéran + 224 rookies
        rookies = rt[rt["player"] != "VET"]
        self.assertTrue((rookies["contract"] == economy.ROOKIE_YEARS).all())
        salary = ct.set_index("Player")["Offer"]
        for p in s.picks[:40] + s.picks[-10:]:
            self.assertEqual(salary[p["player_id"]], economy.rookie_salary(p["pick"], START_YEAR))
        self.assertGreater(salary[s.picks[0]["player_id"]], salary[s.picks[-1]["player_id"]] * 8)

    def test_each_rookie_goes_to_the_team_that_owned_the_pick_after_trades(self):
        s = self.run_draft()
        teams = pd.read_csv("Teams/team_info.csv", sep=";")["Team"].tolist()
        rt = pd.read_csv("Rosters/roster_table.csv").set_index("player")["team"]
        order = pd.read_csv("Draft/draft_order.csv").set_index("Pick")["Teams"]
        for p in s.picks:
            self.assertEqual(teams[int(rt[p["player_id"]])], order[p["pick"]])
            self.assertEqual(p["team"], order[p["pick"]])

    def test_trades_happen_and_can_be_disabled(self):
        with_trades = self.run_draft(True)
        self.assertGreater(len(with_trades.draft["trades"]), 5)
        os.chdir(self._cwd)
        self.tmp.cleanup()
        self.setUp()
        without = self.run_draft(False)
        self.assertEqual(without.draft["trades"], [])
        order = pd.read_csv("Draft/draft_order.csv")
        self.assertEqual(list(order["Teams"]), list(initial_order()))

    def test_capital_rolls_over_to_the_next_year(self):
        s = self.run_draft()
        out = T.rollover_capital(s.capital, START_YEAR)
        self.assertEqual(sorted(out["Year"].unique()), [START_YEAR + 1, START_YEAR + 2, START_YEAR + 3])
        self.assertEqual(len(out), 32 * 7 * 3)
        self.assertTrue(T.pick_keys(out).is_unique)
        self.assertTrue((out["Pick"] % 1000 == 0).all())
        self.assertTrue(out["Owner"].isin(TEAMS).all())

    def test_a_team_that_just_drafted_a_position_values_it_less(self):
        s = DraftSession(headless_save())
        s.allow_trades = False
        row = s.order.iloc[0]
        team = row["Teams"]
        best = s.team_board(team).iloc[0]
        other = s.team_board("T05" if team != "T05" else "T06")
        before = s.board[(s.board["Team"] == team) & (s.board["Position"] == best["Position"])]["Final Grade"].max()
        s.make_pick(best["player_id"])
        after = s.board[(s.board["Team"] == team) & (s.board["Position"] == best["Position"])]["Final Grade"].max()
        self.assertLess(after, before)                         # il reste des joueurs à ce poste, mais moins bien notés
        self.assertNotIn(best["player_id"], set(s.board["player_id"]))
        self.assertGreater(len(other), 0)

    def test_batching_writes_the_same_files_as_pick_by_pick_writes(self):
        quick = DraftSession(headless_save())
        quick.allow_trades = False
        quick.simulate_all()
        a = (pd.read_csv("Rosters/roster_table.csv").sort_values("player").reset_index(drop=True),
             pd.read_csv("Rosters/contracts.csv").sort_values("Player").reset_index(drop=True))
        os.chdir(self._cwd)
        self.tmp.cleanup()
        self.setUp()
        slow = DraftSession(headless_save())
        slow.allow_trades = False
        while not slow.finished:
            slow.sim_step()
        b = (pd.read_csv("Rosters/roster_table.csv").sort_values("player").reset_index(drop=True),
             pd.read_csv("Rosters/contracts.csv").sort_values("Player").reset_index(drop=True))
        pd.testing.assert_frame_equal(a[0], b[0])
        pd.testing.assert_frame_equal(a[1], b[1])


def initial_order():
    return pd.read_csv("Draft/draft_order.csv")["Teams"]


class Resume(InTempLeague):
    def test_session_resumes_exactly_where_it_stopped(self):
        saved = []
        save = headless_save()
        s = DraftSession(save, persist=lambda sv: saved.append(len(sv["draft"]["picks"])))
        for _ in range(60):
            s.sim_step()
        board_before = s.board.sort_values(["Team", "player_id"]).reset_index(drop=True)
        resumed = DraftSession(save)                            # reconstruit depuis les CSV et le dict de sauvegarde
        self.assertEqual(resumed.current, 60)
        self.assertEqual(saved[-1], 60)
        board_after = resumed.board.sort_values(["Team", "player_id"]).reset_index(drop=True)
        pd.testing.assert_frame_equal(board_before[["Team", "player_id", "Final Grade"]], board_after[["Team", "player_id", "Final Grade"]])
        self.assertEqual(list(resumed.order["Teams"]), list(s.order["Teams"]))

    def test_decisions_are_reproducible(self):
        def run():
            s = DraftSession(headless_save())
            s.simulate_all()
            return [(p["pick"], p["team"], p["player_id"]) for p in s.picks], len(s.draft["trades"])
        first = run()
        os.chdir(self._cwd)
        self.tmp.cleanup()
        self.setUp()
        self.assertEqual(first, run())


class MockDraft(InTempLeague):
    def test_mock_draft_matches_the_real_picks_without_trades_and_changes_nothing(self):
        session = DraftSession(headless_save())
        session.allow_trades = False
        before = session.board.copy()
        mock = session.mock_draft(40)
        self.assertEqual(len(mock), 40)
        self.assertEqual(len({m["player_id"] for m in mock}), 40)                  # personne n'est choisi deux fois
        self.assertTrue(session.board.equals(before))                               # la draft n'est pas modifiée
        self.assertEqual([m["pick"] for m in mock], list(range(1, 41)))
        session.simulate_all()
        real = {p["pick"]: p["player_id"] for p in session.picks}
        self.assertTrue(all(real[m["pick"]] == m["player_id"] for m in mock))      # sans échange, le mock est exact

    def test_mock_draft_follows_the_draft_in_progress(self):
        session = DraftSession(headless_save())
        session.allow_trades = False
        session.sim_step()
        mock = session.mock_draft(5)
        self.assertEqual(mock[0]["pick"], 2)
        taken = {p["player_id"] for p in session.picks}
        self.assertFalse(any(m["player_id"] in taken for m in mock))


class ShopPick(InTempLeague):
    def make(self, pick_index=0):
        order = pd.read_csv("Draft/draft_order.csv")
        team = order.iloc[pick_index]["Teams"]
        save = {"team": team, "year": START_YEAR, "draft": {"picks": [], "finished": False}}
        return DraftSession(save), team, save

    def test_buyers_are_distinct_teams_and_never_the_user(self):
        s, team, _ = self.make(0)
        offers = s.shop_pick()
        self.assertTrue(0 < len(offers) <= DraftSession.SHOP_MAX_OFFERS)
        buyers = [o["buyer"] for o in offers]
        self.assertEqual(len(set(buyers)), len(buyers))
        self.assertNotIn(team, buyers)
        self.assertTrue(all(o["received"] for o in offers))
        self.assertEqual(s.draft["shop"]["selection"], 1)

    def test_accepting_an_offer_moves_the_pick_and_clears_the_shop(self):
        s, team, save = self.make(0)
        offers = s.shop_pick()
        s.accept_shop(0)
        self.assertEqual(s.order.iloc[0]["Teams"], offers[0]["buyer"])
        self.assertIsNone(s.draft["shop"])
        self.assertEqual(s.draft["trades"][-1]["buyer"], offers[0]["buyer"])

    def test_not_on_the_clock_or_trades_disabled_or_unknown_offer(self):
        s, team, save = self.make(0)
        other = DraftSession({**save, "team": "Nobody", "draft": {"picks": [], "finished": False}})
        with self.assertRaises(ValueError):
            other.shop_pick()
        s.allow_trades = False
        with self.assertRaises(ValueError):
            s.shop_pick()
        s.allow_trades = True
        s.shop_pick()
        with self.assertRaises(ValueError):
            s.accept_shop(99)

    def test_making_the_pick_discards_the_offers(self):
        s, team, _ = self.make(0)
        s.shop_pick()
        s.make_pick(s.team_board(team).iloc[0]["player_id"])
        self.assertIsNone(s.draft["shop"])
        with self.assertRaises(ValueError):
            s.accept_shop(0)


if __name__ == "__main__":
    unittest.main()
