"""
Arbres de compétences (Game/skill_tree.py) : prix, ordre, exploits, et l'effet de chaque case.
    python -m unittest Tests.test_skill_tree -v
"""
import sys
import os
import unittest
from unittest import mock

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Game import bidding_war as BW, conduct, personas as P, resign_negotiation as RN, skill_tree as T, special_skills as K, tradeoffs  # noqa: E402
from Tests.test_special_skills import PLAYERS, InTemp  # noqa: E402

ROOTS = {"hc": ["big_brother", "leader", "teacher", "iron_fist", "silver_tongue", "off_mind", "def_mind"], "gm": ["smooth_talker", "investigator", "shark"]}


class Base(InTemp):
    def setUp(self):
        super().setUp()
        self.save["skills"] = {**{r: list(v) for r, v in ROOTS.items()}, "nodes": [], "tree": 1}
        self.save["career_points"] = {"banked": 100.0, "paid": [], "log": []}
        m = mock.patch("Game.skill_tree.write_save")
        m.start()
        self.addCleanup(m.stop)

    def give(self, *nodes):
        self.save["skills"]["nodes"] = list(nodes)


class Shape(Base):
    def test_every_tree_has_two_branches_a_top_and_a_feat(self):
        self.assertEqual({d[0] for d in T.NODES.values()}, set(K.SKILLS))
        for root in K.SKILLS:
            ranks = sorted(d[1] for d in T.NODES.values() if d[0] == root)
            self.assertEqual(ranks, [1, 1, 2])
            self.assertIn(root, T.FEATS)
            mids = [d for d in T.NODES.values() if d[0] == root and d[1] == 1]
            self.assertNotEqual(mids[0][4], mids[1][4])
        self.assertGreaterEqual(len({d[5] for d in T.NODES.values()}), 4)                 # permanentes, actions, renseignements, immédiate
        words = " ".join(d[4] + d[3] for d in T.NODES.values())
        self.assertNotIn("—", words)

    def test_order_price_and_feat(self):
        with self.assertRaises(ValueError):
            T.buy(self.save, "deep_files")
        T.buy(self.save, "inside_man")
        T.buy(self.save, "medical")
        self.assertEqual(self.save["career_points"]["banked"], 100.0 - 2 * T.MID_COST)
        self.assertEqual(T.state_of(self.save, "deep_files")[0], "locked")                 # l'exploit manque
        T.feat(self.save, "probes", 10)
        T.buy(self.save, "deep_files")
        self.assertTrue(T.owns(self.save, "deep_files"))
        with self.assertRaises(ValueError):
            T.buy(self.save, "deep_files")
        self.save["career_points"]["banked"] = 1.0
        with self.assertRaises(ValueError):
            T.buy(self.save, "quiet_room")

    def test_roots_get_more_expensive_and_the_first_is_free(self):
        self.save["skills"] = {"tree": 1}
        T.buy(self.save, "teacher", "hc")
        self.assertEqual((self.save["career_points"]["banked"], T.root_cost(self.save, "hc"), T.root_cost(self.save, "gm")), (100.0, T.ROOT_COST, 0))
        T.buy(self.save, "silver_tongue", "gm")
        self.assertNotIn("silver_tongue", K.choices(self.save, "hc"))                      # les deux rôles la partagent
        T.buy(self.save, "leader", "hc")
        self.assertEqual(T.root_cost(self.save, "hc"), T.ROOT_COST + T.ROOT_STEP)
        with self.assertRaises(ValueError):
            T.buy(self.save, "shark", "hc")

    def test_a_node_needs_its_role(self):
        self.give("quiet_room", "cap_wizard")
        self.assertTrue(T.owns(self.save, "quiet_room") and T.owns(self.save, "cap_wizard"))
        gm = {**self.save, "mode": "gm"}
        self.assertEqual((T.owns(gm, "quiet_room"), T.owns(gm, "cap_wizard"), K.has(gm, "silver_tongue")), (False, True, True))
        self.assertFalse(T.owns({**self.save, "special_skills": False}, "cap_wizard"))
        self.assertFalse(T.owns(None, "cap_wizard"))

    def test_old_games_get_their_pending_skills_as_points(self):
        for sk, back in (({"hc": ["teacher"], "gm": ["shark"], "xp": {"hc": 7, "gm": 3}}, 3), ({"hc": ["teacher", "leader"], "gm": ["shark"], "xp": {"hc": 3, "gm": 2}}, 0), ({}, 0)):
            save = {**self.save, "skills": dict(sk), "career_points": {"banked": 0.0}}
            self.assertEqual(T.migrate(save), back * T.SLOT_REFUND)
            self.assertEqual(save["career_points"]["banked"], back * T.SLOT_REFUND)
            self.assertEqual(T.migrate(save), 0)

    def test_the_view_is_complete(self):
        v = T.view(self.save)
        self.assertEqual(len(v["trees"]), 10)
        self.assertTrue(all(len(t["nodes"]) == 3 and t["own"] for t in v["trees"]))
        self.assertEqual(T.view({**self.save, "special_skills": False}), {"on": False})


