"""
Renderer 2D (replay) : une page HTML autonome qui rejoue les actions d'un match joué par le moteur 2D (PlayEvent.trace).
Ne lit que les événements, comme render_text : aucune dépendance au moteur.

    python -m FootballEngine.view2d Patriots Chiefs [graine] [fichier.html]

Les actions résolues par le moteur abstrait (jeux pas encore joués en 2D, coups de pied) apparaissent en texte seulement.
"""
import json
import sys
import zlib
from itertools import accumulate

from FootballEngine.render_text import describe, headline, play_name, setup_text

GROUP_LETTER = {"QB": "Q", "RB": "R", "FB": "R", "WR": "W", "TE": "T", "OL": "O", "DL": "D", "LB": "L", "CB": "C", "S": "S", "K": "K", "P": "K", "LS": "O"}


def _rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)) if len(h) == 6 else (128, 128, 128)


def _close(a, b) -> bool:
    return sum((x - y) ** 2 for x, y in zip(_rgb(a), _rgb(b))) ** 0.5 < 110


def kit_colors(home: str, away: str, colors=None) -> dict:
    """
    Maillot de chaque équipe pour le replay : couleur principale (Teams/team_info.csv) et couleur du numéro ; si les deux couleurs principales
    se ressemblent, l'équipe à l'extérieur joue avec sa couleur secondaire. Couleurs par défaut si l'équipe n'en a pas.
    """
    from FootballEngine import roster
    colors = roster.team_colors() if colors is None else colors
    out = {}
    for team, default in ((home, roster.DEFAULT_COLORS[0]), (away, roster.DEFAULT_COLORS[1])):
        c = colors.get(team, {"primary": default, "secondary": "#ffffff"})
        out[team] = {"fill": c["primary"], "trim": c["secondary"]}
    if _close(out[home]["fill"], out[away]["fill"]):
        out[away] = {"fill": out[away]["trim"], "trim": out[away]["fill"]}
    for k in out.values():                                     # numéro lisible sur le maillot
        r, g, b = _rgb(k["fill"])
        k["text"] = "#111111" if 0.299 * r + 0.587 * g + 0.114 * b > 150 else "#ffffff"
    return out


NUMBERS = {"QB": ((1, 19),), "K": ((1, 19),), "P": ((1, 19),), "RB": ((20, 39), (1, 9)), "FB": ((30, 49),), "WR": ((80, 89), (10, 19), (1, 9)), "TE": ((80, 89), (40, 49)),
           "OL": ((60, 79), (50, 59)), "LS": ((40, 59),), "DL": ((90, 99), (70, 79)), "LB": ((50, 59), (40, 49), (1, 9)), "CB": ((20, 39), (1, 9)), "S": ((20, 49),)}


def jersey_numbers(players) -> dict:
    """
    Numéro de maillot de chaque joueur d'un effectif [(id, poste)] -> {id: numéro}. Le jeu n'en stocke pas : il est tiré de l'identifiant, dans la plage du
    poste, unique dans l'équipe ; un joueur garde donc le sien d'une action, d'un match et d'une saison à l'autre (sauf si un nouveau venu a le même tirage).
    """
    out, used = {}, set()
    for pid, pos in sorted(players, key=lambda x: str(x[0])):
        pool = [n for a, b in NUMBERS.get(pos, ()) for n in range(a, b + 1)] or list(range(1, 100))
        k = zlib.crc32(str(pid).encode()) % len(pool)
        order = pool[k:] + pool[:k] + [n for n in range(1, 100) if n not in pool]
        n = next((x for x in order if x not in used), 0)
        used.add(n)
        out[pid] = n
    return out


