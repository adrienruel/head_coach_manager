/* ---------- Objectifs de la saison (Game/goals.py) et page « My Profile » : vos fiches, vos points de salaire et d'objectifs (Game/career_points.py) ---------- */
function goalRow(g){
  const ic=g.met===true?"✅":g.met===false?"❌":"🎯", now=g.value!=null?(typeof g.value==="number"&&g.why?ordinalOf(g.value):g.value):g.now;
  return `<li class="${g.met===true?"won":g.met===false?"lost":""}"><span class="ic">${ic}</span><span><b>${esc(g.label)}</b>${g.why?`<span class="muted fs12">${esc(g.why)}</span>`:""}</span>
    <span class="gnow">${now!=null?`<span class="${g.ahead===true?"good":g.ahead===false?"warn":"muted"}">${esc(String(now))}</span>`:""}<span class="muted fs12">+${num(g.points??1,(g.points??1)%1?1:0)} pt${(g.points??1)>1?"s":""}</span></span></li>`;
}
const ordinalOf=n=>n+(n%100>10&&n%100<20?"th":({1:"st",2:"nd",3:"rd"})[n%10]||"th");
const goalBlock=(title,b,foot)=>`<div><h3 class="m0">${esc(title)} <span class="muted fw4">${esc(b.name)}</span></h3>${b.says?`<p class="my4 tale">“${esc(b.says)}”</p>`:""}<ul class="goals">${b.goals.map(goalRow).join("")}</ul><p class="muted fs12 my4">${foot}</p></div>`;
async function goalsCard(){
  let d;try{d=await api("/api/goals")}catch(e){return""}
  if(!d.owner&&!d.coach)return"";
  return `<div class="card"><h2>🎯 Season Goals</h2><div class="grid2">${d.coach?goalBlock("Head coach",d.coach,`Meet ${d.coach.needed} of 3 and reach the required reputation to be promoted at the end of the season.`):""}
    ${d.owner?goalBlock("Owner",d.owner,`Confidence: ${lvT(d.owner.patience)}. These goals move it at the end of the season.`):""}</div>
    <p class="muted fs12 mb0">Goals follow the strength of your roster at kickoff. Each one you meet earns progress points, on top of your salary.</p></div>`;
}
const GM_LONG={negotiation:"Negotiation: lower salaries when you sign players",trading:"Trading: other teams ask for less"};
const ATTR_DOES={play_calling:"Better plays called during games",gameplanning:"A better plan against each opponent",player_developpement:"Players improve faster",teaching:"The playbook is learned faster",team_chemistry:"Higher morale",discipline:"Fewer penalties"};
async function vProfile(){
  const d=await api("/api/career_points"), tr=d.contract, pts=x=>num(x,x%1?1:0);
  const sheet=(key,title,name,does)=>!d.sheets[key]?"":`<div class="card"><h2>${title}</h2><table class="scores prof">${d.sheets[key].filter(a=>a.attribute!=="teaching"||!modOff("playbook_learning")).map(a=>{
      const can=a.cost!=null&&d.banked>=a.cost;
      return `<tr><td><b>${esc(name(a.attribute))}</b><span class="muted fs12">${esc(does(a.attribute))}</span></td><td><div class="capbar"><i style="width:${a.value}%"></i></div></td><td class="num"><b>${a.value}</b></td>
        <td class="num">${a.cost==null?`<span class="muted">Max</span>`:`<button class="btn ${can?"primary":""}" ${can?"":"disabled"} onclick="spendPoint('${key}','${a.attribute}')" aria-label="Raise ${esc(name(a.attribute))} by 1 for ${a.cost} points">+1 · ${a.cost} pt${a.cost>1?"s":""}</button>`}</td></tr>`}).join("")}</table></div>`;
  const pay=(d.salary.coach||0)+(d.salary.gm||0);
  const log=d.log.slice().reverse().map(l=>`<tr><td>${l.year}</td><td>${l.skill?`Learned ${esc(l.skill)}`:l.spent?`${esc(ATTR_LONG[l.attribute]||GM_LONG[l.attribute]||l.attribute)} raised to ${l.value}`:l.palier==="goals"?`Season goals: ${l.met} of ${l.of} met`:l.palier==="regular"?"Salary, end of the regular season":"Salary, end of the playoffs"}</td><td class="num ${l.spent?"bad":"good"}">${l.spent?"−"+l.spent:"+"+pts(l.points)}</td></tr>`).join("");
  const has=Object.keys(d.sheets).length;
  $("#main").innerHTML=`<div class="card"><div class="row"><h2 class="m0">${esc(d.name||"Your profile")}</h2><span class="muted">${esc(d.team||"")}${tr&&tr.years_left!=null?tr.years_left>0?` · contract: ${tr.years_left} year${tr.years_left>1?"s":""} left`:" · last year of your contract":""}</span></div>
      <div class="profhead"><div><b class="big">${pts(d.banked)}</b><span class="muted">progress points to spend</span></div>
        <div><b class="big">${money(pay)}</b><span class="muted">salary per year: ${pts(d.season_points)} points a season${d.season_points>=d.season_cap?" (the maximum)":""}</span></div>
        <div><b class="big">up to +3</b><span class="muted">points for each season goal you meet</span></div></div>
      <p class="muted mb0">You improve with experience: your salary pays points at the end of the regular season and after the playoffs, and your goals add more. A better contract means faster progress. The higher the skill, the more a point costs.</p></div>
    ${has?`<div class="grid2">${sheet("coach","🧢 Coach",a=>attrLong(a)||a,a=>a==="team_chemistry"&&modOff("team_chemistry")?"Everybody plays a little better for you":ATTR_DOES[a]||"")}${sheet("gm","💼 GM",a=>GM_LONG[a].split(":")[0],a=>{const t=GM_LONG[a].split(": ")[1];return t[0].toUpperCase()+t.slice(1)})}</div>`:`<div class="card muted">You did not create a character in this game, so there is nothing to improve here.</div>`}
    ${await treeCard()}
    ${await versionCard()}
    ${log?`<div class="card"><h2>Your points</h2><table class="scores">${log}</table></div>`:""}`;
}
async function spendPoint(sheet,attribute){
  try{await api("/api/career_points_spend",{sheet,attribute,steps:1});await profileBadge();if(tab==="profile")vProfile()}catch(e){toast(e.message,true)}
}
/* pastille du menu : des points attendent */
async function profileBadge(){
  if(!S||S.phase==="setup")return;
  try{const n=(await api("/api/career_points_ready")).ready;if((NAV_BADGE.profile||0)!==n){if(n)NAV_BADGE.profile=n;else delete NAV_BADGE.profile;renderNav()}}catch(e){}
}
