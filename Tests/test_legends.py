"""
Prospects emblématiques (Draft/legends.py) : fiches, arrivée dans une classe, traits cachés, sauvegardes, presse.
    python -m unittest Tests.test_legends -v
"""
import contextlib
import io
import os
import shutil
import sys
import tempfile
import unittest
import warnings
from unittest import mock

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from Draft import espn, generate_all_prospects as G, generate_prospects_potential as P, legends as L  # noqa: E402
from Draft.generate_prospects.pool import BASE_COUNTS  # noqa: E402
from FootballEngine import knowledge as KN  # noqa: E402
from Game import conduct, make_base, news_series as NS, presets  # noqa: E402
from utils import name_pools  # noqa: E402

warnings.filterwarnings("ignore")


def world(folder):
    """Copie des données dont la génération d'une classe a besoin."""
    for d in ("Players", "Draft", "Teams", "Coaches"):
        shutil.copytree(os.path.join(ROOT, d), os.path.join(folder, d), ignore=shutil.ignore_patterns("*.py", "__pycache__", "*.xlsx", "legends_seen.csv", "hidden_traits.csv", "legends.csv"))


def new_class(year, legends=True):
    name_pools.reset_taken()
    with contextlib.redirect_stdout(io.StringIO()):
        G.main(year, legends)
        P.main()
    read = lambda p: pd.read_csv(p, dtype={"player_id": str}).set_index("player_id", drop=False)  # noqa: E731
    return read("Draft/all_prospects_ratings.csv"), read("Draft/all_prospects_potentials.csv")


class Cards(unittest.TestCase):
    def setUp(self):
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(ROOT)

    def test_three_hundred_cards_without_mistake(self):
        self.assertEqual(L.problems(), [])
        self.assertEqual(len(L.cards()), 300)

    def test_positions_follow_the_size_of_a_class(self):
        have, total = L.cards()["position"].value_counts(), sum(BASE_COUNTS.values())
        for pos, n in BASE_COUNTS.items():
            if pos == "FB":                                          # poste ajouté après les 300 fiches : pas encore de fullback de légende
                continue
            self.assertAlmostEqual(have.get(pos, 0), 300 * n / total, delta=3, msg=pos)

    def test_their_names_are_reserved(self):
        name_pools.reset_taken()
        self.assertIn("VANCE  Dario", name_pools._load_taken())
        name_pools.reset_taken()

    def test_two_to_five_per_draft_and_three_on_average(self):
        with mock.patch.object(L, "_known_names", return_value=set()), mock.patch.object(L, "seen", return_value=pd.DataFrame(columns=L.SEEN_COLUMNS)):
            rng = np.random.default_rng(1)
            draws = [L.draw(rng) for _ in range(400)]
        self.assertEqual({len(d) for d in draws}, {2, 3, 4, 5})
        self.assertAlmostEqual(np.mean([len(d) for d in draws]), 3.0, delta=0.15)
        with_link = [d for d in draws if "tre-holloway" in d or "jonah-kitt" in d]
        self.assertGreater(sum("tre-holloway" in d and "jonah-kitt" in d for d in with_link) / len(with_link), 0.4)       # les rivaux arrivent souvent ensemble


