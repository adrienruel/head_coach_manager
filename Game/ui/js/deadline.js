/* Deadline Day : bandeau fixe avec compte à rebours (comme le chrono de la draft) et fil des échanges de la ligue en direct. */
const DL={data:null,at:0,seen:0,open:false,dismissed:null,box:null};
function dlBox(){
  if(DL.box)return DL.box;
  const b=document.createElement("div");b.id="dlBar";
  b.style.cssText="position:fixed;top:0;left:50%;transform:translateX(-50%);z-index:12;min-width:420px;max-width:92vw;background:#10151d;border:1px solid var(--accent,#4da3ff);border-top:0;border-radius:0 0 12px 12px;box-shadow:0 8px 30px rgba(0,0,0,.5);display:none";
  document.body.appendChild(b);DL.box=b;return b;
}
const dlSecs=()=>{const d=DL.data;if(!d||!d.started||d.closed)return d?d.remaining:0;return Math.max(0,d.remaining-(Date.now()-DL.at)/1000)};
const dlFmt=s=>`${String(Math.floor(s/60)).padStart(2,"0")}:${String(Math.floor(s%60)).padStart(2,"0")}`;
function dlRender(){
  const d=DL.data,b=dlBox();
  if(!d||!d.active&&!(d.closed&&d.feed&&d.feed.length&&DL.dismissed!==S.year)||!S||S.phase!=="season"){b.style.display="none";return}
  const left=dlSecs(),urgent=d.started&&!d.closed&&left<60;
  const feed=(d.feed||[]).map(t=>`<tr><td class="muted">${t.minute}%</td><td><b>${esc(t.from)}</b> → ${esc(t.to)}</td><td>${esc(t.player)} <span class="muted">${esc(t.position)}</span></td><td class="muted">${(t.picks||[]).map(esc).join(", ")}</td></tr>`).join("");
  const offers=(d.offers||[]).map(o=>{const secs=Math.max(0,o.left-(Date.now()-DL.at)/1000);return `<tr><td><b>${esc(o.team)}</b> <span class="muted">(${esc(o.mode)})</span></td>
    <td>wants <a class="pl" onclick="showPlayer('${esc(o.player_id)}')"><b>${esc(o.name)}</b></a> ${esc(o.position)} <span class="muted">${o.age} yrs</span> ${o.grade!=null?gr(o.grade):""}</td><td class="muted">${(o.labels||[]).map(esc).join(", ")}</td>
    <td class="num"><b>${o.value}</b> <span class="muted">vs ${o.my_value}</span></td><td class="num" style="color:${secs<15?"#ff5d5d":"inherit"}">${Math.ceil(secs)}s</td>
    <td><button class="btn primary" onclick="dlAccept('${esc(o.team)}','${esc(o.player_id)}','${o.picks.join("|")}','${esc(o.id)}')">Accept</button><button class="btn" onclick="dlDecline('${esc(o.id)}')">Decline</button></td></tr>`}).join("");
  b.style.display="block";
  b.innerHTML=`<div class="row" style="padding:8px 14px;gap:12px;align-items:center">
    <b style="letter-spacing:.06em">⏱ DEADLINE DAY</b>
    ${!d.started?`<span class="muted">${d.planned} Expected league trades</span><button class="btn primary" onclick="dlStart()">Start clock (${dlFmt(d.duration)})</button>`
      :d.closed?`<span class="bad">Window closed</span><span class="muted">${(d.feed||[]).length} Trades in the league</span><button class="btn" onclick="DL.dismissed=S.year;dlRender()">Close</button>`
      :`<span style="font-size:26px;font-weight:700;font-variant-numeric:tabular-nums;color:${urgent?"#ff5d5d":"inherit"}">${dlFmt(left)}</span>
        <button class="btn" onclick="go('trade')">Trades</button><button class="btn" onclick="DL.open=!DL.open;dlRender()">Fil (${(d.feed||[]).length})</button>
        <button class="btn" onclick="dlFinish()" title="Advance to the end of the day: the last trades are happening now">Finish</button>`}
  </div>${offers&&d.started&&!d.closed?`<div style="padding:0 14px 6px"><div class="muted fs12">📞 Offers received</div><table class="scores" style="width:100%;font-size:13px">${offers}</table></div>`:""}${DL.open&&feed?`<table class="scores" style="width:100%;font-size:13px;margin:0 0 6px">${feed}</table>`:""}`;
}
async function dlPoll(){
  if(!S||S.phase!=="season"){dlRender();return}
  if($("#overlay").style.display==="flex")return;                              // une tâche longue tourne : le serveur ne répondrait pas
  try{
    const d=await api("/api/deadline_state");
    const known=DL.data?(DL.data.feed||[]).length:0;
    DL.data=d;DL.at=Date.now();
    if(d.feed&&d.feed.length>known&&known>=0&&DL.seen>0){const t=d.feed[0];toast(`Trade: ${t.from} → ${t.to} (${t.player})`)}
    DL.seen=1;
    if(d.closed&&d.feed&&known!==d.feed.length&&typeof refresh==="function")refresh();
  }catch(e){}
  dlRender();
}
async function dlStart(){try{DL.data=await api("/api/deadline_start",{});DL.at=Date.now();dlRender();toast("Deadline Day: The clock is ticking")}catch(e){toast(e.message,true)}}
async function dlDecline(id){try{DL.data=await api("/api/deadline_decline",{id});DL.at=Date.now();dlRender()}catch(e){toast(e.message,true)}}
async function dlAccept(team,pid,picks,id){
  try{const r=await api("/api/offer_accept",{team,player_id:pid,picks:picks.split("|")});
    if(r.accepted){toast("Trade complete!");await dlDecline(id);if(typeof refreshOverview==="function")await refreshOverview();if(typeof refresh==="function")refresh()}else toast(r.reason||"Offer Declined",true)}catch(e){toast(e.message,true)}
}
async function dlFinish(){try{DL.data=await api("/api/deadline_finish",{});DL.at=Date.now();dlRender();if(typeof refresh==="function")refresh()}catch(e){toast(e.message,true)}}
setInterval(dlPoll,3000);setInterval(()=>{if(DL.data&&DL.data.started&&!DL.data.closed)dlRender()},500);setTimeout(dlPoll,1500);
