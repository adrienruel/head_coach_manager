import os
import shutil
import tempfile
import unittest

import pandas as pd

from Players import add_long_snappers
from Players.generate_players import ls_generation


class LongSnapperTests(unittest.TestCase):
    def test_generation_profile(self):
        df = ls_generation.generate(200, seed=1)
        self.assertTrue((df["position"] == "LS").all())
        self.assertGreater(df["long_snapping"].mean(), 65)
        self.assertGreater(df["long_snapping"].mean(), df["tackle"].mean() + 10)       # le long snap domine
        self.assertTrue(df["age"].min() >= 22)

    def test_migration_adds_players_and_is_idempotent(self):
        root = tempfile.mkdtemp()
        try:
            for d in ("Players", "Rosters", "Teams", "Coaches"):
                shutil.copytree(d, os.path.join(root, d), ignore=shutil.ignore_patterns("__pycache__", "*.xlsx"))
            r = pd.read_csv(os.path.join(root, "Players", "all_players_ratings.csv"))              # la base du jeu est déjà migrée : repartir sans LS
            for f in ("all_players_ratings", "all_players_potentials", "all_players_espn"):
                path = os.path.join(root, "Players", f + ".csv")
                d = pd.read_csv(path)
                d[d["position"] != "LS"].to_csv(path, index=False)
            rt_path = os.path.join(root, "Rosters", "roster_table.csv")
            rt0 = pd.read_csv(rt_path)
            rt0[~rt0["player"].isin(r[r["position"] == "LS"]["player_id"])].to_csv(rt_path, index=False)
            added = add_long_snappers.migrate(root)
            self.assertGreater(added, 0)
            ratings = pd.read_csv(os.path.join(root, "Players", "all_players_ratings.csv"))
            ls = ratings[ratings["position"] == "LS"]
            self.assertEqual(len(ls), added)
            self.assertTrue(ls["long_snapping"].between(40, 99).all())
            field = ratings[ratings["position"] != "LS"]["long_snapping"]
            self.assertLessEqual(field.median(), 25)
            self.assertLess((field > 60).mean(), 0.03)          # les joueurs de champ : 10 (neutre) ou un peu de snapping appris (Players/st_attributes.fill_snapping)
            rt = pd.read_csv(os.path.join(root, "Rosters", "roster_table.csv"))
            self.assertTrue((rt[rt["player"].isin(ls["player_id"])].groupby("team").size() >= 1).all())   # chaque équipe a son snapper
            self.assertEqual(add_long_snappers.migrate(root), 0)
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_ls_never_in_draft_classes(self):
        import glob
        for f in glob.glob("Draft/generate_prospects/*.py"):
            self.assertNotIn('"LS"', open(f, encoding="utf-8").read())


class SnapEngineTests(unittest.TestCase):
    def _game(self):
        from FootballEngine import game as G
        g = G.Game.__new__(G.Game)
        return G, g

    def test_snap_effect_scales_with_quality(self):
        import random
        from FootballEngine import game as G
        from FootballEngine.roster import Player

        class Team:
            def __init__(self, p):
                self.p = p

            def best(self, pos):
                return self.p if pos == "LS" else None

        def bad_rate(skill):
            ls = Player("x", "X", "LS", 70.0, {"long_snapping": skill, "awareness": skill})
            g = G.Game.__new__(G.Game)
            g.rng, g.teams, g.stats = random.Random(3), {"T": Team(ls)}, {}
            n = sum(g._snap("T")[1] for _ in range(6000))
            return n / 6000

        self.assertLess(bad_rate(95), bad_rate(50))
        self.assertGreater(bad_rate(50), 0.015)


