/* ---------- The Weekly Report, l'émission du mardi (Game/weekly_report.py) ---------- */
const REP={info:null,d:null,i:0,back:null,faces:null,say:null,want:0};
const repKit=t=>(REP.d&&REP.d.kits[t])||{fill:"#39424f",trim:"#fff",text:"#fff"};
const repTag=t=>`<b class="rp-t" style="background:${repKit(t).fill};color:${repKit(t).text}">${esc(t)}</b>`;
const repWatch=(p,l="Watch")=>p.replay?`<button class="btn" onclick="repRoll('${p.gid}',${p.id||p.play},this)">▶ ${l}</button>`:"";
/* carte de la page Saison */
async function reportCard(){try{REP.info=await api("/api/report_info")}catch(e){return""}const r=REP.info;if(!r)return"";
  return`<div class="card rp-card"><div><b>The Weekly Report</b> <span class="muted">${esc(r.title)}${r.special?", the special edition":""}</span><div class="muted fs12">${r.special?"June Calloway on the last game, and on the season.":"June Calloway on the week around the league. On air every Tuesday."}</div></div><button class="btn ${r.seen?"":"primary"}" onclick="openReport()">${r.seen?"Watch again":"Watch"}</button></div>`}
async function openReport(){
  let d;try{d=await api("/api/report")}catch(e){toast(e.message,true);return}
  if(!d.edition){toast("No edition this week",true);return}
  REP.d=d;REP.i=-1;REP.back=document.activeElement;
  let el=document.getElementById("report");if(!el){el=document.createElement("div");el.id="report";el.setAttribute("role","dialog");el.setAttribute("aria-modal","true");el.setAttribute("aria-label","The Weekly Report");document.body.prepend(el)}      // en premier : ses #r2d et #r3d passent avant ceux de la page
  repDraw();repFaces()}
function repClose(){const el=document.getElementById("report");if(!el)return;clearInterval(REP.say);REP.want++;R2D.playing=false;R2D.play=null;el.remove();
  const e=REP.d.edition;if(!REP.d.seen){REP.d.seen=true;api("/api/report_seen",{key:e.key}).then(()=>{const s=document.getElementById("reportSlot");if(s)reportCard().then(h=>s.innerHTML=h)}).catch(()=>{})}
  if(REP.back&&REP.back.isConnected&&REP.back.focus)REP.back.focus()}
function repGo(k){const n=REP.d.edition.segments.length;if(k>=n)return repClose();REP.i=Math.max(-1,k);repDraw()}
document.addEventListener("keydown",e=>{if(!document.getElementById("report")||document.getElementById("tut"))return;const m=$("#modal");if(m&&m.style.display==="flex")return;
  if(e.key==="Escape"){e.preventDefault();repClose()}else if(e.target.tagName!=="SELECT"&&(e.key==="ArrowRight"||e.key==="ArrowLeft"))repGo(REP.i+(e.key==="ArrowRight"?1:-1))});

function repDraw(){
  const el=document.getElementById("report"),e=REP.d.edition,s=e.segments[REP.i],last=REP.i>=e.segments.length-1;REP.want++;R2D.play=null;R2D.playing=false;
  const line=s?s.line:e.open;
  el.innerHTML=`<div class="rp"><header><b>${esc(e.host.show)}</b><span>${esc(e.special?`Special edition, ${e.year} season`:e.title)}${REP.d.date?`, ${esc(REP.d.date)}`:""}</span><button class="btn" onclick="repClose()">Close</button></header>
    <nav>${e.segments.map((x,k)=>`<button class="${k===REP.i?"on":""}" ${k===REP.i?'aria-current="step"':""} onclick="repGo(${k})">${esc(x.title)}</button>`).join("")}</nav>
    <main><aside><div class="rp-set"><img id="repHost" alt="" hidden><div class="rp-desk"></div></div><p class="rp-name"><b>${esc(e.host.name)}</b><span>${esc(e.host.about)}</span></p><p class="rp-say" aria-live="polite">${esc(line)}${last?`<br><br>${esc(e.close)}`:""}</p>
      <p class="rp-go">${REP.i>=0?`<button class="btn" onclick="repGo(REP.i-1)">Back</button>`:""}<button class="btn primary" id="repNext" onclick="repGo(REP.i+1)">${last?"Good night":REP.i<0?"Start the show":"Next"}</button></p></aside>
    <section><div id="repScreen" hidden></div>${s?REPS[s.id](s,e):repIntro(e)}</section></main></div>`;
  el.style.display="block";el.scrollTop=0;document.getElementById("repNext").focus({preventScroll:true});repHost(line);repFigures();const on=el.querySelector("nav .on"),nv=on&&on.parentNode;if(nv)nv.scrollLeft=Math.max(0,on.offsetLeft-nv.offsetLeft-40);
  if(s&&s.id==="play"&&s.replay)repRoll(s.gid,s.play)}
