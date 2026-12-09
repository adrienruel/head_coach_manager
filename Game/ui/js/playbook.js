/* ---------- Playbook : le book de votre équipe, avec le schéma de chaque jeu (Game/playbook_view.py) ---------- */
const GRP_COLOR={OL:"#8793a6",QB:"#f2b84b",RB:"#3ddc97",WR:"#2f81ff",TE:"#c586ff"};
const ROUTE_COLOR={route:"#fff",run:"#3ddc97",block:"#8793a6"};

/* schéma SVG : x = largeur du terrain (0-53,3), y = profondeur en yards (vers le haut = vers l'en-but adverse) */
function playSvg(d,big){
  const W=53.3, bot=-9, rad=big?1.2:1.05;
  const deepest=Math.max(14,...d.routes.flatMap(r=>r.pts.map(p=>p[1])))+4, top=-deepest;     // le terrain affiché s'arrête un peu après la route la plus profonde
  const sy=y=>deepest-y;                                        // y d'écran : profondeur max affichée moins la profondeur
  const H=deepest-bot, scale=big?8.4:4.6;
  let o=`<svg viewBox="0 0 ${W} ${H}" width="${(W*scale).toFixed(0)}" height="${(H*scale).toFixed(0)}" class="pdiag" xmlns="http://www.w3.org/2000/svg"><defs>
    <marker id="ar${big?"b":"s"}" viewBox="0 0 6 6" refX="5" refY="3" markerUnits="userSpaceOnUse" markerWidth="${big?1.8:2.4}" markerHeight="${big?1.8:2.4}" orient="auto-start-reverse"><path d="M0 0L6 3L0 6z" fill="context-stroke"/></marker></defs>
    <rect width="${W}" height="${H}" rx="2" fill="#0f2a1c"/>`;
  for(let k=-5;k<=deepest;k+=5){const yy=sy(k);if(yy>=0&&yy<=H)o+=`<line x1="0" x2="${W}" y1="${yy}" y2="${yy}" stroke="#ffffff" stroke-opacity="${k===0?0:.07}" stroke-width=".2"/>`}
  o+=`<line x1="0" x2="${W}" y1="${sy(0)}" y2="${sy(0)}" stroke="#2f81ff" stroke-opacity=".75" stroke-width=".35" stroke-dasharray="1.2 .8"/>`;
  for(const r of d.routes){
    const pts=[r.start,...r.pts], col=ROUTE_COLOR[r.kind]||"#fff";
    if(r.kind==="block"){const e=r.pts[0];o+=`<line x1="${r.start[0]}" y1="${sy(r.start[1])}" x2="${e[0]}" y2="${sy(e[1])}" stroke="${col}" stroke-width=".35" stroke-opacity=".7"/>`;
      o+=`<line x1="${e[0]-1}" y1="${sy(e[1])}" x2="${e[0]+1}" y2="${sy(e[1])}" stroke="${col}" stroke-width=".6" stroke-opacity=".8"/>`;continue}
    const path=pts.map((p,i)=>(i?"L":"M")+p[0]+" "+sy(p[1])).join("");
    o+=`<path d="${path}" fill="none" stroke="${col}" stroke-width="${r.kind==="run"?.55:.4}" stroke-linejoin="round" stroke-opacity="${r.kind==="run"?1:.85}" ${r.kind==="run"?"stroke-dasharray=\"1.6 .9\"":""} marker-end="${r.settle?"":`url(#ar${big?"b":"s"})`}"/>`;
    if(r.settle){const e=r.pts[r.pts.length-1];o+=`<line x1="${e[0]-1.2}" y1="${sy(e[1])}" x2="${e[0]+1.2}" y2="${sy(e[1])}" stroke="${col}" stroke-width=".7"/>`}
  }
  for(const p of d.players){
    o+=`<circle cx="${p.x}" cy="${sy(p.y)}" r="${rad}" fill="${GRP_COLOR[p.group]||"#fff"}" stroke="#0a0e14" stroke-width=".3"/>`;
    if(big&&p.group!=="OL")o+=`<text x="${p.x}" y="${sy(p.y)+.55}" font-size="1.45" text-anchor="middle" font-weight="700" fill="#0a0e14">${esc(p.label.replace(/\d/g,""))}</text>`;
  }
  return o+"</svg>";
}

/* aperçu d'un jeu (schéma) dans la feuille d'appels et au choix en match ; le playbook est chargé une fois */
let _pbLoading=false;
function playPreview(id,after){
  if(!cache.playbook){if(!_pbLoading){_pbLoading=true;api("/api/playbook").then(d=>{cache.playbook=d;if(after)after()}).catch(()=>{}).finally(()=>{_pbLoading=false})}return ""}
  const p=cache.playbook.plays.find(x=>x.id===id);
  return p?`<div class="pvw">${playSvg(p.diagram,false)}<div class="muted" style="font-size:12px">${esc(p.label)}${p.base?" · base":""}</div></div>`:"";
}
function masteryClass(m){return m>=75?"good":m>=62?"":"warn"}
async function vPlaybook(){
  const d=await api("/api/playbook"); cache.playbook=d;
  const f=cache.pbFilter||"all";
  const chips=[["all","Tous les jeux"],["base","Base offense"]].map(([k,n])=>`<button class="btn ${f===k?"primary":""}" onclick="cache.pbFilter='${k}';vPlaybook()">${n}</button>`).join(" ");
  const sec=d.categories.map(c=>{
    const ps=d.plays.filter(p=>p.category===c.id&&(f==="all"||p.base));
    if(!ps.length)return "";
    return `<h3 class="pbh">${esc(c.label)} <span class="muted">${ps.length}</span></h3><div class="pbgrid">`+ps.map(p=>
      `<div class="pbcard" onclick="showPlay('${p.id}')">${playSvg(p.diagram,false)}<div class="pbt"><b>${esc(p.label)}</b>${p.base?` <span class="chip" style="font-size:10px">BASE</span>`:""}${p.signature?` <span class="chip" style="font-size:10px" title="Jeu signature du schéma : travaillé toute la semaine, petit bonus d'exécution">SIGNATURE</span>`:""}</div>
       <div class="bar" title="Maîtrise moyenne de l'attaque : ${p.mastery}"><span class="l" style="width:auto;margin-right:4px">Maîtrise</span><div class="t"><i style="width:${Math.max(0,Math.min(100,p.mastery))}%"></i></div><b class="${masteryClass(p.mastery)}" style="font-size:12px;width:30px;text-align:right">${Math.round(p.mastery)}</b></div></div>`).join("")+`</div>`}).join("");
  $("#main").innerHTML=`<div class="card"><div class="row"><h2 style="margin:0">Playbook — ${esc(d.team)}</h2><span class="muted">${d.scheme?esc(d.scheme)+" · ":""}${d.plays.length} jeux · cliquez sur un jeu pour le détail</span><span style="margin-left:auto">${chips}</span></div>
    <p class="muted" style="margin:8px 0 0;font-size:12px"><span class="lg" style="background:${GRP_COLOR.QB}"></span>QB <span class="lg" style="background:${GRP_COLOR.RB}"></span>RB <span class="lg" style="background:${GRP_COLOR.WR}"></span>WR <span class="lg" style="background:${GRP_COLOR.TE}"></span>TE <span class="lg" style="background:${GRP_COLOR.OL}"></span>OL · ligne blanche = route, pointillé vert = course, trait gris = blocage. La maîtrise est la moyenne de vos joueurs offensifs (elle s'améliore au training camp et à l'entraînement).</p></div>
    <div class="card"><h3 style="margin:0 0 6px">Formations <span class="muted">${d.formations.length}</span></h3><table><tbody>${d.formations.map(f=>`<tr><td><b>${esc(f.label)}</b></td><td class="muted">${esc(f.note)}</td></tr>`).join("")}</tbody></table></div>${sec}`;
}
function showPlay(id){
  const p=(cache.playbook||{plays:[]}).plays.find(x=>x.id===id); if(!p)return;
  const info=Object.entries(p.info||{}).map(([k,v])=>`<tr><td class="muted">${esc(k)}</td><td>${esc(v)}</td></tr>`).join("");
  const cov=p.covers&&Object.keys(p.covers).length?`<h3 style="margin:12px 0 4px;font-size:13px">Adéquation face aux couvertures</h3><div class="row" style="gap:6px">`+Object.entries(p.covers).map(([k,v])=>`<span class="nd ${v>=4?"filled":v<=-3?"heavy":""}" title="Points d'avantage pour l'attaque">${esc(k)} <b>${v>0?"+":""}${v}</b></span>`).join("")+`</div>`:"";
  $("#modalBox").innerHTML=`<div class="row" style="justify-content:space-between"><h2 style="margin:0;font-size:16px">${esc(p.label)}${p.base?` <span class="chip">base offense</span>`:""}</h2><button class="btn" onclick="closeModal()">Fermer</button></div>
    <div class="row" style="align-items:flex-start;margin-top:10px;gap:16px;flex-wrap:nowrap"><div>${playSvg(p.diagram,true)}</div><div style="min-width:180px">
    <table><tbody><tr><td class="muted">Formation</td><td>${esc(p.diagram.personnel)} · ${esc(p.diagram.formation_label)}</td></tr>${info}<tr><td class="muted">Maîtrise</td><td class="${masteryClass(p.mastery)}"><b>${p.mastery}</b> / 100</td></tr></tbody></table>
    ${p.note?`<p style="margin:10px 0 0">${esc(p.note)}</p>`:""}${cov}</div></div>`;
  $("#modal").style.display="flex";
}
