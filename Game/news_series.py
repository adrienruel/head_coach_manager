"""
Séries d'actualités (Game/news.py les rédige) : pour chacune, les FAITS publics calculés par le jeu, le prompt du journaliste, le gabarit sans IA.

  prospects       big board des prospects (début de saison, puis mise à jour toutes les 4 semaines)
  fa_preview      preview de la free agency : gros joueurs sur le marché, équipes riches, besoins
  predraft_stage  résumé d'une étape publique du calendrier pré-draft (Senior Bowl, Shrine Bowl, Combine, Pro Days)
  draft_preview   preview finale de la draft : mock draft, besoins, meilleurs par poste
  draft_live      commentaire d'un pick en direct (court)
  draft_debrief   bilan de la draft : aubaines, paris, notes des équipes, votre classe

Chaque fonction de faits retourne un dict (clés commençant par « _ » = usage interne, non montrées au LLM ; « _cite » = noms que le texte doit citer) ou None si l'article
n'a pas de sens à ce moment-là. Seules des informations publiques y figurent.
"""
import os
import zlib

import numpy as np
import pandas as pd

JOURNALISTS = [
    {"name": "Marc Delorme", "role": "journaliste", "outlet": "Le Quotidien de la Draft", "style": "enthousiaste, aime les profils explosifs et le potentiel, n'hésite pas à parier sur un prospect"},
    {"name": "Claire Vasseur", "role": "journaliste", "outlet": "Gridiron Hebdo", "style": "sceptique et précise, insiste sur les risques : blessures, incidents, niveau de compétition"},
]
MARKET_WRITER = {"name": "Julien Mercier", "role": "spécialiste du marché et du plafond salarial", "outlet": "Cap Space Insider",
                 "style": "analytique, pragmatique, parle d'argent et de besoins sans détour"}
COMMENTATOR = {"name": "Antoine Reynaud", "role": "commentateur", "outlet": "La Soirée de la Draft", "style": "vif, enjoué, comme au micro en direct ; une ou deux phrases courtes"}
PERSONAS = {"fa_week": [MARKET_WRITER], "fa_wrap": [MARKET_WRITER], "prospects": JOURNALISTS, "predraft_stage": JOURNALISTS, "draft_preview": JOURNALISTS, "draft_debrief": JOURNALISTS,
            "fa_preview": [MARKET_WRITER], "draft_live": [COMMENTATOR]}


def persona(kind, n):
    pool = PERSONAS[kind]
    return pool[n % len(pool)]


# ---------------------------------------------------------------- utilitaires
def surname_first(name):
    parts = str(name).split()
    return " ".join(parts[1:] + [parts[0].capitalize()]) if len(parts) > 1 else str(name)


def surname(name):
    return str(name).split()[0].capitalize()


def _ordinal(n, feminine=False):
    return "1re" if n == 1 and feminine else "1er" if n == 1 else f"{n}e"


def _millions(x):
    return round(float(x) / 1e6, 1)


def _hidden_ids(save):
    return set(((save.get("rookie_reveal") or {}).get("players") or {}).keys())


_ESPN_CACHE = {}


def _espn(save=None):
    """(prospects indexés par player_id, rangs ESPN) de la classe actuelle ; recalculé si le fichier change."""
    from Draft import college_season, espn
    path = college_season.PROSPECTS_PATH
    stamp = (os.path.getmtime(path), os.path.getmtime("Draft/all_prospects_potentials.csv") if os.path.exists("Draft/all_prospects_potentials.csv") else 0)
    if _ESPN_CACHE.get("stamp") != stamp:
        pros = pd.read_csv(path).drop_duplicates("player_id")
        pot = pd.read_csv("Draft/all_prospects_potentials.csv") if os.path.exists("Draft/all_prospects_potentials.csv") else None
        ranks = espn.espn_ranks(espn.espn_scores(pros, pot))
        _ESPN_CACHE.update(stamp=stamp, pros=pros.set_index("player_id"), ranks=ranks)
    return _ESPN_CACHE["pros"], _ESPN_CACHE["ranks"]


def _needs():
    path = "Teams/team_needs.csv"
    if not os.path.exists(path):
        return {}
    df = pd.read_csv(path, index_col=0)
    return {t: {p: df.loc[t, p] for p in df.columns if p != "Team"} for t in df.index}


NEED_FR = {"Heavy Need": "besoin criant", "Need": "besoin", "No Need": "pas de besoin", "Filled": "poste déjà bien pourvu", "No Room": "poste verrouillé"}


# ---------------------------------------------------------------- 1. prospects (big board)
QUALITY = {"accuracy": "précision de passe", "arm_talent": "puissance de bras", "awareness": "lecture du jeu", "vision": "vision du terrain",
           "carrying": "sécurité du ballon", "trucking": "puissance de course", "agility": "agilité", "catching": "qualité des mains",
           "route running": "précision des routes", "speed": "vitesse pure", "pass_block_footwork": "jeu de jambes en protection",
           "pass_block_strenght": "puissance en protection", "run_block_footwork": "mobilité sur les blocs de course", "run_block_strength": "puissance sur les blocs de course",
           "pass_rush_technique": "technique de rush", "pass_rush_strength": "puissance de rush", "block_shedding": "capacité à se défaire des blocs",
           "tackle": "qualité de plaquage", "zone_coverage": "couverture en zone", "man_coverage": "couverture individuelle",
           "kick_accuracy": "précision au pied", "kick_power": "puissance de frappe"}
TOP_N = 10


