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
    {"name": "Marc Delorme", "role": "reporter", "outlet": "The Draft Daily", "style": "enthusiastic, likes explosive profiles and potential, doesn't hesitate to bet on a prospect"},
    {"name": "Claire Vasseur", "role": "reporter", "outlet": "Gridiron Hebdo", "style": "skeptical and precise, emphasizes risks: injuries, incidents, level of competition"},
]
MARKET_WRITER = {"name": "Julien Mercier", "role": "market and salary cap specialist", "outlet": "Cap Space Insider",
                 "style": "analytical, pragmatic, speaks of money and needs directly"}
COMMENTATORS = [
    {"name": "Antoine Reynaud", "role": "commentator", "outlet": "Draft Night", "style": "lively and knowledgeable like a TV draft host; has clear opinions, varies his tone with the pick, never gushes"},
    {"name": "Sophie Marchand", "role": "former scout turned analyst", "outlet": "Draft Night", "style": "calm and precise; talks about fit, projection and numbers, dry humor"},
    {"name": "Dwight Cole", "role": "veteran analyst", "outlet": "Draft Night", "style": "blunt, experienced, a little skeptical of hype; compares to past drafts without inventing names"},
]
COMMENTATOR = COMMENTATORS[0]
PERSONAS = {"fa_week": [MARKET_WRITER], "fa_wrap": [MARKET_WRITER], "prospects": JOURNALISTS, "predraft_stage": JOURNALISTS, "draft_preview": JOURNALISTS, "draft_debrief": JOURNALISTS,
            "fa_preview": [MARKET_WRITER], "draft_live": COMMENTATORS}


def persona(kind, n):
    pool = PERSONAS[kind]
    return pool[n % len(pool)]


# ---------------------------------------------------------------- utilitaires
def surname_first(name):
    parts = str(name).split()
    return " ".join(parts[1:] + [surname(name)]) if len(parts) > 1 else str(name)


def surname(name):
    return "-".join(x.capitalize() for x in str(name).split()[0].split("-"))              # noms composés : Boyd-Lane


def _story(pid):
    """Histoire publique d'un personnage emblématique (Draft/legends.py), {} pour un prospect ordinaire."""
    from Draft import legends
    pub = legends.public(pid)
    if not pub:
        return {}
    out = {"histoire": pub["hook"], "passe": pub["past"]}
    if pub["nickname"]:
        out["surnom"] = pub["nickname"]
    if pub["link"]:
        out["lien"] = f"{pub['link']['kind']}: {pub['link']['name']} ({pub['link']['position']}, {pub['link']['college']})"
    return out


def _ordinal(n, feminine=False):
    return f"{n}th" if 10 < n % 100 < 14 else f"{n}" + {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")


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


NEED_FR = {"Heavy Need": "dire need", "Need": "besoin", "No Need": "no need", "Filled": "position already well covered", "No Room": "position locked"}


# ---------------------------------------------------------------- 1. prospects (big board)
QUALITY = {"accuracy": "passing accuracy", "arm_talent": "arm strength", "awareness": "reading the play", "vision": "field vision",
           "carrying": "ball security", "trucking": "running power", "agility": "agility", "catching": "hand quality",
           "route running": "route precision", "speed": "pure speed", "pass_block_footwork": "Footwork in pass protection",
           "pass_block_strenght": "protection power", "run_block_footwork": "mobility on running plays", "run_block_strength": "power on run plays",
           "pass_rush_technique": "rush technique", "pass_rush_strength": "rush power", "block_shedding": "ability to break tackles",
           "tackle": "tackling quality", "zone_coverage": "zone coverage", "man_coverage": "individual coverage",
           "kick_accuracy": "kicking accuracy", "kick_power": "hitting power"}
TOP_N = 10


def _scouting_report(row, year):
    """Lecture « média » des qualités clés du poste (bruit propre aux médias, stable) : points forts et réserves, jamais de chiffre."""
    from Game import predraft_info
    reads = predraft_info.technical(row, "bowl", "media", year)
    strong = [QUALITY[r["attribute"]] + (" (elite)" if r["label"] == "Elite" else "") for r in reads if r["label"] in ("Elite", "Very good") and r["attribute"] in QUALITY]
    weak = [QUALITY[r["attribute"]] for r in reads if r["label"] == "Limited" and r["attribute"] in QUALITY]
    return strong[:2], weak[:1]


def _program_label(talent):
    return None if talent is None else "state-of-the-art program" if talent >= 60 else "solid program" if talent >= 50 else "more modest program"


def _injury_part(inj):
    return {"head": "head", "torso": "torse", "arm": "bras", "leg": "jambe", "knee": "genou"}.get(inj.get("part"), inj.get("part") or "blessure")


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
             "profil": p.get("type"), "rang_au_poste": f"{_ordinal(i_pos)} {p['position']} from the class of {n_pos}", "points_forts": strong, "reserves": weak}
        if int(p["age"]) == min(top_ages):
            e["age_note"] = "the youngest of the top"
        elif int(p["age"]) == max(top_ages):
            e["age_note"] = "oldest of the top"
        if i_prod <= 3 and not pd.isna(p.get("production")):
            e["statistiques"] = f"{_ordinal(i_prod, True)} best statistical line of the class at his position"
        elif not pd.isna(p.get("production")) and float(p["production"]) < 40:
            e["statistiques"] = "discrete stat line"
        if _program_label(talent.get(p.get("college"))):
            e["programme"] = _program_label(talent.get(p.get("college")))
        e.update(_story(pid))
        meas = predraft_info.measurables(row)
        e["poids_annonce_lb"] = meas["weight"]
        if pid in tested:
            e["temps_40_yards"] = meas["forty"]
        if pid in mock:
            e["mock_draft_medias"] = f"media mock draft: overall pick #{mock[pid]['pick']} (round {mock[pid]['round']}), for {mock[pid]['team']}"
        new = lambda w: " (new)" if previous is not None and w > since_week else ""  # noqa: E731
        e["blessures"] = [f"{i['weeks']} Missed game(s) (week {i['week']}, {_injury_part(i)}){new(i['week'])}" for i in rec["injuries"]]
        e["incidents"] = [f"{i['text']} (gravity {i['severity']}){new(i['week'])}" for i in rec["incidents"]]
        if prev_ranks is not None:
            old = prev_ranks.get(pid)
            e["mouvement"] = "top newcomer" if old is None else (f"rises to {old - e['rang']} slot(s)" if old > e["rang"] else f"recedes by {e['rang'] - old} slot(s)" if old < e["rang"] else "stable")
        entries.append(e)
    dropped = []
    if prev_ranks:
        names = pros["name"].to_dict()
        dropped = [surname_first(names[pid]) for pid in prev_ranks if pid in names and pid not in set(ordered)][:5]
    from Draft import legends
    here = legends.public_class(ranks.index)
    others = [{"rang": int(ranks[pid]), "nom": surname_first(pros.loc[pid, "name"]), "poste": pros.loc[pid, "position"], "universite": pros.loc[pid, "college"], **_story(pid)}
              for pid in sorted((p for p in ranks.index if str(p) in here and p not in set(ordered)), key=lambda p: ranks[p])]
    return {"annee_draft": int(info["draft_year"]), "semaine_universitaire": week, "prospects": entries, "sortis_du_top": dropped,
            **({"personnages_a_suivre_hors_du_top": others} if others else {}),
            "_ranks": {pid: int(ranks[pid]) for pid in ordered}, "_cite": [e["nom"].split()[-1] for e in entries]}


