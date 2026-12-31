/* ---------- Calendrier d'entraînement jour par jour : 3 créneaux par jour (matin, après-midi, soir) — Game/day_calendar.py, Game/day_plan.py ---------- */
const DAYCAL={data:null,days:14};
const DAYCAL_FIXED={game:"🏈 Game day",off:"😴 Day off",cutdown:"✂️ Cutdown day"};
const DAYCAL_SLOTS=[["am","Morning","field"],["pm","Afternoon","field"],["eve","Evening","evening"]];
const DAYCAL_SKIPS=[["next_game","Next game"],["end_camp","End of camp"],["cutdown","Cutdown"],["week1","Week 1"]];
const dcWeekday=iso=>new Date(iso+"T12:00:00").toLocaleDateString("en-US",{weekday:"short",month:"short",day:"numeric"});
const dcDay=iso=>new Date(iso+"T12:00:00").toLocaleDateString("en-US",{month:"short",day:"numeric"});
async function dcLoad(){
  try{DAYCAL.data=await api("/api/day_calendar?days="+DAYCAL.days)}catch(e){DAYCAL.data={available:false,reason:e.message}}
  return DAYCAL.data;
}
function dcActLabel(act,opts){
  if(!act)return"—";
  const o=[...opts.field,...opts.evening].find(x=>x.id===act);
  if(o)return o.label;
  if(act.startsWith("plays:"))return"Plays: "+act.slice(6).split(",").map(x=>x.replace(/_/g," ")).join(", ");
  if(act.startsWith("walkthrough:"))return"Walkthrough: "+act.slice(12).split(",").map(x=>x.replace(/_/g," ")).join(", ");
  if(act.startsWith("indiv:")){const d=(DAYCAL.data&&DAYCAL.data.drills)||[];return"Drills: "+act.slice(6).split(",").map(x=>{const[pos,id]=x.split("="),k=((d.find(p=>p.pos===pos)||{}).skills||[]).find(s=>s.id===id);return pos+" "+(k?k.label:(id||"").split(":").pop().replace(/_/g," "))}).join(", ")}
  return act.replace(/[:_]/g," ");
}
function dcSelect(day,slot,kind,d){
  const opts=d.options[kind==="field"?"field":"evening"], rec=day.recommended&&day.recommended[slot], cur=day[slot];
  const known=opts.some(o=>o.id===cur), groups={};
  opts.forEach(o=>(groups[o.group]=groups[o.group]||[]).push(o));
  const extra=(known?"":`<option value="${esc(cur)}" selected>${esc(dcActLabel(cur,d.options))}${cur===rec?" ★":""}</option>`)+(rec&&rec!==cur&&!opts.some(o=>o.id===rec)?`<option value="${esc(rec)}">${esc(dcActLabel(rec,d.options))} ★</option>`:"");
  const body=Object.entries(groups).map(([g,list])=>`<optgroup label="${esc(g)}">${list.map(o=>`<option value="${esc(o.id)}" ${o.id===cur?"selected":""}>${esc(o.label)}${o.id===rec?" ★":""}</option>`).join("")}</optgroup>`).join("");
  const picks=kind!=="field"?[]:[...((d.plays||[]).length?[["plays",`Practice: pick up to ${d.max_plays} plays…`],["walkthrough",`Walkthrough: pick up to ${d.max_plays} plays…`]]:[]),
    ...((d.drills||[]).length?[["indiv","Individual drills: choose by position…"]]:[])];
  const pick=picks.length?`<optgroup label="Your choice">${picks.map(([k,t])=>`<option value="__pick:${k}">${esc(t)}</option>`).join("")}</optgroup>`:"";
  const locked=!!(day.locked&&day.locked[slot]), off=!d.can_plan||day.status==="past"||locked;
  const tip=locked&&d.role&&d.role!=="coach"?` title="${d.role==="oc"?"The head coach decides this slot (rest, special teams, fitness or film)":"The head coach decides this slot"}"`:"";
  return `<select${tip} data-date="${day.date}" data-slot="${slot}" data-cur="${esc(cur||"")}" onchange="dcChange('${day.date}','${slot}')" ${off?"disabled":""} aria-label="${esc(slot)} ${esc(day.date)}">${extra}${pick}${body}</select>`;
}
function dcRow(day,d){
  const fixed=DAYCAL_FIXED[day.kind], g=day.game;
  const what=g?(g.opponent?`${esc(g.label)} · ${g.at_home?"vs":"at"} ${esc(g.opponent)}`:esc(g.label)):(day.kind==="bye"?"Bye week":fixed?esc(fixed):day.camp_week?`Training camp, week ${day.camp_week}`:"Practice");
  const cls=day.status==="today"?"background:color-mix(in srgb,var(--accent) 12%,transparent)":"";
  const cells=fixed&&day.kind!=="bye"?`<td colspan="3" class="muted">${esc(fixed)}${g?"":" — set by the NFL calendar"}</td>`
    :DAYCAL_SLOTS.map(([slot,,kind])=>`<td>${dcSelect(day,slot,kind,d)}</td>`).join("");
  const src=fixed&&day.kind!=="bye"?"":`<span class="chip ${day.source==="player"?"good":""}" title="${day.source==="player"?"Your plan":"The staff plan (★ marks its pick)"}">${day.source==="player"?"You":"Staff"}</span>${day.source==="player"&&d.can_plan?` <button class="btn" onclick="dcClear('${day.date}')" title="Back to the staff plan">↺</button>`:""}`;
  return `<tr style="${cls}"><td><b>${esc(dcWeekday(day.date))}</b>${day.status==="today"?` <span class="chip good">Today</span>`:""}${day.recovery_window&&d.can_plan?` <span class="chip" title="The first two days after a game are for recovery. Training or a workout now adds wear, raises the injury risk and costs endurance for the next game. The staff plan rests the group.">Recovery</span>`:""}</td><td class="muted">${what}</td>${cells}<td>${src}</td></tr>`;
}
async function vDayCal(){
  const d=await dcLoad(), main=$("#main");
  if(!d.available){main.innerHTML=`<div class="card"><h2>📆 Training calendar</h2><p class="muted">${esc(d.reason||"Not available.")}</p></div>`;return}
  const film=d.film?`<span class="chip" title="Film sessions on the next opponent (a small bonus on your chosen focus)">🎞️ ${d.film.sessions} on ${esc(d.film.opponent)}</span>`:"";
  const skips=DAYCAL_SKIPS.map(([k,n])=>`<option value="${k}">${n}</option>`).join("");
  const rows=d.days.map(x=>dcRow(x,d)).join("");
  const t=d.days[0], gameToday=!!(t&&t.kind==="game"&&t.game&&!t.game.played);
  const gameTab=S.phase==="preseason"?"preseason":"season";
  const gameNote=gameToday?`<p class="warn">🏈 ${esc(t.game.label)} is today: play the game before moving on. <button class="btn primary" onclick="go('${gameTab}')">Go to the game</button></p>`:"";
  const campNote=d.camp_stop?`<p class="warn">🏕️ ${esc(d.camp_stop)}: every day is planned. Finish the week on the Preseason page to move on. <button class="btn primary" onclick="go('preseason')">Go to Preseason</button></p>`:"", stuck=gameToday||!!d.camp_stop;
  const log=(d.log||[]).slice().reverse().slice(0,7).map(e=>`<tr><td>${esc(dcWeekday(e.date))}</td><td>${esc(dcActLabel(e.am,d.options))}</td><td>${esc(dcActLabel(e.pm,d.options))}</td><td>${esc(dcActLabel(e.eve,d.options))}</td><td class="muted">${e.source==="player"?"You":e.source==="staff"?"Staff":"NFL"}</td></tr>`).join("");
  main.innerHTML=`<div class="card"><div class="row" style="gap:8px;flex-wrap:wrap"><h2 class="m0">📆 Training calendar</h2>
      <span class="chip">${esc(String(d.phase||"").replace("_"," "))}</span>${film}
      <span class="muted ml-auto">${esc(dcWeekday(d.date))}</span></div>
    ${d.role==="oc"||d.role==="dc"?`<p class="muted">As ${d.role==="oc"?"offensive":"defensive"} coordinator you set the focus of your unit when the head coach has it practice. When he chooses rest, special teams, fitness or film, the slot is his (greyed out).</p>`:""}
    <p class="muted">Three slots a day: morning and afternoon on the field (walkthrough, rest, situations, play packages, individual drills), evening for film, gym or rest. ★ is the staff pick, used by default and by Skip to… The standard staff week keeps your wear and training risk unchanged; more gym and fewer rests wear the squad more.</p>
    <div class="row g8" style="flex-wrap:wrap"><button class="btn primary" onclick="dcNext()" ${d.can_plan&&!stuck?"":"disabled"}>Next day ▶</button>
      <select id="dcSkip" ${d.can_plan?"":"disabled"} aria-label="Skip to">${skips}</select><button class="btn" onclick="dcSkip()" ${d.can_plan&&!stuck?"":"disabled"}>Skip to…</button>
      <select id="dcDays" onchange="dcDaysChange(this.value)" aria-label="Days shown">${[7,14,21,28].map(n=>`<option value="${n}" ${n===DAYCAL.days?"selected":""}>${n} days</option>`).join("")}</select></div>
    ${gameNote}${campNote}
    ${d.can_plan?"":`<p class="muted">The AI coach manages practices in this mode: the calendar is read-only.</p>`}</div>
    <div class="card" style="overflow-x:auto"><table><thead><tr><th>Day</th><th>What</th><th>Morning</th><th>Afternoon</th><th>Evening</th><th>Plan</th></tr></thead><tbody>${rows}</tbody></table></div>
    ${log?`<div class="card"><h3 class="m0">Recently played</h3><table><thead><tr><th>Day</th><th>Morning</th><th>Afternoon</th><th>Evening</th><th></th></tr></thead><tbody>${log}</tbody></table></div>`:""}`;
}
async function dcChange(date,slot){
  const get=s=>document.querySelector(`select[data-date="${date}"][data-slot="${s}"]`).value;
  const sel=document.querySelector(`select[data-date="${date}"][data-slot="${slot}"]`);
  if(sel.value.startsWith("__pick:")){const kind=sel.value.slice(7);sel.value=sel.dataset.cur;return dcPick(date,slot,sel.dataset.cur,kind)}
  try{await api("/api/day_plan_set",{date,am:get("am"),pm:get("pm"),eve:get("eve")});toast("Plan saved")}catch(e){toast(e.message,true)}
  vDayCal();
}
/* les jeux d'une séance (moins il y en a, plus chacun progresse) ou la technique de chaque poste en individuel */
async function dcPick(date,slot,cur,kind){const d=await api("/api/day_calendar"),tech=kind==="indiv";
  const had=cur.startsWith(kind+":")?cur.slice(kind.length+1).split(","):[];
  window._dcpick={date,slot,kind,max:d.max_plays,list:tech?d.drills:d.plays,chosen:new Set(tech?[]:had.map(x=>x.replace(/_right$/,"_left"))),picks:Object.fromEntries(tech?had.map(x=>x.split("=")):[])};dcPickDraw();$("#modal").style.display="flex"}
