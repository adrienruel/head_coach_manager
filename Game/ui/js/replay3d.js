/* ---------- replay 3D (style bobblehead) : relit la trace du moteur 2D ----------
   La trace reste la vérité : positions des 22 joueurs, ballon (hauteur comprise) et moments clés. Ici on n'ajoute que l'orientation, la pose et
   l'habillage. Aucun effet sur le match. Three.js (Game/ui/js/vendor, local : le jeu marche hors ligne) n'est chargé qu'à la première action en 3D.
   Le stade et les figurines sont dans replay3d_stage.js, le bandeau de score et les sons dans replay_extras.js.
   Repère : x monde = -(y - largeur/2), z monde = -x du terrain ; 1 unité = 1 yard. L'attaque joue vers -z. */
const R3D=(()=>{
const FW=160/3,PRE=1.0,POST=1.7,PI=Math.PI;
const VIEWS=[["back","Field"],["def","Defense"],["tv","TV"],["end","End zone"],["box","Press box"],["ground","Ground"]];
const api={ok:null,VIEWS,cam:"back",PRE,POST,yaw:0,pitch:0,zoom:1,f:1,gathered:true,home:null,away:null,kits:{}};          // ok : null (pas chargé), true, false (WebGL ou bibliothèque indisponible -> 2D)
let T,R,scene,camera,canvas,note,cur=null,Q=null,dead=null,rigs=[],ball,field,ends=[],losL,fdL,sun,trail,pop,look=false,shake=0,loading=null,W=0,H=0;
const clamp=(x,a,b)=>Math.max(a,Math.min(b,x)),mix=(a,b,k)=>a+(b-a)*k,sm=(a,b,x)=>{x=clamp((x-a)/(b-a),0,1);return x*x*(3-2*x)};
const angMix=(a,b,k)=>{let d=(b-a)%(2*PI);if(d>PI)d-=2*PI;if(d<-PI)d+=2*PI;return a+d*k};
const turnTo=(a,b,k,m)=>{let d=(b-a)%(2*PI);if(d>PI)d-=2*PI;if(d<-PI)d+=2*PI;return a+clamp(d*k,-m,m)};
const V=(x=0,y=0,z=0)=>new T.Vector3(x,y,z);

/* durée jouée avant le snap (motion comprise) et après la fin de l'action */
const preDur=p=>p&&p.trace&&p.trace.pre?(p.trace.pre.length-1)*(p.trace.pre_dt||.3):0;
api.pre=preDur;api.lead=p=>Math.max(p&&p.type==="kickoff"?1.7:PRE,preDur(p)?preDur(p)+.5:0);api.tail=p=>p&&p.hl==="td"?4.2:p&&(p.hl==="sack"||p.hl==="turnover")?2.8:POST;

/* ---------- trace -> action animée ---------- */
const NUM={Q:[1,19],R:[20,39],W:[10,19,80,89],T:[80,89,40,49],O:[60,79],D:[90,99,70,79],L:[50,59,40,49],C:[20,39],S:[20,49],K:[1,19]};
function numbers(players,p){const o=(api.kits[p.offense]||{}).num,d=(api.kits[p.defense]||{}).num;       // numéros de l'effectif envoyés par le jeu ; anciens replays : tirés ici
  if(o&&d&&players.every(x=>(x.t==="O"?o:d)[x.i]))return players.map(x=>(x.t==="O"?o:d)[x.i]);return drawNumbers(players)}
function drawNumbers(players){                                                 // le jeu n'a pas de numéros de maillot : numéro stable tiré de l'identifiant, dans la plage du poste
  const used={O:new Set(),D:new Set()};
  return players.map(p=>{const r=NUM[p.g]||[1,99],pool=[];for(let i=0;i<r.length;i+=2)for(let n=r[i];n<=r[i+1];n++)pool.push(n);
    let h=7;for(const c of String(p.i||p.n||p.l))h=(h*31+c.charCodeAt(0))>>>0;let k=h%pool.length,g=0;while(used[p.t].has(pool[k])&&g++<pool.length)k=(k+1)%pool.length;used[p.t].add(pool[k]);return pool[k]})}
/* Le moteur recale parfois un joueur d'un à deux yards d'un coup (bloc gagné, duel qui change) : à l'écran il glisserait. On étale ce recalage à la vitesse
   d'une course ; celui qui a le ballon n'est jamais touché. */
function calm(q,b){const S=10.2*q.dt;for(const a of q.pos){let c=a[0];for(let k=1;k<a.length;k++){const x=a[k],dx=x[0]-c[0],dz=x[1]-c[1],d=Math.hypot(dx,dz),own=Math.hypot(x[0]-b[k][0],x[1]-b[k][1])<.5;c=own||d<=S||d>6?x:[c[0]+dx/d*S,c[1]+dz/d*S];a[k]=c}}}
/* Deux figurines ne se traversent pas : la trace rapproche parfois deux joueurs à moins d'un demi-yard. On les écarte chacun de moitié, avec un écart lissé
   dans le temps pour que personne ne tremble. Le porteur et le ballon ne bougent pas (l'autre fait tout le chemin) ; contacts voulus laissés : snap, remise, plaquage. */
const BODY=.74,CROWD=1.12;                                                       // CROWD : au point de chute d'une passe, une largeur d'épaules entre les casques, sinon on ne voit plus qui joue le ballon
function spread(q,free){const n=q.n,N=q.N,off=[...Array(N)].map(()=>new Float32Array(2*n));let any=false;
  const kl=q.th&&q.landT?Math.round(q.landT/q.dt):-1,B=kl<0?null:q.b[Math.min(kl,n-1)],k1=q.got?kl+2:n;
  const room=(k,a,b)=>{if(!B||k<kl-6||k>k1)return BODY;const f=Math.min(1,(k-kl+6)/4);return Math.hypot(a[0]-B[0],a[1]-B[1])<3.6&&Math.hypot(b[0]-B[0],b[1]-B[1])<3.6?mix(BODY,CROWD,f):BODY};
  for(let k=0;k<n;k++){for(let i=0;i<N;i++)for(let j=i+1;j<N;j++){const a=q.pos[i][k],b=q.pos[j][k];let dx=b[0]-a[0],dz=b[1]-a[1];if(dx>CROWD||dx<-CROWD||dz>CROWD||dz<-CROWD)continue;const BODY=room(k,a,b);let d=Math.hypot(dx,dz);if(d>=BODY||free(i,j,k))continue;
      if(d<.12){dx=i%2?1:-1;dz=.2;d=1.02}const g=(BODY-Math.min(d,BODY))||BODY,h=q.h[k],wi=i===h?0:j===h?1:.5,wj=1-wi;any=true;off[i][2*k]-=dx/d*g*wi;off[i][2*k+1]-=dz/d*g*wi;off[j][2*k]+=dx/d*g*wj;off[j][2*k+1]+=dz/d*g*wj}}
  if(!any)return;const W=[.08,.16,.26,.26,.16,.08];
  for(let i=0;i<N;i++){const o=off[i];let m=0;for(const v of o)m=Math.max(m,Math.abs(v));if(m<.01)continue;const a=q.pos[i].map(c=>[c[0],c[1]]);
    for(let k=0;k<n;k++){let x=0,z=0,w=0;for(let s=-3;s<3;s++){const u=clamp(k+s,0,n-1),f=W[s+3];x+=o[2*u]*f;z+=o[2*u+1]*f;w+=f}const f=k<3?k/3:1;a[k][0]+=clamp(x/w,-.6,.6)*f;a[k][1]+=clamp(z/w,-.6,.6)*f}q.pos[i]=a}}
function prep(p){
  const tr=p.trace,sc=tr.scale,dt=tr.dt,frames=tr.frames.length>1?tr.frames:[tr.frames[0],tr.frames[0]],bl=tr.ball.length>1?tr.ball:[tr.ball[0],tr.ball[0]],n=frames.length,N=tr.players.length;
  const q={p,dt,n,N,T:(n-1)*dt,los:tr.los,pl:tr.players,num:numbers(tr.players,p),still:p.id==="presnap",scene:tr.scene||"",ret:p.down===0&&!tr.players.some(x=>x.g==="Q")};
  q.pos=[...Array(N)].map((_,i)=>frames.map(f=>[-(f[2*i+1]/sc-FW/2),-f[2*i]/sc]));
  calm(q,bl.map(b=>[-(b[1]/sc-FW/2),-b[0]/sc]));
  q.b=bl.map(b=>[-(b[1]/sc-FW/2),-b[0]/sc,b[2]/sc]);
  /* motion d'avant-snap : positions avant t = 0 (dans l'action), ou jouée en boucle quand on regarde l'alignement */
  const row=(f,i)=>[-(f[2*i+1]/sc-FW/2),-f[2*i]/sc],pre=q.still?(tr.frames.length>2?tr.frames:null):tr.pre;
  if(pre){q.pdt=q.still?dt:tr.pre_dt||.3;q.pT=(pre.length-1)*q.pdt;q.pre=[...Array(N)].map((_,i)=>pre.map(f=>row(f,i)));q.pd=q.pre.map(a=>{let s=0;return a.map((c,k)=>{if(k)s+=Math.hypot(c[0]-a[k-1][0],c[1]-a[k-1][1]);return s})})}
  const mk=(...k)=>(tr.marks||[]).find(m=>k.includes(m.type)),who=m=>m&&m.player!=null?tr.players.findIndex(x=>x.i===m.player):-1;
  q.th=mk("throw");q.jab=mk("jab");q.ho=mk("handoff");q.pit=mk("pitch");const tossed=t=>!!q.pit&&!!q.ho&&t>=q.pit.t-1e-6&&t<q.ho.t-1e-6;          // toss : personne ne tient le ballon pendant qu'il vole
  q.sk=mk("sack");q.scr=mk("scramble");q.got=mk("catch","interception","fair_catch","recovery");q.dead=mk("incomplete","breakup","drop");
  const e=mk("tackle")||(tr.marks||[]).filter(m=>m.type==="end").pop();q.end=q.sk?q.sk.t:e?Math.min(e.t,q.T):q.T;q.how=q.sk||mk("tackle")?"tackled":e&&e.how||"";
  /* ballon perdu : il jaillit et rebondit (hops : instant, x, z, hauteur du sommet), quelqu'un se couche dessus ou le ramasse et repart. L'action finit avec le retour */
  const fm=mk("fumble"),fr=mk("fumble_recovery");q.fum=null;
  if(fm&&fr){const pile=mk("pile"),pu=mk("pile_up"),tk=mk("tackle"),ix=v=>tr.players.findIndex(x=>x.i===v);const own=who(fm)>=0&&who(fr)>=0&&tr.players[who(fm)].t===tr.players[who(fr)].t;q.fum={own,t:fm.t,who:who(fm),by:fm.by==null?-1:ix(fm.by),rec:fr.t,rb:who(fr),pile:!!pile,sack:!!q.sk,tk:tk?who(tk):-1,div:(tr.marks||[]).filter(m=>m.type==="loose_dive").map(who).filter(i=>i>=0),hops:fm.hops.map(h=>[h[0],-(h[2]-FW/2),-h[1],h[3]])};
    /* le tas : tout le monde s'entasse sur celui qui a le ballon, reste au sol (suspense), puis l'arbitre désigne l'équipe qui l'a et on se relève à `open` */
    if(pile&&pu){q.fum.heap=pu.players.map((id,k)=>({i:ix(id),at:pu.at[k]})).filter(h=>h.i>=0&&h.i!==q.fum.who&&h.i!==q.fum.by&&h.i!==q.fum.rb);q.fum.open=pile.t;q.fum.t1=pu.t}
    q.sk=null;q.end=pile?(q.fum.open!=null?pile.t:fr.t+.3):e?Math.min(e.t,q.T):q.T;q.how=pile||tk?"tackled":"touchdown"}
  const F0=q.fum;q.loose=t=>!!F0&&t>=F0.t-1e-6&&t<F0.rec-1e-6;
  if(p.hl==="td")q.how="touchdown";
  /* coups de pied et scènes : frappe, ballon tenu au sol, contre, genou, mouchoir */
  q.kick=mk("kick");q.kk=who(q.kick);q.hold=who(mk("hold"));q.kn=mk("kneel");q.knee=who(q.kn);q.blk=mk("block");q.flag=mk("flag");q.contact=mk("contact");q.place=q.scene==="kick";{const f=mk("foul");q.fl=f?{t:f.t,p:who(f),on:tr.players.findIndex(x=>x.i===f.on),k:f.foul}:null;if(q.fl&&q.fl.p<0)q.fl=null}q.good=mk("good","no_good");
  /* le botteur : pied qui frappe (celui du côté opposé à sa course d'élan), appui à côté du ballon, et point exact de la frappe. F : sens de l'attaque du coup de pied */
  if(q.kick&&q.kk>=0){const k=clamp(Math.round(q.kick.t/dt),0,n-1),a=q.pos[q.kk],F=q.kF=q.ret?1:-1,R=-F;q.kt=q.place?"place":q.kick.t<.05?"ko":"punt";
    const b=q.kt==="ko"?[q.b[0][0],-q.los]:q.kt==="place"?q.b[k]:a[k];q.leg=q.kt==="place"&&(a[0][0]-b[0])*R>0?-1:1;
    q.plant=q.kt==="punt"?[b[0],b[1]]:[b[0]-R*q.leg*.13,b[1]-F*.24];q.strike=q.kt==="ko"?[b[0],.27,b[1]]:q.kt==="punt"?[b[0]+R*.11,.50,b[1]+F*.52]:null}
  /* punt que personne n'attrape : il rebondit (hops), un couvreur l'arrête parfois devant l'en-but */
  const bn=mk("bounce"),dw=mk("downed");q.bnc=bn?{t:bn.t,hops:bn.hops.map(h=>[h[0],-(h[2]-FW/2),-h[1],h[3]]),by:who(dw),at:dw?dw.t:1e9}:null;
  if(q.place||q.scene==="punt"){q.end=q.good?q.good.t:q.blk&&!mk("recovery")?q.blk.t:q.T;q.fgr=!!(q.place&&q.blk&&mk("recovery"));if(q.blk&&mk("recovery"))q.how=mk("touchdown")?"touchdown":"tackled"}
  /* porteur du ballon à chaque image : celui qui est sur le ballon, sauf pendant une passe ou un coup de pied */
  const t0=q.th?q.th.t:q.ret?-1:q.place?-1:q.scene==="punt"?q.kick.t:1e9,t1=q.got&&(!q.place||q.fgr)?q.got.t:1e9;
  q.h=q.b.map((b,k)=>{const t=k*dt;if(t>=t0-1e-6&&t<t1-1e-6||q.loose(t)||tossed(t))return -1;let w=-1,d=.45;for(let i=0;i<N;i++){const c=q.pos[i][k],x=Math.hypot(c[0]-b[0],c[1]-b[1]);if(x<d){d=x;w=i}}return b[2]<.6?-1:w});
  for(let k=1;k<n;k++)if(q.h[k]<0&&q.h[k-1]>=0&&!(q.th&&k*dt>=q.th.t-1e-6)&&!q.loose(k*dt)&&!tossed(k*dt)&&q.b[k][2]>.6)q.h[k]=q.h[k-1];
  /* celui qui vient d'attraper (ou de recevoir la remise) garde le ballon tant qu'il est dessus, même si un adversaire est collé à lui */
  for(const m of[q.ho,q.place&&!q.fgr?null:q.got,F0?fr:null]){const w=who(m);if(w<0)continue;const k0=Math.ceil(m.t/dt-1e-6);for(let k=k0;k<n;k++){const c=q.pos[w][k],b=q.b[k];if((m===q.ho||k>k0+1)&&Math.hypot(c[0]-b[0],c[1]-b[1])>.95)break;if(q.h[k]>=0||k<=k0+1)q.h[k]=w}}
  q.holder=t=>q.h[clamp(Math.floor(t/dt+1e-6),0,n-1)];
  q.qb=tr.players.findIndex(x=>x.g==="Q");q.ce=tr.players.findIndex(x=>x.g==="O"&&x.l==="C");q.ls=tr.players.findIndex(x=>x.l==="LS");
  q.passer=q.th?q.h[Math.max(0,Math.round(q.th.t/dt)-1)]:-1;if(q.th&&q.passer<0)q.passer=q.qb;
  q.last=q.holder(q.T);
  q.final=q.how==="tackled"||q.how==="slide"?(q.last>=0?q.last:q.sk?q.qb:-1):-1;
  q.tk=q.how==="tackled"?(F0?F0.tk:q.sk?who(q.sk):p.tk?tr.players.findIndex(x=>x.i===p.tk):-1):-1;
  if(q.final>=0&&q.how==="tackled"&&q.tk<0){let d=3.2;for(let i=0;i<N;i++)if(q.pl[i].t!==q.pl[q.final].t){const a=q.pos[i][n-1],b=q.pos[q.final][n-1],x=Math.hypot(a[0]-b[0],a[1]-b[1]);if(x<d){d=x;q.tk=i}}}
  q.miss=(tr.marks||[]).filter(m=>m.type==="missed_tackle").map(m=>({t:m.t,p:who(m)}));q.jukes=(tr.marks||[]).filter(m=>m.type==="juke").map(m=>({t:m.t,p:who(m)}));
  /* le contact : comment il est pris (hit, wrap, side, legs, back), les yards qu'il gagne avec quelqu'un sur le dos, et ceux qui viennent finir */
  {const m=q.contact,ix=v=>tr.players.findIndex(x=>x.i===v);q.ct=m&&m.how&&!q.sk&&!F0&&q.final>=0&&q.tk>=0&&who(m)===q.tk?{t:m.t,how:m.how,push:m.push||0,help:(m.help||[]).map(ix).filter(i=>i>=0),by:m.pusher==null?-1:ix(m.pusher)}:null;
    if(q.ct)q.ct.back=q.ct.how==="hit"||q.ct.how==="wrap"&&q.ct.push<.4}
  /* mains levées : celui qui attrape, ou les deux qui se disputent un ballon perdu */
  q.reach=[];const land=q.got||q.dead;
  if(land){const k=clamp(Math.round(land.t/dt),0,n-1),w=q.got?who(q.got):-1;if(w>=0)q.reach.push(w);else if(q.dead)for(const t of["O","D"]){let b=-1,d=2.3;for(let i=0;i<N;i++)if(q.pl[i].t===t){const x=Math.hypot(q.pos[i][k][0]-q.b[k][0],q.pos[i][k][1]-q.b[k][1]);if(x<d){d=x;b=i}}if(b>=0)q.reach.push(b)}}
  q.landT=land?land.t:q.bnc?q.bnc.t:q.good?q.T:0;
  q.six=p.hl==="td"&&(!!p.six||p.result==="interception"||p.result==="fumble");q.cheer=q.six?"D":p.hl==="td"||p.hl==="big"?"O":p.hl==="sack"||p.hl==="turnover"?"D":"";
  acting(q,tr,who,mk,land);
  if(q.pre)q.pre.forEach((a,i)=>{const e=a[a.length-1],b=q.pos[i][0];if(Math.hypot(e[0]-b[0],e[1]-b[1])<2.5)a[a.length-1]=[b[0],b[1]]});                     // la motion finit exactement là où l'action commence
  spread(q,(i,j,k)=>{const t=k*dt;return F0&&t>F0.t-.3&&t<F0.rec+1.3&&[i,j].some(a=>a===F0.rb||a===F0.who||a===F0.by||F0.div.includes(a))||t<.35&&(i===q.qb||j===q.qb)||i===q.hold||j===q.hold||q.mesh&&Math.abs(t-q.mesh.t)<.6&&(i===q.mesh.qb||j===q.mesh.qb)||t>q.end-.4&&(i===q.final||j===q.final||i===q.last||j===q.last)});
  q.vel=q.pos.map(a=>a.map((_,k)=>{const u=Math.max(0,k-1),v=Math.min(n-1,k+1),d=(v-u)*dt||1;return[(a[v][0]-a[u][0])/d,(a[v][1]-a[u][1])/d]}));
  q.dist=q.pos.map(a=>{let s=0;return a.map((c,k)=>{if(k)s+=Math.hypot(c[0]-a[k-1][0],c[1]-a[k-1][1]);return s})});
  RMOV.plan(q,tr,i=>i===q.final||i===q.tk||i===q.last||i===q.star||!!q.ct&&(q.ct.by===i||q.ct.help.includes(i))||!!F0||!!q.fl&&(q.fl.p===i||q.fl.on===i));RMOV.moves(q);
  /* techniques de la course : le hinge (pas intérieur, puis les hanches s'ouvrent), le wrong arm (l'épaule extérieure passe sous le kick-out), le défenseur que le quarterback lit */
  q.hinge={};q.rip={};for(const m of tr.marks||[]){const i=who(m);if(i<0)continue;if(m.type==="hinge")q.hinge[i]={t:m.t,s:-m.side,end:m.until};if(m.type==="wrong_arm")q.rip[i]={t:m.t,s:-m.side}}
  {const m=mk("read")||mk("key"),i=who(m);q.read=i<0?null:{i,t1:m.type==="key"?m.t+.3:(q.ho||mk("fake")||{t:1.1}).t+.35}}
  q.head=[];q.back=[];q.eng=[];
  const slew=1-Math.exp(-dt*6.2),turn=8.6*dt;                      // un joueur se tourne vite, jamais d'un coup
  for(let i=0;i<N;i++){const O=q.pl[i].t==="O",g=q.pl[i].g,HH=[],B=[],E=[];let h=O?PI:0;
    for(let k=0;k<n;k++){const t=k*dt,v=q.vel[i][k],s=Math.hypot(v[0],v[1]),me=q.pos[i][k],hold=q.h[k],vd=Math.atan2(v[0],v[1]);
      let near=-1,nd=1.45;if(i!==hold&&t>.15)for(let j=0;j<N;j++)if(q.pl[j].t!==q.pl[i].t&&j!==hold){const c=q.pos[j][k],d=Math.hypot(c[0]-me[0],c[1]-me[1]);if(d<nd){nd=d;near=j}}
      const mate=i===hold?-1:RMOV.mate(q,i,k);if(mate>=0&&mate!==hold)near=mate;
      const run=q.ret||q.place||q.scene==="punt"||q.scr&&t>=q.scr.t||q.ho&&t>q.ho.t||q.got&&t>=q.got.t||F0&&t>=F0.t;
      const block=near>=0&&(mate>=0||g==="O"||q.pl[near].g==="O"||run);
      const foc=hold>=0?q.pos[hold][k]:q.b[k],toBall=Math.atan2(foc[0]-me[0],foc[1]-me[1]);let want=s>.7?vd:h,back=0;
      if(i===q.kk||i===q.hold)want=i===q.hold?(t<.34?-PI/2-.85:-PI/2):t<q.kick.t+.6||q.place?(q.ret?0:PI):s>.7?vd:h;
      else if(block){const o=q.pos[near][k];want=Math.atan2(o[0]-me[0],o[1]-me[1]);back=Math.cos(want-vd)<0?1:0;if(mate<0&&s>4.4&&Math.cos(want-vd)<.3){want=vd;back=0}}
      else if(g==="O"&&!run){want=PI;back=v[1]>0?1:0}
      else if(i===q.qb&&hold===i&&!run){want=PI;back=v[1]>.3?1:0}
      else if(!O&&i!==hold){const away=Math.cos(vd-toBall)<-.2,live=!q.th||t<q.th.t;if(s<1||away&&live&&!q.ret&&s<5.6){want=toBall;back=s>=.7&&away?1:0}}
      else if(O&&s<.7)want=t<.2?PI:toBall;
      if(q.th&&q.reach.includes(i)&&t>q.th.t&&t>q.landT-.55&&t<q.landT+.02&&s<4.6){const f=q.b[clamp(Math.round((q.landT-.25)/dt),0,n-1)],e=q.pos[q.passer>=0?q.passer:q.qb>=0?q.qb:i][clamp(Math.round(q.th.t/dt),0,n-1)];want=Math.atan2((f[0]+e[0])/2-me[0],(f[1]+e[1])/2-me[1]);back=s>.7&&Math.cos(want-vd)<0?1:0}
      const hg=q.hinge[i];if(hg&&mate<0&&t<hg.end+.25){want=Math.atan2(t<hg.t+.28?-.35*hg.s:hg.s,-.55);back=t<hg.t+.28?0:1}
      if(q.toss&&i===q.qb&&t>q.toss.t-.3&&t<q.toss.got+.1)want=q.toss.face;
      if(q.mesh&&i===q.qb&&t>q.mesh.t-.55&&t<q.mesh.t+.12){want=q.mesh.face;back=s>.5&&Math.cos(want-vd)<0?1:0}
      if(k){let d=(want-h)%(2*PI);if(d>PI)d-=2*PI;if(d<-PI)d+=2*PI;h+=clamp(d*slew,-turn,turn)}else if(i===q.kk||i===q.hold)h=want;           // avant le snap, chacun fait face à l'adversaire, même s'il part dans l'autre sens
      HH.push(h);B.push(back);E.push(block&&s<5.2?1:0)}
    q.head.push(HH);q.back.push(B);q.eng.push(E)}
  return q}
/* ---------- gestes ajoutés à la trace : plongeon, main tendue, ballon claqué, crochet, fête ----------
   Rien ici ne change le résultat : on choisit la pose qui va avec ce que la trace raconte déjà. */
const hash=s=>{let h=7;for(const c of String(s))h=(h*31+c.charCodeAt(0))>>>0;return h};
/* quelques réceptions par match sortent de l'ordinaire, quand la situation s'y prête : plongeon juste avant d'être plaqué, orteils le long de la touche, ballon arraché au-dessus
   du défenseur, une main. La fin de la trajectoire est ajustée à la hauteur de la main ; le résultat ne change pas. */
const SPEC={dive:.62,toe:1.75,moss:2.75,one:2.55};
function spectacular(q,p,i,k,gap){if(i<0||p.replay&&!p.spec)return null;const y=p.yards||0,h=hash(p.id+"|"+q.pl[i].i),n=q.n,after=q.end-q.landT,x=Math.abs(q.pos[i][k][0]),v=Math.hypot(q.pos[i][k][0]-q.pos[i][Math.max(0,k-2)][0],q.pos[i][k][1]-q.pos[i][Math.max(0,k-2)][1])/(2*q.dt);
  let near=9;for(let j=0;j<q.N;j++)if(q.pl[j].t!==q.pl[i].t)near=Math.min(near,gap(i,j,k));
  const kind=p.replay?p.spec:q.how==="out_of_bounds"&&x>FW/2-3.2&&after<.75?"toe":(q.how==="tackled"||q.how==="touchdown")&&after<.6&&v>2.4&&y>=5&&h%3===0?"dive":near<1.35&&y>=9&&h%2===0?"moss":y>=14&&h%6===1?"one":"";
  if(!kind)return null;const zt=SPEC[kind],k0=Math.round(q.th.t/q.dt),z=q.b[k][2];const a=q.pos[i][k],b=q.pos[i][Math.max(0,k-2)],L=Math.hypot(a[0]-b[0],a[1]-b[1])||1,F=kind==="dive"?1.25/L:0;if(F)q.reach=q.reach.filter(x=>x!==i);
  for(let j=k0;j<=k;j++){const u=(j-k0)/Math.max(1,k-k0);q.b[j]=[q.b[j][0]+(a[0]-b[0])*F*u*u*u,q.b[j][1]+(a[1]-b[1])*F*u*u*u,q.b[j][2]+(zt-z)*u*u*u]}
  p.spec=kind;return{k:kind,i,side:Math.sign(q.pos[i][k][0])||1}}
/* passe ratée : qui l'a touchée, où elle repart, et sa vie jusqu'à l'arrêt (hops : instant, x, z, hauteur du sommet, comme un ballon perdu). Une passe défendue est claquée loin
   du groupe, une passe lâchée saute des mains, une passe trop longue continue sur sa lancée. Le résultat ne change pas. */
function loose(q,k,z,who){
  q.cont=[];const c=q.b[k],near=[];for(let i=0;i<q.N;i++)if(q.pl[i].t==="D"&&i!==q.swat&&!q.reach.includes(i)){const d=Math.hypot(q.pos[i][k][0]-c[0],q.pos[i][k][1]-c[1]);if(d<2.6)near.push([d,i])}
  near.sort((a,b)=>a[0]-b[0]);q.cont=near.slice(0,1).map(x=>x[1]);                          // celui qui arrive en second passe un bras, il ne regarde pas
  if(!q.dead||q.fum||q.six)return;
  const k0=clamp(Math.round(q.th.t/q.dt),0,q.n-1),a=q.b[k0],L=Math.hypot(c[0]-a[0],c[1]-a[1])||1,f=[(c[0]-a[0])/L,(c[1]-a[1])/L],h=hash(q.p.id+"|loose"),kind=q.dead.type;
  const w=who(q.dead),tx=kind==="breakup"?q.swat:kind==="drop"?(w>=0?w:q.reach.find(i=>q.pl[i].t==="O")):-1;q.touch=tx===undefined?-1:tx;q.drop=kind==="drop"?q.touch:-1;
  let sd=h%2?1:-1;if(kind==="breakup"&&q.touch>=0){const r=q.reach.find(i=>q.pl[i].t==="O"),o=r===undefined?q.pos[q.touch][k]:q.pos[r][k],x=(o[0]-c[0])*-f[1]+(o[1]-c[1])*f[0];if(Math.abs(x)>.15)sd=x>0?-1:1}
  const u=kind==="breakup"?[-f[1]*sd*.85+f[0]*.35,f[0]*sd*.85+f[1]*.35]:kind==="drop"?[f[0]*.5-f[1]*sd*.5,f[1]*.5+f[0]*sd*.5]:f,g=kind==="breakup"?[2.6,1.1,.5,.25]:kind==="drop"?[.9,.6,.35,.2]:[2.2,1.3,.7,.3],
    ap=kind==="breakup"?[.35,.42,.16,.05]:kind==="drop"?[.62,.30,.12,.04]:[.05,.45,.18,.05],dur=kind==="incomplete"?[.38,.42,.28,.2]:kind==="drop"?[.62,.36,.24,.18]:[.55,.42,.28,.2];
  let t=q.landT,x=c[0],y=c[1];const H=[[t,x,y,ap[0]]];g.forEach((d,i)=>{const b=((h>>(i*3))%7-3)*.16*(i?1:0),ux=u[0]-u[1]*b,uy=u[1]+u[0]*b;t+=dur[i];x+=ux*d;y+=uy*d;H.push([t,x,y,i<3?ap[i+1]:0])});
  q.inc={t:q.landT,hops:H,z:clamp(z,1.1,2.5)}}
function acting(q,tr,who,mk,land){
  const n=q.n,dt=q.dt,N=q.N,p=q.p,gap=(i,j,k)=>Math.hypot(q.pos[i][k][0]-q.pos[j][k][0],q.pos[i][k][1]-q.pos[j][k][1]);
  const hm=q.ho||mk("fake"),hb=who(hm);q.toss=q.pit&&q.ho&&q.qb>=0&&who(q.ho)>=0?{t:q.pit.t,got:q.ho.t,qb:q.qb,rb:who(q.ho)}:null;
  if(q.toss){const k=clamp(Math.round(q.toss.got/dt),0,n-1),a=q.pos[q.qb][clamp(Math.round(q.toss.t/dt),0,n-1)],b=q.pos[q.toss.rb][k];q.toss.face=Math.atan2(b[0]-a[0],b[1]-a[1])}
  q.mesh=!q.pit&&hm&&hb>=0&&hb!==q.qb&&q.qb>=0?{t:hm.t,qb:q.qb,rb:hb,real:!!q.ho}:null;
  if(q.mesh){const k=clamp(Math.round(hm.t/dt),0,n-1),a=q.pos[q.qb][k],b=q.pos[hb][k],b1=q.pos[hb][Math.min(n-1,k+3)],vx=b1[0]-b[0],vz=b1[1]-b[1];q.mesh.side=vz*(a[0]-b[0])-vx*(a[1]-b[1])>0?1:-1;
    {const j=clamp(k,0,n-1),A=q.pos[q.qb][j],B=q.pos[hb][j],dx=A[0]-B[0],dz=A[1]-B[1],d=Math.hypot(dx,dz)||1;q.mesh.dir=[dx/d,dz/d];q.mesh.gap=clamp(d-.78,0,2.2);q.mesh.face=Math.atan2(-dx,-dz);
      if(mk("read")&&q.read&&q.pos[q.read.i]){const e=q.pos[q.read.i][j],w=Math.atan2(e[0]-A[0],e[1]-A[1]);let g=(w-q.mesh.face)%(2*PI);if(g>PI)g-=2*PI;if(g<-PI)g+=2*PI;q.mesh.face+=g*.55}          // option : la poitrine entre le back et le défenseur lu, il tend le ballon sans le quitter des yeux
      const vl=Math.hypot(vx,vz)||1,nx=vz/vl,nz=-vx/vl,c=dx*nx+dz*nz,g=Math.max(0,.78-Math.abs(c))*(Math.abs(c)>.12?Math.sign(c):q.mesh.side);q.mesh.off=[nx*g,nz*g]}}                        // le QB s'écarte pour laisser passer le back à côté de lui, pas à travers
                  // de quel côté du back est le QB (1 : son bras gauche)
  q.dive=q.swat=q.star=-1;q.hop=0;q.duck=0;q.moves=[];q.mob=[];
  if(land&&q.th){const k=clamp(Math.round(land.t/dt),0,n-1),z=q.b[k][2];
    /* ballon haut : il saute ; ballon trop loin devant lui : il plonge */
    if(q.reach.length&&z>2.2)q.hop=clamp((z-2)*.55,.12,.7);
    q.spec=q.got&&q.got.type==="catch"&&!q.scene?spectacular(q,p,who(q.got),k,gap):null;if(q.spec)q.hop=0;
    if(q.dead&&q.dead.type==="incomplete"){let b=-1,d=4.2;for(let i=0;i<N;i++)if(q.pl[i].t==="O"&&q.pl[i].g!=="O"&&i!==q.qb){const x=Math.hypot(q.pos[i][k][0]-q.b[k][0],q.pos[i][k][1]-q.b[k][1]);if(x<d){d=x;b=i}}if(b>=0&&d>1.1){if(z<1.5||d>2.4){q.dive=b;q.reach=q.reach.filter(i=>i!==b)}else if(!q.reach.includes(b))q.reach.push(b)}}
    const u=q.dead&&q.dead.type==="breakup"?who(q.dead):-1;if(u>=0){q.swat=u;q.swatA=clamp(z*1.05+.35,1.2,2.75);q.reach=q.reach.filter(i=>i!==u)}
    q.reachA=clamp(.95+z*.72,2.0,2.7);                                                        // les mains montent à la hauteur du ballon
    loose(q,k,z,who)}
  /* crochet en un contre un (moteur) : il change d'appuis, le défenseur passe dans le vide */
  q.jukes.forEach(m=>{if(m.p<0)return;const k=clamp(Math.round(m.t/dt),1,n-2),P=q.pos[m.p],a=[P[k][0]-P[k-1][0],P[k][1]-P[k-1][1]],e=Math.min(n-1,k+3),b=[P[e][0]-P[k][0],P[e][1]-P[k][1]];q.moves.push({t:m.t,p:m.p,how:"juke",spin:false,side:a[1]*b[0]-a[0]*b[1]>0?-1:1,cut:1,big:1})});
  /* plaquage manqué : le porteur le repousse de la main, ou fait un tour sur lui-même */
  q.miss.forEach((m,j)=>{const k=clamp(Math.round(m.t/dt),0,n-1),c=q.h[k];if(c<0||c===m.p||m.p<0)return;const dx=q.pos[m.p][k][0]-q.pos[c][k][0],dz=q.pos[m.p][k][1]-q.pos[c][k][1],v=[q.pos[c][Math.min(n-1,k+2)][0]-q.pos[c][Math.max(0,k-2)][0],q.pos[c][Math.min(n-1,k+2)][1]-q.pos[c][Math.max(0,k-2)][1]];
    const h=hash(m.p+"|"+p.id)+j,vl=Math.hypot(v[0],v[1])||1,fr=(v[0]*dx+v[1]*dz)/vl/(Math.hypot(dx,dz)||1),fast=vl/(4*dt)>5.5;
    /* de face : il baisse l'épaule et le renverse, ou saute par-dessus s'il plonge ; de côté : main tendue ou tour sur lui-même */
    const how=RMOV.beat(q.pl[c].s,fr,fast,h);m.how=how;
    q.moves.push({t:m.t,p:c,how,spin:how==="spin",side:v[1]*dx-v[0]*dz>0?1:-1})});
  /* main tendue avec le ballon : plongeon dans l'en-but sous pression, ou bras allongé quand le premier essai se joue à un yard */
  if(q.how==="touchdown"&&q.last>=0&&!q.ret){let d=9;for(let i=0;i<N;i++)if(q.pl[i].t!==q.pl[q.last].t)d=Math.min(d,gap(i,q.last,n-1));q.duck=d<2.4?1:0}
  q.stretch=q.final>=0&&!q.sk&&q.how==="tackled"&&p.down>0&&p.dist>0&&Math.abs((p.yards||0)-p.dist)<=1;
  /* la fête : un homme au centre, son geste, et ceux qui courent vers lui */
  q.star=p.hl==="td"?(q.last>=0?q.last:q.h.reduce((a,x)=>x>=0?x:a,-1)):p.hl==="sack"?q.tk:p.hl==="turnover"&&q.got&&q.got.type==="interception"||p.hl==="turnover"&&q.fum&&!q.fum.pile?q.last:-1;
  if(q.star<0&&p.rec&&p.rec.hit&&p.rec.hit.length&&!q.place){const k=q.pl.findIndex(x=>x.i===p.rec.hit[0].id);if(k>=0&&k!==q.final&&k!==q.last)q.star=k}                       // record battu sans touchdown : son équipe vient le chercher (pas s'il est au sol)
  if(q.star>=0){q.party=hash(q.pl[q.star].i||q.pl[q.star].n)%6;q.mob=q.pl.map((x,i)=>({i,d:gap(i,q.star,n-1)})).filter(x=>x.i!==q.star&&q.pl[x.i].t===q.pl[q.star].t&&x.d<26).sort((a,b)=>a.d-b.d).slice(0,6).map((x,j,l)=>({i:x.i,a:PI+(l.length>1?j/(l.length-1)-.5:0)*3.5,d:x.d}))}}
const at=(len,t,dt)=>{const f=clamp(t/dt,0,len-1),k=Math.max(0,Math.min(len-2,Math.floor(f)));return[k,f-k]};
function posAt(a,t,dt){const[k,u]=at(a.length,t,dt),g=i=>a[clamp(i,0,a.length-1)],p0=g(k-1),p1=g(k),p2=g(k+1),p3=g(k+2);
  const c=j=>.5*(2*p1[j]+(p2[j]-p0[j])*u+(2*p0[j]-5*p1[j]+4*p2[j]-p3[j])*u*u+(3*p1[j]-p0[j]-3*p2[j]+p3[j])*u*u*u);return[c(0),c(1)]}

/* ---------- scène ---------- */
let ring,eye,posts=[],S,St,ch,gang=[],band=null,bandKey="",mates=null,crew=[],coaches=[],bench=null,dressed="",flagO,tee;
/* qualité : baisse toute seule d'un cran quand l'image ne suit pas (moins de 34 images par seconde), jamais l'inverse ; choix à la main dans la pause du match */
const QUAL=[{n:"High",pr:1.75,sh:2048},{n:"Medium",pr:1.25,sh:1024},{n:"Low",pr:1,sh:1024},{n:"Very low",pr:.75,sh:0}];
const G={level:0,auto:true,fps:0,n:0,sum:0,last:0,skip:60};
try{const v=localStorage.getItem("r3dQuality");if(v){G.auto=v[0]==="a";G.level=clamp(+v.slice(1)||0,0,QUAL.length-1)}}catch(e){}
function applyQuality(){if(!R)return;const q=QUAL[G.level];people();R.setPixelRatio(Math.min(devicePixelRatio||1,q.pr));W=0;if(sun){sun.castShadow=q.sh>0;if(q.sh&&sun.shadow.mapSize.x!==q.sh){sun.shadow.mapSize.set(q.sh,q.sh);if(sun.shadow.map){sun.shadow.map.dispose();sun.shadow.map=null}}}G.n=G.sum=0;G.skip=30}
/* le public animé : coupé par le joueur, ou en qualité très basse */
const people=()=>{if(St&&St.people)St.people(api.people!==false&&G.level<QUAL.length-1)};api.setPeople=v=>{api.people=!!v;people()};
function setQuality(level,auto){G.level=clamp(level,0,QUAL.length-1);G.auto=auto;try{localStorage.setItem("r3dQuality",(auto?"a":"m")+G.level)}catch(e){}applyQuality()}
/* appelé une fois par image dessinée : durée réelle entre deux images, pauses et onglet caché exclus */
function meter(){const n=performance.now(),d=n-G.last;G.last=n;if(d>250||d<=0)return;if(G.skip>0){G.skip--;return}G.sum+=d;if(++G.n<90)return;G.fps=Math.round(1000*G.n/G.sum);if(G.auto&&G.fps<34&&G.level<QUAL.length-1)setQuality(G.level+1,true);G.n=G.sum=0}
api.quality={names:QUAL.map(q=>q.n),get level(){return G.level},get auto(){return G.auto},get fps(){return G.fps},set:k=>k==="auto"?setQuality(0,true):setQuality(+k,false)};
function build(){
  canvas=document.createElement("canvas");canvas.style.cssText="width:100%;height:100%;display:block;touch-action:pan-y;cursor:grab";
  R=new T.WebGLRenderer({canvas,antialias:true});R.shadowMap.enabled=true;R.shadowMap.type=T.PCFSoftShadowMap;R.outputEncoding=T.sRGBEncoding;
  R.toneMapping=T.ACESFilmicToneMapping;R.toneMappingExposure=1.12;
  scene=new T.Scene();camera=new T.PerspectiveCamera(42,2,.1,900);St=S.world(scene);({ends,losL,fdL,sun,posts}=St);applyQuality();ch=S.chains(scene);
  const pr=[];for(let i=0;i<=14;i++){const a=i/14*PI;pr.push(new T.Vector2(Math.sin(a)**1.35*.16,-Math.cos(a)*.27))}
  ball=new T.Group();const bm=new T.Mesh(new T.LatheGeometry(pr,14),new T.MeshPhongMaterial({color:0x9a4a22,shininess:40}));bm.castShadow=true;ball.add(bm);for(const y of[-.145,.145]){const r=new T.Mesh(new T.TorusGeometry(.133,.013,6,18),new T.MeshBasicMaterial({color:0xffffff}));r.rotation.x=PI/2;r.position.y=y;ball.add(r)}scene.add(ball);
  tee=new T.Mesh(new T.CylinderGeometry(.07,.17,.10,14),new T.MeshLambertMaterial({color:0xff7a1a}));tee.position.y=.05;tee.castShadow=true;tee.visible=false;scene.add(tee);
  flagO=new T.Mesh(new T.SphereGeometry(.2,8,6),new T.MeshLambertMaterial({color:0xffd80a,emissive:0x6a5600}));flagO.scale.set(1,.45,1.5);flagO.castShadow=true;flagO.visible=false;scene.add(flagO);
  trail=new T.Mesh(new T.BufferGeometry(),new T.MeshBasicMaterial({color:0xffe14d,transparent:true,opacity:.55,side:T.DoubleSide,depthWrite:false}));trail.geometry.setAttribute("position",new T.BufferAttribute(new Float32Array(26*6),3));{const ix=[];for(let i=0;i<25;i++)ix.push(2*i,2*i+1,2*i+2,2*i+1,2*i+3,2*i+2);trail.geometry.setIndex(ix)}trail.frustumCulled=false;scene.add(trail);
  ring=new T.Mesh(new T.RingGeometry(.62,.80,36),new T.MeshBasicMaterial({color:0xffe14d,transparent:true,depthWrite:false}));ring.rotation.x=-PI/2;ring.visible=false;scene.add(ring);eye=new T.Mesh(new T.RingGeometry(.62,.78,36),new T.MeshBasicMaterial({color:0x4fd8ff,transparent:true,depthWrite:false}));eye.rotation.x=-PI/2;eye.visible=false;scene.add(eye);
  const sh=new T.Shape();for(let k=0;k<10;k++){const a=k*PI/5,r=k%2?.12:.28;sh[k?"lineTo":"moveTo"](Math.sin(a)*r,Math.cos(a)*r)}const sg=new T.ShapeGeometry(sh);pop=new T.Group();for(let i=0;i<12;i++)pop.add(new T.Mesh(sg,new T.MeshBasicMaterial({color:i%2?0xffe14d:0xffffff,side:T.DoubleSide,transparent:true})));scene.add(pop);
  canvas.addEventListener("webglcontextlost",e=>{e.preventDefault();api.ok=false});
  const pts=new Map();let pinch=0;
  canvas.onpointerdown=e=>{canvas.setPointerCapture(e.pointerId);pts.set(e.pointerId,[e.clientX,e.clientY])};
  canvas.onpointermove=e=>{const p=pts.get(e.pointerId);if(!p)return;if(pts.size===1){api.yaw-=(e.clientX-p[0])*.006;api.pitch=clamp(api.pitch-(e.clientY-p[1])*.004,-1.2,1.2)}pts.set(e.pointerId,[e.clientX,e.clientY]);if(pts.size===2){const[a,b]=[...pts.values()],d=Math.hypot(a[0]-b[0],a[1]-b[1]);if(pinch)api.zoom=clamp(api.zoom*pinch/d,.35,2.2);pinch=d}};
  canvas.onpointerup=canvas.onpointercancel=e=>{pts.delete(e.pointerId);pinch=0};
  canvas.addEventListener("wheel",e=>{if(!e.ctrlKey&&!e.shiftKey)return;e.preventDefault();api.zoom=clamp(api.zoom*Math.exp((e.deltaY||e.deltaX)*.002),.35,2.2)},{passive:false});      // molette seule : la page défile
}
/* arbitres, coachs et bancs : refaits seulement quand l'équipe à domicile ou les maillots changent */
function dress(p,kitO,kitD){
  St.mood(api.mood||"dusk");St.weather(api.wx);
  const home=api.home||p.defense,away=api.away||(home===p.offense?p.defense:p.offense),kit=t=>t===p.offense?kitO:kitD,key=[home,away,kit(home).fill,kit(away).fill,...(api.wall||[])].join("|");
  /* le monde est vu par l'attaque : à chaque changement de possession (ou de quart) c'est le stade, les bancs et la caméra de côté qui se retournent, pas les équipes */
  const f=(p.offense===home)===(p.q!==2&&p.q!==4)?1:-1;if(key===dressed){if(f!==api.f)ends_(f);return}dressed=key;
  St.dress(home,kit(home),away,kit(away),api.wall||[]);for(const o of[...crew,...coaches,...gang])scene.remove(o.root);if(bench){scene.remove(bench);bench.geometry.dispose()}
  crew=[0,1,2,3,4].map(i=>S.rig({g:"S"},i*3+1,kit(home),i+1,"ref"));coaches=[home,away].map((t,i)=>S.rig({g:"S"},i*4+1,kit(t),i*2+2,"coach"));for(const o of[...crew,...coaches])scene.add(o.root);
  gang=[0,1,2].map(i=>S.rig({g:"S"},i*5+2,{fill:"#ff7a1a",trim:"#f4f4f4",text:"#15161a"},i*7+3,"chain"));for(const o of gang)scene.add(o.root);
  coaches.forEach((c,i)=>{c.side=i?-1:1;c.team=i?away:home});
  const sit=[];[home,away].forEach((t,j)=>{for(let k=0;k<11;k++){const g="WCTLSRDWCOS"[k],o=S.rig({g},(k*17+j*5+7)%89+1,kit(t),k+j*3,k%4===3?"player":"bare"),s=j?-1:1;o.root.position.set(s*(31.2+(k%2)*1.5),0,-50+(k-5)*2.5+(k%3)*.4);o.root.rotation.y=-s*PI/2+(k%3-1)*.35;o.hips.position.y=.62;
    const m=k%5;o.torso.rotation.x=.05;o.aL.u.rotation.set(m===1?-2.8:-.12,0,m===3?.75:.2);o.aL.f.rotation.x=m===1?-.35:m===3?-1.5:-.25;o.aR.u.rotation.set(m===1?-2.8:m===2?-.7:-.12,0,m===3?-.75:-.2);o.aR.f.rotation.x=m===1?-.35:m===2?-1.9:m===3?-1.5:-.25;sit.push(o)}});
  bench=S.bake(sit);bench.castShadow=false;bench.receiveShadow=false;scene.add(bench);ends_(f)}
function ends_(f){api.f=f;look=false;if(St.flip)St.flip(f<0);if(bench){bench.rotation.y=f<0?PI:0;bench.position.z=f<0?-100:0}
  coaches.forEach((c,i)=>{c.side=(i?-1:1)*f;c.root.position.x=c.side*29.4});gang.forEach((r,i)=>r.root.position.x=(-28.7-(i?0:.35))*f)}
const rig=(...a)=>{const id=a[0]&&a[0].i,h=id&&a[2]&&a[2].hats&&a[2].hats[id],l=id&&a[2]&&a[2].look&&a[2].look[id];if(h||l)a[2]={...a[2],hat:h||undefined,me:l};const r=S.rig(...a);scene.add(r.root);return r};
const D={hip:.60,th:.28,sh:.25};

/* le nom de l'équipe à domicile aux deux bouts ; sur terrain neutre (Super Bowl, Pro Bowl) chaque équipe a le sien, peint pour tout le match : le terrain tourne avec `api.f`, pas la peinture */
let painted="";
function dressEnds(){const names=!api.neutral?[api.home,api.home]:api.f>0?[api.home,api.away]:[api.away,api.home],kits=names.map(n=>api.kits[n]||{fill:"#888",text:"#fff"}),key=names.map((n,i)=>[n,kits[i].fill,kits[i].text].join()).join("|");if(key===painted)return;painted=key;
  names.forEach((n,i)=>{const k=kits[i],m=ends[i].material;if(m.map)m.map.dispose();m.map=S.canvasTex(1024,188,(g,w,h)=>{g.fillStyle=k.fill;g.fillRect(0,0,w,h);g.fillStyle=k.text;g.font=`800 140px ${S.FONT}`;g.textAlign="center";g.textBaseline="middle";g.fillText(String(n||"").toUpperCase(),w/2,h/2+8,w*.86)});m.needsUpdate=true})}
function load(p,kitO,kitD){
  const turn=!cur||cur.offense!==p.offense||cur.defense!==p.defense,pool=dead?dead.ag:[];
  if(!dead){rigs.forEach(r=>scene.remove(r.root));look=false}rigs=[];
  cur=p;dress(p,kitO,kitD);Q=p.trace&&p.trace.frames.length?prep(p):null;dressEnds();
  const los=Q?Q.los:p.yard;const kickoff=Q&&(Q.ret||Q.place);losL.visible=!kickoff;tee.visible=!!(Q&&Q.ret&&Q.kick&&Q.kick.t<.05);if(tee.visible)tee.position.set(Q.b[0][0],.05,-los);losL.position.z=-los;fdL.visible=!!(p.dist&&p.down)&&!kickoff;fdL.position.z=-Math.min(100,los+(p.dist||0));
  ball.visible=!!Q;
  /* match en 3D : les figurines déjà en place (temps mort) sont gardées, elles ne réapparaissent pas ailleurs */
  if(Q)rigs=Q.pl.map((x,i)=>{const team=x.t==="O"?p.offense:p.defense,a=pool.find(a=>!a.used&&a.id===x.i&&a.team===team);if(a){a.used=true;const o=a.r.root;Object.assign(a.r,{mq:Q,mt:Q.ret||Q.place?-99:null,mx:o.position.x,mz:o.position.z,my:o.rotation.y});return a.r}return rig(x,Q.num[i],x.t==="O"?kitO:kitD,Q.num[i])});else pop.visible=trail.visible=false;
  if(Q&&dead&&rigs.filter((r,i)=>r.mq===Q&&Math.hypot(r.mx-Q.pos[i][0][0],r.mz-Q.pos[i][0][1])>9).length>3)look=false;                 // trop de monde loin de sa place : coupe franche (fondu) plutôt que des joueurs qui se téléportent
  pool.forEach(a=>{if(!a.used)scene.remove(a.r.root)});if(dead&&(turn||Q&&Q.ret))look=false;dead=null;if(band)band.show(0,false)}

/* ---------- pose ---------- */
const STANCE={O:[1.05,.62,1],D:[1.15,.66,1],L:[.5,.80,0],T:[.95,.66,1],W:[.25,.93,0],R:[.45,.84,0],Q:[.2,.93,2],C:[.4,.86,0],S:[.3,.92,0]};
/* balancier de la jambe : [temps autour de la frappe, cuisse, genou] ; la frappe est à 0 */
const KICK=[[-.36,.10,.5],[-.15,.85,1.55],[-.06,.18,1.25],[0,-.32,.22],[.12,-1.25,.05],[.28,-1.55,.10],[.55,-.85,.35],[.95,0,.2]],PUNT=[[-.36,.10,.5],[-.17,.75,1.35],[-.07,-.05,1.1],[0,-.78,.25],[.12,-1.85,.03],[.30,-2.15,.05],[.58,-1.1,.35],[.95,0,.2]];
const curve=(K,d)=>{if(d<=K[0][0])return[K[0][1],K[0][2]];for(let i=1;i<K.length;i++)if(d<K[i][0]){const a=K[i-1],b=K[i],u=(d-a[0])/(b[0]-a[0]),e=i===3||i===4?u:u*u*(3-2*u);return[mix(a[1],b[1],e),mix(a[2],b[2],e)]}const z=K[K.length-1];return[z[1],z[2]]};
function pose(r,q,i,t,dt){
  const pl=q.pl[i],a=q.pos[i],tt=clamp(t,0,q.T),[k,u]=at(q.n,tt,q.dt),[x,z]=posAt(a,tt,q.dt),v=q.vel[i],vx=mix(v[k][0],v[k+1][0],u),vz=mix(v[k][1],v[k+1][1],u);
  let sp=t<0?0:Math.hypot(vx,vz);const over=t-q.T;if(over>0)sp*=Math.max(0,1-over*1.6);
  let hd=angMix(q.head[i][k],q.head[i][k+1],u);const bk=mix(q.back[i][k],q.back[i][k+1],u)>.5,eng=t<0?0:mix(q.eng[i][k],q.eng[i][k+1],u)*(over>.5?0:1);
  let px=x,pz=z,steps=mix(q.dist[i][k],q.dist[i][k+1],u),moving=0;
  if(t<0&&q.pre){const a0=q.pre[i],tp=clamp(t+q.pT,0,q.pT),[j,w]=at(a0.length,tp,q.pdt),c=posAt(a0,tp,q.pdt),e0=posAt(a0,clamp(tp-.17,0,q.pT),q.pdt),e1=posAt(a0,clamp(tp+.17,0,q.pT),q.pdt),mx=(e1[0]-e0[0])/.34,mz=(e1[1]-e0[1])/.34;       // motion : il court derrière la ligne
    px=c[0];pz=c[1];steps=mix(q.pd[i][j],q.pd[i][j+1],w);sp=t+q.pT<0?0:Math.hypot(mx,mz);moving=sm(.5,1.8,sp);const tn=pl.t==="D"?sm(4.4,6.2,sp):sm(1,2.6,sp);if(tn)hd=angMix(hd,Math.atan2(mx,mz),tn)}        // un défenseur qui se décale garde les yeux sur le ballon ; il ne se tourne que pour suivre un homme lancé
  /* élan et suite du botteur : il arrive pile à côté du ballon, et ne repart en course qu'une fois la jambe redescendue */
  const kd=i===q.kk&&q.kt?t-q.kick.t:99;
  if(kd<99){const F=q.kF,[Kx,Kz]=q.plant,a0=a[0];
    if(q.kt==="ko"){if(kd<0){const g=clamp(-kd/1.05,0,1);px=Kx+F*g*1.9;pz=Kz-F*g*6.8;sp=kd>-1.05?6.6:0;steps=-g*7}
      else{const z=Kz+F*(1.0*sm(0,.55,kd)+Math.max(0,kd-.55)*2.2);if(F*(pz-z)<0){pz=z;steps=z*F;sp=kd<.55?.4:2.2}px=mix(Kx,px,sm(.6,2.2,kd))}}
    else if(q.kt==="place"){const L=.68,g=clamp(-kd/L,0,1),d=Math.hypot(a0[0]-Kx,a0[1]-Kz);px=mix(Kx,a0[0],g);pz=mix(Kz,a0[1],g)+F*.45*sm(0,.4,kd);sp=kd>-L&&kd<-.12?d/L:0;steps=-g*d}
    else if(kd<0){const t0=.45,u=clamp((t-t0)/(q.kick.t-t0),0,1),d=Math.hypot(a0[0]-Kx,a0[1]-Kz);px=mix(a0[0],Kx,u);pz=mix(a0[1],Kz,u);sp=u>0?d/(q.kick.t-t0):0;steps=u*d}
    else{const lag=.44*sm(0,.5,kd)*(1-sm(.65,1.8,kd));if(lag>0){const c=posAt(a,clamp(tt-lag,0,q.T),q.dt);px=c[0];pz=c[1]}sp*=kd<.5?.2:kd<1.8?1.3:1}}
  if(over>0){const e=Math.min(.5,over);px+=vx*e*.45;pz+=vz*e*.45}
  const ms=q.mesh,md=ms?t-ms.t:9;
  if(ms&&(i===ms.rb||i===ms.qb)&&ms.gap>0){const w=sm(-.75,-.04,md)*(1-sm(.10,1.05,md))*(i===ms.rb?.5:-.5)*ms.gap;px+=ms.dir[0]*w;pz+=ms.dir[1]*w}
  if(ms&&i===ms.qb){const w=sm(-.5,.04,md)*(1-sm(.55,1.4,md));px+=ms.off[0]*w;pz+=ms.off[1]*w}                  // chacun fait la moitié du chemin qui manque
  const mob=q.mob.length&&t>q.end+.45?q.mob.find(m=>m.i===i):null;                      // les coéquipiers rejoignent celui qui fête, en arc derrière lui : la caméra le garde en vue
  if(mob){const s=rigs[q.star].root.position;if(q.mobA===undefined)q.mobA=q.how==="touchdown"?tdAngle(q)+.4:Math.atan2(camera.position.x-s.x,camera.position.z-s.z);const ga=q.mobA+mob.a,gx=s.x+Math.sin(ga)*1.75-px,gz=s.z+Math.cos(ga)*1.75-pz,d=Math.hypot(gx,gz)||1,u=t-q.end-.45,go=Math.min(d,u<.6?u*u*5.8:7*(u-.3)),far=d-go;px+=gx/d*go;pz+=gz/d*go;sp=far>.05?Math.min(7,u*11):0;steps+=go;hd=angMix(hd,Math.atan2(s.x-px,s.z-pz),sm(0,.35,u))}
  r.root.position.set(px,0,pz);r.root.rotation.y=hd;
  const ph=(steps+(over>0?over*sp*.5:0))/(.95+sp*.12)*PI*(bk?-1:1)+i*1.3,run=sm(.3,2,sp),f=clamp(sp/8.5,0,1),A=run*(.35+.6*f)*1.15,sL=Math.sin(ph),kn=s=>run*(.25+(.55+1.05*f)*Math.max(0,s));
  let lean=(bk?.12:.08+.30*f)*run,L=[-sL*A,kn(Math.cos(ph))],G=[sL*A,kn(-Math.cos(ph))],aL=[sL*A,-1.35*run-.25],aR=[-sL*A,-1.35*run-.25],oL=.16,oR=.16,bodyX=0,bodyY=0,bodyZ=0,stiff=0,yank=0,hx=-lean*.7,yaw=run*sL*.12;
  const to=(p,b,c)=>{p[0]=mix(p[0],b[0],c);p[1]=mix(p[1],b[1],c)};
  const st0=(q.still||t<0?1:1-sm(-.02,.22,t))*(1-moving)*(i===q.kk&&q.ret&&sp?0:1)*(i===q.kk||i===q.hold?.35:1);
  if(st0>0){const c=q.ret?[.3,.9,0]:STANCE[pl.g]||[.3,.9,0],kb=(1-c[1])*2.6,stag=pl.g==="W"?.45:.18;lean=mix(lean,c[0]+Math.sin(performance.now()/700+i)*.012,st0);hx=mix(hx,-c[0]*.8,st0);to(L,[-kb-stag*.5,kb*1.75],st0);to(G,[-kb+stag,kb*1.75+.2],st0);
    if(c[2]===1){to(aR,[-c[0]-.12,-.02],st0);to(aL,[-c[0]+.25,-1.1],st0)}else if(c[2]===2){to(aL,[-.75,-.85],st0);to(aR,[-.75,-.85],st0)}else{to(aL,[-c[0]*.9,-.7],st0);to(aR,[-c[0]*.9,-.7],st0)}}
  if(eng>.02){const w=Math.sin(t*9+i)*.08;lean=mix(lean,.52,eng);to(L,[L[0]*.5-.62,1.12],eng);to(G,[G[0]*.5-.27,1.12],eng);to(aL,[-1.65+w,-.35-w],eng);to(aR,[-1.65-w,-.35+w],eng);hx=mix(hx,-.4,eng)}
  /* duel de ligne (replay_moves.js) : mains accrochées, qui recule, qui se dégage, pancake */
  const PO=()=>({L,G,aL,aR,oL,oR,lean,yaw,hx,bodyZ}),setP=P=>{oL=P.oL;oR=P.oR;lean=P.lean;yaw=P.yaw;hx=P.hx;bodyZ=P.bodyZ};
  if(q.duels.length&&t>0){const P=RMOV.duel(q,i,t,PO());setP(P);if(P.fall){bodyX=mix(bodyX,P.fall.dir*1.42,P.fall.c);bodyY=mix(bodyY,.25+P.fall.low,P.fall.c);const c=posAt(a,clamp(P.freeze+.15,0,q.T),q.dt);if(t>P.freeze+.15){r.root.position.x=c[0];r.root.position.z=c[1]}}}
  if(t>0&&(q.hinge[i]||q.rip[i])){const P=PO();RMOV.tech(q,i,t,P);setP(P)}
  /* frappe : pied d'appui, balancier, accompagnement */
  let lift=0;if(kd<99){const d=kd,punt=q.kt==="punt",r1=q.leg>0,K=r1?G:L,Sup=r1?L:G,near=r1?aR:aL,opp=r1?aL:aR,on=sm(-.36,-.2,d)*(1-sm(.62,.95,d));
    if(on>0){const c=curve(punt?PUNT:KICK,d);to(K,[c[0],c[1]],on);to(Sup,[mix(-.12,.12,sm(-.15,.2,d)),mix(.42,.10,sm(-.1,.12,d))],on);
      const s=sm(-.3,-.12,d),f=sm(-.08,.16,d);to(opp,[mix(.35,-1.35,f),-.25],on*s);to(near,[mix(-.7,.55,f),-.35],on*s*(punt?sm(-.14,0,d):1));if(r1){oL=mix(oL,.85,on*s);oR=mix(oR,.35,on*s)}else{oR=mix(oR,.85,on*s);oL=mix(oL,.35,on*s)}
      lean=mix(lean,mix(.20,-.16,f)+.30*sm(.2,.5,d),on);yaw=mix(yaw,(r1?1:-1)*mix(-.45,.35,f),on);hx=mix(hx,mix(.32,-.12,sm(.05,.4,d)),on);lift=(punt?.16:.07)*Math.max(0,Math.sin(clamp((d-.04)/.4,0,1)*PI))}
    if(punt){const c=(t<0?.55:1)*(1-sm(-.18,-.08,d));to(aL,[-1.12,-.62],c);to(aR,[-1.12,-.62],c);oL=mix(oL,-.06,c);oR=mix(oR,-.06,c);hx=mix(hx,.15,c*sm(.4,.7,t))}                 // il attend le snap, puis tend le ballon devant lui
    else if(q.kt==="ko"){const c=sm(-1.75,-1.6,d)*(1-sm(-1.3,-1.1,d));to(aR,[-3.0,-.05],c)}}                                                                                         // bras levé : prêt
  if(i===q.ls){const c=1-sm(.12,.45,t),v=sm(-.04,.12,t);if(c>0){lean=mix(lean,1.12,c);hx=mix(hx,-.35,c);to(L,[-.95,1.45],c);to(G,[-.95,1.45],c);to(aL,[mix(-1.25,-.2,v),-.05],c);to(aR,[mix(-1.25,-.2,v),-.05],c);oL=mix(oL,-.08,c);oR=mix(oR,-.08,c)}}          // long snapper : plié en deux, les bras passent entre les jambes
  const kneel=c=>{to(L,[-1.42,1.42],c);to(G,[.02,1.55],c);lean=mix(lean,.22,c)};
  if(i===q.hold){const d=q.blk?1:t<q.kick.t+.5?1:1-sm(q.kick.t+.5,q.kick.t+1,t);kneel(d);const g=sm(.36,.58,t),w=q.blk?0:sm(q.kick.t-.05,q.kick.t+.18,t);           // il tend les mains vers le snapper, attrape, pose le ballon devant lui, garde un doigt dessus, puis lève les yeux
    to(aL,[mix(-1.45,-.62,g),mix(-.35,-1.15,g)],d*(1-w));to(aR,[mix(-1.45,-1.02,g),mix(-.35,-.10,g)],d*(1-w));oL=mix(oL,mix(-.06,.30,g),d);oR=mix(oR,mix(-.06,-.10,g),d);lean=mix(lean,mix(.12,.62,g)*(1-w)+.05*w,d);hx=mix(hx,mix(-.1,.25,g)*(1-w)-.3*w,d);
    if(w>0){to(aL,[-.55,-1.2],d*w);to(aR,[-.75,-1.3],d*w)}}
  if(i===q.knee)kneel(sm(q.kn.t-.12,q.kn.t+.18,t));
  if(q.blk&&q.pl[i].i===q.blk.player){const c=sm(q.blk.t-.25,q.blk.t,t)*(1-sm(q.blk.t+.2,q.blk.t+.5,t));to(aL,[-2.9,-.1],c);to(aR,[-2.9,-.1],c)}
  const hold=q.holder(t),qbRun=q.scr&&t>=q.scr.t;
  if(q.toss&&i===q.qb){const c=sm(q.toss.t-.22,q.toss.t,t)*(1-sm(q.toss.t+.2,q.toss.t+.5,t));to(aL,[-1.35,-.25],c);to(aR,[-1.35,-.25],c)}             // toss : les deux bras partent vers le back
  if(q.toss&&i===q.toss.rb){const c=sm(q.toss.t,q.toss.t+.15,t)*(1-sm(q.toss.got+.05,q.toss.got+.3,t));to(aL,[-1.2,-.7],c);to(aR,[-1.2,-.7],c)}         // ... qui tend les mains
  if(i!==q.knee&&(i===q.passer||i===q.qb&&!q.th&&!qbRun&&(!q.ho||t<(q.pit||q.ho).t))){let c=sm(.25,.5,t);if(q.th)c*=1-sm(q.th.t+.35,q.th.t+.7,t);to(aL,[-.85,-1.75],c);to(aR,[-.7,-1.95],c);lean*=1-c*.6;
    if(q.th&&i===q.passer){const d=t-q.th.t;                                   // le lancer : il se met de profil, arme, avance le pied gauche, fouette le bras au-dessus de l'épaule, et le corps suit
      const load=sm(-.50,-.28,d)*(1-sm(-.17,-.06,d)),step=sm(-.30,-.12,d)*(1-sm(.30,.62,d)),whip=sm(-.17,-.04,d)*(1-sm(.05,.18,d)),fin=sm(.04,.18,d)*(1-sm(.32,.66,d)),turn=sm(-.5,-.26,d)*(1-sm(.4,.8,d));
      if(q.thA===undefined){const k0=clamp(Math.round(q.th.t/q.dt),0,q.n-1),k1=clamp(Math.round(q.landT/q.dt),0,q.n-1);q.thA=Math.atan2(q.b[k1][0]-a[k0][0],q.b[k1][1]-a[k0][1])}
      const calmRun=1-sm(2.5,5.5,sp);r.root.rotation.y=hd=angMix(hd,q.thA-.95*sm(-.5,-.28,d)*(1-sm(-.16,.03,d))+.30*fin,turn);
      if(load>0){to(aR,[-1.95,-1.80],load);oR=mix(oR,1.20,load);to(aL,[-1.45,-.35],load);oL=mix(oL,.55,load);lean=mix(lean,-.16,load);yaw=mix(yaw,-.35,load);hx=mix(hx,.05,load)}
      if(whip>0){to(aR,[-2.75,-.22],whip);oR=mix(oR,.42,whip);to(aL,[-.70,-1.6],whip);oL=mix(oL,.25,whip);lean=mix(lean,.14,whip);yaw=mix(yaw,.25,whip)}
      if(fin>0){to(aR,[-.95,-.22],fin);oR=mix(oR,-.32,fin);to(aL,[.25,-1.45],fin);lean=mix(lean,.42,fin);yaw=mix(yaw,.50,fin);hx=mix(hx,-.28,fin)}
      const s0=calmRun*step,b=calmRun*load*(1-step);if(b>0){to(G,[-.30,.62],b);to(L,[-.42,.55],b)}
      if(s0>0){to(L,[-.62,.38],s0);to(G,[mix(.42,-.10,fin),mix(.30,.75,fin)],s0)}}}
  if(ms&&i===ms.qb&&md>-.5&&md<2){                                             // QB : il tend le ballon à deux mains dans le ventre du back, puis le reprend (feinte) ou cache une main vide sur la hanche
    const g=sm(-.42,-.08,md)*(1-sm(ms.real?.05:.10,ms.real?.28:.34,md)),h=ms.real?sm(.2,.42,md)*(1-sm(1.2,1.6,md)):0;
    if(g>0){to(aL,[-1.12,-.42],g);to(aR,[-1.12,-.42],g);oL=mix(oL,-.12,g);oR=mix(oR,-.12,g);lean=mix(lean,.36,g);yaw*=1-g;hx=mix(hx,.12,g)}
    if(h>0){to(aR,[.5,-1.35],h);to(aL,[-.55,-1.7],h);lean=mix(lean,.24,h);hx=mix(hx,-.1,h)}}
  if(ms&&i===ms.rb&&md>-.6&&md<1.4){                                           // back : la poche s'ouvre (coude proche du QB en haut, autre bras en bas), puis se referme sur le ballon ou sur rien
    const g=sm(-.52,-.2,md)*(1-sm(.0,.16,md)),f=sm(.0,.16,md)*(1-(ms.real?sm(.35,.6,md):sm(.95,1.35,md))),l=ms.side>0,hi=l?aL:aR,lo=l?aR:aL;
    if(g>0){to(hi,[-1.25,-1.75],g);to(lo,[-.42,-1.75],g);if(l)oL=mix(oL,.75,g);else oR=mix(oR,.75,g);lean=mix(lean,.26,g)}
    if(f>0){to(aL,[-.62,-1.95],f);to(aR,[-.80,-1.9],f);oL=mix(oL,-.05,f);oR=mix(oR,-.05,f);lean=mix(lean,.44,f)}}
  let air=0;if(q.hop&&(q.reach.includes(i)||i===q.swat)){const d=(t-q.landT)/.34;if(Math.abs(d)<1){air=q.hop*(1-d*d);to(L,[-.35,.9],1-d*d);to(G,[.15,.55],1-d*d)}}
  if((i===q.swat||i===q.touch||q.cont&&q.cont.includes(i))&&q.th&&q.dead&&t>q.landT-.4&&i!==q.dive){       // il se tourne vers le ballon, et fait le pas qui lui manque pour le toucher
    const l=q.landT,B=flight(q,l,V()),o=q.pos[i][clamp(Math.round(l/q.dt),0,q.n-1)],dx=B.x-o[0],dz=B.z-o[1],d=Math.hypot(dx,dz)||1,c=sm(l-.4,l-.1,t),g=Math.max(-.35,Math.min(d-.72,1.3))*sm(l-.4,l-.02,t)*(i===q.swat||i===q.touch?1:.4)*(1-.6*sm(l+.5,l+1.2,t));
    r.root.rotation.y=angMix(r.root.rotation.y,Math.atan2(dx,dz),c*(1-sm(l+.35,l+.8,t)));if(d>.05){r.root.position.x+=dx/d*g;r.root.position.z+=dz/d*g}}
  if(i===q.swat){const c=sm(q.landT-.34,q.landT-.08,t)*(1-sm(q.landT+.06,q.landT+.34,t)),w=sm(q.landT-.05,q.landT+.06,t);to(aR,[-q.swatA+w*.9,-.08],c);to(aL,[-.7,-.8],c);oR+=.12*c;yaw=mix(yaw,.35,c);hx=mix(hx,-.3,c)}
  for(const m of q.moves)if(m.p===i){if(m.spin){const c=clamp((t-m.t+.22)/.5,0,1);if(c>0&&c<1)r.root.rotation.y+=m.side*2*PI*c*c*(3-2*c)}
    else if(m.how==="juke"){if(Math.abs(t-m.t)<.5){const P=PO();RMOV.juke(m,t,P);setP(P)}}
    else if(m.how==="hurdle"){const d=(t-m.t)/.36;if(Math.abs(d)<1){const j=1-d*d;air=.95*j;to(L,[-1.35,1.25],j);to(G,[.35,1.35],j);to(aL,[-1.9,-.5],j);oL=mix(oL,.9,j);lean=mix(lean,.28,j);hx=mix(hx,-.2,j)}}                                                          // il saute par-dessus
    else if(m.how==="truck"){const c=sm(m.t-.26,m.t-.04,t)*(1-sm(m.t+.14,m.t+.42,t));if(c>0){lean=mix(lean,.98,c);yaw=mix(yaw,-m.side*.45,c);to(aL,[-.9,-1.7],c);oL=mix(oL,.35,c);hx=mix(hx,-.45,c)}}                                                                           // l'épaule en avant
    else{const c=sm(m.t-.3,m.t-.08,t)*(1-sm(m.t+.12,m.t+.36,t));if(c>0){const l=m.side>0;to(l?aL:aR,[-1.5,-.08],c);if(l)oL=mix(oL,.75,c);else oR=mix(oR,.75,c);yaw=mix(yaw,m.side*.3,c);stiff=l?0:c}}}
  if(q.reach.includes(i)&&!(q.spec&&q.spec.i===i)){const c=sm(q.landT-.42,q.landT-.1,t)*(1-sm(q.landT+.05,q.landT+.3,t));const A=q.reachA||2.15;to(aL,[-A,-.30],c);to(aR,[-A,-.30],c);hx=mix(hx,-.35-.12*(A-2),c);yaw*=1-c}
  if(q.cont&&q.cont.includes(i)&&q.th){const c=sm(q.landT-.30,q.landT-.06,t)*(1-sm(q.landT+.10,q.landT+.45,t)),l=i%2;if(c>0){to(l?aL:aR,[-(q.reachA||2.15)*.92,-.15],c);to(l?aR:aL,[-.8,-.7],c);hx=mix(hx,-.25,c);lean=mix(lean,.22,c)}}
  if(q.inc&&t>q.landT+.30){const d=t-q.landT,rec=q.drop>=0?q.drop:q.dive===undefined||q.dive<0?q.reach.find(j=>q.pl[j].t==="O"):-1;                       // la réaction dit le résultat : mains au casque pour le receveur, « no good » des deux bras pour celui qui l'a claquée
    if(i===rec){const c=sm(.40,.75,d)*(1-sm(1.9,2.4,d));to(aL,[-2.35,-2.0],c);to(aR,[-2.35,-2.0],c);oL=mix(oL,.30,c);oR=mix(oR,.30,c);hx=mix(hx,.28,c);lean=mix(lean,.16,c)}
    else if(i===q.swat){const c=sm(.40,.65,d)*(1-sm(1.7,2.1,d)),x=Math.sin(d*11);to(aL,[-1.15,-.35],c);to(aR,[-1.15,-.35],c);oL=mix(oL,.35+.55*x,c);oR=mix(oR,.35-.55*x,c);hx=mix(hx,-.12,c)}}
  const sc=q.spec;let spread_=0;if(sc&&sc.i===i){const l=q.landT,d=t-l;
    if(sc.k==="one"){const c=sm(l-.34,l-.08,t)*(1-sm(l+.10,l+.38,t)),j=Math.abs(d)<.36?1-(d/.36)**2:0;air=.42*j;to(L,[-.55,1.15],j);to(G,[.35,.65],j);to(aR,[-2.75,-.06],c);oR=mix(oR,.30,c);to(aL,[-.35,-.55],c);oL=mix(oL,1.15,c);lean=mix(lean,-.12,c);yaw=mix(yaw,-.35,c);hx=mix(hx,-.5,c);spread_=c}             // une main
    else if(sc.k==="moss"){const c=sm(l-.38,l-.08,t)*(1-sm(l+.14,l+.42,t)),j=Math.abs(d)<.44?1-(d/.44)**2:0;air=.86*j;to(L,[-.95,1.45],j);to(G,[.25,1.05],j);to(aL,[-2.95,-.12],c);to(aR,[-2.95,-.12],c);oL=mix(oL,.02,c);oR=mix(oR,.02,c);hx=mix(hx,-.55,c);lean=mix(lean,-.05,c);spread_=c}                                 // au-dessus du défenseur
    else if(sc.k==="toe"){const c=sm(l-.34,l-.06,t)*(1-sm(l+.30,l+.62,t)),fx=Math.sin(r.root.rotation.y),fz=Math.cos(r.root.rotation.y),out=sc.side*fz;to(aL,[-2.0,-.18],c);to(aR,[-2.0,-.18],c);bodyZ=mix(bodyZ,-out*.42,c);bodyX=mix(bodyX,sc.side*fx*.42,c);to(L,[.18,.16],c);to(G,[.30,.22],c);hx=mix(hx,-.2,c);spread_=c}}       // penché au-dessus de la touche, les orteils restent dans le terrain
  if(i===hold&&t>0&&(i!==q.qb||qbRun)&&i!==q.passer&&spread_<.5&&!(sc&&sc.i===i&&sc.k==="dive")){const from=q.got?q.got.t:q.ho?q.ho.t:q.scr?q.scr.t:0,c=sm(from+.05,from+.3,t)*(1-stiff);to(aR,[-.35-sL*.08,-1.95],c);oR=mix(oR,.02,c)}
  const tackle=()=>{
    const T0=ct.t,H=ct.how,g=sm(T0-.2,T0+.1,t),f=sm(e-.06,e+.36,t),w=t*13.5,S=Math.sin(w),C=Math.cos(w),fight=sm(T0-.02,T0+.14,t)*(1-sm(e-.04,e+.2,t)),h=q.pos[q.final],o=posAt(h,tt,q.dt),m=q.vel[q.final][q.n-1],dr=over>0?Math.min(.5,over)*.45:0,cx=o[0]+m[0]*dr,cz=o[1]+m[1]*dr;
    if(i===q.final){                                                            // le porteur : il baisse les épaules et pousse sur ses jambes, puis tombe
      if(fight>0){const k=H==="hit"?.35:1;lean=mix(lean,H==="hit"?.05:H==="back"?.42+.10*S:H==="legs"?.78:.66+.05*S,fight);yaw=mix(yaw,.26*S*k,fight);bodyZ+=.09*Math.sin(w*.5)*fight*k;hx=mix(hx,-.42,fight);
        if(H==="legs"){to(L,[-.55-.35*S,1.0+.35*C],fight);to(G,[.62,.35],fight);to(aL,[-1.7,-.5],fight);oL=mix(oL,.95,fight)}                                                     // une jambe est prise : il saute sur l'autre
        else if(H==="hit"){to(L,[-.35,.5],fight);to(G,[.35,.5],fight)}
        else{to(L,[-.45-.62*S,.95+.45*C],fight);to(G,[-.45+.62*S,.95-.45*C],fight);to(aL,[H==="back"?-.6:-1.15,-1.2],fight);oL=mix(oL,.45,fight)}}
      if(f>0){const b=ct.back;fall(f,b?-1:1,b?.10*Math.sin(clamp((t-e+.06)/.4,0,1)*PI):ct.push>1?.10*f:0);bodyZ=mix(bodyZ,H==="side"||H==="legs"?.45:.25,f);if(b){to(L,[-.85,.8],f);to(G,[-.3,.6],f);to(aL,[-1.5,-.6],f);oL=mix(oL,.95,f);hx=mix(hx,.35,f)}else{to(L,[-.7,1],f);to(G,[.1,.5],f)}
        if(q.stretch&&!b){const x=sm(e,e+.3,t);to(aR,[-2.9,-.05],x);oR=mix(oR,.05,x)}}
      return}
    if(i===ct.by){const c=sm(T0-.05,T0+.35,t)*(1-sm(e+.15,e+.6,t));if(c>0){r.root.rotation.y=angMix(r.root.rotation.y,Math.atan2(cx-px,cz-pz),c);lean=mix(lean,.72,c);to(aL,[-1.45,-.25],c);to(aR,[-1.45,-.25],c);to(L,[-.35-.6*S,.8+.4*C],c);to(G,[-.35+.6*S,.8-.4*C],c)}return}        // un coéquipier pousse le tas
    const main=i===q.tk,dx=px-cx,dz=pz-cz,L0=Math.hypot(dx,dz)||1;
    if(!main){const c=sm(1.9,1.15,L0)*sm(T0,T0+.25,t),n=ct.help.indexOf(i),z=n===0&&!ct.back?f:0;if(c>0){r.root.rotation.y=angMix(r.root.rotation.y,Math.atan2(-dx,-dz),c);const u=c*(1-z);lean=mix(lean,.62,u);to(aL,[-1.5,-.7],c);to(aR,[-1.5,-.7],c);oL=mix(oL,.42,c);oR=mix(oR,.42,c);to(L,[-.3-.4*S,.75+.3*C],u*(1-f));to(G,[-.3+.4*S,.75-.3*C],u*(1-f));if(z>0)fall(z*c*.92,1,.34)}return}          // les autres s'accrochent, le premier finit sur le tas
    if(q.tkS===undefined){const j=clamp(Math.round(T0/q.dt),0,q.n-1),u=q.pos[q.final][j],v=a[j];q.tkS=clamp(Math.hypot(u[0]-v[0],u[1]-v[1])/5.5,.22,.7)}
    const D0=H==="legs"?1.3:H==="back"?.62:.8,k=Math.min(L0,D0)/L0,s=sm(T0-q.tkS,T0+.1,t);if(t<T0-q.tkS)return;
    r.root.rotation.y=angMix(hd,Math.atan2(-dx,-dz),Math.min(1,g*2));r.root.position.x=mix(px,cx+dx*k,s);r.root.position.z=mix(pz,cz+dz*k,s);
    if(H==="legs"){const c=sm(T0-.26,T0+.06,t);fall(c,1,.16*Math.sin(clamp((t-T0+.26)/.34,0,1)*PI)-.04*c);to(aL,[-2.55,-.55],c);to(aR,[-2.55,-.55],c);oL=mix(oL,.12,c);oR=mix(oR,.12,c);to(L,[.12+.12*S*fight,.2],c);to(G,[.05-.12*S*fight,.35],c);hx=mix(hx,-.35,c)}         // plongeon dans les jambes, il s'y accroche
    else if(H==="back"){lean=mix(lean,.35,g*(1-f));bodyX=mix(bodyX,.62,fight);bodyY=mix(bodyY,.16,fight);to(aL,[-1.75,-.75],g);to(aR,[-1.75,-.75],g);oL=mix(oL,.30,g);oR=mix(oR,.30,g);to(L,[.45+.15*S,.35],fight);to(G,[.40-.15*S,.55],fight);if(f>0)fall(f*.94,1,.34)}                       // pendu à ses épaules, les pieds traînent
    else{const low=H==="side"?.70:.82;lean=mix(lean,H==="hit"?.55:low,g*(1-f));to(aL,[-1.38,-.85],g);to(aR,[-1.38,-.85],g);oL=mix(oL,.40,g);oR=mix(oR,.40,g);hx=mix(hx,-.35,g);
      if(fight>0&&H!=="hit"){to(L,[.10+.45*S,.55+.3*C],fight);to(G,[.10-.45*S,.55-.3*C],fight)}                                                                                       // il recule en s'arc-boutant
      if(H==="hit"&&g>0){const j=clamp((t-T0+.14)/.42,0,1);air+=.20*Math.sin(j*PI)}
      if(f>0){if(ct.back||H==="side"||ct.push<1.6)fall(f*.94,1,ct.back?.38:.22);else{fall(f*.94,-1,.02);to(L,[-.8,.9],f);to(G,[-.3,.7],f)}}}},                                                                  // poussé trop loin, il finit dessous
    fall=(c,dir,low)=>{bodyX=mix(bodyX,dir*1.42,c);bodyY=mix(bodyY,.25+low,c);lean*=1-c*.8},e=q.end;
  for(const m of q.miss)if(m.p===i&&i!==q.tk){const c=sm(m.t-.16,m.t+.1,t)*(1-sm(m.t+.75,m.t+1.25,t));if(c>0){const k=m.how==="truck";fall(c,k?-1:1,k?.22*Math.sin(clamp((t-m.t)/.4,0,1)*PI):0);to(aL,[k?-1.7:-2.7,k?-.6:-.2],c);to(aR,[k?-1.5:-2.7,k?-.7:-.2],c);if(k){oL=mix(oL,.9,c);oR=mix(oR,.9,c);to(L,[-.9,.8],c);to(G,[-.35,.7],c)}}}
  const ct=q.ct;if(ct&&(i===q.tk||i===q.final||i===ct.by||ct.help.includes(i)))tackle();
  else if(i===q.tk&&q.final>=0){if(q.tkS===undefined){const j=clamp(Math.round(e/q.dt),0,q.n-1),u=q.pos[q.final][j],w=a[j];q.tkS=clamp(Math.hypot(u[0]-w[0],u[1]-w[1])/5.5,.25,.9)}const c=sm(e-.2,e+.28,t),near=t>e-q.tkS;if(near){const h=q.pos[q.final],o=posAt(h,tt,q.dt),m=q.vel[q.final][q.n-1],dr=over>0?Math.min(.5,over)*.45:0,cx=o[0]+m[0]*dr,cz=o[1]+m[1]*dr,dx=px-cx,dz=pz-cz,L0=Math.hypot(dx,dz)||1,w=Math.min(L0,.95)/L0,s=q.tkS===undefined?1:sm(e-q.tkS,e+.22,t);
    r.root.rotation.y=angMix(hd,Math.atan2(-dx,-dz),Math.min(1,c*2));r.root.position.x=mix(px,cx+dx*w,s);r.root.position.z=mix(pz,cz+dz*w,s);fall(c*.93,1,.12);to(aL,[-1.75,-.6],c);to(aR,[-1.75,-.6],c);oL=oR=.35*c+.16}}
  if(i===q.final&&!ct){const c=sm(e+.02,e+.5,t);if(c>0){fall(c,q.sk||q.how==="slide"?-1:1,0);bodyZ=.35*c;to(L,[-.7,1],c);to(G,[.1,.5],c);if(q.stretch){const g=sm(e,e+.3,t);to(aR,[-2.9,-.05],g);oR=mix(oR,.05,g)}}}
  if(sc&&sc.i===i&&sc.k==="dive"&&t>q.landT-.36){const l=q.landT,c=sm(l-.36,l+.06,t)*(q.how==="touchdown"?1-sm(l+.9,l+1.5,t):1);if(c>0){fall(c,1,.34*Math.sin(clamp((t-l+.36)/.56,0,1)*PI));to(aL,[-2.95,-.08],c);to(aR,[-2.95,-.08],c);oL=mix(oL,.04,c);oR=mix(oR,.04,c);to(L,[.12,.30],c);to(G,[-.12,.42],c);hx=mix(hx,-.6,c)}}      // à l'horizontale, les deux mains sous le ballon
  if(i===q.dive&&t>q.landT-.34){const l=q.landT,c=sm(l-.34,l+.12,t)*(1-sm(l+1.3,l+1.9,t));{const b=flight(q,l,V()),o=q.pos[i][clamp(Math.round(l/q.dt),0,q.n-1)],dx=b.x-o[0],dz=b.z-o[1],d=Math.hypot(dx,dz)||1,g=Math.max(0,Math.min(d-1.15,1.9))*sm(l-.34,l+.24,t);r.root.position.x+=dx/d*g;r.root.position.z+=dz/d*g;r.root.rotation.y=angMix(r.root.rotation.y,Math.atan2(dx,dz),Math.min(1,c*1.6));fall(c,1,.28*Math.sin(clamp((t-l+.34)/.46,0,1)*PI));to(aL,[-2.95,-.05],c);to(aR,[-2.95,-.05],c);to(L,[.1,.25],c);to(G,[-.1,.35],c);hx=mix(hx,-.55,c)}}
  if(i===q.last&&q.duck){const c=sm(e-.32,e+.12,t)*(1-sm(e+.75,e+1.3,t));if(c>0){fall(c,1,.3*Math.sin(clamp((t-e+.32)/.44,0,1)*PI));to(aR,[-2.95,-.05],c);oR=mix(oR,.03,c);to(aL,[-1.4,-.5],c);to(L,[.1,.25],c);to(G,[-.15,.4],c);hx=mix(hx,-.45,c)}}
  /* ballon perdu : le bras du plaqueur frappe le ballon, le porteur tombe les mains vides, ceux d'à côté plongent, l'un d'eux se couche dessus ou le ramasse en courant */
  const fb=q.fum;if(fb&&t>fb.t-.45){const hp=fb.open!=null,gone=hp?1-sm(fb.open+.1,fb.open+.75,t):1,up=hp?gone:1-sm(fb.t+1.15,fb.t+1.7,t),B=V();loosePos(q,Math.min(t,fb.rec),B);const face=(x,z,c)=>{r.root.rotation.y=angMix(r.root.rotation.y,Math.atan2(x-px,z-pz),c)};
    if(i===fb.who){const c=sm(fb.t-.02,fb.t+.40,t)*up,g=sm(fb.t-.10,fb.t+.10,t)*(1-sm(fb.t+.25,fb.t+.5,t));if(c>0){fall(c,fb.sack?-1:1,.10*Math.sin(clamp((t-fb.t)/.4,0,1)*PI));to(L,[-.6,.9],c);to(G,[.1,.45],c);to(aR,[-2.6,-.15],c);to(aL,[-1.5,-.5],c);oR=mix(oR,.25,c);hx=mix(hx,-.5,c)}if(g>0){to(aR,[-1.7,-.25],g);oR=mix(oR,1.15,g)}}                 // le bras s'ouvre, puis il tend la main vers le ballon qui s'en va
    if(i===fb.by){const w=sm(fb.t-.34,fb.t-.12,t)*(1-sm(fb.t-.04,fb.t+.14,t)),h=sm(fb.t-.12,fb.t+.02,t),c=sm(fb.t+.04,fb.t+.46,t)*up,o=posAt(q.pos[fb.who],clamp(t,0,q.T),q.dt);if(w+c>0)face(o[0],o[1],Math.min(1,w+c));if(w>0){to(aR,[mix(-2.5,-.75,h),mix(-.9,-.25,h)],w);oR=mix(oR,.15,w);lean=mix(lean,.35+.25*h,w);yaw=mix(yaw,mix(-.35,.4,h),w)}if(c>0){fall(c*.95,1,.14);to(aL,[-1.8,-.5],c);to(aR,[-1.8,-.5],c)}}
    const hk=hp?fb.heap.findIndex(h=>h.i===i):-1;if(hk>=0){const s=fb.heap[hk].at-.5,c=sm(s,s+.4,t)*gone;if(c>0){face(B.x,B.z,Math.min(1,c*2));fall(c,1,.28*Math.sin(clamp((t-s)/.42,0,1)*PI)+.15*(hk%3)*c);to(aL,[-2.85,-.12],c);to(aR,[-2.85,-.12],c);oL=mix(oL,.10,c);oR=mix(oR,.10,c);to(L,[.05,.35],c);to(G,[-.2,.6],c);hx=mix(hx,-.5,c)}}      // il se jette sur le tas, en cercle, un peu plus haut que le voisin
    const dv=hp?-1:fb.div.indexOf(i);if(dv>=0){const s=fb.rec-.26+dv*.07,c=sm(s,s+.36,t)*(1-sm(fb.rec+1.0,fb.rec+1.5,t));if(c>0){face(B.x,B.z,Math.min(1,c*2));fall(c,1,.30*Math.sin(clamp((t-s)/.42,0,1)*PI)+(fb.pile?.16*(dv+1)*c:0));to(aL,[-2.85,-.12],c);to(aR,[-2.85,-.12],c);oL=mix(oL,.10,c);oR=mix(oR,.10,c);to(L,[.05,.35],c);to(G,[-.2,.6],c);hx=mix(hx,-.5,c)}}
    if(i===fb.rb){if(fb.pile){const c=sm(fb.rec-.34,fb.rec+.04,t)*gone,k=sm(fb.rec-.02,fb.rec+.26,t);if(c>0){face(B.x,B.z,Math.min(1,c*2)*(1-k));fall(c,1,.26*Math.sin(clamp((t-fb.rec+.34)/.4,0,1)*PI));to(aL,[mix(-2.8,-1.05,k),mix(-.1,-1.95,k)],c);to(aR,[mix(-2.8,-1.15,k),mix(-.1,-1.95,k)],c);oL=mix(oL,.02,c);oR=mix(oR,.02,c);to(L,[mix(.1,-1.25,k),mix(.3,1.7,k)],c);to(G,[mix(-.1,-.95,k),mix(.4,1.5,k)],c);hx=mix(hx,mix(-.5,.45,k),c)}}       // il plonge, puis se met en boule autour du ballon
      else{const c=sm(fb.rec-.32,fb.rec-.03,t)*(1-sm(fb.rec+.05,fb.rec+.42,t));if(c>0){lean=mix(lean,1.18,c);to(aL,[-1.15,-.12],c);to(aR,[-1.15,-.12],c);oL=mix(oL,-.05,c);oR=mix(oR,-.05,c);to(L,[-1.15,1.25],c);to(G,[-.35,1.05],c);hx=mix(hx,-.35,c)}}}}                                                                       // il se baisse sans s'arrêter, les deux mains au ras du sol
  const bc=q.bnc;if(bc){
    if(i===bc.by){const c=sm(bc.at-.5,bc.at-.05,t)*(1-sm(bc.at+.75,bc.at+1.2,t));if(c>0){const B=loosePos(q,Math.min(t,bc.at),V(),bc,0);r.root.rotation.y=angMix(r.root.rotation.y,Math.atan2(B.x-px,B.z-pz),c);lean=mix(lean,1.2,c);to(aR,[-1.25,-.1],c);to(aL,[-.5,-.5],c);to(L,[-1.2,1.3],c);to(G,[-.45,1.1],c);hx=mix(hx,-.4,c)}}                         // il pose la main dessus, devant l'en-but
    else if(q.pl[i].l==="PR"){const c=sm(bc.t-1.4,bc.t-1.1,t)*(1-sm(bc.t+.5,bc.t+.9,t)),w=Math.sin(t*10)*.45;if(c>0){to(aL,[-.75,.15-w],c);to(aR,[-.75,.15-w],c);oL=mix(oL,.5+w*.8,c);oR=mix(oR,.5+w*.8,c)}}}                              // « peter » : n'y touchez pas
  if(q.how==="out_of_bounds"&&q.p.first&&i===q.last){const c=sm(e+.35,e+.6,t);to(aL,[-1.55,-.02],c);lean=mix(lean,.12,c)}                         // sorti après la marque : il montre « first down »
  /* fautes pendant l'action */
  const fl=q.fl;if(fl&&(i===fl.p||i===fl.on)){const d=t-fl.t,me=i===fl.p,o=posAt(q.pos[me?fl.on:fl.p]||a,tt,q.dt),face=Math.atan2(o[0]-px,o[1]-pz);
    if(fl.k==="holding"){const c=sm(-.15,.12,d)*(1-sm(.85,1.05,d)),tug=Math.sin(d*17)*.10;
      if(me&&c>0){r.root.rotation.y=angMix(r.root.rotation.y,face,c);to(aL,[-1.42+tug,-1.30],c);to(aR,[-1.30-tug,-1.45],c);oL=mix(oL,-.42,c);oR=mix(oR,.10,c);lean=mix(lean,.12+tug*.6,c);to(L,[-.55,.95],c);to(G,[.35,.35],c);yaw=mix(yaw,.35+tug,c)}                                   // un bras autour du cou, l'autre tire le maillot
      if(!me){const w=sm(.95,1.25,d)*(1-sm(2.3,2.7,d));if(c>0){to(aL,[-2.5,-.35],c);to(aR,[-1.2,-.5],c);oL=mix(oL,.75,c);oR=mix(oR,.9,c);lean=mix(lean,-.30-tug,c);hx=mix(hx,-.45,c);bodyZ+=tug*.8*c;to(L,[-.75,.7],c);to(G,[.45,.5],c)}
        if(w>0){to(aL,[-.55,-1.1],w);to(aR,[-.55,-1.1],w);oL=mix(oL,1.0,w);oR=mix(oR,1.0,w);hx=mix(hx,-.25,w)}}}                                                                                     // tiré en arrière, puis il réclame, les bras ouverts
    else if(fl.k==="opi"){const c=sm(-.12,.04,d)*(1-sm(.22,.42,d));if(me&&c>0){r.root.rotation.y=angMix(r.root.rotation.y,face,.8*c);to(aL,[-1.5,-.05],c);to(aR,[-1.5,-.05],c);lean=mix(lean,.35,c)}if(!me){const w=sm(.02,.2,d)*(1-sm(.6,.95,d));if(w>0){lean=mix(lean,-.45,w);to(aL,[-1.9,-.4],w);to(aR,[-1.9,-.4],w);oL=mix(oL,.9,w);oR=mix(oR,.9,w);hx=mix(hx,-.4,w)}}}
    else if(fl.k==="roughing"){if(me){const c=sm(-.28,.10,d)*(1-sm(1.5,2.0,d));if(c>0){r.root.rotation.y=angMix(r.root.rotation.y,face,c);fall(c*.92,1,.16);to(aL,[-1.8,-.6],c);to(aR,[-1.8,-.6],c)}}
      else{const c=sm(-.02,.34,d)*(1-sm(2.4,3.0,d));if(c>0){r.root.rotation.y=angMix(r.root.rotation.y,face,c);fall(c,-1,0);to(L,[-.8,.9],c);to(G,[-.2,.6],c);to(aL,[-1.6,-.5],c);to(aR,[-1.2,-.7],c);oL=mix(oL,.8,c);oR=mix(oR,.8,c)}}}
    else if(fl.k==="facemask"){const c=sm(-.12,.02,d)*(1-sm(.5,.7,d));if(c>0){if(me){r.root.rotation.y=angMix(r.root.rotation.y,face,c);to(aR,[-1.95,-.15],c)}else yank=c}}
    else if(fl.k==="tripping"&&me){const c=sm(-.2,.02,d)*(1-sm(.35,.6,d));to(G,[-1.35,.05],c);bodyZ+=.35*c}}
  if(q.scene==="penalty"&&q.flag&&q.pl[i].i===q.flag.player){const c=sm(.15,.35,t)*(1-sm(1.1,1.5,t));to(aL,[-.7,-.9],c);to(aR,[-.7,-.9],c);lean=mix(lean,.35,c);hx=mix(hx,-.2,c)}
  const low=q.final>=0?q.final:q.duck?q.last:-1;if(low>=0&&i!==low&&!(fb&&fb.div.includes(i))&&i!==q.tk&&i!==q.star&&!mob&&t>e-.1){const c=rigs[low]&&rigs[low].root.position,j=q.pos[low][q.n-1],cx=j[0],cz=j[1],h=q.head[low][q.n-1],bx=cx+Math.sin(h)*.55,bz=cz+Math.cos(h)*.55,dx=r.root.position.x-bx,dz=r.root.position.z-bz,d=Math.hypot(dx,dz)||.01,g=Math.max(0,1.35-d)*sm(e-.1,e+.55,t);if(c&&g>0){r.root.position.x+=dx/d*g;r.root.position.z+=dz/d*g}}
  /* garde-fou : quoi que demandent les gestes ajoutés, un joueur ne pivote ni ne glisse plus vite qu'un vrai */
  const R0=r.root,spin=q.moves.some(m=>m.p===i&&m.spin&&t>m.t-.3&&t<m.t+.4);
  if(r.mq===q&&(r.mt===null||t>r.mt&&t-r.mt<.2)){const e=r.mt===null?Math.max(dt,.016):t-r.mt;if(!spin){let d=(R0.rotation.y-r.my)%(2*PI);if(d>PI)d-=2*PI;if(d<-PI)d+=2*PI;R0.rotation.y=r.my+clamp(d,-11*e,11*e)}const mx=R0.position.x-r.mx,mz=R0.position.z-r.mz,d=Math.hypot(mx,mz),M=11.8*e;if(d>M&&d<12){R0.position.x=r.mx+mx/d*M;R0.position.z=r.mz+mz/d*M}}
  r.mq=q;r.mt=t;r.my=R0.rotation.y;r.mx=R0.position.x;r.mz=R0.position.z;
  let hop=air+lift;
  if(i===q.star){const s=e+(q.duck||q.sk?1.25:.55),w=sm(s,s+.3,t),b=t-s;if(q.sk&&i===q.tk&&w>0){const k=1-sm(e+.8,e+1.35,t);bodyX*=k;bodyY*=k;lean*=k}
    if(w>0){lean*=1-w;yaw*=1-w;to(L,[-.05,.1],w);to(G,[-.05,.1],w);const B=Math.sin(b*7.4),st=q.sk?[3,1,5][q.party%3]:q.party;
      if(st===0){const g=sm(s+.45,s+.6,t),k=1-sm(s+.95,s+1.3,t);to(aR,[mix(-3.0,-.35,g),mix(-.5,-.1,g)],w*k);to(aL,[.4,-.3],w*k);lean+=.55*g*k;if(k<1){to(aL,[-2.9,-.2],1-k);to(aR,[-2.9,-.2],1-k)}}          // il claque le ballon au sol
      else if(st===1){to(aL,[-.12,-.1],w);to(aR,[-.12,-.1],w);oL=mix(oL,1.45,w);oR=mix(oR,1.45,w);lean-=.18*w;hx=mix(hx,-.45,w);r.root.rotation.y+=Math.max(0,b)*1.5}                                              // bras en croix
      else if(st===2){to(aL,[-1.2-B*.5,-1.2],w);to(aR,[-1.2+B*.5,-1.2],w);to(L,[-.35-B*.25,.75+B*.3],w);to(G,[-.35+B*.25,.75-B*.3],w);yaw=B*.45*w;bodyZ+=B*.07*w}                                                   // danse
      else if(st===3){to(aL,[-1.57,-1.75-B*.12],w);to(aR,[-1.57,-1.75-B*.12],w);oL=mix(oL,1.4,w);oR=mix(oR,1.4,w);lean+=.12*w}                                                                                 // les biceps
      else if(st===4){to(aL,[-2.95,-.1],w);to(aR,[-2.95,-.1],w);hop=Math.abs(Math.sin(b*5.2))*.55*w;to(L,[-.5,1.1],w*Math.min(1,hop*2.2));to(G,[-.5,1.1],w*Math.min(1,hop*2.2))}                                          // grands sauts
      else{to(aR,[-3.05,-.05],w);to(aL,[.25,-1.5],w);oL=mix(oL,.7,w);hx=mix(hx,-.4,w)}}}                                                                                                                            // le doigt vers le ciel
  else if(q.cheer===pl.t&&i!==q.final&&i!==q.tk&&(!mob||sp<1)){const w=sm(e+.6,e+.9,t);if(w>0){hop=Math.abs(Math.sin((t+i)*8))*.16*w;to(aL,[-2.9,-.3],w);to(aR,[-2.9,-.3],w)}}
  /* appui : le pied le plus bas touche la pelouse */
  const foot=l=>D.th*Math.cos(l[0])+D.sh*Math.cos(l[0]+l[1]),down=Math.min(1,Math.abs(bodyX)),hipY=mix(Math.max(foot(L),foot(G))+.11+Math.abs(Math.cos(ph))*run*.03,D.hip,down)+hop;
  r.body.rotation.set(bodyX,0,bodyZ);r.body.position.set(0,bodyY,bodyX>0?-.5*Math.sin(bodyX)*D.hip:bodyX<0?.3:0);r.hips.position.y=hipY;r.torso.rotation.set(lean,yaw,0);r.hips.rotation.y=-yaw*.6;
  r.lL.t.rotation.set(L[0],0,.05);r.lL.k.rotation.x=L[1];r.lR.t.rotation.set(G[0],0,-.05);r.lR.k.rotation.x=G[1];r.aL.u.rotation.set(aL[0],0,oL);r.aL.f.rotation.x=aL[1];r.aR.u.rotation.set(aR[0],0,-oR);r.aR.f.rotation.x=aR[1];
  /* la tête est sur un ressort */
  const w=r.wob,d=Math.min(dt,.033),hit=t>e&&t<e+.12&&(i===q.final||i===q.tk)?9:0,key=Math.sin(ph)*f*.5+eng*Math.sin(t*14+i)*.35;w[1]+=(-160*(w[0]-key*.35)-7*w[1])*d+hit*d*30;w[0]+=w[1]*d;w[3]+=(-130*(w[2]-Math.sin(ph*.5)*f*.5)-6*w[3])*d;w[2]+=w[3]*d;
  let ly=0;if(t>.1&&t<e+.8&&down<.3&&eng<.4&&i!==q.holder(t)&&!(i===q.star&&t>e)){const b=ball.position;ly=clamp(turnTo(0,Math.atan2(b.x-r.root.position.x,b.z-r.root.position.z)-r.root.rotation.y-yaw,1,PI),-1.05,1.05)*(q.th&&t>q.th.t?1:.55)}
  else if(t<=.1&&pl.g!=="O"&&pl.g!=="D")ly=Math.sin(performance.now()/(pl.g==="Q"?900:1500)+i*2.1)*(pl.g==="Q"?.6:.22);          // avant le snap : le QB balaie la défense du regard
  r.ly=mix(r.ly||0,ly,1-Math.exp(-d*9));r.head.rotation.set(clamp(hx+w[0]+yank*.35,-.9,.9),yank*.95+r.ly,clamp(w[2]+yank*.35,-.6,.6))}
function flight(q,t,out){const[k,u]=at(q.n,t,q.dt),a=q.b[k],b=q.b[k+1];return out.set(mix(a[0],b[0],u),Math.max(.14,mix(a[2],b[2],u)),mix(a[1],b[1],u))}
/* ballon perdu : où il est entre deux rebonds (même calcul que FootballEngine/plays2d._hop_at) */
function loosePos(q,t,out,b=q.fum,z0=1.1){const H=b.hops;for(let k=0;k<H.length-1;k++){const a=H[k],b=H[k+1];if(t<b[0]){const u=clamp((t-a[0])/(b[0]-a[0]),0,1);return out.set(mix(a[1],b[1],u),Math.max(.14,(k?0:z0*(1-u))+4*a[3]*u*(1-u)),mix(a[2],b[2],u))}}const z=H[H.length-1];return out.set(z[1],.14,z[2])}
/* ballon en vol après un coup de pied : la trace part à hauteur de poitrine et de l'endroit du snap ; ici il part du pied, puis rejoint sa trajectoire en une demi-seconde */
function flown(q,t,out){flight(q,t,out);if(q.strike&&t>=q.kick.t){const w=1-sm(0,.55,t-q.kick.t);if(w>0){const s=q.s0||(q.s0=V(...q.strike).sub(flight(q,q.kick.t,V())));out.addScaledVector(s,w);out.y=Math.max(.14,out.y)}}if(q.bnc)out.y=Math.max(.14,out.y-1.7*sm(q.bnc.t-.9,q.bnc.t,t));return out}
/* Où est le ballon : un point d'accroche par situation (sol, snap, deux mains du QB, ventre du back, bras du porteur, vol). Quand l'accroche change, l'écart est
   rattrapé en un dixième de seconde : le ballon passe d'une main à l'autre, il ne saute jamais. */
const bs={q:null,t:0,key:"",last:null,off:null,rot:null};
function placeBall(q,t){
  const key=anchor(q,t),o=ball.position,dt=t-bs.t;if(!bs.off){bs.off=V();bs.last=V();bs.rot=new T.Quaternion()}
  if(bs.q!==q||dt<0||dt>.25)bs.off.set(0,0,0);else{if(key!==bs.key){bs.off.copy(bs.last).sub(o);if(bs.off.length()>6)bs.off.set(0,0,0)}bs.off.multiplyScalar(Math.exp(-dt*(key==="fly"?9:15)));if(key!=="fly")ball.quaternion.copy(bs.rot.slerp(ball.quaternion,1-Math.exp(-dt*22)))}
  o.add(bs.off);if(o.y<.14)o.y=.14;bs.q=q;bs.t=t;bs.key=key;bs.last.copy(o);bs.rot.copy(ball.quaternion)}
function anchor(q,t){const o=ball.position,hand=i=>{const r=rigs[i];r.root.updateMatrixWorld(true);return r.aR.hd.getWorldPosition(o)},two=i=>{const v=V();hand(i);rigs[i].aL.hd.getWorldPosition(v);o.lerp(v,.5);ball.rotation.set(PI/2,0,rigs[i].root.rotation.y+PI/2)},snap=q.ce>=0&&!q.ret&&!q.place,h=q.holder(t);
  ball.rotation.set(.9,0,.4);
  if(snap&&(t<=0||q.still)){const c=rigs[q.ce].root.position;o.set(c.x,.14,c.z-.35);ball.rotation.set(PI/2,0,0);return"sol"}
  if(snap){                                                                    // snap : de la main du centre à celles du QB, plus ou moins long selon la distance
    const to=h>=0?h:q.qb;if(q.snapT===undefined){const a=q.pos[q.ce][0],c=q.pos[to>=0?to:q.ce][0];q.snapT=clamp(Math.hypot(a[0]-c[0],a[1]-c[1])/14,.10,.42)}
    if(t<q.snapT&&to>=0){two(to);const c=rigs[q.ce].root.position,k=t/q.snapT;o.set(mix(c.x,o.x,k),mix(.25,o.y,k)+Math.sin(k*PI)*q.snapT*.6,mix(c.z-.1,o.z,k));return"snap"}}
  const ms=q.mesh,md=ms?t-ms.t:9;
  if(ms&&ms.real&&md>=-.02&&md<.34&&h!==ms.qb||ms&&ms.real&&md>=-.02&&md<.12){const B1=rigs[ms.rb];B1.root.updateMatrixWorld(true);B1.torso.localToWorld(o.set(0,.15,.29));ball.rotation.set(PI/2,0,B1.root.rotation.y+PI/2);return"ventre"}              // remise : le ballon passe des mains du QB au ventre du back
  if(ms&&md>-.5&&md<(ms.real?-.02:.5)&&t>.1&&!(q.th&&t>q.th.t-.34)){two(ms.qb);return"deux"}                 // feinte : il ne quitte jamais les mains du QB
  if(q.kt==="punt"&&t<q.kick.t){                                               // punt : snap, ballon tendu devant lui, puis lâché sur le pied
    const c0=V(q.b[0][0],.16,-q.los);if(t<=0){o.copy(c0);ball.rotation.set(PI/2,0,0);return"sol"}
    two(q.kk);o.y+=.05;const d=t-q.kick.t;
    if(t<.5){const u=t/.5;o.set(mix(c0.x,o.x,u),mix(c0.y,o.y,u)+Math.sin(u*PI)*.55,mix(c0.z,o.z,u));ball.rotation.set(PI/2,0,0);ball.rotateY(t*24);return"snap"}
    if(d>-.17){const u=1+d/.17;o.lerp(V(...q.strike),u*u*.6+u*.4)}ball.rotation.set(PI/2-.25,0,.12);return"deux"}
  if(q.kick&&q.ret&&t<q.kick.t){o.set(q.b[0][0],.27,-q.los);ball.rotation.set(.1,0,0);return"tee"}                                                         // kickoff : posé sur le tee
  if(q.place&&t<=q.kick.t){                                                     // field goal : du snapper aux mains du holder, puis posé debout sur la pelouse
    const spot=flight(q,q.kick.t-.02,V());spot.y=.28;if(q.hold<0){o.copy(spot);return"tee"}
    const c=q.ls>=0?rigs[q.ls].root.position:spot,c0=V(c.x,.16,c.z+.1);if(t<=0){o.copy(c0);ball.rotation.set(PI/2,0,0);return"sol"}
    const H=V();two(q.hold);H.copy(o);if(t<.34){const u=t/.34;o.set(mix(c0.x,H.x,u),mix(c0.y,H.y,u)+Math.sin(u*PI)*.35,mix(c0.z,H.z,u));ball.rotation.set(PI/2,0,0);ball.rotateY(t*24);return"snap"}
    const u=sm(.40,.60,t);o.lerpVectors(H,spot,u);ball.rotation.set(mix(PI/2,.12,u),0,0);return"pose"}
  if(q.star>=0&&q.party===0&&!q.sk&&h===q.star){const k=t-q.end-(q.duck?1.25:.55)-.52;if(k>0){hand(h);const r=rigs[h].root,a=r.rotation.y+.5,u=Math.min(1,k/.11),v=k-.11;if(v<0){o.set(mix(o.x,r.position.x+Math.sin(a)*.8,u),mix(2.1,.14,u),mix(o.z,r.position.z+Math.cos(a)*.8,u));return"spike"}
    const y=v<.9?2.4*4*(v/.9)*(1-v/.9):v<1.35?.7*4*((v-.9)/.45)*(1-(v-.9)/.45):0,d=.8+Math.min(v,1.6)*1.5;o.set(r.position.x+Math.sin(a)*d,.14+y,r.position.z+Math.cos(a)*d);ball.rotation.set(Math.min(v,1.6)*15,.4,Math.min(v,1.6)*6);return"spike"}}
  const lb=q.loose(t)?q.fum:q.bnc&&t>=q.bnc.t?q.bnc:q.inc&&t>=q.inc.t?q.inc:null;if(lb){loosePos(q,t,o,lb,lb===q.fum?1.1:lb===q.inc?q.inc.z:0);if(lb===q.inc&&lb.off){const k=1-sm(0,.55,t-lb.t);o.x+=lb.off[0]*k;o.z+=lb.off[1]*k}const H=lb.hops,d=t-lb.t,E=H[H.length-1][0]-lb.t,s=Math.min(d,E),w=s-.35*s*s/Math.max(E,.1);let k=0;while(k<H.length-2&&t>=H[k+1][0])k++;ball.rotation.set(PI/2+w*15,.8+k*1.1+w*2,w*(k%2?-9:7));return"libre"}                              // il tourne sur lui-même et repart de travers à chaque rebond
  if(q.fum&&h===q.fum.rb&&t<q.fum.rec+.28){two(h);return"ramasse"}
  if(h>=0){const qbHold=h===q.qb&&!(q.scr&&t>=q.scr.t)&&!(q.how!=="tackled"&&!q.th&&t>q.end);
    if(qbHold){if(q.th&&t>q.th.t-.40){hand(h);ball.rotation.set(1.2,rigs[h].root.rotation.y,0);return"bras"}two(h);return"deux"}
    const sp=q.spec;if(sp&&h===sp.i&&t>=q.got.t&&(sp.k==="dive"?t<q.got.t+9:t<q.got.t+(sp.k==="one"?.16:.3))){if(sp.k==="one"){hand(h);ball.rotation.set(.3,rigs[h].root.rotation.y,0)}else two(h);return"exploit"}
    if(q.got&&t<q.got.t+.2&&t>=q.got.t){two(h);return"reception"}
    const p=V();hand(h);rigs[h].torso.getWorldPosition(p);o.lerp(p,.25);ball.rotation.y=rigs[h].root.rotation.y;return"porteur"+h}
  flown(q,t,o);const n=flown(q,Math.min(q.T,t+.04),V()).sub(o);
  if(q.got&&q.th&&t>q.landT-.2&&t<q.landT){const i=q.pl.findIndex(x=>x.i===q.got.player);if(i>=0){const f=o.clone(),H=V();if(q.spec&&q.spec.k==="one")H.copy(hand(i));else{const e=ball.rotation.clone();two(i);H.copy(o);ball.rotation.copy(e)}const w=sm(q.landT-.2,q.landT-.01,t);if(f.distanceTo(H)<5)o.lerpVectors(f,H,w);else o.copy(f)}}  /* la fin du vol rejoint les mains, pas les pieds */
  if(q.inc&&q.touch>=0&&t>q.landT-.30&&t<q.landT){const f=o.clone(),H=V(),e=ball.rotation.clone();if(q.drop>=0)two(q.touch);else hand(q.touch);H.copy(o);ball.rotation.copy(e);const fr=f.distanceTo(H),w=1-sm(.2,3,fr);if(fr<3)o.lerpVectors(f,H,w);else o.copy(f);q.inc.z=clamp(H.y,1.0,2.6);const L=flight(q,q.landT,V());q.inc.off=[(o.x-L.x),(o.z-L.z)]}          // la main qui le claque, ou celles qui le lâchent, le touchent vraiment
  if(n.lengthSq()>1e-5){ball.quaternion.setFromUnitVectors(V(0,1,0),n.normalize());if(q.th&&t<(q.landT||q.T)||q.kt==="punt"&&!q.blk&&o.y>.5)ball.rotateY(t*28);else ball.rotateX(t*14)}return"fly"}
function fx(q,t){
  /* option : le défenseur que le quarterback lit, cerclé jusqu'à ce qu'il donne ou garde le ballon */
  const rd=q.read,ro=!!rd&&!q.still&&!api.foul&&t>=0&&t<rd.t1;eye.visible=ro;if(ro){const c=rigs[rd.i].root.position;eye.position.set(c.x,.04,c.z);eye.scale.setScalar(1.15+.08*Math.sin(t*10));eye.material.opacity=.85*sm(0,.12,t)*(1-sm(rd.t1-.2,rd.t1,t))}
  /* où le ballon va retomber : un anneau qui se resserre pendant le vol */
  const a0=q.th?q.th.t:q.ret&&q.kick?q.kick.t:1e9,on=!q.still&&!api.foul&&t>a0+.08&&t<q.landT&&q.landT-a0>.55;ring.visible=on;if(on){const b=q.b[clamp(Math.round(q.landT/q.dt),0,q.n-1)],u=(t-a0)/(q.landT-a0);ring.position.set(b[0],.035,b[1]);ring.scale.setScalar(mix(2.1,.9,u));ring.material.opacity=.75*sm(0,.15,u)*(1-sm(.93,1,u))}
const fz=q.fum&&t>q.fum.t&&t<q.fum.t+.75,k=(t-(fz?q.fum.t:q.end))/.75;pop.visible=!api.foul&&(fz||q.final>=0&&q.how==="tackled")&&k>0&&k<1;
  if((q.loose(t)||q.bnc&&t>=q.bnc.t&&t<q.T)&&!q.still){const u=t-(q.fum||q.bnc).t;ring.visible=true;ring.position.set(ball.position.x,.035,ball.position.z);ring.scale.setScalar(1.05+.18*Math.sin(u*14));ring.material.opacity=.8*sm(.05,.25,u)}
  if(pop.visible){const c=rigs[fz?q.fum.who:q.final].root.position;pop.children.forEach((m,i)=>{const a=i/12*2*PI,r=.5+2.2*(1-(1-k)**2);m.position.set(c.x+Math.cos(a)*r,1.1+Math.sin(a*2+1)*.5+k*.7,c.z+Math.sin(a)*r);m.quaternion.copy(camera.quaternion);m.rotateZ(k*5+i);m.scale.setScalar(1.3*(1-k*k));m.material.opacity=1-k*k})}
  const from=q.th?q.th.t:q.kick?q.kick.t:q.ret?0:1e9,stop=q.landT||q.T;trail.visible=t>from&&t<stop;
  if(trail.visible){const p=trail.geometry.attributes.position,o=V();for(let i=0;i<26;i++){flown(q,clamp(t-i*.016,q.kick?from:from+q.dt,stop),o);const w=.13*(1-i/26);p.setXYZ(2*i,o.x,o.y+w,o.z);p.setXYZ(2*i+1,o.x,o.y-w,o.z)}p.needsUpdate=true}}

/* ---------- arbitres et coachs ---------- */
function limbs(r,sp,ph,aL,aR,o={}){const f=clamp(sp/7,0,1),g=sm(.3,1.5,sp),A=g*(.3+.6*f),s=Math.sin(ph),kn=c=>g*(.25+(.5+f)*Math.max(0,c));const L=[-s*A,kn(Math.cos(ph))],G=[s*A,kn(-Math.cos(ph))],ft=l=>D.th*Math.cos(l[0])+D.sh*Math.cos(l[0]+l[1]);
  r.lL.t.rotation.set(L[0],0,.09*(1-g));r.lL.k.rotation.x=L[1];r.lR.t.rotation.set(G[0],0,-.09*(1-g));r.lR.k.rotation.x=G[1];r.hips.position.y=Math.max(ft(L),ft(G))+.11+(o.hop||0);r.torso.rotation.x=.04+.2*f*g+(o.lean||0);
  const run=[[s*A,-1.2*g-.18],[-s*A,-1.2*g-.18]];[[r.aL,aL,run[0],1],[r.aR,aR,run[1],-1]].forEach(([a,w,n,sd])=>{const c=w?w[4]===undefined?1:w[4]:0,t=w||[0,0,0,0];a.u.rotation.set(mix(n[0],t[0],c),0,sd*mix(.13,t[1],c));a.f.rotation.set(mix(n[1],t[2],c),0,-sd*mix(0,t[3],c))})}
function sideline(q,t,dt,first){
  const z0=-(q?q.los:cur.yard),b=q?ball.position:V(0,0,z0),e=q?q.end:1e9,late=t-e,td=q&&q.how==="touchdown",place=q&&q.place,k=1-Math.exp(-dt*3.2),live=q&&!q.still&&t>=0;
  const spots=[[5.5,place?z0+11:z0+12.5,PI],[27.9,live?mix(z0,b.z,.9):z0,-PI/2],[-27.9,live?mix(z0,b.z,.9):z0,PI/2],place?[4.2,-111.6,0]:[2.5,Math.max(-112,Math.min(z0-22,live?b.z-12:0)),0],place?[-4.2,-111.6,0]:[-7.5,z0+11.5,PI]];
  const fh=q&&q.fum&&q.fum.open!=null?q.fum:null;
  crew.forEach((r,i)=>{let w=spots[i];if(fh&&i===0&&t>=fh.rec-.4){const H=fh.hops[fh.hops.length-1],ax=H[1]+2.9,az=H[2]+1.5;w=[ax,az,Math.atan2(H[1]-ax,H[2]-az)]}r.root.visible=!(dead&&dead.show);if(!r.root.visible||i===4&&dead&&dead.busy)return;const p=r.root.position;if(first){p.set(w[0],0,w[1]);r.ph=i}const dx=(w[0]-p.x)*k,dz=(w[1]-p.z)*k,sp=dt?Math.min(8,Math.hypot(dx,dz)/dt):0;p.x+=dx;p.z+=dz;r.ph+=sp*dt*3;
    r.root.rotation.y=angMix(r.root.rotation.y,sp>2?Math.atan2(dx,dz):late>.1&&i<3?Math.atan2(b.x-p.x,b.z-p.z):w[2],first?1:.15);
    let L=null,G=null;const c=sm(.15,.4,late),up=[-3.0,.10,-.05,0,c];
    if(q&&q.fum&&!td&&late>.3&&i===0)r.root.rotation.y=angMix(r.root.rotation.y,q.fum.own?PI:0,.3);
    if(live&&late>0){if(td)L=G=i===4?null:up;else if(q.good){if(q.good.type==="good")L=G=i>2?up:null;else{const x=Math.sin(t*9)*.75;L=[-1.35,.1-x,-.1,0,c];G=[-1.35,.1-x,-.1,0,c]}}
      else if(q.dead&&(i<3)){const x=Math.sin(t*9)*.75;L=[-1.35,.1-x,-.1,0,c];G=[-1.35,.1-x,-.1,0,c]}
      else if((cur.first||q.fum)&&i===0)G=[-1.6,.05,-.05,0,sm(.5,.75,late)];else if(i&&i<4&&!q.flag)G=[-2.9,.12,-.05,0,c]}
    if(q&&q.flag&&i===0){const f=t-q.flag.t;if(f>-.2){G=[f<.1?-2.4:-.6,.1,-.6,0,sm(-.2,0,f)*(1-sm(.35,.6,f))];if(f>.6){const c=sm(.6,.9,f),k=(cur.foul||{}).id,w=Math.sin(t*8);if(k==="holding"){L=[-1.55,-.22,-1.25,-.35,c];G=[-1.30,-.30,-1.35,-.45,c]}else if(k==="false_start"||k==="illegal_motion"||k==="delay_of_game"){L=[-1.15+w*.18,-.10,-1.35-w*.35,-.75,c];G=[-1.15-w*.18,-.10,-1.35+w*.35,-.75,c]}else if(k==="opi"){L=G=[-1.45-Math.max(0,w)*.12,.02,-.5+Math.max(0,w)*.45,0,c]}else if(k==="roughing"||k==="facemask"||k==="tripping"){L=[-2.6,.05,-.3,0,c];G=[-1.5-Math.max(0,w)*.5,-.15,-.9,0,c]}else L=G=[.35,.75,-1.75,.9,c]}}}
    limbs(r,sp,r.ph,L,G,fh&&i===0?{lean:.5*sm(fh.rec,fh.rec+.8,t)*(1-sm(fh.open-.2,fh.open+.2,t))}:{})});
  coaches.forEach((r,i)=>{const p=r.root.position,z=clamp((live?mix(z0,b.z,.8):z0)-2,-88,-12);if(first){p.set(r.side*29.4,0,z);r.ph=0}const dz=(z-p.z)*k*.5,sp=dt?Math.min(4,Math.abs(dz)/dt):0;p.z+=dz;r.ph+=sp*dt*3;
    r.root.rotation.y=angMix(r.root.rotation.y,sp>1.2?(dz>0?0:PI):Math.atan2(b.x-p.x,b.z-p.z),first?1:.12);
    const mine=q&&q.cheer&&(q.cheer==="O"?cur.offense:cur.defense)===r.team,c=q&&q.cheer?sm(.3,.6,late):0,cross=[-.62,.10,-1.42,1.05,1];
    if(c>0&&mine){const h=Math.abs(Math.sin(t*7))*.12*c;limbs(r,sp,r.ph,[-2.9,.15,-.2,0,c],[-2.9,.15,-.2,0,c],{hop:h})}else if(c>0)limbs(r,sp,r.ph,[.3,.8,-1.75,.9,c],[.3,.8,-1.75,.9,c],{lean:.12*c});else limbs(r,sp,r.ph,cross,cross);
    r.head.rotation.set(Math.sin(performance.now()/900+i)*.05,0,0)});
  chainCrew(q,t,dt,first);
  /* mouchoir jaune lancé par l'arbitre */
  const f=q&&q.flag?t-q.flag.t:-1;flagO.visible=f>0;if(f>0&&crew[0]){const a=crew[0].root.position,u=Math.min(1,f/.75);if(!q.fxy){const g=q.fl?q.pos[q.fl.p][clamp(Math.round(q.fl.t/q.dt),0,q.n-1)]:null;q.fxy=g?[g[0]+1.1,g[1]+1.3]:[1.5,z0+3.5]}flagO.position.set(mix(a.x,q.fxy[0],u),mix(2.2,.07,u)+Math.sin(u*PI)*2.6,mix(a.z,q.fxy[1],u));flagO.rotation.set(u<1?t*12:0,t<0?0:u<1?t*7:.6,0)}}

/* chaînes : la perche arrière au début de la série, l'autre dix yards plus loin (la ligne jaune), la troisième au ballon avec le numéro du down.
   Elles ne bougent qu'entre deux actions ; sur « goal », la chaîne reste au sol et les porteurs attendent à côté. */
function chainCrew(q,t,dt,first){
  const on=cur.down>0&&cur.dist>0&&!(q&&(q.ret||q.place))&&!(dead&&dead.show),X=-28.7,los=cur.yard,goal=cur.dist>=100-los,z=[los,goal?los-3:Math.min(100,los+cur.dist)-10,goal?los-1.5:Math.min(100,los+cur.dist)].map(y=>-y);
  for(const o of[ch.box,ch.rear,ch.front])o.visible=on;ch.line.visible=on&&!goal;gang.forEach(r=>r.root.visible=on);if(!on)return;ch.down(cur.down);
  const still=q&&!q.still&&t>=0;gang.forEach((r,i)=>{const p=r.root.position,d=z[i]-p.z;let sp=0;if(first||Math.abs(d)>42||!r.ph){p.set((X-(i?0:.35))*api.f,0,z[i]);r.ph=1+i}else if(!still&&Math.abs(d)>.03){sp=Math.min(5.8,Math.abs(d)*3);p.z+=Math.sign(d)*Math.min(Math.abs(d),sp*dt);r.ph+=sp*dt*3}
    r.root.rotation.y=angMix(r.root.rotation.y,sp>.8?(d>0?0:PI):PI/2*api.f,first?1:.18);limbs(r,sp,r.ph,[-.75,.06,-.95,0,1],[-.75,.06,-.95,0,1]);r.head.rotation.set(0,Math.sin(performance.now()/1400+i*2)*.25,0)});
  [[ch.box,0],[ch.rear,1],[ch.front,2]].forEach(([o,i])=>{const r=gang[i].root,a=r.rotation.y;o.position.set(r.position.x+Math.sin(a)*.42,.05+(Math.abs(z[i]-r.position.z)>.1?.18:0),r.position.z+Math.cos(a)*.42);o.rotation.y=0});ch.link()}

/* le ballon d'une action à l'autre : un arbitre va le chercher, le rapporte et le pose sur la nouvelle ligne. Trop long, ou les joueurs déjà prêts : il est posé */
function spotter(dt,c,z0,bx,ready){
  const s=dead.sp,r=crew[4];if(!r||s.k==="done")return false;s.t+=dt;const p=r.root.position,go=(x,z,v)=>{const dx=x-p.x,dz=z-p.z,d=Math.hypot(dx,dz),m=Math.min(d,v*dt,9*(c.real||dt));if(d>1e-3){p.x+=dx/d*m;p.z+=dz/d*m;r.root.rotation.y=angMix(r.root.rotation.y,Math.atan2(dx,dz),1-Math.exp(-dt*10))}r.ph=(r.ph||0)+m*3;return d-m};
  if(s.t>7||ready||c.show){s.k="done";return false}
  let L=null,G=null,lean=0,sp=0;const b=ball.position,down=[-.55,.05,-.25,0,1];
  if(s.k==="fetch"){b.y=mix(b.y,.14,1-Math.exp(-dt*6));const d=go(b.x,b.z+.55,7.2);sp=d>.1?7:0;if(d<.1){s.w+=dt;lean=1.05*sm(0,.25,s.w);L=G=down;if(s.w>.35){s.k="carry";s.w=0}}}
  else if(s.k==="carry"){const d=go(bx,z0+.7,6.6);sp=d>.1?6.6:0;L=[-.95,-.10,-1.15,0,1];G=[-.95,-.10,-1.15,0,1];if(d<.1){s.k="place";s.w=0;r.root.rotation.y=PI}}
  else{s.w+=dt;lean=1.05*sm(0,.25,s.w)*(1-sm(.5,.8,s.w));L=G=down;r.root.rotation.y=angMix(r.root.rotation.y,PI,.3);if(s.w>.3)b.set(bx,.14,z0);if(s.w>.8){s.k="done"}}
  limbs(r,sp,r.ph,L,G,{lean});r.root.visible=true;
  if(s.k==="carry"||s.k==="place"&&s.w<=.3){r.root.updateMatrixWorld(true);const v=V();r.aL.hd.getWorldPosition(b);r.aR.hd.getWorldPosition(v);b.lerp(v,.5);b.y=Math.max(.14,b.y);ball.rotation.set(PI/2,0,PI/2+r.root.rotation.y)}
  return true}

/* ---------- entre deux actions (match en 3D) : on se relève, huddle, mise en place sur la ligne ----------
   c : {p : situation du prochain snap (offense, defense, yard, down, dist...), target : alignement connu (action ou regard d'avant-snap) ou null, eta : secondes pour se placer,
        units : {O:[{i,g}],D:[...]} les 22 joueurs attendus tant que l'alignement n'est pas connu, hurry : pas de huddle, ballX, shot : "huddle" | "line" | "coach"} */
const JOINTS=r=>[r.body,r.hips,r.torso,r.head,r.aL.u,r.aL.f,r.aR.u,r.aR.f,r.lL.t,r.lL.k,r.lR.t,r.lR.k];
const freeze=r=>[JOINTS(r).map(o=>[o.rotation.x,o.rotation.y,o.rotation.z]),r.hips.position.y,r.body.position.y,r.body.position.z];
const thaw=(r,f,k)=>{JOINTS(r).forEach((o,i)=>{const a=f[0][i];o.rotation.set(mix(a[0],o.rotation.x,k),mix(a[1],o.rotation.y,k),mix(a[2],o.rotation.z,k))});r.hips.position.y=mix(f[1],r.hips.position.y,k);r.body.position.y=mix(f[2],r.body.position.y,k);r.body.position.z=mix(f[3],r.body.position.z,k)};
/* sans alignement connu : le cercle du huddle, ou une formation simple si l'attaque ne se regroupe pas */
function gather(list,off,c,z0,bx){
  if(off&&c.hurry){let o=0,w=0;return list.map(x=>x.g==="O"?[bx+(o++-2)*1.3,z0+.9,PI]:x.g==="Q"?[bx,z0+5,PI]:x.g==="R"?[bx+1.9,z0+5.4,PI]:x.g==="T"?[bx+4,z0+1.1,PI]:[(w++%2?-1:1)*(w<3?19:11),z0+1.2,PI])}
  const cx=clamp(bx*.6,-6,6),cz=off?z0+8.6:z0-6.8,n=list.length-(off?1:0),R0=off?1.62:2.5;let k=0;
  return list.map(x=>{if(off&&x.g==="Q")return[cx,cz-.95,0];const a=off?(-.40+1.80*(k++/(n-1)))*PI:k++/n*2*PI+.4,r=R0*(off?1:.8+.35*((k*7)%5)/5),px=cx+Math.cos(a)*r,pz=cz+.35+Math.sin(a)*r*.85;return[px,pz,Math.atan2(cx-px,cz-(off?.5:0)-pz)]})}
/* audible (s : secondes depuis le début) : le QB se redresse, désigne un côté puis l'autre et tape son casque ; l'attaque tourne la tête vers lui */
function audible(r,o,q,a,s){const span=(a0,a1)=>sm(a0,a0+.18,s)*(1-sm(a1-.18,a1,s)),w=span(0,2.4);if(w<=0)return;
  if(a.w.i!==q.qb){const m=dead.ag.find(k=>k.w&&k.w.i===q.qb);if(!m)return;const d=Math.atan2(m.r.root.position.x-o.position.x,m.r.root.position.z-o.position.z)-o.rotation.y;r.head.rotation.y=mix(r.head.rotation.y,clamp(Math.atan2(Math.sin(d),Math.cos(d)),-1.1,1.1),span(.25,2.1));return}
  const lf=span(.2,1.05),rt=span(.95,1.8),tap=span(1.7,2.4),beat=Math.sin(s*16),point=[-1.45+.12*beat,1.15,-.12,0,1],f=freeze(r);
  limbs(r,0,0,lf>.5?point:null,rt>.5?point:tap>.5?[-2.35,.55,-1.9+.3*beat,.5,1]:null);r.torso.rotation.y=.45*(lf-rt);r.head.rotation.set(-.08,.75*(lf-rt),0);thaw(r,f,w)}
function deadBall(c,dt){
  const p=c.p,kit=t=>api.kits[t]||{fill:"#888",trim:"#fff",text:"#fff"},z0=-p.yard;
  if(!dead){const near=Q&&!Q.still&&!Q.ret&&!Q.place&&!Q.scene;dead={sp:{k:near&&p.down>0&&!c.hurry?"fetch":"done",t:0,w:0},ag:Q&&!Q.still?Q.pl.map((x,i)=>({id:x.i,g:x.g,team:x.t==="O"?cur.offense:cur.defense,r:rigs[i],from:freeze(rigs[i]),k:0,ph:i,sp:0})):[],key:""};if(!dead.ag.length)rigs.forEach(r=>scene.remove(r.root));rigs=[];Q=null;pop.visible=trail.visible=flagO.visible=tee.visible=ring.visible=false;note.style.display="none"}
  if(cur!==p){const turn=!cur||cur.offense!==p.offense||cur.defense!==p.defense;
    if(turn&&cur&&cur.offense===p.defense){for(const a of dead.ag){const o=a.r.root;o.position.set(-o.position.x,0,-100-o.position.z);o.rotation.y+=PI}ball.position.set(-ball.position.x,ball.position.y,-100-ball.position.z)}
    cur=p;dress(p,kit(p.offense),kit(p.defense));dressEnds();if(turn)look=false}
  const key=[p.id,p.offense,p.yard,c.target?c.target.id+"/"+c.target.type:"",!!c.hurry,!!c.show,!c.target&&c.units?[...c.units.O,...c.units.D].map(x=>x.i).join():""].join("|");
  if(dead.key!==key){dead.key=key;const q=dead.q=c.target?prep(c.target):null,bx=dead.bx=q?q.b[0][0]:clamp(c.ballX||0,-3.1,3.1);
    let want=q?q.pl.map((x,i)=>({x,team:x.t==="O"?p.offense:p.defense,num:q.num[i],i,at:q.pre?[...q.pre[i][0],q.head[i][0]]:[...q.pos[i][0],q.head[i][0]]})):[];
    if(!q&&c.units&&!c.show)for(const[t,l]of[["O",c.units.O],["D",c.units.D]]){const team=t==="O"?p.offense:p.defense,num=(kit(team).num)||{},spots=gather(l,t==="O",c,z0,bx);l.forEach((x,i)=>want.push({x,team,num:num[x.i]||0,i:-1,at:spots[i],off:t==="O"}))}
    for(const a of dead.ag)a.w=null;
    for(const w of want){let a=dead.ag.find(a=>!a.w&&a.id===w.x.i&&a.team===w.team);
      if(!a){const s=(w.team===api.away?-1:1)*api.f,o=rig(w.x,w.num,kit(w.team),w.num);o.root.position.set(s*(29.5+Math.random()*2),0,clamp(z0+(Math.random()-.5)*14,-96,-4));a={id:w.x.i,g:w.x.g,team:w.team,r:o,k:1,ph:Math.random()*6,sp:0};dead.ag.push(a)}a.w=w}
    dead.show=!!c.show;if(want.length||c.show)for(const a of dead.ag)if(!a.w){const o=a.r.root.position;a.w={out:true,at:[(a.team===api.away?-1:1)*30.5*api.f,clamp(o.z,-94,-6),0]}}
    for(const a of dead.ag){if(!a.w)a.w={at:[a.r.root.position.x,a.r.root.position.z,a.r.root.rotation.y]};const o=a.r.root.position,d=Math.hypot(a.w.at[0]-o.x,a.w.at[1]-o.z);a.set=0;a.v=q&&!a.w.out?clamp(d/Math.max(.5,(c.eta||4)-.4),2.4,9.4):a.w.out?6:clamp(d/(c.hurry?2.8:3.3),1.8,7.6)}}
  losL.visible=true;losL.position.z=z0;fdL.visible=!!(p.dist&&p.down);fdL.position.z=-Math.min(100,p.yard+(p.dist||0));
  let ready=true;const q=dead.q;
  dead.ag=dead.ag.filter(a=>{const r=a.r,o=r.root,g=a.w.at,dx=g[0]-o.position.x,dz=g[1]-o.position.z,d=Math.hypot(dx,dz);a.k=Math.min(1,a.k+dt/1.1);
    if(a.w.out&&d<.5){scene.remove(o);return false}
    const up=a.from?sm(.45,1,a.k):1,vt=d<.05?0:a.v*Math.min(1,d/.7)*up;a.sp+=clamp(vt-a.sp,-14*dt,10*dt);const st=Math.min(d,a.sp*dt,10.5*(c.real||dt));if(d>1e-4){o.position.x+=dx/d*st;o.position.z+=dz/d*st}
    a.ph+=a.sp*dt*2.9;const here=d<.16&&a.sp<1;if(!here&&!a.w.out)ready=false;
    o.rotation.y=turnTo(o.rotation.y,here||d<.4?g[2]:Math.atan2(dx,dz),1-Math.exp(-dt*(here?6:10)),9*(c.real||dt));o.position.y=0;
    r.body.rotation.set(0,0,0);r.body.position.set(0,0,0);r.hips.rotation.y=0;r.torso.rotation.set(0,0,0);
    const hud=here&&!q&&!c.hurry,qb=a.g==="Q",calm=[.28,.72,-1.7,.9,1],knees=[-.78,.10,-.42,0,1];
    a.h=mix(a.h||0,hud?1:0,1-Math.exp(-dt*5));const L=a.w.off?(qb?[-.95,.25,-1.3,.5,a.h]:[...knees.slice(0,4),a.h]):[...calm.slice(0,4),a.h];
    limbs(r,a.sp,a.ph,L,L,{lean:a.w.off?(qb?.12:.40)*a.h:.03*a.h});r.head.rotation.set((a.w.off&&!qb?-.30:.04)*a.h+Math.sin(performance.now()/800+a.ph)*.04,Math.sin(performance.now()/1700+a.ph*3)*.12*(q?0:1),0);
    if(a.from&&a.k<1)thaw(r,a.from,sm(.15,1,a.k));
    if(q&&a.w.i>=0&&here){a.set=Math.min(1,a.set+dt/.55);const f=freeze(r),x=o.position.x,z=o.position.z,h=o.rotation.y;pose(r,q,a.w.i,-(q.pre?q.pT+.4:.5),dt);const k=sm(0,1,a.set);thaw(r,f,k);o.position.x=mix(x,o.position.x,k);o.position.z=mix(z,o.position.z,k);o.rotation.y=turnTo(h,o.rotation.y,k,9*(c.real||dt));if(a.set<1)ready=false;if(c.aud!=null&&q.pl[a.w.i].t==="O")audible(r,o,q,a,c.aud)}
    return true});
  ball.visible=!c.show;dead.busy=spotter(dt,c,z0,dead.bx,ready&&!!q||c.hurry&&!!q);
  if(!dead.busy){const g=V(dead.bx,.14,z0-(q?.1:0));if(ball.position.distanceTo(g)>1.6)ball.position.copy(g);else ball.position.lerp(g,1-Math.exp(-dt*6));ball.rotation.set(PI/2,0,0)}                // loin : un ballon neuf est posé, il ne traverse pas le terrain tout seul
  if(c.show){losL.visible=fdL.visible=false;showBand(dt)}else if(band)band.show(0,false);
  api.gathered=ready;return dead.ready=ready&&!!q}
/* mi-temps : la fanfare de l'équipe à domicile, au centre du terrain */
let bandT=0;function showBand(dt){const k={...(api.kits[api.home]||{fill:"#888",trim:"#fff",text:"#fff"}),name:api.home},key=[k.name,k.fill,k.trim].join("|");if(!band||bandKey!==key){if(band)band.dispose();band=S.band(scene,k);bandKey=key;bandT=0}bandT+=dt;band.show(bandT,true)}
const SET=typeof RSCENE==="undefined"?[]:RSCENE.KINDS;let scn=null;                 // petites scènes entre deux actions (replay_scenes.js)
/* vues fixes du terrain : derrière la défense, depuis la zone d'en-but, depuis la press box (le coach qui appelle des tribunes). z0 : ligne de scrimmage, b : point suivi */
const FIXED=["def","end","box"],fovW=(p,l,half)=>2*Math.atan(half/p.distanceTo(l)/Math.max(1.05,W/H))*180/PI;
function seat(z0,b){let p,l,fov;
  if(api.cam==="def"){const z=Math.max(-121,Math.min(z0-16.6,b.z-14));p=V(b.x*.4,6.9,z);l=V(b.x*.55,.9,z+22);fov=42}
  else if(api.cam==="end"){p=V(0,17,27);l=V(b.x*.6,.5,Math.min(z0,b.z)-4);fov=fovW(p,l,21)}
  else{p=V(56*api.f,33,-50);l=V(b.x*.35,0,mix(z0,b.z,.7)-3);fov=fovW(p,l,29)}
  return{p,l,fov}}
let flyT=0;function camDead(c,dt,set){const z0=-c.p.yard,bx=dead.bx||0;let p,l,fov=42;
  if(set)({p,l,fov}=set);else
  if(c.show){const a=Math.sin(bandT*.11)*.85,h=10.5+Math.sin(bandT*.17)*4,d=25;p=V(Math.sin(a)*d,h,-50+Math.cos(a)*d);l=V(0,.6,-50);fov=40}else
  if(c.shot==="fly"){const a=flyT*.085-.5;flyT+=dt;p=V(Math.sin(a)*46,27-5*Math.sin(flyT*.09),-50+Math.cos(a)*66);l=V(0,6,-50-Math.cos(a)*16);fov=46}                      // survol du stade : avant-match, fins de quart
  else if(FIXED.includes(api.cam))({p,l,fov}=seat(z0,V(bx,0,z0)));
  else if(c.shot==="coach"){const k=coaches.find(k=>k.team===(c.coach||api.home))||coaches[0],o=k.root.position;p=V(o.x-k.side*4.0,1.8,o.z+1.7);l=V(o.x,1.72,o.z);fov=36}
  else if(c.shot==="huddle"){const a=Math.sin(performance.now()/9000)*.5;p=V(bx*.6+Math.sin(a)*8.5,3.5,z0+8.6+Math.cos(a)*7.2);l=V(bx*.6,.9,z0+7);fov=40}
  else if(api.cam==="tv"){p=V(31*api.f,14,z0+1.5);l=V(bx*.6,.4,z0-2);fov=27}
  else if(api.cam==="ground"){p=V(bx+2.6,1.55,z0+10.3);l=V(bx-.3,1.15,z0-4);fov=50}
  else{p=V(bx*.4,6.9,z0+16.6);l=V(bx*.55,.9,z0-5.5)}
  if(W/H<1.05)fov*=1.25;const o=p.sub(l).multiplyScalar(api.zoom),s=new T.Spherical().setFromVector3(o);s.theta+=api.yaw;s.phi=clamp(s.phi+api.pitch,.12,1.53);o.setFromSpherical(s).add(l);o.y=Math.max(.35,o.y);if(o.y<16){o.x=clamp(o.x,-37,37);o.z=clamp(o.z,-121,21)}
  if(!look||dead.shot!==c.shot&&["coach","show","fly",...SET].some(k=>k===c.shot||k===dead.shot)||SET.includes(c.shot)&&dead.sk!==c.sceneKey||c.shot==="coach"&&dead.who!==c.coach){look=true;cp=cp||V();ct=ct||V();cp.copy(o);ct.copy(l)}else{const k=1-Math.exp(-dt*2.6);cp.lerp(o,k);ct.lerp(l,k)}dead.shot=c.shot;dead.who=c.coach;dead.sk=c.sceneKey;
  camera.position.copy(cp);camera.fov=fov;camera.aspect=W/H;camera.updateProjectionMatrix();camera.lookAt(ct)}

/* ---------- caméra ---------- */
/* angle du gros plan sur le marqueur : de face, du côté où personne ne le cache */
function tdAngle(q){if(q.tda===undefined){const m=rigs[q.last].root,o=m.position;let best=-1;for(const d of[-.6,.6,-1.2,1.2,0]){const a=m.rotation.y+d+.35,dx=Math.sin(a),dz=Math.cos(a);let free=9;rigs.forEach((r,i)=>{if(i===q.last)return;const x=r.root.position.x-o.x,z=r.root.position.z-o.z,f=x*dx+z*dz;if(f>-.4&&f<5.5)free=Math.min(free,Math.abs(x*dz-z*dx))});if(free>best+.15){best=free;q.tda=a-.2}}}return q.tda}
/* ---------- caméras des ralentis (replay_director.js) ---------- : posées près du moment clé, là où personne ne bouche la vue */
const shotAt=(q,i,t)=>{const k=clamp(t/q.dt,0,q.n-1),a=Math.floor(k),b=Math.min(q.n-1,a+1),u=k-a,A=q.pos[i][a],B=q.pos[i][b];return[mix(A[0],B[0],u),mix(A[1],B[1],u)]};
function spot(q,s,dist,list,face){const[x,z]=shotAt(q,s.who,s.key);let best=null,top=-9;for(const d of list){const a=face+d,sx=Math.sin(a),cz=Math.cos(a),X=x+sx*dist,Z=z+cz*dist;if(Math.abs(X)>35||Z>19||Z<-119)continue;let free=3;
    for(const tt of[s.key-.35,s.key,s.key+.4])for(let i=0;i<q.pl.length;i++){if(i===s.who)continue;const[px,pz]=shotAt(q,i,tt),dx=px-x,dz=pz-z,f=dx*sx+dz*cz;if(f>.5&&f<dist+1.5)free=Math.min(free,Math.abs(dx*cz-dz*sx))}
    if(free>top+.12){top=free;best=[X,Z]}}return best||[x+Math.sin(face)*dist,z+Math.cos(face)*dist]}
function shotCam(q,s,t){const b=ball.position,me=s.who>=0?rigs[s.who].root.position:b,G0=q.how==="touchdown"?Math.sign(shotAt(q,q.last>=0?q.last:s.who,q.end)[1]+50)*50-50:-100;                    // ligne de but visée
  if(s.k==="qb"){if(!s.at){const[x,z]=shotAt(q,s.who,q.th?q.th.t:0);s.at=[x,z+(q.ret?-1:1)*4.6]}return{p:V(s.at[0]+.9,2.45,s.at[1]),l:V(b.x,Math.min(b.y,4)*.7+.4,b.z),fov:46}}
  if(s.k==="low"){if(!s.at){const k=clamp(Math.round(s.key/q.dt),0,q.n-1);s.at=spot(q,s,4.5,[.5,-.5,1.1,-1.1,1.9,-1.9,0,2.7],q.head[s.who][k])}return{p:V(s.at[0],.75,s.at[1]),l:V(mix(me.x,b.x,.25),clamp(mix(1.25,b.y,.3),.7,2.2),mix(me.z,b.z,.25)),fov:45}}
  if(s.k==="goal"){if(!s.at){const[x,z]=shotAt(q,s.who,q.end),sd=x>0?1:-1,out=G0>-50?1:-1;s.at=[clamp(x+sd*5.5,-FW/2-2.5,FW/2+2.5),clamp(Math.abs(z-G0)<9?z+out*3.6:G0+out*3.6,-117,17)]}return{p:V(s.at[0],1.15,s.at[1]),l:V(me.x,1.2,me.z),fov:42}}
  if(s.k==="sky"){const d=q.ret?-1:1;return{p:V(b.x*.8,15.5,b.z+9*d),l:V(b.x,.8,b.z-2.5*d),fov:44}}
  if(s.k==="post")return{p:V(0,4.5,-119),l:V(b.x*.6,2+b.y*.42,Math.max(b.z,-104)),fov:46};
  const sd=me.x>0?1:-1;return{p:V(clamp(me.x+sd*7.5,-FW/2-3,FW/2+3),1.7,me.z-1.6),l:V(me.x,1.2,me.z-.6),fov:41}}
let cp,ct;function cam(q,t,dt){cp=cp||V();ct=ct||V();const b=q?ball.position:V(0,1,-cur.yard),z0=-(q?q.los:cur.yard),asp=W/H,ax=Math.abs(b.x),bx=Math.sign(b.x)*(asp<1.05?.96*ax:.55*Math.min(ax,10)+.95*Math.max(0,ax-10));let p,l,fov=42;                     // écran en hauteur : on reste dans l'axe du ballon, sinon il sort du cadre
 
  if(api.shot&&q)({p,l,fov}=shotCam(q,api.shot,t));
  else if(api.foul&&q&&q.fl&&rigs[q.fl.p]){const u=rigs[q.fl.p].root.position,w=(rigs[q.fl.on]||rigs[q.fl.p]).root.position,mx=(u.x+w.x)/2,mz=(u.z+w.z)/2,dx=w.x-u.x,dz=w.z-u.z,dd=Math.hypot(dx,dz)||1,sd=mx>0?-1:1,nx=-dz/dd,nz=dx/dd,s=(nx*sd+nz*.9)>=0?1:-1;           // ralenti d'une faute : de profil, tout près des deux joueurs
    p=V(mx+nx*s*4.6,2.1,mz+nz*s*4.6);l=V(mx,1.0,mz);fov=38}
  else if(api.cam==="tv"){p=V(31*api.f,14,b.z+1.5);l=V(b.x*.75,.4,b.z-3);fov=27}
  else if(api.cam==="ground"&&q){const h=q.holder(Math.max(t,0)),i=api.focus!==undefined?api.focus:t<0&&q.qb>=0?q.qb:h>=0?h:q.reach.length?q.reach[0]:q.last>=0?q.last:0,o=rigs[i].root.position;p=V(o.x+2.6,1.55,o.z+5.3);l=V(o.x-.3,1.15,o.z-4);fov=50;if(api.focus!==undefined){p=V(o.x+3.9,2.3,o.z+2.4);l=V(o.x,.95,o.z);fov=34}}
  else if(FIXED.includes(api.cam))({p,l,fov}=seat(z0,b));
  else if(q&&q.ret){const k=clamp(Math.round(q.landT/q.dt),0,q.n-1),far=q.b[k][1]+13,z=t<q.landT?far:mix(far,b.z+13,sm(0,.8,t-q.landT)),d=Math.max(12,z-b.z);p=V(b.x*.7,7,Math.min(z,20.5));l=V(b.x*.85,Math.max(.9,b.y*.8),b.z-(t<q.landT?0:5));fov=clamp(840/d,19,42)}
  else{const d=Math.max(0,z0-b.z),lag=.28*Math.min(d,8)+.04*Math.max(0,d-8);p=V(bx*.7,6.9+Math.min(2.1,d*.11),b.z<z0?b.z+16.6+lag:z0+16.6);l=V(bx,.9,Math.min(z0-5.5,b.z-5));
    if(!q||t<1.1){const u=q?1-sm(.25,1.1,t):1,wd=clamp(1.75/asp,.9,1.25);p.y=mix(p.y,9.2,u);p.z=mix(p.z,z0+23.5*wd,u);fov=mix(fov,51,u)}                                                  // au snap, plan large : on voit tout l'alignement, receveurs extérieurs compris, puis la caméra se rapproche
    if(q&&!q.th&&t>0){const h=q.holder(t);if(h>=0&&h!==q.qb){const u=1-sm(7,15,d);p.y=mix(p.y,11.2,u);p.z=mix(p.z,b.z+13.2,u);l.z=mix(l.z,b.z-2.6,u)}}                                 // course : une fois le ballon donné, la caméra monte et regarde par-dessus les bloqueurs, sinon la ligne cache le porteur
    if(q&&q.fum&&t>q.fum.t){const u=sm(0,.35,t-q.fum.t)*(q.fum.pile?1:1-sm(.1,.9,t-q.fum.rec));p.lerp(V(b.x*.7,6.4,b.z+7.4),u);l.lerp(V(b.x,.4,b.z-.3),u)}                       // ballon par terre : la caméra descend près de la mêlée
    if(q&&(q.got&&(q.got.type==="interception"||q.fgr)&&t>q.got.t||q.fum&&!q.fum.pile&&t>q.fum.rec)){const u=sm(0,1.1,t-(q.fum?q.fum.rec:q.got.t));p.z=mix(p.z,Math.min(20.5,b.z+15),u);l.z=mix(l.z,b.z-3,u)}}               // plus l'action s'éloigne, plus la caméra la rattrape
  if(api.shot||FIXED.includes(api.cam));else if(q&&q.place&&!(q.fgr&&t>q.got.t)&&api.cam!=="ground"){const z=Math.min(z0+19.5,b.z+17);p=V(b.x*.35,6.4+Math.max(0,b.y*.25),Math.max(z,-88));l=V(b.x*.7,2.2+b.y*.35,Math.min(z0-9,b.z-10));fov=40}
  else if(q&&q.how==="touchdown"&&t>q.end+.75&&q.last>=0){const o=rigs[q.last].root.position,a=tdAngle(q)+(t-q.end)*.18;p=V(o.x+Math.sin(a)*4.8,1.7,o.z+Math.cos(a)*4.8);l=V(o.x,1.25,o.z);fov=44}                      // touchdown : gros plan sur le marqueur
  if(asp<1.05)fov*=api.cam==="tv"?1.7:1.25;const o=p.sub(l).multiplyScalar(api.zoom),s=new T.Spherical().setFromVector3(o);s.theta+=api.yaw;s.phi=clamp(s.phi+api.pitch,.12,1.53);o.setFromSpherical(s).add(l);o.y=Math.max(.35,o.y);if(o.y<16){o.x=clamp(o.x,-37,37);o.z=clamp(o.z,-121,21)}
  if(!look){look=true;cp.copy(o);ct.copy(l)}else{const k=1-Math.exp(-dt*(api.cam==="ground"?7:5));cp.lerp(o,k);ct.lerp(l,k)}
  camera.position.copy(cp);camera.position.x+=(Math.random()-.5)*shake;camera.position.y+=(Math.random()-.5)*shake;shake*=Math.exp(-dt*7);camera.fov=fov;camera.aspect=asp;camera.updateProjectionMatrix();camera.lookAt(ct)}

/* ---------- interface avec match.js ---------- */
let libP=null;const lib=()=>libP||(libP=new Promise(done=>{const s=document.createElement("script");s.src="/static/js/vendor/three.min.js";s.onerror=()=>done(false);s.onload=()=>{T=window.THREE;if(T.ColorManagement){T.ColorManagement.enabled=true;T.ColorManagement.legacyMode=false}S=r3dStage(T);done(true)};document.head.appendChild(s)}));
/* portrait en figurine (fiche joueur) : la même tête et le même maillot que sur le terrain, sans charger le stade. Rend une image, ou null sans WebGL */
let studio=null;const shots=new Map();
/* écran géant : le visage est dessiné une fois, l'écran le montre dès qu'il est prêt */
const mug={};api.board=d=>{if(!St||!St.board)return;let img=null;if(d.face){const f=d.face,k=f.team+f.id;if(mug[k]===undefined){mug[k]=null;const kit=api.kits[f.team]||{};api.portrait({QB:"Q",RB:"R",WR:"W",TE:"T",OL:"O",DL:"D",LB:"L",CB:"C",S:"S"}[f.group]||"K",(kit.num||{})[f.id]||0,kit,200,"bare",(kit.look||{})[f.id]).then(u=>{if(u){const i=new Image();i.onload=()=>mug[k]=i;i.src=u}})}img=mug[k]}St.board(d,img)};
api.portrait=async(g,num,kit,px=264,type="bare",me=null)=>{const host=type.startsWith("host"),key=[g,num,kit.fill,kit.trim,kit.text,type,me].join("|");if(me)kit={...kit,me};if(shots.has(key))return shots.get(key);if(!await lib())return null;
  try{if(!studio){const r=new T.WebGLRenderer({antialias:true,alpha:true,preserveDrawingBuffer:true});r.outputEncoding=T.sRGBEncoding;r.toneMapping=T.ACESFilmicToneMapping;r.toneMappingExposure=1.15;const sc=new T.Scene(),key=new T.DirectionalLight(0xfff4e0,.95),rim=new T.DirectionalLight(0xa9b8ff,.7);key.position.set(-2,3,4);rim.position.set(3,2,-3);sc.add(new T.HemisphereLight(0xe2e6ff,0x8a8f7a,.62),key,rim);studio={r,sc,cam:new T.PerspectiveCamera(26,1,.1,20)}}
    const o=S.rig({g},num,kit,host?5:num,type);o.root.rotation.y=-.42;o.torso.rotation.x=.03;o.head.rotation.y=.2;o.aL.u.rotation.set(-.15,0,.32);o.aR.u.rotation.set(-.15,0,-.32);o.aL.f.rotation.x=o.aR.f.rotation.x=-.5;o.hips.position.y=.64;if(host){o.root.rotation.y=.16;o.head.rotation.y=-.1;o.aL.u.rotation.set(-.62,0,.12);o.aR.u.rotation.set(-.62,0,-.12);o.aL.f.rotation.set(-1.05,0,-.5);o.aR.f.rotation.set(-1.05,0,.5)}studio.sc.add(o.root);
    studio.r.setSize(px,px,false);studio.cam.position.set(0,1.5,3.8);studio.cam.lookAt(0,1.33,0);studio.r.render(studio.sc,studio.cam);const u=studio.r.domElement.toDataURL("image/png");studio.sc.remove(o.root);shots.set(key,u);return u}catch(e){console.warn("portrait",e);return null}};
api.load=()=>loading||(loading=lib().then(ok=>new Promise(done=>{if(!ok){api.ok=false;return done(false)}
  (()=>{try{build();note=document.createElement("div");note.style.cssText="position:absolute;left:0;right:0;bottom:0;padding:12px 16px;background:rgba(0,0,0,.6);color:#fff;font-size:15px;text-align:center;display:none";api.ok=true}catch(e){console.warn("3D replay unavailable",e);api.ok=false}done(api.ok)})()})));
/* nom du porteur (ou de celui qui finit au sol), posé au-dessus de sa tête */
let tag=null,tagKey="";
const surname=n=>{const w=String(n||"").split(/\s+/),c=w.filter(x=>x.length>1&&x===x.toUpperCase());return(c.length?c:w.slice(-1)).join(" ")};
function nameTag(box,q,t){if(!tag){tag=document.createElement("div");tag.className="r3tag"}if(tag.parentNode!==box)box.append(tag);
  let i=-1;if(q&&!q.still&&t>.6)i=t>q.end+.05?(t<q.end+2.2?(q.final>=0?q.final:q.how==="touchdown"||q.how==="out_of_bounds"?q.last:-1):-1):q.holder(t);
  if(i===undefined||i<0||i===q.qb&&t<q.end&&!q.scr||!rigs[i]||!q.pl[i].n){if(tagKey){tag.style.display="none";tagKey=""}return}
  const o=rigs[i].root.position,v=V(o.x,t>q.end&&q.how==="tackled"?1.45:2.55,o.z).project(camera);if(v.z>1||Math.abs(v.x)>1.1||Math.abs(v.y)>1.1){tag.style.display="none";tagKey="";return}
  const x=q.pl[i],k=api.kits[x.t==="O"?cur.offense:cur.defense]||{fill:"#223",text:"#fff"},key=cur.id+"|"+i;if(key!==tagKey){tagKey=key;tag.textContent=(q.num[i]?q.num[i]+" ":"")+surname(x.n);tag.style.background=k.fill;tag.style.color=k.text;tag.style.display="block"}
  tag.style.transform=`translate(-50%,-100%) translate(${((v.x+1)/2*W).toFixed(1)}px,${((1-v.y)/2*H).toFixed(1)}px)`}
/* la caméra change de place d'un coup : un court fondu, comme une coupe à la télévision */
let fadeEl=null,seen=false;function fade(box){if(!seen){seen=true;return}if(!fadeEl){fadeEl=document.createElement("div");fadeEl.className="r3fade"}if(fadeEl.parentNode!==box)box.append(fadeEl);fadeEl.style.animation="none";void fadeEl.offsetWidth;fadeEl.style.animation=""}
/* un seul canvas (et un seul contexte WebGL) pour toute la partie : on le remet dans la carte à chaque nouvel affichage */
api.weather=k=>{api.wx=k;if(St)St.weather(k)};
api.mount=box=>{if(canvas.parentNode!==box){box.append(canvas,note);W=0}};
api.view=k=>{api.cam=k;api.yaw=api.pitch=0;api.zoom=1;look=false};
api.restart=()=>{look=false};
/* ce que le public fête : l'équipe, la force et la durée ; un arrêt sur 3e ou 4e essai compte aussi */
let joy=null,waveAt=0,waveOn=0;
function joyOf(q,p){const o=p.offense,d=p.defense;if(q.good)return p.type==="extra_point"?q.good.type==="good"?[o,.5,1.5]:[d,.8,2]:[q.good.type==="good"?o:d,1,4];if(p.hl==="td"||p.hl==="turnover")return[q.cheer==="O"?o:d,1,7];if(p.hl==="sack"||p.hl==="big"||p.spec)return[p.hl==="sack"?d:o,.8,3.5];
  if(p.down>=3&&!p.first&&["run","pass","sack","scramble"].includes(p.type))return[d,.65,2.5];return p.first&&["run","pass","scramble"].includes(p.type)?[o,.35,1.5]:null}
const humor=(p,now)=>typeof RCROWD==="undefined"?null:RCROWD.mood(p,api.home,joy&&now<joy.until?joy.team:"",joy?joy.big:1);
/* la ola : entre deux actions, en 2e ou 3e quart-temps, quand la maison mène ; quelques fois par match */
function ola(p,now){if(now<waveOn)return true;const s=p&&(p.score||p.before);if(!s||!api.home||joy&&now<joy.until||now<waveAt||(p.q!==2&&p.q!==3))return false;const a=p.offense===api.home?p.defense:p.offense;if((s[api.home]||0)-(s[a]||0)<4){waveAt=now+20;return false}waveAt=now+240;waveOn=now+RCROWD.WAVE*1.5;return true}
api.crowd=()=>St&&St.crowd&&St.crowd()?St.crowd().state():null;
api.draw=(box,p,kitO,kitD,t,dt,bump)=>{api.mount(box);const w=box.clientWidth,h=box.clientHeight;if(!w||!h)return;if(w!==W||h!==H){W=w;H=h;R.setSize(w,h,false)}
  if(scn&&scn.on){scn.stop();coaches.forEach(k=>k.root.visible=true)}
  if(cur!==p)load(p,kitO,kitD);note.style.display=Q?"none":"block";if(!Q&&note.textContent!==p.text)note.textContent=p.text;
  if(Q){const e=Q.end,put=(m,k)=>{if(m&&bump(m.t))RSND.play(k)};const tense=(humor(p,performance.now()/1000)||{}).noise||0;RSND.live(Q.still?.05:(t<0?api.loud||.09:t>e&&Q.cheer?.22:.13)+.06*tense);
    if(!Q.still){if(!Q.ret&&Q.scene!=="penalty"&&bump(0))RSND.play("snap");put(Q.kick,"kick");put(Q.blk,"hit");put(Q.got,"catch");put(Q.flag,"flag");if(Q.final>=0)put(Q.contact||{t:e},"hit");if(Q.fum){put(Q.fum,"hit");put({t:Q.fum.rec},"catch");if(Q.contact)put({t:e},"hit")}if(!Q.flag&&bump(e+.22))RSND.play("whistle");
      const good=Q.good&&Q.good.type==="good";if(bump(e+.12)&&(Q.cheer||Q.good)){const h=(Q.cheer?Q.cheer==="O":good)?p.offense:p.defense;RSND.play(!api.home||h===api.home?"cheer":"groan")}}}
  if(Q&&Q.fum&&bump(Q.fum.t)){shake=.3;RHUD.announce("FUMBLE!",kitD.fill,kitD.text,1.5)}
  RHUD.draw(box,p,api.home,api.away,api.kits,Q?t:0,Q?Q.end:1e9);
  const first=!look;if(first)fade(box);if(Q){if(bump(Q.contact?Q.contact.t:Q.end)&&Q.final>=0)shake=.22;if(Q.still)t=Q.pre?Math.min(0,performance.now()/1000%(Q.pT+1.8)-Q.pT-.4)-1e-3:-.5;rigs.forEach((r,i)=>pose(r,Q,i,t,dt));placeBall(Q,t)}
  sideline(Q,t,dt,first);{const now=performance.now()/1000,won=Q&&!Q.still&&t>Q.end+.1?joyOf(Q,p):null;if(won)joy={team:won[0],big:won[1],until:now+won[2]};St.tick(now,Q&&Q.cheer?sm(Q.end,Q.end+.4,t):0,humor(p,now))}
  cam(Q,t,dt);posts[0].visible=camera.position.z<7;posts[1].visible=camera.position.z>-107||!!api.shot&&api.shot.k==="post";if(Q){fx(Q,t);rigs.forEach(r=>r.root.visible=r.root.position.distanceTo(camera.position)>3.4)}                 // une tête collée à l'objectif cacherait l'action
  const f=Q?ball.position:ct;sun.target.position.set(f.x,0,f.z);sun.position.set(f.x-12,34,f.z+14);nameTag(box,Q,t);if(!api.blind){R.render(scene,camera);meter()}};
/* les poteaux les plus proches de l'objectif sont cachés : ils barreraient l'écran sur les retours et près de l'en-but */
/* une image entre deux actions ; retourne true quand les 22 joueurs sont en place */
api.dead=(box,c,dt)=>{api.mount(box);const w=box.clientWidth,h=box.clientHeight;if(!w||!h)return false;if(w!==W||h!==H){W=w;H=h;R.setSize(w,h,false)}
  RSND.live(c.quiet?.05:c.loud||.10);if(c.show)RSND.band(bandT);if(tagKey)nameTag(box,null,0);const first=!look,shot0=dead&&dead.shot,ok=deadBall(c,dt);if(first||c.sceneKey&&dead&&dead.sk!==undefined&&dead.sk!==c.sceneKey||shot0!==c.shot&&(["coach","show",...SET].some(k=>k===c.shot||k===shot0))&&shot0!==undefined)fade(box);RHUD.draw(box,c.p,api.home,api.away,api.kits,0,1e9);sideline(null,0,dt,first);{const now=performance.now()/1000;St.tick(now,0,{...humor(c.p,now),wave:ola(c.p,now)})}
  const act=SET.includes(c.shot);if(act&&!scn)scn=RSCENE.make(T,S,scene,{rig,limbs,mix,sm,V,coaches:()=>coaches,kit:t=>api.kits[t]||{fill:"#888",trim:"#fff",text:"#fff"}});const set=scn?scn.step({...c,key:c.sceneKey},dt):null;camDead(c,dt,set);posts[0].visible=camera.position.z<7;posts[1].visible=camera.position.z>-107;
  if(c.shot==="coach"||act){for(const o of[...crew,...gang])o.root.visible=false;for(const o of[ch.box,ch.rear,ch.front,ch.line])o.visible=false}
  for(const a of dead.ag)a.r.root.visible=!act&&a.r.root.position.distanceTo(camera.position)>1.6;if(act){ball.visible=losL.visible=fdL.visible=false}coaches.forEach(k=>k.root.visible=!act||c.shot==="react"&&k.team===c.coach||c.shot==="shake"||c.shot==="title"&&k.team===c.coach);
  const f=c.shot==="coach"||act||c.show?ct:V(dead.bx||0,0,-c.p.yard);sun.target.position.set(f.x,0,f.z);sun.position.set(f.x-12,34,f.z+14);if(!api.blind){R.render(scene,camera);meter()}return ok};
api.reset=()=>{if(scn)scn.stop();joy=null;api.shot=null;if(dead){dead.ag.forEach(a=>scene.remove(a.r.root));dead=null}if(band)band.show(0,false);rigs.forEach(r=>scene.remove(r.root));rigs=[];cur=Q=null;look=seen=false};
api.endOf=p=>{const n=p.trace?p.trace.frames.length*p.trace.dt:0;return cur===p&&Q?Q.end:n};
api.phase=()=>dead&&dead.sp?dead.sp.k:"";                                        // où en est le ballon entre deux actions (tests)
api.world=()=>({scene,camera,R,stage:St});                                         // contrôles automatiques
api.stats=()=>({calls:R.info.render.calls,tris:R.info.render.triangles,geos:R.info.memory.geometries,tex:R.info.memory.textures,Q,rigs,ball,dead,camera});
return api})();
