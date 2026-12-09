/* ---------- Replay 2D (traces du moteur 2D : FootballEngine.view2d.play_view) ---------- */
const R2D={canvas:null,play:null,kits:{},t:0,playing:false,raf:null,last:null,speed:1,list:null,idx:0,shownId:null};
const r2dKit=t=>R2D.kits[t]||{fill:"#888",trim:"#fff",text:"#fff"};
function r2dShow(play,kits){R2D.play=play;R2D.kits=kits||R2D.kits;R2D.t=0;R2D.playing=true;R2D.last=null;if(!R2D.raf)R2D.raf=requestAnimationFrame(r2dLoop)}
function r2dLoop(ts){
  R2D.raf=null;const cv=document.getElementById("r2d");if(!cv||!R2D.play)return;
  if(R2D.last===null)R2D.last=ts;const dt=(ts-R2D.last)/1000;R2D.last=ts;
  const tr=R2D.play.trace;
  if(R2D.playing&&tr){R2D.t+=dt*R2D.speed;const dur=tr.frames.length*tr.dt;
    if(R2D.t>dur+0.8){if(R2D.list&&R2D.idx<R2D.list.plays.length-1&&document.getElementById("r2dauto")?.checked){r2dStep(1)}else{R2D.t=dur;R2D.playing=false}}}
  r2dDraw(cv);R2D.raf=requestAnimationFrame(r2dLoop);
}
function r2dDraw(cv){
  const cx=cv.getContext("2d"),p=R2D.play,tr=p.trace,W=53.333;
  const fr=tr?Math.min(tr.frames.length-1,Math.floor(R2D.t/tr.dt)):0;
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
  if(i<0&&R2D.full){R2D.list={plays:R2D.full.plays.filter(p=>p.trace)};R2D.onlyHl=false;i=R2D.list.plays.findIndex(p=>p.id===id)}
  if(i>=0){R2D.idx=i;r2dStep(0);document.getElementById("r2d").scrollIntoView({behavior:"smooth"})}
}
function r2dCard(title,extra=""){
  return `<div class="card"><h3 style="margin-top:0">${title}</h3><canvas id="r2d" width="880" height="400" style="width:100%;border-radius:8px;display:block"></canvas>
    <p class="row" style="margin:6px 0"><button class="btn" onclick="R2D.t=0;R2D.playing=true">↺ Revoir</button>
    <button class="btn" onclick="R2D.playing=!R2D.playing">⏯</button>
    <select onchange="R2D.speed=parseFloat(this.value)"><option value="0.5">×0,5</option><option value="1" selected>×1</option><option value="2">×2</option></select>${extra}</p>
    <div class="muted" id="r2dtext" style="font-size:12px"></div></div>`;
}
async function openFullReplay(gameId){
  try{const data=await api("/api/replay"+(gameId?"?game_id="+encodeURIComponent(gameId):""));
    const all=data.plays.filter(p=>p.trace),hl=all.filter(p=>p.hl);R2D.full=data;R2D.gameId=gameId;
    const only=!!R2D.onlyHl&&hl.length>0;
    R2D.list={plays:only?hl:all};R2D.kits=data.kits;R2D.idx=0;
    if(!all.length){toast("Aucune action jouée en 2D dans ce match",true);return}
    const HL={td:"TD",turnover:"Perte de balle",sack:"Sack",big:"Gros gain",onside:"Onside kick"};
    $("#main").innerHTML=r2dCard(`Replay 2D : ${esc(data.away)} @ ${esc(data.home)} (${data.final[data.away]}-${data.final[data.home]})`,
      ` <button class="btn" onclick="r2dStep(-1)">◀ Action</button><button class="btn" onclick="r2dStep(1)">Action ▶</button>
        <label><input type="checkbox" id="r2dauto" checked> enchaîner</label>
        <button class="btn ${only?"primary":""}" onclick="R2D.onlyHl=${!only};openFullReplay(R2D.gameId)" ${hl.length?"":"disabled"}>Temps forts (${hl.length})</button>
        <button class="btn" onclick="LIVE?renderLive():vSeason()">Retour</button>`)+
      (hl.length?`<div class="card"><h3 style="margin-top:0">Temps forts</h3>${hl.map(p=>`<a class="pl" style="display:block;padding:2px 0" onclick="r2dJump(${p.id})"><b>${HL[p.hl]}</b> · Q${p.q} · ${esc(p.text.slice(0,120))}</a>`).join("")}</div>`:"");
    R2D.shownId=null;r2dStep(0);
  }catch(e){toast(e.message,true)}
}

