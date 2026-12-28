// Shared procedural geometry for the map and the ship catalogue.
// Each vertex contains position, normal, RGB and a material flag.
const IslandModels = (() => {
'use strict';
const mix=(a,b,t)=>a+(b-a)*t;

const levels=[0,5,15,30,60,100,200,350,500,1000];
const ranks=['나룻배','돛단배','소형 범선','무역선','대형 범선','갤리온선','왕실 함선','전설의 함선','유령선','천공선'];

const tier=hours=>levels.findLastIndex(min=>hours>=min);

const tau=Math.PI*2,{sin,cos}=Math;
const add=(a,b)=>a.map((v,i)=>v+b[i]);
const sub=(a,b)=>a.map((v,i)=>v-b[i]);
const mul=(a,k)=>a.map(v=>v*k);
const dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
const unit=a=>mul(a,1/(Math.hypot(...a)||1));
const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
const up=[0,1,0];
const polar=(a,r,y=0)=>[cos(a)*r,y,sin(a)*r];
const rotate=(p,a)=>[p[0]*cos(a)+p[2]*sin(a),p[1],p[2]*cos(a)-p[0]*sin(a)];
let seed=1;
function random(){seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/4294967296}
const range=(a,b)=>mix(a,b,random());
const tint=(color,k)=>mul(rgb(color),k);
function rgb(c){return typeof c==='string'?[1,3,5].map(i=>parseInt(c.slice(i,i+2),16)/255):c}
const ivory='#fff1d3',red='#dc4530',slate='#304657',iron='#273747',wood='#9e5838',plank='#df9a61',gold='#ffbd45',grass='#95b854',pine='#246a50',rock='#777884';
let mesh=[];
function tri(a,b,c,color,mat=0){
  const n=unit(cross(sub(b,a),sub(c,a))),col=rgb(color);
  mesh.push(...a,...n,...col,mat,...b,...n,...col,mat,...c,...n,...col,mat);
}
function quad(a,b,c,d,color,mat=0){tri(a,b,c,color,mat);tri(a,c,d,color,mat)}
function block(p,size,color,angle=0,mat=0,tilt=0){
  const v=[[-1,-1,-1],[1,-1,-1],[1,1,-1],[-1,1,-1],[-1,-1,1],[1,-1,1],[1,1,1],[-1,1,1]].map(([x,y,z])=>{
    x*=size[0]/2;y*=size[1]/2;z*=size[2]/2;
    return add(p,rotate([x*cos(tilt)-y*sin(tilt),x*sin(tilt)+y*cos(tilt),z],angle));
  });
  for(const [a,b,c,d] of [[0,3,2,1],[4,5,6,7],[0,4,7,3],[1,2,6,5],[3,7,6,2],[0,1,5,4]])quad(v[a],v[b],v[c],v[d],color,mat);
}
function pole(a,b,r,R,color,n=8,mat=0){
  const axis=unit(sub(b,a)),u=unit(cross(axis,Math.abs(axis[2])<.9?[0,0,1]:up)),v=cross(axis,u);
  const circle=i=>add(mul(u,cos(i*tau/n)),mul(v,sin(i*tau/n)));
  for(let i=0;i<n;i++){
    const s=circle(i),t=circle(i+1);
    const A=add(a,mul(s,r)),B=add(a,mul(t,r)),C=add(b,mul(t,R)),D=add(b,mul(s,R));
    tri(A,B,C,color,mat);if(R)tri(A,C,D,color,mat);
    tri(a,B,A,color,mat);if(R)tri(b,D,C,color,mat);
  }
}
function tube(a,b,r,color,n=7,mat=0){pole(a,b,r,r,color,n,mat)}
function cyl(x,y,z,h,r,R,color,n=12,mat=0){pole([x,y,z],[x,y+h,z],r,R,color,n,mat)}
function rings(a,b,color,variance=.055){
  for(let i=0;i<a.length;i++){
    const j=(i+1)%a.length;
    const c=tint(color,range(1-variance,1+variance));
    tri(a[i],b[i],a[j],c);
    tri(a[j],b[i],b[j],tint(c,range(.94,1.04)));
  }
}

function ship(member){
  const level=tier(member.hours),ghost=level===8,sky=level===9;
  const accent=ghost?'#55f5d3':member.color;
  const trim=level>=5?gold:ivory;
  const hull=ghost?'#20455e':level>=4?'#43364a':'#814b39';
  const shape=[[-1.14,0],[-.71,-.36],[.58,-.39],[.925,-.27],[.925,.27],[.58,.39],[-.71,.36]];
  const row=(y,r)=>shape.map(([x,z])=>[x*r,y+.22*Math.max(0,-x-.57),z*r]);
  const a=row(-.23,.67),b=row(.114,.945),c=row(.297,1),d=row(.347,1.023);
  rings(a,b,hull);rings(b,c,accent);rings(c,d,trim);
  d.forEach((p,i)=>tri(p,[0,.325,0],d[(i+1)%d.length],plank));
  if(level===0){
    for(const x of [-.4,.064,.544])block([x,.36,0],[.135,.062,.671],wood);
    for(const j of [-1,1]){
      tube([-.18,.47,.22*j],[.68,.061,.849*j],.032,plank);
      block([.685,.074,.85*j],[.32,.048,.108],wood,-.638*j);
    }
    return;
  }
  if(level>=2){
    block([.558,.505,0],[.59,.378,.595],ivory);
    block([.559,.726,0],[.661,.091,.685],accent);
    for(const z of [-.303,.303])for(const x of [.436,.68])block([x,.53,z],[.163,.163,.036],slate);
  }
  if(level>=4)tube([-1,.506,0],[-1.383,.824,0],.029,trim);
  if(level>=5)for(const s of [-1,1])for(let j=0;j<4;j++)tube([-.54+j*.335,.27,.317*s],[-.54+j*.335,.27,.499*s],.056,iron);
  function sail(x,h,w,color){
    cyl(x,.31,0,h,.035,.023,wood,7);
    tri([x,h+.31,0],[x,h+.079,0],[x+.454,h+.216,0],accent,ghost?1:0);
    if(level===1){
      tri([x-.025,h+.232,0],[-.98,.49,.267],[x-.026,.49,0],ivory);
      tri([x+.056,h+.17,0],[.76,.53,-.24],[x+.04,.54,0],accent);
      return;
    }
    const count=level>=4?3:2;
    for(let j=0;j<count;j++){
      const top=.66+(h-.48)*(j+1)/count,low=.68+(h-.48)*j/count;
      const span=w*(1-j*.125);
      const p=(k,t)=>[x+span*k*.62-.177*sin(t*Math.PI),mix(low,top,t)-.107*(1-k*k)*(1-t),span*k*.78];
      tube(p(-1,1),p(1,1),.025,wood,5);
      for(let m=0;m<4;m++){
        const left=m/2-1,right=left+.5;
        for(let part=0;part<3;part++){
          const f=part/3,g=(part+1)/3;
          const fabric=ghost?accent:(j%2===1||m===0||m===3?color:ivory);
          quad(p(left,f),p(right,f),p(right,g),p(left,g),fabric,ghost?1:0);
        }
      }
    }
    if(level>=6){cyl(x,h+.024,0,.068,.145,.153,gold,8);cyl(x,h+.28,0,.126,.046,.024,gold,6)}
  }
  if(sky){
    for(const s of [-1,1])for(const x of [-.52,.52])tube([x,.33,.31*s],[x,.97,.45*s],.022,gold);
    const profile=[[-1.25,.052],[-.93,.394],[-.43,.532],[.47,.532],[.89,.39],[1.24,.062]];
    const ring=([x,r])=>Array.from({length:12},(_,i)=>[x,1.39+r*cos(i*tau/12),r*sin(i*tau/12)]);
    for(let i=1;i<profile.length;i++)rings(ring(profile[i-1]),ring(profile[i]),i%2?accent:ivory);
    tube([.95,1.39,0],[1.38,1.39,0],.12,gold);return;
  }
  if(level<3)sail(-.141,1.66,.66,accent);
  else{
    sail(-.47,1.56,.484,accent);sail(.181,1.939,.566,accent);
    if(level>=4)sail(.726,1.296,.37,level>5?gold:accent);
  }
  if(level>=7){
    for(const s of [-1,1])block([.1,.184,s*.407],[1.36,.052,.052],ghost?accent:gold,0,1);
  }
}

function makeMesh(build,randomSeed=173){
  mesh=[];seed=randomSeed;build(mesh);return new Float32Array(mesh);
}

const viewMatrix=(eye,target,w,h,depth)=>{
  const back=unit(sub(eye,target)),right=unit(cross(up,back)),vertical=cross(back,right);
  const rows=[mul(right,1/w),mul(vertical,1/h),mul(back,-1/depth)];
  return new Float32Array([rows[0][0],rows[1][0],rows[2][0],0,rows[0][1],rows[1][1],rows[2][1],0,rows[0][2],rows[1][2],rows[2][2],0,-dot(rows[0],target),-dot(rows[1],target),-dot(rows[2],target),1]);
};
function resetSeed(value){seed=value}
return {
  levels, ranks, tier, ship, makeMesh, resetSeed, viewMatrix,
  tau, sin, cos, mix, add, sub, mul, dot, unit, cross, up, polar, rotate,
  random, range, tint, rgb, tri, quad, block, pole, tube, cyl, rings,
  ivory, red, slate, iron, wood, plank, gold, grass, pine, rock
};
})();
