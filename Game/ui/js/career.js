/* ---------- Mode Carrière : réputation, objectifs, responsabilités, offres d'autres clubs (Game/oc_career.py) ---------- */
async function vCareer(){
  const c=CAREER||await api("/api/career");
  if(!c.enabled){$("#main").innerHTML=`<div class="card muted">Ce mode n'est pas une carrière.</div>`;return}
  const rep=c.reputation, next=c.next;
  const objectives=c.objectives.length?`<table class="scores">${c.objectives.map(o=>`<tr><td>${o.met===true?"✅":o.met===false?"❌":"🎯"} ${esc(o.label)}</td><td class="num muted">${o.value!==undefined?num(o.value,1):""}</td></tr>`).join("")}</table>
      <p class="muted" style="font-size:12px">${c.objectives_needed} objectifs sur 3 remplis + la réputation requise = promotion à la fin de la saison.</p>`:`<p class="muted">Les objectifs sont fixés au début de la saison.</p>`;
  const offers=c.offers.length?`<div class="card" style="border-color:var(--accent)"><h2>📨 Offres</h2><p class="muted">Accepter vous fait changer d'équipe (même partie) ; votre poste actuel est repourvu par l'IA.</p>
      <table class="scores">${c.offers.map(o=>`<tr><td><b>${esc(o.label)}</b><div class="muted" style="font-size:12px">${o.years} ans · ${money(o.salary)} par an${o.last_wins!=null?` · ${o.last_wins} victoires la saison dernière`:""}${o.expected_wins!=null&&o.role==="HC"?` · objectif : ${o.expected_wins} victoires`:""} · valable ${esc(o.expires||"")}</div>${o.club?`<div class="muted" style="font-size:12px">Effectif : attaque ${o.club.offense??"?"} · défense ${o.club.defense??"?"}${o.club.qb?` · QB ${esc(o.club.qb.name)} (${o.club.qb.grade})`:""}${o.club.stars.length?` · stars : ${o.club.stars.map(s=>esc(s.name)+" "+esc(s.position)+" "+s.grade).join(", ")}`:""}</div>`:""}</td><td class="num"><button class="btn primary" onclick="careerAccept('${o.id}')">Accepter</button> <button class="btn" onclick="careerDecline('${o.id}')">Refuser</button></td></tr>`).join("")}</table></div>`:"";
  const history=c.history.length?`<table class="scores"><tr><th>Saison</th><th>Équipe</th><th>Poste</th><th class="num">V</th><th class="num">Pts/m</th><th class="num">Rang</th><th class="num">Obj.</th><th class="num">Réput.</th></tr>${c.history.map(h=>h.event?`<tr><td>${h.year}</td><td colspan="7" class="muted">${esc(h.event)}</td></tr>`
      :`<tr><td>${h.year}</td><td>${esc(h.team)}</td><td>${esc(h.level)}${h.promoted?" ⬆":""}</td><td class="num">${h.wins}</td><td class="num">${num(h.ppg,1)}</td><td class="num">${h.rank}</td><td class="num">${h.met}/3</td><td class="num">${h.reputation} <span class="muted">(${h.delta>0?"+":""}${h.delta})</span></td></tr>`).join("")}</table>`:`<p class="muted">Pas encore de saison jouée.</p>`;
  $("#main").innerHTML=`<div class="card"><div class="row"><h2 style="margin:0">${esc(c.name)}</h2><span class="chip good">${esc(c.level.label)}</span><span class="muted">${esc(c.team)}</span></div>
      <div class="row" style="margin-top:10px;gap:10px"><b>Réputation ${rep}</b><div class="capbar" style="flex:1"><i style="width:${rep}%"></i></div>${next?`<span class="muted">Prochain échelon « ${esc(next.label)} » : réputation ${next.reputation}</span>`:`<span class="muted">Échelon maximal de ce poste : les offres d'autres clubs font avancer.</span>`}</div></div>
    ${offers}
    <div class="grid2"><div class="card"><h2>🎯 Objectifs de la saison</h2>${objectives}</div>
      <div class="card"><h2>🔑 Responsabilités</h2>${c.powers.map(p=>`<div>✔ ${esc(p.label)}</div>`).join("")}${c.locked.length?`<h3 class="muted" style="margin-top:10px">À débloquer</h3>${c.locked.map(p=>`<div class="muted">🔒 ${esc(p.label)}</div>`).join("")}`:""}</div></div>
    <div class="card"><h2>📜 Historique</h2>${history}</div>`;
}
async function careerDecline(id){
  try{await api("/api/career_offer_decline",{id});toast("Offre refusée");cache={};await refresh()}catch(e){toast(e.message,true)}
}
async function careerAccept(id){
  if(!confirm("Accepter cette offre ? Vous quittez votre équipe actuelle."))return;
  try{const r=await api("/api/career_offer",{id});toast(r.label);cache={};await refresh()}catch(e){toast(e.message,true)}
}
