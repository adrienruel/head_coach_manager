"""
Versions du jeu (Game/versions.py) : hardcore, light, custom ; ce que l'IA fait à votre place et ce qui ne vous arrête plus.
    python -m unittest Tests.test_versions -v
"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from FootballEngine import knowledge as KN  # noqa: E402
from Game import chemistry, day_calendar, delegation as D, modes, playbook_learning as PL, pressroom, rituals, skill_tree, special_skills, trade_api, versions as V  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def game(mode="gm_coach", version=None, **more):
    s = {"mode": mode, "phase": "season", "team": "Bears", "year": 2030, "week": 3, **more}
    if version:
        V.apply(s, version)
    return s


class Base(unittest.TestCase):
    def setUp(self):
        for p in (mock.patch("Game.core.write_save", lambda s: None), mock.patch.object(V, "_switched", lambda s, before: None)):       # ni sauvegarde, ni fichiers de la vraie partie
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
        kept = {k for k in D.RESPONSIBILITIES if D.holds(s, k) and not D.is_delegated(s, k)}
        self.assertEqual(kept, V.LIGHT_KEEPS["gm_coach"])
        self.assertTrue(V.quick_week(s))
        self.assertTrue({"daycal", "locker", "scouting"} <= set(V.hidden_tabs(s)))
        self.assertTrue(modes.runs_offense(s))                                       # vous appelez toujours l'attaque
        self.assertFalse(modes.runs_side(s, "defense"))

    def test_every_mode_has_a_light_version_that_leaves_something_to_do(self):
        for mode in modes.MODES:
            s = game(mode, career_mode={"level": "oc1", "side": "offense"}) if mode == "career" else game(mode)
            V.apply(s, "light")
            held = [k for k in D.RESPONSIBILITIES if D.holds(s, k, chemistry=True)]
            left = [k for k in held if D.holds(s, k) and not D.is_delegated(s, k)]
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
        for version, expected in (("hardcore", {}), ("custom", {"Bears"})):
            s = game()
            V.apply(s, version, {"locker": True})
            with mock.patch.object(chemistry, "AI_BUILDING_MAX_P", 100.0), mock.patch("os.path.isdir", return_value=False):
                got = chemistry.building_scales(s, 5, frame, morale, pd.DataFrame(columns=["chemistry"]), None, False)
            self.assertEqual(set(got), set(expected), version)


class Modules(Base):
    """Cohésion et apprentissage du playbook : coupés en Light, pour toute la ligue."""

    def test_light_turns_them_off_and_hardcore_back_on(self):
        s = game(version="light")
        self.assertEqual(V.modules_off(s), {"playbook_learning", "team_chemistry"})
        self.assertFalse(D.holds(s, "locker"))
        self.assertEqual(V.overview(s)["off"], ["playbook_learning", "team_chemistry"])
        V.apply(s, "hardcore")
        self.assertEqual((V.modules_off(s), V.current(s)), (frozenset(), "hardcore"))

    def test_a_light_game_from_before_follows(self):
        s = game(delegation=V.light("gm_coach"))
        self.assertEqual((V.current(s), len(V.modules_off(s))), ("light", 2))
        D.set_delegation(s, "depth", False)                                          # passer en custom ne rallume rien tout seul
        self.assertEqual((V.current(s), len(V.modules_off(s))), ("custom", 2))

    def test_custom_can_turn_one_off(self):
        s = game()
        V.set_feature(s, "team_chemistry", False)
        self.assertEqual((V.current(s), V.modules_off(s)), ("custom", {"team_chemistry"}))
        self.assertIn("locker", V.hidden_tabs(s))
        self.assertEqual(day_calendar.role_of(s), "coach")
        V.set_feature(s, "team_chemistry", True)
        self.assertEqual(V.current(s), "hardcore")

    def test_the_engine_reads_the_same_level_for_everybody(self):
        import json
        import tempfile
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "modules.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump({"off": ["playbook_learning", "team_chemistry"]}, f)
            with mock.patch.object(KN, "MODULES_PATH", path):
                known = KN.load_mastery().get("anybody", {})
                self.assertEqual((KN.load_morale(), KN.load_team_chemistry()), ({}, {}))
                rookie, veteran = (SimpleNamespace(id=i, position="WR", exp=e, a={"learning": n}, mastery=known) for i, e, n in (("a", 0, 40), ("b", 12, 99)))
                for play in ("slant", "never_seen", "sit:red_zone", "st:KO"):
                    self.assertEqual(KN.mastery_of(rookie, play), KN.mastery_of(veteran, play), play)
                self.assertAlmostEqual(KN.exec_points(KN.mastery_of(rookie, "slant"), KN.NEUTRAL_OFFENSE), 0.0)
                self.assertFalse(PL.on() or chemistry.on())
                self.assertEqual(chemistry.week_update({}, 1, None, None, []), [])
        self.assertTrue(KN.load_mastery() == {} or not isinstance(KN.load_mastery(), KN._EveryoneKnows))

    def test_the_rookie_minicamp_does_not_block_the_camp(self):
        """Sans apprentissage, le minicamp se passe sans rien faire, et une seule fois (il a déjà bouclé sans fin)."""
        s = game(phase="preseason")
        with mock.patch.object(PL, "on", lambda: False), mock.patch.object(PL, "write_save", lambda save: None):
            self.assertEqual((PL.run_minicamp(s), s["rookie_minicamp"]), (0, 2030))

    def test_skill_trees_without_a_purpose_leave(self):
        s = game(skills={"hc": ["leader"], "gm": ["shark"]})
        with mock.patch.object(KN, "module_on", lambda k: False):
            self.assertNotIn("leader", special_skills.mine(s))
            self.assertFalse({"leader", "teacher"} & set(special_skills.choices(s, "hc")))
            self.assertEqual(skill_tree.root_cost(s, "hc"), 0)                       # le remplacer est gratuit
        with mock.patch.object(KN, "module_on", lambda k: True):
            self.assertIn("leader", special_skills.mine(s))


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

    def test_a_step_can_be_handed_over_while_it_is_open(self):
        """Marché des coachs confié alors qu'il est ouvert : « Next » le fait jouer par le GM au lieu d'être refusé."""
        from Game import server
        s = game(phase="coach_hiring")
        with self.assertRaises(ValueError):
            server.POST["/api/delegated_run"](s, {})
        V.apply(s, "light")
        with mock.patch.object(server, "_job", side_effect=lambda name, fn: fn) as job:
            self.assertIs(server.POST["/api/delegated_run"](s, {}), V.run)
        job.assert_called_once()
        self.assertIsNone(D.route_blocked(s, "/api/delegated_run"))


if __name__ == "__main__":
    unittest.main()