const repIntro=e=>`<ol class="rp-menu">${e.segments.map((s,k)=>`<li><button onclick="repGo(${k})"><b>${esc(s.title)}</b><span>${esc(repTease(s))}</span></button></li>`).join("")}</ol>`;
const repTease=s=>s.id==="story"?s.name:s.id==="results"?`${s.games.length} games`:s.id==="game"?`${s.game.away} at ${s.game.home}`:s.id==="players"||s.id==="awards"?s.players.map(p=>p.name).join(", "):s.id==="play"?`${s.team} against the ${s.opponent}`:s.id==="injuries"?(s.players.length?`${s.players.length} name${s.players.length>1?"s":""}`:"A quiet week"):s.id==="picture"?(s.final?"The seven seeds of each conference":`${s.left} week${s.left===1?"":"s"} to go`):s.id==="records"?(s.fallen[0]||s.rows[0]).name:s.id==="races"?s.races.map(r=>r.leaders[0].name).slice(0,3).join(", "):s.id==="next"?`${s.games[0].away} at ${s.games[0].home}`:"";

/* ---------- la présentatrice : sa figurine, qui parle le temps de sa phrase ---------- */
async function repFaces(){if(REP.faces||typeof R3D==="undefined"||!R3D.portrait)return;const kit={fill:"#7a1f3d",trim:"#f4efe6",text:"#fff"};
  try{const a=await R3D.portrait("S",0,kit,560,"host"),b=await R3D.portrait("S",0,kit,560,"hosttalk");if(a&&b){REP.faces=[a,b];const e=REP.d&&REP.d.edition,s=e&&e.segments[REP.i];if(document.getElementById("report"))repHost(s?s.line:e.open)}}catch(e){}}
function repHost(line){clearInterval(REP.say);const i=document.getElementById("repHost");if(!i||!REP.faces)return;i.src=REP.faces[0];i.hidden=false;
  if(matchMedia("(prefers-reduced-motion: reduce)").matches)return;let n=Math.min(60,Math.round(line.length/3.2)),k=0;
  REP.say=setInterval(()=>{if(!i.isConnected||--n<0){clearInterval(REP.say);if(i.isConnected)i.src=REP.faces[0];return}k=n%5===0?0:1-k;i.src=REP.faces[k]},130)}
function repFigures(){if(typeof R3D==="undefined"||!R3D.portrait)return;const s=REP.d.edition.segments[REP.i];if(!s||!["players","awards","races"].includes(s.id))return;const list=s.id==="races"?s.races.map(r=>r.leaders[0]):s.players;
  document.querySelectorAll("#report img[data-p]").forEach(async i=>{const w=list[+i.dataset.p],f=w.figure;if(!f)return;try{const u=await R3D.portrait(f.group,f.number,f.kit,320,w.coach?"coach":"bare");if(u&&i.isConnected){i.src=u;i.hidden=false}}catch(e){}})}

