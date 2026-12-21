import datetime as dt
import unittest

from Game import day_plan as D, playbook_learning as PL, player_status as PS


def std_week(avg_wear=30.0, playbook=None):
    acts = []
    for to_game, since in ((6, 1), (4, 3), (3, 4), (2, 5), (1, 6)):
        plan = D.recommend(D.KIND_OPEN, to_game, since, avg_wear)
        acts += [plan["am"], plan["pm"], plan["eve"]]
    return acts


class Activities(unittest.TestCase):
    def test_parse_and_errors(self):
        self.assertEqual(D.parse("workout"), ("workout", []))
        self.assertEqual(D.parse("plays:slant,curl")[1], ["slant", "curl"])
        for bad in ("", "nap", "situation:parade", "package:nothing", "plays:", "plays:slant,slant", "plays:a,b", "video:moon"):
            with self.assertRaises(D.PlanError, msg=bad):
                D.parse(bad)
        with self.assertRaises(D.PlanError):
            D.parse("plays:" + ",".join(["slant", "curl", "post", "out", "dig", "hitch"]))

    def test_fixed_days_refuse_choices_and_workout_banned_before_a_game(self):
        with self.assertRaises(D.PlanError):
            D.validate_day(D.KIND_GAME, "rest", "rest", "rest")
        with self.assertRaises(D.PlanError):
            D.validate_day(D.KIND_OPEN, "rest", "rest", "workout", days_to_game=1)
        self.assertEqual(D.validate_day(D.KIND_OPEN, "rest", "package:run_inside", "workout", days_to_game=3), {"am": "rest", "pm": "package:run_inside", "eve": "workout"})

    def test_each_slot_takes_its_own_kind_of_activity(self):
        """Matin et après-midi : le terrain. Soir : vidéo, fitness ou repos."""
        for field in ("workout", "video:opponent"):
            for slot in (0, 1):
                acts = ["rest", "rest", "rest"]
                acts[slot] = field
                with self.assertRaises(D.PlanError, msg=f"{field} in slot {slot}"):
                    D.validate_day(D.KIND_OPEN, *acts, days_to_game=3)
        for field in ("situation:red_zone", "package:run_inside", "plays:slant"):
            with self.assertRaises(D.PlanError, msg=field):
                D.validate_day(D.KIND_OPEN, "rest", "rest", field, days_to_game=3)
        for evening in ("workout", "video:opponent", "video:red_zone", "rest"):
            self.assertEqual(D.validate_day(D.KIND_OPEN, "rest", "rest", evening, days_to_game=3)["eve"], evening)

    def test_day_kinds_follow_the_nfl_week(self):
        sunday = dt.date(2026, 9, 13)
        games = {sunday: "T"}
        self.assertEqual(D.day_kind(sunday, games), D.KIND_GAME)
        self.assertEqual(D.day_kind(sunday + dt.timedelta(days=2), games), D.KIND_OFF)     # mardi
        self.assertEqual(D.day_kind(sunday + dt.timedelta(days=1), games), D.KIND_OPEN)
        self.assertEqual(D.day_kind(sunday + dt.timedelta(days=3), games), D.KIND_OPEN)
        self.assertEqual(D.day_kind(sunday + dt.timedelta(days=4), games, cutdown=sunday + dt.timedelta(days=4)), D.KIND_CUTDOWN)


class Effects(unittest.TestCase):
    PB = ["slant", "curl", "post", "inside_left", "outside_left"]

    def test_fewer_plays_learn_faster(self):
        rates = [next(iter(D.effect("plays:" + ",".join(["slant", "curl", "post", "dig", "out"][:n]))["learn"].values())) for n in (1, 2, 3, 5)]
        self.assertEqual(rates, sorted(rates, reverse=True))
        self.assertAlmostEqual(rates[2], PL.WEEK_RATE * D.PLAY_SLOT_SHARE)
        self.assertLessEqual(rates[0] / rates[2], D.MAX_PLAY_BOOST + 1e-9)

    def test_a_package_covers_only_the_plays_in_the_playbook(self):
        e = D.effect("package:pass_short", playbook=["slant", "curl"])
        self.assertEqual(set(e["learn"]), {"slant"})
        self.assertEqual(D.effect("package:pass_short", playbook=["curl"])["learn"], {})

    def test_rest_and_workout(self):
        self.assertTrue(D.effect("rest")["rest"])
        self.assertEqual(D.effect("rest")["learn"], {})
        self.assertGreater(D.effect("workout")["personal"], 0)
        self.assertGreater(D.effect("workout")["load"], D.effect("situation:red_zone")["load"])

    def test_situation_slot_feeds_the_playbook_key_or_the_readiness(self):
        self.assertIn("red_zone", D.effect("situation:red_zone")["sit"])
        e = D.effect("situation:no_huddle")
        self.assertEqual(e["sit"], {})
        self.assertIn("no_huddle", e["readiness"])