/* ---------- Match en direct ---------- */
let LIVE=null, LS={kind:"pass",personnel:"11",play:null,tag:"",d_personnel:"nickel",d_coverage:"cover_3",d_blitz:"none",d_tag1:"",d_tag2:"",formation:"",press:false};
async function startLive(){
  try{LIVE=await api("/api/live_start",{});LS.play=null;renderLive()}catch(e){toast(e.message,true)}
}
async function liveSend(payload){
  try{LIVE=await api("/api/live_decide",{id:LIVE.pending?LIVE.pending.id:null,...payload});LS.play=null;renderLive()}catch(e){toast(e.message,true)}
}
function liveCall(){
  const p=LIVE.pending;if(!p)return;
  if(p.kind==="offense"){
    if(!LS.play){toast("Choisissez un jeu",true);return}
    liveSend({action:"call",call:{personnel:LS.personnel,kind:LS.kind,play:LS.play,tag:LS.kind==="pass"?LS.tag:"",formation:LS.formation}});
  }else if(p.kind==="defense"){
    liveSend({action:"call",call:{personnel:LS.d_personnel,coverage:LS.d_coverage,blitz:LS.d_blitz,tags:[LS.d_tag1,LS.d_tag1?LS.d_tag2:""],press:LS.press}});
  }
}
const liveAuto=()=>liveSend({action:"auto"});
function liveAutoRest(){if(confirm("Laisser le staff IA jouer le reste du match ?"))liveSend({action:"auto_rest"})}
async function liveFinish(){
  try{const po=LIVE&&LIVE.playoff;await api("/api/live_close",{});LIVE=null;cache={};startJob(po?"/api/playoff_round":"/api/season_sim",po?{}:{weeks:1})}catch(e){toast(e.message,true)}
}
async function liveAbandon(){
  if(!confirm("Quitter : le staff IA finit le match à votre place. Continuer ?"))return;
  try{LIVE=await api("/api/live_decide",{action:"auto_rest"});renderLive()}catch(e){toast(e.message,true)}
}
const pickLS=(k,v)=>{LS[k]=v;renderLive()};
const fmtClock=c=>`${Math.floor(c/60)}:${String(c%60).padStart(2,"0")}`;
function renderLive(){
  const l=LIVE;if(!l){vSeason();return}
  const me=l.user, opp=l.opponent, ord=n=>n===1?"1er":n+"e";
  const dots=n=>"●".repeat(n)+"○".repeat(Math.max(0,3-n));
  const pos=l.yard_line, fd=Math.min(100,pos+l.distance), ownSide=pos<=50?`ligne des ${pos} de ${l.offense}`:`ligne des ${100-pos} adverse`;
  const board=`<div class="card"><div class="row" style="justify-content:space-between;align-items:center">
    <div><b style="font-size:20px">${esc(l.away)} ${l.score[l.away]}</b> <span class="muted">@</span> <b style="font-size:20px">${esc(l.home)} ${l.score[l.home]}</b></div>
    <div>${l.finished?"<b>Match terminé</b>":`<b>${l.overtime?"Prolongations":"Q"+l.quarter}</b> · ${fmtClock(l.clock)}`}</div>
    <div class="muted">TO : ${esc(l.away)} ${dots(l.timeouts[l.away]||0)} · ${esc(l.home)} ${dots(l.timeouts[l.home]||0)}</div>${l.momentum?`<div class="muted" title="Élan : touchdowns et turnovers font monter le moral, il retombe ensuite">Momentum : ${esc(l.away)} ${momTag(l.momentum[l.away])} · ${esc(l.home)} ${momTag(l.momentum[l.home])}</div>`:""}</div>
    ${l.finished?"":`<p style="margin:6px 0"><b>${esc(l.offense)}</b> a la balle : ${ord(l.down)} & ${l.distance} · ${ownSide}</p>
    <div style="position:relative;height:18px;background:var(--chip);border-radius:9px;overflow:hidden">
      <div style="position:absolute;left:0;width:${pos}%;height:100%;background:var(--accent);opacity:.25"></div>
      <div style="position:absolute;left:${fd}%;top:0;width:3px;height:100%;background:#e6b800" title="1er essai"></div>
      <div style="position:absolute;left:calc(${pos}% - 6px);top:3px;width:12px;height:12px;border-radius:50%;background:var(--accent)" title="Balle"></div></div>
    <div class="muted" style="display:flex;justify-content:space-between;font-size:11px"><span>but ${esc(l.offense)}</span><span>but adverse</span></div>
    ${l.has_sheet?`<div class="muted" style="font-size:12px;margin-top:6px">Feuille — ${l.sheet_now?`${esc(l.sheet_now.label)} : ${l.sheet_now.entries.map(e=>esc(e.personnel)+" "+esc(sheetLabel(l.options,e))).join(" · ")}`:"aucun jeu prévu dans cette situation (le coordinateur décide)"}</div>`:""}
    ${l.has_sheet?`<p class="row" style="margin:6px 0 0"><span class="muted">${l.script?"Mode script : vous appelez chaque jeu.":`Play calling sheet active (${l.sheet_calls} jeux appelés).`}</span>
      <button class="btn" onclick="liveSend({action:'${l.script?"sheet":"script"}'})">${l.script?"Revenir à la feuille":"Passer en mode script"}</button></p>`:""}
    <p class="row" style="margin:6px 0 0"><span class="muted">${l.presnap?"Mode pré-snap : vous voyez la défense alignée avant chaque snap de votre attaque et pouvez changer de jeu.":"Mode pré-snap désactivé."}</span>
      <button class="btn" onclick="liveSend({action:'${l.presnap?"presnap_off":"presnap_on"}'})">${l.presnap?"Désactiver le pré-snap":"Activer le pré-snap"}</button></p>`}</div>`;
  const log=`<div class="card"><h3 style="margin-top:0">Déroulé du match</h3><div style="max-height:520px;overflow:auto">${l.events.map(e=>
    `<div style="padding:4px 0;border-bottom:1px solid var(--line);${e.points||e.turnover?"background:rgba(120,160,255,.12);":""}"><div class="muted" style="font-size:11px">${esc(e.headline)}</div>
     <div style="${e.mine?"font-weight:600":""}">${esc(e.text)}${e.score?` <b>— ${Object.entries(e.score).map(([t,v])=>esc(t)+" "+v).join(" · ")}</b>`:""}</div></div>`).join("")}</div></div>`;
  const lp=l.last_play&&l.last_play.reads&&l.last_play.reads.length?`<p class="muted" style="font-size:12px">Dernière passe — lectures du QB : ${l.last_play.reads.map(r=>`${esc(r.name.split(" ").pop())} (${r.open>0?"+":""}${r.open})${r.thrown?" ✓":""}`).join(" → ")}</p>`:"";
  let panel="";
  if(l.error)panel=`<div class="card"><p class="bad">Erreur du moteur : ${esc(l.error)}</p></div>`;
  else if(l.finished){
    const f=l.final, t=f?f.teams:null;
    panel=`<div class="card"><h2>Match terminé : ${esc(me)} ${l.score[me]} - ${l.score[opp]} ${esc(opp)}</h2>
      ${t?`<table class="scores"><tr><th class="num">${esc(me)}</th><th></th><th class="num">${esc(opp)}</th></tr>${[["Yards","yards"],["Yards à la passe","pass_yards"],["Yards à la course","rush_yards"],["1ers essais","first_downs"],["3e essai","third_down"],["Pertes de balle","turnovers"]].map(([lab,k])=>`<tr><td class="num">${t[me][k]}</td><td class="muted" style="text-align:center">${lab}</td><td class="num">${t[opp][k]}</td></tr>`).join("")}</table>`:""}
      <p class="row"><button class="btn primary" onclick="liveFinish()">${l.playoff?"Terminer la ronde →":"Terminer la semaine →"}</button></p>
      <p class="muted" style="font-size:12px">Les autres matchs de la semaine (ou de la ronde) sont simulés, puis les résultats sont enregistrés.</p></div>`;
  }else if(l.pending){
    panel=decisionPanel(l)+lp;
  }else panel=`<div class="card muted">Le match avance...</div>`;
  const hints=l.hints&&(l.hints.defense||l.hints.offense)?`<div class="card"><h3 style="margin-top:0">Tendances vues pendant ce match</h3>
    ${l.hints.defense?`<p>Défense adverse : ${l.hints.defense.man_pct}% de man · blitz ${l.hints.defense.blitz_pct}% · ${Object.entries(l.hints.defense.coverages).map(([k,v])=>k.replace("_"," ")+" ×"+v).join(", ")}</p>`:""}
    ${l.hints.offense?`<p>Attaque adverse (${esc(l.hints.offense.bucket)}) : ${l.hints.offense.pass_pct}% de passes sur ${l.hints.offense.plays} jeux</p>`:""}</div>`:"";
  const look=l.pending&&l.pending.kind==="presnap"?l.pending.look:null, shown=look||l.replay;
  const field=shown?r2dCard(look?"Avant le snap : la défense est alignée":"Dernière action sur le terrain",look?"":` <button class="btn" onclick="openFullReplay()">Revoir tout le match en 2D</button>`):"";
  $("#main").innerHTML=board+`<div class="grid2"><div>${field}${panel}${l.finished?"":hints}${l.finished?"":`<p class="row"><button class="btn" onclick="liveAutoRest()">Laisser le staff finir le match</button></p>`}</div>${log}</div>`;
  if(shown){R2D.list=null;R2D.kits=l.kits||{};const sid=look?"presnap-"+l.pending.id:shown.id;
    if(R2D.shownId!==sid){R2D.shownId=sid;r2dShow(shown,l.kits)}else{if(!R2D.raf)R2D.raf=requestAnimationFrame(r2dLoop)}
    const t=document.getElementById("r2dtext");if(t)t.textContent=look?lookReading(look):(shown.head?shown.head+" — ":"")+shown.text}
}
/* lecture de l'alignement pré-snap : safeties profonds, joueurs dans la boîte, défenseurs collés aux receveurs */
function lookReading(look){
  const tr=look.trace,sc=tr.scale,row=tr.frames[0],los=tr.los,by=tr.ball[0][1]/sc;
  const pl=tr.players.map((x,k)=>({...x,x:row[2*k]/sc,y:row[2*k+1]/sc}));
  const D=pl.filter(x=>x.t==="D"),deep=D.filter(x=>x.x>los+9).length,box=D.filter(x=>x.x<=los+6&&Math.abs(x.y-by)<=6).length;
  const shell=deep>=2?"coquille à 2 safeties profonds (Cover 2 / 4 / 6 probable)":deep===1?"1 safety profond (Cover 1 / 3 probable)":"aucun safety profond (Cover 0 : blitz probable)";
  return `Lecture : ${shell} · ${box} défenseurs dans la boîte${box>=8?" (boîte chargée : la course est difficile)":box<=6?" (boîte légère : la course est favorable)":""}.`;
}
function btnGrid(items,key,cur,onclickKey,extra=""){
  return items.map(o=>`<button class="btn ${cur===o.id?"primary":""}" onclick="pickLS('${onclickKey}','${o.id}')" ${extra}>${esc(o.label)}</button>`).join(" ");
}
const sheetLabel=(o,e)=>((o[e.kind]||[]).find(x=>x.id===e.play)||{}).label||e.play;
function decisionPanel(l){
  const p=l.pending, o=l.options, ord=n=>n===1?"1er":n+"e";
  const auto=`<button class="btn" onclick="liveAuto()" title="Le coordinateur choisit cet appel">Laisser le coordinateur décider</button>`;
  if(p.kind==="offense"){
    const plays=LS.kind==="run"?`<div>${btnGrid(o.run,"play",LS.play,"play")}</div>`:
      ["short","intermediate","deep"].map(d=>`<div style="margin:4px 0"><span class="muted" style="display:inline-block;width:110px">${{short:"Court",intermediate:"Intermédiaire",deep:"Long"}[d]}</span>${btnGrid(o.pass.filter(x=>x.depth===d),"play",LS.play,"play")}</div>`).join("");
    const sh=l.sheet_now&&l.sheet_now.entries.length?`<p class="row"><b>Feuille (${esc(l.sheet_now.label)})</b> ${l.sheet_now.entries.map(e=>`<button class="btn" onclick='liveSend({action:"call",call:${JSON.stringify({personnel:e.personnel,kind:e.kind,play:e.play,tag:e.tag||"",formation:e.formation||""})}})'>${esc(e.personnel)} · ${esc(sheetLabel(o,e))}${e.tag?" ["+esc(e.tag.replace(/_/g," "))+"]":""}</button>`).join(" ")}</p>`:"";
    return `<div class="card"><h2 style="margin-top:0">Votre attaque · ${ord(p.down)} & ${p.distance}</h2>${sh}
      <p class="row"><button class="btn ${LS.kind==="run"?"primary":""}" onclick="LS.kind='run';LS.play=null;LS.formation='';renderLive()">Course</button>
        <button class="btn ${LS.kind==="pass"?"primary":""}" onclick="LS.kind='pass';LS.play=null;LS.formation='';renderLive()">Passe</button>
        <label>Personnel <select onchange="LS.personnel=this.value;LS.formation='';renderLive()">${o.personnel.map(x=>`<option value="${x.id}" ${x.id===LS.personnel?"selected":""}>${esc(x.label)}</option>`).join("")}</select></label>
        <label>Formation <select onchange="LS.formation=this.value"><option value="">auto</option>${o.formations.filter(x=>((o.formation_rules||{})[x.id]||{})[LS.personnel]===undefined||((o.formation_rules||{})[x.id][LS.personnel]).includes(LS.kind)).map(x=>`<option value="${x.id}" ${x.id===LS.formation?"selected":""}>${esc(x.label)}</option>`).join("")}</select></label></p>
      <div class="row" style="align-items:flex-start;flex-wrap:nowrap"><div style="flex:1">${plays}</div>${LS.play?playPreview(LS.play,renderLive):""}</div>
      ${LS.kind==="pass"?`<p class="row"><label>Tag anti-défense <select onchange="LS.tag=this.value"><option value="">aucun</option>${o.tags.map(x=>`<option value="${x.id}" ${x.id===LS.tag?"selected":""}>${esc(x.label)}</option>`).join("")}</select></label>
        <span class="muted" style="font-size:12px">Bonus si la défense joue ce que vous visez, malus sinon. « blitz beater » = protection renforcée (2 lectures max).</span></p>`:""}
      <p class="row"><button class="btn primary" onclick="liveCall()">Appeler le jeu</button>${auto}</p></div>`;
  }
  if(p.kind==="defense"){
    const second=LS.d_tag1?o.def_tags.second[LS.d_tag1]:[];
    return `<div class="card"><h2 style="margin-top:0">Votre défense · ${ord(p.down)} & ${p.distance}</h2>
      <p>L'attaque adverse est en <b>personnel ${esc(p.off_personnel)}</b> (vous ne voyez pas le jeu appelé).</p>
      <p><span class="muted">Personnel</span> ${btnGrid(o.def_personnel,"d",LS.d_personnel,"d_personnel")}</p>
      <p><span class="muted">Couverture</span> ${btnGrid(o.coverage,"d",LS.d_coverage,"d_coverage")}</p>
      <p class="row"><label><input type="checkbox" ${LS.press?"checked":""} onchange="LS.press=this.checked"> Press coverage <span class="muted" style="font-size:12px">(man : gêne le court, expose derrière)</span></label>
        <label>Blitz <select onchange="LS.d_blitz=this.value">${o.blitz.map(x=>`<option value="${x.id}" ${x.id===LS.d_blitz?"selected":""}>${esc(x.label)}</option>`).join("")}</select></label>
        <label>Tag 1 <select onchange="LS.d_tag1=this.value;LS.d_tag2='';renderLive()"><option value="">aucun</option>${o.def_tags.first.map(x=>`<option ${x===LS.d_tag1?"selected":""} value="${x}">${x==="run"?"stopper la course":"stopper la passe"}</option>`).join("")}</select></label>
        ${LS.d_tag1?`<label>Tag 2 (plus risqué) <select onchange="LS.d_tag2=this.value"><option value="">aucun</option>${second.map(x=>`<option ${x===LS.d_tag2?"selected":""} value="${x}">${x}</option>`).join("")}</select></label>`:""}</p>
      <p class="row"><button class="btn primary" onclick="liveCall()">Appeler la défense</button>${auto}</p></div>`;
  }
  if(p.kind==="presnap"){
    const c=p.call, lab=((o[c.kind]||[]).find(x=>x.id===c.play)||{}).label||c.play, kind=LS.aud_kind||"run";
    const list=(kind==="run"?o.run:o.pass).filter(x=>x.id!==c.play);
    return `<div class="card"><h2 style="margin-top:0">À la ligne · ${ord(p.down)} & ${p.distance}</h2>
      <p>Jeu appelé : <b>${esc(lab)}</b> <span class="muted">(personnel ${esc(c.personnel)}${c.formation?", "+esc(c.formation.replace(/_/g," ")):""})</span></p>
      <p class="muted" style="font-size:12px">${esc(lookReading(p.look))}</p>
      <p class="row"><button class="btn primary" onclick="liveSend({action:'call',keep:true})">Garder le jeu (snap)</button></p>
      <p class="row"><span class="muted">Audible (même personnel, même formation) :</span>
        <button class="btn ${kind==="run"?"primary":""}" onclick="LS.aud_kind='run';renderLive()">Courses</button>
        <button class="btn ${kind==="pass"?"primary":""}" onclick="LS.aud_kind='pass';renderLive()">Passes</button></p>
      <div>${list.map(x=>`<button class="btn" onclick='liveSend({action:"call",call:${JSON.stringify({kind,play:x.id})}})'>${esc(x.label)}</button>`).join(" ")}</div></div>`;
  }
  if(p.kind==="fourth"){
    return `<div class="card"><h2 style="margin-top:0">4e essai & ${p.distance}</h2>
      <p>Field goal de ${p.fg_distance} yards : ${(p.fg_probability*100).toFixed(0)} % de réussite · conseil du staff : <b>${esc({go:"tenter",fg:"field goal",punt:"dégager"}[p.suggested])}</b></p>
      <p class="row"><button class="btn ${p.suggested==="go"?"primary":""}" onclick="liveSend({action:'call',choice:'go'})">Tenter le 1er essai</button>
        <button class="btn ${p.suggested==="fg"?"primary":""}" onclick="liveSend({action:'call',choice:'fg'})">Field goal</button>
        <button class="btn ${p.suggested==="punt"?"primary":""}" onclick="liveSend({action:'call',choice:'punt'})">Dégager</button></p></div>`;
  }
  if(p.kind==="onside"){
    return `<div class="card"><h2 style="margin-top:0">Coup d'envoi : onside kick ?</h2>
      <p>Vous êtes mené de ${-p.diff} point(s), Q${p.quarter} ${fmtClock(p.clock)}.
      ${p.expected?"L'adversaire s'y attend (hands team en place) : environ une chance sur dix de récupérer le ballon.":"L'adversaire ne s'y attend pas : un onside surprise réussit presque une fois sur deux, mais un échec lui donne le ballon vers le milieu du terrain."}
      Vos équipes spéciales (préparation à l'entraînement) pèsent sur le résultat.</p>
      <p class="row"><button class="btn ${p.suggested?"primary":""}" onclick="liveSend({action:'call',choice:true})">Onside kick</button>
      <button class="btn ${p.suggested?"":"primary"}" onclick="liveSend({action:'call',choice:false})">Coup d'envoi normal</button></p></div>`;
  }
  if(p.kind==="halftime"){
    return `<div class="card"><h2 style="margin-top:0">Mi-temps : votre discours</h2>
      <p>${p.diff===0?"Match nul":p.diff>0?`Vous menez de ${p.diff} point(s)`:`Vous êtes mené de ${-p.diff} point(s)`}. Le leadership de vos capitaines (${p.lead}) aide le message à passer.</p>
      <p class="row"><button class="btn" onclick="liveSend({action:'call',choice:'calm'})">Calme <span class="muted">· efface l'élan, bon ou mauvais</span></button>
      <button class="btn ${p.diff<0?"primary":""}" onclick="liveSend({action:'call',choice:'motivate'})">Motivant <span class="muted">· élan en hausse</span></button>
      <button class="btn" onclick="liveSend({action:'call',choice:'harsh'})">Dur <span class="muted">· gros pari : grosse hausse ou chute</span></button></p></div>`;
  }
  if(p.kind==="timeout"){
    return `<div class="card"><h2 style="margin-top:0">Temps mort ?</h2><p>Il reste ${fmtClock(p.clock)} : arrêter l'horloge maintenant (il vous en reste ${l.timeouts[l.user]}).</p>
      <p class="row"><button class="btn primary" onclick="liveSend({action:'call',choice:true})">Appeler un temps mort</button>
      <button class="btn" onclick="liveSend({action:'call',choice:false})">Non</button></p></div>`;
  }
  return "";
}

