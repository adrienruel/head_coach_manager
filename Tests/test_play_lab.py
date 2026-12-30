"""Banc de test d'un jeu (moteur 2D).
    python -m unittest Tests.test_play_lab -v
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import play_lab as L  # noqa: E402


class Lab(unittest.TestCase):
    def test_every_supported_play_has_a_look(self):
        for play in L.supported():
            L._look(play)

    def test_same_draws_give_same_values(self):
        for play in ("slant", "inside_center"):
            self.assertEqual(L.sample(play, ("cover_3", "none"), 8), L.sample(play, ("cover_3", "none"), 8))

    def test_verdict(self):
        self.assertEqual(L.verdict("pass", 8.0, 8.0), "too_strong")
        self.assertEqual(L.verdict("pass", 8.0, 5.9), "ok")           # le jeu médian du livre contre une défense qui l'attend vaut environ 2,8
        self.assertEqual(L.verdict("pass", 3.0, 3.0), "bad")
        self.assertEqual(L.verdict("run", 2.0, 0.5), "bad")
        self.assertEqual(L.verdict("run", 6.0, 0.5), "ok")


class Tags(unittest.TestCase):
    """Tags offensifs (« cover 2 beater »...) dans le banc de test : choisis au mieux par l'attaque, bornés pour que le jeu ne devienne pas hors norme."""

    def test_the_offense_only_chooses_its_protection(self):
        self.assertEqual(L.protections(("cover_2", "none")), (None,))
        self.assertEqual(L.protections(("cover_3", "lb")), (None, "blitz_beater"))

    def test_the_book_is_labelled_by_what_the_field_showed(self):
        """Une étiquette du livre = au moins un yard de mieux que d'habitude contre cette défense, dans les mesures enregistrées."""
        from FootballEngine import concepts, playbook
        plays = playbook.PASS_MATCHUPS["plays"]
        self.assertEqual({p for p in L.supported() if p in playbook.PASS_CONCEPTS}, set(plays))
        for pid, gaps in plays.items():
            for k in concepts.beats(pid):
                self.assertGreaterEqual(gaps[k], 0.98, (pid, k))

    def test_prepared_pass_uses_an_offense_tag(self):
        r = L.prepared("slant", 12)
        self.assertIn("off_tag", r)
        self.assertEqual(L.prepared("inside_center", 12)["off_tag"], None)

    def test_a_label_does_not_help_the_play(self):
        """« Cover 3 beater » est une étiquette : la même action se joue à l'identique avec ou sans elle."""
        from Tests.test_custom_play import smash
        call = ("cover_3", "none")
        self.assertEqual(L.sample("smash", call, 40, custom=smash(), drill=L.WORKED),
                         L.sample("smash", call, 40, custom=smash(), drill=L.WORKED, off_tag="cover_3_beater"))

    def test_the_measured_label_is_saved_with_the_play(self):
        from dataclasses import replace
        from FootballEngine import custom_play as CP
        from Tests.test_custom_play import smash
        d = CP.to_dict(replace(smash(), beats=("cover_2", "blitz")))
        self.assertEqual(CP.from_dict(d).beats, ("cover_2", "blitz"))
        self.assertEqual(CP.from_dict({**d, "beats": ["cover_9"]}).beats, ())
        self.assertIsNone(CP.from_dict({k: v for k, v in d.items() if k != "beats"}).beats)

    def test_grade_of_a_custom_play_reports_its_tag(self):
        from Tests.test_custom_play import smash
        g = L.grade("smash", 12, smash())
        self.assertIn(g["verdict"], ("ok", "bad", "too_strong"))
        self.assertIn("off_tag", g)

    def test_profile_tags_what_a_play_beats(self):
        r = L.profile("pa_post", 60)
        self.assertLessEqual(len([t for t in r["tags"] if t["kind"] == "beater"]), L.TAG_MAX_EACH)
        for t in r["tags"]:
            self.assertGreaterEqual(abs(t["gain"]), L.TAG_MIN_GAIN)
            self.assertIn(t["against"], (*L.COVERAGES, "blitz"))
        self.assertEqual(set(r["values"]), set(L.COVERAGES) | {"blitz"})

    def test_profile_of_a_run_only_looks_at_the_blitz(self):
        r = L.profile("inside_center", 30)
        self.assertEqual(set(r["values"]), {"cover_3", "blitz"})
        self.assertTrue(all(t["tag"] == "blitz_beater" for t in r["tags"]))

    def test_check_carries_the_profile(self):
        from Tests.test_custom_play import smash
        self.assertIn("tags", L.check(smash(), 12)["profile"])


if __name__ == "__main__":
    unittest.main()
