/* ---------- Pré-saison : training camp + 3 matchs, observation des rookies / jeunes recrutés (Game/preseason.py) ---------- */
async function vPreseason(){
  const p=await api("/api/preseason");
  if(!p.available){$("#main").innerHTML=`<div class="card muted">${esc(p.reason||"")}</div>`;return}
  const steps=p.steps.map(s=>`<span class="chip ${s.state==="done"?"good":s.state==="current"?"warn":""}">${s.state==="done"?"✔ ":""}${esc(s.label)}</span>`).join(" ");
  const left=p.budget-p.spent;
  const rows=p.players.map(x=>`<tr><td>${posTag(x.position)}</td><td><a class="pl" onclick="showPlayer('${x.player_id}')">${esc(x.name)}</a> ${x.mine?"":'<span class="chip">Agent libre</span>'}</td><td class="num">${x.age}</td>
    <td>${esc(x.tier_name)}</td><td class="num">${esc(x.letter||"?")}${x.pot_letter?` <span class="muted">/ ${esc(x.pot_letter)}</span>`:""}</td><td class="num muted">${x.observed}/${p.max_observations}</td>
    <td class="num">${p.can_scout&&!p.finished?`<button class="btn" ${left<p.cost||x.observed>=p.max_observations?"disabled":""} onclick="preseasonObserve('${x.player_id}')">Observer (${p.cost} pts)</button>`:""}</td></tr>`).join("");
  const log=p.log.length?p.log.slice().reverse().map(l=>`<div><b>${esc(l.step)}</b> : ${l.changes.length?l.changes.map(c=>`${esc(c.name)} (${esc(c.position)}) palier ${c.from}→${c.to}`).join(", "):'<span class="muted">aucun changement de palier</span>'}</div>`).join(""):'<p class="muted">Aucune étape jouée.</p>';
  $("#main").innerHTML=`<div class="card"><h2>Pré-saison ${S.year}</h2><div class="row" style="gap:6px">${steps}</div>
    <p class="muted">Chaque étape révèle un peu plus vos rookies. Observez de près les joueurs qui vous intéressent (dont les agents libres non draftés) pour qu'ils passent les paliers de connaissance avant de couper.</p>
    <p class="row"><b>Budget d'observation : ${left}/${p.budget} pts</b> <button class="btn primary" onclick="nextStep()">${p.finished?"Commencer la saison":"Étape suivante"}</button></p></div>
    <div class="card"><h2>Joueurs à découvrir</h2>${rows?`<table class="scores"><tr><th>Pos</th><th>Joueur</th><th class="num">Âge</th><th>Connaissance</th><th class="num">Note</th><th class="num">Obs.</th><th></th></tr>${rows}</table>`:'<p class="muted">Tous vos rookies sont déjà entièrement connus.</p>'}</div>
    <div class="card"><h2>Journal</h2>${log}</div>`;
}
async function preseasonObserve(id){
  try{const r=await api("/api/preseason_observe",{player_id:id});toast(r.tier_after>r.tier_before?"Nouveau palier atteint !":"Observation enregistrée");await vPreseason()}catch(e){toast(e.message,true)}
}
async function preseasonAdvance(){
  try{const r=await api("/api/preseason_advance",{});toast(r.step+" : "+(r.changes.length?r.changes.length+" joueur(s) mieux connus":"rien de nouveau"));await vPreseason()}catch(e){toast(e.message,true)}
}
