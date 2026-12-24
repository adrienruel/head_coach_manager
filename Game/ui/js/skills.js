/* ---------- compétences spéciales du head coach et du GM, scènes avec les joueurs (Game/special_skills.py) ---------- */
/* à la création, avant toute partie : les mêmes textes que SKILLS dans Game/special_skills.py (vérifié par Tests/test_special_skills.py) */
const SKILL_TXT={hc:{big_brother:["🫂","Big Brother","Talk to a troubled player to help him turn the page."],leader:["🔥","Leader of Men","Lift a locker room that has hit bottom."],teacher:["📘","Teacher","Take a rookie aside: he learns the playbook much faster."],iron_fist:["✊","Iron Fist","Always on: fewer incidents in your locker room."]},
  gm:{smooth_talker:["🎙️","Smooth Talker","Win over a player who follows the money without paying more."],investigator:["🕵️","Investigator","Have someone look into a player's character, or how sincere he is."],shark:["🦈","Shark","Always on: better terms in trades."]}};
const skillPick=role=>`<div class="skillpick" role="radiogroup" aria-label="Special skill"><p class="muted fs12 mb0">Pick a special skill. Experience brings others, three at most.</p>${Object.entries(SKILL_TXT[role]).map(([k,[i,n,t]])=>`<button class="skill ${CHAR.skills[role]===k?"on":""}" role="radio" aria-checked="${CHAR.skills[role]===k}" onclick="CHAR.skills['${role}']='${k}';vSetup()"><span class="ic">${i}</span><span><b>${n}</b><span class="muted fs12">${esc(t)}</span></span></button>`).join("")}</div>`;
const skillRow=(s,side="")=>`<div class="skill"><span class="ic">${s.icon}</span><span><b>${esc(s.name)}</b><span class="muted fs12">${esc(s.text)} ${esc(s.limit)}</span></span>${side}</div>`;
async function skillsCard(part){
  const d=await api("/api/skills");if(!d.on)return"";if(part==="mine")d.staff=[];else{d.roles=[];d.promises=[]}
  if(!d.roles.length&&!d.staff.length)return"";
  return `<div class="card"><h2>Special skills</h2>${d.roles.map(r=>`<h3 style="margin:8px 0 2px">You, ${esc(r.label==="GM"?"the GM":"the head coach")}</h3>
      ${r.skills.map(s=>skillRow(s,`<span class="chip">${esc(s.left)}</span>`)).join("")||`<p class="muted">None yet.</p>`}
      ${r.learn.length?`<div class="learn"><p><b>You can learn a new skill.</b> <span class="muted">Your choice is final.</span></p>${r.learn.map(s=>skillRow(s,`<button class="btn primary" onclick="learnSkill('${r.role}','${s.id}','${esc(s.name)}')">Learn</button>`)).join("")}</div>`
        :r.next_in?`<p class="muted fs12">Next one in ${r.next_in} season${r.next_in>1?"s":""}, sooner with a title.</p>`:""}`).join("")}
    ${d.staff.length?`<h3 style="margin:8px 0 2px">The people around you</h3>${d.staff.map(s=>skillRow(s,`<span class="chip">Works on its own</span>`)).join("")}`:""}
    ${d.promises.length?`<h3 style="margin:8px 0 2px">Your word</h3>${d.promises.map(p=>`<p class="my4"><a class="pl" onclick="showPlayer('${p.player_id}')">${esc(p.name)}</a> <span class="muted">${esc(p.text)}. Judged at the end of the season.</span></p>`).join("")}`:""}</div>`}
async function learnSkill(role,id,name){if(!await uiConfirm(`Learn ${name}?`))return;try{const r=await api("/api/skill_learn",{role,skill:id});toast(`New skill: ${r.learned}`);vProfile()}catch(e){toast(e.message,true)}}
/* vestiaire au plus bas : le discours du meneur d'hommes */
async function speechCard(){
  const d=await api("/api/skills"),s=d.on&&d.speech;if(!s)return"";
  return `<div class="card scene"><b>🔥 Leader of Men</b> ${s.ready?`<span>Your starters are at <b>${s.morale}</b>. This is the moment, and there is only one per season.</span><div class="opts">${s.options.map(o=>sceneBtn("leader",null,o)).join("")}</div>`:`<span class="muted">Your starters are at ${s.morale}. Keep it for the day they drop under 50.</span>`}</div>`}
const CHANCE={Good:"good",Uncertain:"warn",Slim:"bad"};
const sceneBtn=(skill,id,o)=>`<button class="btn" onclick="playScene('${skill}',${id?`'${id}'`:"null"},'${o.id}')"><b>${esc(o.label)}</b><span class="muted fs12">${esc(o.text)}</span>${o.chance?`<span class="chip ${CHANCE[o.chance]}" title="Your read of him. You can be wrong.">Chances: ${o.chance.toLowerCase()}</span>`:""}</button>`;
function scenesBlock(d,id){const l=d.scenes;if(!l||!l.length)return"";
  return l.map(s=>`<div class="card my10 scene"><b>${s.icon} ${esc(s.title)}</b> <span class="muted fs12">${esc(s.name)}</span>${s.done?`<p class="my4">${esc(s.done)}</p>`:""}${s.options.length?`<div class="opts">${s.options.map(o=>sceneBtn(s.skill,id,o)).join("")}</div>`:""}</div>`).join("")}
async function playScene(skill,id,choice){
  let r;try{r=await api("/api/skill_use",{skill,player_id:id,choice})}catch(e){toast(e.message,true);return}
  $("#modalBox").innerHTML=`<div class="told"><div class="ic">${r.icon}</div><h2>${esc(r.skill)}</h2><p class="line">${esc(r.line)}</p><p class="${r.ok?"good":"warn"}">${esc(r.effect)}</p><button class="btn primary" onclick="${id?`showPlayer('${id}')`:"closeModal();vLocker()"}">Continue</button></div>`;
  $("#modal").style.display="flex";$("#modalBox .btn").focus()}
