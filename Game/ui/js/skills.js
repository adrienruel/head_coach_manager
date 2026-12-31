/* ---------- compétences spéciales du head coach et du GM, scènes avec les joueurs (Game/special_skills.py) ---------- */
/* à la création, avant toute partie : les mêmes textes que SKILLS dans Game/special_skills.py (vérifié par Tests/test_special_skills.py) */
const SKILL_TXT={hc:{big_brother:["🫂","Big Brother","Talk to a troubled player to help him turn the page."],leader:["🔥","Leader of Men","Lift a locker room that has hit bottom."],teacher:["📘","Teacher","Take a rookie aside: he learns the playbook much faster."],iron_fist:["✊","Iron Fist","Always on: fewer incidents in your locker room."],off_mind:["📋","Offensive Strategist","Always on: your game plan's offensive focuses are worth 15% more."],def_mind:["🛡️","Defensive Strategist","Always on: your game plan's defensive focuses are worth 15% more."],silver_tongue:["🎙️","Smooth Talker","Always on: what your words cost you in front of the press drops by a third."]},
  gm:{smooth_talker:["🤝","Closer","Win over a player who follows the money without paying more."],investigator:["🕵️","Investigator","Have someone look into a player's character, or how sincere he is."],shark:["🦈","Shark","Always on: better terms in trades."],silver_tongue:["🎙️","Smooth Talker","Always on: what your words cost you in front of the press drops by a third."]}};
/* arbres sans objet quand ce module est coupé (NEEDS dans Game/special_skills.py) */
const SKILL_NEEDS={leader:"team_chemistry",teacher:"playbook_learning"};
const skillPick=role=>`<div class="skillpick" role="radiogroup" aria-label="Special skill"><p class="muted fs12 mb0">Pick a special skill. It opens a skill tree; you buy the rest with progress points.</p>${Object.entries(SKILL_TXT[role]).filter(([k])=>!verOff(SKILL_NEEDS[k])).map(([k,[i,n,t]])=>`<button class="skill ${CHAR.skills[role]===k?"on":""}" role="radio" aria-checked="${CHAR.skills[role]===k}" onclick="CHAR.skills['${role}']='${k}';vSetup()"><span class="ic">${i}</span><span><b>${n}</b><span class="muted fs12">${esc(t)}</span></span></button>`).join("")}</div>`;
const skillRow=(s,side="")=>`<div class="skill"><span class="ic">${s.icon}</span><span><b>${esc(s.name)}</b><span class="muted fs12">${esc(s.text)} ${esc(s.limit)}</span></span>${side}</div>`;
/* page Staff : ce que votre entourage sait faire, et vos promesses en cours */
async function skillsCard(){
  const d=await api("/api/skills");if(!d.on||!d.staff.length&&!d.promises.length)return"";
  return `<div class="card"><h2>Special skills</h2>
    ${d.staff.length?`<h3 style="margin:8px 0 2px">The people around you</h3>${d.staff.map(s=>skillRow(s,`<span class="chip">Works on its own</span>`)).join("")}`:""}
    ${d.promises.length?`<h3 style="margin:8px 0 2px">Your word</h3>${d.promises.map(p=>`<p class="my4"><a class="pl" onclick="showPlayer('${p.player_id}')">${esc(p.name)}</a> <span class="muted">${esc(p.text)}. Judged at the end of the season.</span></p>`).join("")}`:""}</div>`}