class OffensiveStAttributesTests(unittest.TestCase):
    def test_offensive_players_get_tackling_for_special_teams(self):
        from Players import st_attributes
        n = 400
        df = pd.DataFrame({"position": ["WR"] * n, "tackle": 10.0, "strength": 10.0, "speed": 75.0, "size": 60.0, "awareness": 65.0})
        out = st_attributes.fill(df.copy(), seed=1)
        self.assertGreater((out["tackle"] >= 60).mean(), 0.1)            # il y a de vrais joueurs d'équipes spéciales
        self.assertLess((out["tackle"] >= 60).mean(), 0.45)
        again = st_attributes.fill(out.copy(), seed=2)
        self.assertTrue((again["tackle"] == out["tackle"]).all())        # idempotent
        qb = st_attributes.fill(pd.DataFrame({"position": ["QB"], "tackle": [10.0], "strength": [10.0], "speed": [60.0]}), seed=1)
        self.assertEqual(qb["tackle"].iloc[0], 10.0)


class StarExposureTests(unittest.TestCase):
    def test_star_costs_more_than_a_reserve_on_special_teams(self):
        from FootballEngine import special_teams as S
        from FootballEngine.roster import Player
        a = {"tackle": 70.0, "speed": 80.0, "strength": 70.0, "awareness": 70.0}
        star = Player("s", "S", "LB", 95.0, dict(a))
        reserve = Player("r", "R", "LB", 70.0, dict(a))
        self.assertLess(S.fitness(star, "KO", "cover", rank_in_position=0), S.fitness(reserve, "KO", "cover", rank_in_position=6))
        ol = Player("o", "O", "OL", 85.0, {"run_block_strength": 80.0, "pass_block_footwork": 80.0, "strength": 80.0, "awareness": 70.0})
        self.assertGreater(S.fitness(ol, "PUNT", "protect", 0), S.fitness(ol, "KO", "cover", 0) - 15)      # l'OL titulaire protège le punt sans que ça lui coûte

    def test_special_teams_snaps_wear_players_out(self):
        from Game import player_status as PS
        self.assertGreater(PS.WEAR_ST_SNAP, 0)


class StDepthTests(unittest.TestCase):
    def test_hand_set_slot_is_kept_and_specialists_are_protected(self):
        import random
        from FootballEngine import special_teams as S
        from FootballEngine.roster import Player

        class Team:
            name = "T"

            def __init__(self):
                self.players = {"LB": [Player(f"lb{i}", f"LB{i}", "LB", 70.0 + i, {"tackle": 70.0, "speed": 70.0, "awareness": 70.0}) for i in range(14)],
                                "K": [Player("k", "K", "K", 80.0, {})], "P": [Player("p", "P", "P", 80.0, {})], "LS": [Player("ls", "LS", "LS", 80.0, {})]}

            def best(self, pos):
                return (self.players.get(pos) or [None])[0]

        t = Team()
        unit = dict(S.auto_unit(t, "KO", {"C1": "lb0"}))
        self.assertEqual(unit["C1"].id, "lb0")                       # le choix du joueur prime sur l'aptitude
        self.assertEqual(unit["K"].id, "k")
        self.assertEqual(len({p.id for p in unit.values()}), len(unit))
        punt = dict(S.auto_unit(t, "PUNT"))
        self.assertEqual((punt["P"].id, punt["LS"].id), ("p", "ls"))


class StTrainingTests(unittest.TestCase):
    def test_ai_share_depends_on_philosophy_and_staff(self):
        from unittest import mock
        from Game import training

        class C:
            def __init__(self, pc=0, gp=0, teaching=0, st_focus=50):
                self.play_calling, self.gameplanning, self.teaching, self.st_focus = pc, gp, teaching, st_focus

        def share(hc, oc, dc, st):
            with mock.patch("FootballEngine.roster.coach_table", return_value={"T": {"HC": hc, "OC": oc, "DC": dc, "ST": st}}):
                return training.ai_st_share("T")

        even = C(70, 70)
        self.assertEqual(share(C(st_focus=15), even, even, C(teaching=70)), 0)           # head coach tourné vers l'attaque / la défense
        self.assertEqual(share(C(st_focus=85), even, even, C(teaching=70)), 20)          # head coach qui aime les équipes spéciales
        self.assertEqual(share(C(st_focus=50), even, even, C(teaching=70)), 10)
        self.assertEqual(share(C(st_focus=50), C(95, 95), even, C(teaching=55)), 0)      # des coordinateurs bien meilleurs que le coach ST pèsent aussi
        self.assertEqual(training.ai_st_share("Nowhere"), training.DEFAULT_ST)


