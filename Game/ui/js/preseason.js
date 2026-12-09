/* ---------- Pré-saison : training camp + 3 matchs, observation des rookies / jeunes recrutés (Game/preseason.py) ---------- */
async function vPreseason(){
  const p=await api("/api/preseason");
  if(!p.available){$("#main").innerHTML=`<div class="card muted">${esc(p.reason||"")}</div>`;return}
  const steps=p.steps.map(s=>`<span class="chip ${s.state==="done"?"good":s.state==="current"?"warn":""}">${s.state==="done"?"✔ ":""}${esc(s.label)}</span>`).join(" ");
  const left=p.budget-p.spent;
  const rows=p.players.map(x=>`<tr><td>${posTag(x.position)}</td><td><a class="pl" onclick="showPlayer('${x.player_id}')">${esc(x.name)}</a> ${x.mine?"":'<span class="chip">Free agent</span>'}</td><td class="num">${x.age}</td>
    <td>${esc(x.tier_name)}</td><td class="num">${esc(x.letter||"?")}${x.pot_letter?` <span class="muted">/ ${esc(x.pot_letter)}</span>`:""}</td><td class="num muted">${x.observed}/${p.max_observations}</td>
    <td class="num">${p.can_scout&&!p.finished?`<button class="btn" ${left<p.cost||x.observed>=p.max_observations?"disabled":""} onclick="preseasonObserve('${x.player_id}')">Observe (${p.cost} pts)</button>`:""}</td></tr>`).join("");
  const log=p.log.length?p.log.slice().reverse().map(l=>`<div><b>${esc(l.step)}</b> : ${l.changes.length?l.changes.map(c=>`${esc(c.name)} (${esc(c.position)}) Tier ${c.from}→${c.to}`).join(", "):'<span class="muted">no tier change</span>'}</div>`).join(""):'<p class="muted">No plays made.</p>';
  $("#main").innerHTML=`<div class="card"><h2>Preseason ${S.year}</h2><div class="row" style="gap:6px">${steps}</div>
    <p class="muted">Each step reveals more about your rookies. Keep a close eye on the players you are interested in (including undrafted free agents) so they can pass the knowledge tiers before you cut them.</p>
    <p class="row"><b>Scouting budget: ${left}/${p.budget} pts</b> <button class="btn primary" onclick="nextStep()">${p.finished?"Start season":"Next step"}</button></p></div>
    <div class="card"><h2>Players to Discover</h2>${rows?`<table class="scores"><tr><th>Pos</th><th>Player</th><th class="num">Age</th><th>Knowledge</th><th class="num">Grade</th><th class="num">Obs.</th><th></th></tr>${rows}</table>`:'<p class="muted">All your rookies are already fully known.</p>'}</div>
    <div class="card"><h2>Journal</h2>${log}</div>`;
}
async function preseasonObserve(id){
  try{const r=await api("/api/preseason_observe",{player_id:id});toast(r.tier_after>r.tier_before?"New tier reached!":"Observation recorded");await vPreseason()}catch(e){toast(e.message,true)}
}
async function preseasonAdvance(){
  try{const r=await api("/api/preseason_advance",{});toast(r.step+" : "+(r.changes.length?r.changes.length+" best known player(s)":"nothing new"));await vPreseason()}catch(e){toast(e.message,true)}
}
