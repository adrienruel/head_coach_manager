"""Déclin d'âge progressif, focus d'intersaison, usure (wear & tear), renommage elusiveness -> agility."""
import unittest

import numpy as np
import pandas as pd

from Game import player_status as PS
from Players import players_progression as PP


class DeclineCurve(unittest.TestCase):
    def test_no_decline_at_first_then_accelerates(self):
        for cat in ("physical", "technical", "mental"):
            ages = range(PP.GROWTH_UNTIL[cat], 42)
            means = [PP.decline_mean(cat, a) for a in ages]
            self.assertEqual(PP.decline_mean(cat, PP.DECLINE_START[cat] - 1), 0.0)       # plateau avant le début du déclin
            steps = np.diff(means)
            self.assertTrue((steps <= 1e-9).all())                                           # le déclin ne ralentit jamais
            nonzero = [m for m in means if m < 0]
            self.assertGreater(abs(nonzero[2] - nonzero[1]), abs(nonzero[1] - nonzero[0]) - 1e-9)   # puis il accélère
            self.assertGreaterEqual(min(means), -PP.DECLINE_CAP)

    def test_focus_boosts_target_category(self):
        attrs = pd.DataFrame({"Attribute": ["speed", "awareness"], "Category": ["physical", "mental"]})
        base = pd.Series({"speed": 60, "awareness": 60, "age": 22})
        pot = pd.Series({"speed": 99, "awareness": 99})
        np.random.seed(1)
        gain = {"none": 0, "physical": 0}
        for _ in range(400):
            gain["none"] += PP.player_progression(base.copy(), pot, attrs)["speed"] - 60
        np.random.seed(1)
        for _ in range(400):
            gain["physical"] += PP.player_progression(base.copy(), pot, attrs, focus="physical")["speed"] - 60
        self.assertGreater(gain["physical"], gain["none"] * 1.2)


class DayWear(unittest.TestCase):
    """Calendrier jour par jour : l'usure de votre équipe bouge avec l'écart de charge et de repos des créneaux ; sans écart, rien ne change."""
    def _week(self, day_wear, camp=None, team="T"):
        status = PS.ensure(PS.empty_status(), pd.DataFrame({"player_id": ["a", "b"]}), ["a", "b"])
        players = pd.DataFrame({"player_id": ["a", "b"], "position": ["RB", "RB"], "grade": [80.0, 80.0], "durability": [90, 90], "team": ["T", "U"], "starter": [True, True], "age": [28, 28]})
        staff = {"T": {"recovery": 1.0, "oc": 0.0, "dc": 0.0, "scheme_oc": "Custom", "scheme_dc": "Custom", "day_wear": day_wear}} if day_wear is not None else None
        for _ in range(3):
            status, _inj = PS.week_update(status, players, {"T": (0.0, 0.0), "U": (0.0, 0.0)}, np.random.default_rng(0), staff=staff, game_injuries=set())
        return status.set_index("player_id")["wear"]

    def test_a_neutral_week_changes_nothing_and_only_your_team_moves(self):
        base = self._week(None)
        neutral = self._week({"load": 0.0, "rests": 0})
        self.assertAlmostEqual(base["a"], neutral["a"], places=6)
        hard = self._week({"load": 0.3, "rests": 0})
        self.assertGreater(hard["a"], base["a"])
        self.assertAlmostEqual(hard["b"], base["b"], places=6)               # l'autre équipe ne change pas

    def test_rest_melts_the_wear_and_it_stays_between_zero_and_the_cap(self):
        base = self._week(None)
        rested = self._week({"load": 0.0, "rests": 3})
        self.assertLess(rested["a"], base["a"])
        self.assertLess(rested["a"], base["a"] * 0.99 ** 2.5 + 1e-9)
        self.assertGreaterEqual(self._week({"load": -50.0, "rests": 0})["a"], 0.0)
        self.assertLessEqual(self._week({"load": 500.0, "rests": 0})["a"], PS.WEAR_MAX)

    def test_a_camp_week_scales_with_the_team_intensity_only_for_that_team(self):
        status = PS.ensure(PS.empty_status(), pd.DataFrame({"player_id": ["a", "b"]}), ["a", "b"])
        players = pd.DataFrame({"player_id": ["a", "b"], "position": ["RB", "RB"], "team": ["T", "U"], "starter": [True, True], "age": [28, 28]})
        base = PS.camp_week(status, players).set_index("player_id")["wear"]
        hard = PS.camp_week(status, players, team_intensity={"T": 1.5}).set_index("player_id")["wear"]
        self.assertAlmostEqual(hard["a"], base["a"] * 1.5, places=6)
        self.assertAlmostEqual(hard["b"], base["b"], places=6)