function dcPickDraw(){const s=window._dcpick,tech=s.kind==="indiv",box=$("#modalBox"),top=box.scrollTop;
  const chip=p=>`<button class="campchip ${s.chosen.has(p.id)?"on":""}" onclick="dcPickToggle('${p.id}')" title="Team mastery: ${lvT(p.mastery,"know")}${p.sheet?" · on your play calling sheet":""}">${p.base?"★ ":""}${esc(p.label)} ${lv(p.mastery,"know")}</button>`;
  const row=p=>{const a=p.skills.find(k=>k.id===p.auto);return`<tr><td>${posTag(p.pos)}</td><td class="muted num">${p.players}</td><td><select onchange="dcPickPos('${p.pos}',this.value)" aria-label="Technique for ${p.pos}"><option value="">Auto${a?` (${esc(a.label)}, ${lvT(a.mastery,"know")})`:""}</option>${p.skills.map(k=>`<option value="${esc(k.id)}" ${s.picks[p.pos]===k.id?"selected":""}>${esc(k.label)} (${lvT(k.mastery,"know")})</option>`).join("")}</select></td></tr>`};
  const body=tech?`<table class="scores"><tr><th>Position</th><th class="num">Players</th><th>Technique (team mastery)</th></tr>${s.list.map(row).join("")}</table>`:`<p>${s.list.map(chip).join(" ")}</p>`;
  const title={plays:"Plays for this practice",walkthrough:"Plays to walk through",indiv:"Individual drills"}[s.kind];
  const why=tech?"One technique per position, drilled on its own: it improves about twice as fast as through plays, for half the fatigue. Auto: your staff takes the weakest technique your plays need."
    :`Up to ${s.max} plays (${s.chosen.size} chosen). ${s.kind==="walkthrough"?"At a walking pace: no fatigue and no injury risk, but you learn much less than in a practice.":"The fewer you pick, the more each one improves."} ★ base offense.`;
  box.innerHTML=`<div class="row jsb"><h2 class="m0">${title}</h2><button class="btn" onclick="closeModal()">Close</button></div>
    <p class="muted">${why}</p>${body}<p><button class="btn primary" ${tech||s.chosen.size?"":"disabled"} onclick="dcPickSave()">Save this session</button></p>`;box.scrollTop=top}
