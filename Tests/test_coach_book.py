"""Playbook personnel des coachs, film et renouvellement (FootballEngine/coach_book.py, film.py, Game/film_view.py)."""
import os
import random
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from FootballEngine import ai, coach_book as CB, film as F, schemes as SCH
from FootballEngine.playbook import COVERAGES, PASS_CONCEPTS, RUN_PLAYS
from FootballEngine.roster import Coach


def oc(name="Ada", q=70.0, scheme="West Coast"):
    return Coach(name=name, scheme=scheme, play_calling=q, gameplanning=q)


def event(play, yards=5, sit=None, off="A", dfn="B", cov="cover_3", score=None, kind=None):
    return {"type": kind or ("pass" if play in PASS_CONCEPTS else "run"), "result": "complete", "yards": yards, "offense_call": {"play": play, **({"sit": sit} if sit else {})},
            "defense_call": {"coverage": cov, "blitz": "none"}, "situation": {"offense": off, "defense": dfn, "score": score or {"A": 21, "B": 10}}}


class Files(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        for mod in (CB, F):
            p = mock.patch.object(mod, "PATH", os.path.join(d.name, mod.__name__.split(".")[-1] + ".json"))
            p.start()
            self.addCleanup(p.stop)
            mod._CACHE["key"] = None
            self.addCleanup(mod._CACHE.update, key=None)


class Book(Files):
    def test_every_coach_has_his_own_book(self):
        a, b = CB.of("off", oc("Ada")), CB.of("off", oc("Bob"))
        self.assertEqual(a, CB.of("off", oc("Ada")))
        self.assertNotEqual(a["fav"], b["fav"])
        for book in (a, b):
            self.assertTrue(8 <= len(book["fav"]) <= 12)
            self.assertTrue(1 <= len(book["habits"]) <= 3)
            self.assertTrue(all(h["play"] in PASS_CONCEPTS or h["play"] in RUN_PLAYS for h in book["habits"]))

    def test_all_schemes_give_a_book(self):
        for name in SCH.OFFENSE_SCHEMES:
            self.assertTrue(CB.born("off", oc(scheme=name))["fav"], name)
        for name in SCH.DEFENSE_SCHEMES:
            b = CB.born("def", oc(scheme=name))
            self.assertEqual(len(b["fav"]), 2, name)
            self.assertTrue(set(b["fav"]) <= set(COVERAGES))

    def test_favorites_and_habits_show_in_the_calls(self):
        c = oc("Ada")
        book = {**CB.born("off", c), "habits": [{"when": "third_short", "play": "power_right", "p": 0.6}]}
        CB.write({"off|Ada": {**book, "scheme": c.scheme}})
        o = ai.OffenseAI(c, Coach(), random.Random(3))
        o.sit = "third_short"
        s = ai.State(3, 1, 45, 2, 600, 0, 50)
        n = sum(o.call(s, ai.Tendencies(), "X", Coach(), {}).play == "power_right" for _ in range(300))
        self.assertTrue(130 < n < 230, n)
        o.hide(0.9)
        self.assertLess(sum(o.call(s, ai.Tendencies(), "X", Coach(), {}).play == "power_right" for _ in range(300)), 60)          # présaison : il cache son habitude

    @mock.patch("FootballEngine.coach_lab.invent", lambda *a, **k: None)
    def test_a_good_coach_renews_worn_plays_faster(self):
        def changed(q):
            c, n = oc("Ada", q), 0
            for i in range(40):
                b = CB.renew("off", c, lambda k: 0.35, lambda s: 0.5, random.Random(i))
                n += len(b["new"]) if b else 0
            return n
        self.assertGreater(changed(90), 1.5 * changed(50))
        self.assertIsNone(CB.renew("off", oc("Ada", 90), lambda k: 0.0, lambda s: 0.0, random.Random(1)))


class Lab(Files):
    def test_a_coach_invents_a_legal_play_and_calls_it(self):
        from FootballEngine import coach_lab as LAB, custom_play as CP
        c = oc("Ada Love", 80)
        book = CB.of("off", c)
        cp = next(x for x in (LAB.draw(random.Random(i), c, book["forms"], book["fav"], book["fav"][:3]) for i in range(20)) if x)
        self.assertTrue(CP.build(cp).legal)
        from FootballEngine import custom_concept as CC
        key = CC.concept_id(cp.concept)
        CB.write({"off|Ada Love": {**book, "scheme": c.scheme, "habits": [], "own": [{"play": CP.to_dict(cp), "key": key, "yards": 8.0}]}})
        o, s = ai.OffenseAI(c, Coach(), random.Random(3)), ai.State(2, 6, 45, 2, 600, 0, 50)
        o.know = lambda k: 80.0
        calls = [o.call(s, ai.Tendencies(), "X", Coach(), {}) for _ in range(400)]
        mine = [x for x in calls if x.custom]
        self.assertTrue(3 <= len(mine) <= 40, len(mine))
        ai.validate_off_call(mine[0])

    def test_a_sharp_coach_judges_his_own_play_better(self):
        from FootballEngine import coach_lab as LAB
        reps = []
        with mock.patch.object(LAB, "rehearse", lambda cp, seed, n: reps.append(n) or {"cover_3": 9.0, "cover_1": 5.0, "cover_2": 9.0, "cover_4": 9.0, "man": 6.0}):
            for q in (45, 90):
                c = oc("Ada Love", q)
                book = CB.of("off", c)
                made = LAB.invent(c, book, [], random.Random(5))
                self.assertGreater(LAB.fits(made, {"cover_3": 1.0}, q), 1.0)
                self.assertLess(LAB.fits(made, {"cover_1": 1.0}, q), 1.0)
        self.assertGreater(reps[-1], 2 * reps[0])                                    # gameplanning : il répète plus avant de juger
        self.assertGreater(len(reps), 3)                                             # play calling : il essaie plus d'idées
        self.assertTrue(LAB.flopped(30, 10) and not LAB.flopped(90, 10) and not LAB.flopped(3, 2))

    def test_a_created_play_fools_a_weak_analyst_longer(self):
        c = {"plays": {"custom:X:1": [6, 40], "slant": [6, 40]}}
        self.assertGreater(F.known(c, "custom:X:1", 90), F.known(c, "slant", 90))
        self.assertLess(F.known(c, "custom:X:1", 45), F.known(c, "slant", 45))

    def test_new_on_film_means_already_played(self):
        c = {"plays": {"slant": [2, 10], "mesh": [30, 180]}, "first": {"slant": 9, "mesh": 1}, "seen": 10}
        self.assertTrue(F.fresh(c, "slant"))
        self.assertFalse(F.fresh(c, "mesh"))
        self.assertFalse(F.fresh(c, "yankee"))                                       # jamais joué : on ne peut pas le savoir


class Film(Files):
    def games(self, n, play="slant", per=3, **k):
        a = {"A": {"OC": oc("Ada"), "DC": oc("Dan", scheme="Tampa 2")}, "B": {"OC": oc("Bob"), "DC": oc("Eve", scheme="Tampa 2")}}
        F.update([[event(play, **k) for _ in range(per)] for _ in range(n)], a)
        return F.card("off", oc("Ada"))

    def test_novice_has_no_film(self):
        self.assertEqual(F.card("off", oc("Nobody")), {})
        self.assertEqual(F.known({}, "slant"), 0.0)
        self.assertIsNone(F.tell({}, "third_short"))

    def test_a_repeated_play_is_known_after_a_few_games(self):
        c = self.games(1)
        first = F.known(c, "slant")
        c = self.games(5)
        self.assertLess(first, 0.10)
        self.assertGreater(F.known(c, "slant"), 0.18)
        self.assertGreater(F.known(c, "slant", 90), F.known(c, "slant", 45))
        self.assertEqual(F.known(c, "mesh"), 0.0)                                    # un jeu neuf : personne ne le connaît

    def test_a_play_that_works_is_studied_more(self):
        good, bad = {"plays": {"slant": [20, 200]}}, {"plays": {"slant": [20, 60]}}
        self.assertGreater(F.known(good, "slant"), F.known(bad, "slant"))

    def test_half_is_forgotten_in_the_offseason(self):
        c = self.games(10)
        F.new_season()
        self.assertAlmostEqual(F.card("off", oc("Ada"))["plays"]["slant"][0], c["plays"]["slant"][0] / 2)

    def test_a_habit_is_read_then_punished_or_exploited(self):
        c = self.games(6, play="power_right", per=2, sit="third_short")
        t = F.tell(c, "third_short", 80)
        self.assertEqual(t["play"], "power_right")
        self.assertGreater(F.expected(t, "power_left")[0], 0.3)
        self.assertEqual(F.expected(t, "slant")[0], 0.0)
        self.assertGreater(F.expected(t, "slant")[1], 0.1)

    def test_preseason_counts_half(self):
        table = {"A": {"OC": oc("Ada")}}
        F.update([[event("slant")] * 4], table, preseason=True)
        c = F.card("off", oc("Ada"))
        self.assertEqual((c["plays"]["slant"][0], c["g"]), (2.0, 0))


if __name__ == "__main__":
    unittest.main()