def _scouting_report(row, year):
    """Lecture « média » des qualités clés du poste (bruit propre aux médias, stable) : points forts et réserves, jamais de chiffre."""
    from Game import predraft_info
    reads = predraft_info.technical(row, "bowl", "media", year)
    strong = [QUALITY[r["attribute"]] + (" (élite)" if r["label"] == "Élite" else "") for r in reads if r["label"] in ("Élite", "Très bon") and r["attribute"] in QUALITY]
    weak = [QUALITY[r["attribute"]] for r in reads if r["label"] == "Limité" and r["attribute"] in QUALITY]
    return strong[:2], weak[:1]


def _program_label(talent):
    return None if talent is None else "programme de tout premier plan" if talent >= 60 else "programme solide" if talent >= 50 else "programme plus modeste"


def _injury_part(inj):
    return {"head": "tête", "torso": "torse", "arm": "bras", "leg": "jambe", "knee": "genou"}.get(inj.get("part"), inj.get("part") or "blessure")


def prospect_facts(save, ctx=None, previous=None, top=TOP_N):
    """Dossier du big board : les `top` premiers du consensus ESPN avec leur dossier public ; `previous` = article précédent (mouvements, nouveautés)."""
    from Draft import college_season
    from Game import conduct, predraft_info
    info = college_season.class_info()
    if info is None or not os.path.exists(college_season.PROSPECTS_PATH):
        return None
    pros, ranks = _espn(save)
    keep = (previous or {}).get("keep") or {}
    prev_ranks, since_week = keep.get("_ranks"), keep.get("semaine_universitaire", 0)
    week = min(int(info["week"]), conduct.COLLEGE_WEEKS)
    ordered = ranks.sort_values().index[:top]
    talent = pd.read_csv("Draft/colleges.csv").set_index("college")["talent"].to_dict() if os.path.exists("Draft/colleges.csv") else {}
    pd_state = save.get("predraft") or {}
    tested = set(pd_state.get("tested") or []) if pd_state.get("year") == save.get("year") else set()
    mock = {}
    try:
        from Game import draft_api
        mock = {m["player_id"]: m for m in draft_api._espn_mock()}
    except Exception:  # noqa: BLE001
        pass
    pos_rank = {}
    for pos, grp in pros.groupby("position"):
        by_cons = ranks.reindex(grp.index).sort_values()
        by_prod = grp["production"].fillna(0).sort_values(ascending=False)
        for i, pid in enumerate(by_cons.index, 1):
            pos_rank[pid] = (i, len(grp), list(by_prod.index).index(pid) + 1)
    top_ages = [int(pros.loc[pid, "age"]) for pid in ordered]
    entries = []
    for pid in ordered:
        p = pros.loc[pid]
        rec = conduct.college_record(pid, info["draft_year"], 70.0 if pd.isna(p.get("durability")) else float(p["durability"]), week)
        row = {**p.to_dict(), "player_id": pid}
        strong, weak = _scouting_report(row, info["draft_year"])
        i_pos, n_pos, i_prod = pos_rank[pid]
        e = {"rang": int(ranks[pid]), "nom": surname_first(p["name"]), "poste": p["position"], "universite": p.get("college"), "age": int(p["age"]),
             "profil": p.get("type"), "rang_au_poste": f"{_ordinal(i_pos)} {p['position']} de la classe sur {n_pos}", "points_forts": strong, "reserves": weak}
        if int(p["age"]) == min(top_ages):
            e["age_note"] = "le plus jeune du top"
        elif int(p["age"]) == max(top_ages):
            e["age_note"] = "le plus âgé du top"
        if i_prod <= 3 and not pd.isna(p.get("production")):
            e["statistiques"] = f"{_ordinal(i_prod, True)} meilleure ligne statistique de la classe à son poste"
        elif not pd.isna(p.get("production")) and float(p["production"]) < 40:
            e["statistiques"] = "ligne statistique discrète"
        if _program_label(talent.get(p.get("college"))):
            e["programme"] = _program_label(talent.get(p.get("college")))
        meas = predraft_info.measurables(row)
        e["poids_annonce_lb"] = meas["weight"]
        if pid in tested:
            e["temps_40_yards"] = meas["forty"]
        if pid in mock:
            e["mock_draft_medias"] = f"mock draft des médias : choix global n°{mock[pid]['pick']} (tour {mock[pid]['round']}), aux {mock[pid]['team']}"
        new = lambda w: " (nouveau)" if previous is not None and w > since_week else ""  # noqa: E731
        e["blessures"] = [f"{i['weeks']} match(s) manqué(s) (semaine {i['week']}, {_injury_part(i)}){new(i['week'])}" for i in rec["injuries"]]
        e["incidents"] = [f"{i['text']} (gravité {i['severity']}){new(i['week'])}" for i in rec["incidents"]]
        if prev_ranks is not None:
            old = prev_ranks.get(pid)
            e["mouvement"] = "nouveau dans le top" if old is None else (f"monte de {old - e['rang']} place(s)" if old > e["rang"] else f"recule de {e['rang'] - old} place(s)" if old < e["rang"] else "stable")
        entries.append(e)
    dropped = []
    if prev_ranks:
        names = pros["name"].to_dict()
        dropped = [surname_first(names[pid]) for pid in prev_ranks if pid in names and pid not in set(ordered)][:5]
    return {"annee_draft": int(info["draft_year"]), "semaine_universitaire": week, "prospects": entries, "sortis_du_top": dropped,
            "_ranks": {pid: int(ranks[pid]) for pid in ordered}, "_cite": [e["nom"].split()[-1] for e in entries]}


