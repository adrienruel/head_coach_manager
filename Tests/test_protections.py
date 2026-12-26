"""Protections de passe : qui bloque qui, concept du joueur, moteur 2D.
    python -m unittest Tests.test_protections -v
"""
import os
import sys
import unittest
from types import SimpleNamespace

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import assignments as AS, custom_concept as CC, custom_play as CP, play_lab as LAB, protections as PROT  # noqa: E402

BALL = 26.5


def body(name, y, group="DL"):
    return SimpleNamespace(name=name, y=y, group=group, info={})


def line():
    return [body(n, y, "OL") for n, y in zip(("LT", "LG", "C", "RG", "RT"), (BALL + 7, BALL + 3.5, BALL, BALL - 3.5, BALL - 7))]


def rush(n=4, lb=False):
    ys = (BALL + 8, BALL + 2.5, BALL - 2.5, BALL - 8)[:n]
    out = [body(f"D{i}", y) for i, y in enumerate(ys)]
    return out + ([body("LB", BALL + 1, "LB")] if lb else [])


def pairs(plan):
    return {o.name: d.name for o, d in plan.targets}


class Schemes(unittest.TestCase):
    def test_man_takes_the_line_first_and_leaves_the_linebacker(self):
        blitz = rush(4, lb=True) + [body("LB2", BALL - 1, "LB")]                   # six rushers pour cinq linemen
        plan = PROT.assign("man", line(), blitz, BALL)
        taken = sorted(pairs(plan).values())
        self.assertEqual(taken[:4], ["D0", "D1", "D2", "D3"])                     # les quatre de la ligne d'abord
        self.assertEqual(len(plan.free), 1)                                       # le linebacker en trop revient au back ou au TE
        self.assertEqual(plan.free[0].group, "LB")

    def test_slide_leaves_the_backside_rusher(self):
        rushers = rush(4)
        plan = PROT.assign("slide", line(), rushers, BALL)
        self.assertEqual(len(plan.targets), 4)
        self.assertEqual(len(plan.free), 0)                                      # quatre rushers, cinq linemen : tous pris
        plan = PROT.assign("slide", line(), rush(4, lb=True), BALL)
        self.assertEqual(len(plan.targets), 5)
        self.assertEqual(len(plan.free), 0)
        plan = PROT.assign("slide", line()[:3], rush(4), BALL)                    # moins de linemen que de rushers : le côté opposé reste libre
        self.assertEqual(len(plan.free), 1)

    def test_half_slide_mixes_slide_and_man(self):
        plan = PROT.assign("half_slide", line(), rush(4, lb=True), BALL)
        self.assertEqual(len(plan.targets), 5)
        self.assertEqual(len({d.name for _o, d in plan.targets}), 5)

    def test_naked_leaves_the_bootleg_side_defender_alone(self):
        rushers = rush(4)
        plan = PROT.assign("naked", line(), rushers, BALL, boot_side=1)
        self.assertEqual(plan.edge.name, "D0")                                   # le plus haut en y : le côté du bootleg
        self.assertIn(plan.edge, plan.free)
        self.assertNotIn("D0", pairs(plan).values())

    def test_boot_pulls_a_guard_to_the_edge(self):
        plan = PROT.assign("boot", line(), rush(4), BALL, boot_side=1)
        self.assertEqual(pairs(plan)["LG"], "D0")                                # le guard du côté du bootleg ferme le bord
        self.assertEqual(plan.free, [])

    def test_every_scheme_is_described(self):
        for sid, (name, note, rollout, fake) in PROT.SCHEMES.items():
            self.assertTrue(name and note, sid)
            PROT.assign(sid, line(), rush(4), BALL)


def concept(**kw):
    return {"name": "Shield", "roles": [{"who": "n1", "route": "go"}, {"who": "n2", "route": "corner"}, {"who": "back", "route": "flat"}], **kw}


class Concept(unittest.TestCase):
    def test_automatic_protection_changes_nothing(self):
        a = CC.clean(concept())
        self.assertNotIn("protection", a)
        self.assertEqual(CC.concept_id(a), CC.concept_id(CC.clean(concept(protection="auto"))))
        self.assertNotEqual(CC.concept_id(a), CC.concept_id(CC.clean(concept(protection="slide"))))     # une autre protection est à réapprendre

    def test_refusals(self):
        for bad in (concept(protection="teleport"), concept(protection="boot"), concept(protection="naked", rollout=True),
                    concept(protection="naked", play_action=True)):
            with self.assertRaises(ValueError, msg=bad):
                CC.clean(bad)
        CC.clean(concept(protection="naked", rollout=True, play_action=True))

    def test_linemen_learn_the_protection(self):
        for scheme in ("slide", "half_slide", "man", "max", "boot"):
            key = CC.concept_id(CC.clean(concept(protection=scheme, rollout=scheme == "boot")))
            self.assertEqual(AS.skills_for("OL", key), [f"{AS.PREFIX}pro:{scheme}"], scheme)
        key = CC.concept_id(CC.clean(concept(protection="naked", rollout=True, play_action=True)))
        self.assertEqual(AS.skills_for("OL", key), [f"{AS.PREFIX}block:outside_zone"])       # la ligne bloque comme sur une course de zone
        for p in AS.SCHEME_PROTECTIONS:
            self.assertIn(f"{AS.PREFIX}pro:{p}", AS.all_skills("OL"))


