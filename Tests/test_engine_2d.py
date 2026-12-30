"""Moteur de match 2D (FootballEngine.geometry / sim2d / plays2d) : alignements, noyau spatial, jeux joués en 2D, branchement et replay."""
import json
import os
import random
import sys
import unittest
import unittest.mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from unittest import mock  # noqa: E402
from FootballEngine import audibles, adapter, compare2d, geometry as G, playbook as PB, plays2d, resolve as R, roster, sim2d, view2d  # noqa: E402
from FootballEngine.game import simulate_game  # noqa: E402
from Tests import synthetic_league  # noqa: E402


def units(off_code="11", def_id="4-3", kind="run", off_name="Patriots", def_name="Chiefs"):
    a, b = roster.load_team(off_name).fresh(), roster.load_team(def_name).fresh()
    return a, b, R.build_off_unit(a, PB.OFF_PERSONNEL[off_code], kind), R.build_def_unit(b, PB.DEF_PERSONNEL[def_id])


def run(play="inside_center", seed=1, los=30, cov="cover_3", def_id="4-3", record=True):
    a, b, off, dfn = units(def_id=def_id)
    return plays2d.run_2d(off, dfn, PB.RUN_PLAYS[play], PB.COVERAGES[cov], (None, None), 70, 70, random.Random(seed), formation="under_center",
                          blitz=PB.BLITZES["none"], los=los, record=record)


def pas(concept="short", seed=1, ytg=70, cov="cover_3", blitz="none", def_id="nickel", record=True, tag=None):
    a, b, off, dfn = units(def_id=def_id, kind="pass")
    return plays2d.pass_2d(off, dfn, PB.PASS_CONCEPTS[concept], PB.COVERAGES[cov], PB.BLITZES[blitz], tag, (None, None), 70, 70,
                           random.Random(seed), ytg, formation="shotgun", record=record)


class Geometry(unittest.TestCase):
    def test_every_personnel_and_coverage_puts_eleven_players_in_the_field(self):
        for oc in PB.OFF_PERSONNEL:
            for dp in PB.DEF_PERSONNEL:
                for cov in PB.COVERAGES:
                    a, b, off, dfn = units(oc, dp, "pass")
                    os_ = G.offense_alignment(off, "shotgun", 40, G.MID)
                    rushers = plays2d._rushers(dfn, PB.BLITZES["lb"])
                    ds, jobs = G.defense_alignment(dfn, cov, rushers, os_, 40, G.MID)
                    self.assertEqual((len(os_), len(ds)), (11, 11))
                    for s in os_ + ds:
                        self.assertTrue(0 <= s.y <= G.FIELD_W)
                    self.assertTrue(all(id(s.player) in jobs for s in ds), f"{oc} {dp} {cov}")
                    self.assertTrue(all(s.x < 40 for s in os_) and all(s.x > 40 for s in ds))

    def test_offensive_line_keeps_its_composition_slots(self):
        a, b, off, dfn = units()
        os_ = G.offense_alignment(off, "under_center", 30, G.MID)
        ol = [s for s in os_ if s.group == "OL"]
        self.assertEqual([s.label for s in ol], ["LT", "LG", "C", "RG", "RT"])
        self.assertEqual([s.player for s in ol], off.ol)
        self.assertTrue(ol[0].y > ol[-1].y)                       # LT à gauche = y croissants

    def test_man_coverage_assigns_a_defender_to_each_wide_receiver(self):
        a, b, off, dfn = units("11", "nickel", "pass")
        os_ = G.offense_alignment(off, "shotgun", 30, G.MID)
        ds, jobs = G.defense_alignment(dfn, "man", list(dfn.dl), os_, 30, G.MID)
        covered = {id(j.target) for j in jobs.values() if j.kind == "man"}
        self.assertTrue(all(id(w) in covered for w in off.wrs))


