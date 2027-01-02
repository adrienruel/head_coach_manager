/* ---------- Playbook : le book de votre équipe, avec le schéma de chaque jeu (Game/playbook_view.py) ---------- */
const GRP_COLOR={OL:"#8793a6",QB:"#f2b84b",RB:"#3ddc97",FB:"#3ddc97",WR:"#2f81ff",TE:"#c586ff",DL:"#ff5c5c",LB:"#ff9f43",CB:"#18c5d9",S:"#e8e8ff"};
const ROUTE_COLOR={route:"#fff",run:"#3ddc97",block:"#8793a6",pull:"#c58bff",kick:"#ffb84d",lead:"#7fe3ff",read:"#ff5c5c",qb:"#f2b84b",rush:"#ff5c5c",man:"#18c5d9",zone:"#e8e8ff",motion:"#ff9d5c",shift:"#9fb4ff"};

/* première et deuxième lecture du QB : couleur de la route et numéro à son bout */
const READ_COLOR={1:"#ffe93b",2:"#35d0ff"};
const readBadge=(n,x,y,r=1.25)=>`<g class="rdb"><circle cx="${x}" cy="${y}" r="${r}" fill="${READ_COLOR[n]}" stroke="#0a0e14" stroke-width=".25"/><text x="${x}" y="${y+r*.42}" font-size="${r*1.3}" text-anchor="middle" font-weight="800" fill="#0a0e14">${n}</text></g>`;
const readLegend=()=>`<span class="lg" style="background:${READ_COLOR[1]}"></span>1 = QB's first read <span class="lg" style="background:${READ_COLOR[2]}"></span>2 = second read`;

