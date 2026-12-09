import os
import unittest
from unittest import mock

import pandas as pd

from Game import news, news_series as NS

LONG = "Trammell et Campbell dominent le classement. " * 20
FACTS = {"annee": 2027, "_cite": ["Trammell", "Campbell"], "valeur": 12.5}
SPEC = {"label": "Test", "prompt": lambda f, p: "écris", "template": lambda f, p: ("Gabarit", "Texte automatique Trammell Campbell."), "min_words": 80, "keep": ("valeur",)}
PERSONA = {"name": "A B", "role": "journaliste", "outlet": "Journal", "style": "neutre"}


class Validation(unittest.TestCase):
    def test_valid_text(self):
        self.assertTrue(news.validate(LONG, FACTS)[0])

    def test_missing_names_and_foreign_numbers_are_refused(self):
        ok, why = news.validate("Trammell seul. " * 40, FACTS)
        self.assertFalse(ok)
        self.assertIn("Campbell", " ".join(why))
        ok, why = news.validate(LONG + " Il a marqué 99 points.", FACTS)
        self.assertFalse(ok)
        self.assertIn("99", " ".join(why))
        self.assertTrue(news.validate(LONG + " Il vaut 12 millions.", FACTS)[0])      # 12 figure dans le dossier

    def test_too_short_is_refused(self):
        self.assertFalse(news.validate("Trammell Campbell", FACTS)[0])


class Writing(unittest.TestCase):
    def test_template_when_llm_is_down(self):
        with mock.patch.object(news, "llm_available", lambda: False):
            title, body, source, model, notes = news.make_article(SPEC, FACTS, PERSONA, None, True)
        self.assertEqual((title, source), ("Gabarit", "template"))

    def test_no_llm_call_when_ai_is_not_wanted(self):
        with mock.patch.object(news, "llm_available", lambda: True), mock.patch.object(news, "llm_generate") as gen:
            self.assertEqual(news.make_article(SPEC, FACTS, PERSONA, None, False)[2], "template")
        gen.assert_not_called()

    def test_invalid_llm_text_is_retried_then_replaced(self):
        calls = []
        with mock.patch.object(news, "llm_available", lambda: True), mock.patch.object(news, "llm_generate", lambda s, p, n=0: calls.append(1) or "Titre\n\nSeulement Trammell."):
            _, _, source, _, notes = news.make_article(SPEC, FACTS, PERSONA, None, True)
        self.assertEqual((len(calls), source, len(notes)), (2, "template", 2))

    def test_valid_llm_text_is_kept(self):
        with mock.patch.object(news, "llm_available", lambda: True), mock.patch.object(news, "llm_generate", lambda s, p, n=0: "## Un titre\n\n" + LONG):
            title, _, source, _, _ = news.make_article(SPEC, FACTS, PERSONA, None, True)
        self.assertEqual((title, source), ("Un titre", "llm"))

    def test_short_comment_has_no_title(self):
        spec = {**SPEC, "short": True, "min_words": 5}
        with mock.patch.object(news, "llm_available", lambda: True), mock.patch.object(news, "llm_generate", lambda s, p, n=0: "Trammell et Campbell, quel choix pour cette équipe ce soir."):
            title, body, source, _, _ = news.make_article(spec, FACTS, PERSONA, None, True)
        self.assertEqual((title, source), ("", "llm"))