def prospects_prompt(facts, previous):
    from Game import news
    update = bool(facts["prospects"]) and "mouvement" in facts["prospects"][0]
    p = "Dossier :\n" + json_dump(news.facts_for_prompt(facts)) + "\n\n"
    if update and previous:
        p += f"Ton article précédent s'intitulait « {previous['title']} ». Écris la SUITE : raconte ce qui a changé (mouvements, blessures, incidents) sans tout répéter.\n"
    p += ("Écris un article d'environ 450 mots : un titre sur la première ligne (sans dièse ni guillemets), puis une courte introduction, puis un court paragraphe par prospect "
          "dans l'ordre du classement (cite chaque prospect par son nom ; un angle différent chacun : point fort, réserve, âge, université, mock draft, événement récent), puis une phrase de conclusion.")
    return p


def prospects_template(facts, persona):
    n = len(facts["prospects"])
    update = bool(facts["prospects"]) and "mouvement" in facts["prospects"][0]
    title = f"Big board de la draft {facts['annee_draft']} : la mise à jour du top {n}" if update else f"Draft {facts['annee_draft']} : le top {n} des prospects"
    lines = [f"Voici le classement du moment, établi à la semaine {facts['semaine_universitaire']} de la saison universitaire."]
    for e in facts["prospects"]:
        s = f"{e['rang']}. {e['nom']} ({e['poste']}, {e['universite']}, {e['age']} ans) — profil {str(e['profil']).lower()}, {e['rang_au_poste']}"
        if e.get("points_forts"):
            s += " ; atouts : " + ", ".join(e["points_forts"])
        if e.get("reserves"):
            s += " ; réserve : " + ", ".join(e["reserves"])
        if e.get("statistiques"):
            s += f" ; {e['statistiques']}"
        if e.get("mock_draft_medias"):
            s += f" ; {e['mock_draft_medias']}"
        if e.get("mouvement") and e["mouvement"] != "stable":
            s += f" ; {e['mouvement']}"
        if e["blessures"]:
            s += f" ; blessure : {e['blessures'][-1]}"
        if e["incidents"]:
            s += f" ; à surveiller : {e['incidents'][-1]}"
        lines.append(s + ".")
    if facts.get("sortis_du_top"):
        lines.append("Sortent du top : " + ", ".join(facts["sortis_du_top"]) + ".")
    return title, "\n\n".join(lines)


def json_dump(obj):
    import json
    return json.dumps(obj, ensure_ascii=False, indent=1, default=str)


# ---------------------------------------------------------------- 2. preview free agency
def fa_facts(save, ctx=None, previous=None, top=12):
    if save.get("phase") != "free_agency":
        return None
    from Game import core, offseason
    hidden = _hidden_ids(save)
    ratings = pd.read_csv("Players/all_players_ratings.csv")
    rt = pd.read_csv("Rosters/roster_table.csv")
    pool = ratings[~ratings["player_id"].isin(rt["player"]) & ~ratings["player_id"].isin(hidden)].copy()
    mk = core.market(save, ratings)
    pool["market"] = pool["player_id"].map(mk)
    pool = pool.sort_values("market", ascending=False).head(top)
    if pool.empty:
        return None
    needs = _needs()
    teams = core.teams_info()["Team"].tolist()
    ct = pd.read_csv("Rosters/contracts.csv")
    payroll = ct.groupby("Team")["Offer"].sum().to_dict()
    caps = core.team_caps(save)
    space = {t: caps[t] - float(payroll.get(i, 0.0)) for i, t in enumerate(teams)}
    entries = []
    for rank, (_, p) in enumerate(pool.iterrows(), 1):
        wanting = [t for t in teams if needs.get(t, {}).get(p["position"]) in ("Heavy Need", "Need") and space[t] >= float(p["market"]) * 0.9]
        wanting.sort(key=lambda t: (needs[t][p["position"]] != "Heavy Need", -space[t]))
        entries.append({"rang": rank, "nom": surname_first(p["name"]), "poste": p["position"], "age": int(p["age"]), "annees_experience": int(p["exp"]),
                        "valeur_marchande_millions": _millions(p["market"]), "equipes_a_l_affut": wanting[:3]})
    richest = sorted(space.items(), key=lambda kv: -kv[1])[:5]
    heavy = {t: [pos for pos, v in needs.get(t, {}).items() if v == "Heavy Need"] for t in teams}
    heavy = sorted(((t, ps) for t, ps in heavy.items() if ps), key=lambda kv: -len(kv[1]))[:6]
    return {"annee": int(save["year"]), "agents_libres": entries, "equipes_avec_le_plus_de_marge": [{"equipe": t, "marge_millions": _millions(v)} for t, v in richest],
            "equipes_aux_besoins_criants": [{"equipe": t, "postes": ps} for t, ps in heavy], "_cite": [e["nom"].split()[-1] for e in entries[:6]]}


def fa_prompt(facts, previous):
    from Game import news
    return ("Dossier :\n" + json_dump(news.facts_for_prompt(facts)) + "\n\nÉcris la preview de la free agency, environ 450 mots : un titre sur la première ligne (sans dièse ni guillemets), "
            "une introduction sur l'enjeu du marché, puis les gros noms (au moins six, un angle différent chacun : poste rare, âge, prix, équipes à l'affût), "
            "puis les équipes qui ont les moyens ou des besoins criants, puis une conclusion avec un pronostic prudent. Les montants sont en millions de dollars.")


