"""
Robot qui joue au jeu dans un vrai navigateur, comme un joueur : il crée une partie, ouvre tous les écrans à chaque étape, essaie leurs
boutons, avance avec le bouton « Next », répond aux fenêtres, joue un match en direct, et va du marché des coachs au Super Bowl puis à
l'intersaison suivante. Il note tout ce qui ne va pas : erreur de script, appel du serveur en échec, texte cassé (undefined, NaN), écran vide,
page trop large, étape qui n'avance plus.

    pip install playwright            (Chrome ou Edge déjà installé suffit, rien d'autre à télécharger)
    python -m Tests.season_robot                           une saison en GM + Coach
    python -m Tests.season_robot --mode career --until season     s'arrête au début de la saison
    python -m Tests.season_robot --mode gm --version light --quick
    python -m Tests.season_robot --all                     les quatre modes, l'un après l'autre

Il travaille sur une COPIE du projet : la partie en cours n'est jamais touchée.
"""
import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODES = {"gm": "GM", "coach": "Coach", "gm_coach": "GM + Coach", "career": "Career"}
PHASES = ["coach_hiring", "resign", "free_agency", "draft", "preseason", "season", "season_done"]
SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv", "venv", ".idea", ".vscode"}
BROKEN = re.compile(r"\bundefined\b|\bNaN\b|\[object |\bnull\b|\bInfinity\b")
# boutons qui font avancer la partie ou changent une option générale : le robot ne les essaie pas au hasard, il avance avec « Next »
LEAVE = re.compile(r"^(nextStep|calNext|coachRound|coachFinish|endFiring|finish\w*|faToEnd|fillRound|preseason(Advance|Observe)|start(Season|Live)|sim(?!To(Open)$)\w*"
                   r"|nextYear|week(Advance|Skip)|dc(Next|Skip)|goHome|draft\w*|skipToMine|loadPreset|deletePreset|savePreset|job\w*|newJob|new\w*|regenReady"
                   r"|udfaFinish|pdNext|playOrSim|live\w*|career(Accept|Decline)|dl\w*|set(Flag|Rivals|Prime|Personas|Memories|Legends|Ceremonies|Skills|Life|Engine|LiveEngine)"
                   r"|useOption|tutStart|closeModal|go|resetDepth|if|run\w*Camp)$")

CLICKABLES = """sel=>{const out=[];const seen=new Set();
 for(const b of document.querySelectorAll(sel+' [onclick]')){if(!b.offsetParent||b.disabled||b.closest('.ro'))continue;
  const code=b.getAttribute('onclick').trim(),f=(code.match(/^(?:event\\.stopPropagation\\(\\);)?\\s*([A-Za-z0-9_.]+)/)||[])[1]||code.slice(0,20);
  const key=f+'|'+(/^(show|set|open|cache|go)/.test(f)?'':'');if(seen.has(key))continue;seen.add(key);out.push([f,code.slice(0,90)])}
 return out}"""
CLICK_ONE = """([sel,f])=>{for(const b of document.querySelectorAll(sel+' [onclick]')){if(!b.offsetParent||b.disabled)continue;
  const code=b.getAttribute('onclick').trim(),g=(code.match(/^(?:event\\.stopPropagation\\(\\);)?\\s*([A-Za-z0-9_.]+)/)||[])[1]||code.slice(0,20);
  if(g===f){b.click();return true}}return false}"""
SUBTABS = "#main .subnav button,#main .pbtabs button,#main .cstabs button,#main .cstabs a"


def find_browser():
    from Tests.test_ui_smoke import find_browser as f
    return f()


def copy_project(dst, root=ROOT):
    """Copie du projet sans l'historique git ni les gros dossiers techniques."""
    shutil.copytree(root, dst, dirs_exist_ok=True, ignore=lambda d, names: [n for n in names if n in SKIP_DIRS])


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Stuck(Exception):
    """L'étape n'avance plus."""


