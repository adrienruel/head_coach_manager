import pandas as pd
from Players.players_progression import compute_grades, _weights_by_position
from Players.development import generate_drive
from concurrent.futures import ProcessPoolExecutor, as_completed

# Imports positionnels
import Players.generate_players.qb_generation as qb
import Players.generate_players.rb_generation as rb
import Players.generate_players.fb_generation as fb
import Players.generate_players.wr_generation as wr
import Players.generate_players.te_generation as te
import Players.generate_players.ol_generation as ol
import Players.generate_players.dl_generation as dl
import Players.generate_players.lb_generation as lb
import Players.generate_players.cb_generation as cb
import Players.generate_players.safety_generation as saf
import Players.generate_players.k_generation as k
import Players.generate_players.p_generation as p


# ============ 1️⃣ PARALLEL PLAYER GENERATION ============

def write_csvs():
    """Exécute les fonctions main() de chaque générateur de poste en parallèle."""
    generators = [
        qb.main, rb.main, fb.main, wr.main, te.main, ol.main,
        dl.main, lb.main, cb.main, saf.main, k.main, p.main
    ]

    print("⚙️ Generating all player CSVs in parallel...")

    with ProcessPoolExecutor() as executor:
        futures = {executor.submit(gen): gen.__module__ for gen in generators}

        for future in as_completed(futures):
            module_name = futures[future]
            try:
                future.result()
                print(f"✅ Completed {module_name}")
            except Exception as e:
                print(f"❌ Error in {module_name}: {e}")


# ============ 2️⃣ CONCATENATION DES CSVs ============

def big_df():
    """Combine tous les CSV générés (fichiers de prospects espn)."""
    print("📂 Combining all ESPNs CSVs...")

    files = {
        "QB": "Players/generate_players/qb.csv",
        "RB": "Players/generate_players/rb.csv",
        "FB": "Players/generate_players/fb.csv",
        "WR": "Players/generate_players/wr.csv",
        "TE": "Players/generate_players/TE.csv",
        "OL": "Players/generate_players/ol.csv",
        "DL": "Players/generate_players/DL.csv",
        "LB": "Players/generate_players/LB.csv",
        "CB": "Players/generate_players/CB.csv",
        "S": "Players/generate_players/S.csv",
        "K": "Players/generate_players/k.csv",
        "P": "Players/generate_players/p.csv"
    }

    dfs = []
    for pos, path in files.items():
        try:
            df = pd.read_csv(path)
            dfs.append(df)
        except FileNotFoundError:
            print(f"⚠️ Missing file for {pos}: {path}")

    final_df = pd.concat(dfs, ignore_index=True)
    final_df = final_df.drop(columns=[c for c in ["Unnamed: 0", "index"] if c in final_df.columns], errors="ignore")

    # Ajout d’un ID unique
    final_df["player_id"] = ["PLY" + str(i).zfill(6) for i in range(1, len(final_df) + 1)]

    final_df.to_csv("Players/all_players_espn.csv", index=False)
    print(f"✅ All ESPN players combined ({len(final_df)} players).")


# ============ 3️⃣ CONCATENATION DES RATINGS ============

def ratings_df():
    """Combine tous les CSVs des notations (ratings réels)."""
    print("📊 Combining all Ratings CSVs...")

    files = {
        "QB": "Players/generate_players/qb_real.csv",
        "RB": "Players/generate_players/rb_real.csv",
        "FB": "Players/generate_players/fb_real.csv",
        "WR": "Players/generate_players/wr_real.csv",
        "TE": "Players/generate_players/te_real.csv",
        "OL": "Players/generate_players/ol_real.csv",
        "DL": "Players/generate_players/dl_real.csv",
        "LB": "Players/generate_players/lb_real.csv",
        "CB": "Players/generate_players/cb_real.csv",
        "S": "Players/generate_players/s_real.csv",
        "K": "Players/generate_players/k_real.csv",
        "P": "Players/generate_players/p_real.csv",
    }

    dfs = []
    for pos, path in files.items():
        try:
            df = pd.read_csv(path)
            dfs.append(df)
        except FileNotFoundError:
            print(f"⚠️ Missing file for {pos}: {path}")

    final_df = pd.concat(dfs, ignore_index=True)
    final_df = final_df.drop(columns=["Unnamed: 0"], errors="ignore").fillna(10)
    final_df["index"] = final_df.index
    # grade calculé avec les pondérations officielles (Players_weights.csv)
    weights_df = pd.read_csv("Players/Players_weights.csv", sep=";")
    final_df["grade"] = compute_grades(final_df, _weights_by_position(weights_df))
    final_df["drive"] = generate_drive(len(final_df))   # trait caché de mentalité

    # Ajout du même schéma d’ID unique
    final_df["player_id"] = ["PLY" + str(i).zfill(6) for i in range(1, len(final_df) + 1)]

    final_df.to_csv("Players/all_players_ratings.csv", index=False)
    print(f"✅ All ratings combined ({len(final_df)} players).")


# ============ 4️⃣ MAIN PIPELINE ============

def main():
    print("🚀 Starting Player Generation Pipeline...")
    write_csvs()
    big_df()
    ratings_df()
    print("🏁 Player Generation Completed Successfully.")


# ============ ENTRY POINT ============

if __name__ == "__main__":
    main()
