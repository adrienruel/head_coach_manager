/* ---------- départs à la retraite, cérémonie du Hall of Fame, Hall of Fame de la franchise (Game/farewell.py, Game/franchise_hof.py) ---------- */
const HON={pages:[],i:0,what:null,back:null,asked:""};
const honNice=n=>{const w=String(n||"").split(/\s+/);return w.length>1&&w[0]===w[0].toUpperCase()?w.slice(1).join(" ")+" "+w[0].split("-").map(x=>x[0]+x.slice(1).toLowerCase()).join("-"):n};
const honStints=t=>(t.stints||[]).map(s=>`${esc(s.team)} <span>${esc(s.years)}</span>`).join(" · ");
const honMem=l=>(l||[]).map(m=>`<li class="${m.side==="bad"?"bad":""}"><b>${esc(m.when)}</b> ${esc(m.headline)}</li>`).join("");
const honName=t=>{const n=t.name||"",i=n.indexOf(" ");return t.nickname&&i>0?`${esc(n.slice(0,i))} <em>“${esc(t.nickname)}”</em>${esc(n.slice(i))}`:esc(n)};
const honPos=t=>t.kind==="coach"?(t.position==="HC"?"Head coach":esc(t.position)+" coach"):esc(t.position);
/* un ancien joueur devenu coach : on peut lui promettre un poste, l'offre part au tour de son poste sur le marché */
function honJob(t,d){const j=t.job;if(!j)return"";const role={HC:"head coach"}[j.position]||`${j.position} coach`;
  if(j.team)return`<p>He is not going far: the ${esc(j.team)} have hired him as their ${esc(role)}.</p>`;
  if(!d.can_hire)return`<p>He wants to coach: he is looking for a job as a ${esc(role)}.</p>`;
  return`<p>He wants to coach, and he is looking for a job as a ${esc(role)}. ${d.wishes.includes(j.coach_id)?`<b class="good">Your offer will go out when the league hires for that job.</b>`:`<button class="btn" onclick="honOffer('${j.coach_id}')">Offer him the job</button>`}</p>`}
function honStar(t,d){
  return`<div class="hon-top">${honImg(t)}<p class="hon-k">${t.kind==="coach"?"Last whistle":"Last game"}</p><h1>${honName(t)}</h1><p class="hon-s">${honPos(t)}${t.age?`, ${t.age}`:""}${t.seasons?` · ${t.seasons} season${t.seasons>1?"s":""}`:""}</p><p class="hon-t">${honStints(t)}</p></div>
    <blockquote>${esc(t.words)}</blockquote>
    <div class="hon-b">${t.line?`<p><b>${t.kind==="coach"?"Record":t.since?`Since ${t.since}`:"Career"}</b> ${esc(t.line)}</p>`:""}${t.honors?`<p><b>Honors</b> ${esc(t.honors)}</p>`:""}${t.memories.length?`<ul>${honMem(t.memories)}</ul>`:""}${honJob(t,d)}${t.next?`<p class="muted">${esc(t.next)}</p>`:""}</div>`}
function honInductee(t){
  return`<div class="hon-top">${honImg(t)}<p class="hon-k">Hall of Fame, class of ${t.class}</p><h1>${honName(t)}</h1><p class="hon-s">${honPos(t)}${t.seasons?` · ${t.seasons} season${t.seasons>1?"s":""}`:""}${t.first_ballot?" · elected on the first ballot":t.ballots>1?` · elected on ballot ${t.ballots}`:""}</p><p class="hon-t">${honStints(t)}</p></div>
    <div class="hon-b two"><div>${t.line?`<p><b>${t.since?`Since ${t.since}`:"Career"}</b> ${esc(t.line)}</p>`:""}${t.honors?`<p><b>Honors</b> ${esc(t.honors)}</p>`:""}${t.memories.length?`<ul>${honMem(t.memories)}</ul>`:""}</div><div class="hon-sp">${t.speech.map(x=>`<p>${esc(x)}</p>`).join("")}</div></div>`}
