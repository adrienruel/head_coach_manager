import unittest
from unittest import mock

import numpy as np

from Game import modes, oc_career as C


def save_at(level="oc1", rep=30.0, **extra):
    st = C.new_state("Coach Test", "Bears", 2026)
    st.update(level=level, reputation=rep, **extra)
    return {"mode": "career", "phase": "season", "team": "Bears", "team_index": 3, "year": 2026, "career_mode": st}


class Character(unittest.TestCase):
    def test_creation_validates_and_uses_the_scheme(self):
        coach = C.new_character("A. Coach", 38, "Air Coryell", {"play_calling": 15, "teaching": 9}, np.random.default_rng(0))
        self.assertEqual((coach["play_calling"], coach["teaching"], coach["discipline"]), (65, 59, C.CHARACTER_BASE))
        self.assertEqual(coach["pass_depth"], 88.0)
        self.assertEqual(coach["coach_id"], C.USER_COACH_ID)
        for bad in (dict(name="", age=38, scheme="Air Coryell"), dict(name="X", age=20, scheme="Air Coryell"), dict(name="X", age=38, scheme="Cover 3")):
            with self.assertRaises(ValueError):
                C.new_character(**bad)
        with self.assertRaises(ValueError):
            C.new_character("X", 38, "Air Coryell", {"play_calling": C.CHARACTER_POINTS + 1})


class Powers(unittest.TestCase):
    def test_each_level_adds_powers_and_hc_gets_the_coach_role(self):
        sets = [C.powers_of(save_at(l)) for l in ("oc1", "oc2", "oc3", "hc", "hcgm")]
        for a, b in zip(sets, sets[1:]):
            self.assertTrue(a < b)
        self.assertFalse(C.controls_coach(save_at("oc3")))
        self.assertTrue(C.controls_coach(save_at("hc")) and not C.controls_gm(save_at("hc")))
        self.assertTrue(C.controls_gm(save_at("hcgm")))

    def test_oc_routes_are_limited_to_the_offense(self):
        s = save_at("oc1")
        self.assertTrue(C.route_allowed(s, "/api/depth_set", {"position": "WR"})[0])
        self.assertFalse(C.route_allowed(s, "/api/depth_set", {"position": "DL"})[0])
        self.assertFalse(C.route_allowed(s, "/api/staff_hire", {"role": "QB"})[0])            # pas encore le pouvoir
        self.assertTrue(C.route_allowed(save_at("oc2"), "/api/staff_hire", {"role": "QB"})[0])
        self.assertFalse(C.route_allowed(save_at("oc2"), "/api/staff_hire", {"role": "DC"})[0])
        self.assertTrue(C.route_allowed(save_at("hc"), "/api/depth_set", {"position": "DL"})[0])
        self.assertFalse(C.route_allowed(s, "/api/captains_set")[0])

    def test_modes_gate_routes_in_career(self):
        s = save_at("oc1")
        modes.check_route(s, "/api/depth_set", {"position": "QB"})
        with self.assertRaises(ValueError):
            modes.check_route(s, "/api/depth_set", {"position": "CB"})
        with self.assertRaises(ValueError):
            modes.check_route(s, "/api/fa_sign", {})                                         # GM : géré par l'IA
        modes.check_route(save_at("hcgm"), "/api/fa_sign", {})


class LiveDecisions(unittest.TestCase):
    def test_an_oc_only_calls_the_offense(self):
        self.assertEqual(C.delegated_decisions(save_at("oc1")), {"defense", "fourth", "punt_call", "timeout", "halftime", "halftime_plan", "onside", "kickoff", "penalty"})
        self.assertEqual(C.delegated_decisions(save_at("oc2")), {"defense", "fourth", "punt_call", "timeout", "halftime", "halftime_plan", "onside", "kickoff", "penalty"})

    def test_game_management_comes_with_the_star_coordinator_and_the_defense_with_the_head_coach(self):
        self.assertEqual(C.delegated_decisions(save_at("oc3")), {"defense"})
        self.assertEqual(C.delegated_decisions(save_at("hc")), set())
        self.assertEqual(C.delegated_decisions({"mode": "gm_coach"}), set())

    def test_the_live_match_hands_delegated_decisions_to_the_ai_without_waiting(self):
        import threading
        from Game import live_match
        live = live_match.LiveMatch.__new__(live_match.LiveMatch)
        live.delegated, live.cond, live.auto, live.seq, live.pending = {"defense"}, threading.Condition(), False, 0, None
        self.assertIsNone(live.ask("defense", {"down": 1}))
        self.assertIsNone(live.pending)                                    # rien n'est publié à l'interface
        self.assertTrue(C.can_play_live(save_at("oc1")))