function dcPickPos(pos,id){const s=window._dcpick;if(id)s.picks[pos]=id;else delete s.picks[pos]}
function dcPickToggle(id){const s=window._dcpick;if(s.chosen.has(id))s.chosen.delete(id);else if(s.chosen.size<s.max)s.chosen.add(id);else return toast(`At most ${s.max} plays in a session`,true);dcPickDraw()}
async function dcPickSave(){const s=window._dcpick,list=s.kind==="indiv"?Object.entries(s.picks).map(x=>x.join("=")):[...s.chosen],get=x=>x===s.slot?s.kind+(list.length?":"+list.join(","):""):document.querySelector(`select[data-date="${s.date}"][data-slot="${x}"]`).value;
  try{await api("/api/day_plan_set",{date:s.date,am:get("am"),pm:get("pm"),eve:get("eve")});closeModal();toast("Plan saved")}catch(e){toast(e.message,true)}
  vDayCal()}
async function dcClear(date){try{await api("/api/day_plan_clear",{date});toast("Back to the staff plan")}catch(e){toast(e.message,true)}vDayCal()}
async function dcNext(){
  try{const r=await api("/api/day_next",{});cache={};toast("Played "+dcWeekday(r.played.date))}catch(e){toast(e.message,true)}
  await vDayCal();
}
async function dcSkip(){
  const t=$("#dcSkip").value;
  try{const r=await api("/api/day_skip_to",{target:t});cache={};toast(r.days+" day(s) played"+(r.stopped_at_game?" — stopped before "+r.stopped_at_game:""))}catch(e){toast(e.message,true)}
  await vDayCal();
}
function dcDaysChange(v){DAYCAL.days=parseInt(v,10)||14;vDayCal()}
