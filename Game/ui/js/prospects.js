/* ---------- Draft Prospects : la classe de la prochaine draft vue par vos scouts, avec liste de suivi (Game/prospect_view.py) ---------- */
const PR={position:"",q:"",watch:false,data:null};
async function vProspects(){
  const qs=[["position",PR.position],["q",PR.q],["watch",PR.watch?"1":""]].filter(x=>x[1]).map(x=>x[0]+"="+encodeURIComponent(x[1])).join("&");
  const d=PR.data=await api("/api/prospects"+(qs?"?"+qs:""));
  if(!d.available){$("#main").innerHTML=`<div class="card muted">${esc(d.reason)}</div>`;return}
  try{PD.data=await api("/api/predraft")}catch(e){PD.data={available:false}}
  await calLoad();
  drawProspects();
}
/* ---------- calendrier pré-draft : Senior Bowl, Shrine Bowl, Combine, Pro Days, workouts (Game/predraft.py) ---------- */
const PD={data:null,sel:[],ev:null,q:""};
function predraftCard(){
  const d=PD.data;if(!d||!d.available)return"";
  const cur=d.events.find(e=>e.status==="current");
  if(PD.ev!==(cur&&cur.id)){PD.ev=cur&&cur.id;PD.sel=cur?[...cur.picks]:[];PD.q=""}
  const calCur=calCurrent(), strip=calStrip().replace(/<button class="btn primary"[^>]*>[^<]*<\/button>/,"");
  if(!cur)return strip+`<div class="card"><h2 class="mb6 mt0">Scouting</h2><p class="muted">Round complete: your scouts have seen everything. Time for the draft.</p></div>`;
  if(!calCur||calCur.id!==cur.id)return strip+`<div class="card"><h2 class="mb6 mt0">Scouting: ${esc(cur.name)}</h2><p class="muted">${esc(cur.text)}</p>
    <p class="muted">This event has not happened yet. Current calendar step: <b>${esc(calCur?calCur.label:"—")}</b>.</p>${calCur?`<button class="btn primary" onclick="calNext()">Complete: ${esc(calCur.label)} ▶</button>`:""}</div>`;
  if(cur.kind==="auto")return strip+`<div class="card"><h2 class="mb6 mt0">Scouting: ${esc(cur.name)}</h2>
    <p class="muted mb8 mt0">${esc(cur.text)} ${cur.invited} visitors.</p><button class="btn primary" onclick="pdNext()">Next Step: ${esc(cur.name)} ▶</button></div>`;
  return strip+`<div class="card"><h2 class="mb6 mt0">Scouting: ${esc(cur.name)}</h2>
    <p class="muted mb8 mt0">${esc(cur.text)} <span id="pdBudget">${pdBudget(cur)}</span></p>
    <div class="row" style="gap:8px;margin-bottom:6px"><input placeholder="Filter" value="${esc(PD.q)}" oninput="pdFilter(this.value)" style="width:160px">
      <button class="btn" onclick="pdSave()">Save pick</button><button class="btn primary" onclick="pdNext()">Next Step: ${esc(cur.name)} ▶</button></div>
    <div id="pdOpts" style="max-height:200px;overflow:auto;display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:2px 12px">${pdOptions(cur)}</div></div>`;
}
/* budget et liste se mettent à jour sur place (pas de redessin de la page : le champ de filtre garde le curseur, la liste sa position) */
function pdCurrent(){return PD.data.events.find(e=>e.status==="current")}
function pdBudget(cur){
  const used=PD.sel.length*cur.cost;
  return`Budget <b class="${used>cur.budget?"bad":""}">${used} / ${cur.budget}</b> points (${cur.cost} by ${cur.kind==="position"?"position":cur.kind==="college"?"college":"player"}, +${cur.reps} session${cur.reps>1?"s":""}).`;
}
function pdOptions(cur){
  const q=PD.q.toLowerCase(), opts=cur.options.filter(o=>!q||(o.name+" "+(o.college||"")+" "+(o.position||"")).toLowerCase().includes(q)||PD.sel.includes(String(o.id)));
  const label=o=>cur.kind==="player"||cur.kind==="visit"?`<b>#${o.rank}</b> ${esc(o.name)} <span class="muted">${esc(o.position)} · ${esc(o.college)}</span>`:`${esc(o.name)} <span class="muted">(${o.count})</span>`;
  return opts.slice(0,150).map(o=>`<label><input type="checkbox" value="${esc(String(o.id))}" ${PD.sel.includes(String(o.id))?"checked":""} onchange="pdToggle(this.value,this.checked,this)"> ${label(o)}</label>`).join("");
}
function pdFilter(v){PD.q=v;$("#pdOpts").innerHTML=pdOptions(pdCurrent())}
function pdToggle(id,on,box){const c=pdCurrent();if(on&&(PD.sel.length+1)*c.cost>c.budget){if(box)box.checked=false;return toast("No scouting points left for this step: remove a target first",true)}
  PD.sel=on?[...PD.sel,id]:PD.sel.filter(x=>x!==id);$("#pdBudget").innerHTML=pdBudget(pdCurrent())}