class Setting(unittest.TestCase):
    def setUp(self):
        self.old = os.environ.pop("NEWS_MODE", None)

    def tearDown(self):
        os.environ.pop("NEWS_MODE", None)
        if self.old is not None:
            os.environ["NEWS_MODE"] = self.old

    def test_mode_follows_the_save_and_defaults_to_ai(self):
        self.assertEqual(news.mode({"team": "Bears"}), "ai")
        self.assertEqual(news.mode({"team": "Bears", "news": {"mode": "template"}}), "template")
        self.assertEqual(news.mode({"team": "Bears", "news": {"mode": "off"}}), "off")

    def test_off_without_a_user_team_or_with_the_environment_switch(self):
        self.assertEqual(news.mode({"team": None}), "off")                 # simulations sans interface
        os.environ["NEWS_MODE"] = "off"
        self.assertEqual(news.mode({"team": "Bears"}), "off")

    def test_disabled_news_enqueue_nothing(self):
        save = {"year": 2027, "team": "Bears", "news": {"mode": "off"}}
        with mock.patch.dict(NS.SERIES, {"t": SPEC | {"facts": lambda s, c, p: FACTS}}):
            self.assertFalse(news.enqueue(save, "t", "k"))
        self.assertEqual(news._jobs.qsize(), 0)

    def test_template_mode_writes_without_the_llm_and_only_once(self):
        save = {"year": 2027, "team": "Bears", "news": {"mode": "template"}, "phase": "draft"}
        spec = SPEC | {"facts": lambda s, c, p: FACTS}
        with mock.patch.dict(NS.SERIES, {"t": spec}), mock.patch.dict(NS.PERSONAS, {"t": [PERSONA]}), mock.patch.object(news, "llm_generate") as gen:
            self.assertTrue(news.enqueue(save, "t", "k"))
            news._jobs.join()
            self.assertTrue(news.drain(save))
            self.assertFalse(news.enqueue(save, "t", "k"))                 # même clé : une seule fois
        gen.assert_not_called()
        art = save["news"]["articles"][0]
        self.assertEqual((art["source"], art["series"], art["keep"]), ("template", "t", {"valeur": 12.5}))

    def test_comments_go_to_the_feed_not_to_the_articles(self):
        save = {}
        news._pending[:] = [{"key": "a", "series": "draft_live", "year": 1, "short": True}, {"key": "b", "series": "x", "year": 1}]
        self.assertTrue(news.drain(save))
        self.assertEqual((len(save["news"]["feed"]), len(save["news"]["articles"])), (1, 1))

    def test_updates_only_every_four_weeks(self):
        with mock.patch.object(news, "enqueue") as q:
            for w in range(1, 9):
                news.on_week({}, w)
        self.assertEqual([c.args[2] for c in q.call_args_list], ["w4", "w8"])


class SeriesTemplates(unittest.TestCase):
    """Les gabarits ne cassent pas sur des dossiers minimaux (pas de données du jeu)."""
    def test_all_templates(self):
        fa = {"annee": 2026, "agents_libres": [{"rang": 1, "nom": "Jean Test", "poste": "QB", "age": 30, "annees_experience": 8, "valeur_marchande_millions": 20.5, "equipes_a_l_affut": ["Bears"]}],
              "equipes_avec_le_plus_de_marge": [{"equipe": "Bears", "marge_millions": 30.0}], "equipes_aux_besoins_criants": [{"equipe": "Jets", "postes": ["QB"]}]}
        self.assertIn("Jean Test", NS.fa_template(fa, None)[1])
        stage = {"etape": "Combine", "les_plus_rapides_40_yards_secondes": [{"nom": "A B", "poste": "WR", "resultat": 4.2, "rang_consensus": 5}]}
        self.assertIn("A B", NS.stage_template(stage, None)[1])
        prev = {"annee": 2026, "mock_draft_final": [{"choix": 1, "equipe": "Bears", "nom": "A B", "poste": "OL", "universite": "Ohio", "age": 21, "besoin_de_l_equipe_au_poste": "besoin"}],
                "meilleur_prospect_par_poste": {"QB": "X Y"}}
        self.assertIn("Bears", NS.preview_template(prev, None)[1])
        deb = {"annee": 2026, "aubaines": [], "paris": [], "meilleures_classes": [{"equipe": "Bears", "note": "A"}], "pires_classes": [{"equipe": "Jets", "note": "D"}],
               "votre_equipe": {"equipe": "Bears", "note": "A", "rang_parmi_les_equipes": 1, "choix": ["n°1 A B (OL)"]}}
        self.assertIn("Votre classe", NS.debrief_template(deb, None)[1])
        live = {"choix": 1, "equipe": "Bears", "joueur": "A B", "poste": "OL", "universite": "Ohio", "lecture": "un choix conforme au consensus", "besoin_de_l_equipe_au_poste": "besoin"}
        self.assertIn("A B", NS.live_template(live, None)[1])


