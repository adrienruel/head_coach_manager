import os
import numpy as np
import pandas as pd
from Players.players_progression import compute_grades, _weights_by_position
from Players.spread import C_OLD as spread_C_OLD
import re

from Draft.colleges import assign_college_and_production, update_colleges
from Players.development import generate_drive

import Draft.generate_prospects.qb_generation as qb
import Draft.generate_prospects.rb_generation as rb
import Draft.generate_prospects.fb_generation as fb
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
    fb.main()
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
    fb_df = pd.read_csv("Draft/generate_prospects/fb.csv")
    wr_df = pd.read_csv("Draft/generate_prospects/wr.csv")
    te_df = pd.read_csv("Draft/generate_prospects/TE.csv")
    ol_df = pd.read_csv("Draft/generate_prospects/ol.csv")
    dl_df = pd.read_csv("Draft/generate_prospects/DL.csv")
    lb_df = pd.read_csv("Draft/generate_prospects/LB.csv")
    cb_df = pd.read_csv("Draft/generate_prospects/CB.csv")
    s_df = pd.read_csv("Draft/generate_prospects/S.csv")
    k_df = pd.read_csv("Draft/generate_prospects/k.csv")
    p_df = pd.read_csv("Draft/generate_prospects/p.csv")




    final_df = pd.concat([qb_df,wr_df,rb_df,fb_df,te_df,ol_df,dl_df,lb_df,cb_df,s_df,k_df,p_df])
    
    final_df = final_df.reset_index()
    final_df = final_df.drop(columns = ["Unnamed: 0","index"])
    final_df.to_csv("Draft/all_prospects_espn.csv")




TALENT_SD = 4.0                  # points d'écart-type du facteur de talent commun à tous les attributs d'un prospect
TALENT_SKIP = {"size", "durability", "learning", "drive"}      # le gabarit, la santé et le mental ne suivent pas le talent athlétique


def apply_talent(df, attributes, sd=TALENT_SD, rng=None):
    """
    Facteur de talent : un prospect dont le gabarit athlétique est exceptionnel l'est rarement sur UN seul attribut. Tirer chaque attribut
    indépendamment resserre les notes globales autour de la moyenne (une moyenne de nombreux tirages indépendants varie peu) : la classe n'avait
    aucun vrai premier choix. Un facteur commun (un tirage normal par prospect, ajouté à tous ses attributs de jeu) étale les notes globales sans
    toucher à la moyenne de la classe : quelques prospects d'élite en haut, quelques joueurs très limités en bas.
    """
    rng = rng or np.random.default_rng()
    df = df.copy()
    z = rng.normal(0.0, sd, size=len(df))
    for col in (a for a in attributes if a in df.columns and a not in TALENT_SKIP):
        values = df[col].astype(float)
        applicable = (values > 10).values                     # 10 = attribut sans objet pour ce poste
        df[col] = np.where(applicable, np.clip(values.values + z, 1, 99), values.values)
    return df


UNSHIFTED = {"durability", "size"}          # traits de corps, pas de compétence : la nouvelle échelle des notes ne les touche pas
ROOKIE_K, ROOKIE_C = 1.7, 71.5     # échelle des prospects : note = C + K × (note d'origine − 82) ; plus plate que celle de la ligue (K 2,2 / C 74) : une classe de rookies est moins étalée


def rookie_scale(grade):
    return ROOKIE_C + ROOKIE_K * (np.asarray(grade, dtype=float) - spread_C_OLD)


def select_class(df, rng=None):
    """
    Sélection de la classe : chaque poste a généré plus de candidats que de places (pool.OVERSAMPLE) ; on garde les meilleurs selon leur note
    plus un bruit de scouting (pool.SELECT_NOISE). Les très faibles ne se déclarent presque jamais, sans plancher dur : la coupe est floue.
    """
    from Draft.generate_prospects import pool
    rng = rng or np.random.default_rng()
    noisy = df["grade"].astype(float) + rng.normal(0.0, pool.SELECT_NOISE, size=len(df))
    keep = []
    for pos, quota in pool.BASE_COUNTS.items():
        idx = noisy[df["position"] == pos].sort_values(ascending=False).index[:quota]
        keep.extend(idx)
    return df.loc[sorted(keep)].reset_index(drop=True)