class StGameTests(unittest.TestCase):
    def test_2d_game_uses_special_teams_units_and_records_returns(self):
        import pandas as pd
        from FootballEngine import roster
        from FootballEngine.game import simulate_game
        names = pd.read_csv("Teams/team_info.csv", sep=";")["Team"].tolist()
        tot = {"st_snaps": 0, "kr_att": 0, "pr_att": 0, "st_tackles": 0}
        for i in range(6):
            r = simulate_game(roster.load_team(names[0]), roster.load_team(names[1]), seed=i, engine="2d")
            for v in r.stats.values():
                for k in tot:
                    tot[k] += v[k]
        self.assertGreater(tot["st_snaps"], 500)
        self.assertGreater(tot["kr_att"], 5)
        self.assertGreater(tot["pr_att"], 5)
        self.assertGreater(tot["st_tackles"], 5)


class AbstractReturnsTests(unittest.TestCase):
    def test_abstract_engine_credits_returns_and_special_teams_tackles(self):
        import pandas as pd
        from FootballEngine import roster
        from FootballEngine.game import simulate_game
        names = pd.read_csv("Teams/team_info.csv", sep=";")["Team"].tolist()
        tot = {"kr_att": 0, "kr_yds": 0, "pr_att": 0, "pr_yds": 0, "st_tackles": 0}
        for i in range(8):
            r = simulate_game(roster.load_team(names[2]), roster.load_team(names[3]), seed=i)          # moteur abstrait (celui de la ligue)
            for v in r.stats.values():
                for k in tot:
                    tot[k] += v[k]
        self.assertGreater(tot["kr_att"], 5)
        self.assertGreater(tot["pr_att"], 5)
        self.assertTrue(10 < tot["kr_yds"] / tot["kr_att"] < 30)         # retour moyen de coup d'envoi plausible
        self.assertTrue(0 < tot["pr_yds"] / tot["pr_att"] < 14)
        self.assertGreater(tot["st_tackles"], 10)
        td = 0
        for i in range(60):
            r = simulate_game(roster.load_team(names[4]), roster.load_team(names[5]), seed=100 + i)
            td += sum(v["kr_td"] + v["pr_td"] for v in r.stats.values())
        self.assertTrue(0 <= td <= 12)                                         # des retours pour touchdown, rares (environ 0,2 par match au plus)



class InjuredSnapperTests(unittest.TestCase):
    def test_field_player_replaces_injured_snapper_and_poor_snapping_is_punished(self):
        import random
        from FootballEngine import game as G
        from FootballEngine.roster import Player
        from Players import st_attributes

        class Team:
            def __init__(self, players):
                self.players = {"TE": players}

            def best(self, pos):
                return None

        def bad_rate(skill):
            te = [Player("a", "A", "TE", 70.0, {"long_snapping": 10.0, "awareness": 60.0}), Player("b", "B", "TE", 70.0, {"long_snapping": skill, "awareness": 60.0})]
            g = G.Game.__new__(G.Game)
            g.rng, g.teams, g.stats = random.Random(5), {"T": Team(te)}, {}
            return sum(g._snap("T")[1] for _ in range(4000)) / 4000

        self.assertGreater(bad_rate(10.0), 0.08)           # un joueur qui ne sait pas snapper rate presque un snap sur dix
        self.assertLess(bad_rate(60.0), bad_rate(10.0))    # le meilleur snappeur de champ est choisi, et vaut mieux
        df = pd.DataFrame({"position": ["OL"] * 600, "long_snapping": 10.0})
        out = st_attributes.fill_snapping(df.copy(), seed=3)
        self.assertTrue(0.05 < (out["long_snapping"] >= 35).mean() < 0.3)
        self.assertTrue((st_attributes.fill_snapping(out.copy(), seed=4)["long_snapping"] == out["long_snapping"]).all())