class WeekAndRequests(unittest.TestCase):
    def test_an_oc_runs_the_week_but_only_plans_the_offense(self):
        s = save_at("oc1")
        self.assertTrue(modes.runs_week(s))
        self.assertTrue(modes.can_plan(s, "offense") and not modes.can_plan(s, "defense"))
        hc = save_at("hc")
        self.assertTrue(modes.can_plan(hc, "offense") and modes.can_plan(hc, "defense"))
        self.assertFalse(modes.runs_week({"mode": "gm"}))
        self.assertTrue(modes.runs_week({"mode": "gm_coach"}) and modes.can_plan({"mode": "gm_coach"}, "defense"))

    def test_gm_requests_open_with_the_confirmed_oc_and_only_for_the_offense(self):
        from Game import gm_requests
        with mock.patch("Game.gm_requests.write_save"):
            with self.assertRaises(ValueError):
                gm_requests.set_request(save_at("oc1"), "draft_positions", "WR")
            s = save_at("oc2")
            self.assertEqual(gm_requests.set_request(s, "draft_positions", "WR")["draft_positions"], ["WR"])
            with self.assertRaises(ValueError):
                gm_requests.set_request(s, "draft_positions", "DL")

    def test_the_gm_request_screen_lists_only_attack_positions_for_an_oc(self):
        from Game import gm_requests
        import pandas as pd
        with mock.patch("Game.gm_requests.pd.read_csv") as read, mock.patch("Game.gm_requests.market", return_value={}):
            read.side_effect = lambda path, *a, **k: pd.DataFrame({"team": [], "player": [], "contract": []}) if "roster_table" in path else pd.DataFrame(
                {"player_id": [], "name": [], "position": [], "age": [], "grade": []})
            view = gm_requests.view(save_at("oc2"))
        self.assertTrue(view["enabled"] and "DL" not in view["positions"] and "QB" in view["positions"])
        with mock.patch("Game.gm_requests.pd.read_csv") as read, mock.patch("Game.gm_requests.market", return_value={}):
            read.side_effect = lambda path, *a, **k: pd.DataFrame({"team": [], "player": [], "contract": []}) if "roster_table" in path else pd.DataFrame(
                {"player_id": [], "name": [], "position": [], "age": [], "grade": []})
            self.assertFalse(gm_requests.view(save_at("oc1"))["enabled"])


class Firing(unittest.TestCase):
    def test_a_fired_coordinator_takes_the_same_rank_elsewhere(self):
        s = save_at("oc2", 50.0)
        s["year"] = 2026
        with mock.patch("Game.oc_career.apply_offer", return_value={"ok": True}) as ap:
            C.take_job_after_firing(s, "Jets")
        offer = s["career_mode"]["offers"][0]
        self.assertEqual((offer["kind"], offer["team"], offer["role"]), ("OC", "Jets", "OC"))
        ap.assert_called_once_with(s, "2026-fired")
        s2 = save_at("hc", 50.0)
        s2["year"] = 2026
        with mock.patch("Game.oc_career.apply_offer", return_value={"ok": True}):
            C.take_job_after_firing(s2, "Jets")
        self.assertEqual(s2["career_mode"]["offers"][0]["role"], "HC")


class Reputation(unittest.TestCase):
    def test_good_season_raises_reputation_and_bad_lowers_it(self):
        good = C.reputation_delta(rank=2, wins=12, expected=9, stage="Eliminated in Divisional", met=3, missed=0)
        bad = C.reputation_delta(rank=30, wins=4, expected=9, stage="Did not qualify", met=0, missed=3)
        self.assertGreater(good, 10)
        self.assertLess(bad, -10)
        self.assertLessEqual(C.update_reputation(99.0, 30.0), 100.0)
        self.assertGreaterEqual(C.update_reputation(1.0, -30.0), 0.0)

    def test_objectives_follow_last_season(self):
        st = C.new_state("X", "Bears", 2026)
        st.update(last_rank=10, last_ppg=23.0)
        obj = C.make_objectives(st, 9.0)
        self.assertEqual([o["target"] for o in obj], [7, 9.0, 24.0])
        done = C.check_objectives(obj, ppg=25.0, rank=5, wins=10)
        self.assertTrue(all(o["met"] for o in done))
        self.assertFalse(C.check_objectives(obj, ppg=20.0, rank=15, wins=6)[0]["met"])

    def test_promotion_needs_both_reputation_and_objectives(self):
        st = C.new_state("X", "Bears", 2026)
        st["reputation"] = 50.0
        self.assertEqual(C.next_level(st, 2), "oc2")
        self.assertIsNone(C.next_level(st, 1))
        st["reputation"] = 30.0
        self.assertIsNone(C.next_level(st, 3))
        st.update(level="oc3", reputation=95.0)
        self.assertIsNone(C.next_level(st, 3))                    # plus de palier interne : seules les offres de head coach restent