const honRow=(x,me)=>`<tr${x.team===me?' class="b"':""}><td>${x.kind==="player"?`<a class="pl" onclick="showCareer('${x.id}')">${esc(x.name)}</a>`:esc(x.name)}</td><td>${x.kind==="coach"?honPos(x):posTag(x.position)}</td><td class="num">${x.age||""}</td><td>${esc(x.team)}</td><td class="muted">${esc(x.note)}</td></tr>`;
function honList(d){const o=d.others,vis=o.slice(0,20);
  return`${d.cards.length?`<div class="hon-cards">${d.cards.map(t=>`<div class="card"><h3>${honName(t)}</h3><p class="muted fs12">${honPos(t)}${t.age?`, ${t.age}`:""} · ${honStints(t)}</p>${t.line?`<p>${esc(t.line)}</p>`:""}${t.honors?`<p class="muted">${esc(t.honors)}</p>`:""}<p><i>${esc(t.words)}</i></p>${honJob(t,d)}</div>`).join("")}</div>`:""}
    ${o.length?`<table class="scores">${vis.map(x=>honRow(x,S.team)).join("")}</table>${o.length>vis.length?`<p class="muted">and ${o.length-vis.length} more.</p>`:""}`:""}`}
function honShow(){
  let el=$("#honors");if(!el){el=document.createElement("div");el.id="honors";el.setAttribute("role","dialog");el.setAttribute("aria-modal","true");document.body.append(el)}
  const n=HON.pages.length,last=HON.i>=n-1;
  el.innerHTML=`<div class="hon ${HON.what}">${HON.pages[HON.i]()}<div class="hon-n">${n>1?`<span>${HON.i+1} of ${n}</span>`:""}${HON.i?`<button class="btn" onclick="honGo(-1)">Back</button>`:""}<button class="btn primary" id="honNext" onclick="honGo(1)">${last?"Close":"Next"}</button></div></div>`;
  el.style.display="block";el.scrollTop=0;$("#honNext").focus({preventScroll:true});honFace(el)}
/* la figurine du match en 3D, au maillot de l'équipe de sa carrière */
async function honFace(el){const i=el.querySelector("img[data-f]"),f=i&&HON.fig;if(!f||typeof R3D==="undefined"||!R3D.portrait)return;try{const u=await R3D.portrait(f.group,f.number,f.kit,420);if(u&&i.isConnected){i.src=u;i.hidden=false}}catch(e){}}
const honImg=t=>{HON.fig=t.figure||null;return t.figure?`<img data-f alt="" hidden>`:""}
function honGo(k){if(HON.i+k>=HON.pages.length){honClose();return}HON.i=Math.max(0,HON.i+k);honShow()}
function honClose(){const el=$("#honors");if(el)el.remove();const w=HON.seen;HON.seen=null;if(w)api("/api/honors_seen",{what:w}).then(honorsCheck).catch(()=>{});if(HON.back)HON.back.focus&&HON.back.focus()}
document.addEventListener("keydown",e=>{if(!document.getElementById("honors"))return;if(e.key==="Escape"){e.preventDefault();honClose()}else if(e.key==="ArrowRight")honGo(1);else if(e.key==="ArrowLeft"&&HON.i)honGo(-1)});
async function showFarewells(year,seen){
  const d=HON.data=await api("/api/farewells"+(year?"?year="+year:""));HON.back=document.activeElement;
  HON.pages=d.stars.map((t,i)=>()=>honStar(HON.data.stars[i],HON.data));
  if(d.cards.length||d.others.length)HON.pages.push(()=>`<div class="hon-top"><p class="hon-k">Offseason ${d.year}</p><h1>They have played their last game</h1></div>${honList(HON.data)}`);
  if(!HON.pages.length)return;HON.i=0;HON.what="bye";HON.seen=seen?"farewells":null;honShow()}
async function showCeremony(year,seen){
  const l=await api("/api/hof_ceremony?year="+year);if(!l.length)return;HON.back=document.activeElement;HON.pages=l.map(t=>()=>honInductee(t));HON.i=0;HON.what="gold";HON.seen=seen?"hall_of_fame":null;honShow()}
async function honOffer(id){try{await api("/api/farewell_job",{coach_id:id});HON.data.wishes.push(id);toast("Your offer is ready");honShow()}catch(e){toast(e.message,true)}}
/* une seule fois, au bon moment : la cérémonie en fin de saison, les départs au début de l'intersaison */
async function honorsCheck(){
  if(!["season_done","coach_hiring","resign","free_agency","draft","preseason"].includes(S.phase)||document.getElementById("honors"))return;
  let d;try{d=await api("/api/honors")}catch(e){return}
  if(!!NAV_BADGE.honors!==d.ballot){if(d.ballot)NAV_BADGE.honors=1;else delete NAV_BADGE.honors;renderNav()}
  if(d.pending.hall_of_fame)return showCeremony(d.pending.hall_of_fame,true);
  if(d.pending.farewells)return showFarewells(d.pending.farewells,true)}