def fa_template(facts, persona):
    lines = [f"La free agency {facts['annee']} s'ouvre. Voici les noms du marché."]
    for e in facts["agents_libres"]:
        s = f"{e['rang']}. {e['nom']} ({e['poste']}, {e['age']} ans, {e['annees_experience']} an(s) d'expérience) — valeur estimée {e['valeur_marchande_millions']} M$"
        if e["equipes_a_l_affut"]:
            s += " ; à l'affût : " + ", ".join(e["equipes_a_l_affut"])
        lines.append(s + ".")
    lines.append("Les plus grandes marges salariales : " + ", ".join(f"{x['equipe']} ({x['marge_millions']} M$)" for x in facts["equipes_avec_le_plus_de_marge"]) + ".")
    if facts["equipes_aux_besoins_criants"]:
        lines.append("Besoins criants : " + " ; ".join(f"{x['equipe']} ({', '.join(x['postes'])})" for x in facts["equipes_aux_besoins_criants"]) + ".")
    return f"Free agency {facts['annee']} : le marché et les équipes qui comptent", "\n\n".join(lines)


# ---------------------------------------------------------------- 2 bis. free agency : chaque semaine, puis le bilan
def _deal(s):
    """Un contrat lu par rapport à la valeur de marché du joueur."""
    ratio = s["salaire"] / max(1.0, s["valeur_marchande"])
    return "au-dessus de sa valeur de marché" if ratio >= 1.15 else "sous sa valeur de marché" if ratio <= 0.9 else "au prix du marché"


def _signing_entry(s, user_team):
    return {"nom": surname_first(s["name"]), "poste": s["position"], "equipe": s["team"], "salaire_millions": _millions(s["salary"]), "annees": int(s["years"]),
            "offres_recues": int(s.get("bids", 1)), "valeur_marchande_millions": _millions(s["market"]), "lecture": _deal({"salaire": s["salary"], "valeur_marchande": s["market"]}),
            "chez_vous": bool(s["team"] == user_team)}


def _best_unsigned(save, n=5):
    from Game import core
    hidden = _hidden_ids(save)
    ratings = pd.read_csv("Players/all_players_ratings.csv")
    rt = pd.read_csv("Rosters/roster_table.csv")
    pool = ratings[~ratings["player_id"].isin(rt["player"]) & ~ratings["player_id"].isin(hidden)].copy()
    pool["market"] = pool["player_id"].map(core.market(save, ratings))
    pool = pool.sort_values("market", ascending=False).head(n)
    return [{"nom": surname_first(p["name"]), "poste": p["position"], "age": int(p["age"]), "valeur_marchande_millions": _millions(p["market"])} for _, p in pool.iterrows()]


def fa_week_facts(save, ctx, previous=None):
    last = (ctx or {}).get("last")
    if not last:
        return None
    sig = sorted(last["signings"], key=lambda s: -float(s["market"]))
    if not sig:
        return None
    entries = [_signing_entry(s, save.get("team")) for s in sig[:8]]
    spent = {}
    for s in last["signings"]:
        spent[s["team"]] = spent.get(s["team"], 0.0) + float(s["salary"])
    active = sorted(spent.items(), key=lambda kv: -kv[1])[:3]
    facts = {"annee": int(save["year"]), "semaine": int(last["week"]), "semaines_au_total": int((ctx or {}).get("weeks", 8)), "signatures_cette_semaine": len(last["signings"]),
             "plus_gros_mouvements": entries, "equipes_les_plus_depensieres_cette_semaine": [{"equipe": t, "depense_millions": _millions(v)} for t, v in active],
             "joueurs_encore_disponibles": _best_unsigned(save), "prix_revus_a_la_baisse": int(last.get("lowered", 0)),
             "_cite": [e["nom"].split()[-1] for e in entries[:3]]}
    mine = [e for e in entries if e["chez_vous"]]
    if mine:
        facts["vos_signatures"] = mine
    return facts


def fa_week_prompt(facts, previous):
    from Game import news
    return ("Dossier :\n" + json_dump(news.facts_for_prompt(facts)) + f"\n\nÉcris le résumé de la semaine {facts['semaine']} sur {facts['semaines_au_total']} de la free agency, environ 300 mots : "
            "un titre sur la première ligne (sans dièse ni guillemets), puis les gros mouvements (au moins trois : prix, durée, concurrence, contrat au prix du marché ou non), "
            "les équipes qui dépensent, et ce qu'il reste sur le marché. Les montants sont en millions de dollars.")


def fa_week_template(facts, persona):
    lines = [f"Semaine {facts['semaine']} sur {facts['semaines_au_total']} de la free agency : {facts['signatures_cette_semaine']} signature(s)."]
    for e in facts["plus_gros_mouvements"]:
        lines.append(f"{e['nom']} ({e['poste']}) signe aux {e['equipe']} : {e['salaire_millions']} M$ sur {e['annees']} an(s), {e['lecture']} ({e['offres_recues']} offre(s)).")
    if facts["equipes_les_plus_depensieres_cette_semaine"]:
        lines.append("Les plus dépensières : " + ", ".join(f"{x['equipe']} ({x['depense_millions']} M$)" for x in facts["equipes_les_plus_depensieres_cette_semaine"]) + ".")
    if facts["joueurs_encore_disponibles"]:
        lines.append("Toujours sur le marché : " + ", ".join(f"{x['nom']} ({x['poste']})" for x in facts["joueurs_encore_disponibles"]) + ".")
    return f"Free agency, semaine {facts['semaine']} : le point sur le marché", "\n\n".join(lines)


