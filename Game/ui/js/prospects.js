/* ---------- Draft Prospects : la classe de la prochaine draft vue par vos scouts, avec liste de suivi (Game/prospect_view.py) ---------- */
const PR={position:"",q:"",watch:false,data:null};
async function vProspects(){
  const qs=[["position",PR.position],["q",PR.q],["watch",PR.watch?"1":""]].filter(x=>x[1]).map(x=>x[0]+"="+encodeURIComponent(x[1])).join("&");
  const d=PR.data=await api("/api/prospects"+(qs?"?"+qs:""));
  if(!d.available){$("#main").innerHTML=`<div class="card muted">${esc(d.reason)}</div>`;return}
  drawProspects();
}
function drawProspects(){
  const d=PR.data, rows=d.prospects;
  const sel=`<select onchange="PR.position=this.value;vProspects()"><option value="">Tous les postes</option>${d.positions.map(p=>`<option ${p===PR.position?"selected":""}>${p}</option>`).join("")}</select>`;
  $("#main").innerHTML=`<div class="card"><div class="row"><h2 style="margin:0">Draft Prospects ${d.draft_year}</h2>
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
      {h:"Total",k:"final",num:1,f:r=>r.known?gr(r.final):""},
      {h:"Dossier",k:"incident_tag",f:r=>sevTag("inj",r.injury_tag,`${r.injuries} blessure(s) cette saison (${r.games_missed} match(s) manqué(s)) : peut-être juste de la malchance`)+" "+sevTag("inc",r.incident_tag,`${r.incidents} incident(s) dans son dossier : ouvrez sa fiche`)}],
      rows,"prospects"):`<p class="muted">${PR.watch?"Aucun prospect suivi : cliquez sur ☆ à côté d'un joueur.":"Aucun prospect ne correspond."}</p>`}</div>`;
}
async function toggleWatch(pid,on){
  try{await api("/api/prospect_watch",{player_id:pid,on});const r=PR.data.prospects.find(x=>x.player_id===pid);if(r)r.watch=on;PR.data.watched+=on?1:-1;
    if(PR.watch&&!on)PR.data.prospects=PR.data.prospects.filter(x=>x.player_id!==pid);drawProspects()}catch(e){toast(e.message,true)}
}
