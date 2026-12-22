/* ---------- Replay 2D (traces du moteur 2D : FootballEngine.view2d.play_view) ---------- */
const R2D={canvas:null,play:null,kits:{},t:0,playing:false,raf:null,last:null,speed:1,list:null,idx:0,shownId:null,mode:(()=>{try{return localStorage.getItem("replayMode")||"3d"}catch(e){return "3d"}})()};
/* 3D (replay3d.js) ou 2D : même trace, mêmes commandes ; sans WebGL on reste en 2D */
const r2dIs3D=()=>!R2D.flat&&R2D.mode==="3d"&&R3D.ok!==false;             // flat : match en 2D, toujours vu de dessus
const r2dLead=p=>r2dIs3D()&&p&&p.trace&&p.id!=="presnap"?R3D.lead(p):0, r2dTail=p=>r2dIs3D()&&p&&p.trace?R3D.tail(p):0.8;
function r2dMode(m){R2D.mode=m;try{localStorage.setItem("replayMode",m)}catch(e){}R2D.t=-r2dLead(R2D.play);R2D.playing=true;R2D.last=null;r2dTools();if(!R2D.raf)R2D.raf=requestAnimationFrame(r2dLoop)}
function r2dReview(){R2D.t=-r2dLead(R2D.play);R2D.playing=true;if(r2dIs3D())R3D.restart()}
function r2dTools(){const e=document.getElementById("r2dtools");if(!e)return;if(R2D.flat){e.innerHTML="";return}const on=r2dIs3D(),b=(k,l,cur,f)=>`<button class="btn ${cur===k?"primary":""}" aria-pressed="${cur===k}" onclick="${f}('${k}')">${l}</button>`;
  e.innerHTML=b("3d","3D",on?"3d":"2d","r2dMode")+b("2d","2D",on?"3d":"2d","r2dMode")+(on?`<span class="muted fs12">Camera</span>`+[["back","Behind"],["tv","TV"],["ground","Field level"]].map(([k,l])=>b(k,l,R3D.cam,"r2dCam")).join("")+`<button class="btn" aria-pressed="${RSND.on()}" title="Stadium sound" onclick="RSND.toggle();r2dTools()">${RSND.on()?"🔊":"🔇"}</button>`:"")+(R2D.mode==="3d"&&R3D.ok===false?`<span class="muted fs12">3D is not available in this browser.</span>`:"")}
function r2dCam(k){R3D.view(k);r2dTools()}
const r2dKit=t=>R2D.kits[t]||{fill:"#888",trim:"#fff",text:"#fff"};
function r2dShow(play,kits){r2dTools();R2D.play=play;R2D.kits=kits||R2D.kits;R2D.t=-r2dLead(play);R2D.playing=true;R2D.last=null;if(!R2D.raf)R2D.raf=requestAnimationFrame(r2dLoop)}
function r2dLoop(ts){
  R2D.raf=null;const cv=document.getElementById("r2d");if(!cv||!R2D.play)return;
  if(R2D.last===null)R2D.last=ts;const dt=Math.min(.1,(ts-R2D.last)/1000);R2D.last=ts;const was=R2D.t;
  if(R2D.playing){R2D.t+=dt*R2D.speed;const dur=r2dDuration(R2D.play);     // sans trace (punt, touchback...) : le texte reste le temps d'être lu
    if(R2D.t>dur+r2dTail(R2D.play)){if(R2D.list&&R2D.idx<R2D.list.plays.length-1&&document.getElementById("r2dauto")?.checked){r2dStep(1)}else{R2D.t=r2dIs3D()?R2D.t:dur;R2D.playing=false}}}
  const box=document.getElementById("r3d");
  if(r2dIs3D()&&R3D.ok===null&&!R2D.wait){R2D.wait=true;R3D.load().then(()=>r2dTools())}                 // premier affichage : le 2D tient la place pendant le chargement
  const on=r2dIs3D()&&R3D.ok===true;box.style.display=on?"block":"none";cv.style.display=on?"none":"block";
  if(on)try{const[home,away]=Object.keys(R2D.kits);Object.assign(R3D,{home,away,kits:R2D.kits});R3D.draw(box,R2D.play,r2dKit(R2D.play.offense),r2dKit(R2D.play.defense),R2D.t,R2D.playing?dt*R2D.speed:dt,e=>was<e&&R2D.t>=e)}catch(e){console.error(e);R3D.ok=false;r2dTools()}
  else r2dDraw(cv);
  R2D.raf=requestAnimationFrame(r2dLoop);
}
/* à enchaîner depuis le dernier appel : plusieurs actions, ou une seule sans trace (elle n'est pas dans la « dernière action » animée) */
const r2dUnseen=l=>{const r=(l&&l.recent)||[];return r.length>1||(r.length===1&&!r[0].trace)?r:null};
const r2dDuration=p=>p&&p.trace?p.trace.frames.length*p.trace.dt:2.5;
function r2dDraw(cv){
  const cx=cv.getContext("2d"),p=R2D.play,tr=p.trace,W=53.333;
  const fr=tr?Math.max(0,Math.min(tr.frames.length-1,Math.floor(R2D.t/tr.dt))):0;
  let x0=-10,span=120;
  if(tr){const bx=tr.ball[fr][0]/tr.scale;span=46;x0=Math.min(Math.max(bx-span*0.4,-10),110-span)}
  const sx=cv.width/span,sy=cv.height/W,X=x=>(x-x0)*sx,Y=y=>cv.height-y*sy;
  cx.fillStyle="#2f6b33";cx.fillRect(0,0,cv.width,cv.height);
  cx.fillStyle=r2dKit(p.offense).fill;cx.fillRect(X(-10),0,10*sx,cv.height);
  cx.fillStyle=r2dKit(p.defense).fill;cx.fillRect(X(100),0,10*sx,cv.height);
  cx.strokeStyle="rgba(255,255,255,.5)";cx.textAlign="center";
  for(let y=0;y<=100;y+=5){cx.lineWidth=y%10?1:2;cx.beginPath();cx.moveTo(X(y),0);cx.lineTo(X(y),cv.height);cx.stroke()}
  cx.fillStyle="rgba(255,255,255,.6)";cx.font=`${Math.max(10,1.3*sx)}px system-ui`;
  for(let y=10;y<100;y+=10)cx.fillText(y<=50?y:100-y,X(y),Y(12));
  const los=tr?tr.los:p.yard;
  cx.strokeStyle="#60a5fa";cx.lineWidth=3;cx.beginPath();cx.moveTo(X(los),0);cx.lineTo(X(los),cv.height);cx.stroke();
  if(p.dist&&p.down){const f=Math.min(100,los+p.dist);cx.strokeStyle="#facc15";cx.beginPath();cx.moveTo(X(f),0);cx.lineTo(X(f),cv.height);cx.stroke()}
  if(!tr){cx.fillStyle="rgba(0,0,0,.55)";cx.fillRect(0,cv.height/2-24,cv.width,48);cx.fillStyle="#fff";cx.font="15px system-ui";cx.fillText(p.text.slice(0,110),cv.width/2,cv.height/2+5);return}
  const sc=tr.scale,row=tr.frames[fr],r=Math.max(5,Math.min(14,0.5*sx));
  tr.players.forEach((pl,k)=>{const x=row[2*k]/sc,y=row[2*k+1]/sc,kt=r2dKit(pl.t==="O"?p.offense:p.defense);
    cx.beginPath();cx.arc(X(x),Y(y),r,0,2*Math.PI);cx.fillStyle=kt.fill;cx.fill();cx.strokeStyle=kt.trim;cx.lineWidth=2;cx.stroke();
    cx.fillStyle=kt.text;cx.font=`bold ${Math.max(9,r*1.1)}px system-ui`;cx.fillText(pl.g,X(x),Y(y)+r*0.38)});
  const b=tr.ball[fr],bz=b[2]/sc;cx.beginPath();cx.ellipse(X(b[0]/sc),Y(b[1]/sc),r*0.55+bz*0.6,r*0.38+bz*0.4,0,0,2*Math.PI);cx.fillStyle="#f59e0b";cx.fill();
  cx.textAlign="left";cx.fillStyle="rgba(0,0,0,.5)";cx.fillRect(6,6,62,20);cx.fillStyle="#fff";cx.font="12px system-ui";cx.fillText(`${(fr*tr.dt).toFixed(1)} s`,12,20);
}
function r2dStep(d){if(!R2D.list)return;R2D.idx=Math.max(0,Math.min(R2D.list.plays.length-1,R2D.idx+d));r2dShow(R2D.list.plays[R2D.idx]);const t=document.getElementById("r2dtext");if(t)t.textContent=(R2D.play.head?R2D.play.head+" — ":"")+R2D.play.text}
function r2dJump(id){
  if(!R2D.list)return;let i=R2D.list.plays.findIndex(p=>p.id===id);
  if(i<0&&R2D.full){R2D.list={plays:R2D.full.plays};R2D.onlyHl=false;i=R2D.list.plays.findIndex(p=>p.id===id)}
  if(i>=0){R2D.idx=i;r2dStep(0);document.getElementById("r2dbox").scrollIntoView({behavior:"smooth"})}
}
function r2dCard(title,extra=""){
  return `<div class="card"><h3 class="mt0">${title}</h3><div id="r2dbox"><canvas id="r2d" width="880" height="400" style="width:100%;border-radius:8px;display:block"></canvas><div id="r3d" style="display:none;position:relative;aspect-ratio:16/9;max-height:62vh;width:100%;border-radius:8px;overflow:hidden;background:#59b8f2"></div></div>
    <p class="row my6" id="r2dtools"></p>
    <p class="row my6"><button class="btn" onclick="r2dReview()">↺ Review</button>
    <button class="btn" onclick="R2D.playing=!R2D.playing">⏯</button>
    <select onchange="R2D.speed=parseFloat(this.value)">${[.25,.5,1,2].map(s=>`<option value="${s}" ${R2D.speed===s?"selected":""}>×${s}</option>`).join("")}</select>${extra}</p>
    <div class="muted fs12" id="r2dtext"></div></div>`;
}
async function openFullReplay(gameId){
  try{const data=await api("/api/replay"+(gameId?"?game_id="+encodeURIComponent(gameId):""));
    const all=data.plays,hl=all.filter(p=>p.hl);R2D.full=data;R2D.gameId=gameId;R2D.flat=false;
    const only=!!R2D.onlyHl&&hl.length>0;
    R2D.list={plays:only?hl:all};R2D.kits=data.kits;R2D.idx=0;
    if(!all.some(p=>p.trace)){toast("No 2D action played in this game",true);return}
    const HL={td:"TD",turnover:"Fumble",sack:"Sack",big:"Big gain",onside:"Onside kick"};
    $("#main").innerHTML=r2dCard(`Replay: ${esc(data.away)} @ ${esc(data.home)} (${data.final[data.away]}-${data.final[data.home]})`,
      ` <button class="btn" onclick="r2dStep(-1)">◀ Action</button><button class="btn" onclick="r2dStep(1)">Action ▶</button>
        <label><input type="checkbox" id="r2dauto" checked> Chain</label>
        <button class="btn ${only?"primary":""}" onclick="R2D.onlyHl=${!only};openFullReplay(R2D.gameId)" ${hl.length?"":"disabled"}>Highlights (${hl.length})</button>
        <button class="btn" onclick="LIVE?renderLive():vSeason()">Return</button>`)+
      (hl.length?`<div class="card"><h3 class="mt0">Highlights</h3>${hl.map(p=>`<a class="pl" style="display:block;padding:2px 0" onclick="r2dJump(${p.id})"><b>${HL[p.hl]}</b> · Q${p.q} · ${esc(p.text.slice(0,120))}</a>`).join("")}</div>`:"");
    R2D.shownId=null;r2dStep(0);
  }catch(e){toast(e.message,true)}
}