def fa_wrap_facts(save, ctx=None, previous=None):
    log = (save.get("news") or {}).get("fa_log") or {}
    sig = log.get("signings") if log.get("year") == save.get("year") else None
    if not sig:
        return None
    biggest = sorted(sig, key=lambda s: -float(s["salary"]))[:6]
    spent, count = {}, {}
    for s in sig:
        spent[s["team"]] = spent.get(s["team"], 0.0) + float(s["salary"])
        count[s["team"]] = count.get(s["team"], 0) + 1
    order = sorted(spent, key=spent.get, reverse=True)
    overpaid = sorted((s for s in sig if float(s["market"]) > 0), key=lambda s: -float(s["salary"]) / float(s["market"]))[:3]
    bargains = sorted((s for s in sig if float(s["market"]) > 0 and float(s["market"]) >= 1e6), key=lambda s: float(s["salary"]) / float(s["market"]))[:3]
    mine = [_signing_entry(s, save.get("team")) for s in sig if s["team"] == save.get("team")]
    facts = {"annee": int(save["year"]), "signatures_au_total": len(sig), "plus_gros_contrats": [_signing_entry(s, save.get("team")) for s in biggest],
             "equipes_les_plus_depensieres": [{"equipe": t, "depense_millions": _millions(spent[t]), "signatures": count[t]} for t in order[:4]],
             "equipes_les_plus_discretes": [{"equipe": t, "depense_millions": _millions(spent[t])} for t in order[-3:]],
             "contrats_les_plus_genereux": [_signing_entry(s, save.get("team")) for s in overpaid], "bonnes_affaires": [_signing_entry(s, save.get("team")) for s in bargains],
             "joueurs_restes_sans_contrat": _best_unsigned(save, 4), "_cite": [surname_first(biggest[0]["name"]).split()[-1]] + order[:1]}
    if mine:
        facts["vos_signatures"] = mine[:6]
    return facts


def fa_wrap_prompt(facts, previous):
    from Game import news
    return ("Dossier :\n" + json_dump(news.facts_for_prompt(facts)) + "\n\nÉcris le bilan de la free agency, environ 450 mots : un titre sur la première ligne (sans dièse ni guillemets), "
            "les plus gros contrats, les équipes les plus actives et les plus discrètes, les contrats généreux et les bonnes affaires, les joueurs restés sans contrat, "
            "puis un paragraphe sur les signatures de « votre équipe » si elles figurent au dossier, et une conclusion. Les montants sont en millions de dollars.")


def fa_wrap_template(facts, persona):
    lines = [f"La free agency {facts['annee']} est terminée : {facts['signatures_au_total']} signatures."]
    lines.append("Plus gros contrats : " + " ; ".join(f"{e['nom']} ({e['poste']}, {e['equipe']}, {e['salaire_millions']} M$ sur {e['annees']} an(s))" for e in facts["plus_gros_contrats"]) + ".")
    lines.append("Équipes les plus actives : " + ", ".join(f"{x['equipe']} ({x['depense_millions']} M$, {x['signatures']} signatures)" for x in facts["equipes_les_plus_depensieres"]) + ".")
    if facts["bonnes_affaires"]:
        lines.append("Bonnes affaires : " + ", ".join(f"{e['nom']} ({e['equipe']})" for e in facts["bonnes_affaires"]) + ".")
    if facts.get("vos_signatures"):
        lines.append("Vos signatures : " + ", ".join(f"{e['nom']} ({e['poste']}, {e['salaire_millions']} M$)" for e in facts["vos_signatures"]) + ".")
    return f"Free agency {facts['annee']} : le bilan", "\n\n".join(lines)


# ---------------------------------------------------------------- 3. étapes publiques du calendrier pré-draft
STAGE_NAMES = {"senior_bowl": "Senior Bowl", "shrine_bowl": "Shrine Bowl", "combine": "Combine", "pro_days": "Pro Days"}
STAGE_RANKS = {"senior_bowl": (13, 140), "shrine_bowl": (45, 220), "combine": (1, 330)}


