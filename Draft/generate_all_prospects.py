import pandas as pd
import re

import Draft.generate_prospects.qb_generation as qb
import Draft.generate_prospects.rb_generation as rb
import Draft.generate_prospects.wr_generation as wr
import Draft.generate_prospects.te_generation as te
import Draft.generate_prospects.ol_generation as ol
import Draft.generate_prospects.dl_generation as dl
import Draft.generate_prospects.lb_generation as lb
import Draft.generate_prospects.cb_generation as cb
import Draft.generate_prospects.safety_generation as saf
import Draft.generate_prospects.k_generation as k
import Draft.generate_prospects.p_generation as p



def write_csvs():
    qb.main()
    rb.main()
    wr.main()
    te.main()
    ol.main()
    dl.main()
    lb.main()
    cb.main()
    saf.main()
    k.main()
    p.main()






def big_df():

    qb_df = pd.read_csv("Draft/generate_prospects/qb.csv")
    rb_df = pd.read_csv("Draft/generate_prospects/rb.csv")
    wr_df = pd.read_csv("Draft/generate_prospects/wr.csv")
    te_df = pd.read_csv("Draft/generate_prospects/TE.csv")
    ol_df = pd.read_csv("Draft/generate_prospects/ol.csv")
    dl_df = pd.read_csv("Draft/generate_prospects/DL.csv")
    lb_df = pd.read_csv("Draft/generate_prospects/LB.csv")
    cb_df = pd.read_csv("Draft/generate_prospects/CB.csv")
    s_df = pd.read_csv("Draft/generate_prospects/S.csv")
    k_df = pd.read_csv("Draft/generate_prospects/k.csv")
    p_df = pd.read_csv("Draft/generate_prospects/p.csv")




    final_df = pd.concat([qb_df,wr_df,rb_df,te_df,ol_df,dl_df,lb_df,cb_df,s_df,k_df,p_df])
    
    final_df = final_df.reset_index()
    final_df = final_df.drop(columns = ["Unnamed: 0","index"])
    final_df.to_csv("Draft/all_prospects_espn.csv")




def ratings_df():
    # --- Chargement des fichiers individuels
    qb_df = pd.read_csv("Draft/generate_prospects/qb_real.csv")
    rb_df = pd.read_csv("Draft/generate_prospects/rb_real.csv")
    wr_df = pd.read_csv("Draft/generate_prospects/wr_real.csv")
    te_df = pd.read_csv("Draft/generate_prospects/te_real.csv")
    ol_df = pd.read_csv("Draft/generate_prospects/ol_real.csv")
    dl_df = pd.read_csv("Draft/generate_prospects/dl_real.csv")
    lb_df = pd.read_csv("Draft/generate_prospects/lb_real.csv")
    cb_df = pd.read_csv("Draft/generate_prospects/cb_real.csv")
    s_df = pd.read_csv("Draft/generate_prospects/s_real.csv")
    k_df = pd.read_csv("Draft/generate_prospects/k_real.csv")
    p_df = pd.read_csv("Draft/generate_prospects/p_real.csv")

    # --- Fusion de tous les prospects
    final_df = pd.concat([
        qb_df, wr_df, rb_df, te_df, ol_df, dl_df, lb_df, cb_df, s_df, k_df, p_df
    ], ignore_index=True)
    final_df = final_df.reset_index(drop=True).fillna(10)

    # --- Récupération des IDs déjà existants
    try:
        roster_table = pd.read_csv("Players/all_players_ratings.csv")
    except FileNotFoundError:
        roster_table = pd.DataFrame(columns=["team", "player", "contract"])

    if "player_id" not in roster_table.columns or roster_table["player_id"].dropna().shape[0] == 0:
        # pas d'IDs existants
        id_mode = "numeric"
        max_id = 0
    else:
        # on inspecte le format : numérique ? ou "PLY000123" ?
        sample = roster_table["player_id"].dropna().astype(str).iloc[0]
        if re.match(r"^[A-Za-z]+0*\d+$", sample):
            # format avec préfixe (ex: PLY000123)
            id_mode = "prefixed"
            # extraire tous les nombres suffixes
            nums = []
            for v in roster_table["player_id"].dropna().astype(str).unique():
                m = re.search(r"(\d+)$", v)
                if m:
                    nums.append(int(m.group(1)))
            max_id = max(nums) if nums else 0
            prefix_match = re.match(r"^([A-Za-z_]+)0*\d+$", sample)
            prefix = prefix_match.group(1) if prefix_match else "PLY"
            # determine padding from sample (count digits)
            pad = len(re.search(r"(\d+)$", sample).group(1))
        else:
            # format numérique (ou autre non prefixed) : on tentera la conversion en int sécurisée
            id_mode = "numeric"
            try:
                all_ids = pd.to_numeric(roster_table["player_id"].dropna(), errors="coerce").dropna().astype(int)
                max_id = int(all_ids.max()) if not all_ids.empty else 0
            except Exception:
                max_id = 0

    # --- Attribution de nouveaux IDs uniques
    n_new = len(final_df)
    if id_mode == "prefixed":
        start = max_id + 1
        new_ids = [f"{prefix}{str(i).zfill(pad)}" for i in range(start, start + n_new)]
    else:
        # numeric
        start = max_id + 1
        new_ids = list(range(start, start + n_new))

    final_df['player_id'] = new_ids

    # --- Sauvegarde
    final_df.to_csv("Draft/all_prospects_ratings.csv", index=False)
    print(f"✅ {n_new} prospects générés avec des IDs uniques (à partir de {start}).")




def main():
    write_csvs()
    big_df()
    ratings_df()