/* ---------- Match en direct ---------- */
/* le front choisi ne vaut que pour les packages qui le permettent */
const frontFor=p=>((LIVE&&LIVE.options&&LIVE.options.front)||[]).some(x=>x.id===LS.d_front&&x.personnel.includes(p))?LS.d_front:null;
const blitzFor=p=>((LIVE&&LIVE.options&&LIVE.options.blitz)||[]).some(x=>x.id===LS.d_blitz&&(!x.personnel||x.personnel===p))?LS.d_blitz:"none";
const coverFor=p=>{const x=((LIVE&&LIVE.options&&LIVE.options.coverage)||[]).find(x=>x.id===LS.d_coverage);return x&&x.personnel&&x.personnel!==p?"cover_3":LS.d_coverage};
let LIVE=null, LS={kind:"pass",personnel:"11",play:null,tag:"",d_personnel:"nickel",d_coverage:"cover_3",d_blitz:"none",d_front:"",d_tag1:"",d_tag2:"",formation:"",motion:"",nh:null,press:false,show:false};
/* deux façons de jouer : 2D action par action (cet écran), ou 3D en temps réel (gameday.js) */
async function startLive(){
  const mode=await GD.choose();if(!mode)return;
  if(mode==="3d"&&R3D.ok!==true&&!await R3D.load()){toast("3D is not available in this browser: play in 2D instead.",true);return}
  try{LS.watching=false;clearTimeout(LS.timer);LIVE=await api("/api/live_start",{mode});LS.play=null;renderLive()}catch(e){toast(e.message,true)}
}
async function liveSend(payload){
  if(GD.on)return GD.send(payload);
  clearTimeout(LS.timer);
  try{LIVE=await api("/api/live_decide",{id:LIVE.pending?LIVE.pending.id:null,...payload});LS.play=null;renderLive()}catch(e){toast(e.message,true)}
}
function halfToggle(side,k){const a=LS.h[side],i=a.indexOf(k);if(i>=0)a.splice(i,1);else a.push(k);renderLive()}
function halfDouble(key,id){const a=LS.h[key],i=a.indexOf(id);if(i>=0)a.splice(i,1);else a.push(id);renderLive()}
function halfSuggested(){const s=LIVE.pending.suggested;LS.h={id:LIVE.pending.id,off:[...s.offense],def:[...s.defense],dr:[...s.double_rushers],dv:[...s.double_receivers]};renderLive()}
function halfApply(){const h=LS.h;liveSend({action:"call",plan:{offense:h.off,defense:h.def,double_rushers:h.dr,double_receivers:h.dv}})}
// No huddle : en 2-minute offense la case est cochée d'office, en 5-minute offense elle est grisée ; le choix du joueur reste actif d'un jeu à l'autre
function nhOn(p){if(p.clock_mode==="milk")return false;return LS.nh===null?p.clock_mode==="hurry":LS.nh}
function liveCustom(i){const x=cache.playbook.custom_plays[i],p=LIVE.pending;if(x&&p)liveSend({action:"call",call:{custom:x.name,no_huddle:nhOn(p)}})}
function liveCall(){
  const p=LIVE.pending;if(!p)return;
  if(p.kind==="offense"){
    if(!LS.play){toast("Choose a play",true);return}
    liveSend({action:"call",call:{personnel:LS.personnel,kind:LS.kind,play:LS.play,tag:LS.kind==="pass"?LS.tag:"",formation:LS.formation,motion:LS.motion||"",no_huddle:nhOn(p)}});
  }else if(p.kind==="defense"){
    liveSend({action:"call",call:{personnel:LS.d_personnel,coverage:coverFor(LS.d_personnel),blitz:blitzFor(LS.d_personnel),tags:[LS.d_tag1,LS.d_tag1?LS.d_tag2:""],press:LS.press,show:LS.show,front:frontFor(LS.d_personnel)}});
  }
}
const liveAuto=()=>liveSend({action:"auto"});
async function liveAutoRest(){clearTimeout(LS.timer);if(await uiConfirm("Let the AI staff play out the rest of the game?"))liveSend({action:"auto_rest"});else renderLive()}
/* spectateur (mode GM) : lecture automatique, l'action suivante part quand l'animation de la précédente est finie */
function watchSchedule(){
  clearTimeout(LS.timer);
  if(!LS.watching||!LIVE||!LIVE.pending||LIVE.pending.kind!=="watch")return;
  const plays=r2dUnseen(LIVE)||[LIVE.replay];
  const secs=plays.reduce((t,p)=>t+(r2dLead(p)+r2dDuration(p)+r2dTail(p)+0.1)/R2D.speed,0.3);
  LS.timer=setTimeout(()=>{if(LS.watching&&document.getElementById("watchAuto"))liveSend({action:"next"})},secs*1000);
}
const toggleAutoPlay=()=>{LS.watching=!LS.watching;if(LS.watching&&!R2D.playing)liveSend({action:"next"});else renderLive()};
async function liveFinish(){
  try{const po=LIVE&&LIVE.playoff, pre=LIVE&&LIVE.preseason;await api("/api/live_close",{});LIVE=null;document.body.classList.remove("live");cache={};
    if(pre)startJob("/api/preseason_advance",{});else startJob(po?"/api/playoff_round":"/api/season_sim",po?{}:{weeks:1})}catch(e){toast(e.message,true)}
}
async function liveAbandon(){
  if(!await uiConfirm("Quit: the AI staff finishes the game in your place. Continue?"))return;
  try{LIVE=await api("/api/live_decide",{action:"auto_rest"});renderLive()}catch(e){toast(e.message,true)}
}
const pickLS=(k,v)=>{LS[k]=v;renderLive()};
const fmtClock=c=>`${Math.floor(c/60)}:${String(c%60).padStart(2,"0")}`;
/* dernière action jouée, affichée en haut (tableau de score) et dans le panneau d'appel vide */
function lastPlayHtml(l,compact){
  const e=(l.events||[])[0];if(!e)return "";
  return `<div class="lastplay${compact?" compact":""}"><span class="muted">Last play${e.headline?` · ${esc(e.headline)}`:""}</span><div><b>${esc(e.text)}</b>${e.score?` <span class="muted">— ${Object.entries(e.score).map(([t,v])=>esc(t)+" "+v).join(" · ")}</span>`:""}</div>${!compact&&e.detail?`<div class="muted fs11">${esc(e.detail)}</div>`:""}</div>`;
}
function renderLive(){
  const l=LIVE;if(!l){vSeason();return}
  if(GD.on){GD.draw();return}
  if(l.real&&!l.finished){(R3D.ok===true?Promise.resolve(true):R3D.load()).then(ok=>{if(ok){document.body.classList.add("live");GD.open(l)}else toast("3D is not available in this browser: let the staff finish this game, then play in 2D.",true)});if(R3D.ok!==false){$("#main").innerHTML=`<div class="card muted">Entering the stadium…</div>`;return}}
  if(typeof tutLiveArrive==="function")setTimeout(tutLiveArrive,400);   // tutoriel du match en direct, proposé la première fois
  document.body.classList.toggle("live",!l.finished);
  const me=l.user, opp=l.opponent, ord=ordinal;
  const dots=n=>"●".repeat(n)+"○".repeat(Math.max(0,3-n));
  const pos=l.yard_line, fd=Math.min(100,pos+l.distance), ownSide=pos<=50?`On ${esc(l.offense)} ${pos}`:`On the opponent ${100-pos}`;
  const board=`<div class="card"><div class="row" style="justify-content:space-between;align-items:center">
    <div><b style="font-size:20px">${esc(l.away)} ${l.score[l.away]}</b> <span class="muted">@</span> <b style="font-size:20px">${esc(l.home)} ${l.score[l.home]}</b></div>
    <div>${l.finished?"<b>Game Over</b>":`<b>${l.overtime?"Extensions":"Q"+l.quarter}</b> · ${fmtClock(l.clock)}`}</div>
    <div class="muted">TO: ${esc(l.away)} ${dots(l.timeouts[l.away]||0)} · ${esc(l.home)} ${dots(l.timeouts[l.home]||0)}</div>${l.momentum?`<div class="muted" title="Momentum: touchdowns and turnovers boost morale, which then drops">Momentum: ${esc(l.away)} ${momTag(l.momentum[l.away])} · ${esc(l.home)} ${momTag(l.momentum[l.home])}</div>`:""}</div>
    ${l.finished?"":lastPlayHtml(l,true)}${l.finished?"":`<p class="my6"><b>${esc(l.offense)}</b> on ball: ${ord(l.down)} & ${l.distance} · ${ownSide}</p>
    <div style="position:relative;height:18px;background:var(--chip);border-radius:9px;overflow:hidden">
      <div style="position:absolute;left:0;width:${pos}%;height:100%;background:var(--accent);opacity:.25"></div>
      <div style="position:absolute;left:${fd}%;top:0;width:3px;height:100%;background:#e6b800" title="1st down"></div>
      <div style="position:absolute;left:calc(${pos}% - 6px);top:3px;width:12px;height:12px;border-radius:50%;background:var(--accent)" title="Ball"></div></div>
    <div class="muted" style="display:flex;justify-content:space-between;font-size:11px"><span>${esc(l.offense)} end zone</span><span>opponent end zone</span></div>
    ${l.has_sheet?`<div class="muted" style="font-size:12px;margin-top:6px">Sheet — ${l.sheet_now?`${esc(l.sheet_now.label)}: ${l.sheet_now.entries.map(e=>esc(e.personnel)+" "+esc(sheetLabel(l.options,e))).join(" · ")}`:"no game scheduled in this situation (coordinator decides)"}</div>`:""}
    ${l.has_sheet?`<p class="row mt6 mb0"><span class="muted">${l.script?"Script mode: you call every play.":`Play calling sheet active (${l.sheet_calls} plays called).`}</span>
      <button class="btn" onclick="liveSend({action:'${l.script?"sheet":"script"}'})">${l.script?"Back to sheet":"Switch to script mode"}</button></p>`:""}
    ${l.spectate?`<p class="muted mt6 mb0">GM Mode: you watch, your AI coach makes the calls.</p>`:`<p class="row mt6 mb0"><span class="muted">${l.presnap?"Pre-snap mode: you see the defense set before each snap of your offense and can change plays.":"Pre-snap mode disabled."}</span>
      <button class="btn" onclick="liveSend({action:'${l.presnap?"presnap_off":"presnap_on"}'})">${l.presnap?"Disable pre-snap":"Activate pre-snap"}</button></p>`}`}</div>`;
  const rt=LS.rtab||"log", rtabs=`<div class="pbtabs">${[["log","Game play"],["team","Team stats"],["players","Player stats"]].map(([k,t])=>`<button class="pbtab ${rt===k?"on":""}" onclick="LS.rtab='${k}';renderLive()">${t}</button>`).join("")}</div>`;
  const log=rt==="team"?`<div class="card">${rtabs}${teamStatsTable(l)}</div>`:rt==="players"?`<div class="card">${rtabs}${playerStatsTables(l)}</div>`:`<div class="card">${rtabs}<div style="max-height:520px;overflow:auto">${l.events.map(e=>
    `<div style="padding:4px 0;border-bottom:1px solid var(--line);${e.points||e.turnover?"background:rgba(120,160,255,.12);":""}"><div class="muted fs11">${esc(e.headline)}</div>
     <div style="${e.mine?"font-weight:600":""}">${esc(e.text)}${e.score?` <b>— ${Object.entries(e.score).map(([t,v])=>esc(t)+" "+v).join(" · ")}</b>`:""}</div>
     ${e.detail?`<div class="muted fs11">${esc(e.detail)}</div>`:""}</div>`).join("")}</div></div>`;
  const lp=l.last_play&&l.last_play.reads&&l.last_play.reads.length?`<p class="muted fs12">Last pass — QB reads: ${l.last_play.reads.map(r=>`${esc(r.name.split(" ").pop())} (${r.open>0?"+":""}${r.open})${r.thrown?" ✓":""}`).join(" → ")}</p>`:"";
  let panel="";
  if(l.error)panel=`<div class="card"><p class="bad">Engine error: ${esc(l.error)}</p></div>`;
  else if(l.finished){
    const f=l.final, t=f?f.teams:null;
    panel=`<div class="card"><h2>Game over: ${esc(me)} ${l.score[me]} - ${l.score[opp]} ${esc(opp)}</h2>
      ${t?`<table class="scores"><tr><th class="num">${esc(me)}</th><th></th><th class="num">${esc(opp)}</th></tr>${[["Yards","yards"],["Passing Yards","pass_yards"],["Rushing yards","rush_yards"],["1st downs","first_downs"],["3rd down","third_down"],["Fumbles lost","turnovers"]].map(([lab,k])=>`<tr><td class="num">${t[me][k]}</td><td class="muted" style="text-align:center">${lab}</td><td class="num">${t[opp][k]}</td></tr>`).join("")}</table>`:""}
      <p class="row"><button class="btn primary" onclick="liveFinish()">${l.playoff?"Finish round →":l.preseason?"End preseason game →":"End week →"}</button></p>
      <p class="muted fs12">${l.preseason?"The other preseason games of the round are simulated (injuries and playbook learning included), then the results are recorded.":"The other games of the week (or round) are simulated, then the results are recorded."}</p></div>`;
  }else if(l.pending){
    panel=decisionPanel(l)+lp;
  }else panel=`<div class="card muted">The game advances...</div>`;
  const hints=l.hints&&(l.hints.defense||l.hints.offense)?`<div class="card"><h3 class="mt0">Trends seen during this game</h3>
    ${l.hints.defense?`<p>Opponent defense: ${l.hints.defense.man_pct}% of man · blitz ${l.hints.defense.blitz_pct}% · ${Object.entries(l.hints.defense.coverages).map(([k,v])=>k.replace("_"," ")+" "+v+"%").join(", ")}</p>`:""}
    ${l.hints.offense?`<p>Opponent offense (${esc(l.hints.offense.bucket)}): ${l.hints.offense.pass_pct}% pass / ${100-l.hints.offense.pass_pct}% run on ${l.hints.offense.plays} plays</p>`:""}</div>`:"";
  const look=l.pending&&l.pending.kind==="presnap"?l.pending.look:null;
  const kicked=(l.recent||[]).some(p=>!p.trace||p.trace.players.length&&p.down===0);   // en pré-snap, on montre d'abord les coups de pied passés depuis le dernier appel
  const rec=look?(kicked?[...l.recent,{...look,text:lookReading(look)}]:null):l.pending?r2dUnseen(l):null, shown=rec?rec[0]:look||l.replay;
  const field=shown?r2dCard(look&&!rec?"Pre-snap: the defense is set":rec?`Since your last call (${look?rec.length-1:rec.length} plays)${look?", then the defense set":""}`:"Last play on the field",look&&!rec?"":(rec?` <button class="btn" onclick="r2dStep(-1)">◀</button><button class="btn" onclick="r2dStep(1)">▶</button><label><input type="checkbox" id="r2dauto" checked> Chain</label>`:"")+` <button class="btn" onclick="openFullReplay()">Review the entire game</button>`):"";
  const wide=!!(l.pending&&!l.finished&&!l.error&&l.pending.kind==="offense");       // play calling Madden : panneau pleine largeur
  $("#main").innerHTML=board+(wide?panel:"")+`<div class="grid2"><div>${field}${wide?"":panel}${l.finished?"":hints}${l.finished?"":`<p class="row"><button class="btn" onclick="liveAutoRest()">${l.spectate?"Skip to the final score":"Let the staff finish the game"}</button></p>`}</div>${log}</div>`;
  R2D.flat=true;if(shown){R2D.list=rec?{plays:rec}:null;R2D.kits=l.kits||{};const sid=look?"presnap-"+l.pending.id:rec?"rec-"+l.pending.id:shown.id;if(rec&&R2D.shownId!==sid)R2D.idx=0;
    if(R2D.shownId!==sid){R2D.shownId=sid;r2dShow(shown,l.kits)}else{r2dTools();if(!R2D.raf)R2D.raf=requestAnimationFrame(r2dLoop)}
    const t=document.getElementById("r2dtext");if(t)t.textContent=look&&!rec?lookReading(look):(()=>{const q=rec&&R2D.play?R2D.play:shown;return (q.head?q.head+" — ":"")+q.text})()}
  watchSchedule();
}
function teamStatsTable(l){
  const b=l.box;if(!b)return "";const A=l.away,H=l.home,a=b.teams[A]||{},h=b.teams[H]||{};
  const rows=[["Plays","plays"],["Total yards","yards"],["Passing yards (net)","pass_yards"],["Rushing yards","rush_yards"],["1st downs","first_downs"],["3rd down","third_down"],["Sacks taken","sacks_taken"],["Turnovers","turnovers"],["Penalties","penalties"],["Explosive plays","explosive"]];
  return `<table class="scores"><tr><th class="num">${esc(A)}</th><th></th><th class="num">${esc(H)}</th></tr>${rows.map(([t,k])=>`<tr><td class="num">${a[k]??0}</td><td>${t}</td><td class="num">${h[k]??0}</td></tr>`).join("")}</table>`;
}
function playerStatsTables(l){
  const b=l.box;if(!b)return "";
  const cols={passing:[["Passing",["cmp/att","yds","td","int","sacked"]],r=>({"cmp/att":r.cmp+"/"+r.att,yds:r.yds,td:r.td,int:r.int,sacked:r.sacked})],
    rushing:[["Rushing",["att","yds","td"]],r=>r],receiving:[["Receiving",["rec/tgt","yds","td"]],r=>({"rec/tgt":r.rec+"/"+r.tgt,yds:r.yds,td:r.td})],
    defense:[["Defense",["tkl","sck","int"]],r=>r],kicking:[["Kicking",["fg"]],r=>({fg:r.fgm+"/"+r.fga})]};
  return [l.user,l.opponent].map(t=>{const c=(b.players||{})[t]||{};
    return `<h3 style="margin:10px 0 4px">${esc(t)}</h3>`+Object.keys(cols).filter(k=>(c[k]||[]).length).map(k=>{const [[title,hd],fn]=cols[k];
      return `<table class="scores mb8"><tr><th>${title}</th>${hd.map(x=>`<th class="num">${x}</th>`).join("")}</tr>${c[k].slice(0,6).map(r=>{const v=fn(r);
        return `<tr><td>${esc(r.name.split(/\s+/).filter(Boolean).reverse().join(" "))} <span class="muted">${esc(r.pos)}</span></td>${hd.map(x=>`<td class="num">${v[x]}</td>`).join("")}</tr>`}).join("")}</table>`}).join("")}).join("");
}
/* lecture de l'alignement pré-snap : safeties profonds, joueurs dans la boîte, défenseurs collés aux receveurs */
function lookReading(look){
  const tr=look.trace,sc=tr.scale,row=tr.frames[0],los=tr.los,by=tr.ball[0][1]/sc;
  const pl=tr.players.map((x,k)=>({...x,x:row[2*k]/sc,y:row[2*k+1]/sc}));
  const D=pl.filter(x=>x.t==="D"),deep=D.filter(x=>x.x>los+9).length,box=D.filter(x=>x.x<=los+6&&Math.abs(x.y-by)<=6).length;
  const shell=deep>=2?"shell with 2 deep safeties (Cover 2 / 4 / 6 probable)":deep===1?"1 deep safety (Cover 1 / 3 probable)":"no deep safety (Cover 0: likely blitz)";
  return `Read: ${shell} · ${box} defenders in the box${box>=8?" (loaded box: the race is difficult)":box<=6?" (light box: the race is favorable)":""}.`;
}
function lookList(rows,title,cls){
  return rows&&rows.length?`<div class="row mb8" style="flex-wrap:wrap;gap:6px"><b class="${cls}">${title}</b>${rows.map(r=>`<span class="chip">${esc(r.formation_label)} + ${esc(r.motion_label)} → ${esc(r.play_label)} <span class="muted">${r.seen} of ${r.total}</span></span>`).join("")}</div>`:"";
}
function btnGrid(items,key,cur,onclickKey,extra=""){
  return items.map(o=>`<button class="btn ${cur===o.id?"primary":""}" onclick="pickLS('${onclickKey}','${esc(String(o.id).replace(/\\/g,"\\\\").replace(/'/g,"\\'"))}')" ${extra}>${esc(o.label)}</button>`).join(" ");
}
const sheetLabel=(o,e)=>((o[e.kind]||[]).find(x=>x.id===e.play)||{}).label||e.play;
const ordinal=n=>n+({1:"st",2:"nd",3:"rd"}[n]||"th");
function pickPlay(id){const o=LIVE.options;LS.play=id;LS.kind=o.run.some(x=>x.id===id)?"run":"pass";renderLive()}
/* choix du coordinateur, appelés en un clic (match en 3D : la play clock tourne) */
function suggestRow(p){
  const s=p.suggest;if(!s||!s.length)return "";const off=p.kind==="offense",book=cache.playbook,o=LIVE.options;
  const card=(x,i)=>{const d=off&&book&&book.plays.find(y=>y.id===x.play),f=off&&o.formations.find(y=>y.id===x.formation);
    return `<button class="sgcard" onclick="liveSuggest(${i})">${off?(d?playSvg(d.diagram,false):`<div class="tileph"></div>`):""}<b>${esc(x.label)}</b><span>${off?`${x.kind==="run"?"Run":"Pass"} · ${esc(f?f.label:x.personnel)}`:esc(x.detail)}</span></button>`};
  return `<div class="sgrow"><span class="muted">Your coordinator suggests</span><div class="sgcards">${s.map(card).join("")}</div></div>`}
