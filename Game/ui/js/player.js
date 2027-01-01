/* ---------- infobulle joueur (survol d'un nom) ---------- */
const tipCache={};let tipTimer=null,tipId=null;
document.addEventListener("mouseover",e=>{
  const a=e.target.closest&&e.target.closest("a.pl,[data-pl]"); if(!a||a.contains(e.relatedTarget)){return}
  const m=(a.getAttribute("onclick")||"").match(/'(PLY\d+|N\d+|[A-Z]+\d+)'/); if(!a.dataset.pl&&!m)return;
  const id=a.dataset.pl||m[1]; tipId=id; clearTimeout(tipTimer);
  tipTimer=setTimeout(()=>showTip(id,a),220);
});
document.addEventListener("mouseout",e=>{const a=e.target.closest&&e.target.closest("a.pl,[data-pl]"); if(a&&!a.contains(e.relatedTarget)){tipId=null;clearTimeout(tipTimer);$("#tip").style.display="none"}});
async function showTip(id,anchor){
  try{
    const d=tipCache[S.phase+id]??=await api("/api/player?id="+id);
    if(tipId!==id||d.retired)return;
    const i=d.info,ev=d.eval,c=d.contract;
    $("#tip").innerHTML=`<h3>${esc(i.name)}</h3><div class="muted">${esc(i.position)}${i.role?" ("+esc(i.role)+")":""} · ${i.age} yrs · ${i.exp} yr(s) exp.${i.type?" · "+esc(i.type):""}${i.college?" · "+esc(i.college):""}</div>
      ${ev?`<div style="margin:5px 0"><b>Grade ${gr(ev.grade)}</b> · pot. ${gr(ev.potential)} · total ${gr(ev.final)}</div>`:""}
      ${c?`<div class="muted">${esc(c.team)} · ${c.salary?money(c.salary):"–"} · ${c.years} yr${c.years>1?"s":""}</div>`:""}
      ${i.production!=null&&!d.form?`<div class="muted">Univ. Production ${num(i.production,0)}</div>`:""}
      ${d.season_line?`<div style="margin-top:3px"><b>Season</b> : ${esc(d.season_line)}</div>`:""}
      ${(d.injury_history||[]).length?`<div class="muted">Injuries this season: ${d.injury_history.map(h=>`${h.weeks} week (${esc(h.part||"?")}${h.preseason?", preseason game "+h.preseason:""})${Object.keys(h.lost).length?` <span class="bad" title="Lingering effects">−${Object.entries(h.lost).map(([a,k])=>k+" "+esc(a)).join(", −")}</span>`:""}`).join(" · ")}</div>`:""}
      ${d.form?`<div class="muted">Form ${num(d.form.production,0)} (${d.form.games} match${d.form.games>1?"s":""})${d.form.injured_weeks>0?` · <span class="bad">injured ${d.form.injured_weeks} wk</span>`:""}${d.form.refuses?" · 🚪 refuses to re-sign":""}</div>`:""}
      <div style="margin-top:6px">${d.key.map(a=>`<div class="bar"><span class="l">${esc(a.attribute.replaceAll("_"," "))}</span><div class="t"><i class="pot" style="width:${a.potential}%"></i><i class="cur" style="width:${a.value}%"></i></div><b style="width:24px;text-align:right">${a.value}</b><span class="muted" style="width:34px;font-size:11px">${a.potential>a.value?"→"+a.potential:""}</span></div>`).join("")}</div>
      <div class="muted" style="margin-top:4px;font-size:11px">Scout estimate · click for full profile</div>`;
    const t=$("#tip"),r=anchor.getBoundingClientRect(); t.style.display="block";
    const h=t.offsetHeight; t.style.left=Math.min(window.innerWidth-316,Math.max(8,r.left))+"px";
    t.style.top=(r.bottom+8+h>window.innerHeight?Math.max(8,r.top-h-8):r.bottom+8)+"px";
  }catch(err){}
}

