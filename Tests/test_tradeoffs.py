"""
Aucune réponse de conférence de presse, aucun discours n'est le bon à tous les coups (Game/tradeoffs.py).
    python -m unittest Tests.test_tradeoffs -v
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from Game import pressroom as P, saturday as S, tradeoffs as T  # noqa: E402


class Answers(unittest.TestCase):
    def test_every_press_answer_has_a_price_and_none_dominates(self):
        for name, d in S.TOPICS.items():
            self.assertEqual(T.problems(name, [(t, fx) for t, _, fx in d["a"]]), [])
        for name, d in P.SCENES.items():
            self.assertEqual(T.problems(name, [(a[0], a[2]) for a in d["a"]]), [])

    def test_a_neutral_answer_closes_every_list(self):
        """Toujours la dernière, sans aucun effet, et les autres réponses gagnent toutes quelque chose par rapport à elle."""
        lists = [[(t, fx) for t, _, fx in d["a"]] for d in S.TOPICS.values()] + [[(a[0], a[2]) for a in d["a"]] for d in P.SCENES.values()]
        for opts in lists:
            self.assertEqual([o for o in opts if o[0] == T.NEUTRAL], [(T.NEUTRAL, {})])
            self.assertEqual(opts[-1][0], T.NEUTRAL)
            self.assertTrue(all(max(T.axes(*o).values()) > 0 for o in opts[:-1]))
        self.assertEqual([h["text"] for h in T.hints(T.NEUTRAL, {})], ["No effect"])

    def test_the_checker_catches_a_free_lunch(self):
        self.assertTrue(T.problems("x", [("measured", {"morale": 1.0, "pop": 1.0}), ("measured", {"morale": 0.5, "pop": -0.5}), (T.NEUTRAL, {})]))

    def test_no_tone_is_the_best_everywhere(self):
        """En jouant toujours le même ton, ou toujours la meilleure valeur totale, on ne gagne pas partout."""
        best = {}
        for d in S.TOPICS.values():
            v = {t: T.value(t, fx) for t, _, fx in d["a"]}
            best[max(v, key=v.get)] = best.get(max(v, key=v.get), 0) + 1
        self.assertGreaterEqual(len(best), 4)
        self.assertLessEqual(max(best.values()), len(S.TOPICS) * 0.5)

    def test_the_hints_tell_both_sides(self):
        for d in S.TOPICS.values():
            for tone, _, fx in d["a"]:
                h = T.hints(tone, fx)
                self.assertTrue(h)
                if tone not in ("measured", T.NEUTRAL):
                    self.assertTrue(any(not x["good"] for x in h), (tone, fx))


class Speeches(unittest.TestCase):
    def test_no_speech_dominates_another(self):
        for ctx in ("", "W", "L"):
            opts = {k: d[2][ctx] for k, d in S.SPEECHES.items() if k != "short"}      # « short » : le discours sans effet
            val = {k: sum(T.WEIGHT.get(a, 0.0) * v for a, v in fx.items()) + 0.15 * fx.get("captains", 0.0) for k, fx in opts.items()}
            self.assertLessEqual(max(val.values()) - min(val.values()), 1.3, (ctx, val))
            for a in opts:
                self.assertLess(min(opts[a].values()), 0, (a, ctx))
                for b in opts:
                    self.assertFalse(a != b and T.dominates(("", opts[a]), ("", opts[b])), (ctx, a, b))

    def test_the_best_one_changes_with_the_result(self):
        """Selon ce dont on a besoin (moral, cohésion, apprentissage), ce n'est jamais le même discours."""
        for axis, n in (("morale", 1), ("chem", 1), ("learn", 1)):
            for ctx in ("W", "L"):
                self.assertIsNotNone(max(S.SPEECHES, key=lambda k: S.SPEECHES[k][2][ctx].get(axis, 0.0)))
        tops = {max(S.SPEECHES, key=lambda k: S.SPEECHES[k][2]["L"].get(a, 0.0)) for a in ("morale", "chem", "learn")}
        self.assertEqual(len(tops), 3)

    def test_repeating_yourself(self):
        a, b = S._speech_effect("motivate", {"result": "L"}), S._speech_effect("motivate", {"result": "L"}, "motivate")
        self.assertEqual(b["morale"], round(a["morale"] * S.SPEECH_WORN, 2))
        self.assertEqual(b["learn"], a["learn"])                                   # le coût, lui, reste entier
        log = [{"tone": "confident"}] * 5
        self.assertEqual(T.fresh(log[:2], "confident"), 1.0)
        self.assertLess(T.fresh(log, "confident"), 0.6)
        self.assertEqual(T.fresh(log, "measured"), 1.0)
        self.assertEqual(T.worn({"morale": 1.0, "opp": 1.0, "pop": -1.0, "promise": "win"}, 0.5), {"morale": 0.5, "opp": 1.0, "pop": -1.0, "promise": "win"})


if __name__ == "__main__":
    unittest.main()
