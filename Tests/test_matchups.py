"""Man to man : le joueur choisit quel corner couvre quel receveur, où qu'il se place (slot, extérieur, tight end)."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import geometry as G, resolve as R, roster  # noqa: E402
from FootballEngine.game import Game  # noqa: E402
from FootballEngine.playbook import DEF_PERSONNEL, OFF_PERSONNEL  # noqa: E402


class Matchups(unittest.TestCase):
    def setUp(self):
        roster.load_team("Patriots")
        a, b = sorted(roster._LEAGUE["teams"])[:2]
        self.g = Game(roster.load_team(a), roster.load_team(b), seed=3)
        self.a, self.b = a, b
        self.off = R.build_off_unit(self.g.teams[a], OFF_PERSONNEL["11"], "pass")
        self.dfn = R.build_def_unit(self.g.teams[b], DEF_PERSONNEL["nickel"])

    def align(self, matchups, coverage="man", formation="trips"):
        o = G.offense_alignment(self.off, formation, 40.0, G.MID)
        d, jobs = G.defense_alignment(self.dfn, coverage, [], o, 40.0, G.MID, matchups=matchups)
        return o, d, jobs

    def test_the_chosen_corner_follows_the_chosen_receiver_wherever_he_lines_up(self):
        star = self.dfn.cb[0]
        for formation in ("trips", "doubles", "shotgun", "bunch"):
            o, _, _ = self.align(None, formation=formation)
            for target in [s for s in o if s.group in ("WR", "TE")]:
                _, d, jobs = self.align({str(star.id): str(target.player.id)}, formation=formation)
                job = jobs[id(star)]
                self.assertEqual((job.kind, job.target), ("man", target.player), (formation, target.label))
                slot = next(s for s in d if s.player is star)
                self.assertLess(abs(slot.y - target.y), 1.5, (formation, target.label))

    def test_nobody_is_covered_twice_and_everybody_stays_covered(self):
        star, other = self.dfn.cb[0], self.dfn.cb[1]
        _, d, jobs = self.align({str(star.id): str(self.off.wrs[1].id), str(other.id): str(self.off.wrs[0].id)})
        targets = [j.target for j in jobs.values() if j.kind == "man"]
        self.assertEqual(len({id(t) for t in targets}), len(targets))
        self.assertIs(jobs[id(star)].target, self.off.wrs[1])
        self.assertIs(jobs[id(other)].target, self.off.wrs[0])
        self.assertGreaterEqual(len(targets), 4)

    def test_without_a_choice_nothing_changes_and_zone_ignores_it(self):
        o, d0, j0 = self.align(None)
        _, d1, j1 = self.align({})
        self.assertEqual([(s.label, round(s.y, 2)) for s in d0], [(s.label, round(s.y, 2)) for s in d1])
        star = self.dfn.cb[0]
        _, dz, jz = self.align({str(star.id): str(self.off.wrs[1].id)}, coverage="cover_3")
        _, dz0, jz0 = self.align(None, coverage="cover_3")
        self.assertEqual([(s.label, round(s.y, 2)) for s in dz], [(s.label, round(s.y, 2)) for s in dz0])
        self.assertEqual(jz[id(star)].kind, "zone")

    def test_a_receiver_who_is_not_on_the_field_is_ignored(self):
        star = self.dfn.cb[0]
        _, d, jobs = self.align({str(star.id): "nobody"})
        self.assertEqual(jobs[id(star)].kind, "man")


class Choosing(unittest.TestCase):
    def setUp(self):
        roster.load_team("Patriots")
        a, b = sorted(roster._LEAGUE["teams"])[:2]
        self.g = Game(roster.load_team(a), roster.load_team(b), seed=3)
        self.a, self.b = a, b

    def test_choices_are_validated_kept_and_shown(self):
        corners, receivers = self.g.matchup_choices(self.a)
        self.assertTrue(corners and receivers)
        self.g.set_matchups(self.a, [(corners[0].id, receivers[0].id), (corners[1].id, receivers[0].id), ("ghost", receivers[1].id), (corners[0].id, receivers[1].id)])
        plan = self.g.plans[self.a]
        self.assertEqual(plan.matchups, ((str(corners[0].id), str(receivers[0].id)),))          # un receveur par corner, ni inconnu ni doublon
        self.assertEqual(self.g._matchups_of(self.a), {str(corners[0].id): str(receivers[0].id)})
        self.assertEqual(plan.to_dict()["matchups"], [[str(corners[0].id), str(receivers[0].id)]])
        self.g.set_matchups(self.a, [])
        self.assertIsNone(self.g._matchups_of(self.a))

    def test_the_choice_survives_the_halftime_plan(self):
        corners, receivers = self.g.matchup_choices(self.a)
        self.g.set_matchups(self.a, [(corners[0].id, receivers[0].id)])
        new = Game._plan_from_choice(self.g.teams[self.a], self.g.plans[self.a], {"offense": [], "defense": []})
        self.assertEqual(new.matchups, self.g.plans[self.a].matchups)

    def test_at_most_three_corners(self):
        corners, receivers = self.g.matchup_choices(self.a)
        self.g.set_matchups(self.a, list(zip([c.id for c in corners], [r.id for r in receivers])))
        self.assertLessEqual(len(self.g.plans[self.a].matchups), 3)

    def test_the_live_call_carries_the_choice(self):
        from Game.live_match import LiveMatch
        call = {"personnel": "nickel", "coverage": "man", "blitz": "none"}
        out = LiveMatch._validate("defense", {"call": call, "matchups": [{"defender": "1", "receiver": "2"}]})
        self.assertEqual(out["matchups"], [{"defender": "1", "receiver": "2"}])
        with self.assertRaises(ValueError):
            LiveMatch._validate("defense", {"call": call, "matchups": [{"defender": str(i), "receiver": str(i + 9)} for i in range(4)]})


if __name__ == "__main__":
    unittest.main()
