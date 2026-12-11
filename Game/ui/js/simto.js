/* ---------- « Sim to… » : simuler jusqu'à un jalon, à toute étape du jeu (Game/sim_to.py) ---------- */
async function simToOpen(){
  let t;
  try{t=(await api("/api/sim_targets")).targets}catch(e){return toast(e.message,true)}
  if(!t.length)return toast("Nothing to simulate right now.",true);
  $("#modalBox").innerHTML=`<div class="row" style="justify-content:space-between"><h2 style="margin:0;font-size:16px">⏩ Simulate until…</h2><button class="btn" onclick="closeModal()">Close</button></div>
    <p class="muted" style="margin:8px 0">Pick a moment: the game plays everything in between. In the offseason your AI GM decides for you (coach market, re-signings, free agency, draft, roster cuts), so nothing waits for your input.</p>
    <div class="row" style="gap:8px"><select id="simToSel" style="min-width:320px">${t.map(o=>`<option value="${esc(o.id)}">${esc(o.label)}</option>`).join("")}</select>
    <button class="btn primary" onclick="simToGo()">Simulate</button></div>`;
  $("#modal").style.display="flex";
}
function simToGo(){
  const el=document.getElementById("simToSel");if(!el||!el.value)return;
  const target=el.value;closeModal();startJob("/api/sim_to",{target});
}