class Kinematics(unittest.TestCase):
    def test_speed_attribute_sets_top_speed(self):
        self.assertAlmostEqual(sim2d.max_speed(type("P", (), {"__getitem__": lambda s, k: 60.0})()), 6.5, places=2)
        self.assertAlmostEqual(sim2d.max_speed(type("P", (), {"__getitem__": lambda s, k: 99.0})()), 10.5, places=2)

    def test_a_faster_pursuer_catches_the_runner_more_often_and_the_angle_matters(self):
        rb = synthetic_league.team("Offense").best("RB")                       # équipes construites à la main : indépendant des données de la partie
        safeties = sorted(synthetic_league.team("Defense").players["S"], key=lambda p: p["speed"])
        slow, fast = safeties[0], safeties[-1]
        self.assertGreater(fast["speed"], slow["speed"])
        rng = random.Random(3)
        rate = lambda s, ang: sum(sim2d.chase(rb, s, rng, 8.0, ang)[0] for _ in range(60)) / 60      # noqa: E731
        self.assertGreaterEqual(rate(fast, 35), rate(slow, 35))
        self.assertGreater(rate(fast, 70), 0.0)

    def test_bodies_never_cross_without_contact(self):
        a, b = sim2d.Body(None, "O", "A", "RB", 10.0, 20.0), sim2d.Body(None, "D", "B", "S", 12.0, 20.0)
        a.vx, b.vx = 9.0, -9.0
        a.drift(9.0, 0.0)
        b.drift(-9.0, 0.0)
        self.assertLess(sim2d.closest_approach(a, b), 1.0)


class RunsIn2D(unittest.TestCase):
    def test_run_result_matches_its_trace(self):
        for play in plays2d.RUN_PLAYS_2D:
            res = run(play)
            tr = res.trace
            self.assertEqual(len(tr["players"]), 22)
            self.assertGreaterEqual(len(tr["frames"]), 2)
            self.assertTrue(all(len(f) == 44 for f in tr["frames"]))
            end_ball_x = tr["ball"][-1][0] / tr["scale"]
            capped = PB.RUN_PLAYS[play].max_yards and res.yards == PB.RUN_PLAYS[play].max_yards
            self.assertAlmostEqual(end_ball_x - 30, res.yards, delta=1.5 if res.matchups["end"] != "touchdown" and not capped and not res.fumble_lost else 99)      # ballon perdu : la trace suit le retour
            self.assertEqual(res.matchups["engine"], "2d")
            self.assertEqual(len(res.matchups["duels"]), 2)
            self.assertIsNotNone(res.carrier)
            self.assertTrue(res.tackler is not None or res.matchups["end"] in ("touchdown", "out_of_bounds", "timeout"))

    def test_same_seed_same_play_and_the_trace_never_changes_the_result(self):
        a, b = run(seed=7), run(seed=7)
        self.assertEqual((a.yards, a.flags), (b.yards, b.flags))
        c = run(seed=7, record=False)
        self.assertEqual((a.yards, a.flags), (c.yards, c.flags))
        self.assertIsNone(c.trace)

    def test_run_yards_follow_the_abstract_engine_on_the_same_matchup(self):
        pairs = (("Patriots", "Chiefs"), ("Chiefs", "Patriots"), ("Eagles", "Cowboys"), ("Bills", "Dolphins"), ("Ravens", "Steelers"), ("Lions", "Bears"))
        for play in ("inside_center", "outside_left"):          # plusieurs affiches : une seule mesurait surtout les deux effectifs en présence
            ys, ref = [], []
            for off_name, def_name in pairs:
                for s in range(120):          # 30 tirages : l'erreur (0,5 yard) dépassait la marge
                    a, b, off, dfn = units(off_name=off_name, def_name=def_name)
                    ys.append(plays2d.run_2d(off, dfn, PB.RUN_PLAYS[play], PB.COVERAGES["cover_3"], (None, None), 70, 70, random.Random(s), formation="under_center",
                                             blitz=PB.BLITZES["none"], los=30, record=False).yards)
                    ref.append(R.resolve_run(off, dfn, PB.RUN_PLAYS[play], PB.COVERAGES["cover_3"], (None, None), 70, 70, random.Random(s), formation="under_center").yards)
            self.assertLess(abs(sum(ys) / len(ys) - sum(ref) / len(ref)), 1.5, play)
            self.assertTrue(any(y <= 0 for y in ys) and any(y >= 4 for y in ys))


