"""La revue des attributs (FootballEngine/attribute_lab.py) : chaque note doit servir à quelque chose, les notes maîtresses doivent peser, aucune ne doit tout écraser."""
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import attribute_lab as A  # noqa: E402

# les notes maîtresses, rejouées à chaque fois : (poste, note, passe ou course, yards au moins)
KEYS = (("QB", "accuracy", "pass", 1.0), ("WR", "route running", "pass", 0.5), ("OL", "pass_block_footwork", "pass", 0.4), ("CB", "speed", "pass", 0.6),
        ("RB", "speed", "run", 0.3), ("OL", "run_block_strength", "run", 0.4), ("DL", "block_shedding", "run", 0.2), ("LB", "awareness", "run", 0.3))
HEAVIEST, HEAVIEST_QB = 4.0, 5.0            # yards par action : aucune note seule ne doit valoir plus entre un joueur à +15 et un joueur à -15 ; le QB touche toutes les passes, les siennes pèsent plus


class Attributes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(A.DATA, encoding="utf-8") as f:
            cls.data = json.load(f)

    def test_every_rating_of_the_game_is_reviewed(self):
        self.assertEqual({p: set(v) for p, v in self.data.items()}, {p: set(v) for p, v in A.RATED.items()})

    def test_no_rating_is_useless(self):
        self.assertEqual([(p, a) for p, v in self.data.items() for a, c in v.items() if A.level(c) == "none"], [])

    def test_no_rating_crushes_the_others(self):
        for p, v in self.data.items():
            for a, c in v.items():
                self.assertLess(max(c["pass"], c["run"]), HEAVIEST_QB if p == "QB" else HEAVIEST, (p, a))

    def test_the_key_ratings_still_pay_on_the_field(self):
        for pos, attr, kind, least in KEYS:
            self.assertGreater(A.worth(pos, attr, 60, (kind,))[kind], least, (pos, attr))

    def test_the_page_has_a_cell_per_rating(self):
        with tempfile.TemporaryDirectory() as d:
            with open(A.page(os.path.join(d, "a.html")), encoding="utf-8") as f:
                html = f.read()
        self.assertEqual(html.count("<td class="), sum(len(v) for v in A.RATED.values()))


if __name__ == "__main__":
    unittest.main()
