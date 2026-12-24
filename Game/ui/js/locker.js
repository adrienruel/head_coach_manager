/* ---------- Vestiaire : cohésion d'équipe, moral, capitaines (Game/chemistry.py) ---------- */
const CHEM_LABELS={results:"Recent results",morale:"Starters' Morale",coaches:"Staff (team chemistry)",leaders:"Locker room leadership"};
function chemColor(v){return v>=70?"var(--good)":v>=50?"var(--warn)":"var(--bad)"}
async function vLocker(){
  const d=await api("/api/locker_room"); cache.locker=d;
  const c=d.chemistry;
  const comp=c?`<div class="card"><div class="row"><h2 class="m0">Team chemistry</h2><b style="font-size:28px;color:${chemColor(c.chemistry)}">${Math.round(c.chemistry)}</b>${d.league.rank?`<span class="muted">#${d.league.rank} of ${d.league.teams}</span>`:""}</div>
    <p class="muted fs12">It gives up to ±1 attribute points to all your players in the game. Individual morale and game momentum play an additional role: sensitive players react more strongly to outcomes, touchdowns, and turnovers.</p>
    ${Object.entries(CHEM_LABELS).map(([k,n])=>`<div class="bar"><span class="l" style="width:180px">${n}</span><div class="t"><i class="cur" style="width:${c[k]}%;background:${chemColor(c[k])}"></i></div><b style="width:32px;text-align:right">${Math.round(c[k])}</b></div>`).join("")}
    ${c.trouble>0?`<p class="bad my4">Roster troublemakers: −${c.trouble}</p>`:""}${c.injury_pen>0.5?`<p class="bad my4">Loss of key players due to injury: −${c.injury_pen.toFixed(1)}</p>`:""}${c.building>0?`<p class="good my4">Team building this week: +${c.building}</p>`:""}</div>`
    :`<div class="card muted">Cohesion will be calculated after the first game of the season.</div>`;
  const caps=new Set(d.captains);
  const rows=d.players.map(p=>`<tr><td><input type="checkbox" ${caps.has(p.player_id)?"checked":""} onchange="toggleCaptain('${p.player_id}',this.checked)" title="Captain"></td>
    <td>${nameLink(p)}</td><td>${posTag(p.position)}</td><td class="num">${p.age}</td><td class="num">${p.exp}</td>
    <td title="Leadership ~${p.leadership_value}">${p.leadership}</td><td>${p.sensitivity}</td>
    <td class="num"><b style="color:${chemColor(p.morale)}">${p.morale}</b></td><td>${p.trouble?charTag(p.trouble):""}</td></tr>`).join("");
  const reqs=d.requests&&d.requests.length?`<div class="card"><h2 class="mt0">Player requests</h2>${d.requests.map(r=>`<div class="row" style="gap:8px;margin:4px 0"><b>${esc(r.name)}</b> ${posTag(r.position)} <span class="muted">wants to play more${r.share!=null?` (${r.share} % of plays)`:""}</span>${r.says?`<p class="my4" style="flex-basis:100%">${esc(r.says)}</p>`:""}
      <button class="btn primary" onclick="answerRequest('${r.player_id}','promise')" title="Morale +10; he must be a starter within 3 weeks, or he will be furious">Promise playing time</button>
      <button class="btn" onclick="answerRequest('${r.player_id}','earn')" title="Depends on the man: a hard worker likes to hear it, a sensitive one does not">Go and earn it</button>
      <button class="btn" onclick="answerRequest('${r.player_id}','refuse')" title="Morale -5; he won't ask for anything for 4 weeks">Decline</button>
      <button class="btn" onclick="answerRequest('${r.player_id}','later')" title="No effect; he will ask again in a couple of weeks">I will think about it</button></div>`).join("")}</div>`:"";
  $("#main").innerHTML=comp+await speechCard()+reqs+`<div class="card"><div class="row"><h2 class="m0">Captains</h2><span class="muted">${d.captains.length}/${d.max_captains} · ${d.custom?"chosen by you":"automatically selected (best starting leaders)"}</span>
    ${d.custom?`<button class="btn" onclick="resetCaptains()">Revert to auto</button>`:""}</div>
    <p class="muted fs12">A captain with strong leadership boosts team morale, mitigates the effect of troublemakers and bad streaks, and cushions adverse momentum in a game. Leadership comes from the player's personality and experience.</p>
    <div class="tablewrap"><table><thead><tr><th>C</th><th>Player</th><th>Pos</th><th>Age</th><th>Exp.</th><th>Leadership</th><th>Sensitivity</th><th>Morale</th><th>Grade</th></tr></thead><tbody>${rows}</tbody></table></div></div>`;
}
async function toggleCaptain(id,on){
  const cur=new Set(cache.locker.captains); on?cur.add(id):cur.delete(id);
  try{await api("/api/captains_set",{ids:[...cur]});vLocker()}catch(e){toast(e.message,true);vLocker()}
}
async function resetCaptains(){try{await api("/api/captains_set",{ids:[]});vLocker()}catch(e){toast(e.message,true)}}
async function answerRequest(id,answer){try{const r=await api("/api/locker_request",{player_id:id,answer});vLocker();
  if(r.line){$("#modalBox").innerHTML=`<div class="told"><p class="line">${esc(r.line)}</p><button class="btn primary" onclick="closeModal()">Continue</button></div>`;$("#modal").style.display="flex";$("#modalBox .btn").focus()}}catch(e){toast(e.message,true)}}
