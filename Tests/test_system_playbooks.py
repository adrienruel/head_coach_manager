"""Playbooks des systèmes : chaque philosophie met dans son livre ce que son stéréotype y met (jeux par type, formations, personnels, fronts, couvertures, blitzes)."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from FootballEngine import concepts as CPT, playbook as PB, schemes as SCH, system_playbooks as SP  # noqa: E402
from Tests.test_defense_fronts import defense_calls  # noqa: E402
from Tests.test_playbook_formations import calls, share  # noqa: E402

COUNT = SP.summary(SCH.OFFENSE_SCHEMES, SCH.DEFENSE_SCHEMES)
OFF, DEF = COUNT["offense"], COUNT["defense"]


def in_book(system, pid):
    return SCH.play_weight(SCH.OFFENSE_SCHEMES[system], "runs" if pid in PB.RUN_PLAYS else "concepts", pid) >= SP.IN_BOOK


def forms(system):
    return {f for f, w in SCH.OFFENSE_SCHEMES[system]["formations"].items() if w >= SP.IN_BOOK}


class Complete(unittest.TestCase):
    def test_every_system_lists_every_play_and_names_only_real_ones(self):
        for name, spec in SP.OFFENSE.items():
            t = SP.offense_tables(name)
            self.assertEqual(set(t["runs"]), set(PB.RUN_PLAYS), name)
            self.assertEqual(set(t["concepts"]), set(PB.PASS_CONCEPTS), name)
            self.assertTrue(set(t["formations"]) <= set(PB.FORMATIONS), name)
            self.assertTrue(set(t["personnel"]) <= set(PB.OFF_PERSONNEL), name)
        self.assertEqual(set(SP.OFFENSE), set(SCH.OFFENSE_SCHEMES))
        self.assertEqual(set(SP.DEFENSE), set(SCH.DEFENSE_SCHEMES))

    def test_a_misspelled_play_is_an_error(self):
        with self.assertRaises(ValueError):
            SP._expand({"powr": 1.0}, set(PB.RUN_PLAYS))

    def test_defenses_list_every_coverage_and_blitz_type(self):
        for name, s in SCH.DEFENSE_SCHEMES.items():
            self.assertEqual(set(s["coverage"]), set(PB.COVERAGES), name)
            self.assertEqual(set(s["blitz_types"]), {b for b in PB.BLITZES if b != "none"}, name)
            self.assertTrue(set(s["fronts"]) <= set(PB.DEF_FRONTS), name)

    def test_the_signature_plays_are_in_the_book(self):
        for name, s in SCH.OFFENSE_SCHEMES.items():
            self.assertTrue(all(in_book(name, p) for p in s["signature"]), name)
        for name, s in SCH.DEFENSE_SCHEMES.items():
            self.assertTrue(all(s["coverage"][c] >= SP.IN_BOOK_DEF for c in s["signature"]), name)

    def test_no_two_systems_share_a_playbook(self):
        names = list(SCH.OFFENSE_SCHEMES)
        sets = {n: {p for p in list(PB.RUN_PLAYS) + list(PB.PASS_CONCEPTS) if in_book(n, p)} for n in names}
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                jaccard = len(sets[a] & sets[b]) / len(sets[a] | sets[b])
                self.assertLess(jaccard, 0.8, (a, b, jaccard))


class OffenseStereotypes(unittest.TestCase):
    def test_west_coast_throws_short_and_rarely_deep(self):
        t = OFF["West Coast"]["types"]
        self.assertGreaterEqual(t["pass_short"] + t["screen"], 3 * t["pass_deep"])
        self.assertTrue({"split_back", "under_center", "i_form"} <= forms("West Coast"))
        self.assertTrue(forms("West Coast").isdisjoint({"heavy", "wing", "empty", "bunch"}))
        self.assertEqual(t["option"], 0)

    def test_air_coryell_goes_deep(self):
        deep = {n: v["types"]["pass_deep"] for n, v in OFF.items()}
        self.assertEqual(max(deep, key=deep.get), "Air Coryell")
        self.assertGreaterEqual(deep["Air Coryell"], 15)
        self.assertIn("offset_i", forms("Air Coryell"))
        self.assertEqual(max(SCH.OFFENSE_SCHEMES["Air Coryell"]["formations"], key=SCH.OFFENSE_SCHEMES["Air Coryell"]["formations"].get), "offset_i")

    def test_air_raid_is_spread_with_few_runs_and_no_play_action(self):
        t = OFF["Air Raid / Spread"]["types"]
        self.assertLessEqual(t["play_action"], 1)
        self.assertEqual(forms("Air Raid / Spread") & {"heavy", "wing", "i_form", "offset_i", "weak_i", "split_back", "under_center", "ace"}, set())
        self.assertTrue({"shotgun", "trips", "empty", "doubles", "bunch"} <= forms("Air Raid / Spread"))
        self.assertEqual(max(SCH.OFFENSE_SCHEMES["Air Raid / Spread"]["formations"], key=SCH.OFFENSE_SCHEMES["Air Raid / Spread"]["formations"].get), "trips")
        self.assertLess(OFF["Air Raid / Spread"]["total"], OFF["Erhardt-Perkins"]["total"] * 0.75)       # few concepts, mastered deeply
        self.assertFalse(in_book("Air Raid / Spread", "power_left") or in_book("Air Raid / Spread", "iso_left"))

    def test_erhardt_perkins_has_the_biggest_book_and_every_formation(self):
        self.assertEqual(max(OFF, key=lambda n: OFF[n]["total"]), "Erhardt-Perkins")
        self.assertEqual(OFF["Erhardt-Perkins"]["formations"], len(PB.FORMATIONS))
        self.assertGreaterEqual(OFF["Erhardt-Perkins"]["personnel"], max(v["personnel"] for k, v in OFF.items() if k != "Erhardt-Perkins"))

    def test_wide_zone_is_outside_zone_and_play_action(self):
        t = OFF["Wide Zone (Shanahan)"]["types"]
        self.assertGreaterEqual(t["play_action"], 12)
        self.assertGreaterEqual(t["play_action"], max(v["types"]["play_action"] for k, v in OFF.items() if k != "Power Run") - 0)
        w = lambda p: SCH.play_weight(SCH.OFFENSE_SCHEMES["Wide Zone (Shanahan)"], "runs", p)       # noqa: E731
        self.assertGreater(w("outside_left"), w("inside_left"))
        self.assertGreater(w("stretch_left"), w("power_left"))
        self.assertIn("wing", forms("Wide Zone (Shanahan)"))

    def test_power_run_is_downhill_with_heavy_sets_and_play_action(self):
        t = OFF["Power Run"]["types"]
        self.assertEqual(max(OFF, key=lambda n: OFF[n]["types"]["run"]), "Power Run")
        self.assertGreaterEqual(t["play_action"], 8)
        self.assertTrue({"offset_i", "i_form", "heavy", "wing", "ace"} <= forms("Power Run"))
        self.assertTrue(forms("Power Run").isdisjoint({"shotgun", "empty", "trips", "doubles", "bunch", "trey", "twins"}))
        self.assertEqual(max(SCH.OFFENSE_SCHEMES["Power Run"]["formations"], key=SCH.OFFENSE_SCHEMES["Power Run"]["formations"].get), "offset_i")
        self.assertGreater(SCH.OFFENSE_SCHEMES["Power Run"]["personnel"]["22"], SCH.OFFENSE_SCHEMES["Power Run"]["personnel"]["11"] * 4)

    def test_option_has_every_read_run_and_a_spread_backfield(self):
        t = OFF["Option / RPO"]["types"]
        self.assertEqual(t["option"], max(v["types"]["option"] for v in OFF.values()))
        self.assertGreaterEqual(t["option"], 24)
        self.assertTrue({"pistol", "shotgun", "trey"} <= forms("Option / RPO"))
        self.assertTrue(forms("Option / RPO").isdisjoint({"heavy", "i_form", "weak_i", "ace", "bunch"}))

    def test_the_formation_counts_follow_the_system(self):
        f = {n: v["formations"] for n, v in OFF.items()}
        self.assertEqual(max(f, key=f.get), "Erhardt-Perkins")
        self.assertLess(f["Option / RPO"], f["Erhardt-Perkins"] - 5)
        self.assertLessEqual(f["Air Raid / Spread"], 9)


class RealizedCalls(unittest.TestCase):
    """Ce que l'IA appelle vraiment, sur des situations variées."""

    def test_air_raid_lines_up_spread_and_in_ten_personnel(self):
        cs = calls("Air Raid / Spread", n=2500)
        self.assertGreaterEqual(share(cs, lambda c: c.formation in ("shotgun", "trips", "empty", "doubles", "bunch", "trey", "twins")), 0.85)
        self.assertLessEqual(share(cs, lambda c: c.formation in ("under_center", "heavy", "wing", "offset_i", "i_form", "weak_i", "ace")), 0.08)          # short yardage still goes under center sometimes
        self.assertGreaterEqual(share(cs, lambda c: c.personnel in ("10", "20")), 0.3)
        self.assertLessEqual(share(cs, lambda c: c.play in PB.PASS_CONCEPTS and PB.PASS_CONCEPTS[c.play].play_action), 0.03)          # rien au playbook, une improvisation de temps en temps

    def test_power_run_uses_heavy_personnel_and_stays_under_center(self):
        cs = calls("Power Run", n=2500)
        self.assertGreaterEqual(share(cs, lambda c: c.personnel in ("12", "21", "22", "13")), 0.6)
        self.assertLessEqual(share(cs, lambda c: c.formation in ("shotgun", "empty", "trips", "doubles")), 0.075)          # vrai taux : 6,4 à 6,6 % sur 20 000 appels
        self.assertGreaterEqual(share(cs, lambda c: c.formation in ("under_center", "i_form", "offset_i", "heavy", "wing", "ace", "off_balanced", "weak_i", "split_back")), 0.7)

    def test_each_system_throws_its_own_depth_and_type(self):
        d = {n: calls(n, n=2500) for n in ("West Coast", "Air Coryell", "Wide Zone (Shanahan)", "Option / RPO", "Power Run")}
        deep = lambda c: c.play in PB.PASS_CONCEPTS and PB.PASS_CONCEPTS[c.play].depth == "deep"  # noqa: E731
        pa = lambda c: c.play in PB.PASS_CONCEPTS and PB.PASS_CONCEPTS[c.play].play_action  # noqa: E731
        opt = lambda c: CPT.grand_type(c.play) == "option"  # noqa: E731
        self.assertGreater(share(d["Air Coryell"], deep), share(d["West Coast"], deep) * 1.5)
        self.assertGreater(share(d["Wide Zone (Shanahan)"], pa), 0.10)
        self.assertGreater(share(d["Power Run"], pa), share(d["West Coast"], pa))
        self.assertGreater(share(d["Option / RPO"], opt), share(d["Power Run"], opt) * 2)


