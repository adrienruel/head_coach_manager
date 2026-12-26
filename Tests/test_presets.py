"""
Tests des presets (Game/presets.py) et du démarrage « nouvelle partie » du serveur (engine.fresh_start).
Tout se passe dans un dossier temporaire : aucun fichier de partie réel n'est touché.
    python -m unittest Tests.test_presets -v
"""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from Game import engine, presets  # noqa: E402


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


class InTempProject(unittest.TestCase):
    def setUp(self):
        self._cwd = os.getcwd()
        self.tmp = tempfile.TemporaryDirectory()
        os.chdir(self.tmp.name)
        for folder in presets.DATA_FOLDERS:
            write(f"{folder}/data.csv", f"{folder},v1\n")
        write("Game/dummy", "")
        write("Games/2027/season_standings.csv", "Team,Wins\nA,10\n")
        write("Games/2027/super_bowl_result.csv", "Home,Away\nA,B\n")
        write("Games/2027/GameLogs/1_play_log.csv", "x\n")

    def tearDown(self):
        os.chdir(self._cwd)
        self.tmp.cleanup()


class SnapshotRestore(InTempProject):
    def test_roundtrip_restores_every_data_folder(self):
        presets.snapshot("p1", "Mon preset", {"phase": "draft", "team": "A", "year": 2028})
        for folder in presets.DATA_FOLDERS:
            write(f"{folder}/data.csv", f"{folder},CHANGED\n")
            write(f"{folder}/extra.csv", "new\n")
        save = presets.restore("p1")
        for folder in presets.DATA_FOLDERS:
            self.assertEqual(read(f"{folder}/data.csv"), f"{folder},v1\n")
        self.assertEqual(save["team"], "A")
        self.assertEqual(save["phase"], "draft")

    def test_a_starting_league_does_not_bring_half_a_season_with_it(self):
        """Un point de départ pris sur un dossier où traînait un bout de saison : ses statistiques s'affichaient dans la nouvelle partie."""
        write("Games/2028/player_stats.csv", "player_id\nx\n")
        presets.snapshot("start", "x", {"phase": "resign", "year": 2028}, kind="template")
        presets.snapshot("mid", "x", {"phase": "season", "year": 2028}, kind="template")
        presets.restore("mid")
        self.assertTrue(os.path.exists("Games/2028/player_stats.csv"))                  # scénario en cours de saison : ses résultats restent
        presets.restore("start")
        self.assertFalse(os.path.exists("Games/2028"))
        self.assertTrue(os.path.exists("Games/2027/season_standings.csv"))

    def test_game_logs_are_not_copied_but_results_are(self):
        presets.snapshot("p1", "x", {"phase": "season_done", "team": "A", "year": 2027})
        snap = os.path.join(presets.PRESET_DIR, "p1", "games", "2027")
        self.assertTrue(os.path.exists(os.path.join(snap, "season_standings.csv")))
        self.assertFalse(os.path.exists(os.path.join(snap, "GameLogs")))                 # un seul fichier compressé, pas des centaines

    def test_a_loaded_game_finds_its_box_scores(self):
        write("Games/2027/GameLogs/1_events.json", "[1]")
        write("Games/2027/GameLogs/2_live.flag", "")
        write("Games/2027/GameLogs/2_play_log.csv", "live\n")
        presets.snapshot("mid", "x", {"phase": "season", "team": "A", "year": 2027, "week": 3})
        presets.snapshot("start", "x", {"phase": "resign", "year": 2027}, kind="template")
        self.assertFalse(os.path.exists(os.path.join(presets.PRESET_DIR, "start", "games", "2027", presets.LOGS)))
        presets.restore("start")                                                         # le jeu relancé repart d'un point de départ
        self.assertFalse(os.path.exists("Games/2027/GameLogs/1_events.json"))
        presets.restore("mid")
        self.assertEqual(sorted(os.listdir("Games/2027/GameLogs")), ["1_events.json", "2_live.flag", "2_play_log.csv"])
        self.assertFalse(os.path.exists(f"Games/2027/{presets.LOGS}"))

    def test_a_loaded_game_finds_its_own_past_and_nothing_else(self):
        write("Games/2024/awards.json", "mine")
        write("Games/2024/GameLogs/1_events.json", "[]")
        presets.snapshot("mine", "x", {"phase": "season", "team": "A", "year": 2027})
        write("Games/2024/awards.json", "another league")                                # une autre partie jouée entre-temps
        write("Games/2025/awards.json", "another league")
        presets.restore("mine")
        self.assertEqual(read("Games/2024/awards.json"), "mine")
        self.assertFalse(os.path.exists("Games/2025"))
        self.assertFalse(os.path.exists("Games/2024/GameLogs"))

    def test_restore_removes_seasons_from_the_future_and_keeps_the_past(self):
        presets.snapshot("p1", "x", {"phase": "resign", "year": 2028})
        write("Games/2028/season_results.csv", "stale\n")       # une partie jouée ensuite
        write("Games/2029/season_results.csv", "stale\n")
        presets.restore("p1")
        self.assertFalse(os.path.exists("Games/2028"))
        self.assertFalse(os.path.exists("Games/2029"))
        self.assertTrue(os.path.exists("Games/2027/season_standings.csv"))

    def test_restore_brings_back_the_in_progress_season(self):
        write("Games/2028/season_results.csv", "Home,Away,Home_Score,Away_Score\nA,B,1,2\n")
        presets.snapshot("mid", "x", {"phase": "season", "team": "A", "year": 2028, "week": 1})
        write("Games/2028/season_results.csv", "Home,Away,Home_Score,Away_Score\n")
        presets.restore("mid")
        self.assertIn("A,B,1,2", read("Games/2028/season_results.csv"))

    def test_restore_recreates_the_game_logs_folder_for_the_season_in_progress(self):
        presets.snapshot("mid", "x", {"phase": "season", "team": "A", "year": 2027, "week": 3})
        presets.restore("mid")
        self.assertTrue(os.path.isdir("Games/2027/GameLogs"))

    def test_restore_clears_state_files_the_preset_does_not_have(self):
        presets.snapshot("p1", "x", {"phase": "resign", "year": 2028})
        write("Rosters/roster_flags.csv", "player_id,flag\nA,IR\n")      # état laissé par une partie précédente
        presets.restore("p1")
        self.assertFalse(os.path.exists("Rosters/roster_flags.csv"))

    def test_unknown_preset_and_base_protection(self):
        with self.assertRaises(ValueError):
            presets.restore("nope")
        presets.snapshot(presets.BASE, "base", {"phase": "setup", "year": 2028}, kind="template")
        with self.assertRaises(ValueError):
            presets.delete(presets.BASE)

    def test_listing_has_templates_before_saves(self):
        presets.snapshot("s1", "save", {"phase": "draft", "team": "A", "year": 2028}, kind="save")
        presets.snapshot("t1", "tpl", {"phase": "setup", "year": 2028}, kind="template")
        kinds = [m["kind"] for m in presets.list_presets()]
        self.assertEqual(kinds, ["template", "save"])


