(()=>{
'use strict';
const {levels,ranks}=IslandModels;
const {sitesFor,reefsFor,berth,passage}=IslandNavigation;
const {sin,cos,abs,PI,hypot,exp}=Math;
const tau=PI*2, clamp=(v,min=0,max=1)=>Math.min(max,Math.max(min,v)), lerp=(a,b,t)=>a+(b-a)*t;
const root=document.getElementById('mjb-islands');
const ui=name=>document.getElementById('mi-'+name);
const canvas=ui('view'),fx=ui('fx'),ctx=fx.getContext('2d');
const reduced=matchMedia('(prefers-reduced-motion:reduce)').matches;
const embedded=new URLSearchParams(location.search).has('frame_id')||location.hostname.endsWith('.discordsays.com');
const sdkUrl=new URL(document.currentScript.dataset.activitySrc,document.currentScript.src);
let token=new URLSearchParams(location.hash.slice(1)).get('me')||'';
let renderer,state,sites=[],portrait,serverOffsetMs=0,raf,stopped=false;
let w=0,h=0,scale=1,quality=0,ratio=1,auto=1.23,frameCount=0,fpsStart=0,slow=0;
let focus=-1,follow=null,hover=-1,hoverShip=null,preview=-1,targets=[],avoid=[];
let yaw=0,pitch=.65,zoom=1,t=0,last=0,mood=0;
const clampZoom=value=>clamp(value,.45,2.2);
const WRECK=-2;
let wreck;
const cam={x:0,y:1.5,z:0,span:24.55,pitch,yaw};
const fleet=new Map();
let litRoom=-1,lightProgress=0;
const project=(...v)=>renderer.project(...v);

function overview(){
  focus=hover=preview=-1;
  follow=hoverShip=null;
  litRoom=-1;lightProgress=0;
  pitch=.65;yaw=0;zoom=1;
}
function select(room,user=null){
  overview();
  focus=room;
  if(room===WRECK){pitch=.38;yaw=.13}
  if(user && room>0){
    follow=user;
    pitch=.38;yaw=.14;
  }
  display();
}
function format(hours){
  const minutes=Math.floor(Math.round(hours*3600)/60);
  if(!minutes&&hours>0)return '1분 미만';
  const hr=Math.floor(minutes/60),min=minutes%60;
  return (hr||!min?hr.toLocaleString('ko-KR')+'시간':'')+(min?(hr?' ':'')+min+'분':'');
}
let lastList;
function channelList(){
  const list=ui('list'), rooms=state.rooms.slice(1);
  const items=rooms.map(r=>[r.id,r.name,r.members.map(m=>m.name)]);
  const key=JSON.stringify(items);
  if(key===lastList)return;
  lastList=key;
  list.replaceChildren();
  if(!items.length)list.textContent='볼 수 있는 음성 채널이 없어요.';
  items.forEach(([,name,members],i)=>{
    const button=document.createElement('button'),names=document.createElement('small');
    button.textContent=name+' · '+members.length+'명';
    names.textContent=members.join(', ')||'비어 있음';
    button.append(names);
    button.onclick=()=>{ui('ports').close();select(i+1)};
    list.append(button);
  });
}
function markMyShip(){
  ui('guide').querySelectorAll('.ship').forEach((card,i)=>{
    if(i+1===state.me.level)card.setAttribute('aria-current','true');
    else card.removeAttribute('aria-current');
  });
}
function display(){
  const m=state.byId.get(follow)||state.me;
  const level=m.level-1,next=levels[level+1],port=state.rooms[focus],room=state.rooms[m.room];
  ui('mode').textContent=state.guild;
  ui('population').textContent='음성 채널 '+(sites.length-1)+'개 · '+fleet.size+'명 접속';
  ui('title').textContent=m.name+' · '+ranks[level];
  ui('level').textContent='Lv. '+m.level;
  ui('hours').textContent=format(m.hours)+(next?' · '+ranks[level+1]+'까지 '+format(next-m.hours):' · 최고 단계');
  const pct=next?Math.floor((m.hours-levels[level])/(next-levels[level])*100):100;
  ui('meter').setAttribute('aria-valuenow',pct);
  ui('meter').firstElementChild.style.width=pct+'%';
  const stage=state.serverHours>=3000?'해양 왕국':state.serverHours>=1000?'무역 도시':'항구 마을';
  ui('news').textContent=focus===WRECK?'외해의 난파선 · 바다를 눌러 복귀':
    focus===0?'본섬 · '+stage+' · '+format(state.serverHours):
    port&&!follow?port.name+' · '+port.members.length+'명 정박 중':
    room?room.name+'에 정박 중'+(m.muted?' · 음소거':'')+(m.stream?' · 방송 중':''):
    '음성 채널에 접속하면 내 배가 나타나요.';
  for(const id of ['mode','title','hours','news'])ui(id).title=ui(id).textContent;
  if(ui('ports').open)channelList();
  if(ui('guide').open)markMyShip();
}
for(const [button,panel] of [['book','guide'],['rooms','ports'],['quality','settings']]){
  const drawer=ui(panel);
  ui(button).onclick=()=>{
    if(panel==='ports')channelList();
    if(panel==='guide'){
      mountShipCatalogue(drawer.querySelector('.catalogue'));
      markMyShip();
    }
    drawer.showModal();
  };
  drawer.onclick=e=>{
    const box=drawer.getBoundingClientRect();
    if(e.target===drawer&&(e.clientX<box.left||e.clientX>box.right))drawer.close();
  };
}
ui('me').onclick=()=>select(state.me.room,state.me.id);
ui('map').onclick=()=>select(-1);
ui('in').onclick=()=>zoom=clampZoom(zoom*1.24);
ui('out').onclick=()=>zoom=clampZoom(zoom/1.24);
if(document.fullscreenEnabled){
  const toggle=ui('full');
  toggle.hidden=false;
  toggle.onclick=async()=>{
    try{
      if(document.fullscreenElement)await document.exitFullscreen();
      else await document.documentElement.requestFullscreen();
    }catch{toggle.hidden=true}
  };
  document.addEventListener('fullscreenchange',()=>{
    toggle.title=document.fullscreenElement?'전체 화면 종료':'전체 화면';
    toggle.setAttribute('aria-label',toggle.title);
  });
}
const qualityButtons=ui('settings').querySelectorAll('.quality button');
qualityButtons.forEach((button,i)=>button.onclick=()=>{
  quality=i;auto=1.23;slow=0;
  qualityButtons.forEach((b,k)=>b.setAttribute('aria-pressed',k===quality));
  setResolution();
});
function setResolution(){
  const cap=quality===2?.78:quality===1?1.8:auto;
  ratio=Math.min(devicePixelRatio||1,cap,Math.sqrt((quality===1?3800000:quality===2?930000:1950000)/(w*h)));
  renderer.size(w,h,ratio);
  scale=Math.min(quality===2?1:1.6,devicePixelRatio||1);
  fx.width=Math.round(w*scale);fx.height=Math.round(h*scale);
}
function stats(now){
  frameCount++;
  if(now-fpsStart<1300)return;
  const fps=1000*frameCount/(now-fpsStart);
  frameCount=0;fpsStart=now;
  if(!quality&&!reduced&&fps<43&&ratio>.68){
    if(++slow>=2){auto=Math.max(.65,ratio*.84);setResolution();slow=0}
  }else slow=0;
  ui('stats').textContent=Math.round(fps)+' FPS · '+canvas.width+' × '+canvas.height;
  ui('clock').textContent='한국 시간 '+new Date(Date.now()+serverOffsetMs+9*3600000).toISOString().slice(11,16)+' · 실시간';
}
const panels=[...root.querySelectorAll('.brand-block,.hud button,.captain')];
const panelObserver=new ResizeObserver(()=>{
  avoid=panels.map(el=>el.getBoundingClientRect()).filter(r=>r.width&&r.height)
    .map(r=>({x:r.left+r.width/2,y:r.top+r.height/2,w:r.width,h:r.height}));
});
panels.forEach(el=>panelObserver.observe(el));

function populate(){
  for(let i=1;i<sites.length;i++){
    sites[i].theme=state.rooms[i].theme;
    sites[i].count=state.rooms[i].members.length;
  }
  renderer.layout(sites,reefsFor(sites));
}
function layout(){
  portrait=w/h<.86;
  sites=sitesFor(state.rooms.length-1,portrait);
  wreck=reefsFor(sites).find(reef=>reef.wreck);
  populate();
  for(const ship of fleet.values())ship.trip=null;
  targets=[];
}
function resize(){
  if(root.hidden||!renderer||!state)return;
  w=Math.max(1,canvas.clientWidth);h=Math.max(1,canvas.clientHeight);
  if(portrait!==(w/h<.86)){
    layout();
    for(const ship of fleet.values())ship.berth=berth(sites[ship.user.room],ship.user.slot);
  }
  setResolution();
}
new ResizeObserver(resize).observe(canvas);

function syncWorld(world){
  const prev=state, next=islandWorld(world,prev);
  if(Number.isFinite(world.server_time_ms))serverOffsetMs=world.server_time_ms-Date.now();
  state=next;
  // Temporary channels can be replaced between two snapshots, even with
  // the same name and the same channel count. Never transfer a selection.
  const changed=!prev||prev.rooms.length!==state.rooms.length||
    state.rooms.some((room,i)=>i>0&&prev.rooms[i]?.id!==room.id);
  if(changed){
    hover=preview=litRoom=-1;hoverShip=null;lightProgress=0;
    canvas.style.cursor='grab';
    layout();
  }else{
    populate();
    if(hoverShip && state.byId.get(hoverShip)?.room!==hover){
      hover=-1;hoverShip=null;
    }
  }
  const oldRoom=prev?.rooms[focus]?.id;
  if(follow){
    const m=state.byId.get(follow);
    if(!m||m.room<0)overview();else focus=m.room;
  }else if(oldRoom){
    if(!state.indices.has(oldRoom))overview();
    else focus=state.indices.get(oldRoom);
  }
  for(const [id,ship] of fleet){
    if(!(state.byId.get(id)?.room>0)){
      renderer.removeVessel(ship);
      fleet.delete(id);
    }
  }
  for(const user of state.byId.values()){
    if(user.room<0)continue;
    let ship=fleet.get(user.id);
    const old=prev?.byId.get(user.id);
    if(!ship){
      ship=renderer.vessel(user.level);
      ship.mesh.rotation.order='YXZ';
      fleet.set(user.id,ship);
    }
    ship.user=user;
    ship.mesh.geometry=renderer.models['Ship'+user.level];
    ship.berth=berth(sites[user.room],user.slot);
    ship.size=user.slot<7?.79:.6;
    ship.mesh.scale.setScalar(ship.size);
    ship.base.scale.setScalar(ship.size*1.06);
    if(!old||old.room<0)ship.mesh.rotation.y=ship.berth[2];
    if(!old||old.channel_id!==user.channel_id||old.slot!==user.slot||old.room!==user.room){
      ship.trip=null;
      const from=state.indices.get(old?.channel_id);
      if(from&&from!==user.room&&!reduced){
        const path=passage(sites,from,old.slot,user.room,user.slot);
        if(path)ship.trip={path,begin:t,duration:clamp(path.at(-1)[2]/6,2,4.8)};
      }
    }
  }
  display();
}
function moveShips(dt){
  let i=0;
  for(const o of fleet.values()){
    const {level}=o.user;
    let [x,z,angle]=o.berth;
    if(o.trip){
      const {path,begin,duration}=o.trip,f=clamp((t-begin)/duration);
      if(f>=1)o.trip=null;
      else{
        const d=path.at(-1)[2]*f*f*(3-2*f);
        const k=Math.max(1,path.findIndex(q=>q[2]>=d)),a=path[k-1],b=path[k];
        const u=(d-a[2])/(b[2]-a[2]);
        x=lerp(a[0],b[0],u);z=lerp(a[1],b[1],u);
        angle=Math.atan2(a[1]-b[1],b[0]-a[0]);
      }
    }else if(!reduced)angle+=.04*sin(t*.9+i);
    const bob=reduced?0:.036*sin(t*1.92+i++*1.9);
    const d=angle-o.mesh.rotation.y;
    o.mesh.rotation.y+=Math.atan2(sin(d),cos(d))*(reduced?1:1-exp(-dt*10));
    o.mesh.rotation.x=bob;o.mesh.rotation.z=bob*.65;
    o.mesh.position.set(x,(level===10?.48:.027)+bob,z);
    o.base.position.set(x,.008,z);o.base.rotation.order='YXZ';o.base.rotation.y=o.mesh.rotation.y;
  }
}
function tag(label,x,y,gold){
  ctx.font='700 12px system-ui';
  let ww=Math.min(w-14,ctx.measureText(label).width+19)
  x=clamp(x,ww/2+5,w-ww/2-5);y=clamp(y,16,h-16)
  for(const r of avoid)if(abs(x-r.x)<(ww+r.w)/2&&abs(y-r.y)<r.h/2+17)y=r.y>h*.5?r.y-r.h/2-18:r.y+r.h/2+18
  ctx.fillStyle=gold?'#ffde88':'#08263fdd';ctx.beginPath();ctx.roundRect(x-ww/2,y-12,ww,24,12);ctx.fill()
  ctx.textAlign='center';ctx.textBaseline='middle';ctx.fillStyle=gold?'#563213':'#fff';ctx.fillText(label,x,y+.5,ww-19)
  return {x,y,w:ww,h:24}
}
function loop(x,z,r,c){
  ctx.lineWidth=1.7;ctx.strokeStyle=c;ctx.beginPath()
  for(let i=0;i<=44;i++)ctx.lineTo(...project(x+cos(i*tau/44)*r,.035,z+sin(i*tau/44)*r))
  ctx.stroke()
}
function glow(x,y,z,r,amount){
  let [a,b]=project(x,y,z),g=ctx.createRadialGradient(a,b,0,a,b,r)
  g.addColorStop(0,'rgba(255,245,183,'+amount+')')
  g.addColorStop(.22,'rgba(255,191,77,'+amount*.6+')')
  g.addColorStop(1,'rgba(255,121,12,0)')
  ctx.fillStyle=g;ctx.fillRect(a-r,b-r,2*r,2*r)
}
function effects(u){
  if(sites[focus]?.theme===1&&state.rooms[focus].members.length&&!follow){
    const {x,z}=sites[focus]
    if(mood>.08)for(const side of [-1,1])glow(x+.58*side,1.78,z+.71,.77*u,.48*mood)
    for(let i=0;i<26;i++){
      const f=(t*.26+i*.277)%1,a=i*7.215
      const [px,py]=project(x+sin(a)*1.92+.28*sin(f*7+a),3.7-f*2.96,z+.76+cos(a)*.62)
      ctx.fillStyle='rgba(255,193,210,'+sin(f*PI)+')'
      ctx.beginPath();ctx.ellipse(px,py,Math.max(1,u*.039),Math.max(.65,u*.019),f*6+a,0,tau);ctx.fill()
    }
  }
  if(focus>0)return
  const far=abs(cos(cam.yaw))<.35||cos(cam.yaw)<0
  if(!far){
    for(const [X,Y,Z,n] of [[-.61,2.82,.005,9],[-.53,1.26,2.13,14],[.14,.051,7.95,20]]){
      const [a,b]=project(X,Y,Z)
      for(let i=0;i<n;i++){
        const phase=(t*.76+i*.618)%1
        ctx.fillStyle='rgba(220,255,255,'+(.75*(1-phase))+')'
        ctx.beginPath();ctx.arc(a+(.74+phase*.22)*u*sin(i*23.36),b+u*(cos(i*32.1)*.08-.32*phase),(.076+.034*sin(i))*u*(1-.35*phase),0,tau);ctx.fill()
      }
    }
  }
  if(mood>.08){
    const [x,y,z]=renderer.lamp,[a,b]=project(x,y,z),f=mood*.5
    const angle=t*.64, [c,d]=project(x+cos(angle)*9,y-2,z+sin(angle)*9)
    let g=ctx.createLinearGradient(a,b,c,d)
    g.addColorStop(0,'rgba(255,244,184,'+(.56*f)+')');g.addColorStop(1,'#ffde7700')
    ctx.fillStyle=g;ctx.beginPath();ctx.moveTo(a,b)
    ctx.lineTo(c-(b-d)*.115,d-(c-a)*.115);ctx.lineTo(c+(b-d)*.115,d+(c-a)*.115);ctx.fill()
    glow(x,y,z,1.26*u,.92*f)
    if(!far)for(const [X,Z] of [[-2.07,3.04],[2.91,4.88],[5.97,2.79],[-4.91,4.93],[2.43,5.35]])glow(X,2.04,Z,.73*u,.85*f)
  }
  // A small flock circles over the sea, its wings moving independently of the map.
  for(let i=0;i<5;i++){
    let a=t*.136+i*.175
    const [x,y]=project(sin(a)*8.1+.45*i,4.41+.44*sin(a*2)+i*.13,cos(a)*5.92+i*.36)
    ctx.save();ctx.translate(x,y);ctx.rotate(.37*sin(a*1.68));ctx.scale(u*.009,u*.009)
    ctx.lineWidth=5;ctx.lineCap='round';ctx.strokeStyle='#fffdf2'
    ctx.shadowColor='#2d495acf';ctx.shadowBlur=3;ctx.shadowOffsetY=2
    let v=sin(t*4+i*2)*9
    ctx.beginPath();ctx.moveTo(-24,v);ctx.quadraticCurveTo(-10,-8,0,6);ctx.quadraticCurveTo(10,-8,24,v);ctx.stroke();ctx.restore()
  }
}
function wake(o,u){
  const {x,z}=o.mesh.position,a=o.mesh.rotation.y
  for(let i=0;i<28;i++){
    const f=(t*.61+i/28)%1,d=.76+f*2.8,b=(.19+f*.71)*(i%2?1:-1)
    ctx.beginPath();ctx.fillStyle='rgba(232,255,255,'+(.92*(1-f))+')'
    ctx.arc(...project(x-d*cos(a)+b*sin(a),.058,z+d*sin(a)+b*cos(a)),.087*u,0,tau);ctx.fill()
  }
}
function illuminate(dt){
  const room=hover>=0?hover:preview;
  const show=room>0&&!follow&&(focus<0||focus===room);
  if(show&&litRoom!==room){litRoom=room;lightProgress=0}
  lightProgress=reduced?Number(show):clamp(lightProgress+(show?dt/.21:-dt/.16));
  if(lightProgress===0)litRoom=-1;
  return lightProgress*lightProgress*(3-2*lightProgress);
}
function overlay(opacity){
  ctx.setTransform(scale,0,0,scale,0,0);
  ctx.clearRect(0,0,w,h);
  targets=[];
  if(focus===WRECK)return;
  const u=h/cam.span;
  effects(u);
  if(focus===-1&&wreck){
    const [x,y]=project(wreck.x,1.9,wreck.z);
    if(x>=0&&y>=0&&x<=w&&y<=h){
      const width=9.4*abs(cos(cam.yaw+wreck.yaw))+2.3;
      targets.push({id:WRECK,x,y,w:Math.max(32,width*u),h:Math.max(24,6.3*u)});
      if(hover===WRECK)targets.push({id:WRECK,...tag('외해의 난파선',x,y-4.1*u-12,false)});
    }
  }
  const active=focus>=0?focus:hover>=0?hover:preview;
  for(let i=0;i<sites.length;i++){
    if(focus>=0&&focus!==i)continue;
    const {x,z,theme}=sites[i], [a,b]=project(x,i===0?2:.84,z);
    if(a<0||b<0||a>w||b>h)continue;
    if(i===0){
      targets.push({id:0,x:a,y:b,w:u*16.8,h:u*9.7});
      const [keepX,keepY]=project(-1,6.72,-3.2);
      targets.push({id:0,x:keepX,y:keepY,w:3.94*u,h:5.8*u});
      if(active===0&&focus<0){
        const [flagX,flagY]=project(-1.42,9.78,-3.46);
        targets.push({id:0,...tag('먼종별 본섬',flagX,Math.min(flagY-.35*u,b-5.9*u),true)});
      }
      continue;
    }
    const top=project(x,[3.93,4.26,4.92,3.59][theme],z-.56)[1];
    targets.push({id:i,x:a,y:b,w:Math.max(24,5.16*u),h:Math.max(22,4.36*u)});
    targets.push({id:i,x:a,y:(top+b)/2,w:Math.max(19,3.42*u),h:Math.max(18,b-top)});
    if(i!==litRoom)continue;
    const room=state.rooms[i];
    const rect=drawChannelLabel(ctx,{x:a,y:Math.min(top-9,b-24),width:w,height:h,
      reserved:avoid,name:room.name,count:room.members.length,progress:opacity});
    if(rect)targets.push({id:i,...rect});
  }
  for(const ship of fleet.values()){
    const {id,name,room}=ship.user;
    if(focus>=0&&focus!==room)continue;
    const {x,y,z}=ship.mesh.position;
    const [a,b]=project(x,y+.69,z);
    if(a<0||b<0||a>w||b>h)continue;
    if(ship.trip&&focus<0)wake(ship,u);
    const own=id===state.me.id, highlighted=hoverShip===id;
    if(!own&&!highlighted&&u<8)continue;
    const box={id:room,ship:id};
    targets.push({...box,x:a,y:b,w:Math.max(18,2.68*u*ship.size),h:Math.max(17,1.92*u*ship.size)});
    if(follow)continue;
    if(highlighted||own)loop(x,z,1.35*ship.size,own?'#ffdf86':'#c4fff8');
    if(own||highlighted||(focus===room&&state.rooms[room].members.length<=7)){
      const pos=tag(name+(own?' · 나':''),a,b+Math.max(21,u*.81+12),own);
      targets.push({...box,...pos});
    }
  }
}
function targetView(){
  const aspect=w/h;
  if(focus===WRECK){
    const length=10.6*abs(sin(yaw+wreck.yaw))*sin(pitch);
    return {x:wreck.x,z:wreck.z,y:2.36*cos(pitch),pitch,yaw,span:Math.max(9,6+length,13/aspect)/zoom};
  }
  const ship=fleet.get(follow);
  if(ship){
    const {x,y,z}=ship.mesh.position;
    return {x,z,y:y+(ship.user.level===10?1.06:.69),pitch,yaw,span:Math.max(5.86,5.3/aspect)/zoom};
  }
  if(focus===0)return {x:0,z:0,y:3.15,pitch,yaw,span:Math.max(18.2,24.6/aspect)/zoom};
  if(focus>0){
    const {x,z}=sites[focus];
    let reach=0;
    for(const m of state.rooms[focus].members){
      const [a,b]=fleet.get(m.id).berth;
      reach=Math.max(reach,hypot(x-a,z-b));
    }
    return {x,z:z+.55,y:.57,pitch,yaw,span:Math.max(9.6,10.6/aspect,2*(reach+1.8)*Math.max(.85,1/aspect))/zoom};
  }
  let spread=0,reach=0;
  const c=cos(yaw),s=sin(yaw);
  for(const site of sites){
    spread=Math.max(spread,abs(site.x*c-site.z*s));
    reach=Math.max(reach,abs(site.x*s+site.z*c));
  }
  let margin=5.4;
  for(const ship of fleet.values()){
    if(ship.user.slot<7)continue;
    const [x,z]=ship.berth,site=sites[ship.user.room];
    margin=Math.max(margin,hypot(x-site.x,z-site.z)+1.6);
  }
  const span=Math.max(24.55,Math.max(22,2*(spread+margin))/aspect,reach*2*sin(pitch)+2*margin+.8);
  return {x:0,y:1.5,z:0,pitch,yaw,span:span/zoom};
}

const pointers=new Map();
let drag,pinch;
function hit(e){
  return targets.findLast(q=>abs(e.clientX-q.x)<=q.w/2&&abs(e.clientY-q.y)<=q.h/2);
}
function separation(){
  const [a,b]=pointers.values();
  return hypot(a.clientX-b.clientX,a.clientY-b.clientY);
}
canvas.onpointerdown=e=>{
  if(e.button!==0)return;
  canvas.setPointerCapture(e.pointerId);
  pointers.set(e.pointerId,e);
  if(pointers.size>1){drag=null;pinch={d:Math.max(1,separation()),zoom};return}
  drag={id:e.pointerId,x:e.clientX,y:e.clientY,yaw,pitch,moved:false};
};
canvas.onpointermove=e=>{
  if(pointers.has(e.pointerId))pointers.set(e.pointerId,e);
  if(pointers.size===2){
    zoom=clampZoom(pinch.zoom*separation()/pinch.d);
    return;
  }
  if(!drag){
    if(e.pointerType==='touch')return;
    preview=-1;
    const q=hit(e);
    hover=q?.id??-1;hoverShip=q?.ship??null;
    canvas.style.cursor=q?'pointer':'grab';
    return;
  }
  const dx=e.clientX-drag.x,dy=e.clientY-drag.y;
  if(hypot(dx,dy)>5)drag.moved=true;
  if(drag.moved){
    yaw=drag.yaw-dx*.007;pitch=clamp(drag.pitch+dy*.0045,.26,1.23);
    preview=hover=-1;hoverShip=null;
  }
};
canvas.onpointerup=e=>{
  pointers.delete(e.pointerId);
  if(!drag||drag.id!==e.pointerId)return;
  if(!drag.moved){
    const q=hit(e);
    if(q&&e.pointerType==='touch'&&focus<0&&!q.ship&&q.id>0&&preview!==q.id)preview=q.id;
    else if(q)select(q.id,q.ship);
    else select(-1);
  }
  drag=null;
};
canvas.onlostpointercapture=e=>{pointers.delete(e.pointerId);if(drag?.id===e.pointerId)drag=null};
canvas.onpointerleave=()=>{hover=-1;hoverShip=null};
canvas.addEventListener('wheel',e=>{
  if(e.metaKey||e.ctrlKey)return;
  e.preventDefault();
  zoom=clampZoom(zoom*exp(-e.deltaY*.0012));
},{passive:false});
document.addEventListener('keydown',event=>{
  if(event.key==='Escape'&&!root.hidden&&!root.querySelector('dialog[open]'))select(-1);
});

function frame(now){
  if(document.hidden||root.hidden)return;
  raf=requestAnimationFrame(frame);
  const elapsed=now-last;
  if(elapsed<(quality===2||reduced?32:15))return;
  last=now;
  const dt=Math.min(.12,elapsed/1000);
  if(!reduced)t+=dt;
  stats(now);
  moveShips(dt);
  const light=islandLightingAt(Date.now()+serverOffsetMs);
  mood=light.period;
  const target=targetView(), rate=reduced?1:1-exp(-dt*9.4);
  for(const key in target)cam[key]=lerp(cam[key],target[key],rate);
  const opacity=illuminate(dt);
  renderer.draw(t,cam,mood,light.dawn,quality===2||ratio<.79,litRoom,opacity);
  overlay(opacity);
}
function resume(){
  cancelAnimationFrame(raf);
  fpsStart=performance.now();frameCount=0;last=fpsStart-40;
  if(!document.hidden&&!root.hidden)raf=requestAnimationFrame(frame);
}
document.addEventListener('visibilitychange',resume);
const status=ui('status');
function retry(message,action){
  status.hidden=false;
  status.textContent=message;
  const button=document.createElement('button');
  button.className='btn';button.textContent='다시 시도';
  button.onclick=action;
  status.append(button);
}
function dismiss(){
  stopped=true;
  cancelAnimationFrame(raf);
  for(const dialog of [...root.querySelectorAll('dialog[open]')].reverse())dialog.close();
  root.hidden=true;
  status.hidden=false;
}
canvas.addEventListener('webglcontextlost',()=>{
  dismiss();
  retry('그래픽 연결이 끊겼어요. 지도를 다시 열어 주세요.',()=>location.reload());
});
async function refresh(){
  if(stopped)return;
  if(document.hidden){
    setTimeout(refresh,5000);
    return;
  }
  let world;
  try{
    const res=await fetch('/api/v1/island/world',{
      headers:{'X-Island-Token':token},cache:'no-store',signal:AbortSignal.timeout(12000)
    });
    if(res.status===401||res.status===403){
      dismiss();
      status.textContent=embedded?'활동을 다시 열거나 서버 역할을 확인해 주세요.':
        '개인 링크가 만료되었거나 접근 권한이 없어요. 디스코드에서 /아일랜드를 다시 입력해 주세요.';
      return;
    }
    if(!res.ok)throw new Error('Unavailable');
    world=await res.json();
    if(stopped)return;
  }catch{
    if(stopped)return;
    status.hidden=false;
    status.textContent='실시간 지도에 연결할 수 없어요. 5초 후 다시 시도합니다.';
    setTimeout(refresh,5000);
    return;
  }
  if(!renderer){
    status.textContent='먼종별 아일랜드의 3D 모델을 불러오는 중…';
    try{
      const {makeRenderer}=await import(harborUrl.href);
      renderer=await makeRenderer(canvas);
    }catch(error){
      console.error('Island renderer',error);
      retry('3D 지도를 불러오지 못했어요. WebGL 2와 하드웨어 가속, 웹 서비스 빌드를 확인해 주세요.',()=>location.reload());
      return;
    }
  }
  try{
    const first=!state;
    if(first){w=Math.max(innerWidth,1);h=Math.max(innerHeight,1)}
    syncWorld(world);
    status.hidden=true;
    if(root.hidden){
      root.hidden=false;
      resize();
      Object.assign(cam,targetView());
      resume();
    }
  }catch(error){
    console.error('Island layout',error);
    dismiss();
    retry('지도를 구성하지 못했어요. 다시 열어 주세요.',()=>location.reload());
    return;
  }
  setTimeout(refresh,5000);
}
window.addEventListener('hashchange',()=>location.reload());
async function connect(){
  status.textContent='디스코드 계정을 확인하는 중…';
  try{
    const {enterIsland}=await import(sdkUrl.href);
    token=await enterIsland();
  }catch(error){
    const notice=error?.notice||'[SDK 파일] 활동 모듈을 불러올 수 없어요. 웹 서비스 빌드를 확인해 주세요.';
    retry(notice+' 디스코드에서 /아일랜드로 개인 링크를 받을 수 있어요.',()=>location.reload());
    return;
  }
  await refresh();
}
if(embedded)connect();
else if(/^[0-9.]+[A-Za-z0-9_-]+$/.test(token)&&token.length<=100)refresh();
else status.textContent='디스코드에서 아일랜드 입장하기를 누르거나 /아일랜드로 개인 링크를 받아 주세요.';
})();
