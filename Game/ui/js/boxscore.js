/* ---------- Feuille de match à la NFL : score par quart, statistiques d'équipe et de joueurs (Game/boxscore.py) ---------- */
let BOX={data:null,tab:"box"};
async function showBoxScore(gid,year){
  try{const d=await api("/api/boxscore?game_id="+encodeURIComponent(gid)+"&year="+encodeURIComponent(year||S.year));
    if(d.error){toast(d.error,true);return}
    BOX={data:d,tab:"box"};drawBoxScore();$("#modal").style.display="flex"}catch(e){toast(e.message,true)}
}
/* tableau des scores du match (box score, match en direct) ; `from` : première action pas encore montrée à l'écran, pour ne rien dévoiler */
function scoringTable(rows,A,H,from){const list=(rows||[]).filter(s=>!from||s.id<from).map(s=>from&&s.xp>=from?{...s,...s.pre}:s);
  return list.length?`<table class="scores"><tr><th>Q</th><th>Time</th><th>Team</th><th>Play</th><th class="num">${esc(A)}</th><th class="num">${esc(H)}</th></tr>
      ${list.map(s=>`<tr><td>${s.quarter>4?"OT":s.quarter}</td><td class="muted">${esc(s.clock)}</td><td><b>${esc(s.team)}</b></td><td style="white-space:normal">${esc(s.text)}</td><td class="num">${s.away}</td><td class="num">${s.home}</td></tr>`).join("")}</table>`:`<p class="muted">No scoring yet.</p>`}
function drawBoxScore(){
  const d=BOX.data,t=BOX.tab,H=d.home,A=d.away;
  const tabs=[["box","Box score"],["team","Team stats"],["players","Player stats"]].map(([k,n])=>`<button class="pbtab ${t===k?"on":""}" onclick="BOX.tab='${k}';drawBoxScore()">${n}</button>`).join("");
  const win=d.final[H]>d.final[A]?H:d.final[A]>d.final[H]?A:"";
  const qh=d.overtime?["1","2","3","4","OT"]:["1","2","3","4"];
  const cell=(team,q)=>d.quarters[team].slice(0,qh.length).map(v=>`<td class="num">${v}</td>`).join("")+`<td class="num"><b>${d.final[team]}</b></td>`;
  const head=`<div class="row jsb"><h2 class="m0">${esc(A)} @ ${esc(H)}</h2><button class="btn" onclick="closeModal()">Close</button></div>
    <table class="scores my8"><tr><th></th>${qh.map(q=>`<th class="num">${q}</th>`).join("")}<th class="num">T</th></tr>
      <tr ${win===A?'style="font-weight:700"':""}><td>${esc(A)}</td>${cell(A)}</tr><tr ${win===H?'style="font-weight:700"':""}><td>${esc(H)}</td>${cell(H)}</tr></table>
    <div class="pbtabs mb8">${tabs}</div>`;
  let body="";
  if(t==="box"){
    body=`<h3 class="my6">Scoring summary</h3>`+scoringTable(d.scoring,A,H);
    const lead=(c,title,key,fmt)=>{const out=[H,A].map(tm=>{const r=((d.players[tm]||{})[c]||[])[0];return r?`<span><b>${esc(tm)}</b> ${esc(r.name)} ${fmt(r)}</span>`:""}).filter(Boolean);return out.length?`<tr><td><b>${title}</b></td><td>${out.join(" · ")}</td></tr>`:""};
    body+=`<h3 style="margin:10px 0 4px">Game leaders</h3><table class="scores">${lead("passing","Passing","yds",r=>`${r.cmp_att}, ${r.yds} yds, ${r.td} TD, ${r.int} INT`)}${lead("rushing","Rushing","yds",r=>`${r.att} att, ${r.yds} yds, ${r.td} TD`)}${lead("receiving","Receiving","yds",r=>`${r.rec} rec, ${r.yds} yds, ${r.td} TD`)}${lead("defense","Defense","tkl",r=>`${r.tkl} tkl${r.sck?`, ${r.sck} sck`:""}${r.int?`, ${r.int} int`:""}`)}</table>`;
  }else if(t==="team"){
    const a=d.team_stats[A],h=d.team_stats[H];
    body=`<table class="scores"><tr><th class="num">${esc(A)}</th><th></th><th class="num">${esc(H)}</th></tr>${d.team_rows.map(([n,k])=>`<tr><td class="num">${a[k]}</td><td style="text-align:center;${n.startsWith("  ")?"padding-left:18px;":""}" class="muted">${esc(n.trim())}</td><td class="num">${h[k]}</td></tr>`).join("")}</table>`;
  }else{
    const cats={passing:["Passing",[["cmp_att","C/ATT"],["yds","YDS"],["td","TD"],["int","INT"],["rating","RTG"]]],rushing:["Rushing",[["att","CAR"],["yds","YDS"],["avg","AVG"],["td","TD"]]],
      receiving:["Receiving",[["rec","REC"],["tgt","TGT"],["yds","YDS"],["avg","AVG"],["td","TD"]]],defense:["Defense",[["tkl","TKL"],["ast","AST"],["tfl","TFL"],["sck","SCK"],["int","INT"],["ff","FF"],["fr","FR"]]],
      kicking:["Kicking / punting",[["line",""]]],returns:["Returns",[["kr","KR"],["pr","PR"],["td","TD"]]]};
    body=[A,H].map(tm=>{const p=d.players[tm]||{};
      return `<h3 style="margin:12px 0 4px">${esc(tm)}</h3>`+Object.keys(cats).filter(c=>(p[c]||[]).length).map(c=>{const [title,cols]=cats[c];
        return `<table class="scores mb8"><tr><th>${title}</th>${cols.map(([k,n])=>`<th class="num">${n}</th>`).join("")}</tr>${p[c].map(r=>`<tr><td>${esc(r.name)} <span class="muted">${esc(r.pos)}</span></td>${cols.map(([k])=>`<td class="num">${r[k]??""}</td>`).join("")}</tr>`).join("")}</table>`}).join("")}).join("")||`<p class="muted">Player statistics unavailable for this game.</p>`;
  }
  $("#modalBox").innerHTML=head+`<div style="max-height:62vh;overflow:auto">${body}</div>`;
}
/* tableau des scores de la ligue, semaine par semaine */
async function scoreboardCard(week){
  const s=await api("/api/scoreboard"+(week?"?week="+week:""));
  if(!s.weeks.length)return "";
  return `<div class="card" id="scoreboard"><div class="row"><h2 class="m0">League scores</h2><select onchange="reloadScoreboard(this.value)">${s.weeks.map(w=>`<option value="${w}" ${w===s.week?"selected":""}>Week ${w}</option>`).join("")}</select></div>
    <table class="scores">${s.games.map(g=>`<tr ${g.mine?'style="font-weight:700"':""}><td>${esc(g.away)}</td><td class="num">${g.away_score}</td><td class="muted">@</td><td>${esc(g.home)}</td><td class="num">${g.home_score}</td>
      <td>${g.has_box?`<button class="btn" onclick="showBoxScore('${g.game_id}')">Box score</button>`:""}</td></tr>`).join("")}</table></div>`;
}
async function reloadScoreboard(w){const el=document.getElementById("scoreboard");if(el)el.outerHTML=await scoreboardCard(w)}
