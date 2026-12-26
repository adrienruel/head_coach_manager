/* ---------- Mode Carrière : réputation, objectifs, responsabilités, offres d'autres clubs (Game/oc_career.py) ---------- */
const TERM_PREMIUM={1:1.30,2:1.15,3:1.00,4:0.92,5:0.85};      // comme Game/job_market.TERM_PREMIUM
async function vCareer(){
  const c=CAREER||await api("/api/career");
  if(!c.enabled){$("#main").innerHTML=`<div class="card muted">This mode is not a career.</div>`;return}
  const rep=c.reputation, next=c.next;
  const goals=await goalsCard()||`<div class="card"><h2>🎯 Season Goals</h2><p class="muted mb0">Your head coach and your owner set your goals at kickoff, based on the strength of the roster.</p></div>`;
  const offers=c.offers.length?`<div class="card bd-accent"><h2>📨 Offers</h2>${c.start_choice?`<p><b>Choose your first club.</b> You were placed with the ${esc(c.team)} to begin with: pick any offer below (the same club included) and set your contract length. Nothing is lost by changing now.</p>`:`<p class="muted">${c.history.length?"Accepting makes you change teams (same game); your current spot is filled by the AI.":`These clubs let their coordinator go and want you. You are with the ${esc(c.team)} for now: accept an offer, or keep going to stay.`}</p>`}
      <table class="scores">${c.offers.map(o=>`<tr><td><b>${esc(o.label)}</b><div class="muted fs12">${o.years} yrs · ${money(o.salary)} per year${o.last_wins!=null?` · ${o.last_wins} win${o.last_wins===1?"":"s"} last season`:""}${o.expected_wins!=null&&o.role==="HC"?` · objective: ${o.expected_wins} wins`:""} · valid ${esc((o.expires||"").replace(/^at the start/,"until the start"))}</div>${o.reason?`<div class="fs12">${esc(o.reason)}.</div>`:""}${o.club?`<div class="muted fs12">Roster: offense ${o.club.offense??"?"} · defense ${o.club.defense??"?"}${o.club.qb?` · QB ${esc(o.club.qb.name)} (${o.club.qb.grade})`:""}${o.club.stars.length?` · stars: ${o.club.stars.map(s=>esc(s.name)+" "+esc(s.position)+" "+s.grade).join(", ")}`:""}</div>`:""}<div class="row mt6"><select id="cy_${o.id}" title="Shorter contract = higher salary per year">${Object.entries(TERM_PREMIUM).map(([y,m])=>`<option value="${y}" ${y==3?"selected":""}>${y} yr · ${money(Math.round(o.salary*m/1000)*1000)}/yr</option>`).join("")}</select> <button class="btn primary" onclick="careerAccept('${o.id}')">Accept</button> <button class="btn" onclick="careerDecline('${o.id}')">Decline</button></div></td></tr>`).join("")}</table></div>`:"";
  const history=c.history.length?`<table class="scores"><tr><th>Season</th><th>Team</th><th>Position</th><th class="num">W</th><th class="num">Pts/g</th><th class="num">Rank</th><th class="num">Obj.</th><th class="num">Rep.</th></tr>${c.history.map(h=>h.event?`<tr><td>${h.year}</td><td colspan="7" class="muted">${esc(h.event)}</td></tr>`
      :`<tr><td>${h.year}</td><td>${esc(h.team)}</td><td>${esc(h.level)}${h.promoted?" ⬆":""}</td><td class="num">${h.wins}</td><td class="num">${num(h.ppg,1)}</td><td class="num">${h.rank}</td><td class="num">${h.met}/3</td><td class="num">${h.reputation} <span class="muted">(${h.delta>0?"+":""}${h.delta})</span></td></tr>`).join("")}</table>`:`<p class="muted">No season played yet.</p>`;
  $("#main").innerHTML=`<div class="card"><div class="row"><h2 class="m0">${esc(c.name)}</h2><span class="chip good">${esc(c.level.label)}</span><span class="muted">${esc(c.team)}</span></div>
      <div class="row" style="margin-top:10px;gap:10px"><b>Reputation ${rep}</b><div class="capbar" style="flex:1"><i style="width:${rep}%"></i></div>${next?`<span class="muted">Next level "${esc(next.label)}": reputation ${next.reputation}</span>`:`<span class="muted">Maximum tier for this position: other teams' offers move things forward.</span>`}</div></div>
    ${offers}
    ${goals}
    <div class="card"><h2>🔑 Responsibilities</h2>${c.powers.map(p=>`<div>✔ ${esc(p.label)}</div>`).join("")}${c.locked.length?`<h3 class="muted mt10">To unlock</h3>${c.locked.map(p=>`<div class="muted">🔒 ${esc(p.label)}</div>`).join("")}`:""}</div>
    <div class="card"><h2>📜 History</h2>${history}</div>`;
}
async function careerDecline(id){
  try{await api("/api/career_offer_decline",{id});toast("Offer Declined");cache={};await refresh()}catch(e){toast(e.message,true)}
}
async function careerAccept(id){
  const o=((CAREER||{}).offers||[]).find(x=>x.id===id),stay=o&&o.team===(CAREER||{}).team&&o.kind!=="HCGM";
  if(!await uiConfirm(stay?`Sign with the ${o.team}? The other offers go away.`:o&&o.kind==="HCGM"?"Accept this offer?":"Accept this offer? You are leaving your current team."))return;
  const sel=document.getElementById("cy_"+id), years=sel?+sel.value:undefined;
  try{const r=await api("/api/career_offer",{id,years});toast(r.label);cache={};await refresh()}catch(e){toast(e.message,true)}
}