class PassesIn2D(unittest.TestCase):
    def test_every_concept_produces_a_known_outcome_and_a_trace(self):
        kinds = set()
        for concept in plays2d.PASS_CONCEPTS_2D:
            for s in range(12):
                res = pas(concept, s)
                kinds.add(res.kind)
                self.assertIn(res.kind, ("complete", "incomplete", "interception", "sack", "scramble", "throwaway"))
                self.assertEqual(len(res.trace["players"]), 22)
                if res.kind in ("complete", "incomplete", "interception"):
                    self.assertTrue(res.reads and any(r.get("thrown") for r in res.reads))
                    self.assertTrue(any(m["type"] == "throw" for m in res.trace["marks"]))
                if res.kind == "sack":
                    self.assertLess(res.yards, 0)
        self.assertIn("complete", kinds)

    def test_ball_goes_from_the_ground_to_the_qb_hands(self):
        res = pas("intermediate", 2)
        tr = res.trace
        qb = next(k for k, p in enumerate(tr["players"]) if p["label"] == "QB")
        self.assertEqual(tr["ball"][0][2], 0)                                       # image 0 : le snap, ballon au sol sous le centre
        self.assertEqual(tr["ball"][1][:2], tr["frames"][1][2 * qb:2 * qb + 2])

    def test_completion_rate_drops_with_depth(self):
        def rate(concept):
            res = [pas(concept, s) for s in range(400)]
            att = [r for r in res if r.kind in ("complete", "incomplete", "interception")]
            return sum(r.kind == "complete" for r in att) / max(1, len(att))
        self.assertGreater(rate("short"), rate("deep"))

    def test_blitz_beater_keeps_backs_in_protection(self):
        res = pas("short", 1, blitz="all_out", tag="blitz_beater")
        self.assertLessEqual(len(res.reads), 2)