def starting_units(teams: dict) -> dict:
    """{équipe: {"O": [...], "D": [...]}} : les onze titulaires de chaque côté (identifiant et groupe), pour le huddle du match en 3D."""
    from FootballEngine import resolve as R, scenes2d
    from FootballEngine.playbook import DEF_PERSONNEL, OFF_PERSONNEL
    out = {}
    with scenes2d._Untouched(*teams.values()):
        for name, t in teams.items():
            off, dfn = R.build_off_unit(t, OFF_PERSONNEL["11"]), R.build_def_unit(t, DEF_PERSONNEL["nickel"])
            out[name] = {side: [{"i": p.id, "g": g} for g, lst in rows for p in lst] for side, rows in (
                ("O", (("O", off.ol), ("Q", [off.qb]), ("R", off.rbs), ("T", off.tes), ("W", off.wrs))),
                ("D", (("D", dfn.dl), ("L", dfn.lb), ("C", dfn.cb), ("S", dfn.s))))}
    return out


def with_numbers(kits: dict) -> dict:
    """Ajoute les numéros de maillot (`num`) aux maillots de `kit_colors`, d'après l'effectif actuel ; rien pour une équipe inconnue."""
    from FootballEngine import roster
    from Game import appearance
    for team, k in kits.items():
        try:
            sheet = roster.load_team(team)
        except (KeyError, ValueError, OSError):
            continue
        ids = [(p.id, p.position) for lst in sheet.players.values() for p in lst]
        k["num"] = jersey_numbers(ids)
        k["look"] = appearance.looks([i for i, _ in ids])
    return kits


def figure(team, player_id, position) -> dict:
    """De quoi dessiner la figurine d'un joueur sur sa fiche : lettre du poste, numéro et maillot à domicile, les mêmes qu'en match. None sans équipe."""
    from FootballEngine import roster
    colors = roster.team_colors().get(team)
    if not colors:
        return None
    r, g, b = _rgb(colors["primary"])
    kit = {"fill": colors["primary"], "trim": colors["secondary"], "text": "#111111" if 0.299 * r + 0.587 * g + 0.114 * b > 150 else "#ffffff"}
    number = with_numbers({team: {}})[team].get("num", {}).get(player_id)
    if number is None:                                         # pas sur la feuille de match (blessé, équipe d'entraînement)
        number = jersey_numbers([(player_id, position)])[player_id]
    from Game import appearance
    return {"group": GROUP_LETTER.get(position, "S"), "number": number, "kit": kit, "look": appearance.looks([player_id]).get(player_id)}


def highlight(ev) -> str:
    """Temps fort du replay : touchdown, perte de balle, sack ou gain de 20 yards et plus ("" sinon)."""
    if ev.type == "kickoff" and "onside" in ev.flags:
        return "onside"
    if ev.type in ("kickoff", "punt") and ev.trace:
        return "td" if ev.touchdown else "turnover" if "return_fumble" in ev.flags else "big" if any(f.startswith("return_") and f[7:].isdigit() and int(f[7:]) >= 25 for f in ev.flags) else ""
    if ev.type == "field_goal" and ev.touchdown:              # bloqué et remonté jusqu'à l'en-but
        return "td"
    if ev.type not in ("run", "pass", "sack", "scramble"):
        return ""
    if ev.touchdown:
        return "td"
    if ev.turnover:
        return "turnover"
    if ev.type == "sack":
        return "sack"
    return "big" if ev.yards >= 20 else ""