def stage_facts(save, ctx, previous=None):
    event = (ctx or {}).get("event")
    if event not in STAGE_NAMES:
        return None
    from Draft import college_season
    from Game import predraft_info
    if not os.path.exists(college_season.PROSPECTS_PATH):
        return None
    pros, ranks = _espn(save)
    year = int(save["year"])
    facts = {"etape": STAGE_NAMES[event], "annee_draft": int(college_season.class_info()["draft_year"])}
    rows = {pid: {**pros.loc[pid].to_dict(), "player_id": pid} for pid in pros.index}
    cite = []
    if event in ("senior_bowl", "shrine_bowl"):
        lo, hi = STAGE_RANKS[event]
        field = [pid for pid in ranks.index if lo <= ranks[pid] <= hi]
        scored = []
        for pid in field:
            reads = predraft_info.technical(rows[pid], "bowl", "media", year)
            score = sum(2 if r["label"] == "Élite" else 1 if r["label"] == "Très bon" else 0 for r in reads)
            strong = [QUALITY[r["attribute"]] for r in reads if r["label"] in ("Élite", "Très bon") and r["attribute"] in QUALITY]
            scored.append((score, -ranks[pid], pid, strong))
        scored.sort(reverse=True)
        facts["vedettes"] = [{"nom": surname_first(rows[pid]["name"]), "poste": rows[pid]["position"], "universite": rows[pid].get("college"), "rang_consensus": int(ranks[pid]),
                              "a_impressionne_par": strong[:2]} for _, _, pid, strong in scored[:6]]
        outsiders = [t for t in scored if ranks[t[2]] > 60 and t[0] >= 3][:3]
        facts["coups_de_projecteur_inattendus"] = [{"nom": surname_first(rows[pid]["name"]), "poste": rows[pid]["position"], "rang_consensus": int(ranks[pid]),
                                                    "a_impressionne_par": strong[:2]} for _, _, pid, strong in outsiders]
        facts["nombre_de_joueurs_invites"] = len(field)
        cite = [surname_first(rows[pid]["name"]).split()[-1] for _, _, pid, _ in scored[:3]]
    elif event == "combine":
        field = [pid for pid in ranks.index if STAGE_RANKS["combine"][0] <= ranks[pid] <= STAGE_RANKS["combine"][1]]
        meas = {pid: predraft_info.measurables(rows[pid]) for pid in field}

        def best(key, n, reverse):
            ids = [p for p in field if rows[p]["position"] not in ("K", "P")]
            ids.sort(key=lambda p: meas[p][key], reverse=reverse)
            return [{"nom": surname_first(rows[p]["name"]), "poste": rows[p]["position"], "resultat": meas[p][key], "rang_consensus": int(ranks[p])} for p in ids[:n]]
        facts["les_plus_rapides_40_yards_secondes"] = best("forty", 5, False)
        facts["developpe_couche_repetitions"] = best("bench", 3, True)
        facts["detente_verticale_pouces"] = best("vertical", 3, True)
        facts["les_plus_lourds_livres"] = best("weight", 2, True)
        top_ids = list(ranks.sort_values().index[:5])
        facts["tests_du_top_5"] = [{"nom": surname_first(rows[p]["name"]), "poste": rows[p]["position"], "temps_40_yards": meas[p]["forty"], "poids_lb": meas[p]["weight"]}
                                   for p in top_ids if p in meas]
        facts["nombre_de_joueurs_invites"] = len(field)
        cite = [facts["les_plus_rapides_40_yards_secondes"][0]["nom"].split()[-1]]
    else:                                                                    # pro days : les absents du Combine
        absent = [pid for pid in ranks.index if ranks[pid] > STAGE_RANKS["combine"][1]]
        if not absent:
            return None
        meas = {pid: predraft_info.measurables(rows[pid]) for pid in absent if rows[pid]["position"] not in ("K", "P")}
        ids = sorted(meas, key=lambda p: meas[p]["forty"])[:5]
        facts["meilleurs_chronos_parmi_les_absents_du_combine"] = [{"nom": surname_first(rows[p]["name"]), "poste": rows[p]["position"], "universite": rows[p].get("college"),
                                                                    "temps_40_yards": meas[p]["forty"], "rang_consensus": int(ranks[p])} for p in ids]
        top100 = [rows[pid].get("college") for pid in ranks.sort_values().index[:100]]
        counts = pd.Series(top100).value_counts().head(4)
        facts["universites_les_plus_representees_dans_le_top_100"] = [{"universite": u, "prospects": int(n)} for u, n in counts.items()]
        facts["nombre_de_joueurs_hors_combine"] = len(absent)
        cite = [facts["meilleurs_chronos_parmi_les_absents_du_combine"][0]["nom"].split()[-1]]
    facts["_cite"] = cite
    return facts


def stage_prompt(facts, previous):
    from Game import news
    return ("Dossier :\n" + json_dump(news.facts_for_prompt(facts)) + f"\n\nÉcris un résumé de l'étape « {facts['etape']} » du calendrier de la draft, environ 300 mots : un titre sur la première ligne "
            "(sans dièse ni guillemets), puis ce qui a marqué (noms, postes, résultats), les surprises, et ce que cela change pour les prospects concernés. Les chronos sont en secondes, "
            "les poids en livres.")


def stage_template(facts, persona):
    lines = [f"Retour sur le {facts['etape']}."]
    for key, label in (("vedettes", "Les joueurs qui ont brillé"), ("coups_de_projecteur_inattendus", "Les coups de projecteur inattendus"),
                       ("les_plus_rapides_40_yards_secondes", "Les plus rapides au 40 yards"), ("developpe_couche_repetitions", "Au développé couché"),
                       ("detente_verticale_pouces", "À la détente"), ("meilleurs_chronos_parmi_les_absents_du_combine", "Meilleurs chronos des absents du Combine")):
        items = facts.get(key)
        if items:
            lines.append(label + " : " + ", ".join(f"{i['nom']} ({i['poste']}" + (f", {i['resultat']}" if "resultat" in i else f", {i['temps_40_yards']} s" if "temps_40_yards" in i else "") + ")" for i in items) + ".")
    if facts.get("universites_les_plus_representees_dans_le_top_100"):
        lines.append("Universités les plus représentées dans le top 100 : " + ", ".join(f"{u['universite']} ({u['prospects']})" for u in facts["universites_les_plus_representees_dans_le_top_100"]) + ".")
    return f"{facts['etape']} : ce qu'il faut retenir", "\n\n".join(lines)