class Robot:
    def __init__(self, root, mode="gm_coach", team="Colts", version="hardcore", quick=False, log=print, live="2d", start="league", scenario=None, fired=False, years=1, monkey=0, size=(1366, 860)):
        from playwright.sync_api import sync_playwright
        self.root, self.start, self.scenario, self.fired = root, start, scenario, fired
        self.lost, self.hired, self.years, self.monkey = False, False, years, monkey
        self.mode, self.team, self.version, self.quick, self.say, self.live = mode, team, version, quick, log, live
        self.problems, self.refusals, self.slow, self.seen = [], [], [], set()
        self.where, self.open, self.pages, self.clicks, self.played_live = "", {}, 0, 0, False
        self.poked, self.skipped, self.playoff = set(), False, ""
        self.port = free_port()
        self.log_path = os.path.join(root, "robot_server.log")
        self.log_file = open(self.log_path, "w", encoding="utf-8")
        env = dict(os.environ, NO_BROWSER="1", PYTHONIOENCODING="utf-8")
        self.server = subprocess.Popen([sys.executable, "-u", "-m", "Game.server", "--port", str(self.port)], cwd=root, env=env,
                                       stdout=self.log_file, stderr=subprocess.STDOUT)
        self.pw = sync_playwright().start()
        self.browser = self.pw.chromium.launch(executable_path=find_browser(), headless=True, args=[
            "--no-sandbox", "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist", "--mute-audio"])
        self.p = self.browser.new_page(viewport={"width": size[0], "height": size[1]})
        self.p.set_default_timeout(20000)
        self.p.on("pageerror", lambda e: self.note("script", str(e)))
        self.p.on("console", lambda m: self.note("console", m.text) if m.type == "error" and "Failed to load resource" not in m.text else None)
        self.p.on("request", lambda r: self.open.__setitem__(r, time.time()))
        self.p.on("requestfailed", lambda r: self.open.pop(r, None))
        self.p.on("requestfinished", self._finished)
        self.p.on("response", self._response)

    def close(self):
        for f in (self.browser.close, self.pw.stop, self.server.kill, self.server.wait, self.log_file.close):
            try:
                f()
            except Exception:  # noqa: BLE001 - fermeture : on continue quoi qu'il arrive
                pass

    # ---------- ce qui ne va pas ----------
    def note(self, kind, text):
        text = " ".join(str(text).split())[:320]
        key = (kind, re.sub(r"\d+", "#", text), self.where.split(" / ")[-1] if kind in ("width", "empty", "cut") else "")
        if key in self.seen:
            return
        self.seen.add(key)
        self.problems.append({"where": self.where, "kind": kind, "text": text})
        self.say(f"  !! [{kind}] {self.where}: {text}")

    def _finished(self, r):
        self.open.pop(r, None)
        try:
            ms = r.timing["responseEnd"]
            if ms > 1500:
                self.slow.append((round(ms), self.where, r.url.split(str(self.port))[-1][:80]))
        except Exception:  # noqa: BLE001 - mesure facultative
            pass

    def _response(self, r):
        if r.status < 400:
            return
        route = r.url.split(str(self.port))[-1][:100]
        try:
            body = r.text()[:260]
        except Exception:  # noqa: BLE001 - réponse déjà partie
            body = ""
        if r.status == 409 and r.request.method == "GET":       # lecture arrivée juste après le début d'une tâche longue : la page réessaie à la fin
            return
        if r.status == 400:                                     # refus normal du jeu (règle, saisie incomplète) : à relire, pas une panne
            self.refusals.append(f"{self.where} | {route} | {body}")
            if re.search(r"\"error\": \"\w*(Error|Exception)\b", body):       # une vraie panne garde son nom (Game/core.py error_text)
                self.note("server", f"{route} -> {body}")
        else:
            self.note("server", f"{r.status} {r.request.method} {route} {(r.request.post_data or '')[:120]} -> {body}")

    # ---------- gestes ----------
    def js(self, code, arg=None):
        return self.p.evaluate(code, arg)

    def job(self):
        return self.js("async()=>{try{const j=await (await fetch('/api/job')).json();return j.running?j.name+': '+j.message:''}catch(e){return ''}}")

    def settle(self, timeout=900):
        """Attend la fin des tâches longues puis des appels en cours."""
        t0, calm = time.time(), 0
        self.p.wait_for_timeout(120)
        while time.time() - t0 < timeout:
            waited = False
            while time.time() - t0 < timeout and self.job():
                waited = True
                self.p.wait_for_timeout(700)
            if waited:
                self.p.wait_for_timeout(1300)                   # la page relit l'état toutes les 1,2 s
            calm = 0
            while time.time() - t0 < timeout and calm < 3:
                self.p.wait_for_timeout(50)
                calm = 0 if any(time.time() - t < 25 for t in list(self.open.values())) else calm + 1       # un appel abandonné par la page ne bloque pas
            if not self.job():                                  # une tâche a pu démarrer à la suite d'un premier appel
                break

    def state(self):
        return self.js("""async()=>{let w=null;if(S&&S.phase==='season')try{w=(await (await fetch('/api/season')).json()).week}catch(e){}
            return {phase:S&&S.phase,tab,year:S&&S.year,week:w}}""")

    def label(self):
        s = self.state()
        return f"{s['year']} {s['phase']}" + (f" week {s['week']}" if s["phase"] == "season" and s["week"] is not None else "")

    def click_text(self, text, scope="#main"):
        self.p.locator(scope).locator("button:visible").filter(has_text=re.compile(text, re.I)).first.click()
        self.settle()

    def answer_confirm(self, yes=True):
        ok = self.js("yes=>{const b=document.getElementById('confirmBox');if(!b||getComputedStyle(b).display==='none')return false;b.querySelector(yes?'[data-a=\"1\"]':'[data-a=\"0\"]').click();return true}", yes)
        if ok:
            self.settle()
        return ok

    def check(self, scope="#main"):
        self.pages += 1
        text = self.p.inner_text(scope) if self.p.locator(scope).count() else ""
        m = BROKEN.search(text)
        if m:
            self.note("text", text[max(0, m.start() - 70):m.end() + 70].replace("\n", " | "))
        if len(text.strip()) < 8:
            self.note("empty", f"{scope} shows nothing ({text.strip()!r})")
        wide = self.js("()=>document.documentElement.scrollWidth-innerWidth")
        if wide > 4:
            out = self.js("()=>[...document.querySelectorAll('body *')].filter(e=>e.offsetParent&&e.getBoundingClientRect().right>innerWidth+4).slice(-3).map(e=>e.tagName+'.'+e.className+' '+(e.innerText||'').slice(0,40)).join(' ; ')")
            self.note("width", f"page {wide} px wider than the window: {out}")
        cut = self.js("""sel=>{const root=document.querySelector(sel);if(!root)return '';for(const t of root.querySelectorAll('table')){if(!t.offsetParent)continue;
            let box=t.parentElement,r=t.getBoundingClientRect();while(box&&box!==document.body){const o=getComputedStyle(box).overflowX,b=box.getBoundingClientRect();
              if(o==='auto'||o==='scroll')break;if(r.right>b.right+6)return Math.round(r.right-b.right)+' px: '+t.innerText.replace(/\\s+/g,' ').slice(0,70);box=box.parentElement}}return ''}""", scope)
        if cut:
            self.note("cut", "table wider than its card, " + cut)
        lost = self.js("""sel=>{const root=document.querySelector(sel);if(!root)return '';const out=[];for(const b of root.querySelectorAll('button,select,input')){if(!b.offsetParent)continue;const r=b.getBoundingClientRect();if(!r.width)continue;
            for(let box=b.parentElement;box&&box!==document.body;box=box.parentElement){const o=getComputedStyle(box).overflowX;if(o==='auto'||o==='scroll')break;const c=box.getBoundingClientRect();
              if((box.classList.contains('card')||o==='hidden')&&c.width>60&&r.right>c.right+6){out.push((b.innerText||b.name||b.id||b.tagName).trim().slice(0,40)+' ('+Math.round(r.right-c.right)+' px)');break}}}return out.slice(0,3).join(' ; ')}""", scope)
        if lost:
            self.note("lost", "control outside its card: " + lost)
        if self.js("()=>!!document.getElementById('fatal')"):
            self.note("fatal", self.p.inner_text("#fatal"))

    def dialogs(self, limit=12):
        """Ferme ce qui recouvre l'écran (scènes, cérémonies, émission, tutoriel, fenêtre), en y répondant quand une réponse est attendue."""
        done = []
        for _ in range(limit):
            hit = self.js("""()=>{const vis=e=>e&&getComputedStyle(e).display!=='none'&&e.getClientRects().length;
              for(const id of ['confirmBox','moment','honors','report','modal'])if(vis(document.getElementById(id)))return id;return ''}""")
            if not hit:
                break
            before, self.where = self.where, f"{self.where} [{hit}]"
            self.check("#" + hit)
            ok = self.js("""id=>{const el=document.getElementById(id),vis=[...el.querySelectorAll('button')].filter(b=>b.offsetParent&&!b.disabled);if(!vis.length)return '';
              const rx=id==='moment'?null:/^(close|continue|done|next|skip|finish|back to|leave|ok|×|✕)/i;
              const b=id==='confirmBox'?el.querySelector('[data-a="1"]'):rx&&vis.find(x=>rx.test(x.innerText.trim())||/close/i.test(x.getAttribute('onclick')||''))||vis[0];b.click();return b.innerText.trim().slice(0,40)||b.className}""", hit)
            done.append(f"{hit}:{ok}")
            self.where = before
            if not ok:
                self.note("stuck", f"{hit} has no button")
                self.p.keyboard.press("Escape")
            self.settle()
        else:
            self.note("stuck", "dialogs keep coming: " + ", ".join(done[-4:]))
            self.js("()=>{for(const id of ['moment','honors','report'])document.getElementById(id)?.remove();closeModal()}")
        return done

    # ---------- visite des écrans ----------
    def crawl(self, poke=False):
        """Ouvre tous les onglets et sous-onglets ; `poke` : essaie aussi chaque sorte de bouton."""
        here = self.label()
        for t in self.js("()=>[...document.querySelectorAll('#nav button[data-tab]')].map(b=>b.dataset.tab)"):
            self.where = f"{here} / {t}"
            self.js("t=>go(t)", t)
            self.settle()
            self.dialogs()
            self.check()
            names = list(dict.fromkeys(self.js("s=>[...document.querySelectorAll(s)].filter(b=>b.offsetParent&&!b.disabled).map(b=>b.innerText.trim().slice(0,40))", SUBTABS)))
            for name in names[:16]:
                self.where = f"{here} / {t} > {name}"
                if self.js("([s,n])=>{const b=[...document.querySelectorAll(s)].find(b=>b.offsetParent&&!b.disabled&&b.innerText.trim().slice(0,40)===n);if(b)b.click();return !!b}", [SUBTABS, name]):
                    self.settle()
                    self.check()
                    if poke:
                        self.poke(t)
            if poke and not names:
                self.poke(t)
        self.where = here
        self.js("()=>go(defaultTab(S.phase))")
        self.settle()

    def poke(self, tab):
        """Essaie une fois chaque sorte de bouton de l'écran (jamais ceux qui font avancer la partie) ; les confirmations sont refusées."""
        base = self.where
        for f, code in self.js(CLICKABLES, "#main"):
            key = (self.state()["phase"], tab, f)
            if LEAVE.match(f.split(".")[-1] if f.startswith(("GD.", "DL.")) else f) or key in self.poked:
                continue
            self.poked.add(key)
            self.where = f"{base} : {code}"
            if not self.js(CLICK_ONE, ["#main", f]):
                continue
            self.clicks += 1
            self.settle()
            if not self.answer_confirm(False):
                self.dialogs()
            self.check()
            if self.state()["tab"] != tab:
                self.js("t=>go(t)", tab)
                self.settle()
        self.where = base

    def play_around(self, n):
        """Joueur distrait : `n` clics au hasard, n'importe où (champs remplis au passage), confirmations acceptées une fois sur deux. Ne fait pas avancer la partie."""
        import random
        rng, here = random.Random(f"{self.mode}-{self.label()}"), self.label()
        tabs = self.js("()=>[...document.querySelectorAll('#nav button[data-tab]')].map(b=>b.dataset.tab)")
        for i in range(n):
            if i % 12 == 0:
                tab = rng.choice(tabs)
                self.where = f"{here} / {tab} (random)"
                self.js("t=>{closeModal();go(t)}", tab)
                self.settle()
            hit = self.js("""([seed,rx])=>{const vis=e=>e&&getComputedStyle(e).display!=='none'&&e.getClientRects().length,root=vis(document.getElementById('modal'))?'#modal':'#main';
              let x=seed;const rnd=()=>(x=(x*1103515245+12345)%2147483648)/2147483648,skip=new RegExp(rx);
              for(const f of document.querySelectorAll(root+' select,'+root+' input')){if(!f.offsetParent||f.disabled||rnd()<.6)continue;
                if(f.tagName==='SELECT'){if(f.options.length)f.selectedIndex=Math.floor(rnd()*f.options.length)}else if(f.type==='number'||f.type==='range'){const a=+(f.min||0),b=+(f.max||20);f.value=String(Math.round(a+(b-a)*rnd()))}
                else if(f.type==='checkbox'||f.type==='radio'){f.click();continue}else if(f.type==='text'||f.type==='search')f.value=['Smith','','42','Ünî <b>x</b>'][Math.floor(rnd()*4)];else continue;
                f.dispatchEvent(new Event('input',{bubbles:true}));f.dispatchEvent(new Event('change',{bubbles:true}))}
              const L=[...document.querySelectorAll(root+' [onclick],'+root+' summary')].filter(b=>{if(!b.offsetParent||b.disabled)return false;const c=(b.getAttribute('onclick')||'').trim(),f=(c.match(/^(?:event\\.stopPropagation\\(\\);)?\\s*([A-Za-z0-9_.]+)/)||[])[1]||'';return !(skip.test(f)&&f!=='closeModal')});
              if(!L.length)return '';const b=L[Math.floor(rnd()*L.length)];b.click();return (b.getAttribute('onclick')||b.tagName).slice(0,90)}""", [rng.randrange(1, 10 ** 6), LEAVE.pattern])
            before = self.where
            self.where += f" : {hit}"
            self.clicks += 1
            self.settle()
            self.answer_confirm(rng.random() < 0.5)
            self.settle()
            self.check("#modal" if self.js("()=>getComputedStyle(document.getElementById('modal')).display!=='none'") else "#main")
            self.where = before
        self.js("()=>closeModal()")
        self.dialogs()

    # ---------- déroulé ----------
    def new_game(self):
        for _ in range(120):
            try:
                self.p.goto(f"http://localhost:{self.port}/")
                break
            except Exception:  # noqa: BLE001 - le serveur prépare la partie
                if self.server.poll() is not None:
                    raise Stuck("the server stopped: " + open(self.log_path, encoding="utf-8", errors="replace").read()[-600:])
                time.sleep(1)
        self.js("()=>{localStorage.setItem('tut_off','1')}")
        self.p.reload()
        self.open.clear()
        self.settle()
        self.where = "home"
        self.check()
        self.click_text("New game")
        self.where = "new game"
        self.js("m=>{const b=[...document.querySelectorAll('#main button')].find(b=>b.innerText.trim().split('\\n')[0].trim().toLowerCase()===m.toLowerCase());b.click()}", MODES[self.mode])
        self.settle()
        self.js("m=>{const b=[...document.querySelectorAll('#main button')].find(b=>b.innerText.trim().split('\\n')[0].trim().toLowerCase()===m.toLowerCase());b.click()}", self.version)
        self.settle()
        if self.start == "initial":                               # effectifs vides, tout le monde se choisit à la draft
            self.click_text("Initial Draft")
        if self.p.locator("input[placeholder*=LASTNAME]").count():
            self.p.locator("input[placeholder*=LASTNAME]").fill("Robot TESTER")
        self.check()
        self.click_text("Continue")
        if self.scenario:
            self.js("()=>{HOME.mode='scenario';HOME.preview=null;vSetup()}")
            self.settle()
            self.check()
            self.js("id=>pickScenario(id)", self.scenario)
            self.settle()
            self.team = self.js("()=>[...document.querySelectorAll('#main button[data-team]')].map(b=>b.dataset.team)[0]||''")
            if not self.team:
                raise Stuck("no team for this scenario: " + self.p.inner_text("#main")[-200:])
        self.p.locator(f"#main button[data-team='{self.team}']").wait_for()
        self.js("t=>document.querySelector(`#main button[data-team='${t}']`).click()", self.team)
        self.settle()
        self.check()
        self.click_text("Start with the")
        self.answer_confirm()
        self.settle()
        if self.state()["phase"] == "setup":
            raise Stuck("the new game did not start: " + self.js("()=>$('#toast').textContent"))

    def snapshot(self):
        """Ce qui doit changer quand on appuie sur « Next »."""
        return self.js("""async()=>{const g=async u=>{try{return await (await fetch(u)).json()}catch(e){return null}};const s=await g('/api/state');
          const o=s.overview||{};const w=s.phase==='season'?await g('/api/week_days'):0,c=['free_agency','resign'].includes(s.phase)?await g('/api/calendar'):0,p=s.phase==='preseason'?await g('/api/preseason'):0,
          r=s.phase==='coach_hiring'?await g('/api/coach_market'):0,q=s.phase==='season'?await g('/api/season'):0;
          return JSON.stringify([s.phase,s.year,o.week,w&&[w.day,w.week],c&&(c.current??c.steps),p&&[p.stage,p.finished,p.steps],r&&[r.round,r.firing],q&&[q.week,q.regular_done,q.champion,JSON.stringify(q.bracket||q.playoffs||0).length]])}""")

    def next(self):
        """Appuie sur « Next » dans l'en-tête et mène l'étape au bout."""
        before, s = self.snapshot(), self.state()
        self.where = f"{self.label()} > next"
        if s["phase"] == "draft":
            return self.draft()
        if self.quick and s["phase"] == "season" and (s["week"] or 0) >= 3 and not self.skipped:       # trois semaines jour par jour, puis un saut jusqu'aux playoffs
            self.skipped = True
            return self.skip_to("end of (the )?regular season|before the playoffs")
        for _ in range(40):                                      # des agents au téléphone : on laisse filer chaque joueur, sans quoi la semaine reste ouverte
            if s["phase"] != "free_agency" or not self.js("()=>{const b=[...document.querySelectorAll('#main [onclick^=facAnswer]')].find(b=>/'walk'/.test(b.getAttribute('onclick')));if(b)b.click();return !!b}"):
                break
            self.settle()
            self.answer_confirm()
        if s["phase"] == "coach_hiring":                         # coachs convoités ailleurs : il faut répondre avant d'ouvrir le marché
            while self.js("()=>{const b=document.querySelector('#main [onclick^=answerPoach]');if(b)b.click();return !!b}"):
                self.settle()
        self.p.locator("#hdr button[onclick='nextStep()']").first.click(timeout=8000)
        self.settle()
        for _ in range(4):
            if not self.answer_confirm():
                break
        if self.p.locator(".gdchoose").count():
            self.gameday()
        self.settle()
        self.dialogs()
        if self.snapshot() == before:
            self.repeat = getattr(self, "repeat", 0) + 1
            if self.repeat >= 4:
                raise Stuck(f"« Next » does nothing: {self.js('()=>$(`#toast`).textContent')}")
        else:
            self.repeat = 0

    def skip_to(self, label):
        """« Sim to… » : ouvre la fenêtre et choisit la première étape dont le nom correspond."""
        self.where += " (sim to)"
        self.click_text("Sim to", "#hdr")
        value = self.js("rx=>{const o=[...document.querySelectorAll('#simToSel option')].find(o=>new RegExp(rx,'i').test(o.textContent));return o?o.value:''}", label)
        if not value:
            raise Stuck("no such stop in « Sim to… »: " + label)
        self.p.locator("#simToSel").select_option(value)
        self.click_text("^Simulate$", "#modal")
        self.win_them_all(lose=self.fired and not self.lost)
        self.lost = self.fired
        self.dialogs()

    def win_them_all(self, lose=False):
        """
        Pour que le robot voie toujours les playoffs : dans sa copie, son équipe a gagné tous ses matchs de saison régulière.
        `lose` : elle les a tous perdus et le propriétaire est à bout, pour voir le renvoi et la période sans poste.
        """
        import pandas as pd
        year = self.state()["year"]
        folder = os.path.join(self.root, "Games", str(year))
        path = os.path.join(folder, "season_results.csv")
        res = pd.read_csv(path)
        for i in res.index:
            a, b = res.at[i, "Home_Score"], res.at[i, "Away_Score"]
            if lose:
                if self.team == res.at[i, "Home"] and a >= b:
                    res.loc[i, ["Home_Score", "Away_Score"]] = [b, a + 1]
                elif self.team == res.at[i, "Away"] and b >= a:
                    res.loc[i, ["Home_Score", "Away_Score"]] = [b + 1, a]
            elif self.team == res.at[i, "Home"] and a <= b:
                res.loc[i, ["Home_Score", "Away_Score"]] = [b + 1, a]
            elif self.team == res.at[i, "Away"] and b <= a:
                res.loc[i, ["Home_Score", "Away_Score"]] = [b, a + 1]
        res.to_csv(path, index=False)
        subprocess.run([sys.executable, "-c", f"import Games.play_season as p; p.compute_standings({year}); p.compute_playoffs_seeding({year})"], cwd=self.root, check=True, stdout=subprocess.DEVNULL)
        if lose:
            with open(os.path.join(self.root, "Game", "save.json"), encoding="utf-8") as f:
                save = json.load(f)
            save["patience"] = 2.0
            with open(os.path.join(self.root, "Game", "save.json"), "w", encoding="utf-8") as f:
                json.dump(save, f)
        self.p.reload()
        self.open.clear()
        self.settle()

    def job_state(self):
        return self.js("async()=>{const j=await (await fetch('/api/job_market')).json();return {jobless:!!j.unemployed,offers:(j.offers||[]).length,team:j.team}}")

    def take_a_job(self):
        """Accepte la première offre du marché de l'emploi, avec le bouton de l'écran."""
        self.where += " (job offer)"
        self.js("()=>go('season')")
        self.settle()
        b = self.p.locator("#main button[onclick^='jobAccept'], #main button[onclick^='newJob']")
        if not b.count():
            raise Stuck("a job offer exists but the screen shows no button: " + self.p.inner_text("#main")[:300])
        self.js("()=>document.querySelector(`#main button[onclick^='jobAccept'],#main button[onclick^='newJob']`).click()")
        self.settle()
        self.answer_confirm()
        self.settle()
        j = self.job_state()
        self.team = j["team"]
        self.say(f"  hired by the {j['team']}")
        if j["jobless"]:
            raise Stuck("still without a job after accepting an offer")
        self.hired = True

    def draft(self):
        """Choisit au premier tour, puis laisse le staff finir."""
        self.js("()=>go('draft')")
        self.settle()
        self.check()
        self.js("()=>{draftSim('mine')}")
        self.settle()
        self.check()
        self.js("()=>{draftAuto()}")
        self.settle()
        self.check()
        self.js("()=>{simRest()}")
        self.settle()
        self.answer_confirm()
        self.settle()
        self.check()
        self.p.locator("#hdr button[onclick='nextStep()']").first.click()
        self.settle()
        self.dialogs()
        if self.state()["phase"] == "draft":
            raise Stuck("the draft does not end: " + self.js("()=>$('#toast').textContent"))

    def gameday(self):
        """Fenêtre du jour de match : le premier est joué en direct (les premières actions une à une, puis la suite d'un coup), les autres sont simulés."""
        sim = self.p.locator(".gdchoose [data-m='sim']")
        if self.live and (not self.played_live or not sim.count()):
            self.played_live = True
            self.where += f" (live {self.live})"
            self.p.locator(f".gdchoose [data-m='{self.live}']").click()
            self.settle()
            if self.live == "3d":
                self.play_3d()
            else:
                self.play_live()
        else:
            sim.click()
            self.settle()

    def play_3d(self, minutes=40):
        """
        Match entier en 3D : le temps est poussé (GD.step), presque aucune image n'est dessinée (R3D.blind). On appelle un jeu sur deux avec les boutons du panneau, le QB ou le staff
        fait le reste ; quelques temps morts, pauses et replays en route.
        """
        t0, plays, seen = time.time(), 0, None
        while time.time() - t0 < minutes * 60:
            got = self.js("""async()=>{const s=GD.st;R3D.blind=1;for(let i=0;i<120&&GD.on&&!s.over;i++){
                if(document.getElementById('confirmBox')&&getComputedStyle(document.getElementById('confirmBox')).display!=='none')break;
                GD.step(.1);if(i%6===5)await new Promise(r=>setTimeout(r,8));
                if(i%20===10&&s.mode==='dead'&&s.ctx&&s.ctx.decide){const b=[...document.querySelectorAll('.gdpanel button')].filter(b=>b.offsetParent&&!b.disabled);if(b.length&&Math.random()<.5)b[Math.floor(Math.random()*b.length)].click()}}
                R3D.blind=0;await new Promise(r=>requestAnimationFrame(r));R3D.blind=1;
                return {on:GD.on,over:s.over,el:s.ctx?Math.round(s.ctx.el*10):Math.round(s.t*10),q:LIVE&&LIVE.quarter,clock:LIVE&&LIVE.clock,score:LIVE&&LIVE.score,mode:s.mode}}""")
            self.answer_confirm(False)
            self.p.wait_for_timeout(30)
            if not got["on"] or got["over"]:
                break
            if (got["el"], got["clock"], got["mode"]) != seen:
                seen, still = (got["el"], got["clock"], got["mode"]), time.time()
            elif time.time() - still > 90:
                raise Stuck(f"the 3D game does not move any more: {got}")
            plays += 1
        else:
            raise Stuck(f"the 3D game is not over after {minutes} minutes: {got}")
        self.say(f"  3D game: Q{got['q']} {got['score']} in {time.time() - t0:.0f} s, on={got['on']} over={got['over']}")
        self.where += " (final screen)"
        self.check(".gd" if self.p.locator(".gd").count() else "#main")
        self.p.screenshot(path=os.path.join(tempfile.gettempdir(), "robot_3d_end.png"))
        for _ in range(4):
            if not self.js("()=>GD.on"):
                break
            self.js("()=>{const b=[...document.querySelectorAll('.gd button')].filter(b=>b.offsetParent&&!b.disabled&&/box|result|leave|close|back|continue|finish|done|report/i.test(b.innerText));if(b.length)b[0].click();else GD.close()}")
            self.settle()
            self.answer_confirm()
        self.settle()

    def play_live(self, calls=14):
        """Match en 2D : on appelle quelques jeux, puis le staff finit, et on ferme."""
        for _ in range(calls):
            if self.js("()=>!LIVE||!LIVE.pending"):
                break
            self.check()
            if not self.js("""()=>{const b=[...document.querySelectorAll('#main button,#modal button')].filter(b=>b.offsetParent&&!b.disabled&&/^(liveCall|liveSend)/.test(b.getAttribute('onclick')||''));if(!b.length)return false;b[Math.floor(Math.random()*b.length)].click();return true}"""):
                self.js("()=>liveSend({auto:true})")
            self.settle()
        self.js("()=>{liveAutoRest()}")
        self.settle()
        self.answer_confirm()
        self.settle()
        self.check()
        self.say(f"  live game ({self.live}): " + self.js("()=>LIVE?Object.entries(LIVE.score||{}).map(x=>x.join(' ')).join(' - ')+(LIVE.pending?' NOT FINISHED':''):'no game'"))
        self.js("()=>{liveFinish()}")
        self.settle()
        self.answer_confirm()

    def audit(self):
        """Les fichiers de la ligue tiennent debout (voir Tests/league_audit.py)."""
        try:
            from Tests import league_audit
            for text in league_audit.audit(self.root):
                self.note("data", text)
        except (OSError, KeyError, ValueError) as e:
            self.note("data", f"audit impossible: {type(e).__name__}: {e}")

    def season(self, until=None, max_steps=1500):
        """D'étape en étape jusqu'à l'intersaison suivante (ou au début de la phase `until`)."""
        start, last, steps, t0 = self.state()["year"], None, 0, time.time()
        while steps < max_steps:
            s = self.state()
            if s["phase"] != last:
                self.say(f"[{time.time() - t0:5.0f}s] {self.label()}  ({self.pages} screens, {self.clicks} buttons, {len(self.problems)} problems)")
                over = s["year"] >= start + self.years if not self.fired else self.hired and s["phase"] == "preseason"
                if last is not None and (s["phase"] == until or over):
                    self.crawl()
                    return
                if self.fired and s["year"] != start:
                    self.skipped, start = False, s["year"]
                    self.say(f"  job: {self.job_state()}")
                self.audit()
                self.dialogs()
                self.crawl(poke=not self.quick)
                if self.monkey:
                    self.play_around(self.monkey)
                last = s["phase"]
                if s["phase"] == "season":
                    self.skipped = False
            elif not self.quick and s["phase"] == "season" and steps % 9 == 0:
                self.crawl()
            if s["phase"] == "season":
                g = self.js("async()=>{const w=await (await fetch('/api/week_days')).json();return w.game&&typeof w.game.week==='string'?w.game.week+': '+(w.game.at_home?'vs ':'at ')+w.game.opponent:''}")
                if g and g != self.playoff:
                    self.playoff = g
                    self.say(f"  playoffs, {g}")
                    self.where = f"{self.label()} playoffs"
                    self.crawl()
            if self.fired and s["phase"] == "season_done" and not self.hired and self.job_state()["jobless"] and self.job_state()["offers"]:
                self.take_a_job()                             # renvoyé il y a un an, une saison sans poste : de nouvelles offres
            self.next()
            self.where = self.label()
            if self.p.locator("#main").count():
                self.check()
            steps += 1
        raise Stuck(f"{max_steps} steps without reaching the next offseason")

    def play(self, until=None):
        try:
            self.new_game()
            self.season(until)
            self.finished = True
        except Stuck as e:
            self.finished = False
            self.note("stuck", e)
        except Exception as e:  # noqa: BLE001 - tout échec du robot est rapporté avec son endroit
            self.finished = False
            self.note("robot", f"{type(e).__name__}: {e}")
        trace = [x for x in open(self.log_path, encoding="utf-8", errors="replace").read().split("Traceback (most recent call last):")[1:]]
        for t in trace:
            lines = [x.strip() for x in t.splitlines()]
            ours = [f"{os.path.basename(lines[i].split(chr(34))[1])} {lines[i].split(', ', 1)[1]}: {lines[i + 1]}" for i in range(len(lines) - 1) if lines[i].startswith('File "' + self.root)]
            self.note("traceback", " < ".join(ours[::-1][:4]))
        return self