def play_view(ev) -> dict:
    """Une action telle que le replay la lit (texte, situation et trace compacte ; trace None si l'action a été résolue sans espace)."""
    s = ev.situation
    item = {"id": ev.play_id, "head": headline(ev) if ev.type not in ("kickoff", "extra_point", "two_point") else "", "text": describe(ev), "detail": setup_text(ev),
            "offense": s.offense, "defense": s.defense, "down": s.down, "dist": s.distance, "yard": s.yard_line,
            "score": ev.score_after, "before": s.score, "clock": s.clock, "type": ev.type, "result": ev.result, "yards": ev.yards, "first": ev.first_down, "q": s.quarter, "tm": ev.timing, "trace": None, "hl": highlight(ev), "tk": ((ev.players or {}).get("tackler") or {}).get("id")}
    foul = next((f[5:] for f in ev.flags or () if f.startswith("foul_")), "delay_of_game" if "delay_of_game" in (ev.flags or ()) else next((f for f in ev.flags or () if f in ("illegal_motion", "false_start")), None))
    if ev.touchdown and (ev.turnover or ev.result == "blocked" or "return_fumble" in (ev.flags or ())):      # marqué par l'équipe qui n'avait pas le ballon
        item["six"] = 1
    if {"fumble_kept", "return_fumble_kept"} & set(ev.flags or ()):                                          # ballon lâché, repris par un coéquipier
        item["kept"] = 1
    if ev.type == "penalty" and foul:
        from FootballEngine import fouls2d
        item["foul"] = {"id": foul, "name": fouls2d.NAMES.get(foul, "Delay of game")}
    if (ev.offense_call or {}).get("audible"):              # jeu changé à la ligne : par le QB (feuille d'audibles) ou par le banc
        info = (ev.offense_call.get("audible_info") or {}).get("offense") or {}
        item["aud"] = "qb" if info.get("result") == "ok" else "coach"
        item["audible"] = f"{play_name(ev.offense_call['audible'])} → {play_name(ev.offense_call.get('play'))}"
    if ev.trace:
        t = ev.trace
        if t.get("teams"):                                  # retour de coup de pied : l'équipe qui reçoit court vers la droite
            item["offense"], item["defense"], item["down"] = t["teams"]["O"], t["teams"]["D"], 0
        item["spot"] = next((int(f[5:]) for f in ev.flags or () if f.startswith("spot_")), None)      # punt : où il s'arrête
        item["let"] = "let_go" in (ev.flags or ())
        item["trace"] = compact_trace(t)
    return item


TRACE_VERSION = 2       # 2 : scènes des actions tirées au sort (`scene`), motion d'avant-snap (`pre`, une image tous les `pre_dt`), marques kick / hold / kneel / block / flag


def compact_trace(t: dict) -> dict:
    more = {"scene": t["scene"]} if t.get("scene") else {}
    if t.get("presnap") and len(t["presnap"]) > 1:
        more.update(pre=t["presnap"], pre_dt=0.3)
    if t.get("duels"):
        more["duels"] = t["duels"]
    return {"v": TRACE_VERSION, **more, "scale": t["scale"], "dt": t["dt"], "los": t["los"], "frames": t["frames"], "ball": t["ball"], "marks": t["marks"],
            "players": [{"t": p["team"], "l": p["label"], "g": GROUP_LETTER.get(p["group"], "?"), "n": p["name"], "i": p.get("id"), **({"s": p["style"]} if p.get("style") else {})} for p in t["players"]]}


def _deltas(rows):
    """Lignes de positions -> colonnes d'écarts d'une image à l'autre : presque que des petits nombres, bien plus faciles à compresser."""
    return [[c[0]] + [b - a for a, b in zip(c, c[1:])] for c in zip(*rows)]


def _undeltas(cols):
    return [list(r) for r in zip(*(list(accumulate(c)) for c in cols))]


def pack(data: dict) -> dict:
    """Replay complet prêt à être enregistré (positions en écarts) ; `unpack` rend exactement l'original."""
    def one(p):
        t = p.get("trace")
        return p if not t else {**p, "trace": {**t, "packed": 1, **{k: _deltas(t[k]) for k in ("frames", "ball", "pre") if t.get(k)}}}
    return {**data, "plays": [one(p) for p in data["plays"]]}


def unpack(data: dict) -> dict:
    """Replay relu du disque ; un replay enregistré avant cette compression est rendu tel quel."""
    for p in data.get("plays", ()):
        t = p.get("trace")
        if t and t.pop("packed", None):
            for k in ("frames", "ball", "pre"):
                if t.get(k):
                    t[k] = _undeltas(t[k])
    return data


def look_view(look: dict, offense: str, defense: str, down: int, dist: int, yard: int) -> dict:
    """Alignement pré-snap (plays2d.presnap_look) au format d'une action du replay (une seule frame)."""
    return {"id": "presnap", "head": "", "text": "Pre-snap alignment", "offense": offense, "defense": defense, "down": down, "dist": dist,
            "yard": yard, "score": None, "q": None, "trace": compact_trace(look)}