# ---------------------------------------------------------------- 4. preview finale de la draft
def preview_facts(save, ctx=None, previous=None, top=14):
    if save.get("phase") != "draft":
        return None
    from Game import draft_api
    pros, ranks = _espn(save)
    try:
        mock = (save.get("draft") or {}).get("mock") or draft_api._espn_mock()
    except Exception:  # noqa: BLE001
        return None
    needs = _needs()
    order = pd.read_csv("Draft/draft_order.csv")
    r1 = order[order["Round"] == 1]
    multi = r1["Teams"].value_counts()
    entries = []
    for m in mock[:top]:
        pid = m["player_id"]
        p = pros.loc[pid] if pid in pros.index else None
        entries.append({"choix": m["pick"], "equipe": m["team"], "nom": surname_first(m["name"]), "poste": m["position"], "universite": None if p is None else p.get("college"),
                        "age": None if p is None else int(p["age"]), "besoin_de_l_equipe_au_poste": NEED_FR.get(needs.get(m["team"], {}).get(m["position"], ""), None)})
    best_by_pos = {}
    for pos in ("QB", "WR", "OL", "DL", "CB"):
        ids = [pid for pid in ranks.sort_values().index if pros.loc[pid, "position"] == pos][:1]
        if ids:
            best_by_pos[pos] = f"{surname_first(pros.loc[ids[0], 'name'])} (rang consensus n°{int(ranks[ids[0]])})"
    qbs_top10 = sum(1 for m in mock[:10] if m["position"] == "QB")
    return {"annee": int(save["year"]), "mock_draft_final": entries, "meilleur_prospect_par_poste": best_by_pos, "quarterbacks_dans_le_top_10_du_mock": qbs_top10,
            "equipes_avec_plusieurs_choix_au_premier_tour": [{"equipe": t, "choix": int(n)} for t, n in multi.items() if n > 1], "_cite": [e["nom"].split()[-1] for e in entries[:8]]}


def preview_prompt(facts, previous):
    from Game import news
    return ("Dossier :\n" + json_dump(news.facts_for_prompt(facts)) + "\n\nÉcris la preview finale de la draft, environ 500 mots : un titre sur la première ligne (sans dièse ni guillemets), "
            "une introduction sur les enjeux de la soirée, puis le haut du mock draft pick par pick (au moins huit choix : équipe, joueur, pourquoi cela colle ou non à ses besoins), "
            "puis les intrigues (quarterbacks, équipes à plusieurs choix) et une conclusion avec un pronostic.")


def preview_template(facts, persona):
    lines = [f"La draft {facts['annee']} approche. Voici le mock draft final des médias."]
    for e in facts["mock_draft_final"]:
        s = f"Choix n°{e['choix']} : {e['equipe']} — {e['nom']} ({e['poste']}" + (f", {e['universite']}" if e["universite"] else "") + ")"
        if e["besoin_de_l_equipe_au_poste"]:
            s += f" ; {e['besoin_de_l_equipe_au_poste']} au poste"
        lines.append(s + ".")
    if facts["meilleur_prospect_par_poste"]:
        lines.append("Meilleurs par poste : " + " ; ".join(f"{p} {v}" for p, v in facts["meilleur_prospect_par_poste"].items()) + ".")
    return f"Draft {facts['annee']} : le mock final", "\n\n".join(lines)


# ---------------------------------------------------------------- 5. commentaire d'un pick en direct
LIVE_LLM_ROUNDS = 2


def live_facts(save, ctx, previous=None):
    pick = (ctx or {}).get("pick")
    if not pick:
        return None
    pros, ranks = _espn(save)
    pid = pick["player_id"]
    if pid not in pros.index:
        return None
    p = pros.loc[pid]
    rank = int(ranks[pid])
    gap = rank - int(pick["pick"])
    verdict = "une aubaine selon le consensus" if gap <= -10 else "un pari au-dessus du consensus" if gap >= 10 else "un choix conforme au consensus"
    need = _needs().get(pick["team"], {}).get(pick["position"])
    name = surname_first(pick["name"])
    return {"choix": int(pick["pick"]), "tour": int(pick["round"]), "equipe": pick["team"], "joueur": name, "poste": pick["position"], "universite": p.get("college"),
            "age": int(p["age"]), "profil": p.get("type"), "rang_consensus": rank, "lecture": verdict, "besoin_de_l_equipe_au_poste": NEED_FR.get(need),
            "choix_de_votre_equipe": bool(pick["team"] == save.get("team")), "_cite": [name.split()[-1]], "_round": int(pick["round"]), "_team": pick["team"]}


def live_tag(facts):
    return f"#{facts['choix']} · {facts['equipe']}"


def live_prompt(facts, previous):
    from Game import news
    return ("Dossier :\n" + json_dump(news.facts_for_prompt(facts)) + "\n\nCommente ce choix en direct : 40 à 60 mots, une ou deux phrases, cite le joueur et l'équipe, "
            "donne ton avis sur le choix (consensus, besoin de l'équipe). Pas de titre.")


def live_template(facts, persona):
    s = f"Choix n°{facts['choix']} : les {facts['equipe']} sélectionnent {facts['joueur']} ({facts['poste']}, {facts['universite']})."
    s += f" {facts['lecture'].capitalize()}" + (f" ; {facts['besoin_de_l_equipe_au_poste']} au poste pour l'équipe" if facts.get("besoin_de_l_equipe_au_poste") else "") + "."
    return "", s


def live_uses_llm(facts, save_team=None):
    return facts["_round"] <= LIVE_LLM_ROUNDS or bool(facts.get("choix_de_votre_equipe"))