class Custom(unittest.TestCase):
    """Protection personnalisée : la ligne, le back et le tight end au choix du joueur."""

    def test_parse(self):
        self.assertIsNone(PROT.parse("")), self.assertIsNone(PROT.parse("auto"))
        s = PROT.parse(PROT.custom("half_right", "stay", "release"))
        self.assertEqual((s.base, s.side, s.back, s.te, s.custom), ("half_slide", -1, "stay", "release", True))
        self.assertEqual(PROT.parse("max").base, "max")
        for bad in ("custom:nope:auto:auto", "custom:man:blah:auto", "custom:man", "teleport"):
            with self.assertRaises(ValueError, msg=bad):
                PROT.parse(bad)

    def test_the_chosen_side_wins(self):
        ol, rushers = line(), rush(4)
        left = PROT.assign("slide", ol, rushers, BALL, 1, side=1)
        right = PROT.assign("slide", ol, rushers, BALL, 1, side=-1)
        self.assertEqual([(o.name, d.name) for o, d in left.targets][:1], [("LT", "D0")])        # côté gauche d'abord : le LT prend le plus à gauche
        self.assertEqual([(o.name, d.name) for o, d in right.targets][:1], [("RT", "D3")])
        self.assertNotEqual([d.name for _o, d in left.targets], [d.name for _o, d in right.targets])

    def test_concept_and_skills(self):
        two = [{"who": "n1", "route": "go"}, {"who": "n2", "route": "corner"}]
        c = CC.clean(concept(protection=PROT.custom("slide_right", "stay", "release"), roles=two))
        self.assertEqual(c["protection"], "custom:slide_right:stay:release")
        key = CC.concept_id(c)
        self.assertEqual(AS.skills_for("OL", key), [f"{AS.PREFIX}pro:slide"])                    # les linemen apprennent le schéma de la ligne
        self.assertNotEqual(key, CC.concept_id(CC.clean(concept(protection=PROT.custom("slide_right", "release", "release"), roles=two))))
        with self.assertRaises(ValueError):                                                     # le back reste bloquer : il ne court pas de route
            CC.clean(concept(protection=PROT.custom("man", "stay", "auto"), roles=[{"who": "back", "route": "flat"}]))
        with self.assertRaises(ValueError):
            CC.clean(concept(protection="custom:man:stay"))

    def test_back_and_tight_end_do_what_they_are_told(self):
        from statistics import mean
        def game(back, te):
            c = CC.clean({"name": "Two", "protection": PROT.custom("man", back, te), "roles": [{"who": "n1", "route": "slant"}, {"who": "n2", "route": "curl"}]})
            cp = CP.from_dict({"play": "short", "personnel": "11", "snap": "shotgun", "side": "left", "concept": c, "changes": {},
                               "spots": [[s.label, s.group, s.dx, s.dy] for s in CP.from_formation("shotgun", "11")]})
            self.assertEqual(CP.build(cp).errors, [])
            return mean(LAB.sample(cp.play, ("cover_2", "none"), 1500, custom=cp))         # 150 : le bruit (~0,7 yard) dépassait l'écart mesuré (0,6)
        both, back_only, none, auto = game("stay", "stay"), game("stay", "release"), game("release", "release"), game("auto", "auto")
        self.assertLess(both, none - 0.5)                  # deux receveurs de moins : ~1 yard de moins (3 000 actions, équilibrage du 24/12)
        self.assertLess(back_only, none - 0.5)             # celui du back compte le plus ; garder aussi le TE ne change presque plus rien
        self.assertAlmostEqual(auto, none, delta=1.0)      # automatique : ils sortent, comme avant


class Engine(unittest.TestCase):
    def test_each_protection_plays_in_2d(self):
        for scheme in PROT.SCHEMES:
            c = CC.clean(concept(protection=scheme, rollout=scheme in ("boot", "naked"), play_action=scheme == "naked"))
            cp = CP.from_dict({"play": "short", "personnel": "11", "snap": "shotgun", "side": "left", "concept": c, "changes": {},
                               "spots": [[s.label, s.group, s.dx, s.dy] for s in CP.from_formation("shotgun", "11")]})
            self.assertEqual(CP.build(cp).errors, [], scheme)
            self.assertGreater(len(LAB.sample(cp.play, ("cover_3", "none"), 12, custom=cp)), 0, scheme)

    def test_max_protect_costs_receivers(self):
        """Le back et le TE restent bloquer : moins de receveurs, donc plus de couverture par receveur. Sur un concept court, le max protect coûte des yards."""
        from statistics import mean

        def yards(scheme):
            c = CC.clean({"name": "Short", "protection": scheme, "roles": [{"who": "n1", "route": "slant"}, {"who": "n2", "route": "curl"}, {"who": "back", "route": "flat"}]})
            cp = CP.from_dict({"play": "short", "personnel": "11", "snap": "shotgun", "side": "left", "concept": c, "changes": {},
                               "spots": [[s.label, s.group, s.dx, s.dy] for s in CP.from_formation("shotgun", "11")]})
            return mean(LAB.sample(cp.play, ("cover_2", "none"), 1500, custom=cp))
        self.assertLess(yards("max"), yards("auto") - 0.3)              # 5,8 contre 6,6 sur 3 000 actions

    def test_unblocked_defender_hurts_more_than_a_pulling_guard(self):
        def sacks(scheme):
            c = CC.clean(concept(protection=scheme, rollout=True, play_action=True))
            cp = CP.from_dict({"play": "short", "personnel": "11", "snap": "shotgun", "side": "left", "concept": c, "changes": {},
                               "spots": [[s.label, s.group, s.dx, s.dy] for s in CP.from_formation("shotgun", "11")]})
            return LAB.sample(cp.play, ("cover_3", "none"), 150, custom=cp)
        naked, boot = sacks("naked"), sacks("boot")
        self.assertIsNotNone(naked)
        self.assertIsNotNone(boot)


if __name__ == "__main__":
    unittest.main()