def _with_nickname(e):
    """Prénom « Surnom » Nom."""
    first, _, last = e["nom"].partition(" ")
    return f'{first} "{e["surnom"]}" {last}' if e.get("surnom") else e["nom"]


def prospects_prompt(facts, previous):
    from Game import news
    update = bool(facts["prospects"]) and "mouvement" in facts["prospects"][0]
    p = "File:\n" + json_dump(news.facts_for_prompt(facts)) + "\n\n"
    if update and previous:
        p += f"Your previous article was titled \"{previous['title']}\". Write the CONTINUATION: recount what changed (moves, injuries, incidents) without repeating everything.\n"
    p += ("Write an article of about 450 words: a title on the first line (no hash or quotes), followed by a short introduction, and then a short paragraph per prospect "
          "In standings order (list each prospect by name; a different angle for each: strength, backup, age, college, mock draft, recent event), followed by a concluding sentence.")
    if any(e.get("histoire") for e in facts["prospects"]) or facts.get("personnages_a_suivre_hors_du_top"):
        p += (" When a prospect has a \"histoire\", a \"surnom\" (nickname) or a \"lien\" (rival, brother, teammate), make it his angle, once, without adding to it."
              " Give one closing paragraph to \"personnages_a_suivre_hors_du_top\" if the file has it: names worth remembering outside the top.")
    return p


def prospects_template(facts, persona):
    n = len(facts["prospects"])
    update = bool(facts["prospects"]) and "mouvement" in facts["prospects"][0]
    title = f"Draft big board {facts['annee_draft']} : the top update {n}" if update else f"Draft {facts['annee_draft']} : the top {n} prospects"
    lines = [f"Here are the current standings, as of week {facts['semaine_universitaire']} of the college season."]
    for e in facts["prospects"]:
        s = f"{e['rang']}. {e['nom']} ({e['poste']}, {e['universite']}, {e['age']} years): profile {str(e['profil']).lower()}, {e['rang_au_poste']}"
        if e.get("points_forts"):
            s += " ; strengths: " + ", ".join(e["points_forts"])
        if e.get("reserves"):
            s += " ; reserve : " + ", ".join(e["reserves"])
        if e.get("statistiques"):
            s += f" ; {e['statistiques']}"
        if e.get("mock_draft_medias"):
            s += f" ; {e['mock_draft_medias']}"
        if e.get("mouvement") and e["mouvement"] != "stable":
            s += f" ; {e['mouvement']}"
        if e.get("histoire"):
            s = s.replace(e["nom"], _with_nickname(e), 1)
        if e["blessures"]:
            s += f" ; injury: {e['blessures'][-1]}"
        if e["incidents"]:
            s += f" ; to watch: {e['incidents'][-1]}"
        lines.append(s + "." + (f" {e['histoire']}" if e.get("histoire") else "") + (f" {e['lien']}." if e.get("lien") else ""))
    for e in facts.get("personnages_a_suivre_hors_du_top") or []:
        lines.append(f"One to remember, at #{e['rang']}: {_with_nickname(e)} ({e['poste']}, {e['universite']}). {e['histoire']}" + (f" {e['lien']}." if e.get("lien") else ""))
    if facts.get("sortis_du_top"):
        lines.append("Dropping from the top: " + ", ".join(facts["sortis_du_top"]) + ".")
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
    return ("File:\n" + json_dump(news.facts_for_prompt(facts)) + "Write the free agency preview, about 450 words: a title on the first line (no hash or quotes), "
            "an introduction to the market's stakes, then the big names (at least six, a different angle for each: rare position, age, price, teams watching), "
            "then the teams that have the means or dire needs, then a conclusion with a cautious prediction. Amounts are in millions of dollars.")


def fa_template(facts, persona):
    lines = [f"Free agency {facts['annee']} opens. Here are the names on the market."]
    for e in facts["agents_libres"]:
        s = f"{e['rang']}. {e['nom']} ({e['poste']}, {e['age']} years old, {e['annees_experience']} year(s) of experience): estimated value {e['valeur_marchande_millions']} M$"
        if e["equipes_a_l_affut"]:
            s += " ; looking for : " + ", ".join(e["equipes_a_l_affut"])
        lines.append(s + ".")
    lines.append("The largest salary cap space: " + ", ".join(f"{x['equipe']} ({x['marge_millions']} M$)" for x in facts["equipes_avec_le_plus_de_marge"]) + ".")
    if facts["equipes_aux_besoins_criants"]:
        lines.append("Urgent needs: " + " ; ".join(f"{x['equipe']} ({', '.join(x['postes'])})" for x in facts["equipes_aux_besoins_criants"]) + ".")
    return f"Free agency {facts['annee']} : the market and the teams to watch", "\n\n".join(lines)


# ---------------------------------------------------------------- 2 bis. free agency : chaque semaine, puis le bilan
def _deal(s):
    """Un contrat lu par rapport à la valeur de marché du joueur."""
    ratio = s["salaire"] / max(1.0, s["valeur_marchande"])
    return "above his market value" if ratio >= 1.15 else "below market value" if ratio <= 0.9 else "at market price"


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
    return ("File:\n" + json_dump(news.facts_for_prompt(facts)) + f"\n\nWrite the week summary {facts['semaine']} of {facts['semaines_au_total']} of free agency, approx. 300 words: "
            "A title on the first line (no hash or quotes), then the big moves (at least three: price, duration, competition, contract at market price or not), "
            "Teams spending, and what's left on the market. Amounts are in millions of dollars.")