# ---------------------------------------------------------------- 6. bilan de la draft
def debrief_facts(save, ctx=None, previous=None):
    path = "Draft/draft_recap.csv"
    if not os.path.exists(path):
        return None
    recap = pd.read_csv(path)
    if recap.empty:
        return None
    pros, ranks = _espn(save)
    needs = _needs()
    recap = recap[recap["player_id"].isin(pros.index)].copy()
    recap["rang"] = recap["player_id"].map(ranks).astype(int)
    recap["ecart"] = recap["rang"] - recap["pick"]                       # positif : pris plus tôt que le consensus (pari) ; négatif : aubaine
    if recap.empty:
        return None
    recap["nom"] = recap["name"].map(surname_first)
    first3 = recap[recap["round"] <= 3]

    def pick_line(r):
        return {"choix": int(r["pick"]), "equipe": r["team"], "nom": r["nom"], "poste": r["position"], "rang_consensus": int(r["rang"])}
    steals = [pick_line(r) for _, r in first3.sort_values("ecart").head(5).iterrows() if r["ecart"] <= -8]
    reaches = [pick_line(r) for _, r in first3.sort_values("ecart", ascending=False).head(5).iterrows() if r["ecart"] >= 8]
    scores = {}
    for team, g in first3.groupby("team"):
        score = float(np.mean([-np.clip(r["ecart"], -30, 30) / 10.0 + (0.6 if needs.get(team, {}).get(r["position"]) in ("Heavy Need", "Need") else 0.0)
                               + (-0.3 if needs.get(team, {}).get(r["position"]) in ("No Room", "Filled") else 0.0) for _, r in g.iterrows()]))
        scores[team] = score
    order = sorted(scores, key=scores.get, reverse=True)
    letters = {t: ("A" if i < 3 else "B+" if i < 9 else "B" if i < 17 else "C+" if i < 24 else "C" if i < 29 else "D") for i, t in enumerate(order)}

    def klass(team):
        g = recap[recap["team"] == team].sort_values("pick")
        return {"equipe": team, "note": letters.get(team), "choix": [f"n°{int(r['pick'])} {r['nom']} ({r['position']})" for _, r in g.head(4).iterrows()]}
    positions_r1 = recap[recap["round"] == 1]["position"].value_counts().to_dict()
    mine = save.get("team")
    facts = {"annee": int(save["year"]), "premier_tour": [pick_line(r) for _, r in recap[recap["round"] == 1].sort_values("pick").iterrows()],
             "aubaines": steals, "paris": reaches, "meilleures_classes": [klass(t) for t in order[:4]], "pires_classes": [klass(t) for t in order[-3:]],
             "postes_au_premier_tour": {k: int(v) for k, v in positions_r1.items()}, "_cite": [s["nom"].split()[-1] for s in steals[:2]] + [t for t in order[:2]]}
    if mine in scores:
        facts["votre_equipe"] = {**klass(mine), "rang_parmi_les_equipes": order.index(mine) + 1, "nombre_de_choix": int((recap["team"] == mine).sum())}
    return facts


def debrief_prompt(facts, previous):
    from Game import news
    return ("Dossier :\n" + json_dump(news.facts_for_prompt(facts)) + "\n\nÉcris le bilan de la draft, environ 500 mots : un titre sur la première ligne (sans dièse ni guillemets), "
            "une introduction, les aubaines et les paris (noms et choix), les meilleures et les pires classes avec leur note, les tendances du premier tour (postes), "
            "puis un paragraphe sur la classe de « votre équipe » si elle figure au dossier, et une conclusion.")


def debrief_template(facts, persona):
    lines = [f"La draft {facts['annee']} est terminée. Voici le bilan."]
    if facts["aubaines"]:
        lines.append("Aubaines : " + ", ".join(f"{s['nom']} ({s['poste']}, n°{s['choix']}, aux {s['equipe']})" for s in facts["aubaines"]) + ".")
    if facts["paris"]:
        lines.append("Paris : " + ", ".join(f"{s['nom']} ({s['poste']}, n°{s['choix']}, aux {s['equipe']})" for s in facts["paris"]) + ".")
    lines.append("Meilleures classes : " + " ; ".join(f"{c['equipe']} ({c['note']})" for c in facts["meilleures_classes"]) + ".")
    lines.append("Classes à revoir : " + " ; ".join(f"{c['equipe']} ({c['note']})" for c in facts["pires_classes"]) + ".")
    if facts.get("votre_equipe"):
        v = facts["votre_equipe"]
        lines.append(f"Votre classe ({v['equipe']}) : note {v['note']}, {v['rang_parmi_les_equipes']}e sur 32. Premiers choix : " + ", ".join(v["choix"]) + ".")
    return f"Draft {facts['annee']} : le bilan", "\n\n".join(lines)


SERIES = {
    "prospects": {"label": "Prospects", "facts": prospect_facts, "prompt": prospects_prompt, "template": prospects_template, "keep": ("_ranks", "semaine_universitaire"), "min_words": 120},
    "fa_preview": {"label": "Free agency", "facts": fa_facts, "prompt": fa_prompt, "template": fa_template, "min_words": 120},
    "predraft_stage": {"label": "Calendrier pré-draft", "facts": stage_facts, "prompt": stage_prompt, "template": stage_template, "min_words": 80},
    "draft_preview": {"label": "Preview de la draft", "facts": preview_facts, "prompt": preview_prompt, "template": preview_template, "min_words": 150},
    "draft_live": {"label": "Draft en direct", "facts": live_facts, "prompt": live_prompt, "template": live_template, "short": True, "min_words": 15, "max_tokens": 200,
                   "llm_if": live_uses_llm, "tag": live_tag},
    "fa_week": {"label": "Free agency : semaine par semaine", "facts": fa_week_facts, "prompt": fa_week_prompt, "template": fa_week_template, "min_words": 100},
    "fa_wrap": {"label": "Bilan de la free agency", "facts": fa_wrap_facts, "prompt": fa_wrap_prompt, "template": fa_wrap_template, "min_words": 120},
    "draft_debrief": {"label": "Bilan de la draft", "facts": debrief_facts, "prompt": debrief_prompt, "template": debrief_template, "min_words": 150},
}