class DebriefFacts(unittest.TestCase):
    def test_steals_reaches_and_grades(self):
        recap = pd.DataFrame([{"pick": i + 1, "round": 1, "team": f"T{i % 3}", "player_id": f"p{i}", "name": f"NOM{i}  Prenom", "position": "QB", "auto": True} for i in range(6)])
        pros = pd.DataFrame({"name": [f"NOM{i}  Prenom" for i in range(6)]}, index=[f"p{i}" for i in range(6)])
        ranks = pd.Series([30, 2, 3, 4, 5, 6], index=pros.index)            # p0 pris n°1 alors que 30e du consensus : un pari
        real = pd.read_csv
        with mock.patch.object(NS, "_espn", lambda save=None: (pros, ranks)), mock.patch.object(NS, "_needs", lambda: {}), \
                mock.patch("pandas.read_csv", lambda p, *a, **k: recap.copy() if str(p) == "Draft/draft_recap.csv" else real(p, *a, **k)), \
                mock.patch("os.path.exists", lambda p: True):
            f = NS.debrief_facts({"year": 2026, "team": "T0"})
        self.assertEqual(f["paris"][0]["nom"], "Prenom Nom0")
        self.assertEqual(len(f["meilleures_classes"]), 3)
        self.assertIn("votre_equipe", f)


def _signing(name, team, salary, market, week=1):
    return {"player_id": name, "name": f"{name.upper()}  Jean", "position": "WR", "team": team, "salary": salary, "years": 3, "bids": 2, "market": market, "week": week}


class FreeAgencyWeeks(unittest.TestCase):
    def test_week_facts_and_template(self):
        last = {"week": 2, "lowered": 3, "signings": [_signing("a", "Bears", 12e6, 10e6), _signing("b", "Jets", 4e6, 8e6)]}
        with mock.patch.object(NS, "_best_unsigned", lambda save, n=5: [{"nom": "Jean Z", "poste": "QB", "age": 30, "valeur_marchande_millions": 3.0}]):
            f = NS.fa_week_facts({"year": 2026, "team": "Bears"}, {"last": last, "weeks": 8})
        self.assertEqual(f["semaine"], 2)
        self.assertEqual(f["plus_gros_mouvements"][0]["lecture"], "au-dessus de sa valeur de marché")
        self.assertEqual(f["vos_signatures"][0]["equipe"], "Bears")
        title, body = NS.fa_week_template(f, None)
        self.assertIn("semaine 2", title)
        self.assertIn("Jean A", body)

    def test_empty_week_has_no_article(self):
        self.assertIsNone(NS.fa_week_facts({"year": 2026}, {"last": {"week": 1, "signings": []}}))

    def test_hook_accumulates_signings_and_adds_a_wrap_when_over(self):
        save = {"year": 2026, "team": "Bears"}
        calls = []
        with mock.patch.object(news, "enqueue", lambda s, kind, key, ctx=None, week=None: calls.append((kind, key))):
            news.on_fa_week(save, {"week": 1, "signings": [_signing("a", "Bears", 1e6, 1e6)]}, 2, False)
            news.on_fa_week(save, {"week": 2, "signings": [_signing("b", "Jets", 2e6, 2e6)]}, 2, True)
        self.assertEqual(calls, [("fa_week", "w1"), ("fa_week", "w2"), ("fa_wrap", "final")])
        self.assertEqual(len(save["news"]["fa_log"]["signings"]), 2)
        with mock.patch.object(NS, "_best_unsigned", lambda save, n=5: []):
            wrap = NS.fa_wrap_facts(save)
        self.assertEqual(wrap["signatures_au_total"], 2)
        self.assertIn("Votre classe" if False else "Free agency 2026", NS.fa_wrap_template(wrap, None)[0])


class DraftFeed(unittest.TestCase):
    def test_feed_is_empty_when_news_are_off_and_filtered_by_year(self):
        self.assertEqual(news.draft_feed({"team": "Bears", "year": 1, "news": {"mode": "off"}}), [])
        save = {"team": "Bears", "year": 2026, "news": {"mode": "template", "feed": [
            {"id": "1", "year": 2026, "series": "draft_live", "body": "x", "tag": "#1 · A", "source": "template"},
            {"id": "2", "year": 2025, "series": "draft_live", "body": "y", "tag": "#1 · B", "source": "llm"}], "articles": []}}
        with mock.patch.dict(os.environ), mock.patch.object(news, "drain", lambda s: False):
            os.environ.pop("NEWS_MODE", None)
            feed = news.draft_feed(save)
        self.assertEqual([c["id"] for c in feed], ["1"])


if __name__ == "__main__":
    unittest.main()