def run(mode="gm_coach", team="Colts", version="hardcore", until=None, quick=False, root=ROOT, log=print, shot=None, keep=None, live="2d", start="league", scenario=None, fired=False, **more):
    """Joue une partie dans une copie du projet et retourne le robot (problems, refusals, slow, finished)."""
    work = keep or tempfile.mkdtemp(prefix="season_robot_")
    copy_project(work, root)
    r = Robot(work, mode, team, version, quick or fired, log, live, start, scenario, fired, **more)
    try:
        r.play(until)
        if shot:
            r.p.screenshot(path=shot)
    finally:
        r.close()
        if not keep:
            shutil.rmtree(work, ignore_errors=True)
    return r


def report(r):
    out = [f"{MODES[r.mode]} ({r.version}): {'finished' if r.finished else 'STOPPED'}, {r.pages} screens checked, {r.clicks} buttons tried, {len(r.problems)} problem(s)"]
    out += [f"  - [{p['kind']}] {p['where']}: {p['text']}" for p in r.problems]
    return "\n".join(out)


def main():
    a = argparse.ArgumentParser(description="Plays a season in a real browser and lists what breaks.")
    a.add_argument("--mode", choices=list(MODES), default="gm_coach")
    a.add_argument("--all", action="store_true", help="the four modes, one after the other")
    a.add_argument("--team", default="Colts")
    a.add_argument("--version", choices=["hardcore", "light"], default="hardcore")
    a.add_argument("--start", choices=["league", "initial"], default="league", help="initial: empty rosters and a 53-round draft")
    a.add_argument("--scenario", help="start from this scenario (rebuild, qb_out, three_peat, cap_hell, playoff_race, young_qb)")
    a.add_argument("--fired", action="store_true", help="lose every game, get fired, spend a year without a job, then accept an offer")
    a.add_argument("--years", type=int, default=1, help="how many seasons in a row")
    a.add_argument("--monkey", type=int, default=0, help="random clicks at the start of every phase")
    a.add_argument("--size", default="1366x860", help="window size")
    a.add_argument("--live", choices=["2d", "3d"], default="2d", help="how the first game is played")
    a.add_argument("--until", choices=PHASES, help="stop when this phase starts")
    a.add_argument("--quick", action="store_true", help="open the screens without trying their buttons")
    a.add_argument("--root", default=ROOT, help=argparse.SUPPRESS)
    a.add_argument("--keep", help="keep the copy of the project in this folder")
    a.add_argument("--json", help="write the details in this file")
    o = a.parse_args()
    done = []
    for m in (list(MODES) if o.all else [o.mode]):
        print(f"--- {MODES[m]}")
        r = run(m, o.team, o.version, o.until, o.quick, o.root, keep=o.keep, start=o.start, scenario=o.scenario, fired=o.fired, live=o.live, years=o.years, monkey=o.monkey, size=tuple(int(x) for x in o.size.split('x')), shot=(o.json + ".png") if o.json else None)
        done.append({"mode": m, "finished": r.finished, "problems": r.problems, "refusals": r.refusals, "slow": sorted(r.slow, reverse=True)[:40]})
        print(report(r))
    if o.json:
        with open(o.json, "w", encoding="utf-8") as f:
            json.dump(done, f, ensure_ascii=False, indent=1)
    return 1 if any(d["problems"] or not d["finished"] for d in done) else 0


if __name__ == "__main__":
    sys.exit(main())
