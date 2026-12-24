"""
Actualités : articles de presse générés par un LLM LOCAL (Ollama, gratuit) à partir de faits calculés par le jeu.

Principe : le jeu calcule les faits (Game/news_series.py : classement des prospects, marché des agents libres, résultats du Combine, mock draft, picks...), le LLM ne
fait que les raconter. Rien n'est inventé : le texte est validé par du code (noms cités, nombres) ; en cas d'échec, ou si Ollama n'est pas lancé, un article à gabarit
construit sur les mêmes faits prend le relais. Le jeu fonctionne donc sans IA.

Ce que les médias savent = ce qui est public : consensus ESPN, mock draft, mesures du Combine, dossier universitaire. Jamais le potentiel, le drive ni les attributs cachés.

Réglage du joueur (dans la sauvegarde, onglet Actualités) : mode « ai » (IA locale, repli à gabarit), « template » (articles automatiques sans IA), « off » (aucune actualité).
Variables d'environnement : NEWS_MODE=off (désactive tout, ex. simulations sans interface), NEWS_LLM_MODEL (défaut gemma4:latest), NEWS_LLM_URL (défaut http://localhost:11434).

Les articles sont rédigés un par un dans un fil séparé (file d'attente : l'ordre est conservé, la simulation n'attend jamais) et versés dans la sauvegarde à la prochaine
lecture de l'onglet.
"""
import hashlib
import json
import os
import queue
import re
import threading
import time
import urllib.request

MODES = {"ai": "Local AI", "template": "Automatic articles (no AI)", "off": "Disabled"}
MAX_ARTICLES = 80
MAX_FEED = 400
LLM_TIMEOUT = 600
KEEP_ALIVE = "30m"

_lock = threading.Lock()
_pending = []                        # articles terminés en attente d'être versés dans la sauvegarde
_queued = set()                      # clés en file d'attente ou rédigées mais pas encore versées
_jobs = queue.Queue()
_worker = None


# ---------------------------------------------------------------- réglage
def mode(save):
    if os.environ.get("NEWS_MODE", "").lower() == "off" or not (save or {}).get("team"):
        return "off"
    m = ((save or {}).get("news") or {}).get("mode", "ai")
    return m if m in MODES else "ai"


def set_mode(save, value):
    from Game.core import write_save
    if value not in MODES:
        raise ValueError("Unknown setting.")
    _state(save)["mode"] = value
    write_save(save)
    return {"mode": value}


def _state(save):
    st = save.setdefault("news", {})
    st.setdefault("articles", [])
    st.setdefault("feed", [])
    st.setdefault("mode", "ai")
    return st


# ---------------------------------------------------------------- fournisseur LLM (Ollama)
def llm_config():
    return {"model": os.environ.get("NEWS_LLM_MODEL", "gemma4:latest"), "url": os.environ.get("NEWS_LLM_URL", "http://localhost:11434")}


def llm_available():
    cfg = llm_config()
    try:
        with urllib.request.urlopen(cfg["url"] + "/api/tags", timeout=2) as r:
            return any(m["name"] == cfg["model"] for m in json.load(r).get("models", []))
    except Exception:  # noqa: BLE001
        return False