/* ---------- Scouting report ---------- */
const miniTable=(head,rows)=>`<table class="scores"><thead><tr>${head.map(h=>`<th>${h}</th>`).join("")}</tr></thead><tbody>${rows.map(r=>`<tr>${r.map((c,i)=>`<td ${i?'class="num"':""}>${c}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
const shareList=l=>l&&l.length?l.map(x=>`${esc(x.name)} <b>${x.share}%</b>`).join(" · "):"–";
async function vScouting(){
  const sel=cache.scoutTeam||"";
  const F=cache.scoutFilter||(cache.scoutFilter={down:"",distance:"",personnel:""});
  const qs=[["team",sel],["down",F.down],["distance",F.distance],["personnel",F.personnel]].filter(x=>x[1]).map(x=>x[0]+"="+encodeURIComponent(x[1])).join("&");
  const d=await api("/api/scouting"+(qs?"?"+qs:""));
  const o=d.offense,f=d.defense,opp=d.next_opponent;
  const head=`<div class="card"><div class="row"><h2 style="margin:0">Scouting report</h2>
    <select onchange="cache.scoutTeam=this.value;vScouting()">${d.teams.map(t=>`<option ${t===d.team?"selected":""}>${esc(t)}</option>`).join("")}</select>
    ${opp?`<span class="muted">Prochain adversaire : <b>${esc(opp.team)}</b> (semaine ${opp.week}, ${opp.home?"à domicile":"à l'extérieur"})</span><button class="btn" onclick="cache.scoutTeam='${esc(opp.team)}';vScouting()">Voir</button>`:""}</div>
    <p class="muted">${d.games} match(s) analysé(s) · bilan ${d.record?d.record.wins+"-"+d.record.losses:"–"} · points ${d.record?d.record.points_for+" marqués / "+d.record.points_against+" encaissés":""}</p>
    ${(d.results||[]).length?`<p class="muted">${d.results.map(r=>`S${r.week} ${esc(r.opponent)} ${r.for}-${r.against}`).join(" · ")}</p>`:""}</div>`;
  if(!o){$("#main").innerHTML=head+scoutPlayers(d.key_players)+`<div class="card muted">Aucun match joué pour l'instant : le rapport se remplit au fil de la saison.</div>`;return}
  const keys=d.keys&&d.keys.length?`<div class="card"><h2>Points clés</h2><ul>${d.keys.map(k=>`<li>${esc(k)}</li>`).join("")}</ul></div>`:"";
  const offense=`<div class="card"><h2>Attaque</h2>
    <p>${o.plays} actions (${o.plays_per_game}/match) · <b>${o.pass_pct}% passes</b> / ${o.run_pct}% courses · ${o.yds_per_play} yds/action · ${o.ypc} yds/course · ${o.yds_per_att} yds/passe · réussite ${o.comp_pct}% · INT ${o.int_pct}% · sacks ${o.sack_pct}% · pression subie ${o.pressure_pct}% · ${o.turnovers_per_game} pertes de balle/match</p>
    <div class="grid2"><div><h3>Selon la situation</h3>${miniTable(["Situation","Actions","% passes"],o.by_situation.map(s=>[esc(s.situation),s.plays,s.pass_pct+"%"]))}</div>
    <div><h3>Personnel</h3>${miniTable(["Personnel","Usage","Yds/action","% passes"],o.personnel.map(p=>[esc(p.personnel),p.share+"%",p.yds_per_play,p.pass_pct+"%"]))}</div></div>
    <p><b>Course</b> : ${shareList(o.run_gaps)} — ${shareList(o.run_plays)}</p>
    <p><b>Passe</b> (profondeur) : ${shareList(o.pass_depth)} — concepts : ${shareList(o.pass_concepts)}</p>
    <p><b>Tags</b> : ${shareList(o.tags)}</p>
    ${o.weak_blockers&&o.weak_blockers.length?`<p><b>Bloqueurs souvent battus</b> (passes sous pression) : ${o.weak_blockers.map(b=>esc(b.name)+" ×"+b.times).join(", ")}</p>`:""}
    <p><b>Zone de rouge</b> : ${o.red_zone.plays} actions, ${o.red_zone.pass_pct}% de passes · <b>4e essai</b> (${o.fourth_down.situations}) : go ${o.fourth_down.go||0}% · FG ${o.fourth_down.fg||0}% · dégagement ${o.fourth_down.punt||0}%</p>
    <p class="muted">Passeur : ${esc(o.passer||"–")} · Courses : ${o.top_rushers.map(r=>esc(r.name)+" "+r.yards).join(", ")||"–"} · Réceptions : ${o.top_receivers.map(r=>esc(r.name)+" "+r.yards).join(", ")||"–"}</p></div>`;
  const defense=f?`<div class="card"><h2>Défense</h2>
    <p><b>${f.man_pct}% man</b> / ${f.zone_pct}% zone · blitz ${f.blitz_pct}% (${f.blitz_third_pct}% à la 3e) · ${f.yds_per_play_allowed} yds/action concédés · ${f.ypc_allowed} yds/course · pression ${f.pressure_pct}% · sacks ${f.sack_pct}% · ${f.takeaways_per_game} prises de balle/match</p>
    <div class="grid2"><div><h3>Couvertures</h3>${miniTable(["Couverture","Usage","Yds/passe concédés"],f.coverages.map(c=>[esc(c.name),c.share+"%",c.yds_per_att_allowed]))}</div>
    <div><h3>Réponse au personnel adverse</h3>${miniTable(["Attaque","Défense"],f.personnel_vs.map(p=>[esc(p.offense),shareList(p.defense)]))}</div></div>
    <p><b>Personnel</b> : ${shareList(f.personnel)} · <b>Blitz</b> : ${shareList(f.blitz_kinds)} · <b>Press</b> ${f.press_pct}%</p>
    ${f.weak_links&&f.weak_links.length?`<p><b>Maillons faibles en couverture</b> : ${f.weak_links.map(w=>`${esc(w.name)} (${w.position}, ${w.yards_per_target} yds/cible sur ${w.targets})`).join(" · ")}</p>`:""}
    ${f.strong_links&&f.strong_links.length?`<p class="muted"><b>Plus solides</b> : ${f.strong_links.map(w=>`${esc(w.name)} (${w.yards_per_target} yds/cible)`).join(" · ")}</p>`:""}
    ${f.sack_leaders&&f.sack_leaders.length?`<p><b>Sacks</b> : ${f.sack_leaders.map(w=>esc(w.name)+" "+w.sacks).join(", ")}</p>`:""}
    <p><b>Tags</b> : 1er ${shareList(f.tags.first)} · 2e ${shareList(f.tags.second)}</p></div>`
    :`<div class="card muted">Détail défensif indisponible : les matchs ont été joués avec l'ancien moteur (activez le nouveau moteur dans l'onglet Saison).</div>`;
  $("#main").innerHTML=head+subNav("scout",[["sum","🔎 Synthèse"],["sit","🎯 Situations"],["off","🏈 Attaque"],["def","🛡️ Défense"]])+
    `<div class="sub" data-sub="sum">${keys}${scoutPlayers(d.key_players)}</div><div class="sub" data-sub="sit">${scoutSituational(d.situational,F)}</div>`+
    `<div class="sub" data-sub="off">${offense}</div><div class="sub" data-sub="def">${defense}</div>`;
  setSub("scout",SUBS.scout||"sum");
}
function scoutPlayers(k){
  if(!k)return "";
  const row=p=>`<li>${esc(p.name)} <span class="muted">${p.position}</span> <b>${p.grade}</b></li>`;
  return `<div class="card"><h2>Joueurs clés</h2><div class="grid2"><div><h3>Les meilleurs</h3><ul>${k.best.map(row).join("")}</ul></div>
    <div><h3>Titulaires les plus faibles</h3><ul>${k.weakest.map(row).join("")}</ul></div></div></div>`;
}
function scoutSituational(s,F){
  if(!s)return "";
  const sel=(key,opts)=>`<select onchange="cache.scoutFilter.${key}=this.value;vScouting()">${opts.map(([v,l])=>`<option value="${v}" ${String(F[key])===String(v)?"selected":""}>${l}</option>`).join("")}</select>`;
  const dir={left:"gauche",middle:"milieu",right:"droite"};
  return `<div class="card"><h2>Tendances selon la situation</h2>
    <div class="row">${sel("down",[["","Tous les downs"],["1","1er essai"],["2","2e essai"],["3","3e essai"],["4","4e essai"]])}
    ${sel("distance",[["","Toutes distances"],["short","Court (1-3)"],["medium","Moyen (4-7)"],["long","Long (8+)"]])}
    ${sel("personnel",[["","Tous personnels"],...s.personnel_options.map(p=>[p,"Personnel "+p])])}</div>
    ${s.plays?`<p><b>${s.plays} actions</b> · <b>${s.pass_pct}% passes</b> / ${s.run_pct}% courses · ${s.yds_per_play} yds/action</p>
    <p><b>Course</b> : ${shareList(s.run_gaps)} · direction ${s.run_direction.map(x=>`${dir[x.name]||x.name} <b>${x.share}%</b>`).join(" · ")||"–"} — ${shareList(s.run_plays)}</p>
    <p><b>Passe</b> (profondeur) : ${shareList(s.pass_depth)} — concepts : ${shareList(s.pass_concepts)}</p>`:`<p class="muted">Aucune action dans cette situation.</p>`}
    <p class="muted"><b>Défense</b> (${s.defense.plays} actions) : couvertures ${shareList(s.defense.coverages)} · blitz ${s.defense.blitz_pct}%</p></div>`;
}
function closeModal(){$("#modal").style.display="none"}


const momTag=m=>{m=m||0;const c=m>0.15?"var(--good)":m<-0.15?"var(--bad)":"var(--muted)";return `<b style="color:${c}">${m>0.15?"▲":m<-0.15?"▼":"●"} ${m>0?"+":""}${m.toFixed(1)}</b>`};
