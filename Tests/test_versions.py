"""
Versions du jeu (Game/versions.py) : hardcore, light, custom ; ce que l'IA fait à votre place et ce qui ne vous arrête plus.
    python -m unittest Tests.test_versions -v
"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Game import chemistry, day_calendar, delegation as D, modes, pressroom, rituals, trade_api, versions as V  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def game(mode="gm_coach", version=None, **more):
    s = {"mode": mode, "phase": "season", "team": "Bears", "year": 2030, "week": 3, **more}
    if version:
        V.apply(s, version)
    return s


class Base(unittest.TestCase):
    def setUp(self):
        p = mock.patch("Game.core.write_save", lambda s: None)
        p.start()
        self.addCleanup(p.stop)


class Sharing(Base):
    def test_old_games_are_hardcore(self):
        s = game()
        self.assertEqual((V.current(s), V.quick_week(s), V.hidden_tabs(s)), ("hardcore", False, []))
        self.assertTrue(all(modes.handles(s, k) for k in ("contracts", "free_agency", "draft", "roster", "trades")))

    def test_light_keeps_the_choices_that_shape_a_team(self):
        s = game(version="light")
        self.assertEqual(V.current(s), "light")
        kept = {k for k in D.RESPONSIBILITIES if not D.is_delegated(s, k)}
        self.assertEqual(kept, V.LIGHT_KEEPS["gm_coach"])
        self.assertTrue(V.quick_week(s))
        self.assertTrue({"daycal", "locker", "scouting"} <= set(V.hidden_tabs(s)))
        self.assertTrue(modes.runs_offense(s))                                       # vous appelez toujours l'attaque
        self.assertFalse(modes.runs_side(s, "defense"))

    def test_every_mode_has_a_light_version_that_leaves_something_to_do(self):
        for mode in modes.MODES:
            s = game(mode, career_mode={"level": "oc1", "side": "offense"}) if mode == "career" else game(mode)
            V.apply(s, "light")
            held = [k for k in D.RESPONSIBILITIES if D.holds(s, k)]
            left = [k for k in held if not D.is_delegated(s, k)]
            self.assertTrue(left, mode)
            self.assertLess(len(left), len(held), mode)
            self.assertEqual(V.current(s), "light", mode)
            t = V.template(mode)
            self.assertEqual(sorted(x["key"] for g in t["groups"] for x in g["tasks"]), sorted(held), mode)

    def test_one_change_makes_it_custom_and_back(self):
        s = game(version="light")
        D.set_delegation(s, "depth", False)
        self.assertEqual(V.current(s), "custom")
        D.set_delegation(s, "depth", True)
        self.assertEqual(V.current(s), "light")
        V.set_version(s, "hardcore")
        self.assertEqual((V.current(s), s["delegation"]), ("hardcore", {}))
        V.apply(s, "custom", {"draft": True, "nonsense": True}, {"prime_time": False, "team": False})
        self.assertEqual((s["delegation"], s["prime_time"], s["team"]), ({"draft": True}, False, "Bears"))
        with self.assertRaises(ValueError):
            V.set_version(s, "easy")

    def test_the_view_covers_every_task_and_feature(self):
        v = V.view(game())
        self.assertEqual(sum(len(g["tasks"]) for g in v["groups"]), len(D.RESPONSIBILITIES))
        self.assertTrue(all(f["on"] for f in v["features"]))
        with open(os.path.join(ROOT, "Game", "server.py"), encoding="utf-8") as f:
            src = f.read()
        for path in D.ROUTE_KEY:
            self.assertIn(f'"{path}"', src, path)


class Effects(Base):
    def test_delegated_routes_are_closed(self):
        s = game(version="light")
        for path in ("/api/depth_set", "/api/press_answer", "/api/captains_set", "/api/staff_hire"):
            with self.assertRaises(ValueError):
                modes.check_route(s, path, {})
        s["phase"] = "free_agency"
        modes.check_route(s, "/api/fa_bid", {})
        D.set_delegation(s, "free_agency", True)
        with self.assertRaises(ValueError):
            modes.check_route(s, "/api/fa_bid", {})

    def test_nobody_knocks_on_your_door(self):
        s = game(moments=[{"id": "a", "kind": "press"}, {"id": "b", "kind": "record"}], requests=[{"player_id": "x"}])
        self.assertTrue(pressroom.enabled(s))
        V.apply(s, "light")
        self.assertEqual(([m["id"] for m in s["moments"]], s["requests"]), (["b"], []))
        self.assertFalse(pressroom.enabled(s) or rituals.enabled(s))
        self.assertIsNone(day_calendar.role_of(s))
        self.assertEqual(day_calendar.role_of(game()), "coach")
        self.assertFalse(modes.sets_lineup(s))
        self.assertTrue(modes.controls_coach(s))                                     # vous restez le head coach

    def test_offers_are_declined_for_you(self):
        s = game()
        D.set_delegation(s, "trades", True)
        with mock.patch.object(trade_api, "TradeContext", side_effect=AssertionError):
            self.assertEqual(trade_api.trade_offers(s)["unsolicited"], [])

    def test_your_team_gets_the_ai_locker_room(self):
        import pandas as pd
        frame = pd.DataFrame({"player_id": ["a", "b"], "team_name": "Bears", "starter": True})
        morale = pd.Series({"a": 20.0, "b": 20.0})
        for version, expected in (("hardcore", {}), ("light", {"Bears"})):
            s = game(version=version)
            with mock.patch.object(chemistry, "AI_BUILDING_MAX_P", 100.0), mock.patch("os.path.isdir", return_value=False):
                got = chemistry.building_scales(s, 5, frame, morale, pd.DataFrame(columns=["chemistry"]), None, False)
            self.assertEqual(set(got), set(expected), version)


class Offseason(Base):
    def test_it_stops_at_your_first_decision(self):
        """Light : les re-signatures attendent. Tout confié : la chaîne va jusqu'à la présaison."""
        order = ["coach_hiring", "resign", "free_agency", "draft", "preseason"]
        for version, last in (("light", "resign"), ("all", "preseason"), ("hardcore", "coach_hiring")):
            s = game(phase="coach_hiring")
            V.apply(s, version if version != "all" else "custom", dict.fromkeys(D.RESPONSIBILITIES, True))

            def step(*a, **k):
                s["phase"] = order[order.index(s["phase"]) + 1]
            with mock.patch("Game.core.load_save", return_value=s), mock.patch("Game.coach_hiring.auto_market", step), mock.patch("Game.offseason.finish_resign", step), \
                    mock.patch("Game.offseason.finish_free_agency"), mock.patch("Game.draft_api.prepare_draft", step), mock.patch("Game.draft_api.sim_draft_rest"), mock.patch("Game.draft_api.finish_draft", step), \
                    mock.patch("Game.offseason_calendar.current_index", return_value=len(__import__("Game.offseason_calendar", fromlist=["x"]).STEPS) - 1), mock.patch("Game.udfa.is_open", return_value=False):
                V.run()
            self.assertEqual(s["phase"], last, version)


if __name__ == "__main__":
    unittest.main()