def llm_generate(system, prompt, max_tokens=1800, temperature=0.7):
    cfg = llm_config()
    body = json.dumps({"model": cfg["model"], "stream": False, "think": False, "keep_alive": KEEP_ALIVE,
                       "options": {"temperature": temperature, "top_p": 0.95, "repeat_penalty": 1.15, "num_predict": max_tokens},
                       "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]}).encode()
    req = urllib.request.Request(cfg["url"] + "/api/chat", body, {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=LLM_TIMEOUT) as r:
        return json.load(r)["message"]["content"].strip()


# ---------------------------------------------------------------- texte
def facts_for_prompt(facts):
    return {k: v for k, v in facts.items() if not k.startswith("_")}


def system_prompt(persona, short=False):
    base = (f"You are {persona['name']}, {persona['role']} from the fictional media \"{persona['outlet']}\". Your style: {persona['style']}. "
            "You write in English. You ONLY use the facts from the JSON file: no other names, no statistics, no invented numbers, "
            "No technical variable names, no formulas like \"according to the file\". Vary the vocabulary: do not repeat the same word from one paragraph to another. "
            "Never write a field name from the folder. American football vocabulary: free agency, free agents, signing, salary cap, draft, franchise, quarterback, cornerback... "
            "(no \"transfer,\" \"free agency,\" or European football terms).")
    craft = (" CRAFT: you are a columnist, not a stats feed. Write like someone who watched the game and has a take: a clear point of view, concrete images, a human angle "
             "(a player's night, a coach's gamble, a locker room mood that the facts support), sentences of varied length, transitions between paragraphs. "
             "Never open two articles the same way; avoid stock phrases (\"in a thrilling clash\", \"all eyes on\", \"only time will tell\", \"at the end of the day\"). "
             "Use a number only when it proves a point, and never more than two per sentence. When the file gives you `earlier_coverage`, you remember your own earlier columns and build on them. "
             "Judge and interpret from the facts (why it happened, what it means) but never invent a fact, a quote, an injury, a play or a number that is not in the file.")
    return base + (" Respond in a single paragraph, with no title." if short else craft)


def split_title(text):
    lines = text.strip().split("\n")
    title = re.sub(r"^[#*\s\"«]+|[*\s\"»]+$", "", lines[0])
    body = "\n".join(lines[1:]).strip()
    return title, re.sub(r"\n{3,}", "\n\n", body)


def validate(text, facts, min_words=80):
    """(ok, raisons) : chaque nom attendu est cité, aucun nombre étranger au dossier."""
    low = text.lower()
    missing = [n for n in facts.get("_cite", []) if n.lower() not in low]
    allowed = set(re.findall(r"\d+", json.dumps(facts_for_prompt(facts), ensure_ascii=False))) | {str(i) for i in range(1, 33)}
    foreign = sorted(set(re.findall(r"\d+", text)) - allowed)
    reasons = []
    if missing:
        reasons.append("unmentioned names: " + ", ".join(missing))
    if foreign:
        reasons.append("numbers outside file: " + ", ".join(foreign))
    if len(text.split()) < min_words:
        reasons.append("text too short")
    return not reasons, reasons


# ---------------------------------------------------------------- rédaction
def make_article(spec, facts, persona, previous, use_llm):
    """Rédige un article (LLM validé, sinon gabarit). Bloquant (à appeler dans le fil de rédaction). Retourne (titre, texte, source, modèle, notes)."""
    short = bool(spec.get("short"))
    notes = []
    if use_llm and llm_available():
        for attempt in range(2):
            try:
                text = llm_generate(system_prompt(persona, short), spec["prompt"](facts, previous), spec.get("max_tokens", 1800), spec.get("temperature", 0.7))
            except Exception as e:  # noqa: BLE001
                notes.append(f"LLM unavailable: {type(e).__name__}")
                break
            title, body = ("", text.strip()) if short else split_title(text)
            ok, reasons = validate(body, facts, spec.get("min_words", 80))
            if ok and (title or short):
                return title, body, "llm", llm_config()["model"], notes
            notes.append(f"essai {attempt + 1} declined: " + " ; ".join(reasons))
    title, body = spec["template"](facts, persona)
    return title, body, "template", None, notes


def _ensure_worker():
    global _worker
    if _worker is None or not _worker.is_alive():
        _worker = threading.Thread(target=_work, daemon=True)
        _worker.start()


def _work():
    while True:
        job = _jobs.get()
        try:
            _run(job)
        except Exception as e:  # noqa: BLE001
            import traceback
            traceback.print_exc()
            with _lock:
                _pending.append({**job["meta"], "title": "Article unavailable", "body": f"Generation failed ({type(e).__name__}).", "source": "error", "model": None,
                                 "notes": []})
        finally:
            _jobs.task_done()


def _run(job):
    spec = job["spec"]
    use_llm = job["use_llm"] and (spec["llm_if"](job["facts"]) if spec.get("llm_if") else True)
    title, body, source, model, notes = make_article(spec, job["facts"], job["persona"], job["previous"], use_llm)
    art = {**job["meta"], "title": title, "body": body, "source": source, "model": model, "notes": notes}
    if job["spec"].get("keep"):
        art["keep"] = {k: v for k, v in job["facts"].items() if k in job["spec"]["keep"]}
    with _lock:
        _pending.append(art)


def _known_keys(save):
    st = _state(save)
    return {a.get("key") for a in st["articles"]} | {a.get("key") for a in st["feed"]}


def enqueue(save, kind, key, ctx=None, week=None):
    """
    Met un article en file d'attente (une seule fois par clé). Les faits sont calculés tout de suite (fichiers du jeu à l'instant T), la rédaction se fait dans le fil de fond.
    Retourne True si un article a été mis en file.
    """
    from Game import news_series as NS
    m = mode(save)
    if m == "off":
        return False
    spec = NS.SERIES[kind]
    full_key = f"{kind}:{save['year']}:{key}"
    with _lock:
        if full_key in _queued or full_key in _known_keys(save):
            return False
        previous = next((a for a in reversed(_pending) if a["series"] == kind and a["year"] == save["year"]), None) or \
            next((a for a in reversed(_state(save)["articles"]) if a["series"] == kind and a["year"] == save["year"]), None)
    facts = spec["facts"](save, ctx or {}, previous)
    if facts is None:
        return False
    persona = NS.persona(kind, len(_state(save)["articles"]) + len(_pending))
    meta = {"id": hashlib.sha1(f"{full_key}-{time.time()}".encode()).hexdigest()[:10], "key": full_key, "series": kind, "year": save["year"],
            "week": int(week if week is not None else save.get("week", 0)), "phase": save.get("phase"), "author": persona["name"], "outlet": persona["outlet"],
            "short": bool(spec.get("short"))}
    if spec.get("tag"):
        meta["tag"] = spec["tag"](facts)                      # étiquette courte (ex. « #5 · Cardinals » pour un commentaire de pick)
    with _lock:
        _queued.add(full_key)
    _jobs.put({"spec": spec, "facts": facts, "persona": persona, "previous": previous, "use_llm": m == "ai", "meta": meta})
    _ensure_worker()
    return True


# ---------------------------------------------------------------- déclencheurs (appelés par le jeu, sans effet si les actualités sont désactivées)
def on_season_start(save):
    enqueue(save, "prospects", "w0", week=0)
    _followed("board", save)


def generate_prospects_now(save):
    """Bouton « Générer maintenant » : nouvel article sur le big board (clé unique)."""
    if not enqueue(save, "prospects", f"manual{int(time.time())}", week=int(save.get("week", 0))):
        raise ValueError("Cannot write now (news disabled or prospect class not yet created).")
    return {"started": True}


def _followed(step, save, **ctx):
    """Prospects suivis par la presse (Game/hype.py) : la liste, puis les articles. Une erreur ici ne bloque jamais la partie."""
    from Game import hype, memories
    if not hype.enabled(save):
        return
    if step == "board":
        if memories.safe(hype.board, save):
            memories.safe(enqueue, save, "class_year", "start", week=0)
    elif step == "stage":
        memories.safe(enqueue, save, "stage_buzz", ctx["event"], ctx={"event": ctx["event"]})
    elif step == "draft":
        memories.safe(enqueue, save, "draft_night", "final", ctx={"board": memories.safe(hype.on_draft, save, ctx["picks"]) or []})
    elif step == "end":
        for seasons, rows in memories.safe(hype.verdicts, save) or []:
            memories.safe(enqueue, save, "verdict", f"s{seasons}", ctx={"seasons": seasons, "rows": rows})
    elif step == "week":
        week = ctx["week"]
        if week in PHENOMENON_WEEKS:
            memories.safe(enqueue, save, "phenomenon", f"w{week}", week=week)
        if week == DUEL_WEEK:
            memories.safe(enqueue, save, "duel", f"w{week}", week=week)


PHENOMENON_WEEKS, DUEL_WEEK = (2, 6, 10, 14), 12                 # entre les points d'étape sur les prospects (toutes les 4 semaines)


def on_week(save, week):
    if week:
        _followed("week", save, week=week)
    if week and week % 4 == 0:
        enqueue(save, "prospects", f"w{week}", week=week)
    if week and save.get("team") and save.get("phase") == "season":
        enqueue(save, "week_recap", f"w{week}", week=week)
        if week >= 8 and week % 3 == 2:
            enqueue(save, "playoff_race", f"w{week}", week=week)
        if week == 9:
            enqueue(save, "midseason", f"w{week}", week=week)
        if week in (5, 11, 16):
            enqueue(save, "locker_room", f"w{week}", week=week)


def on_season_end(save, awards, inducted=None):
    """Fin des playoffs : bilan de la saison, cérémonie des trophées et, s'il y en a une, promotion du Hall of Fame."""
    enqueue(save, "season_wrap", "final")
    enqueue(save, "awards_night", "final", ctx={"awards": awards})
    if inducted:
        enqueue(save, "hof_class", "final", ctx={"inducted": inducted})
    _followed("end", save)


def on_press(save, entry):
    """A press conference answer was given: the quote goes into the feed."""
    enqueue(save, "press", f"w{entry['week']}-q{entry['index']}", ctx={"entry": entry}, week=entry["week"])


def on_free_agency_start(save):
    enqueue(save, "fa_preview", "start")


def on_predraft_stage(save, event_id):
    enqueue(save, "predraft_stage", event_id, ctx={"event": event_id})
    if event_id in ("combine", "pro_days"):
        _followed("stage", save, event=event_id)


def on_fa_week(save, last, weeks, over):
    """Fin d'une semaine d'enchères de la free agency : résumé de la semaine, puis bilan à la clôture."""
    st = _state(save)
    log = st.setdefault("fa_log", {"year": save["year"], "signings": []})
    if log.get("year") != save["year"]:
        log = st["fa_log"] = {"year": save["year"], "signings": []}
    log["signings"] = [s for s in log["signings"] if s["week"] != last["week"]] + [{**s, "week": last["week"]} for s in last["signings"]]
    enqueue(save, "fa_week", f"w{last['week']}", ctx={"last": last, "weeks": weeks})
    if over:
        enqueue(save, "fa_wrap", "final")


def on_draft_open(save):
    enqueue(save, "draft_preview", "final")


def on_pick(save, pick):
    """Un pick vient d'être fait : commentaire en direct (IA pour les 2 premiers tours et pour vos choix, gabarit ensuite)."""
    enqueue(save, "draft_live", f"p{pick['pick']}", ctx={"pick": pick})


def on_draft_finished(save, picks=()):
    enqueue(save, "draft_debrief", "final")
    _followed("draft", save, picks=picks)


# ---------------------------------------------------------------- lecture
def drain(save):
    """Verse dans la sauvegarde les articles terminés (appelé depuis le fil principal). Retourne True si la sauvegarde a changé."""
    with _lock:
        done, _pending[:] = list(_pending), []
    if not done:
        return False
    st = _state(save)
    for a in done:
        _queued.discard(a.get("key"))
        (st["feed"] if a.get("short") else st["articles"]).append(a)
    del st["articles"][:-MAX_ARTICLES]
    del st["feed"][:-MAX_FEED]
    return True


def draft_feed(save, n=30):
    """Commentaires en direct de la draft pour l'écran Draft (vide si les actualités sont désactivées)."""
    if mode(save) == "off":
        return []
    from Game.core import write_save
    if drain(save):
        write_save(save)
    feed = [a for a in reversed(_state(save)["feed"]) if a["year"] == save["year"] and a["series"] == "draft_live"]
    return [{"id": a["id"], "body": a["body"], "tag": a.get("tag"), "source": a["source"]} for a in feed[:n]]


def view(save):
    from Game import news_series as NS
    from Game.core import write_save
    if drain(save):
        write_save(save)
    st = _state(save)
    with _lock:
        generating = len(_queued)
    cfg = llm_config()
    m = mode(save) if save.get("team") else st["mode"]
    drop = {"keep", "key"}
    year = save["year"]
    return {"mode": st["mode"], "effective_mode": m, "modes": MODES, "generating": generating,
            "articles": [{k: v for k, v in a.items() if k not in drop} for a in reversed(st["articles"])],
            "feed": [{k: v for k, v in a.items() if k not in drop} for a in reversed(st["feed"]) if a["year"] == year][:60],
            "series": {k: s["label"] for k, s in NS.SERIES.items() if not s.get("short")},
            "llm": {"model": cfg["model"], "available": llm_available() if m == "ai" else None}}