/* schéma SVG : x = largeur du terrain (0-53,3), y = profondeur en yards (vers le haut = vers l'en-but adverse) */
function playSvg(d,big){
  const W=53.3, bot=-9, rad=big?1.2:1.05;
  const deepest=Math.max(14,...d.routes.flatMap(r=>[...r.pts,...(r.options||[]).flatMap(b=>b.pts)].map(p=>p[1])))+4, top=-deepest;     // le terrain affiché s'arrête un peu après la route la plus profonde
  const sy=y=>deepest-y;                                        // y d'écran : profondeur max affichée moins la profondeur
  const H=deepest-bot, scale=big?8.4:4.6;
  let o=`<svg viewBox="0 0 ${W} ${H}" width="${(W*scale).toFixed(0)}" height="${(H*scale).toFixed(0)}" class="pdiag" xmlns="http://www.w3.org/2000/svg"><defs>
    <marker id="ar${big?"b":"s"}" viewBox="0 0 6 6" refX="5" refY="3" markerUnits="userSpaceOnUse" markerWidth="${big?1.8:2.4}" markerHeight="${big?1.8:2.4}" orient="auto-start-reverse"><path d="M0 0L6 3L0 6z" fill="context-stroke"/></marker></defs>
    <rect width="${W}" height="${H}" rx="2" fill="#0f2a1c"/>`;
  for(let k=-5;k<=deepest;k+=5){const yy=sy(k);if(yy>=0&&yy<=H)o+=`<line x1="0" x2="${W}" y1="${yy}" y2="${yy}" stroke="#ffffff" stroke-opacity="${k===0?0:.07}" stroke-width=".2"/>`}
  o+=`<line x1="0" x2="${W}" y1="${sy(0)}" y2="${sy(0)}" stroke="#2f81ff" stroke-opacity=".75" stroke-width=".35" stroke-dasharray="1.2 .8"/>`;
  const isDef=d.front!==undefined;                              /* defensive diagram: the offense is drawn dimmed for context */
  for(const r of d.routes){
    const pts=[r.start,...r.pts], col=READ_COLOR[r.read]||ROUTE_COLOR[r.kind]||"#fff";
    if(r.kind==="man"){const e=r.pts[0];o+=`<line x1="${r.start[0]}" y1="${sy(r.start[1])}" x2="${e[0]}" y2="${sy(e[1])}" stroke="${col}" stroke-width=".35" stroke-dasharray="1 .7" stroke-opacity=".9"/>`;continue}
    if(r.kind==="read"){const e=r.pts[0];o+=`<circle cx="${e[0]}" cy="${sy(e[1])}" r="1.3" fill="none" stroke="${col}" stroke-width=".35" stroke-dasharray=".8 .5"/>`+(big?`<text x="${e[0]}" y="${sy(e[1])+.5}" font-size="1.4" text-anchor="middle" font-weight="700" fill="${col}">R</text>`:"");continue}     /* le défenseur que le QB lit */
    if(r.kind==="zone"){const e=r.pts[0];o+=`<ellipse cx="${e[0]}" cy="${sy(e[1])}" rx="${r.deep?9:5}" ry="${r.deep?4.2:3.2}" fill="${col}" fill-opacity=".10" stroke="${col}" stroke-opacity=".55" stroke-width=".25" stroke-dasharray="1.2 .8"/>`;
      o+=`<line x1="${r.start[0]}" y1="${sy(r.start[1])}" x2="${e[0]}" y2="${sy(e[1])}" stroke="${col}" stroke-width=".25" stroke-opacity=".5"/>`;continue}
    if(r.kind==="block"&&r.pts.length===1){const e=r.pts[0];o+=`<line x1="${r.start[0]}" y1="${sy(r.start[1])}" x2="${e[0]}" y2="${sy(e[1])}" stroke="${col}" stroke-width=".35" stroke-opacity=".7"/>`;
      o+=`<line x1="${e[0]-1}" y1="${sy(e[1])}" x2="${e[0]+1}" y2="${sy(e[1])}" stroke="${col}" stroke-width=".6" stroke-opacity=".8"/>`;continue}
    const path=pts.map((p,i)=>(i?"L":"M")+p[0]+" "+sy(p[1])).join("");
    o+=`<path d="${path}" fill="none" stroke="${col}" stroke-width="${r.read||["run","pull","kick","lead"].includes(r.kind)?.6:.4}" stroke-linejoin="round" stroke-opacity="${r.read||r.kind==="run"?1:r.kind==="route"?.7:.85}" ${r.kind==="run"?"stroke-dasharray=\"1.6 .9\"":r.kind==="motion"||r.kind==="shift"?"stroke-dasharray=\".9 .7\"":""} marker-end="${r.settle||(r.options||[]).length?"":`url(#ar${big?"b":"s"})`}"/>`;
    /* route à lecture : les suites possibles, en pointillés, depuis l'endroit où il lit son défenseur */
    for(const b of r.options||[]){const a=r.pts[r.pts.length-1],e=b.pts[b.pts.length-1];o+=`<path d="M${a[0]} ${sy(a[1])}${b.pts.map(p=>"L"+p[0]+" "+sy(p[1])).join("")}" fill="none" stroke="${col}" stroke-width=".35" stroke-linejoin="round" stroke-opacity=".8" stroke-dasharray=".8 .6" marker-end="${b.settle?"":`url(#ar${big?"b":"s"})`}"/>`+(b.settle?`<line x1="${e[0]-.9}" y1="${sy(e[1])}" x2="${e[0]+.9}" y2="${sy(e[1])}" stroke="${col}" stroke-width=".5" stroke-opacity=".8"/>`:"")}
    if(r.settle){const e=r.pts[r.pts.length-1];o+=`<line x1="${e[0]-1.2}" y1="${sy(e[1])}" x2="${e[0]+1.2}" y2="${sy(e[1])}" stroke="${col}" stroke-width=".7"/>`}
  }
  for(const p of d.players){
    const dim=isDef&&["OL","QB","RB","WR","TE"].includes(p.group);
    o+=`<circle cx="${p.x}" cy="${sy(p.y)}" r="${rad}" fill="${GRP_COLOR[p.group]||"#fff"}" fill-opacity="${dim?.35:1}" stroke="#0a0e14" stroke-width=".3"/>`;
    if(big&&(p.group!=="OL"||(d.who||[]).length)&&!dim)o+=`<text x="${p.x}" y="${sy(p.y)+.55}" font-size="${p.group==="OL"?1.1:1.45}" text-anchor="middle" font-weight="700" fill="#0a0e14">${esc(p.label.replace(/\d/g,""))}</text>`;
  }
  for(const r of d.routes)if(r.read){const b=(r.options||[])[0],e=r.pts[r.pts.length-1]||r.start,q=big?1.25:1.7;       /* le numéro juste au-dessus du bout de la route, à l'intérieur du terrain */
    o+=readBadge(r.read,Math.max(q,Math.min(W-q,e[0]+(b||r.settle?0:e[0]>W-4?-2.2:e[0]<4?2.2:0))),Math.max(q,sy(e[1])-(big?2:2.4)),q)}
  return o+"</svg>";
}

/* légende d'un schéma de course : seulement ce qui y est dessiné */
const RUN_LEGEND=[["run","Ball carrier"],["pull","Puller, through the hole"],["kick","Kick-out block"],["lead","Lead block"],["read","Defender read by the QB, unblocked"],["block","Block"]];
function runLegend(d){const on=new Set(d.routes.map(r=>r.kind));if(d.routes.some(r=>r.read))return `<div class="muted fs12">${readLegend()}${new Set(d.routes.filter(r=>r.read).map(r=>r.read)).size<d.routes.filter(r=>r.read).length?". Same number twice: he starts with the better matchup":""}</div>`;return on.has("run")?`<div class="muted fs12">${RUN_LEGEND.filter(([k])=>on.has(k)).map(([k,n])=>`<span style="white-space:nowrap;margin-right:10px"><span style="color:${ROUTE_COLOR[k]}">━</span> ${n}</span>`).join("")}</div>${(d.who||[]).length?`<table class="infotab" style="margin-top:8px"><tbody>${d.who.map(([w,t])=>`<tr><td><b>${esc(w)}</b></td><td>${esc(t)}</td></tr>`).join("")}</tbody></table>`:""}`:""}
/* aperçu d'un jeu (schéma) dans la feuille d'appels et au choix en match ; le playbook est chargé une fois */
let _pbLoading=false;
function playPreview(id,after){
  if(!cache.playbook){if(!_pbLoading){_pbLoading=true;api("/api/playbook").then(d=>{cache.playbook=d;if(after)after()}).catch(()=>{}).finally(()=>{_pbLoading=false})}return ""}
  const p=cache.playbook.plays.find(x=>x.id===id);
  return p?`<div class="pvw">${playSvg(p.diagram,false)}<div class="muted fs12">${esc(p.label)}${p.base?" · base":""}</div></div>`:"";
}
function masteryClass(m){return m>=75?"good":m>=62?"":"warn"}
/* carte d'un jeu ; `badge` : texte facultatif à côté du nom (points d'avantage, formation d'origine...) */
function pbCard(p,badge){
  return `<div class="pbcard" onclick="showPlay('${p.id}')">${playSvg(p.diagram,false)}<div class="pbt"><b>${esc(p.label)}</b>${p.base?` <span class="chip fs10">BASE</span>`:""}${p.signature?` <span class="chip fs10" title="Scheme signature play: worked all week, small execution bonus">SIGNATURE</span>`:""}${badge?` <span class="chip fs10">${badge}</span>`:""}</div>
   <div class="bar mst" title="Average mastery of your offense"><span class="l" style="width:auto;margin-right:4px">Mastery</span>${lvBar(p.mastery,"know")}</div></div>`;
}
function pbSection(title,note,count,cards){
  return cards.length?{title,note,count,cards}:null;
}
/* groupes -> barre d'onglets + contenu du groupe actif (un seul groupe affiché à la fois) ; `key` mémorise l'onglet choisi */
function pbTabs(key,groups){
  groups=groups.filter(Boolean);
  if(!groups.length)return `<p class="muted">No play to show.</p>`;
  cache.pbTab=cache.pbTab||{};
  let i=groups.findIndex(g=>g.title===cache.pbTab[key]); if(i<0)i=0;
  const g=groups[i];
  const bar=groups.map((x,j)=>`<button class="pbtab ${j===i?"on":""}" data-k="${esc(key)}" data-t="${esc(x.title)}" onclick="pbPickTab(this)">${esc(x.title)} <span>${x.count}</span></button>`).join("");
  return `<div class="pbtabs">${bar}</div>${g.note?`<p class="muted" style="margin:0 0 8px;font-size:12px">${esc(g.note)}</p>`:""}<div class="pbgrid">${g.cards.join("")}</div>`;
}
function pbPickTab(b){(cache.pbTab=cache.pbTab||{})[b.dataset.k]=b.dataset.t;
  if(cache.pbRender)cache.pbRender(); else vPlaybook()}
const PB_VIEWS=[["type","By type"],["formation","By formation"],["concept","By concept"],["defense","Against a beaten defense"],["motion","Motions"],["audibles","Audibles"],["nohuddle","No huddle"]];
function pbMotions(d){
  const m=d.motions;if(!m||!m.items.length)return `<p class="muted">No motions in this playbook.</p>`;
  const bar=v=>`<span class="muted" style="display:inline-block;width:80px;height:6px;background:rgba(128,128,128,.25);border-radius:3px;vertical-align:middle"><span style="display:block;height:6px;width:${Math.max(0,Math.min(100,v))}%;background:#4a90d9;border-radius:3px"></span></span> ${Math.round(v)}`;
  const rows=m.items.map(x=>`<tr><td><b>${esc(x.label)}</b>${x.in_scheme?` <span class="muted" title="Part of the coordinator's vocabulary: the staff calls it and practices it every week.">★</span>`:""}<div class="muted" style="font-size:12px;max-width:420px">${esc(x.text)}</div></td>
    <td>${esc(x.mover)}</td><td>${x.plays.map(esc).join(" · ")}</td><td>${bar(x.reveal*100)}</td><td class="mst">${bar(x.mastery)}</td></tr>`).join("");
  return `<p class="muted" style="margin:0 0 8px;font-size:12px">${m.scheme?`${esc(m.scheme)} calls a motion on about ${Math.round(m.rate*100)}% of its plays. `:""}A motion shows man or zone before the snap (clarity below).<span class="mst"> It helps when the player knows it; the shared timing skill of your receivers, tight ends and backs is <b>${Math.round(m.timing)}</b>. A motion that is not known arrives late and can draw a flag (false start, illegal motion).</span></p>
    <div class="ox"><table><thead><tr><th>Motion</th><th>Player</th><th>On</th><th>Clarity of the read</th><th class="mst">Your mastery</th></tr></thead><tbody>${rows}</tbody></table></div>`;
}
const PB_TRIG={man:"Defense plays man",zone:"Defense plays zone",blitz:"Blitz seen",run:"Run look",pass:"Pass look"};
async function pbSave(body,msg){try{Object.assign(cache.playbook,await api("/api/team_settings",body));toast(msg||"Saved");vPlaybookDraw()}catch(e){toast(e.message,true)}}
function pbAudSheet(){const a=cache.playbook.audibles;return {offense:a.offense.map(r=>({trigger:r.trigger,kind:r.kind,play:r.play})),defense:a.defense.map(r=>({trigger:r.trigger,coverage:r.coverage}))}}
function pbAudDel(side,i){const s=pbAudSheet();s[side].splice(i,1);pbSave({audible_sheet:s})}
function pbAudAdd(side){
  const a=cache.playbook.audibles,s=pbAudSheet(),g=id=>document.getElementById(id).value;
  if(s[side].length>=a.max[side]){toast(`At most ${a.max[side]} audibles on this side`,true);return}
  if(side==="offense"){const [kind,play]=g("aud_play").split(":");s.offense.push({trigger:g("aud_trig"),kind,play})}
  else s.defense.push({trigger:g("aud_dtrig"),coverage:g("aud_cov")});
  pbSave({audible_sheet:s})
}
function pbAudibles(d){
  const a=d.audibles;if(!a)return `<p class="muted">Audibles unavailable.</p>`;
  const who={coordinator:"Coordinator",hc:"Head coach",gm:"GM"};
  const opts=a.callers.map(c=>`<option value="${c}" ${a.by===c?"selected":""}>${who[c]||c}</option>`).join("");
  const off=a.offense.map((r,i)=>`<tr><td>${esc(a.triggers[r.trigger]||r.trigger)}</td><td>${esc(r.label)}</td><td class="mst">${lv(r.mastery,"know")}</td><td><button class="btn" onclick="pbAudDel('offense',${i})">Remove</button></td></tr>`).join("")||`<tr><td colspan="4" class="muted">No offensive audible.</td></tr>`;
  const dfn=a.defense.map((r,i)=>`<tr><td>${esc(a.triggers[r.trigger]||r.trigger)}</td><td>${esc(r.label)}</td><td><button class="btn" onclick="pbAudDel('defense',${i})">Remove</button></td></tr>`).join("")||`<tr><td colspan="3" class="muted">No defensive audible.</td></tr>`;
  const plays=[...a.pass.map(p=>`<option value="pass:${p.id}">${esc(p.label)}</option>`),...a.run.map(p=>`<option value="run:${p.id}">${esc(p.label)}</option>`)].join("");
  const trig=ks=>ks.map(k=>`<option value="${k}">${esc(a.triggers[k])}</option>`).join("");
  return `<p class="muted" style="margin:0 0 8px;font-size:12px">The sheet is set before the game. At the line the QB reads the defense (his awareness), must remember the audible, then the players run the new play<span class="mst"> with their own mastery of it</span>. ${a.qb?`Your QB: ${esc(a.qb.name)}, awareness ${a.qb.awareness}.`:""} Slots: ${a.slots.offense} offense / ${a.slots.defense} defense (limited by the caller's quality ${a.quality}). No defensive audibles in no huddle.</p>
    <div class="row" style="gap:8px;margin-bottom:8px"><b>Called by</b><select onchange="pbSave({audible_by:this.value})">${opts}</select>
      <span class="muted">${a.forced?"Sheet set by you":"Sheet built by the staff"}.</span>${a.forced||a.forced_by?`<button class="btn" onclick="pbSave({reset:['audible_sheet','audible_by']},'Back to the staff choice')">Back to the staff choice</button>`:""}</div>
    <h3 style="margin:8px 0 4px;font-size:13px">Offense</h3><div class="ox"><table><thead><tr><th>When</th><th>Switch to</th><th class="mst">Squad mastery</th><th></th></tr></thead><tbody>${off}</tbody></table></div>
    <div class="row" style="gap:6px;margin:6px 0"><select id="aud_trig">${trig(["man","zone","blitz"])}</select><select id="aud_play">${plays}</select><button class="btn" onclick="pbAudAdd('offense')">Add</button></div>
    <h3 style="margin:8px 0 4px;font-size:13px">Defense</h3><table><thead><tr><th>When</th><th>Switch to</th><th></th></tr></thead><tbody>${dfn}</tbody></table>
    <div class="row" style="gap:6px;margin:6px 0"><select id="aud_dtrig">${trig(["run","pass"])}</select><select id="aud_cov">${a.coverages.map(c=>`<option value="${c.id}">${esc(c.label)}</option>`).join("")}</select><button class="btn" onclick="pbAudAdd('defense')">Add</button></div>`;
}
function pbNhSet(ids){pbSave({nh_package:ids})}
function pbNhRemove(id){pbNhSet(cache.playbook.no_huddle.package.filter(p=>p.id!==id).map(p=>p.id))}
function pbNhAdd(){const v=document.getElementById("nh_add").value;if(!v)return;const nh=cache.playbook.no_huddle;
  const ids=nh.package.map(p=>p.id);if(ids.includes(v))return;pbNhSet([...ids,v])}
function pbNoHuddle(d){
  const n=d.no_huddle;if(!n)return `<p class="muted">No huddle unavailable.</p>`;
  const bar=v=>`<span style="display:inline-block;width:80px;height:6px;background:rgba(128,128,128,.25);border-radius:3px;vertical-align:middle"><span style="display:block;height:6px;width:${Math.max(0,Math.min(100,v))}%;background:#4a90d9;border-radius:3px"></span></span> ${Math.round(v)}`;
  const rows=n.package.map(p=>`<tr><td><b>${esc(p.label)}</b> <span class="muted">${p.kind}${p.basic?" · basic":""}</span></td><td class="mst">${bar(p.nh)}</td><td class="mst">${bar(p.play)}</td><td>${p.basic?"":`<button class="btn" onclick="pbNhRemove('${p.id}')">Remove</button>`}</td></tr>`).join("");
  const have=new Set(n.package.map(p=>p.id));
  const cand=n.candidates.filter(c=>!have.has(c.id)).map(c=>`<option value="${c.id}">${esc(c.label)} (${c.kind})</option>`).join("");
  return `<p class="muted" style="margin:0 0 8px;font-size:12px">In no huddle the offense calls only from a limited package (about ${n.size} plays beyond the basics, at most ${n.max})<span class="mst">, practiced in the weekly no-huddle slot. Outside the package players run a play much less well</span>. ${n.forced?"Package chosen by you.":"Package built by the offensive coordinator."}</p>
    <div class="ox"><table><thead><tr><th>Play</th><th class="mst">No-huddle mastery</th><th class="mst">Normal mastery</th><th></th></tr></thead><tbody>${rows}</tbody></table></div>
    <div class="row" style="gap:6px;margin-top:6px"><select id="nh_add">${cand}</select><button class="btn" onclick="pbNhAdd()">Add</button>${n.forced?`<button class="btn" onclick="pbSave({reset:['nh_package']},'Back to the coordinator package')">Back to the coordinator package</button>`:""}</div>`;
}
function pbSections(d,view,keep){
  if(view==="motion")return pbMotions(d);
  if(view==="audibles")return pbAudibles(d);
  if(view==="nohuddle")return pbNoHuddle(d);
  const byId=Object.fromEntries(d.plays.map(p=>[p.id,p]));
  const shown=ids=>ids.map(i=>byId[i]).filter(p=>p&&keep(p));
  if(view==="formation"){
    const snapLab=Object.fromEntries((d.snaps||[]).map(x=>[x.id,x.label.toLowerCase()]));
    return pbTabs(view,d.formations.map(f=>{const ps=shown(f.plays);
      const snaps=[...new Set(f.snaps)].map(x=>snapLab[x]||x).join(" · ");
      return pbSection(f.label,`${f.note} Snap: ${snaps}.`,ps.length,ps.map(p=>pbCard(p,(p.formation_snaps[f.id]||[]).map(x=>snapLab[x]||x).join(" / ")+(p.home_formation===f.id?" · scheme":""))))}))}
  if(view==="concept")return pbTabs(view,d.concepts.map(c=>{const ps=shown(c.plays);
    return pbSection(c.label,c.note,ps.length,ps.map(p=>pbCard(p,"")))}));
  if(view==="defense")return pbTabs(view,["coverage","pressure","package"].flatMap(g=>d.defenses.filter(x=>x.group===g)).map(x=>{const ps=shown(x.plays);
    const note=x.group==="coverage"?"Plays that exploit this coverage (advantage points to the right of the name).":x.group==="pressure"?"Plays that punish the blitz.":"Runs that work against this defensive personnel.";
    return pbSection(x.label,note,ps.length,ps.map(p=>pbCard(p,`+${p.fits[x.id]}`)))}));
  return pbTabs(view,d.categories.map(c=>{const ps=d.plays.filter(p=>p.category===c.id&&keep(p));return pbSection(c.label,"",ps.length,ps.map(p=>pbCard(p,"")))}));
}
async function vPlaybook(){
  if(noRoster("Playbook"))return;
  const d=await api("/api/playbook"); cache.playbook=d; cache.pbRender=vPlaybookDraw;
  try{cache.defPlaybook=await api("/api/defense_playbook")}catch(e){cache.defPlaybook=null}
  vPlaybookDraw();
}
/* ---------- defensive playbook: fronts -> coverages / blitzes, with the mastery of your defenders (Game/playbook_view.defense_team_view) ---------- */
function dfBar(x){
  return `<div class="bar mst" title="Average mastery of your defenders"><span class="l" style="width:auto;margin-right:4px">Mastery</span>${lvBar(x.mastery,"know")}</div>`;
}
function dfChips(list,tag){
  return list.map(x=>`<span class="chip" style="font-size:11px" ${modOff("playbook_learning")?"":`title="Mastery: ${lvT(x.mastery,"know")}${x.base?" · base defense":""}"`}>${esc(x.name)} <b class="mst ${masteryClass(x.mastery)}">${lvT(x.mastery,"know")}</b> <span class="muted">${Math.round((x.weight||0)*100)}%</span></span>`).join(" ");
}
function showDefKey(key){
  const d=cache.defPlaybook; if(!d)return;
  const x=[...d.fronts,...d.coverages,...d.blitzes].find(i=>i.key===key); if(!x)return;
  const dg=x.diagram, info=[["Package",dg.personnel],["Drawn against",dg.against],["Front",dg.front_name],["Coverage",dg.coverage_name],["Pressure",dg.blitz==="none"?"none":dg.blitz_name]].map(([k,v])=>`<tr><td class="muted">${k}</td><td>${esc(v)}</td></tr>`).join("");
  $("#modalBox").innerHTML=`<div class="row jsb"><h2 class="m0 fs16">${esc(x.name)}${x.base?` <span class="chip">base defense</span>`:""}</h2><button class="btn" onclick="closeModal()">Close</button></div>
    <div class="row" style="align-items:flex-start;margin-top:10px;gap:16px;flex-wrap:nowrap"><div>${playSvg(dg,true)}</div><div style="min-width:200px"><table class="infotab"><tbody>${info}<tr class="mst"><td class="muted">Mastery</td><td>${lv(x.mastery,"know")}</td></tr></tbody></table>
    ${x.note?`<p style="margin:10px 0 0">${esc(x.note)}</p>`:""}
    <p class="muted" style="margin:10px 0 0;font-size:12px"><span class="lg" style="background:${GRP_COLOR.DL}"></span>DL <span class="lg" style="background:${GRP_COLOR.LB}"></span>LB <span class="lg" style="background:${GRP_COLOR.CB}"></span>CB <span class="lg" style="background:${GRP_COLOR.S}"></span>S · red arrow = pass rush, dashed line = man coverage, circle = zone landmark. The offense (dimmed) is only there for context.</p></div></div>`;
  $("#modal").style.display="flex";
}
function dfCard(f){
  return `<div class="pbcard" style="cursor:pointer" onclick="showDefKey('${f.key}')">${playSvg(f.diagram,false)}<div class="pbt"><b>${esc(f.name)}</b>${f.base?` <span class="chip fs10">BASE</span>`:""} <span class="chip fs10">${esc(f.personnel.join(" / "))}</span></div>
    <p class="muted" style="margin:4px 0;font-size:12px">${esc(f.note||"")}</p>${dfBar(f)}
    <div style="margin-top:6px;font-size:12px"><span class="muted">Coverages</span><div class="row" style="gap:4px;flex-wrap:wrap">${dfChips(f.coverages)}</div></div>
    <div style="margin-top:6px;font-size:12px"><span class="muted">Pressure</span><div class="row" style="gap:4px;flex-wrap:wrap">${dfChips(f.blitzes)}</div></div></div>`;
}
function dfSimple(x){
  return `<div class="pbcard" style="cursor:pointer" onclick="showDefKey('${x.key}')">${playSvg(x.diagram,false)}<div class="pbt"><b>${esc(x.name)}</b>${x.base?` <span class="chip fs10">BASE</span>`:""}${x.signature?` <span class="chip fs10" title="Scheme signature coverage">SIGNATURE</span>`:""}${x.in_playbook?"":` <span class="chip fs10" title="Not in your coordinator's playbook">OFF-BOOK</span>`}</div>${dfBar(x)}</div>`;
}
function defenseSections(d){
  const keep=cache.pbFilter==="base"?(x=>x.base):(()=>true);
  return pbTabs("defense_side",[
    pbSection("Fronts","Alignments of the defensive line and linebackers; each front pairs with its own coverages and blitzes.",d.fronts.filter(keep).length,d.fronts.filter(keep).map(dfCard)),
    pbSection("Coverages",modOff("playbook_learning")?"Pass coverages.":"Pass coverages: mastery is the average of your defenders.",d.coverages.filter(keep).length,d.coverages.filter(keep).map(dfSimple)),
    pbSection("Blitzes","Pressure packages.",d.blitzes.filter(keep).length,d.blitzes.filter(keep).map(dfSimple))]);
}
/* ---------- shared assignments (Game/playbook_view.assignments_view): learned once, reused by every play that contains them ---------- */
function assignmentsCard(a,side){
  if(!a||modOff("playbook_learning"))return "";
  const s=a.staff, who=c=>`${esc(c.name)} <span class="muted">(teaching ${c.teaching==null?"—":c.teaching})</span>`;
  const pos=a.position, grpName=pos==="OL"?"offensive linemen":"defensive linemen";
  const kinds=pos==="OL"?[["block","Run blocking schemes"],["pro","Pass protections"]]:[["dl","Line tasks"]];
  const bar=i=>`<div class="bar" title="${i.plays} ${side==="offense"?"plays":"calls"} use this assignment"><span class="l" style="width:190px">${esc(i.label)}</span>${lvBar(i.mastery,"know")}<span class="muted" style="width:70px;text-align:right;font-size:11px">${i.plays} ${side==="offense"?"plays":"calls"}</span></div>`;
  return `<div class="card"><div class="row"><h3 class="m0">Assignments — ${pos}</h3><span class="muted">${a.players} ${grpName} · average mastery</span></div>
    <p class="muted" style="margin:6px 0 8px;font-size:12px">What your ${grpName} can do in <b>any</b> play: they learn it once and it carries over to every play that uses it. A play's mastery for them is ${Math.round(a.weight*100)}% their assignments and ${100-Math.round(a.weight*100)}% the play itself.
      A play is learned with the ${side==="offense"?"offensive":"defensive"} coordinator's teaching (×${s.plays_factor}); an assignment with the coordinator <i>and</i> the ${pos} coach (×${s.factor}).</p>
    <div class="row" style="gap:18px;font-size:12px;margin-bottom:6px"><span><span class="muted">${s.coordinator.role}</span> ${who(s.coordinator)}</span><span><span class="muted">${s.position_coach.role} coach</span> ${who(s.position_coach)}</span></div>
    ${kinds.map(([k,n])=>`<div class="muted" style="font-size:11px;margin:6px 0 2px;text-transform:uppercase;letter-spacing:.04em">${n}</div>${a.items.filter(i=>i.kind===k).sort((x,y)=>y.plays-x.plays).map(bar).join("")}`).join("")}</div>`;
}
const meterRow=m=>`<div class="bar"><span class="l" style="width:110px;font-size:12px">${esc(m.low)}</span><div class="t"><i style="width:${m.value}%"></i></div><span class="l" style="width:110px;font-size:12px;text-align:right">${esc(m.high)}</span></div>`;
function hcIdentityCard(d){
  if(!d||!d.available||!d.identity)return "";
  const id=d.identity, nm=s=>esc(String(s||"").replace(/\s+/g," ").trim());
  const ul=a=>`<ul style="margin:4px 0 0 18px">${(a||[]).map(x=>`<li>${esc(x)}</li>`).join("")}</ul>`;
  const labels={};((cache.playbook&&cache.playbook.plays)||[]).forEach(p=>labels[p.id]=p.label);
  const sig=(x)=>x.signature&&x.signature.length?`<p class="muted fs12 my4">Signature: ${x.signature.map(k=>`<span class="chip fs10">${esc(labels[k]||k.replace(/_/g," "))}</span>`).join(" ")}</p>`:"";
  const side=(title,x)=>{const c=x.culture||{};return `<div class="card"><div class="row"><h2 class="m0">${title}</h2><span class="muted">${nm(x.coach)} · <b>${nm(x.scheme||"No scheme")}</b></span></div>
    ${c.tagline?`<p><i>${esc(c.tagline)}</i></p>`:""}
    <div class="grid2 mt10"><div><h3 class="mb4 mt0">Mentality</h3>${x.mentality.map(meterRow).join("")}${sig(x)}</div>
      <div>${c.philosophy?`<p class="my4"><b>Philosophy.</b> ${esc(c.philosophy)}</p>`:""}${c.ideal?`<p class="my4"><b>Ideal personnel.</b> ${esc(c.ideal)}</p>`:""}${c.known_for?`<p class="my4"><b>Known for.</b> ${esc(c.known_for)}</p>`:""}</div></div>
    ${c.strengths?`<div class="grid2"><div><h3 style="margin:8px 0 0;font-size:13px" class="good">Strengths</h3>${ul(c.strengths)}</div><div><h3 style="margin:8px 0 0;font-size:13px" class="warn">Weaknesses</h3>${ul(c.weaknesses)}</div></div>`:""}</div>`};
  const hc=id.head_coach;
  return `<div class="card bd-accent"><div class="row"><h2 class="m0">Your head coach's playbook</h2><span class="muted">${nm(hc.name)} · fourth downs and risk: ${hc.mentality.map(m=>`<b>${m.value<35?"conservative":m.value>65?"aggressive":"balanced"}</b>`).join("")}</span></div>
    <p class="muted">You do not call the plays in GM mode: your coaches do. Here is what they want to run, and what that asks of the roster you build (see <a onclick="go('roster')">Roster</a> for the profile wanted at each position).</p></div>
    ${side("Offense",id.offense)}${side("Defense",id.defense)}`;
}
async function vPlaybookDraw(){
  vPlaybookBody();
  if(modeOf()!=="gm")return;
  try{cache.hcd=cache.hcd||await api("/api/hc_demands")}catch(e){return}
  const h=hcIdentityCard(cache.hcd);if(h&&cache.pbRender===vPlaybookDraw)$("#main").insertAdjacentHTML("afterbegin",h);
}
/* head coach : l'équipe joue votre playbook ou celui du coordinateur, côté par côté (Game/playbook_view.choice_view) */
function choiceCard(side){
  const c=cache.playbook&&cache.playbook.playbook_choice, x=c&&c.sides[side];
  if(!x)return modeOf()==="career"?`<div class="card"><button class="btn" onclick="pbcOpen('${side}')">Create your playbook</button> <span class="muted fs12">If this side of the ball is yours.</span></div>`:"";
  const mine=x.from==="HC";
  return `<div class="card bd-accent"><div class="row" style="gap:8px"><h2 class="m0">${side==="offense"?"Offensive":"Defensive"} playbook</h2>
    <button class="btn ${mine?"":"primary"}" aria-pressed="${!mine}" onclick="setPlaybookChoice('${side}','coordinator')">${x.role} ${esc(x.coordinator)} · ${esc(x.coordinator_scheme||"No scheme")}</button>
    <button class="btn ${mine?"primary":""}" aria-pressed="${mine}" onclick="setPlaybookChoice('${side}','HC')">Yours (HC ${esc(c.hc)})</button>
    ${mine&&!x.created?`<label>System <select onchange="setPlaybookChoice('${side}','HC',this.value)">${x.schemes.map(s=>`<option ${s===x.scheme?"selected":""}>${esc(s)}</option>`).join("")}</select></label>`:""}</div>
    <button class="btn" onclick="pbcOpen('${side}')">Create your playbook</button>
    <p class="muted fs12 my4">${x.created?"You created this playbook: it plays your favourites, habits and tendencies. ":""}${mine?`The ${x.role} calls and teaches your playbook. It stays if you change coordinator.`:`The team runs the ${x.role}'s playbook. It leaves with him.`} Switching erases nothing: each play keeps the mastery your players have.${mine&&!x.own_scheme&&!x.created?" You have no system of your own on this side: pick one.":""}</p></div>`;
}
async function setPlaybookChoice(side,from,scheme){
  try{await api("/api/playbook_choice",{side,from,scheme});await vPlaybook()}catch(e){toast(e.message,true)}
}
function vPlaybookBody(){
  const side=cache.pbSide||"offense";
  const sideBtns=[["offense","Offense"],["defense","Defense"]].map(([k,n])=>`<button class="btn ${side===k?"primary":""}" onclick="cache.pbSide='${k}';vPlaybookDraw()">${n}</button>`).join(" ");
  if(side==="defense"){
    const x=cache.defPlaybook, f=cache.pbFilter==="base"?"base":"all";
    const chips=[["all","Everything"],["base","Base defense"]].map(([k,n])=>`<button class="btn ${f===k?"primary":""}" onclick="cache.pbFilter='${k}';vPlaybookDraw()">${n}</button>`).join(" ");
    $("#main").innerHTML=choiceCard("defense")+`<div class="card"><div class="row"><h2 class="m0">Playbook — ${x?esc(x.team):""}</h2><span class="muted">${x&&x.scheme?esc(x.scheme)+" · ":""}${x?x.players+" defenders":""}</span><span class="ml-auto">${sideBtns} ${chips}</span></div>
      <p class="muted mst" style="margin:8px 0 0;font-size:12px">A new defensive coordinator resets what your defenders know (they keep part of what his scheme shares with the old one). The base defense is worked in camp and every week; mastery gives or costs a few attribute points in games, and helps decide your starters.</p></div>
      ${x?assignmentsCard(x.assignments,"defense")+defenseSections(x):`<div class="card muted">Defensive playbook unavailable.</div>`}`;
    return;
  }
  const d=cache.playbook;
  const mine=d.my_book?new Set(d.my_book):null, f=cache.pbFilter==="mine"&&!mine?"all":cache.pbFilter||(mine?"mine":"all"), view=cache.pbView||"type";
  const chips=[...(mine?[["mine",`My plays (${mine.size})`]]:[]),["all","All plays"],["base","Base offense"]].map(([k,n])=>`<button class="btn ${f===k?"primary":""}" onclick="cache.pbFilter='${k}';vPlaybookDraw()">${n}</button>`).join(" ");
  const tabs=PB_VIEWS.map(([k,n])=>`<button class="btn ${view===k?"primary":""}" onclick="cache.pbView='${k}';vPlaybookDraw()">${n}</button>`).join(" ");
  const sec=pbSections(d,view,p=>f==="all"||(f==="mine"?mine.has(p.id):p.base));
  $("#main").innerHTML=choiceCard("offense")+`<div class="card"><div class="row"><h2 class="m0">Playbook — ${esc(d.team)}</h2><span class="muted">${d.scheme?esc(d.scheme)+" · ":""}${d.plays.length} plays · ${d.formations.length} formations · ${d.concepts.length} concepts · click a play for details</span><span class="ml-auto">${sideBtns} ${chips}</span></div>
    <div class="row" style="margin-top:8px;gap:6px">${tabs}<span class="ml-auto"><button class="btn" onclick="routeGlossary()">Route glossary</button></span></div>
    <p class="muted" style="margin:8px 0 0;font-size:12px"><span class="lg" style="background:${GRP_COLOR.QB}"></span>QB <span class="lg" style="background:${GRP_COLOR.RB}"></span>RB <span class="lg" style="background:${GRP_COLOR.WR}"></span>WR <span class="lg" style="background:${GRP_COLOR.TE}"></span>TE <span class="lg" style="background:${GRP_COLOR.OL}"></span>OL · solid line = pass (${readLegend()}), dashed green = run, gray line = block. A play = a concept, playable from multiple formations; it beats certain defenses.<span class="mst"> Mastery is the average of your offensive players.</span></p></div>
    ${assignmentsCard(d.assignments,"offense")}${sec}`;
}
function showPlay(id,called){
  const p=(cache.playbook||{plays:[]}).plays.find(x=>x.id===id); if(!p)return;
  const info=Object.entries(p.info||{}).map(([k,v])=>`<tr><td class="muted">${esc(k)}</td><td>${esc(v)}</td></tr>`).join("");
  const cov=p.covers&&Object.keys(p.covers).length?`<h3 style="margin:12px 0 4px;font-size:13px">Matchup against coverages</h3><div class="row g6">`+Object.entries(p.covers).map(([k,v])=>`<span class="nd ${v>=1?"filled":v<=-1?"heavy":""}" title="Yards per snap above or below what this play usually gains, measured on the field">${esc(k)} <b>${v>0?"+":""}${v}</b></span>`).join("")+`</div>${p.measured?`<p class="muted fs12" style="margin:6px 0 0">Measured from its home look (${esc(p.measured)}). Called with another personnel, other players run the key routes and about half of this edge is lost.</p>`:""}`:"";
  $("#modalBox").innerHTML=`<div class="row jsb"><h2 class="m0 fs16">${esc(p.label)}${p.base?` <span class="chip">base offense</span>`:""}</h2><button class="btn" onclick="closeModal()">Close</button></div>
    <div class="row" style="align-items:flex-start;margin-top:10px;gap:16px;flex-wrap:nowrap"><div>${playSvg(called||p.diagram,true)}${runLegend(called||p.diagram)}</div><div style="min-width:180px">
    <table class="infotab"><tbody><tr><td class="muted">Concept</td><td>${esc(((cache.playbook.concepts||[]).find(c=>c.id===p.concept)||{}).label||"")}</td></tr><tr><td class="muted">Scheme formation</td><td>${esc(p.diagram.personnel)} · ${esc(p.diagram.formation_label)} <span class="muted">(${esc((p.diagram.snap_label||"").toLowerCase())})</span></td></tr><tr><td class="muted">Beats</td><td>${p.beats.length?p.beats.map(k=>esc(((cache.playbook.defenses||[]).find(x=>x.id===k)||{}).label||k)).join(", "):"no particular defense"}</td></tr>${info}${p.assignment?`<tr><td class="muted">Offensive line</td><td>${esc(p.assignment.label)} <span class="muted">· shared with other plays<span class="mst"> · team ${lvT(p.assignment.mastery||0,"know")}</span></span></td></tr>`:""}<tr class="mst"><td class="muted">Mastery</td><td>${lv(p.mastery,"know")}</td></tr></tbody></table>
    ${p.note?`<p style="margin:10px 0 0">${esc(p.note)}</p>`:""}${cov}</div></div>`;
  $("#modal").style.display="flex";
}


/* ---------- Scheme preview: football culture + favored plays of each system (Game/playbook_view.scheme_preview) ---------- */
async function vSchemes(){
  try{
    const list=cache.schemeList||(cache.schemeList=await api("/api/schemes"));
    const side=cache.schemeSide||(cache.schemeSide="offense"), names=list[side];
    if(!cache.schemeName||!names.some(n=>n.name===cache.schemeName))cache.schemeName=names[0].name;
    const d=cache.schemePrev=await api("/api/scheme_preview?side="+side+"&scheme="+encodeURIComponent(cache.schemeName));
    const c=d.culture;
    const sideBtns=[["offense","Offense"],["defense","Defense"]].map(([k,n])=>`<button class="btn ${side===k?"primary":""}" onclick="cache.schemeSide='${k}';cache.schemeName=null;vSchemes()">${n}</button>`).join(" ");
    const chips=names.map(n=>`<button class="btn ${n.name===d.name?"primary":""}" title="${esc(n.tagline)}" onclick="cache.schemeName=this.dataset.n;vSchemes()" data-n="${esc(n.name)}">${esc(n.name)}</button>`).join(" ");
    const meter=m=>`<div class="bar"><span class="l" style="width:110px;font-size:12px">${esc(m.low)}</span><div class="t"><i style="width:${m.value}%"></i></div><span class="l" style="width:110px;font-size:12px;text-align:right">${esc(m.high)}</span></div>`;
    const ul=a=>`<ul style="margin:4px 0 0 18px">${a.map(x=>`<li>${esc(x)}</li>`).join("")}</ul>`;
    const useBtn=S.phase==="setup"&&typeof CHAR!=="undefined"?`<button class="btn primary" onclick="useScheme()">Use this system for my coach</button>`:"";
    let body=`<div class="card"><div class="row" style="gap:8px;flex-wrap:wrap">${sideBtns}<span class="muted">|</span>${chips}</div></div>
      <div class="card"><div class="row"><h2 class="m0">${esc(d.name)}</h2><span class="muted">${esc(c.tagline)}</span><span class="ml-auto">${useBtn}</span></div>
        <div class="grid2 mt10"><div><h3 class="mb4 mt0">Football culture</h3>
          <p><b>Origin.</b> ${esc(c.origin)}</p><p><b>Philosophy.</b> ${esc(c.philosophy)}</p><p><b>Known for.</b> ${esc(c.known_for)}</p><p><b>Ideal personnel.</b> ${esc(c.ideal)}</p></div>
        <div><h3 class="mb4 mt0">How it plays</h3>${d.philosophy.map(meter).join("")}
          <h3 style="margin:10px 0 0;font-size:13px" class="good">Strengths</h3>${ul(c.strengths)}<h3 style="margin:10px 0 0;font-size:13px" class="warn">Weaknesses</h3>${ul(c.weaknesses)}</div></div></div>`;
    cache.pbRender=vSchemes;
    if(side==="offense"){
      const grid=ps=>`<div class="pbgrid">`+ps.map(p=>
        `<div class="pbcard" onclick="showSchemePlay('${p.id}')">${playSvg(p.diagram,false)}<div class="pbt"><b>${esc(p.label)}</b>${p.signature?` <span class="chip fs10" title="Signature play: worked all week, small execution bonus">SIGNATURE</span>`:""}</div>
        <div class="bar" title="Weight in this playbook"><span class="l" style="width:auto;margin-right:4px">Usage</span><div class="t"><i style="width:${Math.min(100,p.weight*30)}%"></i></div></div></div>`).join("")+`</div>`;
      const forms=`<table><tbody>${d.formations.map(f=>`<tr><td><b>${esc(f.label)}</b></td><td class="num muted">×${f.weight}</td><td class="muted">${esc(f.note)}</td></tr>`).join("")}</tbody></table>
        <p class="muted" style="margin:8px 0 0">Favorite personnel: ${d.personnel.map(p=>`<b>${esc(p.id)}</b> (×${p.weight})`).join(" · ")||"—"}</p>`;
      const tabs=[["Formations",d.formations.length,forms],["Signature plays",d.signature.length,grid(d.signature)],["Favorite passes",d.passes.length,grid(d.passes)],["Favorite runs",d.runs.length,grid(d.runs)]].filter(t=>t[1]);
      const k="scheme_"+side; let cur=(cache.pbTab||{})[k]; if(!tabs.some(t=>t[0]===cur))cur=tabs[0][0];
      body+=`<div class="card"><div class="pbtabs">${tabs.map(t=>`<button class="pbtab ${t[0]===cur?"on":""}" data-k="${k}" data-t="${esc(t[0])}" onclick="pbPickTab(this)">${t[0]} <span>${t[1]}</span></button>`).join("")}</div>${tabs.find(t=>t[0]===cur)[2]}</div>`;
    }else{
      body+=`<div class="card"><h3 class="mb6 mt0">Coverages</h3>${d.coverages.length?d.coverages.map(x=>`<div class="bar"><span class="l" style="width:110px">${esc(x.label)}${d.signature.includes(x.id)?` <span class="chip fs10">SIG</span>`:""}</span><div class="t"><i style="width:${Math.min(100,x.weight*30)}%"></i></div><b style="width:40px;text-align:right">×${x.weight}</b></div>`).join(""):`<p class="muted">No preferred coverage: the plan is chosen against each opponent.</p>`}
        <p class="muted" style="margin:8px 0 0">${d.blitz!=null?`Blitz rate ×${d.blitz} · Press ${Math.round((d.press||0)*100)}%`:""}${d.personnel.length?` · Favorite packages: ${d.personnel.map(p=>`<b>${esc(p.id)}</b>`).join(", ")}`:""}</p></div>`;
    }
    $("#main").innerHTML=body;
  }catch(e){toast(e.message,true)}
}
function showSchemePlay(id){
  const all=[...(cache.schemePrev.signature||[]),...(cache.schemePrev.passes||[]),...(cache.schemePrev.runs||[])];
  const p=all.find(x=>x.id===id); if(!p)return;
  $("#modalBox").innerHTML=`<div class="row jsb"><h2 class="m0 fs16">${esc(p.label)}</h2><button class="btn" onclick="closeModal()">Close</button></div>
    <div class="row" style="align-items:flex-start;margin-top:10px;gap:16px;flex-wrap:nowrap"><div>${playSvg(p.diagram,true)}${runLegend(p.diagram)}</div><div style="min-width:180px">
    <table class="infotab"><tbody><tr><td class="muted">Formation</td><td>${esc(p.diagram.personnel)} · ${esc(p.diagram.formation_label)}</td></tr></tbody></table>${p.note?`<p style="margin:10px 0 0">${esc(p.note)}</p>`:""}</div></div>`;
  $("#modal").style.display="flex";
}
function useScheme(){CHAR.side=cache.schemeSide;CHAR.scheme=cache.schemeName;toast(cache.schemeName+" selected");go("setup")}
async function schemeBlurb(side,name){
  const list=cache.schemeList||(cache.schemeList=await api("/api/schemes"));
  const x=(list[side]||[]).find(n=>n.name===name);return x?x.tagline:"";
}
