"""Un concept du joueur posé directement sur la play calling sheet (sans jeu enregistré), et les pointillés des routes à lecture sur son schéma."""
import os
import shutil
import tempfile
import unittest
from unittest import mock

from FootballEngine import adapter, callsheet, custom_play as CP, team_settings as TS
from FootballEngine.ai import validate_off_call
from Game import play_designer, playbook_learning

CHINA = {"name": "China", "depth": "auto", "play_action": False, "rollout": False, "others": "default",
         "roles": [{"who": "bs1", "route": "dig", "need": "any"}, {"who": "bs2", "route": "hitch", "need": "any"}]}
READ = {**CHINA, "name": "Reader", "roles": [{"who": "n1", "route": "option", "need": "any"}, {"who": "n2", "route": "flat", "need": "any"}]}


class ConceptCalls(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.object(TS, "get", lambda team: {"custom_concepts": [CHINA, READ]})
        patch.start()
        self.addCleanup(patch.stop)

    def test_a_concept_is_called_without_a_saved_play(self):
        call = callsheet.to_call({"custom": "@China|11|||right"}, "Browns")
        self.assertEqual((call.custom.concept["name"], call.kind, call.personnel, call.strength), ("China", "pass", "11", "right"))
        validate_off_call(call)

    def test_it_stays_on_the_sheet_and_is_picked(self):
        entry = {"custom": "@China|11|||"}
        sheet = callsheet.validate_sheet({"1st": [entry]})
        self.assertEqual(sheet, {"1st": [entry]})
        self.assertEqual(callsheet.pick(sheet, 1, 10, 30, mock.Mock(choices=lambda a, w: [a[0]]), "Browns").custom.concept["name"], "China")

    def test_a_deleted_concept_is_skipped(self):
        self.assertIsNone(callsheet.custom_play("Browns", "@Gone|11|||"))

    def test_the_formations_offered_all_build(self):
        found = {c["name"]: c for c in play_designer.concept_calls("Browns")}["China"]
        for formation in found["formations"]["11"]:
            self.assertTrue(CP.build(callsheet.custom_play("Browns", f"@China|11|{formation}||")).legal, formation)

    def test_option_branches_are_on_the_diagram(self):
        d = play_designer.concept_call_view({"team": "Browns"}, "@Reader|11|||")["diagram"]
        self.assertTrue(any(r.get("options") for r in d["routes"]))


class ConvertedPlayOnDisk(unittest.TestCase):
    """La conversion passe par la vraie écriture des réglages : le marqueur « converti » doit y survivre."""

    def test_the_converted_flag_is_kept(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        spots = [[s.label, s.group, s.dx, s.dy] for s in CP.from_formation("shotgun", "11")]
        old = {"name": "Old", "play": "smash", "personnel": "11", "snap": "shotgun", "side": "left", "anchor": "snap", "changes": {}, "spots": spots}
        with mock.patch.object(TS, "PATH", os.path.join(folder, "team_settings.json")), mock.patch.object(adapter, "load_call_sheet", lambda *a, **k: {}):
            TS.update("Browns", {"custom_plays": [old]})
            play_designer.convert_plays({"team": "Browns", "year": 2026})
            self.assertTrue(TS.get("Browns")["custom_plays"][0].get("converted"))
            self.assertEqual([p["name"] for p in TS.get("Browns")["custom_procedures"]], ["Old"])


class ProcedureConceptTags(unittest.TestCase):
    """Procédure + concept + tags : ce qui remplace la notion de « play »."""

    def setUp(self):
        self.cfg = {"custom_concepts": [CHINA]}
        spots = [[s.label, s.group, s.dx, s.dy] for s in CP.from_formation("shotgun", "11")]
        self.old = {"name": "China", "concept": CHINA, "anchor": "snap", "play": "intermediate", "personnel": "11", "snap": "shotgun", "side": "left", "choice": 0,
                    "changes": {"SL": "option", "X": "fade_option"}, "spots": spots}
        self.sheet = {"1st": [{"custom": "China"}]}
        for target, name, value in ((TS, "get", lambda team: dict(self.cfg)), (TS, "update", lambda team, fields: self.cfg.update(fields)),
                                    (adapter, "load_call_sheet", lambda year, team, side="offense": self.sheet),
                                    (adapter, "save_call_sheet", lambda year, team, sheet, side="offense": setattr(self, "sheet", callsheet.validate_sheet(sheet)))):
            patch = mock.patch.object(target, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def test_an_own_concept_on_the_sheet_does_not_add_its_generic_play_to_practice(self):
        self.sheet = {"1st": [{"custom": "@China|11"}, {"custom": "@book:smash|11|shotgun"}]}
        self.assertEqual(playbook_learning.sheet_plays({"team": "Browns", "year": 2026}), ["smash"])

    def test_a_tag_changes_the_route_of_a_free_receiver_only(self):
        tagged = callsheet.custom_play("Browns", "@book:smash|11|shotgun|||SL=dig")
        view = play_designer.concept_call_view({"team": "Browns"}, "@book:smash|11|shotgun")
        free = next(iter(view["tags"]))
        call = callsheet.custom_play("Browns", f"@book:smash|11|shotgun|||{free}=dig")
        self.assertEqual(CP.build(call).routes[free], "dig")
        core = next(lab for lab in CP.build(call).core)
        self.assertIsNone(callsheet.custom_play("Browns", f"@book:smash|11|shotgun|||{core}=dig"))
        self.assertTrue(tagged is None or "SL" in view["tags"])

    def test_a_procedure_gives_the_alignment(self):
        self.cfg["custom_procedures"] = [CP.clean_procedure({**self.old, "name": "Trips jet"})]
        call = callsheet.to_call({"custom": "@book:smash|11|proc:Trips jet"}, "Browns")
        validate_off_call(call)
        self.assertEqual(call.play, "smash")
        self.assertIsNone(callsheet.custom_play("Browns", "@book:smash|12|proc:Trips jet"))

    def test_an_old_play_becomes_procedure_concept_and_tags(self):
        self.cfg["custom_plays"] = [self.old]
        before = CP.build(callsheet.custom_play("Browns", "China")).routes
        play_designer.convert_plays({"team": "Browns", "year": 2026})
        ref = self.sheet["1st"][0]["custom"]
        self.assertEqual(ref, "@China|11|proc:China|||SL=option&X=fade_option|left")
        self.assertEqual(CP.build(callsheet.custom_play("Browns", ref)).routes, before)
        self.assertEqual([p["name"] for p in self.cfg["custom_procedures"]], ["China"])
        self.assertTrue(self.cfg["custom_plays"][0]["converted"])             # rien n'est effacé
        play_designer.convert_plays({"team": "Browns", "year": 2026})
        self.assertEqual(len(self.cfg["custom_procedures"]), 1)


if __name__ == "__main__":
    unittest.main()
