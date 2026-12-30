"""Health check : rating des QB (niveau, écart, lien avec la note) et alertes."""
import os
import sys
import tempfile
import unittest

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from Game import health_checks as H  # noqa: E402
from Game import stats  # noqa: E402


class QBHealth(unittest.TestCase):
    def setUp(self):
        self.old, self.dir = os.getcwd(), tempfile.TemporaryDirectory()
        os.chdir(self.dir.name)
        os.makedirs("Games/2030")
        os.makedirs("Players")

    def tearDown(self):
        os.chdir(self.old)
        self.dir.cleanup()

    def season(self, yards, notes):
        rows = [dict(dict.fromkeys(stats.COUNTING, 0), game_id=g, player_id=f"Q{i}", name=f"Q{i}", team=f"T{i}", position="QB", pass_att=30, pass_cmp=20, pass_yds=y, pass_td=1, int_thrown=1)
                for i, y in enumerate(yards) for g in range(4)]
        rows.append(dict(rows[0], game_id=0, player_id="SUB", name="SUB", pass_att=2, pass_cmp=2, pass_yds=90, pass_td=2, int_thrown=0))      # remplaçant : trop peu de passes
        pd.DataFrame(rows).to_csv("Games/2030/player_stats.csv", index=False)
        pd.DataFrame({"player_id": [f"Q{i}" for i in range(len(notes))] + ["SUB"], "grade": list(notes) + [50]}).to_csv("Players/all_players_ratings.csv", index=False)
        return H._qb_metrics(2030)

    def test_note_and_rating_agree(self):
        m = self.season(range(150, 250, 10), range(70, 90, 2))
        self.assertGreater(m["qb_rating_note_corr"], 0.95)
        self.assertEqual(m["qb_rating_max_note"], 88)
        self.assertLess(m["qb_rating_max"], 130)                      # le remplaçant à 2 passes n'est pas classé

    def test_note_and_rating_disagree(self):
        self.assertLess(self.season(range(150, 250, 10), range(90, 70, -2))["qb_rating_note_corr"], -0.95)

    def test_alerts(self):
        bad = pd.DataFrame({"year": [2030, 2031], "qb_rating_max": [148.0, 112.0], "qb_rating_max_note": [79.0, 90.0], "qb_rating_note_corr": [0.1, 0.1], "qb_rating_std": [18.0, 18.0]})
        text = "\n".join(H.extra_alerts(bad))
        self.assertIn("Passer rating too high in 2030: 148 by a quarterback noted 79", text)
        self.assertNotIn("in 2031", text)
        self.assertIn("Correlation between a quarterback's note", text)
        self.assertIn("Spread of passer ratings", text)
        good = pd.DataFrame({"year": [2030], "qb_rating_max": [114.0], "qb_rating_note_corr": [0.5], "qb_rating_std": [12.0], "qb_rating_mean": [92.0], "qb_low_note_high_rating": [0]})
        self.assertFalse([a for a in H.extra_alerts(good) if "rating" in a.lower()])


if __name__ == "__main__":
    unittest.main()