class CoachPlanTests(unittest.TestCase):
    def _team(self, with_ls=True):
        from FootballEngine.roster import Player
        class T:
            name = "T"
            def __init__(s):
                s.players = {}
                s.k = 0
                def mk(pos, n, **a):
                    base = {"tackle": 50.0, "speed": 60.0, "strength": 50.0, "awareness": 60.0, "run_block_strength": 50.0, "pass_block_footwork": 50.0,
                            "agility": 60.0, "catching": 50.0, "vision": 50.0, "carrying": 50.0, "man_coverage": 40.0, "block_shedding": 40.0, "pass_rush_strength": 40.0, "long_snapping": 10.0}
                    base.update(a)
                    s.players[pos] = [Player(f"{pos}{i}", f"{pos}{i}", pos, 60.0 - i, dict(base)) for i in range(n)]
                for pos, n in (("WR", 5), ("RB", 4), ("TE", 3), ("OL", 8), ("DL", 7), ("LB", 6), ("CB", 5), ("S", 4)):
                    mk(pos, n)
                mk("K", 1); mk("P", 1)
                if with_ls:
                    mk("LS", 1, long_snapping=80.0)
                s.players["TE"][2].a["long_snapping"] = 55.0
            def best(s, pos):
                lst = s.players.get(pos, [])
                return lst[0] if lst else None
        return T()

    def test_plan_fills_every_phase_with_distinct_players_and_spreads_the_load(self):
        from FootballEngine import special_teams as S
        t = self._team()
        plan = S.plan(t, {})
        for ph, u in plan.items():
            self.assertEqual(len({p.id for _, p in u}), len(u))
            self.assertEqual(len(u), len(S.SLOTS[ph]))
        self.assertIs(S.plan(t, {}), plan)                                  # mémorisé pour le match
        counts = {}
        for ph, u in plan.items():
            for _, p in u:
                if p.position not in S.SPECIALIST:
                    counts[p.id] = counts.get(p.id, 0) + 1
        self.assertLessEqual(max(counts.values()), 5)

    def test_knowledge_of_the_phase_decides_between_a_backup_and_a_starter(self):
        from FootballEngine import special_teams as S
        t = self._team()
        starter, backup = t.players["LB"][0], t.players["LB"][5]
        for p in (starter, backup):
            p.a.update(tackle=60.0, speed=60.0, awareness=60.0, strength=60.0)
        starter.mastery = {"st:KO": 90.0}
        backup.mastery = {"st:KO": 40.0}
        self.assertGreater(S.fitness(starter, "KO", "cover", 5), S.fitness(backup, "KO", "cover", 5))       # même rang : la maîtrise tranche
        self.assertEqual(S.keep_bonus(["KO", "KR"]), 2.0)
        self.assertEqual(S.keep_bonus(["KO"] * 9), S.KEEP_MAX)

    def test_backups_get_a_head_start_only_while_nobody_has_trained_special_teams(self):
        from FootballEngine import special_teams as S
        t = self._team()
        starter, backup = t.players["LB"][0], t.players["LB"][5]
        for p in (starter, backup):
            p.a.update(tackle=60.0, speed=60.0, awareness=60.0, strength=60.0)
        self.assertTrue(S.untrained(sum(t.players.values(), [])))
        self.assertGreater(S.fitness(backup, "KO", "cover", 5, True), S.fitness(starter, "KO", "cover", 0, True))
        starter.mastery = {"st:KO": 70.0}
        self.assertFalse(S.untrained(sum(t.players.values(), [])))

    def test_an_offensive_backup_who_tackles_gets_a_special_teams_role(self):
        from FootballEngine import special_teams as S
        t = self._team()
        wr = t.players["WR"][4]
        wr.a.update(tackle=88.0, speed=92.0, awareness=80.0)
        prof = S.profile(t, {})
        self.assertIn(wr.id, prof)
        self.assertFalse(prof[wr.id]["starter"])

    def test_practice_advice_follows_the_units_knowledge(self):
        from Game import training
        self.assertEqual(training.st_advice({}, {"KO": 80, "KR": 78})["level"], "light")
        self.assertEqual(training.st_advice({}, {"KO": 50, "KR": 55})["level"], "intense")
        self.assertEqual(training.st_advice({}, {"KO": 66, "KR": 64})["level"], "normal")

    def test_ai_team_adjusts_its_special_teams_practice_to_what_its_units_know(self):
        from Game import training
        base = training.ai_st_share("Nobody")
        try:
            training.AI_ST_KNOWLEDGE["Nobody"] = 80.0
            self.assertEqual(training.ai_st_share("Nobody"), max(0, base - 10))
            training.AI_ST_KNOWLEDGE["Nobody"] = 45.0
            self.assertEqual(training.ai_st_share("Nobody"), min(20, base + 10))
            training.AI_ST_KNOWLEDGE["Nobody"] = 64.0
            self.assertEqual(training.ai_st_share("Nobody"), base)
        finally:
            training.AI_ST_KNOWLEDGE.pop("Nobody", None)

    def test_injured_snapper_is_replaced_in_the_unit_by_the_best_field_snapper(self):
        from FootballEngine import special_teams as S
        t = self._team(with_ls=False)
        names = dict(S.plan(t, {})["PUNT"])
        self.assertEqual(names["LS"].id, "TE2")