def ratings_df(draft_year=None, legends=False):
    # --- Chargement des fichiers individuels
    qb_df = pd.read_csv("Draft/generate_prospects/qb_real.csv")
    rb_df = pd.read_csv("Draft/generate_prospects/rb_real.csv")
    fb_df = pd.read_csv("Draft/generate_prospects/fb_real.csv")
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
        qb_df, wr_df, rb_df, fb_df, te_df, ol_df, dl_df, lb_df, cb_df, s_df, k_df, p_df
    ], ignore_index=True)
    final_df = final_df.reset_index(drop=True).fillna(10)
    from Players import st_attributes
    if "long_snapping" not in final_df.columns:
        final_df["long_snapping"] = 10.0                      # aucun prospect n'est long snapper (poste jamais drafté)
    final_df = st_attributes.fill(final_df)                # RB / WR / TE : plaquage et force pour les équipes spéciales
    # grade calculé avec les pondérations officielles (Players_weights.csv)
    from Players import add_fullbacks
    weights_df = add_fullbacks._ensure_weights(".")           # un fichier de poids d'avant le poste FB n'a pas ses lignes : sans elles les fullbacks n'auraient aucune note
    wbp = _weights_by_position(weights_df)
    final_df = apply_talent(final_df, pd.read_csv("Players/attribute_cat.csv", sep=";")["Attribute"].tolist())
    final_df["grade"] = compute_grades(final_df, wbp)
    final_df = select_class(final_df)                     # seuls les meilleurs candidats se déclarent : plancher naturel des rookies
    final_df["grade"] = compute_grades(final_df, wbp)
    # gabarit et santé ne sont pas décalés par l'échelle des rookies : ils restent à l'échelle de la ligue
    # échelle de notes étalée (voir Players/spread.py) ; les potentiels sont dérivés de ces notes
    from Players import spread
    attributes = pd.read_csv("Players/attribute_cat.csv", sep=";")["Attribute"].tolist()
    final_df, _ = spread.stretch(final_df, [a for a in spread.attribute_columns(final_df, attributes) if a not in UNSHIFTED], wbp, compute_grades, rookie_scale)
    # trait caché de mentalité, université d'origine et production universitaire
    final_df["drive"] = generate_drive(len(final_df))
    # personnages emblématiques : 2 à 5 fiches écrites à l'avance prennent la place d'un des meilleurs prospects de leur poste (Draft/legends.py)
    from Draft import legends as LG
    before, rows = final_df["name"], {}
    if legends and LG.enabled():
        final_df, rows = LG.insert(final_df, LG.draw(), attributes)
    final_df = assign_college_and_production(final_df)
    final_df = LG.set_colleges(final_df, rows)

    # --- Récupération des IDs déjà existants
    try:
        roster_table = pd.read_csv("Players/all_players_ratings.csv")
        if os.path.exists("Players/archived_players.csv"):                # un identifiant de joueur retraité ne doit pas resservir
            archived = pd.read_csv("Players/archived_players.csv")
            if "player_id" in archived.columns:
                roster_table = pd.concat([roster_table[["player_id"]], archived[["player_id"]]], ignore_index=True)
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

    # --- Les IDs des joueurs archivés ne doivent pas être réutilisés
    try:
        archived_ids = pd.read_csv("Players/archived_players.csv")["player_id"].dropna().astype(str)
        archived_nums = archived_ids.str.extract(r"(\d+)$")[0].dropna().astype(int)
        if id_mode == "prefixed" and not archived_nums.empty:
            max_id = max(max_id, int(archived_nums.max()))
    except FileNotFoundError:
        pass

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
    if draft_year is not None:
        LG.register(final_df, rows, draft_year)

    # --- Sauvegarde
    final_df.to_csv("Draft/all_prospects_ratings.csv", index=False)
    try:                                                       # la fiche ESPN ne garde que la classe retenue
        espn = pd.read_csv("Draft/all_prospects_espn.csv", index_col=0)
        espn["name"] = espn["name"].replace({before[row]: final_df.loc[row, "name"] for row in rows})
        espn[espn["name"].isin(set(final_df["name"]))].reset_index(drop=True).to_csv("Draft/all_prospects_espn.csv")
    except (FileNotFoundError, KeyError):
        pass
    print(f"✅ {n_new} prospects generated with unique IDs (starting from {start}).")




def main(draft_year=None, legends=False):
    """`legends` : laisse entrer les personnages emblématiques (il faut l'année de la draft, pour ne jamais les revoir)."""
    update_colleges()   # les programmes universitaires évoluent chaque année
    write_csvs()
    big_df()
    ratings_df(draft_year, legends and draft_year is not None)