/* ---------- fiche joueur ---------- */
function heroCard(d){
  const i=d.info, g=d.eval?d.eval.grade:(i.rating!=null?i.rating:null);
  const col=g!=null?gradeColor(g):"var(--muted)";
  return `<div class="hero" style="--gc:${col}"><div class="ovr"><b>${g!=null?Math.round(g):"?"}</b><span>NOTE</span></div>
    <div class="hinfo"><div class="hpos">${esc(i.position)}${i.role?" · "+esc(i.role):""}</div><div class="muted">${i.age} yrs · ${i.exp} yr(s) exp.${d.eval?` · pot. <b>${Math.round(d.eval.potential)}</b>`:""}</div></div>${d.figure?`<img class="pfig" id="pfig" alt="" hidden>`:""}</div>`;
}
/* palmarès (Game/hall_of_fame.tags) : une étiquette par honneur, avec les années */
const honorTags=d=>(d.tags||[]).length?`<div class="honors">${d.tags.map(t=>`<span class="chip honor ${t.key==="probowl"?"":t.key==="allpro"?"silver":"gold"}" title="${esc(t.name)}: ${t.years.join(", ")}">${t.years.length>1?t.years.length+"x ":""}${esc(t.label)}<small>${t.years.length>3?`${t.years[0]}–${t.years[t.years.length-1]}`:t.years.join(", ")}</small></span>`).join("")}</div>`:"";
async function showPlayer(id){
  try{
    const d=await api("/api/player?id="+id);if(d.retired)return showCareer(id);const i=d.info;
    $("#modalBox").innerHTML=`<div class="row jsb"><h2 class="m0">${esc(i.name)}${nickBlock(d,id)} ${d.character&&d.character.level?charTag(d.character.level)+(d.character.source==="scouting"?` <span class="muted fs11">(scout report)</span>`:""):""}${d.suspended_weeks>0?` <span class="chip bad">⛔ Suspended ${d.suspended_weeks} m.</span>`:""}</h2><button class="btn" onclick="closeModal()">Close</button></div>
    ${heroCard(d)}${honorTags(d)}${traitBlock(d)}${repBlock(d)}${storyBlock(d)}${lifeBlock(d)}${pressBlock(d)}${saidBlock(d)}${scenesBlock(d,id)}
    <p class="muted">${esc(i.position)}${i.role_label?" · "+esc(i.role_label)+" ("+esc(i.role)+")":""} · ${d.measures?esc(d.measures)+" · ":""}${i.age} yrs · ${i.exp} years of experience · ${esc(i.type||"")}${i.college?` · ${esc(i.college)}`:""}${i.production!=null?` · production ${num(i.production,0)}`:""}${i.drive_estimate!=null?` · <span title="Work ethic: read in an interview, with a margin of error. A high drive accelerates progress.">Est. drive: ${driveLbl(i.drive_estimate)}</span>`:""}</p>
    ${d.attributes.length?`<p class="muted fs12">Values estimated by your scouts (they may differ from reality, especially for mental).</p>`:""}
    ${scoutingBlock(d)}${predraftBlock(d)}
    ${d.eval?`<p><b>Grade ${gr(d.eval.grade)}</b> · potential <b>${gr(d.eval.potential)}</b> · overall grade ${gr(d.eval.final)} <span class="muted">(seen by your scouts)</span></p>`:""}
    ${d.attributes.map(a=>`<div class="bar" title="Current ${a.value} · potential ${a.potential}"><span class="l">${esc(a.attribute.replaceAll("_"," "))} <i style="opacity:.6">${a.category[0]}</i></span><div class="t"><i class="pot" style="width:${a.potential}%"></i><i class="cur" style="width:${a.value}%"></i></div><b style="width:28px;text-align:right">${a.value}</b><span class="muted" style="width:44px;font-size:11px">${a.potential>a.value?"→ "+a.potential:""}</span></div>`).join("")}
    ${recordBlock(d)}${memoriesBlock(d)}${lockerBlock(d)}${hiddenEstBlock(d)}${bodyBlock(d)}${focusBlock(d,id)}${positionBlock(d,id)}${hiddenBlock(d)}${collegeBlock(d)}${conductBlock(d)}${historyBlock(d.history)}${statsBlock(d.stats)}${playbookBlock(d.playbook)}`;
    $("#modal").style.display="flex";figure(d.figure);
  }catch(e){toast(e.message,true)}
}
/* portrait en figurine, la même que dans le replay 3D ; sans WebGL la fiche reste comme avant */
async function figure(f){
  if(!f||typeof R3D==="undefined")return;const im=document.getElementById("pfig"),u=await R3D.portrait(f.group,f.number,f.kit,264,"bare",f.look);
  if(u&&im&&im.isConnected){im.src=u;im.hidden=false}
}
/* surnom et réputation (Game/personas.py). Le surnom d'un joueur de votre équipe se change ici */
const nickBlock=(d,id)=>{const p=d.persona;if(!p)return"";const n=p.nickname;return`${n?` <span class="nick" title="${esc(p.origin||"")}">“${esc(n)}”</span>`:""}${p.mine?` <button class="btn mini" title="${n?"Change his nickname":"Give him a nickname"}" aria-label="${n?"Change his nickname":"Give him a nickname"}" onclick="editNick('${id}',this)" data-n="${esc(n||"")}">✎</button>`:""}`};
function editNick(id,b){const f=document.createElement("form");f.className="row nickf";f.innerHTML=`<input maxlength="24" value="${esc(b.dataset.n)}" placeholder="Nickname" aria-label="Nickname" style="width:170px"><button class="btn primary">Save</button><span class="muted fs12">Leave empty for none.</span>`;
  f.onsubmit=async e=>{e.preventDefault();try{const r=await api("/api/nickname",{player_id:id,nickname:f.querySelector("input").value});toast(r.nickname?`From now on, “${r.nickname}”`:"No more nickname");showPlayer(id)}catch(x){toast(x.message,true)}};
  b.closest(".row").after(f);b.disabled=true;f.querySelector("input").focus()}