class Wear(unittest.TestCase):
    def _run(self, weeks, bye=False, recovery=1.0, touches=None):
        status = PS.ensure(PS.empty_status(), pd.DataFrame({"player_id": ["a"]}), ["a"])
        players = pd.DataFrame({"player_id": ["a"], "position": ["RB"], "grade": [80.0], "durability": [90], "team": ["T"], "starter": [True], "age": [28]})
        rng = np.random.default_rng(0)
        for _ in range(weeks):
            status, _inj = PS.week_update(status, players, {} if bye else {"T": (0.0, 0.0)}, rng, staff={"T": {"recovery": recovery, "injury_risk": 0.0, "oc": 0.0, "dc": 0.0, "scheme_oc": "Custom", "scheme_dc": "Custom"}},
                                       touches=None if touches is None else {"a": touches})
        return float(status["wear"].iloc[0])

    def test_wear_builds_then_recovers(self):
        self.assertGreater(self._run(8), 30)
        self.assertLess(self._run(8, recovery=0.75), self._run(8))                         # meilleur staff : moins d'usure
        status = PS.ensure(PS.empty_status(), pd.DataFrame({"player_id": ["a"]}), ["a"])
        status["wear"] = 80.0
        self.assertAlmostEqual(float(PS.new_season(status)["wear"].iloc[0]), 80.0 * PS.WEAR_OFFSEASON_KEEP)

    def test_a_heavy_workload_wears_a_running_back_faster(self):
        light, normal, heavy = self._run(8, touches=8), self._run(8, touches=18), self._run(8, touches=35)
        self.assertLess(light, normal)
        self.assertLess(normal, heavy)
        self.assertEqual(PS.touch_factor("OL", 40), 1.0)                                    # pas de ballon : pas d'effet
        self.assertEqual(PS.touch_factor("RB", None), 1.0)
        self.assertAlmostEqual(PS.touch_factor("RB", 18), 1.0)

    def test_wear_penalty(self):
        from FootballEngine import knowledge
        self.assertEqual(knowledge.wear_penalty(20), 0.0)
        self.assertAlmostEqual(knowledge.wear_penalty(100), 2.5)


class AgilityRename(unittest.TestCase):
    def test_columns(self):
        r = pd.read_csv("Players/all_players_ratings.csv", nrows=2)
        self.assertIn("agility", r.columns)
        self.assertNotIn("elusiveness", r.columns)
        cat = pd.read_csv("Players/attribute_cat.csv", sep=";").set_index("Attribute")["Category"]
        self.assertEqual(cat["agility"], "physical")


if __name__ == "__main__":
    unittest.main()


class BodyParts(unittest.TestCase):
    def test_injury_damages_a_zone_and_complications_are_rare(self):
        from Game import body
        rng = np.random.default_rng(3)
        comps, damaged = 0, 0
        for i in range(600):
            dmg = {}
            part, weeks, comp = body.injure(f"p{i}", "RB", 80, 2, dmg, rng)
            comps += comp
            damaged += dmg[part] > 0
            self.assertIn(part, body.PARTS)
        self.assertEqual(damaged, 600)
        self.assertTrue(5 <= comps <= 60)                       # rare mais possible

    def test_damage_lowers_rating_and_raises_fragility(self):
        from FootballEngine import knowledge as KN
        healthy = KN.body_ratings("x", 80)
        hurt = KN.body_ratings("x", 80, {"knees": 40})
        self.assertLess(hurt["knees"], healthy["knees"])
        self.assertGreater(KN.fragility(hurt), KN.fragility(healthy))
        self.assertGreater(KN.body_penalty(hurt), KN.body_penalty(healthy))


