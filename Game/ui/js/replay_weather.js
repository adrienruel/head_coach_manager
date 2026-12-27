"use strict";
/* Ce qu'on voit de la météo du match. Le temps lui-même et ses effets sur le jeu sont décidés par Game/weather.py. */
const RWEATHER=(()=>{
  const KINDS=[["clear","Clear"],["cloudy","Cloudy"],["rain","Rain"],["snow","Snow"],["fog","Fog"]];
  /* pluie et neige : un volume de particules qui suit la caméra, entièrement animé par la carte graphique */
  function make(T,scene){
    const BOX=[44,26,44],t={value:0},wrap=`uniform float t;const vec3 B=vec3(${BOX.map(v=>v.toFixed(1)).join(",")});vec3 wrap(vec3 p){return mod(p-cameraPosition+B*.5,B)+cameraPosition-B*.5;}`;
    const seeds=(n,per)=>{const a=new Float32Array(n*per*3),tail=new Float32Array(n*per);for(let i=0;i<n;i++){const p=[Math.random()*BOX[0],Math.random()*BOX[1],Math.random()*BOX[2]];for(let k=0;k<per;k++){a.set(p,(i*per+k)*3);tail[i*per+k]=k}}
      const g=new T.BufferGeometry();g.setAttribute("position",new T.BufferAttribute(a,3));g.setAttribute("tail",new T.BufferAttribute(tail,1));return g};
    const mat=(vertexShader,fragmentShader)=>new T.ShaderMaterial({uniforms:{t},vertexShader,fragmentShader,transparent:true,depthWrite:false});
    const rain=new T.LineSegments(seeds(5000,2),mat(`attribute float tail;${wrap}void main(){vec3 p=wrap(position+vec3(2.0,-19.0,0.0)*t);p+=vec3(-0.07,0.65,0.0)*tail;gl_Position=projectionMatrix*viewMatrix*vec4(p,1.0);}`,
      `void main(){gl_FragColor=vec4(0.80,0.86,0.95,0.42);}`));
    const snow=new T.Points(seeds(4200,1),mat(`${wrap}void main(){vec3 p=position+vec3(0.0,-1.7,0.0)*t;p.x+=sin(t*0.8+position.z)*0.6;p.z+=cos(t*0.6+position.x)*0.5;vec4 mv=viewMatrix*vec4(wrap(p),1.0);gl_PointSize=clamp(90.0/-mv.z,1.6,9.0);gl_Position=projectionMatrix*mv;}`,
      `void main(){float d=length(gl_PointCoord-0.5);if(d>0.5)discard;gl_FragColor=vec4(1.0,1.0,1.0,0.9*smoothstep(0.5,0.2,d));}`));
    for(const m of[rain,snow]){m.frustumCulled=false;m.visible=false;m.renderOrder=5;scene.add(m)}
    return{set(k){rain.visible=k==="rain";snow.visible=k==="snow"},tick(now){t.value=now%600}}}
  return{KINDS,make}})();
if(typeof module!=="undefined")module.exports=RWEATHER;
