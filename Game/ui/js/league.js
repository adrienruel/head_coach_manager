/* ---------- Équipes de la ligue : effectif d'une autre équipe, avec VOTRE évaluation des joueurs ---------- */
const TM={team:null,list:null};
async function vTeams(){
  if(!TM.list)TM.list=await api("/api/teams");
  if(!TM.team)TM.team=TM.list.find(t=>t!==S.team)||S.team;
  $("#main").innerHTML=`<div class="card muted">Chargement...</div>`;
  const d=await api("/api/league_team?team="+encodeURIComponent(TM.team));
  const cols=[{h:"Joueur",k:"name",f:nameLink},{h:"Pos",k:"position",f:r=>posTag(r.position)},{h:"Âge",k:"age",num:1},
    {h:"Ma note",k:"grade",num:1,f:r=>gr(r.grade)},{h:"Salaire",k:"salary",num:1,f:r=>money(r.salary)},
    {h:"Ans",k:"years",num:1,f:r=>r.years+(r.injured_weeks>0?` <span class="bad" title="Blessé : ${r.injured_weeks} sem.">🩹</span>`:"")}];
  const picks=d.picks.map(p=>`<span class="chip">${esc(p.label)} <span class="muted">${p.value}</span></span>`).join(" ");
  $("#main").innerHTML=`<div class="card"><div class="row"><h2 style="margin:0">Équipes de la ligue</h2>
      <select onchange="TM.team=this.value;vTeams()">${TM.list.map(t=>`<option ${t===TM.team?"selected":""}>${esc(t)}</option>`).join("")}</select>
      ${d.is_me?"":`<button class="btn" onclick="TR.team='${esc(TM.team)}';go('trade')">Proposer un échange</button>`}</div>
    <p class="muted">${esc(d.mode.detail||d.mode.label)} · Masse salariale ${money(d.payroll)} / plafond ${money(d.cap)}${d.gm?` · GM ${esc(d.gm.name)} (négociation ${d.gm.negotiation}, échanges ${d.gm.trading})`:""}</p>
    <p class="muted">« Ma note » est votre évaluation (vos scouts), pas la note réelle : elle peut se tromper.</p></div>
    <div class="card"><h2>Effectif (${d.players.length})</h2>${table(cols,d.players,"tm_roster")}</div>
    <div class="card"><h2>Picks détenus (${d.picks.length})</h2><p>${picks||'<span class="muted">Aucun</span>'}</p></div>`;
}