/* ---------- l'écran : l'action en 3D (ou vue de dessus sans WebGL) ---------- */
async function repRoll(gid,id,btn){
  const box=document.getElementById("repScreen"),turn=++REP.want;box.hidden=false;box.innerHTML=`<p class="rp-wait">Rolling the tape…</p>`;if(btn)box.scrollIntoView({block:"nearest",behavior:"smooth"});
  let d;try{d=await api(`/api/report_play?gid=${encodeURIComponent(gid)}&id=${id}`)}catch(e){if(turn===REP.want&&box.isConnected){box.hidden=true;box.innerHTML="";if(btn){btn.disabled=true;btn.textContent="No footage";toast(e.message,true)}}return}
  if(turn!==REP.want||!box.isConnected)return;
  box.innerHTML=`<div class="rp-tv"><canvas id="r2d" width="880" height="400"></canvas><div id="r3d"></div></div><p class="row my6"><button class="btn" onclick="r2dReview()">↺ Again</button><button class="btn" onclick="R2D.speed=R2D.speed===1?.5:1;this.textContent=R2D.speed===1?'Slow motion':'Full speed';if(!R2D.playing)r2dReview()">Slow motion</button><span id="r2dtools" class="row"></span></p>`;
  R2D.list=null;R2D.flat=false;R2D.speed=1;r2dShow(d.play,d.kits,d.neutral)}

/* ---------- les séquences ---------- */
const repTile=g=>{const w=g.hs===g.as?"":g.hs>g.as?g.home:g.away,row=(t,p,r)=>`<div class="${t===w?"w":""}">${repTag(t)}<span>${esc(r)}</span><strong>${p}</strong></div>`;
  return`<div class="rp-g${g.upset?" up":""}${g.mine?" me":""}">${row(g.away,g.as,g.away_rec)}${row(g.home,g.hs,g.home_rec)}<p>${[g.upset?"Upset":"",g.best?"Game of the week":"",g.ot?"Overtime":"",g.prime].filter(Boolean).map(esc).join(" · ")}</p></div>`};
function repLead(s){const L=s.lead,g=s.game,W=640,H=150,T=Math.max(...L.map(p=>p[0]),3600),m=Math.max(7,...L.map(p=>Math.abs(p[1]))),x=t=>t/T*W,y=v=>H/2-v/m*(H/2-12);let d=`M0 ${y(0)}`;for(const[t,v]of L)d+=`H${x(t).toFixed(1)}V${y(v).toFixed(1)}`;d+=`H${W}`;
  const area=d+`V${y(0)}H0Z`,ink=t=>{const k=repKit(t),c=parseInt(k.fill.slice(1),16);return .3*(c>>16)+.59*(c>>8&255)+.11*(c&255)<48?k.trim:k.fill},h=ink(g.home),a=ink(g.away);
  return`<figure class="rp-lead"><svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Lead through the game" preserveAspectRatio="none"><clipPath id="rpU"><rect width="${W}" height="${H/2}"/></clipPath><clipPath id="rpD"><rect y="${H/2}" width="${W}" height="${H/2}"/></clipPath>
    <path d="${area}" fill="${h}" clip-path="url(#rpU)"/><path d="${area}" fill="${a}" clip-path="url(#rpD)"/>${[1,2,3].map(q=>`<line x1="${x(q*900)}" x2="${x(q*900)}" y1="0" y2="${H}"/>`).join("")}<path class="l" d="${d}"/></svg>
    <figcaption><span>${esc(g.home)} ahead above the line, ${esc(g.away)} below</span><span>${s.changes} lead change${s.changes===1?"":"s"}${s.deficit?`, biggest comeback ${s.deficit} points`:""}</span></figcaption></figure>`}