class GameIn2D(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.res = simulate_game(roster.load_team("Patriots"), roster.load_team("Chiefs"), seed=5, engine="2d")

    def test_supported_plays_carry_a_trace_and_the_others_stay_abstract(self):
        scrim = [e for e in self.res.events if e.type in ("run", "pass", "sack")]
        self.assertTrue(scrim)
        for e in scrim:
            play = e.offense_call.get("play")
            supported = plays2d.supports("run" if play in PB.RUN_PLAYS else "pass", play)
            self.assertEqual(e.trace is not None, supported, play)

    def test_stats_stay_coherent(self):
        stats = self.res.stats.values()
        self.assertEqual(sum(s["pass_yds"] for s in stats), sum(s["rec_yds"] for s in stats))
        self.assertEqual(sum(s["pass_cmp"] for s in stats), sum(s["rec"] for s in stats))
        pts = sum(self.res.score.values())
        self.assertTrue(0 <= pts < 120)

    def test_events_file_does_not_store_traces(self):
        d = adapter._event_dict(next(e for e in self.res.events if e.trace))
        self.assertNotIn("trace", d)
        json.dumps(d)

    def test_replay_marks_the_highlights(self):
        plays = view2d.payload(self.res)["plays"]
        evs = {e.play_id: e for e in self.res.events}
        for p in plays:
            e = evs[p["id"]]
            if e.touchdown and e.type in ("run", "pass"):
                self.assertEqual(p["hl"], "td")
            if p["hl"] == "big":
                self.assertGreaterEqual(e.yards, 20)
        self.assertTrue(any(p["hl"] for p in plays))

    def test_replay_page_contains_the_plays(self):
        html = view2d.render_html(self.res)
        self.assertIn("<canvas", html)
        self.assertIn('"frames"', html)

    def test_abstract_engine_is_unchanged_by_default(self):
        a = simulate_game(roster.load_team("Patriots"), roster.load_team("Chiefs"), seed=11)
        self.assertTrue(all(e.trace is None for e in a.events))

    def test_presnap_look_never_changes_the_game(self):
        seen = []

        class Watcher:
            def presnap(self, s, call, look, game):
                seen.append(look)
                return None
        with mock.patch.object(audibles, "ENABLED", False):          # un contrôleur pré-snap reprend la main sur les audibles de l'attaque (voir Game._auto_audibles) : on les coupe pour isoler l'observation
            a = simulate_game(roster.load_team("Patriots"), roster.load_team("Chiefs"), seed=7, engine="2d", keep_traces=False)
            b = simulate_game(roster.load_team("Patriots"), roster.load_team("Chiefs"), seed=7, engine="2d", keep_traces=False,
                              controllers={"Patriots": Watcher()})
        self.assertEqual(a.score, b.score)
        self.assertEqual([e.type for e in a.events], [e.type for e in b.events])
        self.assertTrue(seen)
        look = seen[0]
        self.assertEqual(len(look["players"]), 22)
        self.assertEqual(len(look["frames"][0]), 44)
        self.assertTrue(all(x < look["los"] * look["scale"] + 1 for x in look["frames"][0][:22:2]))   # l'attaque est derrière la ligne

    def test_unknown_engine_is_refused(self):
        with self.assertRaises(ValueError):
            simulate_game(roster.load_team("Patriots"), roster.load_team("Chiefs"), seed=1, engine="3d")


class PassSituation(unittest.TestCase):
    def setUp(self):                                    # these tests measure attributes, not playbook knowledge: players start from the former, higher default mastery
        from unittest import mock
        from FootballEngine import knowledge as KN
        patcher = mock.patch.object(KN, "default_mastery", side_effect=lambda exp, learning: max(38.0, min(74.0, 52.0 + 2.2 * min(max(exp, 0.0), 8.0) + 0.2 * (learning - 70.0))))
        patcher.start()
        from Players import spread                      # calibrated on the raw attributes whatever the league's spread (the engine converts the scale only above WIDE_STD)
        scale = mock.patch.object(spread, "WIDE_STD", 5.5)
        scale.start()
        roster.clear_cache()                            # teams are built with the default mastery in force
        self.addCleanup(patcher.stop)
        self.addCleanup(scale.stop)
        self.addCleanup(roster.clear_cache)

    def test_third_down_routes_and_reads_go_past_the_sticks(self):
        def conv(down, to_go):
            n = ok = 0
            for cov in ("cover_1", "cover_2", "cover_3"):      # en cover 3 seule, le gain après réception suffit souvent : le réglage se voit sur l'ensemble
                for seed in range(150):
                    a, b, off, dfn = units(def_id="nickel", kind="pass")
                    r = plays2d.pass_2d(off, dfn, PB.PASS_CONCEPTS["short"], PB.COVERAGES[cov], PB.BLITZES["none"], None, (None, None),
                                        70, 70, random.Random(seed), 70, formation="shotgun", record=False, down=down, to_go=to_go)
                    if r.kind == "complete":
                        n += 1
                        ok += r.yards >= to_go
            return ok / max(1, n)
        self.assertGreater(conv(3, 8), conv(1, 8) + 0.1)

    def test_clean_pocket_without_an_open_receiver_throws_it_away_sometimes(self):
        kinds = [pas("verticals", seed=s, record=False).kind for s in range(200)]
        self.assertIn("throwaway", kinds)


class RunShape(unittest.TestCase):
    def test_runs_gain_yards_after_contact_and_the_middle_of_the_distribution_is_there(self):
        ys = []                                                  # plusieurs équipes et plusieurs fronts : face au même front et aux mêmes joueurs, les gains varient encore peu
        for i, (a, b) in enumerate((("Patriots", "Chiefs"), ("Lions", "Ravens"), ("Eagles", "Bears"), ("Bills", "Jets"))):
            for j, (d, front) in enumerate((("nickel", "over"), ("nickel", "under"), ("4-3", "under"))):
                _, _, off, dfn = units(def_id=d, off_name=a, def_name=b)
                dfn.front = front
                ys += [plays2d.run_2d(off, dfn, PB.RUN_PLAYS[("inside_center", "outside_left", "inside_left", "power_left")[s % 4]], PB.COVERAGES["cover_3"], (None, None), 70, 70,
                                      random.Random(1000 * i + 100 * j + s), formation="ace", blitz=PB.BLITZES["none"], los=30, record=False).yards for s in range(40)]
        mid = sum(4 <= y <= 9 for y in ys) / len(ys)
        long_ = sum(y >= 10 for y in ys) / len(ys)
        self.assertGreater(mid, 0.25)
        self.assertGreater(mid, 2.5 * long_)

    def test_drive_after_contact_only_on_runs(self):
        plays2d.T2.RUN_DRIVE, old = 0.0, plays2d.T2.RUN_DRIVE
        try:
            base = sum(run(seed=s, record=False).yards for s in range(120))
        finally:
            plays2d.T2.RUN_DRIVE = old
        self.assertGreater(sum(run(seed=s, record=False).yards for s in range(120)), base)


class UnlearnedPlays(unittest.TestCase):
    def test_a_badly_known_play_shows_on_the_field(self):
        a, b, off, dfn = units(def_id="nickel", kind="pass")
        wr = off.wrs[0]
        skills = plays2d.KN.AS.skills_for("WR", "dig")
        wr.mastery = dict(wr.mastery or {}, dig=0.0, **{s: 30.0 for s in skills})
        short, late = plays2d._unlearned(wr, "dig")
        self.assertLess(short, 1.0)
        self.assertGreater(late, 0.1)
        wr.mastery.update({"dig": 90.0, **{s: 90.0 for s in skills}})
        self.assertEqual(plays2d._unlearned(wr, "dig"), (1.0, 0.0))

    def test_the_receiver_is_late_in_the_trace(self):
        def x_at(m, t=1.0):
            a, b, off, dfn = units(def_id="nickel", kind="pass")
            for p in off.wrs + off.tes + off.rbs:
                p.mastery = {"deep": m}
            res = plays2d.pass_2d(off, dfn, PB.PASS_CONCEPTS["deep"], PB.COVERAGES["cover_3"], PB.BLITZES["none"], None, (None, None), 70, 70,
                                  random.Random(3), 70, formation="shotgun")
            tr = res.trace
            k = next(i for i, p in enumerate(tr["players"]) if p["group"] == "WR")
            f = int(t / tr["dt"])
            return tr["frames"][f][2 * k] - tr["frames"][0][2 * k]
        self.assertLess(x_at(25.0), x_at(80.0))


class SpecialTeams(unittest.TestCase):
    """Retours de kickoff et de dégagement joués dans l'espace (FootballEngine/returns2d.py)."""

    def teams(self):
        return roster.load_team("Patriots").fresh(), roster.load_team("Chiefs").fresh()

    def test_kickoff_return_is_played_in_space(self):
        from FootballEngine import returns2d as RT
        a, b = self.teams()
        r = RT.kickoff_return(a, b, b.best("K"), random.Random(2))
        self.assertIsNotNone(r.returner)
        self.assertGreater(r.end_x, r.catch_x)
        self.assertEqual(len(r.trace["players"]), 22)      # sans kicker dans l'effectif, un remplaçant botte à l'écran
        self.assertTrue(any(m["type"] == "catch" for m in r.trace["marks"]))

    def test_a_short_hang_time_leaves_no_time_to_cover(self):
        from FootballEngine import returns2d as RT
        long_fc = short_fc = 0
        for seed in range(40):
            a, b = self.teams()
            long_fc += RT.return_2d(a, b, "punt", 60.0, 15.0, G.MID, 5.2, random.Random(seed), record=False).fair_catch
            a, b = self.teams()
            short_fc += RT.return_2d(a, b, "punt", 60.0, 15.0, G.MID, 2.6, random.Random(seed), record=False).fair_catch
        self.assertGreater(long_fc, short_fc)

    def test_a_faster_returner_gains_more(self):
        from FootballEngine import returns2d as RT

        def mean(boost):
            tot = 0
            for seed in range(60):
                a, b = self.teams()
                RT.returner_of(a, "kickoff").boost += boost
                tot += RT.kickoff_return(a, b, b.best("K"), random.Random(seed), record=False).end_x
            return tot / 60
        self.assertGreater(mean(15.0), mean(-15.0))

    def test_games_in_2d_play_the_returns(self):
        res = simulate_game(roster.load_team("Patriots"), roster.load_team("Chiefs"), seed=3, engine="2d")
        st = [e for e in res.events if e.type in ("kickoff", "punt") and e.result in ("return", "fair_catch") and e.trace and not e.trace.get("scene")]     # un punt qui tombe près de l'en-but reste tiré au sort (scène d'affichage)
        self.assertTrue(st)
        self.assertTrue(all(e.trace and e.trace["teams"]["O"] == e.next_situation.offense for e in st if not e.touchdown and "return_fumble" not in e.flags))
        self.assertTrue(all(e.players.get("returner") for e in st))
        abstract = simulate_game(roster.load_team("Patriots"), roster.load_team("Chiefs"), seed=3)
        self.assertFalse(any(e.players.get("returner") for e in abstract.events if e.result == "return"))


class TeamColors(unittest.TestCase):
    def test_team_info_holds_the_colors(self):
        colors = roster.team_colors()
        self.assertEqual(len(colors), 32)
        self.assertTrue(all(c["primary"].startswith("#") and len(c["primary"]) == 7 for c in colors.values()))

    def test_replay_kits_avoid_two_similar_colors(self):
        kits = view2d.kit_colors("A", "B", {"A": {"primary": "#AA0000", "secondary": "#FFFFFF"}, "B": {"primary": "#B00000", "secondary": "#002244"}})
        self.assertEqual(kits["A"]["fill"], "#AA0000")
        self.assertEqual(kits["B"]["fill"], "#002244")                 # l'équipe à l'extérieur passe sur sa couleur secondaire
        self.assertIn(kits["A"]["text"], ("#111111", "#ffffff"))

    def test_missing_colors_fall_back_to_defaults(self):
        kits = view2d.kit_colors("X", "Y", {})
        self.assertEqual((kits["X"]["fill"], kits["Y"]["fill"]), roster.DEFAULT_COLORS)


class Calibration(unittest.TestCase):
    def test_bench_compares_both_engines_on_the_same_plays(self):
        st = compare2d.bench("inside_left", 30, 1)
        self.assertEqual(st["abstract"]["run_play.n"], st["2d"]["run_play.n"])
        m = compare2d.metrics(st["2d"])
        self.assertTrue(0.0 < m["run_play"]["ypc"] < 12.0)

    def test_better_receivers_gain_more_in_2d(self):
        base = boosted = 0.0
        for concept in ("short", "intermediate", "deep"):
            base += compare2d._per_play(compare2d.bench(concept, 200, 3)["2d"])
            boosted += compare2d._per_play(compare2d.bench(concept, 200, 3, ("off", ("WR", "TE"), 15.0))["2d"])
        self.assertGreater(boosted, base)


class ScreenTrap(unittest.TestCase):
    """Deviner « passe » face à un écran : la défense tombe dans le piège, en 2D comme dans le moteur simulé."""

    def test_guessing_pass_against_a_screen_helps_the_offense(self):
        from FootballEngine import plays2d
        from FootballEngine.playbook import BLITZES, COVERAGES, PASS_CONCEPTS
        seen = []
        real = plays2d.defense_tag_points
        with unittest.mock.patch.object(plays2d, "defense_tag_points", lambda *a: seen.append(a[3]) or real(*a)):
            for name in ("screen", "stick"):
                try:
                    plays2d._receiver_ctx(unittest.mock.MagicMock(wrs=[], tes=[], rbs=[]), None, PASS_CONCEPTS[name], COVERAGES["cover_3"], BLITZES["none"], None, ("pass", None), 70.0, 70.0, 0.0, 0.0, False)
                except ZeroDivisionError:
                    pass
        self.assertEqual(seen, ["screen", None])
        self.assertLess(real(("pass", None), "pass", "short", "screen"), 0)


if __name__ == "__main__":
    unittest.main()