/* ---------- page « Halls of Fame » ---------- */
let HON_TEAM=null;
function ballotCard(b){if(!b)return"";
  return`<div class="card bd-accent"><h2>Who joins your wall?</h2><p class="muted">The fans vote too, and your voice weighs as much as theirs. Follow them and they will love you for it. Pick someone they never liked and you will read about it. Without your vote before the season starts, the fans decide.</p>
    <div class="ballot">${b.finalists.map(c=>`<div><h3>${honName(c)}</h3><p class="muted fs12">${honPos(c)} · ${c.years} seasons with you</p><p>${esc(c.summary)}</p>${c.memory?`<ul>${honMem([c.memory])}</ul>`:""}<button class="btn primary" onclick="honVote('${c.id}','${esc(c.name).replace(/&#39;|'/g,"\\'")}')">Vote for ${esc(c.name.split(" ").slice(-1)[0])}</button></div>`).join("")}</div>
    <p><button class="btn" onclick="honVote(null,'')">Let the fans choose</button></p></div>`}
async function honVote(id,name){
  if(!await uiConfirm(id?`Vote for ${name}? There is one place this year.`:"Let the fans choose this year?"))return;
  try{const r=await api("/api/franchise_vote",{id}),pc=x=>Math.round(100*x)+"%";delete NAV_BADGE.honors;renderNav();
    const txt=r.by==="both"?"You and the fans agreed.":r.by==="you"?(r.disliked?"The fans did not want him. The papers will say so tomorrow.":"The fans had another name in mind, but your voice carried it."):id?"The fans wanted someone else, and there were too many of them.":"The fans made the call.";
    $("#modalBox").innerHTML=`<div class="told"><div class="ic">🏛️</div><h2>${esc(r.name)}</h2><p class="line">${txt}</p><p class="muted">Share of the fan vote: ${pc(r.shares[r.id])}. He will be honored at halftime of a home game next season.</p><button class="btn primary" onclick="closeModal();vHonors()">Continue</button></div>`;$("#modal").style.display="flex";$("#modalBox .btn").focus()}catch(e){toast(e.message,true)}}
async function vHonors(){
  const team=HON_TEAM||S.team,[h,f,b,st]=await Promise.all([api("/api/honors"),api("/api/franchise_hof?team="+encodeURIComponent(team)),api("/api/farewells"),api("/api/hall_of_fame?brief=1")]);if(tab!=="honors")return;
  $("#main").innerHTML=ballotCard(f.ballot)+`<div class="card"><h2>${esc(team)} Hall of Fame</h2>${f.members.length?`<table class="scores">${f.members.map(m=>`<tr><td class="num">${m.year}</td><td>${m.kind==="player"?`<a class="pl" onclick="showCareer('${m.id}')">${esc(m.name)}</a>`:esc(m.name)}</td><td>${m.kind==="coach"?"Head coach":posTag(m.position)}</td><td class="muted">${esc(m.summary)}</td></tr>`).join("")}</table>`:`<p class="muted">Nobody yet. One retired player or head coach can enter each year, two seasons after his last game, if he left a mark on the franchise.</p>`}
      <p><select aria-label="Team" onchange="HON_TEAM=this.value;vHonors()">${f.teams.map(t=>`<option ${t===team?"selected":""}>${esc(t)}</option>`).join("")}</select></p></div>
    <div class="card"><h2>League Hall of Fame <span class="muted fs12 fw4">${st.total} member${st.total===1?"":"s"}</span></h2>${(st.classes||[]).map(c=>`<h3 class="row" style="margin:10px 0 4px">Class of ${c.year} <button class="btn" onclick="showCeremony(${c.year})">Watch the ceremony</button></h3><table class="scores">${c.members.map(x=>`<tr><td><a class="pl" onclick="showCareer('${x.player_id}')">${esc(honNice(x.name))}</a></td><td>${posTag(x.position)}</td><td class="muted">${esc(x.summary||"")}</td></tr>`).join("")}</table>`).join("")||`<p class="muted">Nobody yet. Players can be elected 5 seasons after their last game.</p>`}</div>
    ${b.year?`<div class="card"><h2>Retired this year</h2><p>${b.stars.map(t=>esc(t.name)).concat(b.cards.map(t=>esc(t.name))).join(", ")||"Nobody of note"}${b.others.length?`, and ${b.others.length} others`:""}.</p><p class="row">${b.years.slice(0,8).map(y=>`<button class="btn" onclick="showFarewells(${y})">${y}</button>`).join("")}</p></div>`:""}`}