async function pdSave(){const cur=PD.data.events.find(e=>e.status==="current");try{PD.data=await api("/api/predraft_pick",{event:cur.id,targets:PD.sel});PD.ev=null;drawProspects();toast("Selection Saved")}catch(e){toast(e.message,true)}}
async function pdNext(){
  const cur=PD.data.events.find(e=>e.status==="current");
  try{if(cur.kind!=="auto")PD.data=await api("/api/predraft_pick",{event:cur.id,targets:PD.sel});PD.data=await api("/api/predraft_next",{});PD.ev=null;toast(cur.name+" finished");vProspects()}catch(e){toast(e.message,true)}
}
function drawProspects(){
  const d=PR.data, rows=d.prospects;
  const sel=`<select onchange="PR.position=this.value;vProspects()"><option value="">All positions</option>${d.positions.map(p=>`<option ${p===PR.position?"selected":""}>${p}</option>`).join("")}</select>`;
  $("#main").innerHTML=predraftCard()+`<div class="card"><div class="row"><h2 class="m0">Draft Prospects ${d.draft_year}</h2>
      <span class="muted">${d.total} prospects · ${d.watched} suivi${d.watched>1?"s":""}</span>
      <span class="row" style="gap:4px">${[1,2,3,4,5].map(t=>`<span class="chip" title="${esc(TIER_TXT[t])}">P${t} · ${d.by_tier[t]||0}</span>`).join("")}</span>
      <span class="row ml-auto">${sel}<input id="prq" placeholder="Name or college" value="${esc(PR.q)}" onkeydown="if(event.key==='Enter'){PR.q=this.value;vProspects()}" style="width:180px">
      <button class="btn ${PR.watch?"primary":""}" onclick="PR.watch=!PR.watch;vProspects()">★ My Favorites</button></span></div>
    <p class="muted" style="margin:8px 0 0;font-size:12px">Your knowledge of each prospect advances by <b>paliers</b> : <b>1</b> overall grade (letter) · <b>2</b> overall potential (letter) · <b>3</b> first estimation of all grades · <b>4</b> refined estimate · <b>5</b> hidden attributes (drive, learning, durability, consistency, clutch, character).
      Letters can be off by one or two notches. Each scouting session on a player (or, slower, on their position) raises their tier (<a class="pl" onclick="go('scouting')">Monday coaches meeting</a>). The best prospects, already known to the public, go higher. The rank is that of <i>votre</i> table as your scouts perceive it.</p></div>
    <div class="card">${rows.length?table([
      {h:"★",f:r=>`<a class="star ${r.watch?"on":""}" title="${r.watch?"Stop following":"Follow Prospect"}" onclick="toggleWatch('${r.player_id}',${!r.watch})">${r.watch?"★":"☆"}</a>`},
      {h:"#",k:"rank",num:1},{h:"Player",k:"name",f:r=>`<a class="pl" onclick="showPlayer('${r.player_id}')">${esc(r.name)}</a>${r.story?storyChip(r.story):r.nick?` <span class="muted fs12">“${esc(r.nick)}”</span>`:""}${r.press!=null?` <span class="chip" title="One of the eight prospects the press follows this year">${r.press>=72?"📰 Hyped":"📰"}</span>`:""}`},
      {h:"Pos",k:"position",f:r=>posTag(r.position)},{h:"College",k:"college"},{h:"Age",k:"age",num:1},{h:"Prod.",k:"production",num:1,f:r=>num(r.production,0)},
      {h:"Tier",k:"tier",f:r=>tierDots(r.tier)},
      {h:"Grade",k:"grade",num:1,f:r=>r.known?gr(r.grade):letterTag(r.letter)},{h:"Pot.",k:"potential",num:1,f:r=>r.known?gr(r.potential):(r.pot_letter?letterTag(r.pot_letter):"")},
      {h:"40 yd",k:"forty",num:1,f:r=>r.forty?`<span title="Combine / Pro Day">${r.forty}</span>`:""},{h:"Med.",k:"medical",f:r=>r.medical?`<span class="chip ${LVL_COL(r.medical)}">${esc(r.medical)}</span>`:""},
      {h:"Int.",k:"interviewed",f:r=>r.interviewed?"✓":""},
      {h:"Total",k:"final",num:1,f:r=>r.known?gr(r.final):""},
      {h:"Profile",k:"incident_tag",f:r=>sevTag("inj",r.injury_tag,`${r.injuries} injury(ies) this season (${r.games_missed} Missed game(s)): maybe just bad luck`)+" "+sevTag("inc",r.incident_tag,`${r.incidents} Incident(s) in his file: open his card`)}],
      rows,"prospects"):`<p class="muted">${PR.watch?"No tracked prospects: click ☆ next to a player.":"No prospects match."}</p>`}</div>`;
}
async function toggleWatch(pid,on){
  try{await api("/api/prospect_watch",{player_id:pid,on});const r=PR.data.prospects.find(x=>x.player_id===pid);if(r)r.watch=on;PR.data.watched+=on?1:-1;
    if(PR.watch&&!on)PR.data.prospects=PR.data.prospects.filter(x=>x.player_id!==pid);drawProspects()}catch(e){toast(e.message,true)}
}
