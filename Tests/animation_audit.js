/* Contrôle automatique des animations du moteur 3D (Tests/test_animations_3d.py) : rejoue une action image par image, sans la dessiner, et relève ce qui ne peut pas arriver :
   joueur qui saute ou pivote d un coup, mal tourné avant le snap, qui court à reculons ; ballon qui saute ou loin de son porteur ; corps imbriqués. */
window.AUD=(p,kits,o={})=>{const b=document.getElementById('bx'),no=()=>false,R=[],PI=Math.PI,H=o.dt||1/30;R3D.blind=1;R3D.reset();
 const ad=(a,b)=>{let d=(a-b)%(2*PI);if(d>PI)d-=2*PI;if(d<-PI)d+=2*PI;return d};
 const D=t=>R3D.draw(b,p,kits[p.offense],kits[p.defense],t,H,no);
 const lead=R3D.lead(p);D(-lead);const S=R3D.stats(),q=S.Q;if(!q)return R;const N=q.N,V=new THREE.Vector3(),add=(k,t,i,v,x)=>R.push({k,t:+t.toFixed(2),who:i>=0?q.pl[i].t+q.pl[i].l:'',i,v:+(+v).toFixed(2),x});
 const tail=R3D.tail(p),end=q.T+tail-.05;let P=null,B=null,Hd=-2,bv=0;const moon=new Array(N).fill(0),stuck={};
 const fly=t=>q.th&&t>=q.th.t-.04&&t<=(q.landT||q.T)+.12||q.kick&&t>=q.kick.t-.05&&t<=(q.landT||q.T)+.1||q.dead&&t>=q.landT-.05||q.good||q.blk&&t>=q.blk.t-.1||q.fum&&t>=q.fum.t-.04&&t<=q.fum.rec+.12;
 for(let t=-lead;t<end;t+=H){D(t);const rg=R3D.stats().rigs,bl=S.ball.position;const cur=rg.map(r=>({x:r.root.position.x,z:r.root.position.z,h:r.root.rotation.y,by:r.body.rotation.x}));
  const h=q.holder(Math.max(0,t));
  if(P){cur.forEach((c,i)=>{const d=Math.hypot(c.x-P[i].x,c.z-P[i].z)/H;if(d>12.5)add('saut',t,i,d);
     const w=Math.abs(ad(c.h,P[i].h))/H,spin=q.moves.some(m=>m.p===i&&m.spin&&t>m.t-.3&&t<m.t+.4);if(w>14&&!spin)add('pivot',t,i,w);
     const shoved=q.ct&&t>q.ct.t-.1&&(i===q.tk||q.ct.help.includes(i));             /* repoussé par le porteur : il recule en s'arc-boutant, c'est voulu */
     if(t>0&&t<q.end&&d>3.2&&!shoved&&Math.abs(c.by)<.3){const mv=Math.atan2(c.x-P[i].x,c.z-P[i].z),k=Math.min(q.n-1,Math.max(0,Math.round(t/q.dt)));const off=Math.abs(ad(mv,c.h));if(off>1.9&&!(q.back[i][k]>.5)||off>2.2&&d>6.2){moon[i]+=H}else{if(moon[i]>.3)add('moonwalk',t,i,moon[i],d.toFixed(1));moon[i]=0}}else{if(moon[i]>.3)add('moonwalk',t,i,moon[i]);moon[i]=0}});
    const bd=[bl.x-B.x,bl.y-B.y,bl.z-B.z],bs=Math.hypot(...bd)/H;if(t>0&&!fly(t)&&bs>17&&!(t<.56&&q.kt!=='ko'))add('ballon-saut',t,h,bs,h!==Hd?'porteur '+Hd+'>'+h:'');if(bs>48&&t>.55)add('ballon-tele',t,h,bs)}
  if(t<=0.001&&t>-lead+.2&&!q.pre&&!q.ret){cur.forEach((c,i)=>{if(i===q.kk||i===q.hold)return;const want=q.pl[i].t==='O'?PI:0,o=Math.abs(ad(c.h,want));if(o>.75&&!stuck[i]){stuck[i]=1;add('mal-tourné',t,i,o*57.3)}})}
  if(h>=0&&t>.45&&!fly(t)&&t<q.end){const c=cur[h];const d=Math.hypot(bl.x-c.x,bl.z-c.z);if(d>(q.spec&&q.spec.i===h||q.fum&&q.fum.rb===h&&t<q.fum.rec+.6?1.4:1.05))add('ballon-loin',t,h,d)}
  if(t>0&&t<q.end){for(let i=0;i<N;i++)for(let j=i+1;j<N;j++){const d=Math.hypot(cur[i].x-cur[j].x,cur[i].z-cur[j].z);if(d<.42){const k='s'+i+'_'+j;stuck[k]=(stuck[k]||0)+H;if(stuck[k]>.35&&stuck[k]<.35+H*1.5)add('imbriqués',t,i,d,q.pl[j].t+q.pl[j].l)}}}
  P=cur;B=bl.clone();Hd=h}
 return R};