const repSteps=l=>`<ul class="rp-steps">${l.map(m=>`<li class="${m.decisive?"key":""}"><span>${esc(m.when)}</span><p>${m.team?repTag(m.team)+" ":""}${esc(m.text)}${m.score&&m.points?` <b class="sc">${Object.entries(m.score).map(([t,p])=>`${esc(t)} ${p}`).join(", ")}</b>`:""}</p>${repWatch(m)}</li>`).join("")}</ul>`;
const repPlayer=(p,k)=>`<article class="rp-p"><div class="rp-pt"><img data-p="${k}" alt="" hidden><div><span class="muted">${esc(p.side)}</span><h3>${repName(p)}</h3>${p.nick?`<em class="nick">“${esc(p.nick)}”</em>`:""}<p>${posTag(p.pos)} ${repTag(p.team)}</p><p class="big">${esc(p.line)}</p>${p.game?`<p class="muted">${esc(p.game)}</p>`:""}</div></div>${p.plays.length?repSteps(p.plays):""}</article>`;
const repName=p=>p.coach?esc(p.name):`<a class="pl" onclick="showPlayer('${esc(p.id)}')">${esc(p.name)}</a>`;
const repMove=m=>m===null?`<i class="mv new" title="Was not there last week">new</i>`:m>0?`<i class="mv up" title="Up ${m} since last week">▲ ${m}</i>`:m<0?`<i class="mv dn" title="Down ${-m} since last week">▼ ${-m}</i>`:`<i class="mv"></i>`;
/* course aux playoffs : une conférence, la barre est la chance d'y être */
const repOdds=t=>t.chance===null?"":t.state==="out"?`<span class="od out">Out</span>`:t.state?`<span class="od in">${t.state==="division"?"Won the division":"Clinched"}</span>`:`<span class="od" title="Chance to make the playoffs"><i style="width:${t.chance}%"></i><b>${t.chance<1?"&lt;1":t.chance}%</b></span>`;
const repConf=(c,s)=>`<div class="rp-cf"><h3>${esc(c.conf)}</h3><table>${c.seeds.map(t=>`<tr class="${t.mine?"me":""}${t.seed===5?" wc":""}"><td class="sd">${t.seed}</td><td>${repTag(t.team)}</td><td class="rc">${esc(t.rec)}</td><td class="ps">${t.seed===1?"First-round bye":t.winner?esc(t.division):"Wild card"}</td><td>${s.final?"":repMove(t.move)}</td><td>${repOdds(t)}</td></tr>`).join("")}
  ${c.hunt.length?`<tr class="hd"><td colspan="6">${s.final?"Not this year":"In the hunt"}</td></tr>`+c.hunt.map(t=>`<tr class="${t.mine?"me":""}"><td class="sd"></td><td>${repTag(t.team)}</td><td class="rc">${esc(t.rec)}</td><td class="ps">${t.back?`${t.back} game${t.back===1?"":"s"} back`:"Loses the tiebreak"}</td><td></td><td>${repOdds(t)}</td></tr>`).join(""):""}</table></div>`;