class CompactPresets(InTempProject):
    def test_snapshot_is_gzipped_and_restores_identically(self):
        big = "a,b\n" + "1,2\n" * 5000
        write("Players/data.csv", big)
        presets.snapshot("p1", "x", {"phase": "resign", "year": 2028})
        stored = os.path.join(presets.PRESET_DIR, "p1", "data", "Players")
        self.assertIn("data.csv.gz", os.listdir(stored))
        self.assertNotIn("data.csv", os.listdir(stored))
        self.assertLess(os.path.getsize(os.path.join(stored, "data.csv.gz")), len(big) / 10)
        write("Players/data.csv", "autre\n")
        presets.restore("p1")
        self.assertEqual(read("Players/data.csv"), big)

    def test_old_raw_presets_still_restore_and_can_be_compacted(self):
        presets.snapshot("old", "x", {"phase": "resign", "year": 2028})
        stored = os.path.join(presets.PRESET_DIR, "old", "data", "Players")
        import gzip
        with gzip.open(os.path.join(stored, "data.csv.gz"), "rb") as f:         # on refait un preset à l'ancienne : CSV brut
            raw = f.read()
        os.remove(os.path.join(stored, "data.csv.gz"))
        with open(os.path.join(stored, "data.csv"), "wb") as f:
            f.write(raw)
        write("Players/data.csv", "autre\n")
        presets.restore("old")
        self.assertEqual(read("Players/data.csv").splitlines(), raw.decode().splitlines())
        before, after = presets.compact("old")
        self.assertGreater(before, 0)
        self.assertTrue(os.path.exists(os.path.join(stored, "data.csv.gz")) and not os.path.exists(os.path.join(stored, "data.csv")))
        write("Players/data.csv", "autre\n")
        presets.restore("old")
        self.assertEqual(read("Players/data.csv").splitlines(), raw.decode().splitlines())


