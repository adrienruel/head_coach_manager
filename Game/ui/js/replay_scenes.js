/* ---------- replay 3D : petites scènes entre deux actions ----------
   duo    deux joueurs face à face au centre du terrain, avant le coup d'envoi
   hero   un joueur seul (retour de blessure, joueur du match)
   react  le banc et le coach après un gros moment : la joie d'un côté, la grimace de l'autre
   family quelqu'un qui compte pour un joueur, au premier rang, avec sa pancarte
   shake  la poignée de main des deux coachs à la fin
   title  le trophée, les confettis et toute l'équipe
   Les figurines n'existent que le temps de la scène. Rien ne touche au match. h : ce que le moteur prête (rig, limbs, kits, coachs, mix, sm, canvas). */
const RSCENE=(()=>{
  const PI=Math.PI,KINDS=["duo","hero","react","family","shake","title"],rnd=(i,k=1)=>{const x=Math.sin(i*127.1+k*311.7)*43758.5;return x-Math.floor(x)};
  const CROSS=[-.62,.10,-1.42,1.05,1],UP=[-2.75,.62,-.18,0,1],CALM=[-.05,.22,-.35,0,1],HEAD=[-2.55,.35,-2.0,.55,1],CLAP=s=>[-1.05,-.02+.10*s,-1.05,-.35+.35*s,1],FIST=[-2.75,.58,-.30,0,1],HOLD=[-.95,-.05,-1.15,-.12,1];
  const RANK=["O","D","L","W","T","C","S","R"];
  function make(T,S,scene,h){
    const {mix,sm,V}=h;let cur=null,u=0,A=[],X=[];
    const man=(x,num,kit,i,type,at,rot)=>{const r=h.rig(x,num,kit,i,type);r.root.position.set(at[0],at[2]||0,at[1]);r.root.rotation.y=rot;const a={r,i,at,rot,ph:rnd(i)*6};A.push(a);return a};
    const add=o=>{scene.add(o);X.push(o);return o};
    const stand=(a,L,G,o)=>{h.limbs(a.r,0,0,L,G,o);const y=a.at[2]||0;a.r.root.position.y=y};
    const look=(a,x,y)=>a.r.head.rotation.set(x||0,y||0,0);
    /* pancarte ou panneau : un canvas à plat */
    function board(w,hh,px,draw){const cv=document.createElement("canvas");cv.width=px;cv.height=Math.round(px*hh/w);draw(cv.getContext("2d"),cv.width,cv.height);const t=new T.CanvasTexture(cv);t.encoding=T.sRGBEncoding;t.anisotropy=4;const m=new T.Mesh(new T.PlaneGeometry(w,hh),new T.MeshBasicMaterial({map:t,side:T.DoubleSide,toneMapped:false}));m.userData.own=1;return m}
    function trophy(){const g=new T.Group(),M=new T.MeshStandardMaterial({color:0xdfe4ea,metalness:.35,roughness:.28,emissive:0x59606a}),add=(ge,p,s,r)=>{const m=new T.Mesh(ge,M);m.position.set(...p);if(s)m.scale.set(...s);if(r)m.rotation.set(...r);m.castShadow=true;m.userData.own=1;g.add(m)};
      add(new T.CylinderGeometry(.05,.15,.42,3),[0,.21,0]);add(new T.SphereGeometry(.13,18,12),[0,.52,0],[.85,.85,1.55],[-.5,0,0]);return g}
    function confetti(cols){const n=520,g=new T.PlaneGeometry(.10,.17),m=new T.InstancedMesh(g,new T.MeshBasicMaterial({side:T.DoubleSide}),n),c=new T.Color();m.frustumCulled=false;m.userData.own=1;for(let i=0;i<n;i++)m.setColorAt(i,c.set(cols[i%cols.length]));m.userData.o=new T.Object3D();return add(m)}
    function rain(m,u){const o=m.userData.o;for(let i=0;i<m.count;i++){const fall=.9+rnd(i,2)*.9,H=11,y=H-((u*fall+rnd(i,3)*H)%H);o.position.set((rnd(i,4)-.5)*20+Math.sin(u*1.4+i)*.5,y,-50+(rnd(i,5)-.5)*20+Math.cos(u*1.1+i)*.5);o.rotation.set(u*(2+rnd(i,6)*4),i,u*(1+rnd(i,7)*3));o.updateMatrix();m.setMatrixAt(i,o.matrix)}m.instanceMatrix.needsUpdate=true}
    const coach=t=>h.coaches().find(c=>c.team===t)||h.coaches()[0];

    function stop(){if(!cur)return;for(const a of A)scene.remove(a.r.root);for(const o of X){scene.remove(o);o.traverse(m=>{if(m.userData.own){m.geometry.dispose();if(m.material.map)m.material.map.dispose();m.material.dispose()}})}A=[];X=[];
      if(cur.shot==="shake"||cur.shot==="title")h.coaches().forEach(c=>c.root.position.x=c.side*29.4);cur=null}
    function start(c){stop();cur=c;u=0;const K=c.cast||[],kit=t=>h.kit(t),k0=kit(K[0]&&K[0].team||c.coach);
      if(c.shot==="duo")K.slice(0,2).forEach((p,i)=>man({g:p.g,i:p.id},p.num,kit(p.team),p.num,"player",[i?1.0:-1.0,-50],i?-PI/2:PI/2));
      else if(c.shot==="hero"){const p=K[0];man({g:p.g,i:p.id},p.num,k0,p.num,c.bare?"bare":"player",[0,-50],0);if(c.pals)for(let i=0;i<4;i++)man({g:RANK[i*2]},(p.num*7+i*13)%89+1,k0,i*5+p.num,"player",[(i%2?1:-1)*(1.35+.75*(i>1)),-51.2-.5*(i>1)],0)}
      else if(c.shot==="react"){const o=coach(c.coach).root.position,s=coach(c.coach).side;for(let i=0;i<6;i++)man({g:RANK[(i*3+1)%8]},(i*17+(c.n||0)*7)%89+1,k0,i*3+(c.n||0),i%3===1?"bare":"player",[s*(30.2+(i%2)*.9),o.z+(i-2.5)*1.15+(i>2?.55:-.55)],-s*PI/2)}
      else if(c.shot==="family"){const s=coach(K[0].team).side,p=K[0],nm=String(p.name||"").split(" ").slice(-1)[0].toUpperCase();
        for(let i=0;i<3;i++){const a=man({g:"S"},p.num,k0,(p.num||3)*3+i*4+1,"bare",[s*40.25,-50+(i-1)*1.25,i===2?1.55:1.75],-s*PI/2);if(i===2)a.r.root.scale.multiplyScalar(.72)}
        const b=board(2.5,.95,640,(g,w,hh)=>{g.fillStyle="#f7f4ea";g.fillRect(0,0,w,hh);g.strokeStyle=k0.fill;g.lineWidth=22;g.strokeRect(11,11,w-22,hh-22);g.fillStyle=k0.fill;g.textAlign="center";g.textBaseline="middle";let f=120;do g.font=`800 ${f}px sans-serif`;while(g.measureText(nm).width>w*.82&&(f-=6)>30);g.fillText(nm,w/2,hh*.40);g.font="800 58px sans-serif";g.fillText(`★ ${p.num||""} ★`,w/2,hh*.76)});b.rotation.y=-s*PI/2;b.position.set(s*39.6,2.1,-50.6);add(b);cur.sign=b}
      else if(c.shot==="title"){for(let i=0;i<13;i++){const a=PI*(.52+.96*i/12),R=i%2?2.7:1.7;man({g:RANK[i%8]},(i*19+4)%89+1,k0,i*3+1,i%3===2?"player":"bare",[Math.sin(a)*R,-49.9+Math.cos(a)*R],Math.sin(a)*-.35)}
        if(K[0]&&K[0].id){const p=K[0];A[0].star=1;scene.remove(A[0].r.root);A.shift();const m=man({g:p.g,i:p.id},p.num,k0,p.num,"bare",[.5,-49.55],.1);m.star=1}
        cur.cup=add(trophy());cur.paper=confetti([k0.fill,k0.trim,"#ffd65a","#ffffff"])}}

    /* une image ; rend le cadrage */
    function step(c,dt){if(!KINDS.includes(c.shot)){stop();return null}
      if(!cur||cur.key!==c.key)start({...c});u+=dt;const s=cur.shot,all=h.coaches();
      if(s==="duo"){A.forEach((a,i)=>{const b=Math.sin(u*2.1+i*2)*.03;stand(a,CROSS,CROSS,{lean:.05+b});look(a,-.02,Math.sin(u*.9+i)*.06)});return{p:V(Math.sin(u*.12-.3)*5.2,1.55,-50+Math.cos(u*.12-.3)*(5.6-.12*Math.min(u,6))),l:V(0,1.32,-50),fov:34}}
      if(s==="hero"){A.forEach((a,i)=>{const w=sm(.7,1.1,u)*(1-sm(3.6,4.1,u)),q=Math.abs(Math.sin(u*7+i));if(i)stand(a,CLAP(q),CLAP(q),{hop:.03*q});else{stand(a,[mix(CALM[0],FIST[0],w),mix(.22,FIST[1],w),-.3,0,1],CALM,{hop:.10*w*Math.abs(Math.sin(u*6))});look(a,-.05,Math.sin(u*.8)*.18)}});return{p:V(Math.sin(u*.10+.25)*4.5,1.5,-50+Math.cos(u*.10+.25)*4.5),l:V(0,1.28,-50),fov:36}}
      if(s==="react"){const k=coach(c.coach),o=k.root.position,side=k.side,z=o.z,good=c.joy;
        A.forEach((a,i)=>{const w=sm(.05+.12*i,.3+.12*i,u),j=Math.abs(Math.sin(u*6.6+a.ph));a.r.root.position.x=mix(a.at[0],a.at[0]-side*.7*good,sm(0,.5,u));if(good)stand(a,i%3===2?[-2.9,.3,-.4,0,w]:[UP[0],UP[1],UP[2],0,w],i%3===1?[-.6,.2,-1.6,.4,w]:[UP[0],UP[1],UP[2],0,w],{hop:.22*j*w});else{const H=i%2?HEAD:CROSS;stand(a,[...H.slice(0,4),w],[...H.slice(0,4),w],{lean:.10*w});look(a,.30*w,Math.sin(u*1.2+i)*.12)}});
        const w=sm(.15,.5,u);if(good){const p=Math.sin(u*9)*.35;h.limbs(k,0,0,[-1.6+p,.10,-1.35,0,w],[-1.6-p,.10,-1.35,0,w],{hop:.07*Math.abs(p)*w})}else{h.limbs(k,0,0,[...HEAD.slice(0,4),w],[...HEAD.slice(0,4),w],{lean:.16*w});k.head.rotation.x=.25*w}
        k.root.rotation.y=-side*PI/2;return{p:V(o.x-side*(5.4-.12*Math.min(u,4)),1.7,z+.9),l:V(o.x+side*.5,1.35,z),fov:44}}
      if(s==="family"){const sd=coach(cur.cast[0].team).side;A.forEach((a,i)=>{const j=Math.abs(Math.sin(u*6+a.ph));stand(a,i===1?UP:i?UP:HOLD,i===1?UP:i?UP:HOLD,{hop:i?.10*j:.03*j});look(a,-.05,Math.sin(u+i)*.1)});cur.sign.position.y=2.12+.05*Math.sin(u*5);return{p:V(sd*34.2,2.75,-49.4+u*.10),l:V(sd*40,2.72,-50.05),fov:34}}
      if(s==="shake"){const w=sm(0,2.0,u),g=sm(1.8,2.15,u)*(1-sm(4.6,5.1,u)),pat=sm(2.5,2.9,u)*(1-sm(4.4,4.9,u)),go=u<1.9?2.4:0;all.forEach((k,i)=>{const sd=i?1:-1;k.root.position.set(sd*mix(3.4,.62,w),0,-50);k.root.rotation.y=-sd*PI/2;const pump=Math.sin(u*9)*.06*g;
          h.limbs(k,go,u*7,[-1.05,.28,-.55,.25,pat],[-1.12+pump,-.10,-.42,0,g],{lean:.05*g});k.head.rotation.set(-.04,0,.05*Math.sin(u*2+i))});return{p:V(Math.sin(.25+u*.05)*4.6,1.6,-50+Math.cos(.25+u*.05)*4.6),l:V(0,1.32,-50),fov:36}}
      /* title */
      const k=coach(c.coach);k.root.position.set(-.45,0,-49.7);k.root.rotation.y=.05;const lift=.55+.45*Math.sin(u*1.7);h.limbs(k,0,0,[-2.8,.05,-.12,0,1],[-2.3,-.1,-.5,0,1],{hop:.05*Math.abs(Math.sin(u*4))});k.head.rotation.set(-.1,.1,0);
      A.forEach((a,i)=>{const j=Math.abs(Math.sin(u*(5.2+rnd(i)*1.6)+a.ph));stand(a,i%4===1?CLAP(j):UP,i%4===1?CLAP(j):i%4===2?FIST:UP,{hop:(a.star?.08:.24)*j});look(a,-.12,Math.sin(u*1.3+i)*.2)});
      cur.cup.position.set(-.30,2.05+.10*lift,-49.55);cur.cup.rotation.y=u*.8;rain(cur.paper,u);
      return{p:V(Math.sin(u*.10-.35)*7.0,2.0,-50+Math.cos(u*.10-.35)*7.0),l:V(0,1.5,-50),fov:42}}
    return{step,stop,get on(){return!!cur},get kind(){return cur&&cur.shot},get people(){return A.length}}}
  return{make,KINDS}})();