class Coach(Base):
    def test_big_brother(self):
        self.trouble("star")
        self.give("quiet_room")
        with self.lucky(0.999), mock.patch.object(K, "LEAK", 1.0):
            self.assertFalse(K.use(self.save, "big_brother", "star", "listen")["leaked"])
        talk = {"talk": {"year": 2030, "ok": 1}}
        self.assertEqual(K.talk_bonus(self.save, talk, "Bears", 2030), K.TALK_BONUS)
        self.trouble("vet", "reformed", sincere=0.5)
        before = P.risks(self.save)["vet"]
        self.give("family")
        self.assertEqual(K.talk_bonus(self.save, talk, "Bears", 2030), T.FAMILY_BONUS)
        self.assertAlmostEqual(P.risks(self.save)["vet"], before * T.FAMILY_RISK)

    def test_open_door(self):
        self.give("check_in")
        with self.assertRaises(ValueError):
            K.use(self.save, "check_in", "star", "go")                                    # il va bien
        K._add_morale({"star": -25.0, "vet": -25.0})
        self.assertEqual(T.scenes(self.save, "star")[0]["skill"], "check_in")
        K.use(self.save, "check_in", "star", "go")
        self.assertEqual(self.morale("star"), 35.0 + T.DOOR_LIFT)
        with self.assertRaises(ValueError):
            K.use(self.save, "check_in", "vet", "go")                                     # une fois par semaine
        self.save["week"] = 6
        K.use(self.save, "check_in", "vet", "go")

    def test_leader(self):
        self.assertEqual(T.result_shares(self.save), (1.0, 1.0))
        self.give("short_memory", "january", "second_speech")
        self.assertEqual(T.result_shares(self.save), (T.LOSS_SHARE, T.WIN_SHARE))
        with mock.patch("Game.moments.apply") as ap:
            self.assertTrue(T.on_playoffs(self.save))
            self.assertFalse(T.on_playoffs(self.save))
        ap.assert_called_once()
        self.assertEqual((K._speeches_left(self.save), K._low(self.save)), (2, T.SPEECH_BELOW))
        frame = pd.DataFrame({"player_id": PLAYERS, "name": PLAYERS, "team_name": "Bears", "position": "WR", "grade": 80.0, "age": 27, "starter": True})
        with mock.patch("Game.season._roster_players", return_value=frame), mock.patch("Game.special_skills._losing", return_value=2):
            for left in (1, 0):
                K._add_morale(dict.fromkeys(PLAYERS, -25.0))
                K.use(self.save, "leader", None, "blame")
                self.assertEqual(K._speeches_left(self.save), left)
        self.save["skill_used"] = {"year": 2030, "leader": {"done": 4}}                    # discours fait avant l'arrivée des arbres
        self.assertEqual(K._speeches_left(self.save), 1)

    def test_teacher(self):
        self.give("study_hall", "the_eye", "professor")
        frame = pd.DataFrame({"player_id": PLAYERS, "team": "Bears", "team_name": "Bears", "exp": 3})
        with mock.patch("Game.special_skills._ai_teams", return_value={}):
            self.assertEqual(set(K.tutored(self.save, frame).values()), {T.STUDY_RATE})
        self.save["skill_used"] = {"year": 2030, "teacher": {"week": 5}}
        self.assertEqual(K._lessons_left(self.save), 1)
        rows = pd.read_csv("Players/all_players_ratings.csv").assign(potential=91.0)
        rows.to_csv("Players/all_players_ratings.csv", index=False)
        out = K.use(self.save, "the_eye", "kid", "go")
        self.assertTrue(any(str(n) in out["effect"] for n in (90, 91, 92)), out["effect"])
        with self.assertRaises(ValueError):
            K.use(self.save, "the_eye", "vet", "go")                                      # trop vieux
        self.save["skills"]["taught"] = ["kid", "star"]
        T.on_season_end(self.save, {"kid"})
        self.assertEqual((T.progress(self.save, "teacher"), self.save["skills"]["taught"]), ((1, 1), ["star"]))

    def test_iron_fist(self):
        self.save["skills"]["nodes"] = ["example"]
        with self.assertRaises(ValueError):
            K.use(self.save, "example", "star", "go")
        with mock.patch("Game.conduct.player_history", return_value=[{"year": 2030}]):
            K.use(self.save, "example", "star", "go")
        self.assertEqual((T.incident_factors(self.save), self.morale("star")), ((T.EXAMPLE_RISK, {"star"}), 60.0 - T.EXAMPLE_MORALE))
        many = pd.DataFrame({"player_id": [f"p{i}" for i in range(20000)], "name": "x", "team_name": ["Bears", "Lions"] * 10000})
        import numpy as np

        def count(team):
            with mock.patch("Game.conduct.character_level", return_value=1), mock.patch("Game.conduct.release_after_incidents", return_value=[]), mock.patch("Game.conduct.tip_off"), mock.patch("Game.special_skills._ai_teams", return_value={}):
                return sum(e["team"] == team for e in conduct.week_update(self.save, 5, many, np.random.default_rng(1)))
        self.give("house_rules")
        self.save["skill_used"] = {}
        with mock.patch.object(conduct, "WEEKLY_INCIDENT", {1: 0.05, 2: 0.05, 3: 0.05}):
            self.assertTrue(0.3 < count("Bears") / count("Lions") < 0.62)

    def test_a_clean_season_is_a_feat(self):
        T.on_season_end(self.save, set())
        self.assertEqual(T.progress(self.save, "iron_fist"), (1, 1))


