"""Noms diversifiés : origines variées, jamais deux fois le même nom, format conservé."""
import os
import random
import sys
import tempfile
import unittest

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from utils import name_pools as NP  # noqa: E402


class Pools(unittest.TestCase):
    def setUp(self):
        self._cwd = os.getcwd()
        self.tmp = tempfile.TemporaryDirectory()
        os.chdir(self.tmp.name)              # aucun fichier de partie : seule l'unicité au sein du processus compte
        NP.reset_taken()

    def tearDown(self):
        os.chdir(self._cwd)
        self.tmp.cleanup()
        NP.reset_taken()

    def test_format_and_no_duplicates_over_a_whole_league(self):
        r = random.Random(1)
        names = [NP.pick_name(r) for _ in range(8000)]
        self.assertEqual(len(set(names)), len(names))
        self.assertTrue(all("  " in n and n.split("  ")[0] == n.split("  ")[0].upper() and len(n.split("  ")) == 2 for n in names))

    def test_names_already_in_the_game_are_never_reused(self):
        os.makedirs("Players")
        r = random.Random(2)
        existing = [NP.pick_name(r) for _ in range(300)]
        pd.DataFrame({"name": existing, "player_id": range(300)}).to_csv("Players/all_players_ratings.csv", index=False)
        NP.reset_taken()
        r2 = random.Random(2)
        again = {NP.pick_name(r2) for _ in range(300)}                        # même graine : les premiers tirages sont des noms déjà pris
        self.assertTrue(again.isdisjoint(existing))

    def test_origins_are_diverse(self):
        r = random.Random(3)
        names = [NP.pick_name(r) for _ in range(6000)]
        lasts = {n.split("  ")[0] for n in names}
        for origin in ("hispanic", "polynesian", "west_african", "german_dutch", "east_asian", "slavic", "italian"):
            self.assertTrue(lasts & {x.upper() for x in NP.POOLS[origin]["last"]}, origin)
        share_hispanic = sum(n.split("  ")[0] in {x.upper() for x in NP.POOLS["hispanic"]["last"]} for n in names) / len(names)
        self.assertTrue(0.04 < share_hispanic < 0.12)
        anglo_firsts = set(NP.POOLS["anglo"]["first"])
        self.assertTrue(sum(n.split("  ")[1] not in anglo_firsts for n in names) / len(names) > 0.4)       # beaucoup de prénoms non anglo-américains

    def test_flat_lists_for_coaches_and_gms(self):
        firsts, lasts = NP.flat_lists()
        self.assertGreater(len(set(lasts)), 1500)
        self.assertGreater(len(set(firsts)), 600)
        self.assertTrue(all(x == x.upper() for x in lasts))


if __name__ == "__main__":
    unittest.main()