class Offers(unittest.TestCase):
    WINS = {"Bears": 7, "Packers": 12, "Lions": 11, "Browns": 3, "Jets": 4, "Colts": 9}

    def offers(self, level, rep, **extra):
        st = save_at(level, rep, **extra)["career_mode"]
        return C.make_offers(st, self.WINS, "Bears", np.random.default_rng(1), 2026)

    def test_no_offer_without_reputation(self):
        self.assertEqual(self.offers("oc1", 30.0), [])

    def test_oc_offers_come_from_stronger_teams(self):
        out = self.offers("oc1", 55.0)
        self.assertTrue(out and all(o["kind"] == "OC" and self.WINS[o["team"]] > 7 for o in out))

    def test_head_coach_offers_need_a_confirmed_oc(self):
        self.assertFalse(any(o["kind"] == "HC" for o in self.offers("oc1", 80.0)))
        hc = [o for o in self.offers("oc2", 70.0) if o["kind"] == "HC"]
        self.assertTrue(hc and all(o["team"] != "Bears" for o in hc))

    def test_gm_powers_come_from_the_current_team_after_two_seasons_as_hc(self):
        self.assertFalse(any(o["kind"] == "HCGM" for o in self.offers("hc", 90.0, seasons_as_hc=1)))
        self.assertTrue(any(o["kind"] == "HCGM" for o in self.offers("hc", 90.0, seasons_as_hc=2)))

    def test_offers_carry_the_club_context_and_can_be_declined_or_expire(self):
        out = self.offers("oc2", 70.0)
        hc = next(o for o in out if o["kind"] == "HC")
        self.assertEqual(hc["last_wins"], self.WINS[hc["team"]])
        self.assertTrue(6 <= hc["expected_wins"] <= 12)
        s = save_at("oc2", 70.0, offers=out)
        with mock.patch("Game.core.write_save"):
            C.decline_offer(s, out[0]["id"])
            self.assertEqual(len(s["career_mode"]["offers"]), len(out) - 1)
            with self.assertRaises(ValueError):
                C.decline_offer(s, "nope")
        C.start_season(s, 9.0)
        self.assertEqual(s["career_mode"]["offers"], [])

    def test_accepting_the_gm_offer_unlocks_the_gm_role(self):
        s = save_at("hc", 90.0, seasons_as_hc=2)
        s["career_mode"]["offers"] = [{"id": "x", "kind": "HCGM", "team": "Bears", "role": "HC", "label": "GM", "years": 3, "salary": 1.0}]
        with mock.patch("Game.core.write_save"):
            C.apply_offer(s, "x")
        self.assertTrue(C.controls_gm(s))

    def test_club_summary_describes_the_offering_roster(self):
        import pandas as pd
        from Game.core import teams_info
        teams = teams_info()["Team"].tolist()
        notes = pd.DataFrame({"player_id": ["q", "w", "d", "x"], "name": ["QUICK  Al", "W", "D", "ELSEWHERE"], "position": ["QB", "WR", "CB", "QB"], "grade": [80.0, 70.0, 60.0, 99.0]})
        rt = pd.DataFrame({"team": [teams.index("Bears")] * 3 + [teams.index("Lions")], "player": ["q", "w", "d", "x"]})
        with mock.patch.object(C.pd, "read_csv", lambda path, *a, **k: rt if "roster_table" in path else notes), mock.patch("Game.core.teams_info", return_value=pd.DataFrame({"Team": teams})):
            c = C.club_summary("Bears")
            self.assertEqual(c["qb"]["name"], "QUICK Al")                    # le QB du club, pas le mieux noté du marché
            self.assertEqual((c["offense"], c["defense"]), (75.0, 60.0))
            self.assertIsNone(C.club_summary("Nobody"))


