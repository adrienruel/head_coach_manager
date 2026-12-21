"""Modes de jeu GM / Coach / GM + Coach (Game/modes.py) et leurs effets."""
import os
import sys
import tempfile
import unittest

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from Game import modes, season  # noqa: E402


class Modes(unittest.TestCase):
    def test_default_is_the_full_mode_and_unknown_values_fall_back(self):
        self.assertEqual(modes.mode_of({}), "gm_coach")
        self.assertEqual(modes.mode_of({"mode": "nonsense"}), "gm_coach")
        self.assertTrue(modes.controls_gm({}) and modes.controls_coach({}))

    def test_each_mode_holds_the_right_roles(self):
        self.assertEqual((modes.controls_gm({"mode": "gm"}), modes.controls_coach({"mode": "gm"})), (True, False))
        self.assertEqual((modes.controls_gm({"mode": "coach"}), modes.controls_coach({"mode": "coach"})), (False, True))
        self.assertEqual((modes.controls_gm({"mode": "gm_coach"}), modes.controls_coach({"mode": "gm_coach"})), (True, True))

    def test_listing_describes_the_modes(self):
        self.assertEqual([m["id"] for m in modes.listing()], ["gm", "coach", "gm_coach", "career"])
        self.assertTrue(all(m["detail"] for m in modes.listing()))


class GmModeDepthChart(unittest.TestCase):
    def test_gm_mode_drops_your_custom_depth_chart_but_keeps_the_others(self):
        cwd = os.getcwd()
        tmp = tempfile.TemporaryDirectory()
        os.chdir(tmp.name)
        try:
            os.makedirs("Rosters")
            pd.DataFrame({"team": ["Eagles", "Eagles", "Giants"], "position": ["QB", "WR", "QB"], "rank": [1, 1, 1], "player_id": ["a", "b", "c"]}).to_csv(
                "Rosters/depth_chart.csv", index=False)
            season._reset_user_depth({"team": "Eagles"})
            left = pd.read_csv("Rosters/depth_chart.csv")
            self.assertEqual(list(left["team"]), ["Giants"])
        finally:
            os.chdir(cwd)
            tmp.cleanup()



class RouteGuards(unittest.TestCase):
    def test_coach_mode_blocks_gm_actions_and_gm_mode_blocks_coach_actions(self):
        coach, gm_, both = ({"phase": "season", "mode": m} for m in ("coach", "gm", "gm_coach"))
        with self.assertRaises(ValueError):
            modes.check_route(coach, "/api/trade_execute")
        with self.assertRaises(ValueError):
            modes.check_route(gm_, "/api/depth_set")
        for path in ("/api/trade_execute", "/api/depth_set", "/api/week_plan", "/api/release"):
            modes.check_route(both, path)
        modes.check_route(coach, "/api/depth_set")
        modes.check_route(gm_, "/api/release")

    def test_neutral_actions_and_the_setup_screen_are_never_blocked(self):
        modes.check_route({"phase": "season", "mode": "coach"}, "/api/season_sim")
        modes.check_route({"phase": "setup", "mode": "coach"}, "/api/trade_execute")
        modes.check_route(None, "/api/trade_execute")