def payload(result, colors=None) -> dict:
    """Tout le match pour le replay : actions (hors temps morts et blessures), score final, maillots des deux équipes."""
    plays = [play_view(ev) for ev in result.events if ev.type not in ("timeout", "injury")]
    return {"home": result.home, "away": result.away, "final": result.score, "plays": plays, "kits": with_numbers(kit_colors(result.home, result.away, colors))}


PAGE = r"""<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8"><title>__TITLE__</title>
<style>
body{margin:0;font-family:system-ui,-apple-system,Segoe UI,sans-serif;background:#10161d;color:#e8edf2}
header{display:flex;gap:18px;align-items:center;padding:10px 16px;background:#18212b;flex-wrap:wrap}
header b{font-size:18px} .score{font-variant-numeric:tabular-nums;font-size:18px}
#wrap{padding:10px 16px} canvas{width:100%;max-width:1320px;border-radius:8px;display:block;background:#2f6b33}
.ctrl{display:flex;gap:8px;align-items:center;margin:10px 0;flex-wrap:wrap}
button,select{background:#24303c;color:#e8edf2;border:1px solid #3a4a5a;border-radius:6px;padding:6px 10px;font-size:14px;cursor:pointer}
button:hover{background:#2e3d4c} #head{color:#9fb3c8;font-size:13px} #text{font-size:15px;margin-top:4px;min-height:22px}
#marks{color:#9fb3c8;font-size:12px;margin-top:4px} .leg span{display:inline-block;width:12px;height:12px;border-radius:50%;vertical-align:-2px;margin:0 4px 0 12px}
</style></head><body>
<header><b>__TITLE__</b><span class="score" id="score"></span><span class="leg" id="leg"></span></header>
<div id="wrap">
<div class="ctrl">
<button id="prev">◀ Action</button><button id="play">⏸ Pause</button><button id="next">Action ▶</button><button id="again">↺ Revoir</button>
<select id="speed"><option value="0.5">×0,5</option><option value="1" selected>×1</option><option value="2">×2</option><option value="4">×4</option></select>
<label><input type="checkbox" id="zoom" checked> zoom sur le ballon</label>
<label><input type="checkbox" id="only2d" checked> seulement les actions 2D</label>
<select id="list" style="max-width:520px"></select>
</div>
<canvas id="c" width="1320" height="620"></canvas>
<div id="head"></div><div id="text"></div><div id="marks"></div>
</div>
<script>
const DATA = __DATA__;
const cv = document.getElementById('c'), cx = cv.getContext('2d');
const W = 53.333;
let idx = 0, t = 0, playing = true, last = null;
const plays = DATA.plays;
const kit = team => DATA.kits[team] || {fill:'#888', trim:'#fff', text:'#fff'};
document.getElementById('leg').innerHTML = [DATA.home, DATA.away].map(t => `<span style="background:${kit(t).fill};border:2px solid ${kit(t).trim}"></span>${t}`).join('') + '<span style="background:#f59e0b"></span>ballon';
function visible(){ return plays.map((p,i)=>i).filter(i => !document.getElementById('only2d').checked || plays[i].trace); }
function fillList(){
  const sel = document.getElementById('list'); sel.innerHTML='';
  visible().forEach(i => { const o=document.createElement('option'); o.value=i; o.textContent=(plays[i].head||'')+' — '+plays[i].text.slice(0,70); sel.appendChild(o); });
  sel.value = idx;
}
function go(i){ idx = i; t = 0; playing = true; document.getElementById('play').textContent='⏸ Pause'; document.getElementById('list').value = i; info(); }
function step(d){ const v = visible(); let k = v.indexOf(idx); if (k<0) k = 0; k = Math.max(0, Math.min(v.length-1, k+d)); go(v[k]); }
function info(){
  const p = plays[idx];
  document.getElementById('head').textContent = p.head;
  document.getElementById('text').textContent = p.text + (p.trace ? '' : '  (action résolue par le moteur abstrait : pas de replay)');
  document.getElementById('score').textContent = `${DATA.home} ${p.score[DATA.home]} – ${p.score[DATA.away]} ${DATA.away}`;
  document.getElementById('marks').textContent = p.trace ? p.trace.marks.map(m => `${m.t.toFixed(1)} s ${m.type}`).join(' · ') : '';
}
function view(p, fr){
  // fenêtre en yards : x de -10 à 110 (en-buts compris) ou zoom de 45 yards autour du ballon
  if (!document.getElementById('zoom').checked || !p.trace) return [-10, 120];
  const b = p.trace.ball[fr], sc = p.trace.scale; const bx = b[0]/sc;
  const span = 46; let x0 = Math.min(Math.max(bx - span*0.4, -10), 110 - span);
  return [x0, span];
}
function draw(){
  const p = plays[idx]; const tr = p.trace;
  const fr = tr ? Math.min(tr.frames.length-1, Math.floor(t / tr.dt)) : 0;
  const [x0, span] = view(p, fr);
  const sx = cv.width / span, sy = cv.height / W;
  const X = x => (x - x0) * sx, Y = y => cv.height - y * sy;
  cx.fillStyle = '#2f6b33'; cx.fillRect(0,0,cv.width,cv.height);
  // en-buts
  cx.fillStyle = kit(p.offense).fill; cx.fillRect(X(-10),0,10*sx,cv.height);
  cx.fillStyle = kit(p.defense).fill; cx.fillRect(X(100),0,10*sx,cv.height);
  cx.fillStyle = 'rgba(255,255,255,.85)'; cx.font = `bold ${Math.max(12, 2.2*sx)}px system-ui`; cx.textAlign='center';
  cx.save(); cx.translate(X(-5), cv.height/2); cx.rotate(-Math.PI/2); cx.fillText(p.offense||'', 0, 0); cx.restore();
  cx.save(); cx.translate(X(105), cv.height/2); cx.rotate(Math.PI/2); cx.fillText(p.defense||'', 0, 0); cx.restore();
  // lignes de yards et hash marks
  cx.strokeStyle = 'rgba(255,255,255,.55)'; cx.lineWidth = 1;
  for (let y = 0; y <= 100; y += 5){ cx.beginPath(); cx.moveTo(X(y),0); cx.lineTo(X(y),cv.height); cx.lineWidth = y%10 ? 1 : 2; cx.stroke(); }
  cx.fillStyle = 'rgba(255,255,255,.6)'; cx.font = `${Math.max(10, 1.4*sx)}px system-ui`;
  for (let y = 10; y < 100; y += 10){ const lab = y <= 50 ? y : 100-y; cx.fillText(lab, X(y), Y(12)); cx.fillText(lab, X(y), Y(W-12)+8); }
  for (let y = 1; y < 100; y++){ for (const h of [23.58, 29.75]){ cx.beginPath(); cx.moveTo(X(y), Y(h)); cx.lineTo(X(y), Y(h)+4); cx.stroke(); } }
  // ligne de mêlée et 1er essai
  const los = tr ? tr.los : p.yard;
  cx.strokeStyle = '#60a5fa'; cx.lineWidth = 3; cx.beginPath(); cx.moveTo(X(los),0); cx.lineTo(X(los),cv.height); cx.stroke();
  if (p.dist && p.down){ cx.strokeStyle = '#facc15'; cx.beginPath(); cx.moveTo(X(Math.min(100, los+p.dist)),0); cx.lineTo(X(Math.min(100, los+p.dist)),cv.height); cx.stroke(); }
  if (!tr){ cx.fillStyle='rgba(0,0,0,.55)'; cx.fillRect(0, cv.height/2-30, cv.width, 60); cx.fillStyle='#fff'; cx.font='18px system-ui'; cx.fillText(p.text, cv.width/2, cv.height/2+6); return; }
  const sc = tr.scale, row = tr.frames[fr], r = Math.max(5, Math.min(16, 0.5*sx));
  tr.players.forEach((pl, k) => {
    const x = row[2*k]/sc, y = row[2*k+1]/sc;
    cx.beginPath(); cx.arc(X(x), Y(y), r, 0, 2*Math.PI);
    const kt = kit(pl.t === 'O' ? p.offense : p.defense);
    cx.fillStyle = kt.fill; cx.fill(); cx.strokeStyle = kt.trim; cx.lineWidth = 2; cx.stroke();
    cx.fillStyle = kt.text; cx.font = `bold ${Math.max(9, r*1.1)}px system-ui`; cx.fillText(pl.g, X(x), Y(y) + r*0.38);
    if (sx > 18){ cx.fillStyle = 'rgba(255,255,255,.8)'; cx.font = `${Math.max(9, r*0.8)}px system-ui`; cx.fillText(pl.l, X(x), Y(y) - r - 3); }
  });
  const b = tr.ball[fr]; const bz = b[2]/sc;
  cx.beginPath(); cx.ellipse(X(b[0]/sc), Y(b[1]/sc), r*0.55 + bz*0.6, r*0.38 + bz*0.4, 0, 0, 2*Math.PI); cx.fillStyle = '#f59e0b'; cx.fill();
  cx.fillStyle='rgba(0,0,0,.5)'; cx.fillRect(8,8,90,24); cx.fillStyle='#fff'; cx.font='14px system-ui'; cx.textAlign='left'; cx.fillText(`${(fr*tr.dt).toFixed(1)} s`, 16, 25); cx.textAlign='center';
}
function loop(ts){
  if (last === null) last = ts; const dt = (ts - last)/1000; last = ts;
  const p = plays[idx];
  if (playing){
    t += dt * parseFloat(document.getElementById('speed').value);
    const dur = p.trace ? p.trace.frames.length * p.trace.dt : 2.5;
    if (t > dur + 1.0) step(1);
  }
  draw(); requestAnimationFrame(loop);
}
document.getElementById('prev').onclick = () => step(-1);
document.getElementById('next').onclick = () => step(1);
document.getElementById('again').onclick = () => { t = 0; playing = true; document.getElementById('play').textContent='⏸ Pause'; };
document.getElementById('play').onclick = e => { playing = !playing; e.target.textContent = playing ? '⏸ Pause' : '▶ Lecture'; };
document.getElementById('list').onchange = e => go(parseInt(e.target.value));
document.getElementById('only2d').onchange = () => { fillList(); if (!visible().includes(idx)) step(1); };
document.addEventListener('keydown', e => { if (e.key==='ArrowRight') step(1); if (e.key==='ArrowLeft') step(-1); if (e.key===' '){ e.preventDefault(); document.getElementById('play').click(); } });
idx = visible()[0] || 0; fillList(); info(); requestAnimationFrame(loop);
</script></body></html>
"""


def render_html(result, title: str = "", colors=None) -> str:
    data = json.dumps(payload(result, colors), ensure_ascii=False, separators=(",", ":"))
    title = title or f"{result.away} @ {result.home} — {result.score[result.away]}-{result.score[result.home]}"
    return PAGE.replace("__TITLE__", title).replace("__DATA__", data.replace("</", "<\\/"))


if __name__ == "__main__":
    from FootballEngine import roster
    from FootballEngine.game import simulate_game
    sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:]
    home, away = (a[0] if a else "Patriots"), (a[1] if len(a) > 1 else "Chiefs")
    seed = int(a[2]) if len(a) > 2 else 1
    out = a[3] if len(a) > 3 else f"match2d_{home}_{away}_{seed}.html"
    res = simulate_game(roster.load_team(home), roster.load_team(away), seed=seed, engine="2d")
    with open(out, "w", encoding="utf-8") as f:
        f.write(render_html(res))
    n2d = sum(1 for e in res.events if e.trace)
    print(f"{out} : {res.score} — {n2d} actions played in 2D on {sum(1 for e in res.events if e.type in ('run', 'pass', 'sack'))}")