class LockedFiles(InTempProject):
    """Régression : « PermissionError [WinError 5] » en réécrivant un preset (fichiers en lecture seule / verrouillés par OneDrive)."""

    def test_snapshot_over_a_preset_with_read_only_files(self):
        import stat
        presets.snapshot("autosave", "v1", {"phase": "draft", "team": "A", "year": 2028}, kind="save")
        for root, _, files in os.walk(os.path.join(presets.PRESET_DIR, "autosave")):
            for f in files:
                os.chmod(os.path.join(root, f), stat.S_IREAD)                 # lecture seule, comme un fichier verrouillé
        write("Rosters/data.csv", "Rosters,v2\n")
        presets.snapshot("autosave", "v2", {"phase": "draft", "team": "A", "year": 2028}, kind="save")
        self.assertEqual(presets.get_meta("autosave")["label"], "v2")
        write("Rosters/data.csv", "Rosters,other\n")
        presets.restore("autosave")
        self.assertEqual(read("Rosters/data.csv"), "Rosters,v2\n")

    def test_restore_over_read_only_data_files_and_delete(self):
        import stat
        presets.snapshot("p1", "x", {"phase": "resign", "year": 2028})
        os.chmod("Players/data.csv", stat.S_IREAD)
        presets.restore("p1")
        presets.delete("p1")
        self.assertFalse(presets.exists("p1"))


class SaveFile(InTempProject):
    def test_reading_while_another_thread_writes_never_sees_a_partial_file(self):
        """Régression : une lecture pendant une écriture (tâche longue + interface) lisait un JSON tronqué."""
        import threading
        big = {"phase": "season", "team": "A", "market_ref": [f"PLY{i:06d}" for i in range(4000)], "year": 2028}
        engine.write_save(big)
        stop = threading.Event()

        def writer():
            n = 0
            while not stop.is_set():
                engine.write_save({**big, "week": n})
                n += 1

        t = threading.Thread(target=writer)
        t.start()
        try:
            for _ in range(300):
                self.assertEqual(engine.load_save()["phase"], "season")
        finally:
            stop.set()
            t.join()

    def test_write_leaves_no_temporary_file(self):
        engine.write_save({"phase": "setup"})
        self.assertFalse(os.path.exists(engine.SAVE_PATH + ".tmp"))