def fa_week_template(facts, persona):
    lines = [f"Week {facts['semaine']} of {facts['semaines_au_total']} free agency: {facts['signatures_cette_semaine']} signing(s)."]
    for e in facts["plus_gros_mouvements"]:
        lines.append(f"{e['nom']} ({e['poste']}) signs to {e['equipe']} : {e['salaire_millions']} M$ over {e['annees']} year(s), {e['lecture']} ({e['offres_recues']} offer(s)).")
    if facts["equipes_les_plus_depensieres_cette_semaine"]:
        lines.append("The most expensive: " + ", ".join(f"{x['equipe']} ({x['depense_millions']} M$)" for x in facts["equipes_les_plus_depensieres_cette_semaine"]) + ".")
    if facts["joueurs_encore_disponibles"]:
        lines.append("Still on the market: " + ", ".join(f"{x['nom']} ({x['poste']})" for x in facts["joueurs_encore_disponibles"]) + ".")
    return f"Free agency, week {facts['semaine']} : market update", "\n\n".join(lines)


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
    return ("File:\n" + json_dump(news.facts_for_prompt(facts)) + "Write the free agency summary, about 450 words: a title on the first line (no hash or quotes), "
            "The biggest contracts, the most active and most discreet teams, the generous deals and the good buys, the players who are out of contract, "
            "And a paragraph on \"your team's\" signings if they are in the file, and a conclusion. Amounts are in millions of dollars.")


def fa_wrap_template(facts, persona):
    lines = [f"Free agency {facts['annee']} is over: {facts['signatures_au_total']} signatures."]
    lines.append("Largest contracts: " + " ; ".join(f"{e['nom']} ({e['poste']}, {e['equipe']}, {e['salaire_millions']} M$ over {e['annees']} year(s)" for e in facts["plus_gros_contrats"]) + ".")
    lines.append("Most active teams: " + ", ".join(f"{x['equipe']} ({x['depense_millions']} M$ {x['signatures']} signatures)" for x in facts["equipes_les_plus_depensieres"]) + ".")
    if facts["bonnes_affaires"]:
        lines.append("Good deals: " + ", ".join(f"{e['nom']} ({e['equipe']})" for e in facts["bonnes_affaires"]) + ".")
    if facts.get("vos_signatures"):
        lines.append("Your signings: " + ", ".join(f"{e['nom']} ({e['poste']}, {e['salaire_millions']} M$)" for e in facts["vos_signatures"]) + ".")
    return f"Free agency {facts['annee']} : the record", "\n\n".join(lines)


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
            score = sum(2 if r["label"] == "Elite" else 1 if r["label"] == "Very good" else 0 for r in reads)
            strong = [QUALITY[r["attribute"]] for r in reads if r["label"] in ("Elite", "Very good") and r["attribute"] in QUALITY]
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
            ids = [p for p in field if rows[p]["position"] not in ("K", "P", "LS")]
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
        meas = {pid: predraft_info.measurables(rows[pid]) for pid in absent if rows[pid]["position"] not in ("K", "P", "LS")}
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
    return ("File:\n" + json_dump(news.facts_for_prompt(facts)) + f"\n\nWrite a summary of the \"{facts['etape']}\" from the draft board, approx. 300 words: a title on the first line "
            "(no hash or quotes), then what stood out (names, positions, results), the surprises, and what this changes for the affected prospects. Times are in seconds, "
            "weights in pounds.")


def stage_template(facts, persona):
    lines = [f"Return on the {facts['etape']}."]
    for key, label in (("vedettes", "Players who shone"), ("coups_de_projecteur_inattendus", "Unexpected spotlights"),
                       ("les_plus_rapides_40_yards_secondes", "Fastest to the 40 yards"), ("developpe_couche_repetitions", "Bench press"),
                       ("detente_verticale_pouces", "Vertical jump"), ("meilleurs_chronos_parmi_les_absents_du_combine", "Best Combine times of absent players")):
        items = facts.get(key)
        if items:
            lines.append(label + " : " + ", ".join(f"{i['nom']} ({i['poste']}" + (f", {i['resultat']}" if "resultat" in i else f", {i['temps_40_yards']} s" if "temps_40_yards" in i else "") + ")" for i in items) + ".")
    if facts.get("universites_les_plus_representees_dans_le_top_100"):
        lines.append("Most represented colleges in the top 100: " + ", ".join(f"{u['universite']} ({u['prospects']})" for u in facts["universites_les_plus_representees_dans_le_top_100"]) + ".")
    return f"{facts['etape']} : Key Takeaways", "\n\n".join(lines)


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
            best_by_pos[pos] = f"{surname_first(pros.loc[ids[0], 'name'])} (consensus rank #{int(ranks[ids[0]])})"
    qbs_top10 = sum(1 for m in mock[:10] if m["position"] == "QB")
    return {"annee": int(save["year"]), "mock_draft_final": entries, "meilleur_prospect_par_poste": best_by_pos, "quarterbacks_dans_le_top_10_du_mock": qbs_top10,
            "equipes_avec_plusieurs_choix_au_premier_tour": [{"equipe": t, "choix": int(n)} for t, n in multi.items() if n > 1], "_cite": [e["nom"].split()[-1] for e in entries[:8]]}


def preview_prompt(facts, previous):
    from Game import news
    return ("File:\n" + json_dump(news.facts_for_prompt(facts)) + "Write the final draft preview, about 500 words: a title on the first line (no hash or quotes), "
            "an introduction to the stakes of the night, then the top of the mock draft pick by pick (at least eight picks: team, player, why it fits or doesn't fit their needs), "
            "then the storylines (quarterbacks, multi-choice teams) and a conclusion with a prediction.")


def preview_template(facts, persona):
    lines = [f"The draft {facts['annee']} Approach. Here is the final media mock draft."]
    for e in facts["mock_draft_final"]:
        s = f"Pick {e['choix']}, {e['equipe']}: {e['nom']} ({e['poste']}" + (f", {e['universite']}" if e["universite"] else "") + ")"
        if e["besoin_de_l_equipe_au_poste"]:
            s += f" ; {e['besoin_de_l_equipe_au_poste']} at position"
        lines.append(s + ".")
    if facts["meilleur_prospect_par_poste"]:
        lines.append("Best by position: " + " ; ".join(f"{p} {v}" for p, v in facts["meilleur_prospect_par_poste"].items()) + ".")
    return f"Draft {facts['annee']} : final mock", "\n\n".join(lines)


