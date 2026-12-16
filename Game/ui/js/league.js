/* ---------- Équipes de la ligue : effectif d'une autre équipe, avec VOTRE évaluation des joueurs ---------- */
const TM={team:null,list:null};
async function vTeams(){
  if(!TM.list)TM.list=await api("/api/teams");
  if(!TM.team)TM.team=TM.list.find(t=>t!==S.team)||S.team;
  $("#main").innerHTML=`<div class="card muted">Loading...</div>`;
  const d=await api("/api/league_team?team="+encodeURIComponent(TM.team));
  const cols=[{h:"Player",k:"name",f:nameLink},{h:"Pos",k:"position",f:r=>posTag(r.position)},{h:"Age",k:"age",num:1},
    {h:"My grade",k:"grade",num:1,f:r=>gr(r.grade)},{h:"Salary",k:"salary",num:1,f:r=>money(r.salary)},
    {h:"Yrs",k:"years",num:1,f:r=>r.years},{h:"Status",f:r=>flagTags(r)||`<span class="muted">–</span>`}];
  const picks=d.picks.map(p=>`<span class="chip" title="Trade value: ${p.value} points">${esc(p.label)} <span class="muted">${p.value} pts</span></span>`).join(" ");
  $("#main").innerHTML=`<div class="card"><div class="row"><h2 class="m0">League teams</h2>
      <select onchange="TM.team=this.value;vTeams()">${TM.list.map(t=>`<option ${t===TM.team?"selected":""}>${esc(t)}</option>`).join("")}</select>
      ${d.is_me?"":`<button class="btn" onclick="TR.team='${esc(TM.team)}';go('trade')">Propose a trade</button>`}</div>
    <p class="muted">${esc(d.mode.detail||d.mode.label)} · Payroll ${money(d.payroll)} / cap ${money(d.cap)}${d.gm?` · GM ${esc(d.gm.name)} (negotiation ${d.gm.negotiation}, trading ${d.gm.trading})`:""}</p>
    <p class="muted">"My grade" is your scouts' evaluation, not the actual grade: it can be wrong.</p></div>
    <div class="card"><h2>Roster (${d.players.length})</h2>${table(cols,d.players,"tm_roster")}</div>
    <div class="card"><h2>Picks held (${d.picks.length})</h2><p>${picks||'<span class="muted">None</span>'}</p></div>`;
}