class Chemistry(unittest.TestCase):
    def test_leadership_grows_with_experience(self):
        from FootballEngine import knowledge as KN
        self.assertGreater(KN.leadership("a", 10), KN.leadership("a", 0))
        self.assertTrue(10 <= KN.sensitivity("a") <= 95)

    def test_momentum_moves_during_a_game(self):
        import pandas as pd_
        from FootballEngine import game, roster
        teams = pd_.read_csv("Rosters/full_roster.csv", usecols=["Team"])["Team"].unique()
        g = game.Game(roster.load_team(teams[0]), roster.load_team(teams[1]), seed=5)
        g.play()
        self.assertTrue(any(p.mom != 0.0 for t in g.teams.values() for lst in t.players.values() for p in lst) or any(abs(m) > 0 for m in g.momentum.values()))
        self.assertTrue(all(-1.0 <= m <= 1.0 for m in g.momentum.values()))


class Surprise(unittest.TestCase):
    """L'élan vient de la surprise ; le favori mené se crispe."""
    def game(self, fav):
        import pandas as pd_
        from FootballEngine import game, roster
        t = pd_.read_csv("Rosters/full_roster.csv", usecols=["Team"])["Team"].unique()
        g = game.Game(roster.load_team(t[0]), roster.load_team(t[1]), seed=5)
        g._fav = fav
        return g, t[0], t[1]

    def push(self, fav):
        import types
        g, a, b = self.game(fav)
        g._update_momentum(types.SimpleNamespace(touchdown=True, turnover=False, flags=[], type="run", yards=3), a, b)
        return g.momentum[a]

    def test_the_underdog_gets_more_out_of_the_same_touchdown(self):
        self.assertGreater(self.push(-0.8), 2.0 * self.push(0.8))

    def test_only_a_trailing_favorite_tightens_up(self):
        g, a, b = self.game(0.8)
        self.assertEqual(g._tight(a), 0.0)
        g.score[b] = 10
        early = g._tight(a)
        g.quarter = 4
        self.assertGreater(g._tight(a), early)
        self.assertEqual(g._tight(b), 0.0)
        g.score[a] = 17
        self.assertEqual(g._tight(a), 0.0)


class DevFocus(unittest.TestCase):
    def test_auto_is_default_and_modest(self):
        attrs = pd.DataFrame({"Attribute": ["speed", "awareness"], "Category": ["physical", "mental"]})
        base = pd.Series({"speed": 60, "awareness": 60, "age": 22})
        pot = pd.Series({"speed": 99, "awareness": 80})
        np.random.seed(2)
        tot = {}
        for f in (None, "auto", "physical", "balanced"):
            np.random.seed(2)
            tot[f] = sum(PP.player_progression(base.copy(), pot, attrs, focus=f)["speed"] - 60 for _ in range(500))
        self.assertGreater(tot["auto"], tot[None])
        self.assertGreater(tot["physical"], tot["auto"])


class LockerExtras(unittest.TestCase):
    def test_halftime_speech_moves_momentum(self):
        import pandas as pd_
        from FootballEngine import game, roster
        teams = pd_.read_csv("Rosters/full_roster.csv", usecols=["Team"])["Team"].unique()

        class Speaker:
            def halftime(self, g, team, diff):
                return "motivate"
        g = game.Game(roster.load_team(teams[0]), roster.load_team(teams[1]), seed=7, controllers={teams[0]: Speaker()})
        g.momentum[teams[0]] = 0.0
        g._halftime_speech()
        self.assertEqual(g.speeches[teams[0]], "motivate")
        self.assertGreater(g.momentum[teams[0]], 0.15)
        self.assertIn(g.speeches[teams[1]], ("calm", "motivate"))

    def test_college_meeting_shows_letters_for_unscouted_prospects(self):
        from Game import prospect_scouting
        src = open(prospect_scouting.__file__, encoding="utf-8").read()
        self.assertIn("prospect_view._assess", src)


class PositionDecline(unittest.TestCase):
    def test_qb_and_ol_hold_longer_and_rb_wears_out_earlier(self):
        d = lambda pos, age: PP.decline_mean("physical", age, pos)  # noqa: E731
        start = PP.DECLINE_START["physical"]
        self.assertEqual(d("QB", start + 2), 0.0)
        self.assertLess(d(None, start + 2), 0.0)
        self.assertGreater(d("QB", 33), d(None, 33))
        self.assertGreater(d("OL", 32), d(None, 32))
        self.assertLess(d("RB", 28), d(None, 28))
        self.assertEqual(PP.decline_mean("physical", 30), PP.decline_mean("physical", 30, "TE"))     # poste sans profil : inchangé
        self.assertGreaterEqual(min(d("RB", a) for a in range(20, 45)), -PP.DECLINE_CAP)