class GmCharacterAndRequests(unittest.TestCase):
    def test_your_gm_improves_with_experience_and_changes_prices_and_trades(self):
        from Game import gm, player_trading as PT
        save = {"mode": "gm_coach", "user_gm": gm.new_user_gm()}
        self.assertAlmostEqual(gm.user_negotiation_factor(save), 0.996, delta=0.01)
        before = dict(save["user_gm"])
        for _ in range(15):
            gm.progress_user_gm(save)
        self.assertGreater(save["user_gm"]["negotiation"], before["negotiation"])
        self.assertLessEqual(save["user_gm"]["negotiation"], gm.USER_MAX_SKILL)
        self.assertLess(gm.user_negotiation_factor(save), 0.97)                       # il obtient de meilleurs prix
        self.assertLess(PT.required_gain(100, 50, gm.user_trading_skill(save)), PT.required_gain(100, 50, 50))   # et des équipes plus conciliantes

    def test_in_coach_mode_the_ai_gm_negotiates_and_trades_for_you(self):
        from Game import gm
        save = {"mode": "coach", "user_gm": {"name": "You", "negotiation": 90, "trading": 90}}
        self.assertEqual(gm.user_negotiation_factor(save), 1.0)
        self.assertEqual(gm.user_trading_skill(save), 50.0)

    def test_requests_are_exclusive_validated_and_only_for_coach_mode(self):
        from Game import gm_requests
        import tempfile
        cwd = os.getcwd()
        tmp = tempfile.TemporaryDirectory()
        os.chdir(tmp.name)
        try:
            os.makedirs("Game")
            save = {"mode": "coach", "phase": "resign"}
            gm_requests.set_request(save, "keep", "P1")
            gm_requests.set_request(save, "let_go", "P1")
            self.assertEqual(gm_requests.requests_of(save)["keep"], [])               # on ne peut pas à la fois garder et laisser partir
            self.assertEqual(gm_requests.requests_of(save)["let_go"], ["P1"])
            gm_requests.set_request(save, "let_go", "P1", on=False)
            self.assertEqual(gm_requests.requests_of(save)["let_go"], [])
            with self.assertRaises(ValueError):
                gm_requests.set_request(save, "draft_positions", "XX")
            with self.assertRaises(ValueError):
                gm_requests.set_request({"mode": "gm_coach"}, "keep", "P1")
        finally:
            os.chdir(cwd)
            tmp.cleanup()

    def test_requested_positions_get_a_bonus_on_your_draft_board_only(self):
        from Game import gm_requests
        board = pd.DataFrame({"Team": ["A", "A", "B"], "Position": ["QB", "WR", "QB"], "Final Grade": [60.0, 60.0, 60.0]})
        out = gm_requests.prioritize_board(board, "A", ["QB"])
        self.assertEqual(list(out["Final Grade"]), [66.0, 60.0, 60.0])
        self.assertEqual(list(board["Final Grade"]), [60.0, 60.0, 60.0])             # l'original n'est pas modifié

class GmModeCoachOnly(unittest.TestCase):
    def test_gm_mode_cannot_touch_coach_actions_even_by_direct_call(self):
        gm = {"phase": "season", "mode": "gm", "team": "X"}
        both = {"phase": "season", "mode": "gm_coach", "team": "X"}
        for path in ("/api/depth_set", "/api/depth_youth", "/api/st_depth_set", "/api/defense_camp_run", "/api/team_speech", "/api/press_answer", "/api/week_plan", "/api/training_camp_run"):
            with self.assertRaises(ValueError, msg=path):
                modes.check_route(gm, path)
            modes.check_route(both, path)                        # GM + Coach : rien n'est bloqué

    def test_coach_mode_cannot_touch_gm_actions(self):
        coach = {"phase": "season", "mode": "coach", "team": "X"}
        for path in ("/api/fa_sign", "/api/trade_execute", "/api/draft_pick", "/api/shop_player", "/api/prospect_watch", "/api/extend"):
            with self.assertRaises(ValueError, msg=path):
                modes.check_route(coach, path)
        modes.check_route(coach, "/api/depth_set")

    def test_gm_mode_keeps_its_own_actions(self):
        modes.check_route({"phase": "season", "mode": "gm", "team": "X"}, "/api/fa_sign")


if __name__ == "__main__":
    unittest.main()


class NewWriteRoutes(unittest.TestCase):
    """Les routes d'entraînement et de réglages ajoutées avec le calendrier jour par jour relèvent du coach comme les autres."""
    ROUTES = ("/api/day_next", "/api/day_skip_to", "/api/sit_practice", "/api/nh_practice", "/api/team_settings", "/api/season_start_shift")

    def test_the_ai_coach_keeps_them_in_gm_mode(self):
        for path in self.ROUTES:
            with self.assertRaises(ValueError, msg=path):
                modes.check_route({"phase": "season", "mode": "gm", "team": "Patriots"}, path, {})

    def test_the_coach_can_use_them(self):
        for path in self.ROUTES:
            modes.check_route({"phase": "season", "mode": "coach", "team": "Patriots"}, path, {})

    def test_each_one_has_a_career_power(self):
        from Game import oc_career
        for path in self.ROUTES:
            self.assertIn(path, oc_career.ROUTE_POWERS, path)