/* traits de jeu (Game/traits.py) : une manière de jouer, avec son bon et son mauvais côté ; inconnus tant qu'on n'a pas vu le joueur */
function traitBlock(d){const t=d.traits;if(!t)return"";
  if(t.unknown)return`<div class="muted fs12 my4">Traits: not known yet. Watch him play.</div>`;
  return`<div class="reps">${t.list.map(x=>`<div><span class="chip story">${esc(x.label)}</span> <span class="muted fs12">${esc([x.good,x.bad].filter(Boolean).join(". "))}</span></div>`).join("")}</div>`}
function repBlock(d){const p=d.persona;if(!p||!(p.tags.length||p.hint))return"";
  return`<div class="reps">${p.tags.map(t=>`<div>${repChip(t)} <span class="muted fs12">${esc(t.why)}${t.year?` (${t.year})`:""}</span></div>`).join("")}${p.hint?`<div><span class="rep ${p.hint.tone}">${esc(p.hint.label)}?</span> <span class="muted fs12">${esc(p.hint.text)} Scouts can be wrong.</span></div>`:""}</div>`}
/* personnage emblématique (Draft/legends.py) : ce que tout le monde raconte sur lui, rien pour un joueur ordinaire */
const storyChip=s=>s?` <span class="chip story" title="${esc(s.hook)}">${s.nickname?"“"+esc(s.nickname)+"”":"Story"}</span>`:"";
const VERDICT={star:"He is what they said.",solid:"He plays, he helps.",waiting:"Not yet.",miss:"It has not happened."};
function pressBlock(d){const p=d.press;if(!p)return"";return`<div class="card my10 story"><p>The press followed him before the ${p.year} draft and promised <b>${esc(p.claim)}</b>.${p.verdict?` ${VERDICT[p.verdict]||""}`:""}</p></div>`}
function saidBlock(d){const s=d.said;return s?`<div class="card my10 story"><p>${s.tone==="defend"?"You stood up for him in front of the press":"You called him out in front of the press"} (${s.year}${s.week?`, week ${s.week}`:""}): “${esc(s.text)}” He has not forgotten.</p></div>`:""}
function storyBlock(d){
  const s=d.story; if(!s)return "";
  const l=s.link, who=l&&(l.player_id?`<a class="pl" onclick="showPlayer('${l.player_id}')">${esc(l.name)}</a>`:`<b>${esc(l.name)}</b>`);
  return `<div class="card my10 story">${s.nickname&&!d.persona?`<b class="nick">“${esc(s.nickname)}”</b>`:""}<p>${esc(s.hook)}</p>${l?`<p class="muted fs12">${esc(l.kind)}: ${who} · ${esc(l.position)}, ${esc(l.college)}</p>`:""}</div>`;
}
/* son histoire, chapitre par chapitre (Game/stories.py) */
const lifeChapters=l=>`<ol class="life-c">${l.chapters.map(c=>`<li class="${esc(c.stage)}"><span class="muted fs12">${esc(c.when)}${c.team?" · "+esc(c.team):""}</span><b>${esc(c.title)}</b><p>${esc(c.fact)} <em>${esc(c.text)}</em>${c.you?` ${esc(c.you)}`:""}</p></li>`).join("")}</ol>`;
function lifeBlock(d){
  const l=d.life; if(!l)return d.story&&d.story.past?`<div class="card my10 life"><p>${esc(d.story.past)}</p></div>`:"";
  return `<div class="card my10 life"><h3>${esc(l.label)}${l.ended?` <span class="chip">${esc(l.ending)}</span>`:""}</h3><p class="ask">${esc(l.ask)}</p><p>${esc(l.past)}</p>${l.more?`<p class="muted fs12">${l.more} earlier chapter${l.more>1?"s":""}</p>`:""}${lifeChapters(l)}
    ${l.said.length?`<p class="fs12"><b>Between you two</b>${l.trust?` <span class="chip ${l.trust.includes("careful")?"bad":"good"}">${esc(l.trust)}</span>`:""}</p><ul class="life-s">${l.said.map(s=>`<li>${s.year}. ${esc(s.text)}</li>`).join("")}</ul>`:""}</div>`;
}
/* un record ou un palier à portée (Game/record_watch.py) */
const recordBlock=d=>d.record?`<p class="my6 rw-one"><b>Record watch</b> ${esc(d.record.have)}, ${esc(d.record.need)}${d.record.holder?` <span class="muted">(${esc(d.record.holder)})</span>`:""}${d.record.pace?`<span class="muted">, ${esc(d.record.pace)}</span>`:""}</p>`:"";
/* les moments dont on se souvient (Game/memories.py) : rien si la carrière n'en a pas */
function memoriesBlock(d){
  const m=d.memories; if(!m||!m.length)return "";
  return `<div class="card my10 mems"><b>What people remember</b>${m.map(x=>`<div class="mem ${x.side}"><div><b>${esc(x.headline)}</b><span class="muted fs12">${esc(x.when)}${x.team?" · "+esc(x.team):""}</span></div><p>${esc(x.detail)}</p></div>`).join("")}</div>`;
}
function lockerBlock(d){
  const l=d.locker; if(!l)return "";
  return `<p class="muted my6">Locker room: morale ${moraleTag(l.morale)||"–"} · leadership <b>${esc(l.leadership)}</b> · sensitivity <b>${esc(l.sensitivity)}</b>${l.captain?" · <b>capitaine</b>":""}</p>`;
}
function bodyBlock(d){
  if(!d.body)return "";
  return `<div class="card my10"><b>Body health</b> <span class="muted fs12">state by area: it drops after every injury (sometimes heavily in case of complications) and makes the area more fragile${d.wear!=null?` · season wear: ${lvT(d.wear,"wear")}`:""}</span>
    ${d.body.map(z=>`<div class="bar"><span class="l">${esc(z.label)}</span>${lvBar(z.rating,"body")}<span class="muted" style="width:60px;font-size:11px">${z.damage>0?"damaged":""}</span></div>`).join("")}</div>`;
}
function focusBlock(d,id){
  const f=d.dev_focus; if(!f||modeOf()==="gm")return "";            // mode GM : le coach IA règle l'entraînement
  const cur=f.current||f.default;
  return `<div class="card my10"><b>Offseason focus</b> <span class="muted fs12">Auto: the staff chooses (modest effect). Physical / Skill / Mental: the targeted category progresses ×1.5 and declines less, the others ×0.75. Balanced: ×1.1 everywhere. Applied to end-of-season progression.</span>
    <div class="row" style="margin-top:6px;gap:6px">${Object.entries(f.options).map(([k,n])=>`<button class="btn ${cur===k?"primary":""}" onclick="setDevFocus('${id}','${k}')">${esc(n)}</button>`).join("")}</div></div>`;
}
function positionBlock(d,id){
  const c=d.conversion; if(!c)return "";
  const body=c.done?`<div class="muted fs12">Already changed this offseason.</div>`
    :`<div class="row" style="margin-top:6px;gap:6px;flex-wrap:wrap">${c.options.map(o=>`<button class="btn" onclick="changePosition('${id}','${o.position}','${o.role}')">${esc(o.position)}${o.role&&o.role!==o.position?" · "+esc(o.label):""} <span class="muted">${o.grade_before} → ${o.grade_after}</span></button>`).join("")}</div>`;
  return `<div class="card my10"><b>Change position</b> <span class="muted fs12">No more out-of-role penalty, but learning and technical skills drop (more after age 29 or for another position). Progression can win part of it back. Once per offseason.</span>${body}</div>`;
}
async function changePosition(id,position,role){
  if(!confirm(`Convert this player to ${role||position}? Learning and technique will drop.`))return;
  try{const r=await api("/api/position_change",{player_id:id,position,role});toast("New grade: "+r.grade);showPlayer(id)}catch(e){toast(e.message,true)}
}
async function setDevFocus(id,k){try{await api("/api/dev_focus_set",{player_id:id,focus:k});showPlayer(id)}catch(e){toast(e.message,true)}}
/* historique saison par saison (aide à décider d'une re-signature) : statistiques, forme comparée aux titulaires du poste, note en fin de saison, distinctions */
function historyBlock(h){
  if(!h||!h.rows||!h.rows.length)return "";
  const L=typeof COUNT_LABELS!=="undefined"?COUNT_LABELS:{}, live=S.phase==="season";
  const form=(r)=>{const d=r.peer_perf!=null?r.perf-r.peer_perf:null;return `<span class="${r.perf>=55?"good":r.perf<=45?"bad":""}">${num(r.perf,0)}</span>${d!=null?` <span class="muted" title="Average form of the position's regulars that season">(lg ${num(r.peer_perf,0)})</span>`:""}`};
  const last=h.rows.slice(-2), trend=last.length===2?last[1].perf-last[0].perf:null;
  return `<div class="card my10"><b>Season by season</b> <span class="muted fs12">· form 50 = as expected; "lg" = average of the position's regulars</span>
    ${trend!=null&&Math.abs(trend)>=3?`<span class="chip ${trend>0?"good":"warn"}" style="margin-left:6px">${trend>0?"▲ improving":"▼ declining"} (${trend>0?"+":""}${num(trend,0)} form)</span>`:""}
    <div class="ox"><table class="scores"><tr><th>Year</th><th>Team</th><th class="num">GP</th>${h.columns.map(c=>`<th class="num">${esc(L[c]||c)}</th>`).join("")}<th class="num">Form</th><th class="num">Grade</th><th>Honors</th></tr>
    ${h.rows.slice().reverse().map(r=>`<tr><td>${r.year}${live&&r.year===S.year?' <span class="muted">(in progress)</span>':""}</td><td>${esc(r.team)}</td><td class="num">${r.games}</td>${h.columns.map(c=>`<td class="num">${r[c]??0}</td>`).join("")}
      <td class="num">${form(r)}</td><td class="num">${r.grade!=null?num(r.grade,0):""}</td><td>${(r.honors||[]).map(x=>`<span class="chip good">${esc(x)}</span>`).join(" ")}</td></tr>`).join("")}
    <tr class="fw7"><td colspan="2">Total</td><td class="num">${h.totals.games}</td>${h.columns.map(c=>`<td class="num">${h.totals[c]}</td>`).join("")}<td></td><td></td><td></td></tr></table></div></div>`;
}
function statsBlock(st){
  if(!st)return "";
  const head=st.columns.map(c=>`<th class="num">${esc(c[1])}</th>`).join("");
  return `<h3 class="sech">Statistics ${st.year} · ${st.games} game(s)</h3><div class="tablewrap"><table class="scores"><thead><tr><th>Week</th>${head}</tr></thead><tbody>
    ${st.log.map(r=>`<tr><td>${r.week}</td>${st.columns.map(c=>`<td class="num">${r[c[0]]??"-"}</td>`).join("")}</tr>`).join("")}
    <tr class="fw7"><td>Total</td>${st.columns.map(c=>`<td class="num">${st.totals[c[0]]??"-"}</td>`).join("")}</tr></tbody></table></div>`;
}
async function vStats(){
  const year=cache.statsYear||"", cat=cache.statsCat||"Passes", view=cache.statsView||"players";
  const d=await api(`/api/stats?year=${year}&team=${encodeURIComponent(cache.statsTeam||"")}`);
  if(!d.year){$("#main").innerHTML=`<div class="card muted">No stats yet: they appear starting the first week of games.</div>`;return}
  const cats=Object.keys(d.players);
  let body="";
  if(view==="teams"&&d.archived){
    body=`<p class="muted">Season archived: only individual statistics are kept.</p>`;
  }else if(view==="teams"){
    body=table([{h:"Team",k:"team",f:r=>r.team===S.team?`<b>${esc(r.team)}</b>`:esc(r.team)},...d.team_columns.map(c=>({h:c[1],k:c[0],num:1,f:r=>statCell(r[c[0]]??0,c[0])}))],d.teams,"statteams");
  }else{
    const t=d.players[cat];
    body=table([{h:"Player",k:"name",f:nameLink},{h:"Pos",k:"position",f:r=>posTag(r.position)},{h:"Team",k:"team"},{h:"GP",k:"games",num:1},
      ...t.columns.map(c=>({h:c[1],k:c[0],num:1,f:r=>statCell(r[c[0]],c[0])}))],t.rows.map(r=>({...r,_mine:r.team===S.team})),"statp_"+cat);
  }
  $("#main").innerHTML=`<div class="card"><div class="row"><h2 class="m0">Statistics</h2>
    <select onchange="cache.statsYear=this.value;vStats()">${d.years.map(y=>`<option ${y===d.year?"selected":""}>${y}</option>`).join("")}</select>
    <button class="btn ${view==="players"?"primary":""}" onclick="cache.statsView='players';vStats()">Players</button>
    <button class="btn ${view==="teams"?"primary":""}" onclick="cache.statsView='teams';vStats()">Teams</button>
    <button class="btn" onclick="vHistory()">History</button>
    ${view==="players"?`<select onchange="cache.statsTeam=this.value;vStats()"><option value="">All teams</option>${d.team_names.map(t=>`<option ${t===cache.statsTeam?"selected":""}>${esc(t)}</option>`).join("")}</select>
    <select onchange="cache.statsCat=this.value;vStats()">${cats.map(c=>`<option ${c===cat?"selected":""}>${esc(c)}</option>`).join("")}</select>`:""}
    </div></div><div class="card">${body}</div>`;
}


