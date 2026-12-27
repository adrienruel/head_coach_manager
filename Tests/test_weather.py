"""
Météo du match (Game/weather.py) : tirée du lieu et de la date, avec des effets sur le jeu.
    python -m unittest Tests.test_weather -v
"""
import unittest
from collections import Counter

from FootballEngine import resolve, roster
from Game import weather as WX


def player(**attrs):
    return roster.Player("p", "P", "QB", 80, attrs)


class Weather(unittest.TestCase):
    def sample(self, home, week):
        return [WX.forecast(home, 2000 + y, 1, week=week) for y in range(600)]

    def test_the_same_game_always_has_the_same_weather(self):
        self.assertEqual(WX.forecast("Packers", 2026, 40, week=15), WX.forecast("Packers", 2026, 40, week=15))

    def test_domes_and_neutral_fields_are_calm_and_snow_needs_a_cold_city_in_winter(self):
        self.assertTrue(all(w["sky"] == "clear" and not w["wind"] and not w["cold"] for w in self.sample("Lions", 16)))
        self.assertEqual(WX.forecast("Packers", 2026, "SB", neutral=True), WX.CALM)
        self.assertGreater(Counter(w["sky"] for w in self.sample("Packers", 16))["snow"], 100)
        self.assertNotIn("snow", {w["sky"] for w in self.sample("Packers", 2)})

    def test_wind_is_usually_light(self):
        winds = [w["wind"] for w in self.sample("Dolphins", 8)]
        self.assertGreater(sum(w < 10 for w in winds), 330)
        self.assertGreater(sum(w >= 15 for w in winds), 30)

    def test_calm_weather_changes_nothing(self):
        for calm in (None, WX.CALM):
            attrs, direct = WX.effects(calm)
            self.assertEqual(attrs, {})
            self.assertFalse(any(direct.values()))

    def test_bad_weather_hurts_for_this_match_only(self):
        ratings = {"accuracy": 90, "catching": 80, "carrying": 80}
        original = player(**ratings)
        match = original.copy()
        attrs, direct = WX.effects({"sky": "rain", "wind": 17, "cold": False})
        WX.apply(match, attrs, direct["slip"])
        self.assertLess(match["accuracy"], 90)
        self.assertEqual(original["accuracy"], 90)
        self.assertEqual(original.a, ratings)
        self.assertGreater(resolve.fumble_chance(0.01, match), resolve.fumble_chance(0.01, original))
        self.assertGreater(direct["fg"], 0)
        self.assertGreater(direct["passing"], 0)

    def test_wind_direction_flips_with_the_side_and_the_quarter(self):
        w = {"sky": "clear", "wind": 20, "dir": 0, "cold": False}
        self.assertEqual(WX.tailwind(w, True, 1), 20)
        self.assertEqual(WX.tailwind(w, False, 1), -20)
        self.assertEqual(WX.tailwind(w, True, 2), -20)
        self.assertEqual(WX.tailwind(w, True, 5), 20)
        self.assertEqual(WX.effects(w)[1]["fg"], 0)                                   # pile dans l'axe : la distance change, pas la précision
        self.assertGreater(WX.effects({**w, "dir": 90})[1]["fg"], WX.effects({k: v for k, v in w.items() if k != "dir"})[1]["fg"])


if __name__ == "__main__":
    unittest.main()
