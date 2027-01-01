"""Montrer le blitz (FootballEngine/show_blitz.py) : alignement, départ du blitzeur, retard de celui qui recule, réponse et croyance du QB, équilibre."""
import os
import random
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import compare2d, ai as A, gameplan, plays2d as P, playbook as PB, resolve as R, roster, show_blitz as SB  # noqa: E402
from FootballEngine.game import simulate_game  # noqa: E402

CONCEPTS = ("slant", "stick", "hitch", "curl", "dig", "levels", "out", "flood", "post", "deep", "verticals", "y_cross")


def units(seed, personnel="nickel"):
    roster.load_team("Patriots")
    h, a = random.Random(seed).sample(sorted(roster._LEAGUE["teams"]), 2)
    th, ta = roster.load_team(h).fresh(), roster.load_team(a).fresh()
    return th, ta, R.build_off_unit(th, PB.OFF_PERSONNEL["11"], "pass"), R.build_def_unit(ta, PB.DEF_PERSONNEL[personnel])


def look(dfn, off, blitz, show, cov="cover_3"):
    return P.presnap_look(off, dfn, "shotgun", cov, PB.BLITZES[blitz], False, 30.0, show=show)


def value(blitz, hot, n=9600):
    """Yards par passe pour l'attaque (interception = -45) face à un blitz montré."""
    rng, total = random.Random(3), 0.0
    for i in range(n):
        th, ta, off, dfn = units(i % 800, ("nickel", "4-3", "nickel", "3-4")[i % 4])
        cov = PB.COVERAGES[rng.choice(("cover_1", "cover_2", "cover_3", "cover_3", "cover_4", "man"))]
        b = PB.BLITZES[rng.choice(("lb", "dog", "safety", "zone"))] if blitz else PB.BLITZES["none"]
        compare2d.learned(off, dfn, CONCEPTS[(i // 4) % len(CONCEPTS)])                  # des jeux jamais travaillés rendent le lancer rapide toujours meilleur
        r = P.pass_2d(off, dfn, PB.PASS_CONCEPTS[CONCEPTS[(i // 4) % len(CONCEPTS)]], cov, b, None, (None, None), 70, 70, random.Random(i), 60,
                      formation="shotgun", record=False, show=True, hot=hot)
        total += (r.yards if r.kind in ("complete", "sack", "scramble") else 0) - 45 * (r.kind == "interception")
    return total / n


class Alignment(unittest.TestCase):
    def depth(self, lk, pid):
        k = next(i for i, p in enumerate(lk["players"]) if p["id"] == pid)
        return lk["frames"][0][2 * k] / lk["scale"] - lk["los"]

    def test_shown_defenders_walk_up_to_the_line(self):
        _, _, off, dfn = units(1)
        for blitz in ("none", "lb", "safety", "corner", "double_a"):
            lk = look(dfn, off, blitz, True)
            self.assertGreaterEqual(len(lk["shown"]), SB.MIN_SHOWN, blitz)
            self.assertTrue(all(self.depth(lk, pid) <= 3.05 for pid in lk["shown"]), blitz)
        self.assertEqual(look(dfn, off, "lb", False)["shown"], [])

    def test_the_look_does_not_tell_a_bluff_from_a_linebacker_blitz(self):
        _, _, off, dfn = units(2)
        self.assertEqual(sorted(look(dfn, off, "none", True)["shown"]), sorted(look(dfn, off, "double_a", True)["shown"]))

    def test_a_dime_defense_shows_too(self):
        _, _, off, dfn = units(3, "dime")
        self.assertGreaterEqual(len(look(dfn, off, "none", True)["shown"]), 2)

    def test_the_mug_front_is_a_show(self):
        self.assertTrue(SB.is_show(False, "mug"))
        self.assertFalse(SB.is_show(False, "over"))


class Belief(unittest.TestCase):
    def rate(self, real, seen, aware=75):
        return sum(SB.adjusts(real, seen, aware, 60, f"k{i}") for i in range(1500)) / 1500

    def test_a_defense_that_always_bluffs_is_no_longer_believed(self):
        self.assertLess(self.rate(False, [0, 12]), 0.05)
        self.assertGreater(self.rate(True, [12, 12]), 0.95)

    def test_the_quarterback_reads_it_better_than_a_coin_flip(self):
        self.assertGreater(self.rate(True, [2, 4], 90), self.rate(False, [2, 4], 90) + 0.3)
        self.assertGreater(SB.read_accuracy(90, 60), SB.read_accuracy(60, 60))
        self.assertGreater(SB.read_accuracy(75, 50), SB.read_accuracy(75, 95))

    def test_the_coordinator_balances_his_own_reputation(self):
        dc = roster.load_team("Patriots").dc
        self.assertGreater(SB.call_rate(False, dc, {}, 0.7, [9, 10]), SB.call_rate(False, dc, {}, 0.7, [1, 10]))
        self.assertLess(SB.call_rate(True, dc, {}, 0.7, [9, 10]), SB.call_rate(True, dc, {}, 0.7, [1, 10]))


class Balance(unittest.TestCase):
    def test_neither_side_has_an_answer_that_always_works(self):
        blitz_no, blitz_yes, drop_no, drop_yes = value(True, False), value(True, True), value(False, False), value(False, True)
        self.assertGreater(blitz_yes, blitz_no + 0.4, "adjusting must pay against a real blitz")
        self.assertGreater(drop_no, drop_yes, "adjusting must cost against a bluff")
        self.assertGreater(drop_no, blitz_no + 0.4, "calling the bluff must be a gamble")

    def test_the_abstract_engine_has_the_same_signs(self):
        t = {k: c + r for k, (c, r) in SB.ABSTRACT.items()}
        self.assertGreater(t[(True, False)], t[(True, True)])
        self.assertGreater(t[(False, True)], t[(False, False)])


class InGames(unittest.TestCase):
    def test_shows_happen_are_mixed_and_are_reported(self):
        shown = real = adjusted = plays = 0
        for seed in range(12):
            th, ta = roster.load_team("Steelers"), roster.load_team("Ravens")
            r = simulate_game(th, ta, seed=seed, plans={"Steelers": gameplan.ai_plan(th), "Ravens": gameplan.ai_plan(ta)}, engine="2d", keep_traces=False)
            for e in r.events:
                if e.type in ("run", "pass", "sack"):
                    plays += 1
                    if e.defense_call.get("show"):
                        shown += 1
                        real += e.defense_call["blitz"] != "none"
                        adjusted += bool(e.offense_call["show_adjust"])
        self.assertTrue(0.03 < shown / plays < 0.5, shown / plays)
        self.assertTrue(0.2 < real / shown < 0.9, real / shown)
        self.assertGreater(adjusted, 0)

    def test_same_seed_same_game(self):
        out = []
        for _ in range(2):
            th, ta = roster.load_team("Bears"), roster.load_team("Lions")
            out.append(simulate_game(th, ta, seed=5, engine="2d", keep_traces=False).score)
        self.assertEqual(*out)

    def test_your_choice_replaces_the_quarterback(self):
        from FootballEngine.game import Game

        class Coach:
            def __init__(self, choice):
                self.choice, self.seen = choice, 0

            def presnap(self, s, call, lk, game):
                if lk["shown"]:
                    self.seen += 1
                    game.show_choice = self.choice
                return None
        for choice in (True, False):
            c, got = Coach(choice), []
            for seed in range(3, 9):                                          # un match sans blitz montré existe : on joue jusqu'à en voir un
                g = Game(roster.load_team("Bears"), roster.load_team("Steelers"), seed=seed, engine="2d", keep_traces=False, controllers={"Bears": c})
                r = g.play()
                got += [e.offense_call["show_adjust"] for e in r.events if e.offense_call and e.situation.offense == "Bears" and "show_adjust" in e.offense_call and e.offense_call["play"] in PB.PASS_CONCEPTS]
                if c.seen:
                    break
            self.assertGreater(c.seen, 0)
            self.assertTrue(all(x == choice for x in got))

    def test_a_defensive_call_keeps_its_show_through_an_audible(self):
        self.assertTrue(A.DefCall("nickel", "cover_3", show=True).show)
        self.assertFalse(A.DefCall("nickel", "cover_3").show)


if __name__ == "__main__":
    unittest.main()