/* informations débloquées par le calendrier pré-draft (Game/predraft_info.py) */
const driveLbl=v=>LEVELS[[42,58,67,80,88,95].filter(e=>v>=e).length];          /* estimation du drive en mots, comme les autres traits cachés */
const ATT_LBL={drive:"Drive",learning:"Learning",consistency:"Consistency",clutch:"Composure"};
const LVL_COL=v=>({"Exceptional":"good","Very high":"good","Mid":"","Low":"warn","Very low":"bad","Problematic":"bad","High":"good","Elite":"good","Very good":"good","Good":"","Correct":"","Medium":"","Weak":"bad","Limited":"bad","RAS":"good","Red flag":"bad"}[v]||"");
function predraftBlock(d){
  const p=d.predraft;if(!p)return"";
  const chips=(arr)=>arr.map(a=>`<span class="chip ${LVL_COL(a.label)}" title="Reads the play, might be one level off">${esc(a.attribute.replaceAll("_"," "))}: ${esc(a.label)}</span>`).join(" ");
  let h="";
  if(p.combine){const c=p.combine;h+=`<p class="my4"><b>Combine</b> (public results): 40 yards <b>${c.forty}s</b> · prone <b>${c.bench}</b> reps · jump <b>${c.vertical}"</b> · 3 cones <b>${c.cone}s</b> · weight <b>${c.weight} lb</b>${p.medical?` · medical <span class="chip ${LVL_COL(p.medical)}">${esc(p.medical)}</span>`:""}</p>`}
  else if(p.medical)h+=`<p class="my4"><b>Medical</b> <span class="chip ${LVL_COL(p.medical)}">${esc(p.medical)}</span></p>`;
  if(p.interview){const i=p.interview;h+=`<p class="my4"><b>Interview</b> : ${["drive","learning","consistency","clutch"].map(k=>`${ATT_LBL[k]} <span class="chip ${LVL_COL(i[k])}">${esc(i[k])}</span>`).join(" ")} · personality ${i.character.level>0?charTag(i.character.level):`<span class="chip good">No story</span>`} <span class="muted fs11">(a good idea, not the exact value)</span></p>`}
  for(const [k,t] of [["workout","Private workout"],["pro_day","Pro Day"],["bowl","Senior / Shrine Bowl"]])if(p[k])h+=`<p class="my4"><b>${t}</b> : ${chips(p[k])}</p>`;
  return h?`<div class="card my10"><b>Pre-draft</b>${h}</div>`:"";
}
/* palier de scouting d'un prospect : ce qu'on voit, ce qu'il reste à découvrir */
function scoutingBlock(d){
  const sc=d.scouting; if(!sc)return "";
  const next=sc.rookie?(sc.tier<5?`Rookie: you learn to know him week after week (camp, then every week of the season).`:""):sc.tier<5?`Next tier: <b>${TIER_TXT[sc.tier+1]}</b> — schedule a scouting session on this player (coaches meeting on Monday, during the season). A session on his position also helps, but slower.`:"Everything is discovered.";
  const lets=sc.tier<3?`${letterTag(sc.letter)} overall grade${sc.pot_letter?` · ${letterTag(sc.pot_letter)} Overall Potential`:""} <span class="muted">(potentially false letters from one or two scouts)</span>`:"";
  return `<div class="card my10"><div class="row">${tierDots(sc.tier)}<b>Tier ${sc.tier}/5: ${esc(sc.tier_name)}</b></div>${lets?`<p class="mt6 mb0">${lets}</p>`:""}<p class="muted" style="margin:6px 0 0;font-size:12px">${next}</p></div>`;
}
function hiddenEstBlock(d){                        /* traits cachés lus par vos scouts : la marge dépend de leur note mentale */
  const h=d.hidden_est; if(!h)return "";
  const col={Exceptional:"good","Very high":"good",High:"good",Low:"warn","Very low":"bad",Problematic:"bad"};
  const chip=l=>`<span class="chip ${col[l]||""}">${esc(l)}</span>`;
  const row=(k,n,tip)=>`<span title="${esc(tip)}">${n} ${chip(h[k].label)}</span>`;
  const drive=d.info.drive_estimate;
  return `<p class="my6"><b>Hidden traits</b> <span class="muted fs12">(scout estimate: the better your scouts' mental rating, the more reliable)</span><br>
    ${drive!=null?`Drive ${chip(driveLbl(drive))} · `:""}${row("consistency","Consistency","How steady his level is from game to game")} · ${row("clutch","Clutch","Performance in big moments (4th quarter, close games)")} · ${row("leadership","Leadership","Weight in the locker room")} · ${row("sensitivity","Sensitivity","How easily his morale moves")}</p>`;
}
function hiddenBlock(d){
  const h=d.hidden; if(!h)return "";
  const ch=h.character;
  return `<h3 class="sech">Hidden Attributes <span class="muted fs12 fw4">(Tier 5)</span></h3>
    <p>${h.drive?`Drive <b>${esc(h.drive)}</b> · `:""}Consistency <b>${esc(h.consistency)}</b> · Clutch <b>${esc(h.clutch)}</b> · Personality ${ch.level?charTag(ch.level):`<span class="chip good">No story</span>`}</p>
    <p class="muted fs12">${esc(h.reliability)} Learning and durability appear in the attribute list.</p>`;
}
function collegeBlock(d){
  const c=d.college; if(!c)return "";
  const ev=[...c.injuries.map(x=>({w:x.week,h:`${sevTag("inj",x.severity)} ${x.weeks} game${x.weeks>1?"s":""} missed (${esc(x.part)})`})),
            ...c.incidents.map(x=>({w:x.week,h:`${sevTag("inc",x.severity)} ${esc(x.text)}`}))].sort((a,b)=>a.w-b.w);
  return `<h3 class="sech">College background</h3>${ev.length?`<table class="scores">${ev.map(e=>`<tr><td class="muted">Week ${e.w}</td><td>${e.h}</td></tr>`).join("")}</table>`:`<p class="muted">Nothing to report for now.</p>`}
    <p class="muted fs12">Every injury or incident receives a severity tag. An injury might just be bad luck, and a clean record guarantees nothing. League teams see it too: their penalty depends on their GM's philosophy.</p>`;
}
function conductBlock(d){
  const c=d.conduct; if(!c||!c.length)return "";
  return `<h3 class="sech">Disciplinary record</h3><table class="scores">${c.map(x=>`<tr><td class="muted">${x.year} · Wk ${x.week}</td><td>${esc(x.incident)}</td><td>${x.games?`<span class="bad">${x.games} game${x.games>1?"s":""}</span>`:`<span class="muted">amende</span>`}${x.cut?` <span class="chip bad" title="His team parted ways with him after this incident">cut</span>`:""}</td></tr>`).join("")}</table>`;
}
/* cellule de statistique : même nombre de décimales dans une colonne (taux et moyennes à 1 décimale, totaux entiers) */
function statCell(v,key){
  if(v==null||v==="")return "-";
  const x=Number(v);if(!Number.isFinite(x))return esc(String(v));
  return /rating|pct|avg|per_|rate/.test(key)||!Number.isInteger(x)?x.toFixed(1):String(x);
}