class ArchiveWithoutTheChangedPlayers(unittest.TestCase):
    def test_an_archive_with_none_of_the_changed_players_does_not_break_pandas_3(self):
        import tempfile
        import pandas as pd
        from Players import st_attributes
        with tempfile.TemporaryDirectory() as t:
            os.makedirs(os.path.join(t, "Players"))
            n = 40
            pd.DataFrame({"player_id": [f"P{i}" for i in range(n)], "position": ["WR"] * n, "speed": 80.0, "size": 60.0, "awareness": 65.0,
                          "tackle": 10.0, "strength": 10.0, "long_snapping": 10.0}).to_csv(os.path.join(t, "Players", "all_players_ratings.csv"), index=False)
            pd.DataFrame({"player_id": ["OLD1", "OLD2"], "tackle": [1.0, 2.0], "strength": [1.0, 2.0], "long_snapping": [1.0, 2.0]}) \
                .to_csv(os.path.join(t, "Players", "archived_players.csv"), index=False)
            self.assertEqual(st_attributes.migrate(t), n)

    def test_a_class_without_these_ratings_enters_the_league_with_them(self):
        """La première classe de draft n'a pas la note de snap (tous les rookies finissaient à 100) et ses WR / RB / TE étaient à la valeur neutre au plaquage."""
        import pandas as pd
        from Players import st_attributes
        n = 40
        rookies = pd.DataFrame({"player_id": [f"P{i}" for i in range(n)], "position": ["WR", "CB"] * (n // 2), "speed": 80.0, "size": 60.0, "awareness": 65.0,
                                "tackle": [10.0, 60.0] * (n // 2), "strength": [10.0, 55.0] * (n // 2)})
        out, pot = st_attributes.fill_prospects(rookies, rookies.copy(), seed=1)
        self.assertTrue((out["long_snapping"].between(10, 61) & (out["long_snapping"] > 10)).all())
        self.assertTrue((out.loc[out.position == "WR", "tackle"] > 10).all())
        self.assertTrue((out.loc[out.position == "CB", "tackle"] == 60).all())
        self.assertEqual(out[["tackle", "strength", "long_snapping"]].values.tolist(), pot[["tackle", "strength", "long_snapping"]].values.tolist())
        again = out.assign(long_snapping=100.0)                                          # partie déjà touchée : réparée au chargement
        self.assertLess(st_attributes.fill(again, 1)["long_snapping"].max(), 61)


if __name__ == "__main__":
    unittest.main()
