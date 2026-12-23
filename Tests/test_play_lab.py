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

    def test_beater_tags_follow_the_call(self):
        self.assertEqual(L.beater_tags(("cover_2", "none")), (None, "cover_2_beater"))
        self.assertEqual(L.beater_tags(("man", "none")), (None, "man_beater"))
        self.assertEqual(L.beater_tags(("cover_6", "none")), (None, "zone_beater"))
        self.assertEqual(L.beater_tags(("cover_3", "lb")), (None, "cover_3_beater", "blitz_beater"))

    def test_every_beater_tag_is_one_the_game_knows(self):
        from FootballEngine.playbook import OFFENSE_TAGS, COVERAGES, BLITZES
        for c in COVERAGES:
            for b in BLITZES:
                for t in L.beater_tags((c, b)):
                    self.assertTrue(t is None or t in OFFENSE_TAGS, (c, b, t))

    def test_a_run_carries_no_tag(self):
        with self.assertRaises(ValueError):
            L.tag_swing("inside_center", ("cover_3", "none"), 4)

    def test_the_right_tag_helps_the_wrong_one_costs(self):
        plays = ["slant", "smash", "all_curls", "angle", "dagger", "four_verticals"]
        plays = [p for p in plays if p in L.supported()][:4]
        rows = [L.tag_swing(p, c, 40) for p in plays for c in (("cover_2", "none"), ("cover_3", "none"), ("man", "none"))]
        gain = sum(r["gain"] for r in rows) / len(rows)
        cost = sum(r["cost"] for r in rows) / len(rows)
        self.assertGreater(gain, 0.3)
        self.assertLess(gain, L.TAG_GAIN_MAX)
        self.assertGreater(cost, 0.0)

    def test_prepared_pass_uses_an_offense_tag(self):
        r = L.prepared("slant", 12)
        self.assertIn("off_tag", r)
        self.assertEqual(L.prepared("inside_center", 12)["off_tag"], None)

    def test_custom_play_takes_a_tag(self):
        from Tests.test_custom_play import smash
        call = ("cover_3", "none")
        plain = L.sample("smash", call, 160, custom=smash(), drill=L.WORKED)
        tagged = L.sample("smash", call, 160, custom=smash(), drill=L.WORKED, off_tag="cover_3_beater")
        self.assertNotEqual(plain, tagged)
        self.assertGreater(sum(tagged), sum(plain))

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
            self.assertIn(t["tag"], L.OFFENSE_TAGS)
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