# ---------------------------------------------------------------- 5. commentaire d'un pick en direct
LIVE_LLM_ROUNDS = 2


def _incumbent(team, position):
    """The team's best player at the position (name, age, contract years left): who the pick replaces or backs up."""
    try:
        rt = pd.read_csv("Rosters/roster_table.csv")
        names = teams_names()
        idx = names.index(team)
        ratings = pd.read_csv("Players/all_players_ratings.csv").drop_duplicates("player_id").set_index("player_id")
        mine = rt[rt["team"] == idx].merge(ratings[["name", "position", "age", "grade"]], left_on="player", right_index=True)
        mine = mine[mine["position"] == position].sort_values("grade", ascending=False)
        if mine.empty:
            return None
        r = mine.iloc[0]
        return {"name": surname_first(r["name"]), "age": int(r["age"]), "contract_years_left": int(r["contract"])}
    except Exception:  # noqa: BLE001
        return None


def teams_names():
    from Game.core import teams_info
    return teams_info()["Team"].tolist()


LIVE_ANGLES = ("fit", "value", "run", "profile", "team", "board")


def _live_angle(facts):
    """The angle the commentator develops: chosen from what is really interesting about THIS pick, rotated so that comments differ."""
    if facts.get("histoire"):
        return "story"                                              # personnage emblématique : on raconte qui il est
    ranked = []
    if abs(facts["ecart_avec_le_consensus"]) >= 10:
        ranked.append("value")
    if facts.get("tendance_au_poste"):
        ranked.append("run")
    if facts.get("besoin_de_l_equipe_au_poste") in ("dire need", "position locked", "position already well covered") or facts.get("titulaire_actuel"):
        ranked.append("fit")
    if facts.get("points_forts") or facts.get("incidents") or facts.get("blessures"):
        ranked.append("profile")
    if facts.get("choix_precedents_de_l_equipe"):
        ranked.append("team")
    ranked.append("board")
    n = facts["choix"]
    return ranked[n % len(ranked)] if len(ranked) > 1 else ranked[0]


def _live_reaction(gap, need):
    """Tone of the commentator from the facts (surprise is reserved to real surprises)."""
    if gap <= -15:
        return "enthusiastic (a steal: the player fell)"
    if gap <= -6:
        return "pleased (good value)"
    if gap >= 25:
        return "puzzled (a big reach)"
    if gap >= 10:
        return "skeptical (a reach, unless the need explains it)" if need not in ("dire need", "besoin") else "understanding (a reach, but the need is real)"
    if need == "dire need":
        return "approving (fills a big need)"
    return "calm and analytical (consensus pick)"


def live_facts(save, ctx, previous=None):
    pick = (ctx or {}).get("pick")
    if not pick:
        return None
    from Draft import college_season
    from Game import conduct, predraft_info
    pros, ranks = _espn(save)
    pid = pick["player_id"]
    if pid not in pros.index:
        return None
    p = pros.loc[pid]
    rank = int(ranks[pid])
    gap = rank - int(pick["pick"])
    need = _needs().get(pick["team"], {}).get(pick["position"])
    need_txt = NEED_FR.get(need)
    name = surname_first(pick["name"])
    team = pick["team"]
    n = int(pick["pick"])
    info = college_season.class_info() or {}
    recap = pd.read_csv("Draft/draft_recap.csv") if os.path.exists("Draft/draft_recap.csv") else pd.DataFrame(columns=["pick", "team", "player_id", "position", "name"])
    done = recap[recap["pick"] < n]
    taken = set(done["player_id"]) | {pid}
    board = [q for q in ranks.sort_values().index if q not in taken][:3]
    facts = {"choix": n, "tour": int(pick["round"]), "equipe": team, "joueur": name, "poste": pick["position"], "universite": p.get("college"), "age": int(p["age"]),
             "profil": p.get("type"), "rang_consensus": rank, "ecart_avec_le_consensus": int(gap),
             "lecture": "a consensus steal" if gap <= -10 else "a bet above consensus" if gap >= 10 else "consensus pick",
             "besoin_de_l_equipe_au_poste": need_txt, "choix_de_votre_equipe": bool(team == save.get("team")),
             "_cite": [name.split()[-1]], "_round": int(pick["round"]), "_team": team}
    facts.update(_story(pid))
    inc = _incumbent(team, pick["position"])
    if inc:
        facts["titulaire_actuel"] = inc
    row = {**p.to_dict(), "player_id": pid}
    try:
        strong, weak = _scouting_report(row, info.get("draft_year", save["year"]))
        if strong:
            facts["points_forts"] = strong[:3]
        if weak:
            facts["reserves"] = weak[:2]
    except Exception:  # noqa: BLE001
        pass
    try:
        rec = conduct.college_record(pid, info["draft_year"], 70.0 if pd.isna(p.get("durability")) else float(p["durability"]), min(int(info["week"]), conduct.COLLEGE_WEEKS))
        if rec["injuries"]:
            facts["blessures"] = [f"{i['weeks']} missed game(s) ({_injury_part(i)})" for i in rec["injuries"][:2]]
        if rec["incidents"]:
            facts["incidents"] = [str(i["text"]) for i in rec["incidents"][:2]]
    except Exception:  # noqa: BLE001
        pass
    prod = p.get("production")
    if not pd.isna(prod):
        grp = pros[pros["position"] == pick["position"]]["production"].fillna(0).sort_values(ascending=False)
        pos_i = list(grp.index).index(pid) + 1
        if pos_i <= 3:
            facts["statistiques"] = f"{_ordinal(pos_i)} best statistical line of the class at his position"
    same = done[done["position"] == pick["position"]]
    last8 = done.tail(8)
    ofpos = int((last8["position"] == pick["position"]).sum())
    if len(same) == 0:
        facts["tendance_au_poste"] = f"first {pick['position']} off the board"
    elif ofpos >= 3:
        facts["tendance_au_poste"] = f"run on {pick['position']}: {ofpos + 1} of the last {len(last8) + 1} picks"
    else:
        facts["tendance_au_poste"] = f"{_ordinal(len(same) + 1)} {pick['position']} taken in this draft"
    mine = done[done["team"] == team]
    if len(mine):
        facts["choix_precedents_de_l_equipe"] = [f"{surname_first(r['name'])} ({r['position']}, #{int(r['pick'])})" for _, r in mine.iterrows()][:3]
    if board:
        facts["meilleurs_joueurs_encore_la"] = [f"{surname_first(pros.loc[q, 'name'])} ({pros.loc[q, 'position']}, rank {int(ranks[q])})" for q in board]
    try:
        from Game import draft_api
        mock = {m["pick"]: m for m in draft_api._espn_mock()}
        if n in mock and mock[n]["player_id"] != pid:
            mp = mock[n]
            facts["mock_draft_pour_ce_choix"] = f"media mock draft had {surname_first(pros.loc[mp['player_id'], 'name']) if mp['player_id'] in pros.index else '?'} at #{n}"
        elif n in mock:
            facts["mock_draft_pour_ce_choix"] = "exactly what the media mock draft predicted"
    except Exception:  # noqa: BLE001
        pass
    facts["angle_a_developper"] = _live_angle(facts)
    facts["ton"] = _live_reaction(gap, need_txt)
    prev_body = (previous or {}).get("body") or ""
    if prev_body:
        facts["_prev_start"] = " ".join(prev_body.split()[:10])
    return facts