class Words(Base):
    fx = {"morale": 1.0, "pop": 1.0, "owner": -0.9, "opp": 1.5, "players": {"a": -7.0, "b": 4.0}, "rival": "jab"}

    def test_costs_shrink_gains_do_not(self):
        out = T.press_fx(self.save, self.fx)
        self.assertEqual((out["morale"], out["pop"], out["rival"], out["players"]["b"]), (1.0, 1.0, "jab", 4.0))
        self.assertAlmostEqual(out["owner"], -0.9 * T.PRESS_COST)
        self.assertAlmostEqual(out["opp"], 1.5 * T.PRESS_COST)
        self.give("microphone")
        out = T.press_fx(self.save, self.fx)
        self.assertEqual((out["pop"], out["opp"]), (T.MIC_POP, 0.0))
        self.save["skills"]["hc"].remove("silver_tongue")
        self.assertEqual(T.press_fx(self.save, self.fx), self.fx)

    def test_a_planted_story(self):
        self.give("press_friends")
        self.save["finance"] = {"popularity": 50.0}
        with mock.patch.object(T, "_next", return_value=None), self.lucky(0.99):
            with self.assertRaises(ValueError):
                K.use(self.save, "press_friends", None, "rival")
            self.assertTrue(K.use(self.save, "press_friends", None, "fans")["ok"])
            with self.assertRaises(ValueError):
                K.use(self.save, "press_friends", None, "team")
        self.assertAlmostEqual(self.save["finance"]["popularity"], 50.0 + T.STORY_POP)
        self.save.update(year=2031)
        with mock.patch.object(T, "_next", return_value=None), self.lucky(0.0):
            self.assertFalse(K.use(self.save, "press_friends", None, "fans")["ok"])
        self.assertTrue(all(v < 0 for v in self.save["press"]["mood"].values()))

    def test_the_owner(self):
        self.give("owner_ear")
        self.save.update(patience=40.0, owner_expected=9.0, week=2, goals={"year": 2030, "team": "Bears", "owner": [{"id": "wins", "target": 9, "label": "At least 9 wins"}]})
        self.assertEqual(len(T.desk(self.save)[0]["options"]), 2)
        K.use(self.save, "owner_ear", None, "bar")
        self.assertEqual((self.save["owner_expected"], self.save["goals"]["owner"][0]["target"], self.save["patience"]), (8.0, 8, 40.0 - T.EAR_BAR))
        self.save.update(skill_used={}, patience=40.0)
        K.use(self.save, "owner_ear", None, "time")
        self.assertEqual((self.save["patience"], T.expected_bonus(self.save), T.expected_bonus({**self.save, "year": 2031}), T.expected_bonus({**self.save, "year": 2032})), (40.0 + T.EAR_TIME, 0.0, 1.0, 0.0))
        self.assertEqual(tradeoffs.NEUTRAL, "neutral")


