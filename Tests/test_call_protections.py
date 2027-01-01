"""Action du QB, protection et shift choisis à l'appel sur la play calling sheet."""
import unittest
from unittest import mock

from FootballEngine import adapter, assignments, callsheet, custom_play as CP, knowledge, play_lab, team_settings as TS
from Game import play_designer, playbook_learning

CHINA = {"name": "China", "depth": "auto", "play_action": False, "rollout": False, "others": "default",
         "roles": [{"who": "bs1", "route": "dig", "need": "any"}, {"who": "bs2", "route": "hitch", "need": "any"}]}


def ref(concept="book:smash", **kw):
    return callsheet.make_ref(concept=concept, personnel="11", **kw)


def built(name, strength=None):
    cp = callsheet.custom_play("Browns", name)
    return None if cp is None else CP.oriented(cp, strength)


class CallOverrides(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.object(TS, "get", lambda team: {"custom_concepts": [CHINA]})
        patch.start()
        self.addCleanup(patch.stop)

    def test_each_action_changes_what_the_quarterback_does(self):
        for action, (pa, out) in {"pa": (True, False), "sprint": (False, True), "boot": (True, True)}.items():
            for name in ("book:smash", "China"):
                concept = built(ref(name, action=action)).concept
                self.assertEqual((concept.play_action, concept.rollout), (pa, out), (name, action))

    def test_a_book_concept_keeps_its_identity(self):
        self.assertEqual(built(ref(action="pa")).concept.id, "smash")

    def test_the_protection_is_not_mirrored_with_the_play(self):
        left = "custom:slide_left:auto:auto"
        for strength in ("left", "right"):
            self.assertEqual(built(ref(protection=left), strength).concept.protection, left, strength)

    def test_what_makes_no_sense_is_refused_with_the_reason(self):
        for kw, word in (({"protection": "boot"}, "roll out"), ({"action": "sprint", "protection": "naked"}, "fake"),
                         ({"concept": "book:screen", "action": "pa"}, ""), ({"concept": "book:sprint_out", "action": "pa"}, "quarterback")):
            why = []
            self.assertIsNone(callsheet.concept_play("Browns", ref(**kw), why), kw)
            self.assertIn(word, why[0], kw)

    def test_max_protect_is_ignored_on_a_run(self):
        self.assertIsNotNone(callsheet.custom_play("Browns", ref("book:inside_left", protection="max")))

    def test_a_shift_is_called_on_a_pass_and_on_a_run(self):
        for name in ("book:smash", "book:inside_left"):
            for shift in ("rule:trade", "from:bounce", "to:trips"):
                play = built(ref(name, formation="shotgun", shift=shift))
                self.assertTrue(play.legal and play.start, (name, shift))

    def test_the_diagram_shows_the_quarterback_and_the_choices(self):
        view = play_designer.concept_call_view({"team": "Browns"}, ref(action="boot"))
        self.assertTrue(any(r["label"] == "QB" for r in view["diagram"]["routes"]))
        self.assertTrue(view["actions"] and view["protections"] and view["shifts"])
        self.assertEqual(play_designer.concept_call_view({"team": "Browns"}, ref("book:inside_left"))["actions"], [])

    def test_both_engines_play_it(self):
        cp = callsheet.custom_play("Browns", ref(action="boot", protection="naked"))
        self.assertEqual(len(play_lab.sample("smash", ("cover_3", "none"), 3, custom=cp)), 3)



class ProtectionMastery(unittest.TestCase):
    """La protection choisie s'apprend comme un jeu, à part du concept."""

    def setUp(self):
        patch = mock.patch.object(TS, "get", lambda team: {"custom_concepts": [CHINA]})
        patch.start()
        self.addCleanup(patch.stop)

    def test_the_sheet_teaches_the_protection_with_the_concept(self):
        sheet = {"1st": [{"custom": ref(protection="custom:slide_left:auto:auto")}, {"custom": ref("China", protection="max")}]}
        with mock.patch.object(adapter, "load_call_sheet", lambda year, team: sheet):
            plays = playbook_learning.sheet_plays({"team": "Browns", "year": 2026})
        self.assertEqual(plays, ["smash", "prot:slide", "prot:max"])
        self.assertEqual(playbook_learning.play_label("prot:slide"), "Slide protection")

    def test_the_line_learns_it_like_a_play_and_the_receivers_do_not(self):
        self.assertTrue(assignments.skills_for("OL", "prot:slide"))
        self.assertEqual(knowledge.unworked(5, 70, "OL", "prot:slide"), 0.0)
        book = playbook_learning.Book(playbook_learning.offense_players())
        pos = book._pos
        lineman, receiver = (next(p for p, x in pos.items() if x == position) for position in ("OL", "WR"))
        before = book.get(lineman, "prot:slide")
        book.learn(lineman, "prot:slide", 0.2)
        book.learn(receiver, "prot:slide", 0.2)
        self.assertGreater(book.get(lineman, "prot:slide"), before)
        self.assertNotIn((receiver, "prot:slide"), book.worked)

    def test_a_concept_that_needs_its_play_action_keeps_it(self):
        why = []
        self.assertIsNone(callsheet.concept_play("Browns", ref("book:pa_post", action="sprint"), why))
        self.assertIn("needs its play action", why[0])
        self.assertTrue(built(ref("book:pa_post", action="boot")).legal)
        view = play_designer.concept_call_view({"team": "Browns"}, ref("book:pa_post"))
        self.assertEqual([a["id"] for a in view["actions"]], ["boot"])
        self.assertTrue(view["protections"])

if __name__ == "__main__":
    unittest.main()