/* arbres de compétences (Game/skill_tree.py), page My Profile */
const ptsTxt=n=>n===0?"Free":`${n} pts`;
function treeCell(c,feat){
  const buy=c.state==="open"?`<button class="btn ${FAT.banked>=c.cost?"primary":""}" ${FAT.banked>=c.cost?"":"disabled"} onclick="buySkill('${c.id}','${esc(c.name).replace(/'/g,"\\'")}',${c.cost})">${ptsTxt(c.cost)}</button>`:c.state==="owned"?`<span class="chip good">Yours</span>`:`<span class="muted fs12">🔒 ${ptsTxt(c.cost)}</span>`;
  return `<div class="tcell ${c.state} ${c.top?"top":""}"><div class="th"><span class="ic">${c.icon}</span><b>${esc(c.name)}</b></div><p>${esc(c.text)}</p>${c.top&&feat&&c.state!=="owned"?`<p class="feat">${feat.have>=feat.need?"✅":"🏆"} ${esc(feat.text)}${feat.need>1?` (${feat.have} of ${feat.need})`:""}</p>`:""}${c.state==="locked"&&!(c.top&&c.why.startsWith(feat.text))?`<p class="why">${esc(c.why)}</p>`:""}<div class="tf"><span class="muted fs12">${esc(c.kind)}</span>${buy}</div></div>`;
}
const FAT={banked:0};
function treeHtml(t){
  const can=FAT.banked>=t.cost,mid=t.nodes.filter(n=>!n.top),top=t.nodes.find(n=>n.top);
  const root=`<div class="tcell root ${t.own?"owned":"open"}"><div class="th"><span class="ic">${t.icon}</span><b>${esc(t.name)}</b><span class="muted fs12">${esc(t.label)}</span></div><p>${esc(t.text)} ${esc(t.limit)}</p>
    <div class="tf"><span class="muted fs12">${t.own?esc(t.left):"Opens the tree"}</span>${t.own?`<span class="chip good">Yours</span>`:`<button class="btn ${can?"primary":""}" ${can?"":"disabled"} onclick="buySkill('${t.id}','${esc(t.name)}',${t.cost},'${t.role}')">${ptsTxt(t.cost)}</button>`}</div></div>`;
  return `<section class="tree ${t.own?"":"shut"}" aria-label="${esc(t.name)}">${root}<div class="tmid">${mid.map(n=>treeCell(n)).join("")}</div>${treeCell(top,t.feat)}</section>`;
}
async function treeCard(){
  const d=await api("/api/skill_tree");if(!d.on)return"";
  FAT.banked=d.banked;
  if(d.career)return `<div class="card"><h2>Skill trees</h2><p class="muted mb0">They open the day you become a head coach. Until then, your points raise your coach skills.</p></div>`;
  if(!d.trees.length)return"";
  const mine=d.trees.filter(t=>t.own),rest=d.trees.filter(t=>!t.own);
  return `<div class="card"><h2>Skill trees</h2>
      ${d.refund?`<p class="good">The skills you had earned with experience and not picked yet are now ${d.refund} progress points.</p>`:""}
      <p class="muted">Same points as your skills above, so you will not get everything: pick a style. The last skill of a tree also takes an achievement.${d.free.length?` <b>Your first ${d.free.map(r=>r==="hc"?"coach":"GM").join(" and ")} tree is free.</b>`:""}</p>
      ${d.desk.map(s=>`<div class="scene my10"><b>${s.icon} ${esc(s.title)}</b> <span class="muted fs12">${esc(s.name)}</span>${s.done?`<p class="my4">${esc(s.done)}</p>`:`<div class="opts">${s.options.map(o=>sceneBtn(s.skill,null,o)).join("")}</div>`}</div>`).join("")}
      <div class="trees">${mine.map(treeHtml).join("")}</div>
      ${rest.length?`<h3 style="margin:16px 0 6px">${mine.length?"Other trees":"Pick your first tree"}</h3><div class="trees">${rest.map(t=>`<details class="treed"><summary><span class="ic">${t.icon}</span><span><b>${esc(t.name)}</b><span class="muted fs12">${esc(t.text)}</span></span><span class="muted">${esc(t.label)} · ${ptsTxt(t.cost)}</span></summary>${treeHtml(t)}</details>`).join("")}</div>`:""}</div>`;
}
async function buySkill(id,name,cost,role){
  if(!await uiConfirm(`Learn ${name}?\n\n${cost?`It costs ${cost} progress points.`:"It is free."} Your choice is final.`))return;
  try{const r=await api("/api/skill_learn",{skill:id,role});toast(`New skill: ${r.learned}`);await profileBadge();vProfile()}catch(e){toast(e.message,true)}
}
/* vestiaire au plus bas : le discours du meneur d'hommes */
async function speechCard(){
  const d=await api("/api/skills"),s=d.on&&d.speech;if(!s)return"";
  return `<div class="card scene"><b>🔥 Leader of Men</b> ${s.ready?`<span>Your starters are at <b>${lvT(s.morale)}</b> morale. This is the moment. Do not waste it.</span><div class="opts">${s.options.map(o=>sceneBtn("leader",null,o)).join("")}</div>`:`<span class="muted">Your starters are at ${lvT(s.morale)} morale. Keep it for the day they drop to ${lvT(s.below-1)}.</span>`}</div>`}
const CHANCE={Good:"good",Uncertain:"warn",Slim:"bad"};
const sceneBtn=(skill,id,o)=>`<button class="btn" onclick="playScene('${skill}',${id?`'${id}'`:"null"},'${o.id}')"><b>${esc(o.label)}</b><span class="muted fs12">${esc(o.text)}</span>${o.chance?`<span class="chip ${CHANCE[o.chance]}" title="Your read of him. You can be wrong.">Chances: ${o.chance.toLowerCase()}</span>`:""}</button>`;
function scenesBlock(d,id){const l=d.scenes;if(!l||!l.length)return"";
  return l.map(s=>`<div class="card my10 scene"><b>${s.icon} ${esc(s.title)}</b> <span class="muted fs12">${esc(s.name)}</span>${s.done?`<p class="my4">${esc(s.done)}</p>`:""}${s.options.length?`<div class="opts">${s.options.map(o=>sceneBtn(s.skill,id,o)).join("")}</div>`:""}</div>`).join("")}
async function playScene(skill,id,choice){
  let r;try{r=await api("/api/skill_use",{skill,player_id:id,choice})}catch(e){toast(e.message,true);return}
  $("#modalBox").innerHTML=`<div class="told"><div class="ic">${r.icon}</div><h2>${esc(r.skill)}</h2><p class="line">${esc(r.line)}</p><p class="${r.ok?"good":"warn"}">${esc(r.effect)}</p><button class="btn primary" onclick="${id?`showPlayer('${id}')`:`closeModal();${tab==="profile"?"vProfile":"vLocker"}()`}">Continue</button></div>`;
  $("#modal").style.display="flex";$("#modalBox .btn").focus()}
