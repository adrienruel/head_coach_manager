/* ---------- Surenchères de la free agency : les agents rappellent avant la fin de la semaine — Game/bidding_war.py ---------- */
const FAC={draft:{}};                                             // draft : saisies en cours, par joueur (gardées quand on redessine)
const facCredit=(t,g,y)=>(t.base+t.slope*g)*t.years[Math.min(5,Math.max(1,y||1))-1];
const facCase=id=>(FAC.data?FAC.data.cases:[]).find(c=>c.player_id===id);
/* salaire annuel à annoncer pour être écouté, avec cette garantie et cette durée (arrondi au-dessus) */
const facNeed=(c,g,y)=>Math.ceil(c.needed/facCredit(c.terms,g,y)/1e4)*1e4;
function facInputs(id){const c=facCase(id),g=parseFloat($("#cg_"+id).value),y=parseInt($("#cy_"+id).value);
  return{salary:Math.round(parseFloat($("#cs_"+id).value)*1e6),years:y,guarantee:(isNaN(g)?c.bid.guarantee*100:g)/100}}
function facHint(id){
  const c=facCase(id),v=facInputs(id),need=facNeed(c,v.guarantee,v.years),el=$("#ch_"+id),b=$("#cb_"+id);if(!el)return;
  FAC.draft[id]=v;
  const ok=v.salary>=need;b.disabled=!ok;
  el.innerHTML=ok?(c.kind==="outbid"&&v.salary>=need*1.08?`<span class="good">A big jump: it can scare a rival off.</span>`:`<span class="good">Enough to be heard.</span>`):`<span class="bad">He wants at least ${money(need)} a year with these terms.</span>`;
}
function facSet(id,mult){const c=facCase(id),v=facInputs(id);$("#cs_"+id).value=(Math.ceil(facNeed(c,v.guarantee,v.years)*mult/1e4)/100).toFixed(2);facHint(id)}
function facRow(c){
  const id=c.player_id,deal=o=>`<b>${money(o.salary)}</b> × ${o.years} yr${o.years>1?"s":""}, ${Math.round(o.guarantee*100)}% guaranteed`;
  const log=c.log.length?`<p class="muted my4">${esc(c.log[c.log.length-1])}</p>`:"";
  let body="";
  if(c.status==="lead")body=`<p class="good my4">You are ahead${c.firm?`: he signs for ${deal(c.bid)}.`:`. Your max offer is ${deal(c.bid)}; you pay less if you can.`}</p>${c.firm?log:""}`;
  else if(c.status==="out")body=`<p class="muted my4">You let him go.</p>`;
  else if(c.status==="lost")body=`<p class="bad my4">${esc(c.log[c.log.length-1])}</p>`;
  else{
    const w=FAC.draft[id],g=w?w.guarantee:c.bid.guarantee,y=w&&w.years?w.years:c.bid.years,need=facNeed(c,g,y),typed=w&&w.salary?w.salary:need;
    const say=c.kind==="outbid"?`The <b>${esc(c.rival.team)}</b> offer ${deal(c.rival)}.${c.others?` ${c.others} other team${c.others>1?"s are":" is"} still in.`:""} You offered ${deal(c.bid)}.`
      :`Nobody met his price, and your ${money(c.bid.salary)} is too low. He would sign now for <b>${money(need)}</b> a year with your terms. If you pass, he lowers his price next week, for everyone.`;
    body=`${log}<p class="my4">${say}</p>
      ${c.stop?`<p class="good my4">🕶️ Your inside man: the ${esc(c.rival.team)} will stop somewhere around ${money(c.stop)} a year, on their terms.</p>`:c.read?`<p class="muted my4">Your staff thinks they ${esc(c.read)}. It is not always right.</p>`:""}
      <div class="row facline"><input id="cs_${id}" type="number" step="0.1" min="1" value="${(typed/1e6).toFixed(2)}" aria-label="Salary, M$ per year" oninput="facHint('${id}')"><span class="muted">M$/yr</span>
        <input id="cy_${id}" class="small" type="number" min="1" max="5" value="${y}" aria-label="Years" oninput="facHint('${id}')"><span class="muted">yrs</span>
        <input id="cg_${id}" class="small" type="number" min="0" max="90" step="5" value="${Math.round(g*100)}" aria-label="Guaranteed %" oninput="facHint('${id}')"><span class="muted">% guar.</span>
        ${c.kind==="outbid"?`<button class="btn" onclick="facSet('${id}',1)">Just above</button><button class="btn" onclick="facSet('${id}',1.06)">+6%</button><button class="btn" onclick="facSet('${id}',1.15)">+15%</button>`:""}
        <button id="cb_${id}" class="btn primary" ${typed>=need?"":"disabled"} onclick="facAnswer('${id}','raise')">${c.kind==="outbid"?(c.left===1?"Final raise":"Raise"):"Accept his price"}</button>
        <button class="btn" onclick="facAnswer('${id}','walk')">Let him go</button></div>
      <p class="my4" id="ch_${id}">${typed>=need?`<span class="good">Enough to be heard.</span>`:`<span class="bad">He wants at least ${money(need)} a year with these terms.</span>`}</p>`;
  }
  const dots=c.kind==="outbid"&&c.status==="open"?`<span class="muted">${c.left} raise${c.left>1?"s":""} left</span>`:"";
  return `<div class="faccase ${c.status}"><div class="row"><b>${nameLink(c)}</b>${posTag(c.position)}<span class="muted">${c.age} y/o · grade ${grL(c,"my_grade")}</span><span class="ml-auto">${dots}</span></div>${body}</div>`;
}
function faCallsCard(d){
  FAC.data=d;if(!d.open)FAC.draft={};
  return `<div class="card fac"><div class="row"><h2 class="m0">📞 The agents are calling</h2>
    <button class="btn primary ml-auto" ${d.open?"disabled":""} onclick="calNext()">${d.open?`${d.open} agent${d.open>1?"s":""} waiting for an answer`:"Finish the week ▶"}</button></div>
    <p class="muted">Last call before the week ends. A raise is firm: if you win, you pay what you announced. Guarantee and years count too, so a lower salary with a better guarantee can beat a bigger one.</p>
    ${d.cases.map(facRow).join("")}</div>`;
}
async function facAnswer(id,action){
  try{const r=await api("/api/fa_call",{player_id:id,action,...(action==="raise"?facInputs(id):{})});
    if(!r.accepted)return toast(r.reason,true);
    delete FAC.draft[id];
    if(r.text)toast(r.text,r.status==="lost");await refreshOverview()}catch(e){toast(e.message,true)}
}
