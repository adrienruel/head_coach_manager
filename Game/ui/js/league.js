/* ---------- Équipes de la ligue : effectif d'une autre équipe, avec VOTRE évaluation des joueurs ---------- */
const TM={team:null,list:null,pos:"",q:""};
const ALL="*";
async function vTeams(){
  if(!TM.list)TM.list=await api("/api/teams");
  if(!TM.team)TM.team=TM.list.find(t=>t!==S.team)||S.team;
  if(TM.team===ALL)return vLeagueAll();
  $("#main").innerHTML=`<div class="card muted">Loading...</div>`;
  const d=await api("/api/league_team?team="+encodeURIComponent(TM.team));
  const cols=[{h:"Player",k:"name",f:nameLink},{h:"Pos",k:"position",f:r=>posTag(r.position)},{h:"Age",k:"age",num:1},
    {h:"My grade",k:"grade",num:1,f:r=>gr(r.grade)},{h:"Salary",k:"salary",num:1,f:r=>money(r.salary)},
    {h:"Yrs",k:"years",num:1,f:r=>r.years},{h:"Status",f:r=>flagTags(r)||`<span class="muted">–</span>`}];
  const picks=d.picks.map(p=>`<span class="chip" title="Trade value: ${p.value} points">${esc(p.label)} <span class="muted">${p.value} pts</span></span>`).join(" ");
  $("#main").innerHTML=`<div class="card"><div class="row"><h2 class="m0">League teams</h2>
      <select onchange="TM.team=this.value;vTeams()"><option value="${ALL}">All league</option>${TM.list.map(t=>`<option ${t===TM.team?"selected":""}>${esc(t)}</option>`).join("")}</select>
      ${d.is_me?"":`<button class="btn" onclick="TR.team='${esc(TM.team)}';go('trade')">Propose a trade</button>`}</div>
    <p class="muted">${esc(d.mode.detail||d.mode.label)} · Payroll ${money(d.payroll)} / cap ${money(d.cap)}${d.gm?` · GM ${esc(d.gm.name)} (negotiation ${d.gm.negotiation}, trading ${d.gm.trading})`:""}</p>
    <p class="muted">"My grade" is your scouts' evaluation, not the actual grade: it can be wrong.</p></div>
    <div class="card"><h2>Roster (${d.players.length})</h2>${table(cols,d.players,"tm_roster")}</div>
    <div class="card"><h2>Picks held (${d.picks.length})</h2><p>${picks||'<span class="muted">None</span>'}</p></div>`;
}

/* ---------- Toute la ligue : tous les joueurs sous contrat, triés par note, 50 par page (tri, filtre et pagination côté serveur) ---------- */
const LA={sort:"grade",desc:1,offset:0};
function laSort(c){if(!c)return;LA.desc=LA.sort===c?-LA.desc:(c==="name"||c==="team"||c==="position"?-1:1);LA.sort=c;LA.offset=0;vLeagueAll()}
function laPage(o){LA.offset=Math.max(0,o);vLeagueAll()}
async function vLeagueAll(){
  const d=await api(`/api/league_all?pos=${encodeURIComponent(TM.pos)}&q=${encodeURIComponent(TM.q.trim())}&sort=${LA.sort}&desc=${LA.desc===1?1:0}&offset=${LA.offset}`);
  const th=(h,k,num)=>`<th class="${num?"num":""}" onclick="laSort('${k}')">${h}${LA.sort===k?(LA.desc===1?" ▼":" ▲"):""}</th>`;
  const body=d.players.map(r=>`<tr><td>${nameLink(r)}</td><td>${esc(r.team)}</td><td>${posTag(r.position)}</td><td class="num">${r.age}</td><td class="num">${gr(r.grade)}</td><td class="num">${gr(r.potential)}</td><td class="num">${gr(r.final)}</td><td class="num">${money(r.salary)}</td><td class="num">${r.years}</td><td>${flagTags(r)||`<span class="muted">–</span>`}</td></tr>`).join("");
  const last=Math.min(d.total,d.offset+d.players.length), many=d.total>d.limit;
  const nav=`<div class="row"><span class="muted">${d.total?d.offset+1:0}–${last} of ${d.total}</span>
    <button class="btn" ${d.offset?"":"disabled"} onclick="laPage(${d.offset-d.limit})">← Previous 50</button>
    <button class="btn" ${last<d.total?"":"disabled"} onclick="laPage(${d.offset+d.limit})">Next 50 →</button></div>`;
  
  $("#main").innerHTML=`<div class="card"><div class="row"><h2 class="m0">League teams</h2>
      <select onchange="TM.team=this.value;vTeams()"><option value="${ALL}" selected>All league</option>${TM.list.map(t=>`<option>${esc(t)}</option>`).join("")}</select>
      <select onchange="TM.pos=this.value;LA.offset=0;vLeagueAll()"><option value="">All positions</option>${POS.map(p=>`<option ${p===TM.pos?"selected":""}>${p}</option>`).join("")}</select>
      <input id="tmq" placeholder="Name or team" value="${esc(TM.q)}" oninput="TM.q=this.value;LA.offset=0;clearTimeout(TM.t);TM.t=setTimeout(()=>{vLeagueAll().then(()=>{const e=$('#tmq');e.focus();e.setSelectionRange(e.value.length,e.value.length)})},300)"></div>
    <p class="muted">Grade (current level), Pot. (potential) and Final (overall value) are your evaluation (your scouts), not the actual values: they can be wrong. Click a column to sort.</p>${nav}</div>
    <div class="card"><div class="tablewrap"><table><thead><tr>${th("Player","name")}${th("Team","team")}${th("Pos","position")}${th("Age","age",1)}${th("Grade","grade",1)}${th("Pot.","potential",1)}${th("Final","final",1)}${th("Salary","salary",1)}${th("Yrs","years",1)}<th>Status</th></tr></thead><tbody>${body}</tbody></table></div>${many?nav:""}</div>`;
}