class CharacterPoints(unittest.TestCase):
    def test_lowering_an_attribute_refunds_points(self):
        low = -(C.CHARACTER_BASE - C.CHARACTER_MIN)
        ch = C.new_character("A B", 40, "West Coast", {"play_calling": 20, "teaching": 20, "gameplanning": 10, "discipline": low})        # 20 + 20 + 10 - 10 = 40 points
        self.assertEqual(ch["discipline"], C.CHARACTER_MIN)
        self.assertEqual(ch["teaching"], C.CHARACTER_MAX)
        with self.assertRaises(ValueError):                                      # plus de points que le total, même avec une baisse
            C.new_character("A B", 40, "West Coast", {"play_calling": 20, "teaching": 20, "gameplanning": 11, "discipline": low})
        with self.assertRaises(ValueError):                                      # sous le plancher
            C.new_character("A B", 40, "West Coast", {"discipline": low - 1})


class DefensiveCoordinator(unittest.TestCase):
    def dc_save(self, level="dc1", rep=30.0):
        st = C.new_state("X", "Bears", 2026, "defense")
        st.update(level=level, reputation=rep)
        return {"mode": "career", "career_mode": st, "team": "Bears", "year": 2026}

    def test_character_and_state_are_defensive(self):
        ch = C.new_character("A B", 40, "Tampa 2", {}, side="defense")
        self.assertEqual(ch["scheme"], "Tampa 2")
        with self.assertRaises(ValueError):
            C.new_character("A B", 40, "West Coast", {}, side="defense")
        self.assertEqual(C.level_of(self.dc_save())["id"], "dc1")

    def test_dc_runs_defense_live_calls_and_leaves_offense_to_the_ai(self):
        s = self.dc_save()
        self.assertTrue(C.can_play_live(s))
        self.assertNotIn("defense", C.delegated_decisions(s))
        self.assertIn("offense", C.delegated_decisions(s))
        self.assertIn("presnap", C.delegated_decisions(s))

    def test_oc_still_delegates_defense(self):
        s = save_at("oc1", 30.0)
        self.assertIn("defense", C.delegated_decisions(s))
        self.assertNotIn("offense", C.delegated_decisions(s))

    def test_routes_follow_the_side(self):
        s = self.dc_save()
        self.assertTrue(C.route_allowed(s, "/api/depth_set", {"position": "LB"})[0])
        self.assertFalse(C.route_allowed(s, "/api/depth_set", {"position": "QB"})[0])
        self.assertFalse(C.route_allowed(s, "/api/call_sheet_set", {})[0])
        self.assertTrue(C.route_allowed(s, "/api/call_sheet_set", {"side": "defense"})[0])
        self.assertFalse(C.route_allowed(self.dc_save(), "/api/staff_hire", {"role": "DL"})[0])      # staff défensif seulement dès dc2
        self.assertTrue(C.route_allowed(self.dc_save("dc2", 50), "/api/staff_hire", {"role": "DL"})[0])
        self.assertFalse(C.route_allowed(self.dc_save("dc2", 50), "/api/staff_hire", {"role": "QB"})[0])

    def test_defense_objectives_reward_fewer_points_allowed(self):
        objs = C.make_objectives({"side": "defense", "last_ppg": 24.0, "last_rank": 20}, 9)
        done = C.check_objectives(objs, 20.0, 10, 10, "defense")
        self.assertTrue(all(o["met"] for o in done))
        bad = C.check_objectives(objs, 27.0, 25, 5, "defense")
        self.assertFalse(any(o["met"] for o in bad))

    def test_dc_promotes_inside_its_ladder_and_gets_hc_offers(self):
        st = self.dc_save(rep=45)["career_mode"]
        self.assertEqual(C.next_level(st, 2), "dc2")
        st.update(level="dc3", reputation=95)
        self.assertIsNone(C.next_level(st, 3))                                    # dc3 ne monte pas sans une offre de head coach
        offers = C.make_offers(st, {t: 8 + i % 6 for i, t in enumerate("ABCDEFGHIJKLMNOP")}, "A", np.random.default_rng(1), 2026, vacancies=["B"])
        self.assertTrue(any(o["kind"] == "HC" for o in offers))
        self.assertTrue(any(o["kind"] == "DC" and "Defensive" in o["label"] for o in offers))


if __name__ == "__main__":
    unittest.main()
