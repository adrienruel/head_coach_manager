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
  if(!cur)return strip+`<div class="card"><h2 style="margin:0 0 6px">Scouting</h2><p class="muted">Tournée terminée : vos scouts ont tout vu. Place à la draft.</p></div>`;
  if(!calCur||calCur.id!==cur.id)return strip+`<div class="card"><h2 style="margin:0 0 6px">Scouting : ${esc(cur.name)}</h2><p class="muted">${esc(cur.text)}</p>
    <p class="muted">Cet événement n'a pas encore lieu. Étape en cours du calendrier : <b>${esc(calCur?calCur.label:"—")}</b>.</p>${calCur?`<button class="btn primary" onclick="calNext()">Suivant : ${esc(calCur.label)} ▶</button>`:""}</div>`;
  if(cur.kind==="auto")return strip+`<div class="card"><h2 style="margin:0 0 6px">Scouting : ${esc(cur.name)}</h2>
    <p class="muted" style="margin:0 0 8px">${esc(cur.text)} ${cur.invited} invités.</p><button class="btn primary" onclick="pdNext()">Étape suivante : ${esc(cur.name)} ▶</button></div>`;
  return strip+`<div class="card"><h2 style="margin:0 0 6px">Scouting : ${esc(cur.name)}</h2>
    <p class="muted" style="margin:0 0 8px">${esc(cur.text)} <span id="pdBudget">${pdBudget(cur)}</span></p>
    <div class="row" style="gap:8px;margin-bottom:6px"><input placeholder="Filtrer" value="${esc(PD.q)}" oninput="pdFilter(this.value)" style="width:160px">
      <button class="btn" onclick="pdSave()">Enregistrer le choix</button><button class="btn primary" onclick="pdNext()">Étape suivante : ${esc(cur.name)} ▶</button></div>
    <div id="pdOpts" style="max-height:200px;overflow:auto;display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:2px 12px">${pdOptions(cur)}</div></div>`;
}
/* budget et liste se mettent à jour sur place (pas de redessin de la page : le champ de filtre garde le curseur, la liste sa position) */
function pdCurrent(){return PD.data.events.find(e=>e.status==="current")}
function pdBudget(cur){
  const used=PD.sel.length*cur.cost;
  return`Budget <b class="${used>cur.budget?"bad":""}">${used} / ${cur.budget}</b> points (${cur.cost} par ${cur.kind==="position"?"poste":cur.kind==="college"?"université":"joueur"}, +${cur.reps} séance${cur.reps>1?"s":""}).`;
}
function pdOptions(cur){
  const q=PD.q.toLowerCase(), opts=cur.options.filter(o=>!q||(o.name+" "+(o.college||"")+" "+(o.position||"")).toLowerCase().includes(q)||PD.sel.includes(String(o.id)));
  const label=o=>cur.kind==="player"||cur.kind==="visit"?`<b>#${o.rank}</b> ${esc(o.name)} <span class="muted">${esc(o.position)} · ${esc(o.college)}</span>`:`${esc(o.name)} <span class="muted">(${o.count})</span>`;
  return opts.slice(0,150).map(o=>`<label><input type="checkbox" value="${esc(String(o.id))}" ${PD.sel.includes(String(o.id))?"checked":""} onchange="pdToggle(this.value,this.checked)"> ${label(o)}</label>`).join("");
}
function pdFilter(v){PD.q=v;$("#pdOpts").innerHTML=pdOptions(pdCurrent())}
function pdToggle(id,on){PD.sel=on?[...PD.sel,id]:PD.sel.filter(x=>x!==id);$("#pdBudget").innerHTML=pdBudget(pdCurrent())}
async function pdSave(){const cur=PD.data.events.find(e=>e.status==="current");try{PD.data=await api("/api/predraft_pick",{event:cur.id,targets:PD.sel});PD.ev=null;drawProspects();toast("Choix enregistré")}catch(e){toast(e.message,true)}}
async function pdNext(){
  const cur=PD.data.events.find(e=>e.status==="current");
  try{if(cur.kind!=="auto")PD.data=await api("/api/predraft_pick",{event:cur.id,targets:PD.sel});PD.data=await api("/api/predraft_next",{});PD.ev=null;toast(cur.name+" terminé");vProspects()}catch(e){toast(e.message,true)}
}
function drawProspects(){
  const d=PR.data, rows=d.prospects;
  const sel=`<select onchange="PR.position=this.value;vProspects()"><option value="">Tous les postes</option>${d.positions.map(p=>`<option ${p===PR.position?"selected":""}>${p}</option>`).join("")}</select>`;
  $("#main").innerHTML=predraftCard()+`<div class="card"><div class="row"><h2 style="margin:0">Draft Prospects ${d.draft_year}</h2>
      <span class="muted">${d.total} prospects · ${d.watched} suivi${d.watched>1?"s":""}</span>
      <span class="row" style="gap:4px">${[1,2,3,4,5].map(t=>`<span class="chip" title="${esc(TIER_TXT[t])}">P${t} · ${d.by_tier[t]||0}</span>`).join("")}</span>
      <span class="row" style="margin-left:auto">${sel}<input id="prq" placeholder="Nom ou université" value="${esc(PR.q)}" onkeydown="if(event.key==='Enter'){PR.q=this.value;vProspects()}" style="width:180px">
      <button class="btn ${PR.watch?"primary":""}" onclick="PR.watch=!PR.watch;vProspects()">★ Mes suivis</button></span></div>
    <p class="muted" style="margin:8px 0 0;font-size:12px">Votre connaissance de chaque prospect avance par <b>paliers</b> : <b>1</b> note globale (lettre) · <b>2</b> potentiel global (lettre) · <b>3</b> première estimation de toutes les notes · <b>4</b> estimation affinée · <b>5</b> attributs cachés (drive, learning, durabilité, régularité, clutch, caractère).
      Les lettres peuvent se tromper d'un ou deux crans. Chaque séance de scouting sur un joueur (ou, moins vite, sur son poste) fait monter son palier (<a class="pl" onclick="go('scouting')">coaches meeting du lundi</a>). Les meilleurs prospects, déjà connus du public, partent plus haut. Le rang est celui de <i>votre</i> tableau tel que vos scouts le perçoivent.</p></div>
    <div class="card">${rows.length?table([
      {h:"★",f:r=>`<a class="star ${r.watch?"on":""}" title="${r.watch?"Ne plus suivre":"Suivre ce prospect"}" onclick="toggleWatch('${r.player_id}',${!r.watch})">${r.watch?"★":"☆"}</a>`},
      {h:"#",k:"rank",num:1},{h:"Joueur",k:"name",f:r=>`<a class="pl" onclick="showPlayer('${r.player_id}')">${esc(r.name)}</a>`},
      {h:"Pos",k:"position",f:r=>posTag(r.position)},{h:"Université",k:"college"},{h:"Âge",k:"age",num:1},{h:"Prod.",k:"production",num:1,f:r=>num(r.production,0)},
      {h:"Palier",k:"tier",f:r=>tierDots(r.tier)},
      {h:"Note",k:"grade",num:1,f:r=>r.known?gr(r.grade):letterTag(r.letter)},{h:"Pot.",k:"potential",num:1,f:r=>r.known?gr(r.potential):(r.pot_letter?letterTag(r.pot_letter):"")},
      {h:"40 yd",k:"forty",num:1,f:r=>r.forty?`<span title="Combine / Pro Day">${r.forty}</span>`:""},{h:"Méd.",k:"medical",f:r=>r.medical?`<span class="chip ${LVL_COL(r.medical)}">${esc(r.medical)}</span>`:""},
      {h:"Int.",k:"interviewed",f:r=>r.interviewed?"✓":""},
      {h:"Total",k:"final",num:1,f:r=>r.known?gr(r.final):""},
      {h:"Dossier",k:"incident_tag",f:r=>sevTag("inj",r.injury_tag,`${r.injuries} blessure(s) cette saison (${r.games_missed} match(s) manqué(s)) : peut-être juste de la malchance`)+" "+sevTag("inc",r.incident_tag,`${r.incidents} incident(s) dans son dossier : ouvrez sa fiche`)}],
      rows,"prospects"):`<p class="muted">${PR.watch?"Aucun prospect suivi : cliquez sur ☆ à côté d'un joueur.":"Aucun prospect ne correspond."}</p>`}</div>`;
}
async function toggleWatch(pid,on){
  try{await api("/api/prospect_watch",{player_id:pid,on});const r=PR.data.prospects.find(x=>x.player_id===pid);if(r)r.watch=on;PR.data.watched+=on?1:-1;
    if(PR.watch&&!on)PR.data.prospects=PR.data.prospects.filter(x=>x.player_id!==pid);drawProspects()}catch(e){toast(e.message,true)}
}
