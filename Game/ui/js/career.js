/* ---------- Mode Carrière : réputation, objectifs, responsabilités, offres d'autres clubs (Game/oc_career.py) ---------- */
const TERM_PREMIUM={1:1.30,2:1.15,3:1.00,4:0.92,5:0.85};      // comme Game/job_market.TERM_PREMIUM
async function vCareer(){
  const c=CAREER||await api("/api/career");
  if(!c.enabled){$("#main").innerHTML=`<div class="card muted">This mode is not a career.</div>`;return}
  const rep=c.reputation, next=c.next;
  const objectives=c.objectives.length?`<table class="scores">${c.objectives.map(o=>`<tr><td>${o.met===true?"✅":o.met===false?"❌":"🎯"} ${esc(o.label)}</td><td class="num muted">${o.value!==undefined?num(o.value,1):""}</td></tr>`).join("")}</table>
      <p class="muted" style="font-size:12px">${c.objectives_needed} 3 filled goals + required reputation = promotion at the end of the season.</p>`:`<p class="muted">Goals are set at the start of the season.</p>`;
  const offers=c.offers.length?`<div class="card" style="border-color:var(--accent)"><h2>📨 Offers</h2><p class="muted">Accepting makes you change teams (same game); your current spot is filled by the AI.</p>
      <table class="scores">${c.offers.map(o=>`<tr><td><b>${esc(o.label)}</b><div class="muted" style="font-size:12px">${o.years} yrs · ${money(o.salary)} per year${o.last_wins!=null?` · ${o.last_wins} last season's wins`:""}${o.expected_wins!=null&&o.role==="HC"?` · objective: ${o.expected_wins} victoires`:""} · valid ${esc(o.expires||"")}</div>${o.club?`<div class="muted" style="font-size:12px">Roster: offense ${o.club.offense??"?"} · defense ${o.club.defense??"?"}${o.club.qb?` · QB ${esc(o.club.qb.name)} (${o.club.qb.grade})`:""}${o.club.stars.length?` · stars : ${o.club.stars.map(s=>esc(s.name)+" "+esc(s.position)+" "+s.grade).join(", ")}`:""}</div>`:""}</td><td class="num"><select id="cy_${o.id}" title="Shorter contract = higher salary per year">${Object.entries(TERM_PREMIUM).map(([y,m])=>`<option value="${y}" ${y==3?"selected":""}>${y} yr · ${money(Math.round(o.salary*m/1000)*1000)}/yr</option>`).join("")}</select> <button class="btn primary" onclick="careerAccept('${o.id}')">Accept</button> <button class="btn" onclick="careerDecline('${o.id}')">Decline</button></td></tr>`).join("")}</table></div>`:"";
  const history=c.history.length?`<table class="scores"><tr><th>Season</th><th>Team</th><th>Position</th><th class="num">V</th><th class="num">Pts/g</th><th class="num">Rank</th><th class="num">Obj.</th><th class="num">Rep.</th></tr>${c.history.map(h=>h.event?`<tr><td>${h.year}</td><td colspan="7" class="muted">${esc(h.event)}</td></tr>`
      :`<tr><td>${h.year}</td><td>${esc(h.team)}</td><td>${esc(h.level)}${h.promoted?" ⬆":""}</td><td class="num">${h.wins}</td><td class="num">${num(h.ppg,1)}</td><td class="num">${h.rank}</td><td class="num">${h.met}/3</td><td class="num">${h.reputation} <span class="muted">(${h.delta>0?"+":""}${h.delta})</span></td></tr>`).join("")}</table>`:`<p class="muted">No season played yet.</p>`;
  $("#main").innerHTML=`<div class="card"><div class="row"><h2 style="margin:0">${esc(c.name)}</h2><span class="chip good">${esc(c.level.label)}</span><span class="muted">${esc(c.team)}</span></div>
      <div class="row" style="margin-top:10px;gap:10px"><b>Reputation ${rep}</b><div class="capbar" style="flex:1"><i style="width:${rep}%"></i></div>${next?`<span class="muted">Next level « ${esc(next.label)} » : reputation ${next.reputation}</span>`:`<span class="muted">Maximum tier for this position: other teams' offers move things forward.</span>`}</div></div>
    ${offers}
    <div class="grid2"><div class="card"><h2>🎯 Season Goals</h2>${objectives}</div>
      <div class="card"><h2>🔑 Responsibilities</h2>${c.powers.map(p=>`<div>✔ ${esc(p.label)}</div>`).join("")}${c.locked.length?`<h3 class="muted" style="margin-top:10px">To unlock</h3>${c.locked.map(p=>`<div class="muted">🔒 ${esc(p.label)}</div>`).join("")}`:""}</div></div>
    <div class="card"><h2>📜 History</h2>${history}</div>`;
}
async function careerDecline(id){
  try{await api("/api/career_offer_decline",{id});toast("Offer Declined");cache={};await refresh()}catch(e){toast(e.message,true)}
}
async function careerAccept(id){
  if(!confirm("Accept this offer? You are leaving your current team."))return;
  const sel=document.getElementById("cy_"+id), years=sel?+sel.value:undefined;
  try{const r=await api("/api/career_offer",{id,years});toast(r.label);cache={};await refresh()}catch(e){toast(e.message,true)}
}