function liveSuggest(i){const p=LIVE&&LIVE.pending,x=p&&p.suggest&&p.suggest[i];if(!x)return;const {label,detail,...call}=x;if(p.kind==="offense")call.no_huddle=nhOn(p);liveSend({action:"call",call})}
function decisionPanel(l){
  const p=l.pending, o=l.options, ord=ordinal;
  const auto=`<button class="btn" onclick="liveAuto()" title="The coordinator calls this play">Let the coordinator decide</button>`;
  if(p.kind==="watch"){
    return `<div class="card"><h2 class="mt0">${esc(p.offense)} ball · ${ord(l.down)} & ${l.distance}</h2>
      <p class="row"><button class="btn primary" onclick="LS.watching=false;liveSend({action:'next'})">Next play ▶</button>
      <button class="btn" onclick="LS.watching=false;liveSend({action:'drive'})">Skip this drive ⏭</button>
      <button class="btn" id="watchAuto" onclick="toggleAutoPlay()">${LS.watching?"⏸ Pause":"⏯ Auto play"}</button></p></div>`;
  }
  if(p.kind==="offense"){
    const fsel=LS.formation?o.formations.find(f=>f.id===LS.formation):null, bk=cache.playbook;
    const inForm=id=>{if(!fsel||!bk)return true;const d=bk.plays.find(x=>x.id===id);return !d||(d.formations||[]).includes(fsel.set)&&((d.formation_snaps||{})[fsel.set]||[]).includes(fsel.snap)};
    const all=[...o.run.map(x=>({...x,kind:"run"})),...o.pass.map(x=>({...x,kind:"pass"}))].filter(x=>inForm(x.id));
    if(LS.play&&!all.some(x=>x.id===LS.play))LS.play=null;
    const cats=(o.categories||[]).map(c=>({...c,n:all.filter(x=>x.category===c.id).length})).filter(c=>c.n);
    const q=(LS.q||"").trim().toLowerCase();
    if(!cats.some(c=>c.id===LS.cat))LS.cat=(cats.find(c=>c.id==="run")||cats[0]||{}).id;
    const inCat=all.filter(x=>x.category===LS.cat);
    const subs=[];inCat.forEach(x=>{if(x.concept_label&&!subs.some(s=>s.id===x.concept))subs.push({id:x.concept,label:x.concept_label})});
    if(LS.sub&&!subs.some(s=>s.id===LS.sub))LS.sub="";
    const shown=q?all.filter(x=>x.label.toLowerCase().includes(q)||(x.concept_label||"").toLowerCase().includes(q)):inCat.filter(x=>!LS.sub||x.concept===LS.sub);
    const tabs=cats.map(c=>`<button class="pbtab ${!q&&c.id===LS.cat?"on":""}" onclick="LS.cat='${c.id}';LS.sub='';LS.q='';renderLive()">${esc(c.label)} <span>${c.n}</span></button>`).join("");
    const subbar=!q&&subs.length>1?`<div class="subchips"><button class="chip ${!LS.sub?"on":""}" onclick="LS.sub='';renderLive()">All <span>${inCat.length}</span></button>${subs.map(s=>`<button class="chip ${LS.sub===s.id?"on":""}" onclick="LS.sub='${s.id}';renderLive()">${esc(s.label)} <span>${inCat.filter(x=>x.concept===s.id).length}</span></button>`).join("")}</div>`:"";
    const book=cache.playbook;
    if(!book)playPreview("",renderLive);
    const fk=LS.formation?LS.formation+"|"+LS.personnel:"", fd=(cache.fdiag||{})[fk];
    if(fk&&!fd&&!(cache.fdiagLoading||{})[fk]){(cache.fdiagLoading=cache.fdiagLoading||{})[fk]=true;
      api("/api/play_diagrams?formation="+encodeURIComponent(LS.formation)+"&personnel="+encodeURIComponent(LS.personnel)).then(r=>{(cache.fdiag=cache.fdiag||{})[fk]=r;renderLive()}).catch(()=>{}).finally(()=>{cache.fdiagLoading[fk]=false})}
    const dgm=id=>{const d=book&&book.plays.find(x=>x.id===id);return fk?(fd?fd[id]:null):d?d.diagram:null};      // schéma dans la formation choisie
    const diag=id=>{const g=dgm(id);return g?playSvg(g,false):`<div class="tileph"></div>`};
    const tiles=shown.length?shown.map(x=>`<button class="ptile ${LS.play===x.id?"on":""}" onclick="pickPlay('${x.id}')" ondblclick="pickPlay('${x.id}');liveCall()" title="${esc(x.label)}">${diag(x.id)}<b>${esc(x.label)}</b>${q?`<span class="muted">${esc(x.concept_label||x.kind)}</span>`:""}</button>`).join(""):`<p class="muted" style="padding:14px">No play matches this search.</p>`;
    const sh=l.sheet_now&&l.sheet_now.entries.length?`<div class="row mb8"><b>Sheet (${esc(l.sheet_now.label)})</b> ${l.sheet_now.entries.map(e=>`<button class="btn" onclick='liveSend({action:"call",call:${JSON.stringify({personnel:e.personnel,kind:e.kind,play:e.play,tag:e.tag||"",formation:e.formation||""})}})'>${esc(e.personnel)} · ${esc(sheetLabel(o,e))}${e.tag?" ["+esc(e.tag.replace(/_/g," "))+"]":""}</button>`).join(" ")}</div>`:"";
    const chosen=LS.play?all.find(x=>x.id===LS.play):null;
    const rules=o.formation_rules||{};
    const allowed=f=>{const r=(rules[f.id]||{})[LS.personnel];return r===undefined||(chosen?r.includes(chosen.kind):r.length>0)};
    const forms=o.formations.filter(allowed);
    const sets=[];forms.forEach(f=>{let g=sets.find(x=>x.id===f.set);if(!g){g={id:f.set,label:f.set_label||f.label,items:[]};sets.push(g)}g.items.push(f)});
    const snapTxt={under_center:"Under center",shotgun:"Shotgun",pistol:"Pistol"};
    if(LS.formation&&!forms.some(f=>f.id===LS.formation))LS.formation="";
    const motionOk=m=>m.kinds.includes(LS.kind)&&(!m.formations||!LS.formation||m.formations.includes(LS.formation));
    if(LS.motion&&!(o.motions||[]).some(m=>m.id===LS.motion&&motionOk(m)))LS.motion="";
    const fcol=`<button class="fbtn ${!LS.formation?"on":""}" onclick="LS.formation='';renderLive()"><b>Auto</b><span>best for the play</span></button>`+sets.map(g=>g.items.length===1?`<button class="fbtn ${LS.formation===g.items[0].id?"on":""}" onclick="LS.formation='${g.items[0].id}';renderLive()"><b>${esc(g.label)}</b><span>${esc(snapTxt[g.items[0].snap]||"")}</span></button>`
      :`<div class="fgrp"><b>${esc(g.label)}</b>${g.items.map(f=>`<button class="fbtn ${LS.formation===f.id?"on":""}" onclick="LS.formation='${f.id}';renderLive()"><span>${esc(snapTxt[f.snap]||f.snap)}</span></button>`).join("")}</div>`).join("");
    const info=chosen?(()=>{const d=book&&book.plays.find(x=>x.id===chosen.id);return `<div class="madname">${esc(chosen.label)}</div><div class="muted" style="font-size:12px;margin-bottom:6px">${esc(chosen.concept_label||"")} · ${chosen.kind==="run"?"Run":"Pass"}${chosen.depth?" · "+esc(chosen.depth):""}</div>${d&&dgm(d.id)?`<div class="pvw">${playSvg(dgm(d.id),true)}</div>${d.note?`<p class="muted" style="font-size:12px;margin:6px 0">${esc(d.note)}</p>`:""}${d.beats&&d.beats.length?`<div class="muted fs12">Beats: ${d.beats.slice(0,4).map(b=>esc(String(b).replace(/_/g," "))).join(", ")}</div>`:""}`:""}`})():`<div class="muted" style="padding:10px 4px">Pick a play (double-click to call it right away).</div>${lastPlayHtml(LIVE,false)}`;
    const mine=(book&&book.custom_plays)||[];
    const myRow=mine.length?`<div class="row mb8"><b>My plays</b> ${mine.map((x,i)=>`<button class="btn" onclick="liveCustom(${i})">${esc(x.name)}</button>`).join(" ")}</div>`:"";
    return `<div class="card madden"><div class="row jsb"><h2 class="m0">Your offense · ${ordinal(p.down)} & ${p.distance}</h2>
        <input type="search" placeholder="Search a play…" value="${esc(LS.q||"")}" oninput="LS.q=this.value;renderLive();const e=document.getElementById('pq');if(e){e.focus();e.setSelectionRange(e.value.length,e.value.length)}" id="pq" style="width:180px"></div>
      ${suggestRow(p)}${sh}${lookList(p.burned,"Their defense has read:","warn")}${myRow}<div class="pbtabs">${tabs}</div>${subbar}
      <div class="madgrid"><div class="madform"><div class="muted madh">Formation</div>${fcol}</div>
        <div class="madplays"><div class="ptiles">${tiles}</div></div>
        <div class="callside">${info}</div></div>
      <div class="row" style="margin-top:10px;gap:10px">
        <label class="muted">Personnel <select onchange="LS.personnel=this.value;renderLive()">${o.personnel.map(x=>`<option value="${x.id}" ${x.id===LS.personnel?"selected":""}>${esc(x.label)}</option>`).join("")}</select></label>
        ${LS.kind==="pass"&&chosen?`<label class="muted" title="Bonus if the defense plays what you aim for, penalty otherwise. 'Blitz beater' = enhanced protection (max 2 reads).">Anti-defense tag <select onchange="LS.tag=this.value"><option value="">none</option>${o.tags.map(x=>`<option value="${x.id}" ${x.id===LS.tag?"selected":""}>${esc(x.label)}</option>`).join("")}</select></label>`:""}
        ${chosen&&(o.motions||[]).length?`<label class="muted" title="A player moves before the snap: it shows man or zone and helps the play when he knows the motion. A motion he does not know arrives late and can draw a flag.">Motion <select onchange="LS.motion=this.value"><option value="">none</option>${o.motions.filter(motionOk).map(m=>`<option value="${m.id}" ${m.id===LS.motion?"selected":""} title="${esc(m.text)}">${esc(m.label)}</option>`).join("")}</select></label>`:""}
        <label class="muted" title="${p.clock_mode==="milk"?"5-minute offense: you are running the clock, no huddle is not allowed.":"Skip the huddle: faster snaps, your personnel stays on the field, the defense cannot change its call. Only plays from your no-huddle package are executed well."}"><input type="checkbox" ${nhOn(p)?"checked":""} ${p.clock_mode==="milk"?"disabled":""} onchange="LS.nh=this.checked;renderLive()"> No huddle${p.clock_mode==="hurry"?" (2-minute offense)":p.clock_mode==="milk"?" (5-minute offense)":""}${nhOn(p)&&chosen&&!(p.nh_package||[]).includes(chosen.id)?` <b style="color:var(--bad,#c0392b)">· not in your package</b>`:""}</label>
        <span class="row ml-auto"><button class="btn primary" onclick="liveCall()" ${chosen?"":"disabled"}>Call play</button>${(l.quarter===2||l.quarter===4)&&l.clock<=120&&p.down<=3?`<button class="btn" onclick="liveSend({action:'call',spike:true})" title="Throw the ball away to stop the clock (uses a down)">Spike the ball</button>`:""}${auto}</span></div></div>`;
  }
  if(p.kind==="defense"){
    const second=LS.d_tag1?o.def_tags.second[LS.d_tag1]:[];
    return `<div class="card"><h2 class="mt0">Your defense · ${ord(p.down)} & ${p.distance}</h2>
      <p>Opponent offense is in <b>personnel ${esc(p.off_personnel)}</b> (you do not see the game called).</p>
      ${suggestRow(p)}${lookList(p.burned,"Your notebook on them:","good")}
      <p><span class="muted">Personnel</span> ${btnGrid(o.def_personnel,"d",LS.d_personnel,"d_personnel")}</p>
      <p><span class="muted">Cover</span> ${btnGrid(o.coverage.filter(x=>!x.personnel||x.personnel===LS.d_personnel),"d",coverFor(LS.d_personnel),"d_coverage")}</p>
      <p class="row"><label><input type="checkbox" ${LS.press?"checked":""} onchange="LS.press=this.checked"> Press coverage <span class="muted fs12">(man: stunts the short, exposes the deep)</span></label>
        <label title="Two defenders walk up to the line before the snap. If they come, they reach the quarterback sooner. If they drop, they are late. The offense sees them and may keep the back in and throw hot. It remembers how often your show was real."><input type="checkbox" ${LS.show?"checked":""} onchange="LS.show=this.checked"> Show blitz <span class="muted fs12">(${blitzFor(LS.d_personnel)==="none"?"bluff: they drop late":"they come from the line"})</span></label>
        <label>Front <select onchange="LS.d_front=this.value"><option value="">Base</option>${(o.front||[]).filter(x=>x.personnel.includes(LS.d_personnel)).map(x=>`<option value="${esc(x.id)}" ${x.id===LS.d_front?"selected":""}>${esc(x.label)}</option>`).join("")}</select></label>
        <label>Blitz <select onchange="LS.d_blitz=this.value;renderLive()">${o.blitz.filter(x=>!x.personnel||x.personnel===LS.d_personnel).map(x=>`<option value="${esc(x.id)}" ${x.id===LS.d_blitz?"selected":""}>${esc(x.label)}</option>`).join("")}</select></label>
        <label>Tag 1 <select onchange="LS.d_tag1=this.value;LS.d_tag2='';renderLive()"><option value="">none</option>${o.def_tags.first.map(x=>`<option ${x===LS.d_tag1?"selected":""} value="${x}">${x==="run"?"stop the run":"stop the pass"}</option>`).join("")}</select></label>
        ${LS.d_tag1?`<label>Tag 2 (riskier) <select onchange="LS.d_tag2=this.value"><option value="">none</option>${second.map(x=>`<option ${x===LS.d_tag2?"selected":""} value="${x}">${x}</option>`).join("")}</select></label>`:""}</p>
      <p class="row"><button class="btn primary" onclick="liveCall()">Call Defense</button>${auto}</p></div>`;
  }
  if(p.kind==="presnap"){
    const sw=p.show, c=p.call, lab=((o[c.kind]||[]).find(x=>x.id===c.play)||{}).label||c.play, kind=LS.aud_kind||"run";
    const list=(kind==="run"?o.run:o.pass).filter(x=>x.id!==c.play);
    return `<div class="card"><h2 class="mt0">At the line · ${ord(p.down)} & ${p.distance}</h2>
      <p>Play called: <b>${esc(lab)}</b> <span class="muted">(staff ${esc(c.personnel)}${c.formation?", "+esc(c.formation.replace(/_/g," ")):""})</span></p>
      <p class="muted fs12">${esc(lookReading(p.look))}</p>
      ${sw&&sw.count?`<p class="warn">${sw.count} defenders show blitz. <span class="muted">${sw.total?`So far their show was real ${sw.real} time${sw.real===1?"":"s"} out of ${sw.total}.`:"First time they show it in this game."}</span></p>`:""}
      <p class="row">${sw&&sw.count&&c.kind==="pass"?`<button class="btn primary" onclick="liveSend({action:'call',keep:true,adjust:true})" title="The back stays in to block and one receiver runs a hot route. Good against a real blitz, short gain into the coverage if they drop.">Adjust: keep the back in, throw hot</button>
        <button class="btn" onclick="liveSend({action:'call',keep:true,adjust:false})" title="You bet they drop: every route stays on. A real blitz reaches the quarterback fast.">Don't buy it (snap)</button>`
        :`<button class="btn primary" onclick="liveSend({action:'call',keep:true})">Keep play (snap)</button>`}</p>
      <p class="row"><span class="muted">Audible (same personnel, same formation):</span>
        <button class="btn ${kind==="run"?"primary":""}" onclick="LS.aud_kind='run';renderLive()">Runs</button>
        <button class="btn ${kind==="pass"?"primary":""}" onclick="LS.aud_kind='pass';renderLive()">Passes</button></p>
      <div>${list.map(x=>`<button class="btn" onclick='liveSend({action:"call",call:${JSON.stringify({kind,play:x.id})}})'>${esc(x.label)}</button>`).join(" ")}</div></div>`;
  }
  if(p.kind==="fourth"){
    return `<div class="card"><h2 class="mt0">4th down & ${p.distance}</h2>
      <p>Field goal of ${p.fg_distance} yards: ${(p.fg_probability*100).toFixed(0)} % success rate · staff advice: <b>${esc({go:"go for it",fg:"field goal",punt:"punt"}[p.suggested])}</b></p>
      <p class="row"><button class="btn ${p.suggested==="go"?"primary":""}" onclick="liveSend({action:'call',choice:'go'})">Attempt 1st down</button>
        <button class="btn ${p.suggested==="fg"?"primary":""}" onclick="liveSend({action:'call',choice:'fg'})">Field goal</button>
        <button class="btn ${p.suggested==="punt"?"primary":""}" onclick="liveSend({action:'call',choice:'punt'})">Punt</button></p></div>`;
  }
  if(p.kind==="onside"){
    return `<div class="card"><h2 class="mt0">Kickoff: onside kick?</h2>
      <p>You trail by ${-p.diff} point(s), Q${p.quarter} ${fmtClock(p.clock)}.
      ${p.expected?"The opponent expects it (hands team in place): about a one-in-ten chance of recovering the ball.":"The opponent doesn't expect it: a surprise onside succeeds almost one in two times, but a failure gives them the ball around the middle of the field."}
      Your special teams (practice preparation) weigh on the result.</p>
      <p class="row"><button class="btn ${p.suggested?"primary":""}" onclick="liveSend({action:'call',choice:true})">Onside kick</button>
      <button class="btn ${p.suggested?"":"primary"}" onclick="liveSend({action:'call',choice:false})">Normal kickoff</button></p></div>`;
  }
  if(p.kind==="halftime_plan"){
    if(!LS.h||LS.h.id!==p.id)LS.h={id:p.id,off:[...p.plan.offense],def:[...p.plan.defense],dr:[...p.plan.double_rushers],dv:[...p.plan.double_receivers]};
    const h=LS.h, me=l.user, opp=l.opponent, st=p.stats, fl=(m,sel,side,max)=>Object.keys(m).map(k=>`<label class="chip ${sel.includes(k)?"good":"muted"}" style="cursor:pointer"><input type="checkbox" ${sel.includes(k)?"checked":""} ${!sel.includes(k)&&sel.length>=max?"disabled":""} onchange="halfToggle('${side}','${k}')"> ${esc(m[k])}</label>`).join(" ");
    const row=(label,f)=>`<tr><td>${label}</td><td class="num">${f(st[me])}</td><td class="num">${f(st[opp])}</td></tr>`;
    const hab=p.opponent_habits||{}, labs={pass_pct:"passes",deep_share:"deep passes",outside_share:"outside runs",man_pct:"man coverage",blitz_pct:"blitz",sack_pct:"sacks",off_ypc:"yds/run",ypc_allowed:"yds/run allowed"};
    const habits=Object.keys(hab).map(k=>`${labs[k]||k} <b>${hab[k]}${/pct|share/.test(k)?"%":""}</b>`).join(" · ")||"not enough plays to read them yet";
    const names=l=>(l||[]).map(x=>esc(((p.offense_focus||{})[x])||((p.defense_focus||{})[x])||x)).join(", ")||"–";
    const pickers=(list,sel,key)=>list.map(x=>`<label class="chip ${sel.includes(x.id)?"good":"muted"}" style="cursor:pointer"><input type="checkbox" ${sel.includes(x.id)?"checked":""} ${!sel.includes(x.id)&&sel.length>=p.max_double?"disabled":""} onchange="halfDouble('${key}','${x.id}')"> ${esc(x.name)} <span class="muted">${x.position?x.position+" ":""}${x.rating}</span></label>`).join(" ")||"<span class='muted'>–</span>";
    return `<div class="card"><h2 class="mt0">Halftime adjustments</h2>
      <p>${p.diff===0?"Tie":p.diff>0?`You lead by ${p.diff}`:`You trail by ${-p.diff}`} (${st[me].points}–${st[opp].points}).</p>
      <table class="scores"><thead><tr><th>First half</th><th>${esc(me)}</th><th>${esc(opp)}</th></tr></thead><tbody>
        ${row("Plays",s=>s.plays)}${row("Passes",s=>s.pass_pct+"%")}${row("Total yards",s=>s.yards)}${row("Rushing (yds/run)",s=>s.rush_yards+" ("+s.ypc+")")}${row("Passing",s=>s.completions+"/"+s.attempts+", "+s.pass_yards+" yds")}${row("Sacks taken",s=>s.sacks)}${row("Turnovers",s=>s.turnovers)}</tbody></table>
      <p class="muted">What ${esc(opp)} showed: ${habits}.</p>
      <p><b>Your staff suggests</b> — offense: ${names(p.suggested.offense)} · defense: ${names(p.suggested.defense)}
        <button class="btn" onclick="halfSuggested()">Use it</button></p>
      <h3>Offense (up to ${p.max_focus})</h3><p class="row">${fl(p.offense_focus||{},h.off,"off",p.max_focus)}</p>
      <h3>Defense (up to ${p.max_focus})</h3><p class="row">${fl(p.defense_focus||{},h.def,"def",p.max_focus)}</p>
      <h3>Help your protection against (double team)</h3><p class="row">${pickers(p.rushers,h.dr,"dr")}</p>
      <h3>Bracket their receivers</h3><p class="row">${pickers(p.receivers,h.dv,"dv")}</p>
      <p class="muted fs12">Plan quality depends on your coordinators (offense ${Math.round(p.quality.offense*100)}% · defense ${Math.round(p.quality.defense*100)}%). Kept focuses keep their practice weight; new ones start at the base weight.</p>
      <p class="row"><button class="btn primary" onclick="halfApply()">Apply for the second half</button><button class="btn" onclick="liveSend({action:'call',keep:true})">Keep my plan</button>${auto}</p></div>`;
  }
  if(p.kind==="halftime"){
    return `<div class="card"><h2 class="mt0">Halftime: your speech</h2>
      <p>${p.diff===0?"Tie":p.diff>0?`Leading by ${p.diff} points`:`You trail by ${-p.diff} points`}. Your captains' leadership (${p.lead}) helps the message get across.</p>
      <p class="row"><button class="btn" onclick="liveSend({action:'call',choice:'calm'})">Calm <span class="muted">· erases momentum, good or bad</span></button>
      <button class="btn ${p.diff<0?"primary":""}" onclick="liveSend({action:'call',choice:'motivate'})">Motivating <span class="muted">· momentum up</span></button>
      <button class="btn" onclick="liveSend({action:'call',choice:'harsh'})">Harsh <span class="muted">· big bet: big rise or fall</span></button></p></div>`;
  }
  if(p.kind==="timeout"){
    return `<div class="card"><h2 class="mt0">Timeout?</h2><p>Remaining ${fmtClock(p.clock)}: stop the clock now (you have ${l.timeouts[l.user]}).</p>
      <p class="row"><button class="btn primary" onclick="liveSend({action:'call',choice:true})">Call timeout</button>
      <button class="btn" onclick="liveSend({action:'call',choice:false})">No</button></p></div>`;
  }
  return "";
}

/* ---------- Scouting report ---------- */
const miniTable=(head,rows)=>`<table class="scores"><thead><tr>${head.map(h=>`<th>${h}</th>`).join("")}</tr></thead><tbody>${rows.map(r=>`<tr>${r.map((c,i)=>`<td ${i?'class="num"':""}>${c}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
const shareList=l=>l&&l.length?l.map(x=>`${esc(x.name)} <b>${x.share}%</b>`).join(" · "):"–";
async function vScouting(){
  const sel=cache.scoutTeam||"";
  const F=cache.scoutFilter||(cache.scoutFilter={down:"",distance:"",personnel:""});
  const qs=[["team",sel],["year",cache.scoutYear],["down",F.down],["distance",F.distance],["personnel",F.personnel]].filter(x=>x[1]).map(x=>x[0]+"="+encodeURIComponent(x[1])).join("&");
  const d=await api("/api/scouting"+(qs?"?"+qs:""));
  const o=d.offense,f=d.defense,opp=d.next_opponent;
  const head=`<div class="card"><div class="row"><h2 class="m0">Scouting report</h2>
    <select onchange="cache.scoutTeam=this.value;vScouting()">${d.teams.map(t=>`<option ${t===d.team?"selected":""}>${esc(t)}</option>`).join("")}</select>
    <select title="Season analyzed" onchange="cache.scoutYear=this.options[this.selectedIndex].dataset.cur?null:+this.value;vScouting()">${[d.current_year,...d.years.filter(y=>y!==d.current_year)].map(y=>`<option value="${y}" ${y===d.current_year?"data-cur=1":""} ${y===d.year?"selected":""}>${y}${y===d.current_year?" (current)":""}</option>`).join("")}</select>
    ${opp?`<span class="muted">Next opponent: <b>${esc(opp.team)}</b> (week ${opp.week}, ${opp.home?"at home":"away"})</span><button class="btn" onclick="cache.scoutTeam='${esc(opp.team)}';cache.scoutYear=null;vScouting()">View</button>`:""}</div>
    <p class="muted">${d.games} Game(s) analyzed · record ${d.record?d.record.wins+"-"+d.record.losses:"–"} · points ${d.record?d.record.points_for+" scored / "+d.record.points_against+" allowed":""}</p>
    ${(d.results||[]).length?`<p class="muted">${d.results.map(r=>`S${r.week} ${esc(r.opponent)} ${r.for}-${r.against}`).join(" · ")}</p>`:""}</div>`;
  if(!o){$("#main").innerHTML=head+staffCard(d.staff,d.team)+scoutPlayers(d.key_players)+`<div class="card muted">No games played yet: the report fills up throughout the season.</div>`;return}
  const keys=d.keys&&d.keys.length?`<div class="card"><h2>Key points</h2><ul>${d.keys.map(k=>`<li>${esc(k)}</li>`).join("")}</ul></div>`:"";
  const offense=`<div class="card"><h2>Offense</h2>
    <p>${o.plays} plays (${o.plays_per_game}/game) · <b>${o.pass_pct}% passes</b> / ${o.run_pct}% runs · ${o.yds_per_play} yds/play · ${o.ypc} yds/run · ${o.yds_per_att} yds/pass · completion ${o.comp_pct}% · INT ${o.int_pct}% · sacks ${o.sack_pct}% · pressure taken ${o.pressure_pct}% · ${o.turnovers_per_game} turnover/game</p>
    <div class="grid2"><div><h3>Depending on situation</h3>${miniTable(["Situation","Actions","% passes"],o.by_situation.map(s=>[esc(s.situation),s.plays,s.pass_pct+"%"]))}</div>
    <div><h3>Personnel</h3>${miniTable(["Personnel","Usage","Yds/play","% passes"],o.personnel.map(p=>[esc(p.personnel),p.share+"%",p.yds_per_play,p.pass_pct+"%"]))}</div></div>
    <p><b>Run</b> : ${shareList(o.run_gaps)} — ${shareList(o.run_plays)}</p>
    <p><b>Pass</b> (depth): ${shareList(o.pass_depth)} — concepts: ${shareList(o.pass_concepts)}</p>
    <p><b>Tags</b> : ${shareList(o.tags)}</p>
    ${o.weak_blockers&&o.weak_blockers.length?`<p><b>Often beaten blockers</b> (passes under pressure): ${o.weak_blockers.map(b=>esc(b.name)+" ×"+b.times).join(", ")}</p>`:""}
    <p><b>Red zone</b> : ${o.red_zone.plays} actions, ${o.red_zone.pass_pct}% of passes · <b>4th down</b> (${o.fourth_down.situations}): go ${o.fourth_down.go||0}% · FG ${o.fourth_down.fg||0}% · pass ${o.fourth_down.punt||0}%</p>
    <p class="muted">Quarterback: ${esc(o.passer||"–")} · Runs: ${o.top_rushers.map(r=>esc(r.name)+" "+r.yards).join(", ")||"–"} · Receptions: ${o.top_receivers.map(r=>esc(r.name)+" "+r.yards).join(", ")||"–"}</p></div>`;
  const defense=f?`<div class="card"><h2>Defense</h2>
    <p><b>${f.man_pct}% man</b> / ${f.zone_pct}% zone · blitz ${f.blitz_pct}% (${f.blitz_third_pct}% on 3rd · ${f.yds_per_play_allowed} yards/play allowed · ${f.ypc_allowed} yards/rush · pressure ${f.pressure_pct}% · sacks ${f.sack_pct}% · ${f.takeaways_per_game} receptions/game</p>
    <div class="grid2"><div><h3>Coverages</h3>${miniTable(["Cover","Usage","Yds/pass yards allowed"],f.coverages.map(c=>[esc(c.name),c.share+"%",c.yds_per_att_allowed]))}</div>
    <div><h3>Response to opposing staff</h3>${miniTable(["Offense","Defense"],f.personnel_vs.map(p=>[esc(p.offense),shareList(p.defense)]))}</div></div>
    <p><b>Personnel</b> : ${shareList(f.personnel)} · <b>Blitz</b> : ${shareList(f.blitz_kinds)} · <b>Press</b> ${f.press_pct}%</p>
    ${f.weak_links&&f.weak_links.length?`<p><b>Weak links in coverage</b> : ${f.weak_links.map(w=>`${esc(w.name)} (${w.position}, ${w.yards_per_target} yards/target on ${w.targets})`).join(" · ")}</p>`:""}
    ${f.strong_links&&f.strong_links.length?`<p class="muted"><b>Strongest</b> : ${f.strong_links.map(w=>`${esc(w.name)} (${w.yards_per_target} yds/target)`).join(" · ")}</p>`:""}
    ${f.sack_leaders&&f.sack_leaders.length?`<p><b>Sacks</b> : ${f.sack_leaders.map(w=>esc(w.name)+" "+w.sacks).join(", ")}</p>`:""}
    <p><b>Tags</b> : 1st ${shareList(f.tags.first)} · 2nd ${shareList(f.tags.second)}</p></div>`
    :`<div class="card muted">Defensive detail unavailable: games were played with the old engine (activate the new engine in the Season tab).</div>`;
  $("#main").innerHTML=head+subNav("scout",[["sum","🔎 Summary"],["sit","🎯 Situations"],["off","🏈 Offense"],["def","🛡️ Defense"]])+
    `<div class="sub" data-sub="sum">${keys}${staffCard(d.staff,d.team)}${scoutPlayers(d.key_players)}</div><div class="sub" data-sub="sit"><div class="card"><h2>2-minute / 5-minute offense</h2>${specialLines(d.special)||'<p class="muted">Not enough games yet.</p>'}<p class="muted fs12">Opposing defenses scout these snaps: a team that keeps calling the same plays gets read. Select your own team to see what the league knows about you.</p></div>${scoutSituational(d.situational,F)}</div>`+
    `<div class="sub" data-sub="off">${offense}</div><div class="sub" data-sub="def">${defense}</div>`;
  setSub("scout",SUBS.scout||"sum");
}
function specialLines(sp){
  // 2-minute / 5-minute offense (names, not clock: a team trailing by 10 starts its 2-minute offense at 5:00; 5-minute offense = the team that leads)
  if(!sp)return "";
  const one=s=>!s||!s.plays?`<li><b>${esc(s?s.label:"")}</b>: <span class="muted">not seen yet</span></li>`:
    `<li><b>${esc(s.label)}</b> (${s.plays} snaps): <b>${s.pass_pct}% passes</b> / ${s.run_pct}% runs · ${s.yds_per_play} yds/play${s.no_huddle_pct?` · no huddle ${s.no_huddle_pct}%`:""}${s.top_plays.length?` · most called: ${s.top_plays.slice(0,3).map(x=>`${esc(x.name)} ${x.share}%`).join(", ")}`:""}${s.predictable?` · <b style="color:var(--bad,#c0392b)">predictable</b>`:""}</li>`;
  return `<ul>${one(sp.two_minute)}${one(sp.five_minute)}</ul>`;
}
function scoutPlayers(k){
  if(!k)return "";
  const row=p=>`<li>${esc(p.name)} <span class="muted">${p.position}</span> <b>${p.grade}</b></li>`;
  return `<div class="card"><h2>Key players</h2><div class="grid2"><div><h3>The best</h3><ul>${k.best.map(row).join("")}</ul></div>
    <div><h3>Weakest starters</h3><ul>${k.weakest.map(row).join("")}</ul></div></div></div>`;
}
function scoutSituational(s,F){
  if(!s)return "";
  const sel=(key,opts)=>`<select onchange="cache.scoutFilter.${key}=this.value;vScouting()">${opts.map(([v,l])=>`<option value="${v}" ${String(F[key])===String(v)?"selected":""}>${l}</option>`).join("")}</select>`;
  const dir={left:"gauche",middle:"milieu",right:"droite"};
  return `<div class="card"><h2>Trends by Situation</h2>
    <div class="row">${sel("down",[["","All downs"],["1","1st down"],["2","2nd down"],["3","3rd down"],["4","4th down"]])}
    ${sel("distance",[["","All distances"],["short","Short (1-3)"],["medium","Medium (4-7)"],["long","Long (8+)"]])}
    ${sel("personnel",[["","All staff"],...s.personnel_options.map(p=>[p,"Personnel "+p])])}</div>
    ${s.plays?`<p><b>${s.plays} actions</b> · <b>${s.pass_pct}% passes</b> / ${s.run_pct}% runs · ${s.yds_per_play} yds/action</p>
    <p><b>Run</b> : ${shareList(s.run_gaps)} · direction ${s.run_direction.map(x=>`${dir[x.name]||x.name} <b>${x.share}%</b>`).join(" · ")||"–"} — ${shareList(s.run_plays)}</p>
    <p><b>Pass</b> (depth): ${shareList(s.pass_depth)} — concepts: ${shareList(s.pass_concepts)}</p>`:`<p class="muted">No action in this situation.</p>`}
    <p class="muted"><b>Defense</b> (${s.defense.plays} actions): coverages ${shareList(s.defense.coverages)} · blitz ${s.defense.blitz_pct}%</p></div>`;
}
function closeModal(){$("#modal").style.display="none"}


const momTag=m=>{m=m||0;const c=m>0.15?"var(--good)":m<-0.15?"var(--bad)":"var(--muted)";return `<b style="color:${c}">${m>0.15?"▲":m<-0.15?"▼":"●"} ${m>0?"+":""}${m.toFixed(1)}</b>`};