class BasePreset(InTempProject):
    def test_base_comes_from_the_oldest_backup_not_from_current_data(self):
        for ts, text in (("20260101_000000", "pristine"), ("20260202_000000", "later")):
            write(f"{presets.BACKUP_DIR}/{ts}/Players/data.csv", f"{text}\n")
        write("Players/data.csv", "damaged by a game\n")
        presets.ensure_base(2027)
        write("Players/data.csv", "changed again\n")
        presets.restore(presets.BASE)
        self.assertEqual(read("Players/data.csv"), "pristine\n")
        self.assertEqual(presets.get_meta(presets.BASE)["year"], 2028)

    def test_base_falls_back_to_current_data_without_backup(self):
        presets.ensure_base(2027)
        write("Players/data.csv", "changed\n")
        presets.restore(presets.BASE)
        self.assertEqual(read("Players/data.csv"), "Players,v1\n")

    def test_ensure_base_does_not_overwrite_an_existing_base(self):
        presets.ensure_base(2027)
        write("Players/data.csv", "changed\n")
        presets.ensure_base(2027)
        presets.restore(presets.BASE)
        self.assertEqual(read("Players/data.csv"), "Players,v1\n")


class FreshStart(InTempProject):
    def test_restart_resets_data_and_keeps_the_old_game_in_autosave(self):
        engine.write_save({"phase": "draft", "team": "Eagles", "team_index": 0, "year": 2028, "cap": 1})
        presets.ensure_base(2027)
        write("Rosters/data.csv", "Rosters,played a lot\n")           # la partie a modifié les données
        name = engine.fresh_start()
        self.assertEqual(name, presets.BASE)
        self.assertEqual(read("Rosters/data.csv"), "Rosters,v1\n")      # données remises à zéro
        save = engine.load_save()
        self.assertEqual(save["phase"], "setup")
        self.assertNotIn("team", save)
        auto = presets.get_meta(presets.AUTOSAVE)
        self.assertEqual((auto["team"], auto["phase"]), ("Eagles", "draft"))

    def test_the_autosaved_game_can_be_loaded_back(self):
        engine.write_save({"phase": "draft", "team": "Eagles", "team_index": 0, "year": 2028, "cap": 1,
                           "draft": {"picks": [{"pick": 1}]}})
        presets.ensure_base(2027)
        write("Rosters/data.csv", "Rosters,mid game\n")
        engine.fresh_start()
        engine.preset_load(presets.AUTOSAVE)
        self.assertEqual(read("Rosters/data.csv"), "Rosters,mid game\n")  # retrouvé tel qu'au redémarrage
        self.assertEqual(engine.load_save()["draft"]["picks"][0]["pick"], 1)

    def test_going_home_keeps_the_game_in_autosave_and_returns_to_team_selection(self):
        presets.ensure_base(2027)
        engine.write_save({"phase": "season", "team": "Eagles", "team_index": 0, "year": 2028, "cap": 1, "week": 5})
        write("Rosters/data.csv", "Rosters,season in progress\n")
        result = engine.go_home()
        self.assertTrue(result["ok"])
        self.assertEqual(engine.load_save()["phase"], "setup")
        self.assertEqual(read("Rosters/data.csv"), "Rosters,v1\n")
        engine.preset_load(presets.AUTOSAVE)                                       # on peut retrouver la partie
        self.assertEqual((engine.load_save()["team"], engine.load_save()["week"]), ("Eagles", 5))
        self.assertEqual(read("Rosters/data.csv"), "Rosters,season in progress\n")

    def test_prepared_template_is_preferred_over_base(self):
        presets.ensure_base(2027)
        presets.snapshot(presets.READY, "prête", {"phase": "resign", "year": 2028}, kind="template")
        self.assertEqual(engine.fresh_start(), presets.READY)

    def test_first_ever_start_without_a_save_works(self):
        self.assertFalse(os.path.exists(engine.SAVE_PATH))
        self.assertEqual(engine.fresh_start(), presets.BASE)
        self.assertEqual(engine.load_save()["year"], 2028)
        self.assertFalse(presets.exists(presets.AUTOSAVE))

    def test_cannot_save_without_a_game_or_load_a_template_as_a_save(self):
        with self.assertRaises(ValueError):
            engine.preset_save({"phase": "setup"}, "x")
        presets.ensure_base(2027)
        with self.assertRaises(ValueError):
            engine.preset_load(presets.BASE)


if __name__ == "__main__":
    unittest.main()