def live_tag(facts):
    return f"#{facts['choix']} · {facts['equipe']}"


ANGLE_GUIDE = {"fit": "how the player fits THIS team: need, the current starter at the position (age, contract), what changes on the field",
               "value": "the value of the pick: where the consensus had him, whether he fell or was reached, who was left on the board",
               "run": "the position trend of the draft (run on the position, first of the position, how that shapes the next picks)",
               "profile": "the player himself: strengths, college program, stat line, injury or incident history",
               "team": "what this pick says about the team's draft so far (its previous picks, strategy)",
               "story": "who this young man is: his public story (histoire), nickname (surnom) and rival, brother or teammate (lien) if the file has them, without adding to it",
               "board": "the best players still on the board and what this pick means for those who are next"}


def live_prompt(facts, previous):
    from Game import news
    angle = facts["angle_a_developper"]
    return ("File:\n" + json_dump(news.facts_for_prompt(facts)) + "\n\nComment on this pick live, 45 to 70 words, two or three sentences. Develop ONLY this angle: "
            + ANGLE_GUIDE[angle] + f". Adopt this tone: {facts['ton']}. Name the player and the team. Use at least two precise facts from the file (names, ages, positions, picks). "
            "Speak like live TV commentary: punchy, confident, no hedging (avoid \"it seems\", \"perhaps\", \"it is noted\"), never address the reader as \"you\", never mention the file. "
            "Do NOT express surprise or astonishment (no 'wow', 'shocking', 'unbelievable', 'surprise', 'incredible') unless the tone says puzzled. "
            "Do not repeat the same sentence structure as the previous comments" + (f" (the previous one started with: «{facts['_prev_start']}...»)" if facts.get("_prev_start") else "") + ". No title.")


def live_template(facts, persona):
    j, t, pos = facts["joueur"], facts["equipe"], facts["poste"]
    n, gap, angle = facts["choix"], facts["ecart_avec_le_consensus"], facts["angle_a_developper"]
    head = f"#{n}: {t} take {j} ({pos}, {facts['universite']})."
    inc = facts.get("titulaire_actuel")
    if angle == "value":
        body = (f"The consensus had him at #{facts['rang_consensus']}: {'he slides ' + str(-gap) + ' spots, good value' if gap < 0 else 'a reach of ' + str(gap) + ' spots over the board'}."
                + (f" Still on the board: {facts['meilleurs_joueurs_encore_la'][0]}." if facts.get("meilleurs_joueurs_encore_la") else ""))
    elif angle == "story":
        body = facts["histoire"] + (f" {facts['lien']}." if facts.get("lien") else "")
        head = f"#{n}: {t} take {_with_nickname({**facts, 'nom': j})} ({pos}, {facts['universite']})."
    elif angle == "run":
        body = f"{facts['tendance_au_poste'].capitalize()}: the position market is moving."
    elif angle == "fit":
        body = (f"Replaces or backs up {inc['name']} ({inc['age']}, {inc['contract_years_left']} year(s) left)." if inc else f"The need at {pos} was {facts.get('besoin_de_l_equipe_au_poste') or 'moderate'}.")
    elif angle == "profile":
        bits = (facts.get("points_forts") or []) + (facts.get("incidents") or []) + (facts.get("blessures") or [])
        body = ("Scouting: " + ", ".join(bits[:2]) + ".") if bits else f"Profile: {facts.get('profil') or pos}, age {facts['age']}."
    elif angle == "team":
        body = f"After {', '.join(facts['choix_precedents_de_l_equipe'][:2])}, the {t} keep building their class."
    else:
        body = f"On the board: {', '.join(facts['meilleurs_joueurs_encore_la'][:2])}." if facts.get("meilleurs_joueurs_encore_la") else f"{facts['lecture'].capitalize()}."
    return "", f"{head} {body}"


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
        return {"equipe": team, "note": letters.get(team), "choix": [f"#{int(r['pick'])} {r['nom']} ({r['position']})" for _, r in g.head(4).iterrows()]}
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
    return ("File:\n" + json_dump(news.facts_for_prompt(facts)) + "Write the draft summary, about 500 words: a title on the first line (no hash or quotes), "
            "An introduction, the bargains and the bets (names and choices), the best and worst classes with their grade, the first round trends (positions), "
            "then a paragraph on the 'your team' class if it is in the file, and a conclusion.")


def debrief_template(facts, persona):
    lines = [f"The draft {facts['annee']} is finished. Here is the summary."]
    if facts["aubaines"]:
        lines.append("Bargains: " + ", ".join(f"{s['nom']} ({s['poste']}, #{s['choix']}, to {s['equipe']})" for s in facts["aubaines"]) + ".")
    if facts["paris"]:
        lines.append("Bets: " + ", ".join(f"{s['nom']} ({s['poste']}, #{s['choix']}, to {s['equipe']})" for s in facts["paris"]) + ".")
    lines.append("Best classes: " + " ; ".join(f"{c['equipe']} ({c['note']})" for c in facts["meilleures_classes"]) + ".")
    lines.append("Classes to review: " + " ; ".join(f"{c['equipe']} ({c['note']})" for c in facts["pires_classes"]) + ".")
    if facts.get("votre_equipe"):
        v = facts["votre_equipe"]
        lines.append(f"Your class ({v['equipe']}) : grade {v['note']}, {_ordinal(int(v['rang_parmi_les_equipes']))} out of 32. First round picks: " + ", ".join(v["choix"]) + ".")
    return f"Draft {facts['annee']} : the record", "\n\n".join(lines)