class WeekEquivalence(unittest.TestCase):
    """Une semaine type du staff reproduit le pas hebdomadaire actuel (à la même cadence de référence)."""

    def test_the_standard_week_has_the_reference_mix(self):
        acts = std_week()
        self.assertEqual(len(acts), D.OPEN_SLOTS_PER_WEEK + 5)               # 10 demi-journées de terrain et 5 soirs
        self.assertEqual(D.personal_share(acts), 1.0)
        self.assertEqual(D.playbook_share(acts), 1.0)
        self.assertEqual(sum(1 for a in acts if a.startswith("situation:") and a.partition(":")[2] not in ("no_huddle", "special_teams")), D.STD_SIT_SLOTS)
        self.assertEqual(D.practice_shares(acts), {"st": 10.0, "nh": 10.0, "sit": 10.0})          # les parts de temps par défaut du pas hebdomadaire
        self.assertEqual(sum(1 for a in acts if a.startswith("video")), 2)

    def test_playbook_learning_mass_matches_the_weekly_step(self):
        acts = [a for a in std_week() if a.startswith("package") or a.startswith("plays")]
        pb = None
        mass = sum(sum(D.effect(a, pb)["learn"].values()) for a in acts)
        weekly = 6 * PL.WEEK_RATE                       # 6 jeux à WEEK_RATE (dilution 1)
        self.assertAlmostEqual(mass / weekly, 1.0, delta=0.30)

    def test_situation_mass_matches_the_weekly_step(self):
        tot = D.week_totals([a for a in std_week()])
        self.assertAlmostEqual(sum(tot["sit"].values()), len(D.GAME_SITUATIONS) * PL.SIT_WEEK_RATE, delta=0.02)

    def test_wear_in_a_standard_week_matches_the_weekly_model(self):
        load = PS.WEAR_LOAD["WR"]
        weekly = 0.0
        for _ in range(60):
            weekly = min(100, weekly * PS.WEAR_RECOVERY + load)
        # même régime au jour le jour : 7 jours (dimanche match le soir), 10 demi-journées libres, mardi congé
        day = 0.0
        acts = std_week()
        for _ in range(60):
            for k in range(7):                                         # dimanche (match) puis lundi...samedi
                if k == 0:
                    day = day * D.DAY_RECOVERY ** 1.0 + load * D.GAME_DAY_LOAD
                    continue
                if k == 2:                                             # mardi : congé
                    day = day * D.DAY_RECOVERY
                    continue
                idx = {1: 0, 3: 3, 4: 6, 5: 9, 6: 12}[k]
                for half in (acts[idx], acts[idx + 1], acts[idx + 2]):
                    day = D.wear_step(day, load, D.effect(half))
        self.assertAlmostEqual(day / weekly, 1.0, delta=0.12)

    def test_a_tired_squad_gets_rest_instead_of_workouts(self):
        self.assertNotIn("workout", std_week(avg_wear=60.0))
        self.assertGreater(std_week(avg_wear=60.0).count("rest"), 0)


class StaffRecommendation(unittest.TestCase):
    def test_fixed_days_have_no_recommendation(self):
        self.assertIsNone(D.recommend(D.KIND_GAME, 0, 0))

    def test_the_day_before_a_game_has_no_workout(self):
        plan = D.recommend(D.KIND_OPEN, 1, 6)
        self.assertNotIn("workout", plan.values())
        D.validate_day(D.KIND_OPEN, plan["am"], plan["pm"], plan["eve"], days_to_game=1)

    def test_every_recommendation_is_valid(self):
        for to_game in (None, 6, 4, 3, 2, 1):
            for phase in ("season", "camp"):
                for wd in range(7):
                    plan = D.recommend(D.KIND_OPEN, to_game, 3, 30.0, "red_zone", phase, wd)
                    D.validate_day(D.KIND_OPEN, plan["am"], plan["pm"], plan["eve"], days_to_game=to_game)


class TeamWear(unittest.TestCase):
    """Étape 4 : la charge et le repos des créneaux de la semaine, comparés à la semaine type du staff (qui reste neutre)."""
    def test_the_staff_standard_week_changes_nothing(self):
        w = D.week_wear(D.standard_week())
        self.assertAlmostEqual(w["load"], 0.0)
        self.assertEqual(w["rests"], 0)
        self.assertAlmostEqual(w["intensity"], 1.0)

    def test_more_fitness_and_less_rest_wear_the_team_and_raise_the_risk_and_the_opposite_helps(self):
        std = D.standard_week()
        hard = ["workout" if a in ("rest", "video:opponent") and i % 3 == 2 else a for i, a in enumerate(std)]
        easy = ["rest" if a in ("workout", "package:run_inside", "package:run_outside") else a for a in std]
        wh, we = D.week_wear(hard), D.week_wear(easy)
        self.assertGreater(wh["load"], 0.0)
        self.assertGreater(wh["intensity"], 1.0)
        self.assertLess(we["load"], 0.0)
        self.assertGreater(we["rests"], 0)
        self.assertLess(we["intensity"], 1.0)

    def test_the_risk_multiplier_stays_inside_its_range(self):
        self.assertEqual(D.week_wear(["workout"] * 15)["intensity"], D.INTENSITY_RANGE[1])
        self.assertEqual(D.week_wear(["rest"] * 15)["intensity"], D.INTENSITY_RANGE[0])


if __name__ == "__main__":
    unittest.main()
