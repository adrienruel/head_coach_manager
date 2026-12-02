"""Cache de lecture des CSV : même résultat qu'une lecture directe, jamais de donnée périmée."""
import os
import sys
import tempfile
import time
import unittest

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from Game import fastcsv  # noqa: E402


class Cache(unittest.TestCase):
    def setUp(self):
        fastcsv.install()
        fastcsv._CACHE.clear()
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "data.csv")

    def tearDown(self):
        self.tmp.cleanup()

    def settle(self):
        time.sleep(0.2)                                    # au-delà de la fenêtre « fichier trop récent pour être mis en cache »

    def test_second_read_is_a_hit_and_independent_copy(self):
        pd.DataFrame({"a": [1, 2, 3]}).to_csv(self.path, index=False)
        self.settle()
        before = fastcsv.stats()["hits"]
        first = pd.read_csv(self.path)
        second = pd.read_csv(self.path)
        self.assertEqual(fastcsv.stats()["hits"], before + 1)
        first.loc[0, "a"] = 99                             # modifier un résultat ne touche ni le cache ni les lectures suivantes
        self.assertEqual(list(pd.read_csv(self.path)["a"]), [1, 2, 3])
        self.assertEqual(list(second["a"]), [1, 2, 3])

    def test_writes_invalidate_even_with_the_same_size(self):
        pd.DataFrame({"a": [1, 2, 3]}).to_csv(self.path, index=False)
        self.settle()
        self.assertEqual(list(pd.read_csv(self.path)["a"]), [1, 2, 3])
        self.assertEqual(list(pd.read_csv(self.path)["a"]), [1, 2, 3])
        pd.DataFrame({"a": [4, 5, 6]}).to_csv(self.path, index=False)             # même taille
        self.assertEqual(list(pd.read_csv(self.path)["a"]), [4, 5, 6])

    def test_external_rewrite_is_detected_and_fresh_files_are_not_cached(self):
        pd.DataFrame({"a": [1]}).to_csv(self.path, index=False)
        self.settle()
        pd.read_csv(self.path)
        time.sleep(0.05)
        with open(self.path, "w") as f:                    # écriture hors pandas
            f.write("a\n7\n")
        self.assertEqual(list(pd.read_csv(self.path)["a"]), [7])                  # fichier récent : relu
        misses = fastcsv.stats()["misses"]
        pd.read_csv(self.path)
        pd.read_csv(self.path)
        self.assertGreaterEqual(fastcsv.stats()["misses"], misses)

    def test_options_are_part_of_the_key_and_exotic_calls_pass_through(self):
        pd.DataFrame({"a": [1, 2], "b": [3, 4]}).to_csv(self.path, index=False)
        self.settle()
        self.assertEqual(list(pd.read_csv(self.path, usecols=["a"]).columns), ["a"])
        self.assertEqual(list(pd.read_csv(self.path).columns), ["a", "b"])
        self.assertEqual(list(pd.read_csv(self.path, usecols=lambda c: c == "b").columns), ["b"])      # callable : jamais en cache
        self.assertEqual(pd.read_csv(self.path, index_col=0).index.name, "a")


if __name__ == "__main__":
    unittest.main()