SERIES = {
    "prospects": {"label": "Prospects", "facts": prospect_facts, "prompt": prospects_prompt, "template": prospects_template, "keep": ("_ranks", "semaine_universitaire"), "min_words": 120},
    "fa_preview": {"label": "Free agency", "facts": fa_facts, "prompt": fa_prompt, "template": fa_template, "min_words": 120},
    "predraft_stage": {"label": "Pre-draft calendar", "facts": stage_facts, "prompt": stage_prompt, "template": stage_template, "min_words": 80},
    "draft_preview": {"label": "Draft preview", "facts": preview_facts, "prompt": preview_prompt, "template": preview_template, "min_words": 150},
    "draft_live": {"label": "Live Draft", "facts": live_facts, "prompt": live_prompt, "template": live_template, "short": True, "min_words": 20, "max_tokens": 260, "temperature": 0.95,
                   "llm_if": live_uses_llm, "tag": live_tag},
    "fa_week": {"label": "Free agency: week by week", "facts": fa_week_facts, "prompt": fa_week_prompt, "template": fa_week_template, "min_words": 100},
    "fa_wrap": {"label": "Free Agency Summary", "facts": fa_wrap_facts, "prompt": fa_wrap_prompt, "template": fa_wrap_template, "min_words": 120},
    "draft_debrief": {"label": "Draft recap", "facts": debrief_facts, "prompt": debrief_prompt, "template": debrief_template, "min_words": 150},
}


# ---------------------------------------------------------------- 7. en saison : bilan de la semaine, course aux playoffs, conférence de presse
def _season_ok(save):
    return bool(save.get("team")) and save.get("phase") == "season"


def week_recap_facts(save, ctx=None, previous=None):
    if not _season_ok(save):
        return None
    from Game import gameweek, saturday, news_context as NC
    rv = gameweek._last_game_review(save)
    if not rv or save.get("regular_done"):
        return None
    rec = saturday._record_table(save)
    team = save["team"]
    table = sorted(rec, key=lambda t: -saturday._pct(rec[t]))
    hurt = saturday._injured(save, limit=3)
    streak = saturday._streak(save)
    recent = NC.recent_results(save)
    nxt = NC.next_opponent(save, rec)
    facts = {"week": int(rv["week"]), "team": team, "opponent": rv["opponent"], "at_home": bool(rv["at_home"]), "points_for": int(rv["for"]), "points_against": int(rv["against"]),
             "result": {"W": "win", "L": "loss", "T": "tie"}[rv["result"]], "record": saturday._fmt(rec.get(team, (0, 0, 0))),
             "opponent_record": saturday._fmt(rec.get(rv["opponent"], (0, 0, 0))),
             "league_rank": table.index(team) + 1 if team in table else None, "streak": (f"{abs(streak)} {'wins' if streak > 0 else 'losses'} in a row" if abs(streak) >= 2 else None),
             "last_games": [{"week": g["week"], "opponent": g["opponent"], "score": f"{g['for']}-{g['against']}", "result": g["result"], "home": g["at_home"]} for g in recent],
             "injured_starters": [{"name": surname_first(h["name"]), "position": h["position"], "weeks_out": h["weeks"]} for h in hurt]}
    d = rv.get("detail") or {}
    if isinstance(d, dict) and d.get("teams"):
        facts["team_stats"] = {t: {k: v for k, v in d["teams"][t].items() if k in ("yards", "pass_yards", "rush_yards", "turnovers", "third_down", "sacks_taken", "first_downs", "explosive")}
                               for t in d["teams"]}
        facts["turnovers_in_game"] = len(d.get("turnovers") or [])
        facts["scoring_plays"] = [f"Q{p['quarter']} {p['team']}: {p['text']}" for p in (d.get("scoring") or [])][:8]
        if d.get("big_plays"):
            facts["longest_plays"] = [str(p["text"]) for p in d["big_plays"][:2]]
    facts["standouts"] = NC.performers(save["year"], rv.get("game_id"), team, rv["opponent"], bool(save.get("personas", True)))
    facts["season_leaders"] = NC.season_leaders(save["year"], team)
    facts["next_game"] = nxt
    facts["angles"] = NC.angles(rv, recent, streak, hurt, rec, team, nxt)
    quote = NC.last_press_quote(save)
    if quote:
        facts["coach_said_before_the_game"] = quote
    facts["earlier_coverage"] = NC.previous_coverage(save, "week_recap")
    facts["_cite"] = [rv["opponent"]] + [h["name"].split()[-1] for h in facts["injured_starters"][:1]]
    return facts


WEEK_RECAP_BRIEF = (
    "Write the weekly column about this team after its game: 380 to 480 words, in 4 or 5 paragraphs. First line: a title with a point of view (no hash, no quotes, not just the score). "
    "The file lists `angles`, the stories the game suggests, strongest first: pick the ONE that carries the column and weave in one or two others, do not cover them all. "
    "Open on a scene, a turning point or a verdict, not on the final score (the score can come in the second sentence). "
    "Use `standouts` and `scoring_plays` to name who actually made the difference, and `team_stats` only when a number explains something (a lost turnover battle, a ground game that took over), never as a list. "
    "Put the result in the arc of the season using `last_games`, `streak`, `league_rank` and `season_leaders`. "
    "If `earlier_coverage` is present, these are YOUR previous columns on this team: continue the story (a promise kept or broken, a worry that grew) and do not repeat their openings or vocabulary. "
    "A standout may carry a `nickname` or a `reputation`: use it once at most, when the game confirms it or contradicts it. "
    "If `coach_said_before_the_game` is present you may quote it word for word and judge it against what happened; invent no other quote. "
    "Close on what the next game (`next_game`) will tell us, with a concrete question, not a platitude. Mention the opponent by name.")


def week_recap_prompt(facts, previous):
    from Game import news
    return "File:\n" + json_dump(news.facts_for_prompt(facts)) + "\n\n" + WEEK_RECAP_BRIEF


