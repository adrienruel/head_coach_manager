/* ---------- rivalités entre head coachs (Game/rivalries.py) ---------- */
const RIV={data:null};
const rivName=x=>{const n=x.name||"",i=n.indexOf(" ");return x.nickname&&i>0?`${esc(n.slice(0,i))} <em class="nick">“${esc(x.nickname)}”</em>${esc(n.slice(i))}`:esc(n)};
const rivChip=(lv,label)=>`<span class="chip riv${lv}">${esc(label)}</span>`;
function rivCard(r){
  return`<div class="riv"><p class="mt0">${rivChip(r.level,r.label)} <span class="muted">since ${r.since}</span></p><div class="vs"><div><b>${rivName(r.you)}</b><span>${esc(r.you.team||"Without a team")}</span></div><strong>${esc(r.record)}</strong><div><b>${rivName(r.them)}</b><span>${esc(r.them.team||"Without a team")}</span></div></div>
    ${r.playoffs?`<p class="muted" style="text-align:center">In the playoffs: ${esc(r.playoffs)}</p>`:""}
    <h3>How it got here</h3><ul>${r.episodes.map(e=>`<li class="${e.hot?"":"cold"}"><span>${esc(e.when)}</span> ${esc(e.text)}</li>`).join("")}</ul>
    ${r.memories.length?`<h3>Both were there</h3><ul>${r.memories.map(m=>`<li><span>${esc(m.when)}</span> ${esc(m.headline)}</li>`).join("")}</ul>`:""}
    ${r.games.length?`<h3>Last games</h3><table class="scores">${r.games.map(g=>`<tr><td>${g.year}</td><td>${esc(g.round||`week ${g.week}`)}</td><td>${esc(g.away)} at ${esc(g.home)}</td><td class="num">${g.away_score}–${g.home_score}</td><td><b class="${g.won?"good":g.won===false?"bad":"muted"}">${g.won?"W":g.won===false?"L":"T"}</b></td></tr>`).join("")}</table>`:`<p class="muted">They have not faced each other yet.</p>`}</div>`}
function showRival(where,i){const r=RIV.data&&RIV.data[where][i];if(!r)return;$("#modalBox").innerHTML=`<h2 class="mt0">${esc(r.you.name)} and ${esc(r.them.name)}</h2>${rivCard(r)}<p><button class="btn primary" onclick="closeModal()">Close</button></p>`;$("#modal").style.display="flex";$("#modalBox .btn").focus({preventScroll:true})}
async function openRival(){RIV.data=await api("/api/rivalries");if(RIV.data.mine.length)showRival("mine",Math.max(0,RIV.data.mine.findIndex(r=>r.them.team===RIV.next)))}
/* carte de la page Staff */
async function rivalsCard(){
  const d=RIV.data=await api("/api/rivalries");if(!d.on)return"";
  const row=(w,r,i)=>`<tr><td>${rivChip(r.level,r.label)}</td><td><a onclick="showRival('${w}',${i})">${w==="mine"?"":rivName(r.you)+" and "}${rivName(r.them)}</a> <span class="muted">${esc(w==="mine"?r.them.team:[r.you.team,r.them.team].filter(Boolean).join(", "))}</span></td><td class="num">${esc(r.record)}</td><td class="muted fs12">${esc((r.episodes[0]||{}).text||"")}</td></tr>`;
  return`<div class="card"><h2>Rivals</h2>${d.mine.length?`<table class="scores">${d.mine.map((r,i)=>row("mine",r,i)).join("")}</table>`:`<p class="muted">Your head coach has no enemies yet. A playoff exit, a stolen assistant or one sentence too many in front of the press can change that.</p>`}
    ${d.league.length?`<h3>Elsewhere in the league</h3><table class="scores">${d.league.map((r,i)=>row("league",r,i)).join("")}</table>`:""}</div>`}
/* semaine de match : le rival est de l'autre côté du terrain */
const rivalLine=g=>{const r=g&&g.rival;if(!r)return"";RIV.next=g.opponent;return`<p class="my4">${rivChip(r.level,r.label)} ${esc(r.names[0])} and ${esc(r.names[1])}. ${esc(r.record?r.record+". ":"")}<a onclick="openRival()">See the history</a></p>`};