class DefenseStereotypes(unittest.TestCase):
    def test_tampa_2_is_cover_2_and_does_not_blitz(self):
        self.assertEqual(DEF["Tampa 2"]["coverages"], 1)
        self.assertEqual(DEF["Tampa 2"]["blitzes"], 0)
        self.assertEqual(max(SCH.DEFENSE_SCHEMES["Tampa 2"]["coverage"], key=SCH.DEFENSE_SCHEMES["Tampa 2"]["coverage"].get), "cover_2")
        self.assertLessEqual(DEF["Tampa 2"]["fronts"], 5)
        self.assertGreaterEqual(share_of(defense_calls("Tampa 2", n=2500), lambda c: c.coverage == "cover_2"), 0.5)

    def test_seattle_is_cover_3_and_46_is_man_and_pressure(self):
        self.assertGreaterEqual(share_of(defense_calls("Cover 3 (Seattle)", n=2500), lambda c: c.coverage == "cover_3"), 0.55)
        c46, tampa = defense_calls("46 Pressure", n=2500), defense_calls("Tampa 2", n=2500)
        blitz = lambda c: c.blitz != "none"  # noqa: E731
        self.assertGreater(share_of(c46, blitz), 3 * share_of(tampa, blitz))
        self.assertGreaterEqual(DEF["46 Pressure"]["blitzes"], 5)
        self.assertTrue({"stack_46", "bear"} <= {f for f, w in SCH.DEFENSE_SCHEMES["46 Pressure"]["fronts"].items() if w >= SP.IN_BOOK})

    def test_press_man_plays_man_and_fangio_plays_two_high_shells(self):
        man = lambda c: PB.COVERAGES[c.coverage].family == "man"  # noqa: E731
        self.assertGreaterEqual(share_of(defense_calls("Press Man", n=2500), man), 0.6)
        self.assertLessEqual(share_of(defense_calls("Fangio (Cover 6)", n=2500), man), 0.2)
        fangio = SCH.DEFENSE_SCHEMES["Fangio (Cover 6)"]
        self.assertTrue(fangio["coverage"]["cover_6"] >= SP.IN_BOOK_DEF and fangio["coverage"]["cover_4"] >= SP.IN_BOOK_DEF)
        self.assertTrue({"bear", "stack_46"}.isdisjoint(fangio["fronts"]))
        self.assertGreater(SCH.DEFENSE_SCHEMES["Press Man"]["press"], 0.6)

    def test_zone_blitz_blitzes_from_zone_and_the_odd_fronts_belong_to_the_34(self):
        z = defense_calls("Zone Blitz (LeBeau)", n=2500)
        self.assertGreater(share_of(z, lambda c: c.blitz == "zone"), 0.25)
        self.assertEqual(max(SCH.DEFENSE_SCHEMES["3-4 Base"]["personnel"], key=SCH.DEFENSE_SCHEMES["3-4 Base"]["personnel"].get), "3-4")
        self.assertTrue({"okie", "odd_stack", "tite"} <= set(SCH.DEFENSE_SCHEMES["3-4 Base"]["fronts"]))
        self.assertTrue({"okie", "odd_stack", "tite"}.isdisjoint(SCH.DEFENSE_SCHEMES["4-3 Under"]["fronts"]))

    def test_the_multiple_defense_has_everything(self):
        m = DEF["Multiple (Hybrid)"]
        self.assertEqual((m["coverages"], m["blitzes"]), (len(PB.COVERAGES), len(PB.BLITZES) - 1))
        self.assertEqual(m["fronts"], len(PB.DEF_FRONTS))
        self.assertTrue(all(v["fronts"] < m["fronts"] for k, v in DEF.items() if k != "Multiple (Hybrid)"))


def share_of(cs, pred):
    return sum(1 for c in cs if pred(c)) / len(cs)


if __name__ == "__main__":
    unittest.main()