def week_recap_template(facts, persona):
    verb = {"win": "beat", "loss": "lost to", "tie": "tied with"}[facts["result"]]
    s = f"The {facts['team']} {verb} the {facts['opponent']} {facts['points_for']}-{facts['points_against']} in week {facts['week']} and stand at {facts['record']}."
    if facts.get("league_rank"):
        s += f" That puts them {facts['league_rank']} in the league standings."
    if facts.get("streak"):
        s += f" They are on {facts['streak']}."
    for a in (facts.get("angles") or [])[:2]:
        s += f" {a['why'][0].upper() + a['why'][1:]}."
    stand = (facts.get("standouts") or {}).get(facts["team"]) or []
    if stand:
        s += " Standouts: " + "; ".join(f"{_with_nickname({'nom': p['name'], 'surnom': p.get('nickname')})} ({p['line']})" for p in stand[:3]) + "."
        told = next((p for p in stand[:3] if p.get("reputation")), None)
        if told:
            s += f" {told['name'].split()[-1]} {told['reputation']}, they say. This game goes into the file."
    if facts["injured_starters"]:
        s += " Injury report: " + ", ".join(f"{h['name']} ({h['position']}, {h['weeks_out']} week(s))" for h in facts["injured_starters"]) + "."
    return f"Week {facts['week']}: {facts['team']} {facts['result']}", s


def race_facts(save, ctx=None, previous=None):
    if not _season_ok(save) or save.get("regular_done"):
        return None
    from Game import saturday
    from Game.core import teams_info
    rec = saturday._record_table(save)
    if not rec or sum(sum(r) for r in rec.values()) < 32 * 6:
        return None
    info = teams_info().set_index("Team")["Conference"].to_dict()
    conf_out = {}
    for conf in ("AFC", "NFC"):
        order = sorted((t for t in rec if info.get(t) == conf), key=lambda t: (-saturday._pct(rec[t]), t))
        conf_out[conf] = {"in": [{"team": t, "record": saturday._fmt(rec[t])} for t in order[:7]], "bubble": [{"team": t, "record": saturday._fmt(rec[t])} for t in order[7:10]]}
    mine = save.get("team")
    facts = {"week": int(save.get("week", 0)), "year": int(save["year"]), "AFC": conf_out["AFC"], "NFC": conf_out["NFC"]}
    for conf in conf_out.values():
        for i, row in enumerate(conf["in"] + conf["bubble"]):
            if row["team"] == mine:
                facts["your_team"] = {"team": mine, "record": row["record"], "status": "in the playoff picture" if row in conf["in"] else "on the bubble"}
    from Game import news_context as NC
    facts["last_games"] = [{"week": g["week"], "opponent": g["opponent"], "result": g["result"]} for g in NC.recent_results(save, 4)]
    facts["remaining_for_your_team"] = _remaining(save, rec)
    facts["earlier_coverage"] = NC.previous_coverage(save, "playoff_race")
    facts["_cite"] = [conf_out["AFC"]["in"][0]["team"], conf_out["NFC"]["in"][0]["team"]]
    return facts


def _remaining(save, rec):
    """Matchs restants de votre équipe avec le bilan de chaque adversaire (calendrier à venir)."""
    from Game import gameweek, saturday
    sched = gameweek._sched(save["year"])
    if sched is None:
        return []
    mine = sched[(sched["Week"] > int(save.get("week", 0))) & ((sched["Home"] == save["team"]) | (sched["Away"] == save["team"]))]
    return [{"week": int(r.Week), "opponent": (r.Away if r.Home == save["team"] else r.Home), "home": bool(r.Home == save["team"]),
             "opponent_record": saturday._fmt(rec.get(r.Away if r.Home == save["team"] else r.Home, (0, 0, 0)))} for r in mine.itertuples()]


RACE_BRIEF = (
    "Write the playoff race column: 380 to 480 words, 4 or 5 paragraphs. First line: a title with a point of view (no hash, no quotes). "
    "Do not recite the standings: tell the story of the race. Which conference is tighter and why, who is on a surge or sliding (use `last_games` only for the user's team), "
    "which bubble team has the best or worst road left. If `your_team` is in the file, give it at least two paragraphs: where it stands, what `remaining_for_your_team` looks like game by game "
    "(name the opponents that matter, the ones with good `opponent_record`), and what record it probably needs. Never claim a team is clinched or eliminated unless the file shows it. "
    "If `earlier_coverage` is present, these are YOUR previous columns: say what changed since, do not repeat their wording. Close on one concrete date or game that will decide things.")


def race_prompt(facts, previous):
    from Game import news
    return "File:\n" + json_dump(news.facts_for_prompt(facts)) + "\n\n" + RACE_BRIEF


def race_template(facts, persona):
    lines = []
    for conf in ("AFC", "NFC"):
        c = facts[conf]
        lines.append(f"{conf}: " + ", ".join(f"{r['team']} ({r['record']})" for r in c["in"]) + ". Bubble: " + ", ".join(f"{r['team']} ({r['record']})" for r in c["bubble"]) + ".")
    if facts.get("your_team"):
        y = facts["your_team"]
        lines.append(f"Your team, the {y['team']} ({y['record']}), is {y['status']}.")
    return f"Playoff race after week {facts['week']}", "\n\n".join(lines)


def press_facts(save, ctx=None, previous=None):
    q = (ctx or {}).get("entry")
    if not q or not _season_ok(save):
        return None
    return {"question": q["question"], "quote": q["quote"], "tone": q["tone"], "week": int(q["week"]), "when": q.get("when") or f"week {q['week']}", "team": save["team"]}


def press_template(facts, persona):
    return "", f"Press conference, {facts.get('when') or 'week ' + str(facts['week'])}. Asked: “{facts['question']}” The {facts['team']} head coach: “{facts['quote']}”"


def press_tag(facts):
    return f"Press · {facts['team']}"