class Office(Base):
    def test_closer(self):
        self.give("listener", "word_of_honor")
        a = RN.refuse({**self.save, "resign_neg": None, "special_skills": False}, "vet", 0.3, 50)[1]
        self.assertAlmostEqual(RN.refuse(self.save, "vet", 0.3, 50)[1], a * T.LISTEN, delta=0.1)
        self.assertEqual(K._charms(self.save), T.HONOR_TALKS)
        with self.lucky(0.0):
            self.assertTrue(K.use(self.save, "smooth_talker", "vet", "starter")["ok"])      # même un joueur loyal

    def test_inside_man_reads_the_limit(self):
        import numpy as np
        o = {"team": "Jets", "real": 20e6, "max": 20e6, "credit": 1.0, "years": 3, "guarantee": 0.27, "tiebreak": 0.5}
        c = BW.open_case({"asking": 10e6, "market": 10e6}, {"max": 11e6}, 1.0, [o], 1, np.random.default_rng(0), raises=4)
        self.assertEqual(c["left"], 4)
        self.assertAlmostEqual(BW.inside(c, np.random.default_rng(1)), 20e6, delta=0.7e6)

    def test_investigator_and_shark(self):
        self.give("deep_files")
        with mock.patch("Game.conduct.character_level", return_value=3):
            for i in range(T.DEEP_PROBES):
                self.assertIn("trouble", K.use(self.save, "investigator", f"p{i}", "character")["effect"])
        self.assertEqual(T.progress(self.save, "investigator")[0], T.DEEP_PROBES)
        self.give("draft_dealer", "cold_blood")
        self.save["phase"] = "draft"
        K.on_trade(self.save)
        self.assertEqual(K.shark_edge(self.save), K.SHARK_SKILL + T.DEALER_EDGE)            # la draft n'use rien
        self.save["phase"] = "season"
        for _ in range(12):
            K.on_trade(self.save)
        self.assertEqual((K.shark_edge(self.save), T.progress(self.save, "shark")), (0.0, (10, 10)))

    def test_cap_wizard(self):
        from Game import core
        os.makedirs("Rosters", exist_ok=True)
        cost = []
        for share in (1.0, T.WIZARD):
            pd.DataFrame({"team": [0], "player": ["vet"], "contract": [3]}).to_csv("Rosters/roster_table.csv", index=False)
            pd.DataFrame({"Team": [0], "Player": ["vet"], "Offer": [20e6]}).to_csv("Rosters/contracts.csv", index=False)
            cost.append(core.release_contract(0, "vet", 2030, share))
        self.assertGreater(cost[0], 0)
        self.assertAlmostEqual(cost[1], cost[0] * T.WIZARD, delta=1000)


if __name__ == "__main__":
    unittest.main()


class Strategy(Base):
    """Les arbres de stratégie : ce qu'ils changent dans le plan de match (FootballEngine/gameplan.py) et ce que le moteur lit (Game/strategy_perks.py)."""

    def test_the_plan_of_a_strategist_is_worth_more_and_reads_pay_more(self):
        from FootballEngine import gameplan as GP
        fit = {"run_inside": 1.5, "pass_short": 0.4}
        base = GP.make_plan(("run_inside", "pass_short"), ("stop_inside", "cover_short"), 90, 90)
        mind = GP.Plan(base.offense, base.defense, base.quality_off, base.quality_def, base.weights, perks=("off_mind",))
        self.assertAlmostEqual(GP.run_points(mind, None, "inside", fit)[0], GP.run_points(base, None, "inside", fit)[0] * GP.MIND_GAIN)
        good = GP.Plan(base.offense, base.defense, base.quality_off, base.quality_def, base.weights, perks=("off_good", "off_safe"))
        self.assertGreater(GP.focus_factor(fit, "run_inside", good, "off"), GP.focus_factor(fit, "run_inside", base, "off"))        # bonne lecture : plus
        self.assertGreater(GP.focus_factor(fit, "pass_short", good, "off"), GP.focus_factor(fit, "pass_short", base, "off"))         # mauvaise : moins coûteuse (négative, plus proche de zéro)
        self.assertEqual(GP.focus_factor(fit, "run_inside", good, "def"), GP.focus_factor(fit, "run_inside", base, "def"))           # l'arbre offensif ne touche pas la défense

    def test_the_perks_follow_the_nodes_you_own(self):
        from Game import strategy_perks as SP
        self.save["team"], self.save["career"] = self.save.get("team") or "Patriots", [{"wins": 12, "stage": "Eliminated in Divisional"}]
        self.give("motion_man", "tendency_board")
        with mock.patch("Game.special_skills._ai_teams", return_value={}), mock.patch("Game.special_skills.roles", return_value=["hc"]):
            got = SP.perks_of(self.save)[self.save["team"]]
        self.assertIn("off_mind", got)
        self.assertIn("off_good", got)
        self.assertIn("def_safe", got)
        self.assertNotIn("def_good", got)
        self.assertEqual(T.progress(self.save, "off_mind"), (1, 1))
        self.assertEqual(T.progress(self.save, "def_mind"), (1, 1))
