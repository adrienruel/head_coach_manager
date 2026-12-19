/* ---------- Bilans : après la draft et après la saison (Game/reviews.py) ---------- */
const VERDICT_TXT={Steal:["good","Steal","The media ranked him much higher than where you took him"],Reach:["warn","Reach","The media ranked him much lower than where you took him"],Fair:["muted","Fair","About where the media had him"]};
const verdictChip=v=>{const t=VERDICT_TXT[v]||VERDICT_TXT.Fair;return `<span class="chip ${t[0]==="muted"?"":t[0]}" title="${esc(t[2])}">${t[1]}</span>`};
const ordSuffix=n=>{const v=n%100;return n+(["th","st","nd","rd"][(v-20)%10]||["th","st","nd","rd"][v]||"th")};
async function loadDraftReview(){
  const box=document.getElementById("draftReview");if(!box)return;
  let d=cache.draftReview&&cache.draftReview.year===S.year?cache.draftReview:null;
  if(!d){try{d=await api("/api/review_draft")}catch(e){return}if(d.available)cache.draftReview=d}
  if(!d.available||!document.getElementById("draftReview"))return;
  const c=d.class;
  const rows=d.picks.map(p=>`<tr><td class="num">#${p.pick}</td><td>${nameLink(p)} ${posTag(p.position)} <span class="muted">${p.age?p.age+" yrs":""}</span></td>
    <td class="num">${p.grade!=null||p.letter?grL(p,"grade"):""}</td><td class="num">${p.potential!=null||p.pot_letter?grL(p,"potential"):""}</td>
    <td class="num muted">${p.espn_rank?"#"+p.espn_rank:"–"}</td><td>${verdictChip(p.verdict)}</td></tr>`).join("");
  const list=(t,a)=>a.length?`<p class="my4"><b>${t}</b> ${a.map(x=>`${esc(x.name)} ${posTag(x.position)} <span class="muted">(#${x.pick} by ${esc(x.team)}, media #${x.espn_rank})</span>`).join(" · ")}</p>`:"";
  box.innerHTML=`<div class="card bd-accent"><div class="row"><h2 class="m0">Draft review ${d.year}</h2>${c?`<span class="chip ${c.rank<=d.teams/3?"good":c.rank>d.teams*2/3?"warn":""}" title="Value of what you took against what the picks were worth, from the media ranking">${ordSuffix(c.rank)} of ${c.teams} classes</span>`:""}</div>
    ${c?`<p>${esc(c.verdict)} ${c.steals?`${c.steals} steal${c.steals>1?"s":""}`:"No steal"}, ${c.reaches?`${c.reaches} reach${c.reaches>1?"es":""}`:"no reach"}.</p>`:`<p class="muted">You had no picks in this draft.</p>`}
    ${d.best?`<p>Best value: <b>${esc(d.best.name)}</b> (pick #${d.best.pick}).</p>`:""}
    ${rows?`<div class="tablewrap"><table><thead><tr><th class="num">Pick</th><th>Player</th><th class="num" title="Your scouts' estimate">Grade</th><th class="num" title="Your scouts' estimate">Pot.</th><th class="num" title="Where the media ranked him">Media rank</th><th>Value</th></tr></thead><tbody>${rows}</tbody></table></div>
      <p class="muted fs12">Grades are your scouts' estimates and sharpen over time. “Value” compares the pick with the media ranking: a steal fell to you, a reach was taken earlier than the media expected. It says nothing about how good the player will really be.</p>`:""}
    ${list("League steals:",d.steals)}${list("League reaches:",d.reaches)}</div>`;
}
const ROUND_TXT={"Champion":["good","Champions 🏆"],"Lost in the Super Bowl":["good","Lost the Super Bowl"],"Missed the playoffs":["bad","Missed the playoffs"]};
async function loadSeasonReview(){
  const box=document.getElementById("seasonReview");if(!box)return;
  let d;try{d=await api("/api/review_season")}catch(e){return}
  if(!d.available||!document.getElementById("seasonReview"))return;
  const r=d.record, rec=`${r.wins}-${r.losses}${r.ties?"-"+r.ties:""}`;
  const delta=d.previous_wins==null?"":(()=>{const x=r.wins-d.previous_wins;return ` <span class="${x>0?"good":x<0?"bad":"muted"}">${x>0?"▲ +":x<0?"▼ ":"= "}${x||""} vs last season (${d.previous_wins} wins)</span>`})();
  const ft=ROUND_TXT[d.finish]||["",d.finish];
  const rk=d.ranks.map(x=>{const pct=x.rank/x.of, cls=pct<=0.25?"good":pct>0.75?"bad":"";return `<tr><td>${esc(x.label)}</td><td class="num">${x.value}</td><td class="num ${cls}">${ordSuffix(x.rank)} / ${x.of}</td></tr>`}).join("");
  const best=Object.entries(d.best||{}).map(([k,v])=>`<tr><td class="muted">${esc(k)}</td><td>${nameLink(v)} ${posTag(v.position)}</td><td class="num">${v.value}</td></tr>`).join("");
  box.innerHTML=`<div class="card bd-accent"><div class="row"><h2 class="m0">Season review ${d.year}</h2><span class="chip ${ft[0]}">${esc(ft[1])}</span></div>
    <p><b>${rec}</b>${delta}${d.expected_wins!=null?` · owner expected about ${Math.round(d.expected_wins)}`:""}</p><p>${esc(d.verdict)}</p>
    <div class="grid2"><div>${d.strengths.length?`<h3 class="good mb4">Strengths</h3><ul>${d.strengths.map(s=>`<li>${esc(s.label)}: ${ordSuffix(s.rank)} of ${s.of}</li>`).join("")}</ul>`:""}
      ${d.weaknesses.length?`<h3 class="bad mb4">Weaknesses</h3><ul>${d.weaknesses.map(s=>`<li>${esc(s.label)}: ${ordSuffix(s.rank)} of ${s.of}. <span class="muted">Look at ${esc(s.look)}.</span></li>`).join("")}</ul>`:""}
      ${!d.strengths.length&&!d.weaknesses.length?`<p class="muted">A balanced team: no category stands out in either direction.</p>`:""}</div>
    <div>${best?`<h3 class="mb4">Your best players</h3><table class="scores">${best}</table>`:""}</div></div>
    <details><summary class="muted">Team ranks</summary><table class="scores"><thead><tr><th></th><th class="num">Total</th><th class="num">Rank</th></tr></thead><tbody>${rk}</tbody></table></details></div>`;
}
