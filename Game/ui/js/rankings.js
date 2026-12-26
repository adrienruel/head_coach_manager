/* ---------- power rankings (Game/power_rankings.py) : les 32 équipes, après la présaison puis chaque semaine ---------- */
const pwMove=r=>{if(!r.prev)return`<span class="muted" title="First ranking of the season">new</span>`;const d=r.prev-r.rank;return d>0?`<span class="good" title="Up from ${r.prev}">▲ ${d}</span>`:d<0?`<span class="bad" title="Down from ${r.prev}">▼ ${-d}</span>`:`<span class="muted" title="No change">–</span>`};
/* le chemin de l'équipe depuis la présaison : en haut, la première place */
function pwPath(p){if(p.length<2)return"";const w=96,h=26,x=i=>3+i*(w-6)/(p.length-1),y=r=>3+(r-1)*(h-6)/31;return`<svg class="pwp" width="${w}" height="${h}" role="img" aria-label="Ranks since the preseason: ${p.join(", ")}"><title>${p.join(" → ")}</title><polyline points="${p.map((r,i)=>`${x(i).toFixed(1)},${y(r).toFixed(1)}`).join(" ")}"/><circle cx="${x(p.length-1).toFixed(1)}" cy="${y(p[p.length-1]).toFixed(1)}" r="2.6"/></svg>`}
async function vRankings(){
  const d=await api("/api/power_rankings");if(tab!=="rankings")return;
  if(!d.on){$("#main").innerHTML=`<div class="card muted">Power rankings are turned off in this game. You can turn them on in My Profile, under Game version.</div>`;return}
  if(!d.rows.length){$("#main").innerHTML=`<div class="card"><h2>Power rankings</h2><p class="muted">The first rankings come out when the preseason is over, then after every week.</p></div>`;return}
  const mv=(m,t)=>m?`<p class="my4"><span class="muted">${t}</span> <b>${esc(m.team)}</b> ${t==="Rising"?`<span class="good">▲ ${m.by}</span>`:`<span class="bad">▼ ${m.by}</span>`} <span class="muted">to number ${m.rank}</span></p>`:"";
  $("#main").innerHTML=`<div class="card"><h2>Power rankings <span class="muted fs12 fw4">${esc(d.label)}</span></h2>
    <p class="muted">What the press thinks, not what the standings say: the roster first, then the results, the opponents and the injuries.</p>${mv(d.riser,"Rising")}${mv(d.faller,"Falling")}
    <table class="scores pw"><thead><tr><th class="num">#</th><th>Move</th><th>Team</th><th class="num">Record</th><th>Why</th><th>Since preseason</th></tr></thead><tbody>${d.rows.map(r=>`<tr class="${r.team===d.team?"mine":""}"><td class="num"><b>${r.rank}</b></td><td>${pwMove(r)}</td><td><a class="pl" onclick="cache.scoutTeam='${esc(r.team)}';cache.scoutYear=null;go('scouting')">${esc(r.team)}</a></td><td class="num">${esc(r.record)}</td><td class="why">${esc(r.text)}</td><td>${pwPath(r.path)}</td></tr>`).join("")}</tbody></table></div>`}
/* carte de l'écran de saison : le podium, votre équipe et ses voisines */
async function rankingsCard(){
  let d;try{d=await api("/api/power_rankings")}catch(e){return""}
  if(!d.on||!d.rows||!d.rows.length)return"";const i=d.rows.findIndex(r=>r.team===d.team),me=d.rows[i],row=r=>`<tr class="${r.team===d.team?"mine":""}"><td class="num"><b>${r.rank}</b></td><td>${pwMove(r)}</td><td>${esc(r.team)}</td><td class="num">${esc(r.record)}</td></tr>`;
  const near=i>2?d.rows.slice(Math.max(3,i-1),i+2):[];
  return`<div class="card"><div class="row"><h2 class="m0">Power rankings</h2><span class="muted fs12">${esc(d.label)}</span><button class="btn ml-auto" onclick="go('rankings')">All 32 teams</button></div>
    ${me?`<p>You are <b>number ${me.rank}</b> ${pwMove(me)}. <span class="muted">${esc(me.text)}</span></p>`:""}<table class="scores pw">${d.rows.slice(0,3).map(row).join("")}${near.length&&near[0].rank>4?`<tr><td colspan="4" class="muted">…</td></tr>`:""}${near.map(row).join("")}</table></div>`}