const REPS={
  story:s=>`<h2>${esc(s.title)}</h2><div class="rp-story"><p class="nm"><a class="pl" onclick="showPlayer('${esc(s.player_id)}')">${esc(s.name)}</a> ${posTag(s.position)} ${repTag(s.team)}</p><h3>${esc(s.chapter.title)}</h3><p>${esc(s.chapter.fact)}</p><blockquote>${esc(s.chapter.text)}</blockquote><p class="muted">${esc(s.past)}</p><p class="ask">${esc(s.ask)}</p></div>`,
  records:s=>`<h2>${esc(s.title)}</h2>${s.fallen.length?`<ul class="rp-mem">${s.fallen.map(e=>`<li><span>${e.missed?"So close":e.scope==="mark"?"Milestone":"Record"}</span><b>${repTag(e.team)} ${esc(e.text)}</b></li>`).join("")}</ul>`:""}${s.rows.length?`<h3 class="rp-h3">Still in reach</h3>${recRows(s.rows,true)}`:""}`,
  picture:s=>`<h2>${esc(s.title)}</h2><div class="rp-cfs">${s.confs.map(c=>repConf(c,s)).join("")}</div><h3 class="rp-h3">${s.final?"Wild card round":"If the season ended tonight"}</h3><p class="rp-if">${s.games.map(g=>`<span>${repTag(g.away)} at ${repTag(g.home)}</span>`).join("")}</p>`,
  races:s=>`<h2>${esc(s.title)}</h2><div class="rp-rc">${s.races.map((r,k)=>{const a=r.leaders[0];return`<article><h3>${esc(r.title)}</h3><div class="ld"><img data-p="${k}" alt="" hidden><div><p class="nm">${repName(a)}</p><p>${a.coach?"":posTag(a.pos)+" "}${repTag(a.team)}</p><p class="ln">${esc(a.line)}</p></div></div><ol start="2">${r.leaders.slice(1).map(p=>`<li><div><b>${repName(p)}</b> ${repTag(p.team)} ${repMove(p.move)}<span>${esc(p.line)}</span></div><i class="br" title="Compared with the favorite"><u style="width:${Math.round(100*p.share)}%"></u></i></li>`).join("")}</ol></article>`}).join("")}</div>`,
  results:s=>`<h2>${esc(s.title)}</h2><div class="rp-games">${s.games.map(repTile).join("")}</div>`,
  game:s=>{const g=s.game;return`<h2>${esc(s.title)}</h2><div class="rp-sb"><div>${repTag(g.away)}<strong>${g.as}</strong></div><i>at</i><div><strong>${g.hs}</strong>${repTag(g.home)}</div></div>${repLead(s)}${repSteps(s.moments)}
    ${s.stars.length?`<div class="rp-stars">${s.stars.map(p=>`<p>${repTag(p.team)} <a class="pl" onclick="showPlayer('${esc(p.id)}')">${esc(p.name)}</a> <span class="muted">${esc(p.line)}</span></p>`).join("")}</div>`:""}`},
  players:s=>`<h2>${esc(s.title)}</h2><div class="rp-ps">${s.players.map(repPlayer).join("")}</div>`,
  awards:s=>`<h2>${esc(s.title)}</h2><div class="rp-ps">${s.players.map(repPlayer).join("")}</div>`,
  play:s=>`<h2>${esc(s.title)}</h2><p class="rp-play">${repTag(s.team)} ${esc(s.text)}</p><p>${s.facts.map(f=>`<span class="chip">${esc(f)}</span>`).join(" ")}</p>${s.why.map(w=>`<p>${esc(w)}</p>`).join("")}<p class="muted">Final score: ${esc(s.final)}</p>`,
  injuries:s=>`<h2>${esc(s.title)}</h2>${s.players.length?`<table class="scores rp-tab">${s.players.map(p=>`<tr class="${p.mine?"b":""}"><td>${repTag(p.team)}</td><td><a class="pl" onclick="showPlayer('${esc(p.id)}')">${esc(p.name)}</a></td><td>${posTag(p.pos)}</td><td class="muted">${esc(p.part)}</td><td><b>${esc(p.out)}</b></td></tr>`).join("")}</table>`:`<p class="rp-play">Nobody who matters is missing.</p>`}`,
  next:s=>`<h2>${esc(s.title)}</h2><div class="rp-next">${s.games.map((g,k)=>`<div class="rp-n${k?"":" top"}${g.mine?" me":""}"><p class="muted">${esc([g.prime,g.when].filter(Boolean).join(", "))||"&nbsp;"}</p><p class="vs">${repTag(g.away)} <span>${esc(g.away_rec)}</span> <i>at</i> ${repTag(g.home)} <span>${esc(g.home_rec)}</span></p>${g.stakes?`<p>${esc(g.stakes)}</p>`:""}${g.rival?`<p class="warn">${esc(g.rival)}</p>`:""}${g.mine?`<p class="good">Your game</p>`:""}</div>`).join("")}</div>${s.others>0?`<p class="muted">And ${s.others} more games.</p>`:""}`,
  season:s=>`<h2>${esc(s.title)}</h2><ul class="rp-mem">${s.memories.map(m=>`<li><span>${esc(m.when)}</span><b>${esc(m.headline)}</b><p>${esc(m.detail)}</p></li>`).join("")}</ul>`};