class InAClass(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.here, cls.tmp = os.getcwd(), tempfile.mkdtemp()
        os.chdir(cls.tmp)
        world(cls.tmp)
        cls.env = mock.patch.dict(os.environ, {"LEGENDS": ""})
        cls.env.start()
        cls.plain, _ = new_class(2100, legends=False)
        cls.no_trace = not os.path.exists(L.SEEN_PATH)
        cls.classes = [new_class(2101), new_class(2102)]
        cls.ratings, cls.potentials = cls.classes[-1]
        cls.pids = L.seen().query("draft_year == 2102")["player_id"].tolist()

    @classmethod
    def tearDownClass(cls):
        cls.env.stop()
        os.chdir(cls.here)
        shutil.rmtree(cls.tmp, ignore_errors=True)
        name_pools.reset_taken()

    def test_switched_off_the_class_is_ordinary(self):
        self.assertTrue(self.no_trace)
        self.assertFalse(set(self.plain["name"]) & L.names())

    def test_the_class_keeps_its_size(self):
        for ratings, _ in self.classes:
            self.assertEqual(ratings["position"].value_counts().to_dict(), BASE_COUNTS)
            self.assertEqual(ratings["name"].nunique(), len(ratings))
            self.assertFalse(ratings.isna().any().any())

    def test_nobody_comes_twice(self):
        s = L.seen()
        self.assertTrue(s["legend_id"].is_unique)
        self.assertTrue(2 <= len(self.pids) <= 5)
        self.assertFalse(set(s["legend_id"]) & set(L.draw()))

    def test_they_arrive_as_written(self):
        for pid in self.pids:
            card, row = L.card_of(pid), self.ratings.loc[pid]
            self.assertEqual((row["name"], row["position"], row["college"], int(row["age"])), (L.full_name(card), card["position"], card["college"], int(card["age"])))
            self.assertTrue(card["drive_min"] <= row["drive"] <= card["drive_max"])
            self.assertGreaterEqual(self.potentials.loc[pid, "potential_grade"], card["potential_floor"] - 1.5)

    def test_hidden_traits_come_from_the_card(self):
        for pid in self.pids:
            card = L.card_of(pid)
            cons, clutch = KN.hidden_traits(pid)
            for name, v in (("consistency", cons), ("clutch", clutch), ("loyalty", KN.loyalty(pid)), ("leadership", KN.leadership(pid)), ("character", conduct.character_level(pid))):
                self.assertTrue(card[f"{name}_min"] - 0.05 <= v <= card[f"{name}_max"] + 0.05, (name, v))
            self.assertEqual(KN.load_trait_overrides()[pid], (cons, clutch))                       # ce que lit le moteur de match

    def test_a_reused_identifier_loses_its_old_story(self):
        """Les identifiants des prospects jamais signés resservent : la première classe a été remplacée par la seconde."""
        s = L.seen()
        self.assertTrue(s.query("draft_year == 2101")["player_id"].isna().all())
        self.assertEqual(set(pd.read_csv(L.TRAITS_PATH, dtype=str)["player_id"]), set(self.pids))

    def test_the_public_story_hides_every_secret(self):
        for pid in self.pids:
            self.assertEqual(set(L.public(pid)), {"nickname", "hook", "past", "link"})
        self.assertIsNone(L.public("nobody"))
        self.assertEqual(set(L.public_class(self.ratings.index)), set(self.pids))

    def test_the_media_rank_them_and_tell_their_story(self):
        ranks = espn.espn_ranks(espn.espn_scores(self.ratings.reset_index(drop=True), self.potentials.reset_index(drop=True)))
        self.assertTrue(all(p in set(ranks.index.astype(str)) for p in self.pids))
        story = NS._story(self.pids[0])
        self.assertEqual(story["histoire"], L.card_of(self.pids[0])["hook"])
        self.assertEqual(NS._story("nobody"), {})


class Saves(unittest.TestCase):
    def test_who_already_came_belongs_to_the_save_but_the_cards_do_not(self):
        for path in (L.SEEN_PATH, L.TRAITS_PATH):
            self.assertIn(path, presets.STATE_FILES)
            self.assertIn(path, make_base.STATE_AND_RECORDS)
        with tempfile.TemporaryDirectory() as d:
            for f in ("legends.csv", "legends_seen.csv"):
                open(os.path.join(d, f), "w").close()
            self.assertEqual(presets._csvs(d), ["legends_seen.csv"])

    def test_the_setting(self):
        with mock.patch.dict(os.environ, {"LEGENDS": ""}):
            self.assertTrue(L.enabled({}))                                      # une partie en cours reçoit la nouveauté
            self.assertFalse(L.enabled({"legends": False}))
        with mock.patch.dict(os.environ, {"LEGENDS": "off"}):
            self.assertFalse(L.enabled({}))


if __name__ == "__main__":
    unittest.main()
