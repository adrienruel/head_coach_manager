"""Une équipe a des jeux préférés, pas un jeu unique : sans quoi le système du coordinateur décide de la saison (NFL : aucun concept au-dessus de 10 à 12 % des passes)."""
import collections
import os
import random
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import gameplan as GP, roster  # noqa: E402
from FootballEngine.game import simulate_game  # noqa: E402


class Variety(unittest.TestCase):
    def test_no_system_lives_on_one_concept(self):
        roster.load_team("Patriots")
        teams, rng, calls = sorted(roster._LEAGUE["teams"]), random.Random(1), collections.defaultdict(collections.Counter)
        for i in range(90):
            a, b = rng.sample(teams, 2)
            ta, tb = roster.load_team(a).fresh(), roster.load_team(b).fresh()
            r = simulate_game(ta, tb, plans={a: GP.ai_plan(ta, opponent=tb), b: GP.ai_plan(tb, opponent=ta)}, seed=i, engine="abstract", keep_traces=False)
            for e in r.events:
                if e.type in ("pass", "sack"):
                    calls[{a: ta, b: tb}[e.situation.offense].oc.scheme][e.offense_call.get("play")] += 1
        for scheme, c in calls.items():
            if sum(c.values()) > 400:
                play, n = c.most_common(1)[0]
                self.assertLess(n / sum(c.values()), 0.28, (scheme, play))


if __name__ == "__main__":
    unittest.main()
