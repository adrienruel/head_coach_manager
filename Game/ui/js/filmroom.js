/* ---------- La salle vidéo (Game/film_room.py) : toutes les actions, sans conclusion. À vous de filtrer, de regrouper et de noter ce que vous trouvez ---------- */
const FR=(()=>{
  const U={d:null,side:"offense",f:{},by:"play",by2:"",page:0,sort:"n",box:null};
  const dist=n=>n<=2?"1-2":n<=6?"3-6":n<=9?"7-9":n===10?"10":"11+",zone=y=>y<=10?"Backed up (own 1-10)":y<50?"Own side":y<80?"Their side":y<90?"Red zone (20-11)":"Goal line (10-1)",
    score=d=>d>=9?"Ahead by 9+":d>0?"Ahead by 1-8":d===0?"Tied":d>-9?"Behind by 1-8":"Behind by 9+",ORD=["","1st","2nd","3rd","4th"];
  /* ce qui se filtre et se regroupe : [clé, titre, valeur, ordre des valeurs] */
  const DIM=[["film","Film",r=>r.film,["Tonight","This season"]],["down","Down",r=>ORD[r.down]],["dist","Distance",r=>dist(r.dist),["1-2","3-6","7-9","10","11+"]],["zone","Field zone",r=>zone(r.yard),["Backed up (own 1-10)","Own side","Their side","Red zone (20-11)","Goal line (10-1)"]],
    ["quarter","Quarter",r=>r.quarter>4?"OT":"Q"+r.quarter],["score","Score",r=>score(r.diff),["Ahead by 9+","Ahead by 1-8","Tied","Behind by 1-8","Behind by 9+"]],["last2","Last 2 minutes of a half",r=>(r.quarter===2||r.quarter===4)&&r.clock<=120?"Yes":"No"],
    ["after","Right after",r=>r.after||"Normal play"],["pers","Off. personnel",r=>r.pers],["form","Formation",r=>r.form],["motion","Motion",r=>r.motion],["nohuddle","No huddle",r=>r.nohuddle],["kind","Run or pass",r=>r.kind],["play","Play",r=>r.play],
    ["area","Run gap / pass depth",r=>r.area],["dir","Run direction",r=>r.dir],["who","Ball to",r=>r.who||"–"],["dpers","Def. personnel",r=>r.dpers],["front","Front",r=>r.front],["cov","Coverage",r=>r.cov],["blitz","Pressure",r=>r.blitz],["press","Press",r=>r.press],
    ["result","Result",r=>r.result],["opp","Opponent",r=>`W${r.week} ${r.opp}`]];
  const dim=k=>DIM.find(d=>d[0]===k),val=(r,k)=>dim(k)[2](r);
  const take=(d,key)=>{d.rows=d.rows.map(r=>Object.fromEntries(d.fields.map((k,i)=>[k,r[i]])));U.d=d;if(U.key!==key){U.key=key;U.f={};U.page=0}};
  /* pendant un match : ce soir d'abord, la saison derrière. « before » : l'écran 3D a du retard sur le serveur, on ne montre pas une action pas encore vue */
  async function live(box,before){U.box=box;const b=document.getElementById(box);if(b)b.innerHTML=`<p class="muted">Loading the film…</p>`;
    try{const d=await api("/api/film_live"),key="live|"+LIVE.game_id+"|"+LIVE.opponent,fresh=U.key!==key;take(d,key);if(before)d.rows=d.rows.filter(r=>r.id===null||r.id<before);if(fresh&&d.rows.some(r=>r.film==="Tonight"))U.f={film:"Tonight"};draw()}catch(e){if(b)b.innerHTML=`<p class="bad">${esc(e.message)}</p>`}}
  function modal(){$("#modalBox").innerHTML=`<div class="row jsb"><h2 class="m0">Film room</h2><button class="btn" onclick="closeModal()">Close</button></div><div id="frLive" class="my10"></div>`;$("#modal").style.display="flex";live("frLive")}
  const in3d=()=>typeof GD!=="undefined"&&GD.on;
  async function load(team,year,box){U.box=box;const b=document.getElementById(box);if(b)b.innerHTML=`<p class="muted">Loading the film…</p>`;
    const key=team+"|"+(year||"");if(U.key!==key){const d=await api("/api/film_room?team="+encodeURIComponent(team)+(year?"&year="+year:""));take(d,key)}draw()}
  const rows=(skip)=>U.d.rows.filter(r=>r.side===U.side&&Object.entries(U.f).every(([k,v])=>!v||k===skip||val(r,k)===v));
  const values=(k,rs)=>{const o=dim(k)[3],s=[...new Set(rs.map(r=>val(r,k)))].filter(x=>x!=="");return o?o.filter(x=>s.includes(x)):s.sort((a,b)=>String(a).localeCompare(String(b),undefined,{numeric:true}))};
  /* réussite au sens du football : 40 % des yards en 1re, 60 % en 2e, tout en 3e et 4e */
  const good=r=>r.result!=="Interception"&&r.result!=="Fumble lost"&&(r.result==="Touchdown"||r.yards>=r.dist*[0,.4,.6,1,1][r.down]);
  const agg=rs=>({n:rs.length,y:rs.reduce((t,r)=>t+r.yards,0)/Math.max(1,rs.length),s:100*rs.filter(good).length/Math.max(1,rs.length),big:rs.filter(r=>r.yards>=20).length});
  function table(rs){
    const g=new Map();for(const r of rs){const k=val(r,U.by)+(U.by2?"\u0001"+val(r,U.by2):"");if(!g.has(k))g.set(k,[]);g.get(k).push(r)}
    const l=[...g].map(([k,v])=>({k:k.split("\u0001"),...agg(v)})).sort((a,b)=>b[U.sort]-a[U.sort]||b.n-a.n),H=(k,t,tip)=>`<th class="num" title="${tip}"><button class="btn" style="padding:0 6px" onclick="FR.sort('${k}')">${t}${U.sort===k?" ▾":""}</button></th>`;
    return `<div class="tablewrap"><table class="scores"><thead><tr><th>${dim(U.by)[1]}</th>${U.by2?`<th>${dim(U.by2)[1]}</th>`:""}${H("n","Snaps","Number of snaps")}<th class="num">Share</th>${H("y","Yards","Yards per snap")}${H("s","Success","40% of the distance on 1st down, 60% on 2nd, all of it after")}${H("big","20+","Plays of 20 yards or more")}</tr></thead><tbody>
      ${l.slice(0,60).map(x=>`<tr><td>${esc(x.k[0]||"–")}</td>${U.by2?`<td>${esc(x.k[1]||"–")}</td>`:""}<td class="num">${x.n}</td><td class="num">${(100*x.n/rs.length).toFixed(0)}%</td><td class="num">${x.y.toFixed(1)}</td><td class="num">${x.s.toFixed(0)}%</td><td class="num">${x.big||""}</td></tr>`).join("")}</tbody></table></div>`}
  function list(rs){const P=25,n=Math.ceil(rs.length/P),l=rs.slice().reverse().slice(U.page*P,U.page*P+P);
    return `<div class="tablewrap"><table class="scores frl"><thead><tr><th>Game</th><th>When</th><th>Situation</th><th>Offense</th><th>Play</th><th>Result</th><th>Defense</th></tr></thead><tbody>${l.map(r=>`<tr><td class="muted">W${r.week} ${esc(r.opp)}</td><td class="muted">Q${r.quarter} ${fmtClock(r.clock)}</td>
      <td>${ORD[r.down]} & ${r.dist} <span class="muted">${r.yard<=50?"own "+r.yard:"their "+(100-r.yard)}</span></td><td>${esc(r.pers)} ${esc(r.form)}${r.motion!=="None"?` <span class="muted">${esc(r.motion)}</span>`:""}</td><td>${esc(r.play)}${r.dir?` <span class="muted">${esc(r.dir.toLowerCase())}</span>`:""}</td>
      <td><b>${r.yards>0?"+":""}${r.yards}</b> ${esc(r.result)}${r.who?` <span class="muted">${esc(r.who)}</span>`:""}</td><td>${esc(r.front)} · ${esc(r.cov)}${r.blitz!=="None"?` · <b>${esc(r.blitz)}</b>`:""}</td></tr>`).join("")}</tbody></table></div>
      ${n>1?`<p class="row"><button class="btn" ${U.page?"":"disabled"} onclick="FR.page(-1)">Newer</button><span class="muted">${U.page+1} / ${n}</span><button class="btn" ${U.page<n-1?"":"disabled"} onclick="FR.page(1)">Older</button></p>`:""}`}
  function draw(){
    const b=document.getElementById(U.box),d=U.d;if(!b||!d)return;
    if(!d.rows.length){b.innerHTML=`<div class="card muted">${d.live?"No snap to watch yet.":`No film on the ${esc(d.team)} in ${d.year} yet.`}</div>`;return}
    const rs=rows(),a=agg(rs),opts=(cur,none)=>(none?`<option value="">${none}</option>`:"")+DIM.map(([k,t])=>`<option value="${k}" ${k===cur?"selected":""}>${t}</option>`).join("");
    b.innerHTML=`<div class="card"><h2 class="mt0">Film room: ${esc(d.team)} <span class="muted fs12 fw4">${d.live?"tonight, and ":""}${d.games} game${d.games===1?"":"s"}${d.live?" this season":""}, every snap. What you find is yours to write down.</span></h2>
      <div class="pbtabs"><button class="pbtab ${U.side==="offense"?"on":""}" onclick="FR.side('offense')">Their offense</button><button class="pbtab ${U.side==="defense"?"on":""}" onclick="FR.side('defense')">Their defense</button></div>
      <div class="frf">${DIM.map(([k,t])=>{const v=values(k,rows(k));return v.length<2&&!U.f[k]?"":`<label class="${U.f[k]?"on":""}"><span>${t}</span><select onchange="FR.set('${k}',this.value)"><option value="">All</option>${v.map(x=>`<option ${U.f[k]===x?"selected":""}>${esc(x)}</option>`).join("")}</select></label>`}).join("")}</div>
      <p class="row"><b>${a.n} snaps</b><span class="muted">${a.y.toFixed(1)} yards per snap, ${a.s.toFixed(0)}% success</span>${Object.values(U.f).some(Boolean)?`<button class="btn" onclick="FR.clear()">Clear the filters</button>`:""}<button class="btn" onclick="${d.live?"FR.notes()":`NB.modal('${esc(d.team)}')`}">✎ My notebook</button></p></div>
      ${rs.length?`<div class="card"><div class="row"><h3 class="m0">Group by</h3><select onchange="FR.by(this.value)">${opts(U.by)}</select><span class="muted">then</span><select onchange="FR.by2(this.value)">${opts(U.by2,"nothing")}</select></div>${table(rs)}</div>
      <div class="card"><h3 class="mt0">Snap by snap</h3>${list(rs)}</div>`:`<div class="card muted">No snap matches these filters.</div>`}`;
  }
  const upd=f=>(...a)=>{f(...a);draw()};
  return{load,live,modal,open(){in3d()?GD.film():modal()},notes(){in3d()?GD.notes():NB.modal(LIVE.opponent)},draw,side:upd(s=>{U.side=s;U.f={};U.page=0;U.by=s==="offense"?"play":"cov";U.by2=""}),set:upd((k,v)=>{U.f[k]=v;U.page=0}),clear:upd(()=>{U.f={};U.page=0}),by:upd(k=>{U.by=k;if(U.by2===k)U.by2=""}),by2:upd(k=>{U.by2=k===U.by?"":k}),sort:upd(k=>{U.sort=k}),page:upd(n=>{U.page+=n})}
})();