# ---------------------------------------------------------------- 8. rachat et rechute (Game/personas.py)
def portrait_facts(save, ctx=None, previous=None):
    c = ctx or {}
    if not c.get("name"):
        return None
    year, last = int(save["year"]), int(c.get("last") or save["year"])
    out = {"player": c["name"], "team": c.get("team") or "no team", "change": c["state"], "what_he_did": c.get("why"), "year_of_the_incident": last, "_cite": [c["name"].split()[-1]],
           "_pick": sum(map(ord, c["name"])) + year}
    if c["state"] != "relapsed":
        out["seasons_without_incident"] = year - last
    if c.get("falls"):
        out["times_he_fell_back"] = int(c["falls"])
    from Game import personas
    nick = personas.nickname(c["player_id"])
    if nick:
        out["nickname"] = nick
    try:
        from Game import memories, stats as game_stats
        row = game_stats.season_totals(game_stats.load_season(year)).set_index("player_id").loc[c["player_id"]]
        from Game.show import season_line
        line = season_line(row)
        if line:
            out["season"] = line
        best = memories.of_person(c["player_id"], keep=1) if memories.enabled(save) else []
        if best:
            out["remembered_for"] = best[0]["headline"]
    except Exception:  # noqa: BLE001 - un article ne dépend jamais d'une statistique
        pass
    return out


PORTRAIT_BRIEF = {
    "reformed": "Write a portrait of about 220 words of a player who seems to have turned the page. Say what he did and how long he has been clean, without excusing it. End on an open question: will it last?",
    "relapsed": "Write an article of about 180 words on a player who fell back after everyone believed he had changed. Recall his clean stretch, stay factual and sober, no moralizing, no joke.",
    "leak": "Write a short article of about 130 words: a private talk between a troubled player and his head coach went badly, and someone in the building told the press. Stay factual, name no source, take no side.",
    "settled": "Write a feature of about 220 words on a player nobody worries about anymore. The past is in one sentence, the man he became takes the rest."}


def portrait_prompt(facts, previous):
    from Game import news
    return "File:\n" + json_dump(news.facts_for_prompt(facts)) + "\n\n" + PORTRAIT_BRIEF[facts["change"]] + " First line: a title (no hash, no quotes). Invent no quote, no family detail, no fact that is not in the file."


def portrait_template(facts, persona):
    n, t, last = facts["player"], facts["team"], facts["year_of_the_incident"]
    did = str(facts.get("what_he_did") or "his suspension")
    did = did if did.isupper() else did[0].lower() + did[1:]
    who = f'{n}, "{facts["nickname"]}",' if facts.get("nickname") else n
    clean = facts.get("seasons_without_incident") or 0
    span = f"{clean} season{'s' if clean > 1 else ''}"
    tail = (f" On the field: {facts['season']}." if facts.get("season") else "") + (f" People still remember him for this: {facts['remembered_for']}." if facts.get("remembered_for") else "")
    k = facts["_pick"]
    if facts["change"] == "relapsed":
        title = [f"{n}: the promise did not hold", f"Back to square one for {n}", f"{n} falls again"][k % 3]
        text = [f"The {t} thought this chapter was closed. {who} had stayed out of trouble long enough for people to believe him. This week the file was opened again: {did}.",
                f"{who} had asked for time, and he had been given some. It ended this week with a new entry on his record: {did}."][k % 2]
        return title, text + " Those who vouched for him will have to do it all over again, and next time it will be harder." + tail
    if facts["change"] == "leak":
        title = [f"A talk that did not stay in the room", f"{n} and his coach: the door was not closed", f"{n}: the meeting that went wrong"][k % 3]
        text = [f"It was meant to stay between two people. {who} and his head coach sat down this week to talk about his past, {did} in {last}, and about what comes next. It did not go well, and by the evening the {t} building knew.",
                f"The {t} wanted to help {who}. The talk about {did}, in {last}, ended early, with a door closing louder than it should. Someone was close enough to hear it."][k % 2]
        return title, text + " Neither side wants to comment. They still have a season to finish together."
    if facts["change"] == "settled":
        title = [f"{n}, the quiet years", f"Nobody asks {n} about it anymore", f"{n} closed the file himself"][k % 3]
        text = [f"There was a time when every question to {who} was about {did}. That was in {last}. Since then, {span}, and not a single line to add.",
                f"The last incident goes back to {last}: {did}. Young players on the {t} roster have to be told about it. {who} does not hide it, he simply has nothing to add to it."][k % 2]
        return title, text + tail
    title = [f"{n} says he has changed", f"The other side of {n}", f"{n}, one clean season later"][k % 3]
    text = [f"In {last}, the news about {who} was {did}. The {t} have not had a call about him since: {span} without an incident.",
            f"{who} knows what comes up when people type his name: {did}, in {last}. He also knows what does not: anything since. That is {span} now."][k % 2]
    return title, text + tail + " One clean stretch is not a guarantee, and he would be the first to say so. Will it last?"


def _never(facts, save_team=None):
    return False


SERIES.update({
    "week_recap": {"label": "Week recap", "facts": week_recap_facts, "prompt": week_recap_prompt, "template": week_recap_template, "min_words": 250, "max_tokens": 1500, "temperature": 0.85},
    "playoff_race": {"label": "Playoff race", "facts": race_facts, "prompt": race_prompt, "template": race_template, "min_words": 250, "max_tokens": 1500, "temperature": 0.85},
    "portrait": {"label": "Portraits", "facts": portrait_facts, "prompt": portrait_prompt, "template": portrait_template, "min_words": 90, "max_tokens": 800, "temperature": 0.8},
    "press": {"label": "Press conference", "facts": press_facts, "prompt": lambda f, p: "", "template": press_template, "short": True, "min_words": 5, "max_tokens": 50,
              "llm_if": _never, "tag": press_tag},
})
PERSONAS.update({"portrait": JOURNALISTS, "week_recap": JOURNALISTS, "playoff_race": [MARKET_WRITER] + JOURNALISTS[:1], "press": [COMMENTATOR]})


# ---------------------------------------------------------------- partagé par les séries des autres fichiers
WIRE = {"name": "Dana Whitlock", "role": "columnist", "outlet": "Sunday Ledger", "style": "dry and warm at once, remembers everything that was written, admits it when the press was wrong"}


def _prompt(brief):
    def make(facts, previous):
        from Game import news
        return "File:\n" + json_dump(news.facts_for_prompt(facts)) + "\n\n" + brief + " First line: a title (no hash, no quotes). Invent no quote, no statistic, no fact that is not in the file."
    return make


def _pick(options, k):
    return options[k % len(options)]


from Game import news_prospects  # noqa: E402,F401  (prospects suivis par la presse, Hall of Fame de la franchise)
from Game import news_characters  # noqa: E402,F401  (head coachs : rivalités, coachs emblématiques)
from Game import news_events  # noqa: E402,F401  (séries de moments forts : mi-saison, vestiaire, bilan, trophées, Hall of Fame)
