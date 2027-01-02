(()=>{
'use strict';
const {levels,ranks,hullHeight,nextUpgrade,advanceUpgrade}=IslandModels;
const {sitesFor,reefsFor,berth}=IslandNavigation;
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
const weather=IslandWeather.conditions(null);
let targetWeather=weather, weatherStamp=0;
async function checkWeather(){
  if(stopped)return;
  if(document.hidden){
    setTimeout(checkWeather,5000);
    return;
  }
  try{
    const res=await fetch('/api/v1/island/weather',{cache:'no-store',signal:AbortSignal.timeout(6000)});
    if(!res.ok)throw new Error();
    const report=await res.json();
    weatherStamp=report.time*1000;
    targetWeather=IslandWeather.conditions(report);
    const kst=new Date(weatherStamp+9*3600000).toISOString().slice(11,16);
    ui('weather').textContent='서울 · '+targetWeather.label+' · '+kst+' 기준';
  }catch{
    if(!weatherStamp||Date.now()+serverOffsetMs-weatherStamp>3600000){
      targetWeather=IslandWeather.conditions(null);
      ui('weather').textContent='서울 날씨를 확인할 수 없어요.';
    }
  }finally{
    setTimeout(checkWeather,60000);
  }
}
const weatherFields=['snow','rain','cover','cloud','waves'];
function advanceWeather(dt){
  for(const key of weatherFields){
    const delta=targetWeather[key]-weather[key];
    const rate=key==='cover' ? .26 : 1.3;
    weather[key]+=reduced||abs(delta)<.001 ? delta : delta*(1-exp(-dt*rate));
  }
}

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
  }else if(room>0){
    // Look down a little further to separate the sails in a crowded harbour.
    pitch+=clamp((state.rooms[room].members.length-2)/10)*.4;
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
  if(!items.length)list.textContent='표시할 음성 채널이 없어요.';
  items.forEach(([,name,members],i)=>{
    const button=document.createElement('button'),names=document.createElement('small');
    button.textContent=name+' · '+members.length+'명';
    names.textContent=members.join(', ')||'비어 있음';
    button.append(names);
    button.onclick=()=>{ui('ports').close();select(i+1)};
    list.append(button);
  });
}
const logButton=ui('log'),captain=ui('captain'),thumbnail=ui('portrait');
const rankings=ui('rankings'),rankList=ui('rank-list'),myRank=ui('my-rank');
const rankShips=rankShipPreviews(rankings,ui('rank-ship'));
let rankingTimer,rankingRequest=0,lastRanking;
function showRankings(members){
  const key=JSON.stringify(members);
  if(key===lastRanking)return;
  rankShips.clear();
  const rows=document.createDocumentFragment();
  members.forEach((member,i)=>{
    const tier=IslandModels.tier(member.hours);
    const row=document.createElement('li'),place=document.createElement('span');
    const info=document.createElement('div'),name=document.createElement('bdi');
    const ship=document.createElement('small'),level=document.createElement('strong');
    const duration=document.createElement('span');
    place.className='place';
    place.textContent=(i+1)+'위';
    name.textContent=member.name;
    name.title=member.name;
    ship.textContent=ranks[tier];
    level.textContent='Lv. '+(tier+1);
    duration.className='rank-time';
    duration.textContent=format(member.hours);
    if(member.self)row.setAttribute('aria-current','true');
    info.append(name,level,ship);
    row.append(place,rankShips.buttonFor(member,tier),info,duration);
    rows.append(row);
  });
  rankList.replaceChildren(rows);
  ui('rank-count').textContent='현재 멤버 '+members.length.toLocaleString('ko-KR')+'명';
  const mine=members.findIndex(m=>m.self);
  myRank.hidden=mine<0;
  myRank.textContent='내 순위 '+(mine+1)+'위';
  lastRanking=key;
}
myRank.onclick=()=>rankList.querySelector('[aria-current]')?.scrollIntoView({block:'center',behavior:reduced?'instant':'smooth'});
async function refreshRankings(){
  if(!rankings.open||stopped)return;
  const request=++rankingRequest;
  let delay=30000;
  try{
    if(document.hidden){delay=5000;return}
    const res=await fetch('/api/v1/island/rankings',{
      headers:{'X-Island-Token':token},cache:'no-store',signal:AbortSignal.timeout(12000)
    });
    if(!res.ok)throw new Error();
    const {members}=await res.json();
    if(request!==rankingRequest||!rankings.open)return;
    showRankings(members);
    ui('rank-status').textContent='';
  }catch{
    if(request!==rankingRequest)return;
    ui('rank-status').textContent='순위를 불러오지 못했어요. 5초 후 다시 시도합니다.';
    delay=5000;
  }finally{
    if(request===rankingRequest&&rankings.open)rankingTimer=setTimeout(refreshRankings,delay);
  }
}
rankings.onclose=()=>{
  clearTimeout(rankingTimer);
  rankingRequest++;
  lastRanking=null;
  rankShips.clear();
  rankList.replaceChildren();
  ui('rank-count').textContent='';
  myRank.hidden=true;
};
let drawnPortrait,requestedPortrait;
async function drawPortrait({level,color}){
  const key=level+':'+(color||'');
  if(key===drawnPortrait||key===requestedPortrait)return;
  drawnPortrait=null;
  requestedPortrait=key;
  thumbnail.hidden=true;
  try{
    const draw=await loadShipPreview();
    if(captain.hidden||key!==requestedPortrait)return;
    draw(thumbnail,level-1,-.42,level===1?.62:.32,color);
    drawnPortrait=key;
    thumbnail.hidden=false;
  }catch{
    // Keep the painted sail and the live stats usable without a preview.
  }finally{
    if(key===requestedPortrait)requestedPortrait=null;
  }
}
function setLogOpen(open){
  const restoreFocus=captain.contains(document.activeElement);
  captain.hidden=!open;
  logButton.setAttribute('aria-expanded',String(open));
  if(open)display();
  else if(restoreFocus)logButton.focus({preventScroll:true});
}
logButton.onclick=()=>setLogOpen(captain.hidden);
ui('log-close').onclick=()=>setLogOpen(false);
let setCatalogueLevel;
let paintVersion=0;
const shipColor=color=>color?parseInt(color.slice(1),16):-1;
async function applyPaint(color){
  const res=await fetch('/api/v1/island/ship-color',{
    method:'POST',headers:{'X-Island-Token':token,'Content-Type':'application/json'},
    body:JSON.stringify({color}),signal:AbortSignal.timeout(12000)
  }).catch(()=>null);
  if(res?.status===401||res?.status===403)throw new Error('입장 권한을 확인하고 다시 열어 주세요.');
  if(!res?.ok)throw new Error('저장하지 못했어요. 다시 시도해 주세요.');
  paintVersion++;
  state.me.color=color;
  const ship=fleet.get(state.me.id);
  if(ship)ship.color=shipColor(color);
  display();
}
function display(){
  const m=state.byId.get(follow)||state.me;
  const {trip,upgrade}=fleet.get(m.id)??{};
  const level=m.level-1,next=levels[level+1],port=state.rooms[focus],room=state.rooms[m.room];
  ui('mode').textContent=state.guild;
  // Ships may still be sailing away after their owners have left voice.
  const online=state.byId.size-(state.me.room<0?1:0);
  ui('population').textContent='음성 채널 '+(sites.length-1)+'개 · '+online+'명 접속';
  ui('log-label').textContent=m===state.me?'내 배 정보':'선박 정보';
  ui('title').textContent=ranks[level];
  ui('owner').textContent=m.name;
  ui('level').textContent='Lv. '+m.level;
  ui('hours').textContent=format(m.hours);
  ui('next').textContent=next?'다음 배 · '+ranks[level+1]:'최고 단계';
  ui('remaining').textContent=next?format(next-m.hours)+' 남음':'';
  if(!captain.hidden)drawPortrait(m);
  const pct=next?Math.floor((m.hours-levels[level])/(next-levels[level])*100):100;
  ui('percent').textContent=pct+'%';
  ui('meter').setAttribute('aria-valuenow',pct);
  ui('meter').firstElementChild.style.width=pct+'%';
  const stage=state.serverHours>=3000?'해양 왕국':state.serverHours>=1000?'무역 도시':'항구 마을';
  ui('news').textContent=focus===WRECK?'외해의 난파선 · 바다를 눌러 복귀':
    focus===0?'본섬 · '+stage+' · '+format(state.serverHours):
    upgrade?'선박 업그레이드 중 · Lv. '+upgrade.from+' → '+upgrade.to:
    port&&!follow?port.name+' · '+port.members.length+(port.members.some(p=>fleet.get(p.id)?.trip)?'명 접속':'명 정박 중'):
    trip?.departure?'내 배가 출항하고 있어요.':
    room&&trip?(trip.arrival?room.name+' · 입항 중':'항해 중 → '+room.name):
    room?room.name+'에 정박 중'+(m.muted?' · 음소거':'')+(m.stream?' · 방송 중':''):
    '음성 채널에 접속하면 내 배가 나타나요.';
  for(const id of ['mode','owner','hours','news'])ui(id).title=ui(id).textContent;
  if(ui('ports').open)channelList();
  if(ui('guide').open)setCatalogueLevel(state.me.level,state.me.color);
}
for(const [button,panel] of [['book','guide'],['rooms','ports'],['trophy','rankings'],['quality','settings']]){
  const drawer=ui(panel);
  ui(button).onclick=()=>{
    setLogOpen(false);
    if(panel==='ports')channelList();
    if(panel==='guide'){
      setCatalogueLevel??=mountShipCatalogue(drawer.querySelector('.catalogue'),applyPaint);
      setCatalogueLevel(state.me.level,state.me.color);
    }
    drawer.showModal();
    if(panel==='rankings'){
      ui('rank-status').textContent='순위를 불러오는 중…';
      refreshRankings();
    }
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
const panels=[...root.querySelectorAll('.brand-block,.hud button'),logButton,captain];
let mapInsetX=0,mapInsetY=0;
// Discord can resize the iframe before the SDK signals PiP, or leave it
// at its normal size. Keep both signals independent during transitions.
const smallView=matchMedia('(max-width: 520px) and (max-height: 300px)');
let pictureInPicture=false,mini=false;
function updateViewMode(){
  const next=pictureInPicture||smallView.matches;
  if(next===mini)return;
  mini=next;
  root.classList.toggle('mini',mini);
  hover=preview=litRoom=-1;
  hoverShip=null;
  lightProgress=0;
  targets=[];
  canvas.style.cursor='grab';
  measurePanels();
}
smallView.addEventListener('change',updateViewMode);
updateViewMode();
function measurePanels(){
  if(mini){
    avoid=[];
    mapInsetX=mapInsetY=0;
    return;
  }
  avoid=panels.map(el=>el.getBoundingClientRect()).filter(r=>r.width&&r.height)
    .map(r=>({x:r.left+r.width/2,y:r.top+r.height/2,w:r.width,h:r.height}));
  // The expanded logbook repels labels, but never reframes the map.
  const width=root.clientWidth,height=root.clientHeight;
  // Reserve one control at the edge, independent of the horizontal toolbar's labels.
  const edgeButton=ui('me').getBoundingClientRect();
  mapInsetX=Math.min(width*.08,width-edgeButton.right+edgeButton.height);
  mapInsetY=Math.min(height*.34,root.querySelector('.brand-block').getBoundingClientRect().bottom
    +height-logButton.getBoundingClientRect().top);
}
const panelObserver=new ResizeObserver(measurePanels);
panelObserver.observe(root);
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
  targets=[];
}
function resize(){
  if(root.hidden||!renderer||!state)return;
  w=Math.max(1,canvas.clientWidth);h=Math.max(1,canvas.clientHeight);
  if(portrait!==(w/h<.86)){
    layout();
    for(const [id,ship] of fleet){
      ship.yielding=null;
      if(ship.trip?.departure&&!state.indices.has(ship.user.channel_id)){
        renderer.removeVessel(ship);
        fleet.delete(id);
        continue;
      }
      ship.berth=berth(sites[ship.user.room],ship.user.slot);
      ship.trip=IslandVoyage.rechart(sites,ship.user,ship.trip);
    }
    IslandVoyage.planYields(sites,fleet,t);
    display();
  }
  setResolution();
}
new ResizeObserver(resize).observe(canvas);

function syncWorld(world){
  const prev=state, previousSites=sites, next=islandWorld(world,prev);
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
    if(m?.room>0)focus=m.room;
    else if(state.indices.has(oldRoom))select(state.indices.get(oldRoom));
    else overview();
  }else if(oldRoom){
    if(!state.indices.has(oldRoom))overview();
    else focus=state.indices.get(oldRoom);
  }
  let plotTraffic=changed;
  for(const [id,ship] of fleet){
    if(changed)ship.yielding=null;
    if(state.byId.get(id)?.room>0)continue;
    if(ship.trip?.departure&&!changed)continue;
    const room=state.indices.get(ship.user.channel_id);
    // The last user of a temporary room can leave in the same poll in which
    // the island disappears. Keep only a non-interactive hull on the old course.
    const chart=room?sites:previousSites;
    if(room)ship.user={...ship.user,room};
    ship.upgrade=null;
    ship.mesh.geometry=renderer.models['Ship'+ship.user.level];
    ship.yielding=null;
    ship.trip=ship.trip?.departure
      ? IslandVoyage.rechart(chart,ship.user,ship.trip)
      : IslandVoyage.leave(chart,ship.user,t,reduced);
    if(ship.trip){
      plotTraffic=true;
    }else{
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
    ship.color=shipColor(user.color);
    ship.own=user.id===state.me.id;
    ship.upgrade=nextUpgrade(old,user,ship.upgrade,reduced);
    ship.mesh.geometry=renderer.models['Ship'+(ship.upgrade?.from??user.level)];
    ship.berth=berth(sites[user.room],user.slot);
    ship.size=user.slot<2?.79:user.slot<12?.71:.6;
    ship.mesh.scale.setScalar(ship.size);
    ship.base.scale.setScalar(ship.size*1.06);
    // The viewer can open the activity just after joining voice. Other
    // members in that first snapshot are already at their moorings.
    const alreadyDocked=!prev && user.id!==state.me.id;
    const prior=ship.trip;
    ship.trip=IslandVoyage.plan(sites,user,old,state.indices,ship.trip,t,alreadyDocked,reduced);
    if(ship.trip){
      ship.yielding=null;
      if(!ship.trip.arrival&&ship.trip!==prior)plotTraffic=true;
    }
    if(!old||old.room<0){
      ship.opacity=ship.trip?.arrival?0:1;
      ship.mesh.rotation.y=ship.trip?IslandVoyage.sample(ship.trip,ship.berth,t).angle:ship.berth[2];
    }
  }
  if(plotTraffic)IslandVoyage.planYields(sites,fleet,t);
  display();
}
function moveShips(dt){
  let i=0,refreshHud=false;
  for(const [id,o] of fleet){
    const {level}=o.user;
    let [x,z,angle]=o.berth;
    o.opacity=1;
    o.wake=0;
    o.course=null;
    if(o.trip){
      const pose=IslandVoyage.sample(o.trip,o.berth,t);
      ({x,z,angle}=pose);
      o.opacity=pose.opacity;
      o.wake=pose.wake;
      o.course=pose.course;
      if(t>=o.trip.begin+o.trip.duration){
        refreshHud=true;
        if(o.trip.departure){
          renderer.removeVessel(o);
          fleet.delete(id);
          continue;
        }
        o.trip=null;
      }
    }else if(!reduced){
      angle+=.04*sin(t*.9+i);
      if(o.yielding && t>=o.yielding.end)o.yielding=null;
      if(o.yielding){
        const shift=IslandVoyage.yieldPose(o.yielding,t);
        x+=shift.x;z+=shift.z;angle+=shift.yaw;
        o.wake=shift.wake;
      }
    }
    const bob=reduced?0:.036*sin(t*1.92+i++*1.9)*(1-.75*weather.waves);
    const d=angle-o.mesh.rotation.y;
    o.mesh.rotation.y+=Math.atan2(sin(d),cos(d))*(reduced?1:1-exp(-dt*10));
    let lift=0,roll=0,trim=0;
    const heading=o.mesh.rotation.y;
    if(weather.waves){
      const {height,dx,dz}=renderer.surfaceAt(x,z);
      lift=height;
      // Resolve the local surface gradient along the beam and keel.
      roll=-Math.atan(dx*sin(heading)+dz*cos(heading))*.83;
      trim=Math.atan(dx*cos(heading)-dz*sin(heading))*.66;
    }
    o.mesh.rotation.x=bob+roll;o.mesh.rotation.z=bob*.65+trim;
    // Let an incoming hull finish fading in before starting its reveal.
    if(o.upgrade&&o.opacity===1&&advanceUpgrade(o.upgrade,t)){
      o.mesh.geometry=renderer.models['Ship'+level];
      o.upgrade=null;
      refreshHud=true;
    }
    o.mesh.position.set(x,lift+hullHeight(bob,o.upgrade),z);
    o.base.position.set(x,lift+.008,z);
    o.base.rotation.set(-PI/2+roll,heading,trim,'YZX');
  }
  if(refreshHud)display();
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
  if(!reduced)IslandWeather.precipitation(ctx,w,h,t,weather,quality===2||ratio<.79);
  if(focus===WRECK)return;
  const u=h/cam.span;
  effects(u);
  if(mini)return;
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
    if(ship.trip?.departure)continue;
    const {id,name,room}=ship.user;
    if(focus>=0&&focus!==room)continue;
    const {x,y,z}=ship.mesh.position;
    const [a,b]=project(x,y+.69,z);
    if(a<0||b<0||a>w||b>h)continue;
    if(ship.opacity<=.25)continue;
    const own=id===state.me.id, highlighted=hoverShip===id;
    if(!own&&!highlighted&&!ship.upgrade&&u<8)continue;
    const box={id:room,ship:id};
    targets.push({...box,x:a,y:b,w:Math.max(18,2.68*u*ship.size),h:Math.max(17,1.92*u*ship.size)});
    if(ship.upgrade&&(!follow||follow===id)){
      const {from,to,progress}=ship.upgrade;
      const top=project(x,y+3.4*ship.size,z)[1];
      ctx.globalAlpha=clamp(Math.min(progress*6,(1-progress)*5));
      tag('Lv. '+from+' → '+to,a,Math.min(top-15,b-30)-progress*9,false);
      ctx.globalAlpha=1;
    }
    if(follow)continue;
    ctx.globalAlpha=clamp((ship.opacity-.25)/.75);
    if((highlighted||own)&&!ship.upgrade)loop(x,z,1.35*ship.size,ship.course?'#ffffff99':own?'#ffdf86':'#c4fff8');
    if(own||highlighted||(focus===room&&state.rooms[room].members.length<=7)){
      const pos=tag(name+(own?' · 나':''),a,b+Math.max(21,u*.81+12),own);
      targets.push({...box,...pos});
    }
    ctx.globalAlpha=1;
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
    return {x,z,y:y+.69,pitch,yaw,span:Math.max(5.86,5.3/aspect)/zoom};
  }
  if(focus===0)return {x:0,z:0,y:3.15,pitch,yaw,span:Math.max(18.2,24.6/aspect)/zoom};
  const c=cos(yaw),s=sin(yaw),rise=sin(pitch),up=cos(pitch);
  if(focus>0){
    const {x,z}=sites[focus];
    // Frame the pier and its fleet in camera space, including tall sails.
    // A radius around the island would leave half the view empty.
    let left=-3.2,right=3.2,top=Math.min(-3.2*rise-1.2*up,-1.1*rise-4.9*up),bottom=3.5*rise;
    for(const ship of fleet.values()){
      const m=ship.user;
      if(m.channel_id!==state.rooms[focus].id)continue;
      const {size}=ship;
      let [a,b]=ship.berth;
      if(ship.trip?.departure){
        // Pan ahead of the bow, then ease back as the hull disappears.
        const [endX,endZ]=ship.trip.path.at(-1);
        const f=clamp((t-ship.trip.begin)/(ship.trip.duration*.65));
        const lead=f*f*(3-2*f),weight=clamp(ship.opacity*4);
        a=lerp(x,lerp(a,endX,lead),weight);
        b=lerp(z,lerp(b,endZ,lead),weight);
      }
      const dx=a-x,dz=b-z,u=dx*c-dz*s,v=dx*s+dz*c,r=2*size;
      left=Math.min(left,u-r);right=Math.max(right,u+r);
      top=Math.min(top,(v-r)*rise-3.3*size*up);
      bottom=Math.max(bottom,(v+r)*rise);
    }
    const u=(left+right)/2,v=(top+bottom)/(2*rise);
    const span=Math.max(9.6,10.6/aspect,bottom-top+3.6,(right-left+2.4)/aspect);
    return {x:x+u*c+v*s,z:z-u*s+v*c,y:0,pitch,yaw,span:span/zoom};
  }
  let spread=0,reach=0;
  for(const site of sites){
    spread=Math.max(spread,abs(site.x*c-site.z*s)+5.4);
    reach=Math.max(reach,abs(site.x*s+site.z*c)*rise+5.8);
  }
  for(const ship of fleet.values()){
    const [x,z]=ship.berth;
    spread=Math.max(spread,abs(x*c-z*s)+1.6);
    reach=Math.max(reach,abs(x*s+z*c)*rise+3);
  }
  const availableWidth=portrait?w:w-2*mapInsetX;
  const span=Math.max(24.55,22/aspect,2*spread*h/availableWidth,2*reach*h/(h-mapInsetY));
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
  if(!drag.moved&&!mini){
    const q=hit(e);
    if(q&&e.pointerType==='touch'&&focus<0&&!q.ship&&q.id>0&&preview!==q.id)preview=q.id;
    else if(q)select(q.id,q.ship);
    else if(!captain.hidden)setLogOpen(false);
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
  if(event.key!=='Escape'||root.hidden||mini||root.querySelector('dialog[open]'))return;
  if(!captain.hidden)setLogOpen(false);
  else select(-1);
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
  advanceWeather(dt);
  renderer.setWeather(weather,t);
  moveShips(dt);
  const light=islandLightingAt(Date.now()+serverOffsetMs);
  mood=light.period;
  const target=targetView(), rate=reduced?1:1-exp(-dt*9.4);
  for(const key in target)cam[key]=lerp(cam[key],target[key],rate);
  const opacity=illuminate(dt);
  renderer.draw(t,cam,mood,light.dawn,quality===2||ratio<.79,litRoom,opacity);
  overlay(opacity);
  if(entering)revealMap();
}
function resume(){
  cancelAnimationFrame(raf);
  fpsStart=performance.now();frameCount=0;last=fpsStart-40;
  if(!document.hidden&&!root.hidden)raf=requestAnimationFrame(frame);
}
document.addEventListener('visibilitychange',resume);
const status=ui('status');
let entering=false;
function showEntry(stage,message,action=null){
  status.dataset.stage=stage;
  ui('message').textContent=message;
  ui('retry').hidden=!action;
  ui('retry').onclick=action;
  status.hidden=false;
}
function retry(message,action){
  showEntry('error',message,action);
}
function revealMap(){
  // Keep the painting visible until the first WebGL frame is on screen.
  entering=false;
  showEntry('ready','입항 완료');
  if(reduced)status.hidden=true;
  else setTimeout(()=>{
    if(status.dataset.stage==='ready')status.hidden=true;
  },400);
}
function dismiss(){
  stopped=true;
  entering=false;
  cancelAnimationFrame(raf);
  for(const dialog of [...root.querySelectorAll('dialog[open]')].reverse())dialog.close();
  root.hidden=true;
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
  if(root.hidden)showEntry('world','섬과 선박 정보를 불러오는 중…');
  let world;
  const version=paintVersion;
  try{
    const res=await fetch('/api/v1/island/world',{
      headers:{'X-Island-Token':token},cache:'no-store',signal:AbortSignal.timeout(12000)
    });
    if(res.status===401||res.status===403){
      dismiss();
      showEntry('error',embedded?'활동을 다시 열거나 서버 역할을 확인해 주세요.':
        '개인 링크가 만료되었거나 접근 권한이 없어요. 디스코드에서 /아일랜드를 다시 입력해 주세요.');
      return;
    }
    if(!res.ok)throw new Error('Unavailable');
    world=await res.json();
    // An older in-flight snapshot must not undo a successful save.
    if(version!==paintVersion){
      const me=world.members.find(m=>m.id===world.self_id);
      if(me)me.color=state.me.color;
    }
    if(stopped)return;
  }catch{
    if(stopped)return;
    if(root.hidden)showEntry('error',ui('connection').textContent);
    else ui('connection').hidden=false;
    setTimeout(refresh,5000);
    return;
  }
  ui('connection').hidden=true;
  if(!renderer){
    showEntry('models','3D 항구를 준비하는 중…');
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
    if(first)checkWeather();
    if(root.hidden){
      root.hidden=false;
      resize();
      measurePanels();
      Object.assign(cam,targetView());
      entering=true;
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
  showEntry('account','디스코드 계정을 확인하는 중…');
  try{
    const {enterIsland}=await import(sdkUrl.href);
    token=await enterIsland(pip=>{
      pictureInPicture=pip;
      updateViewMode();
    });
  }catch(error){
    const notice=error?.notice||'[SDK 파일] 활동 모듈을 불러올 수 없어요. 웹 서비스 빌드를 확인해 주세요.';
    retry(notice+' 디스코드에서 /아일랜드로 개인 링크를 받을 수 있어요.',()=>location.reload());
    return;
  }
  await refresh();
}
if(embedded)connect();
else if(/^[0-9.]+[A-Za-z0-9_-]+$/.test(token)&&token.length<=100)refresh();
else showEntry('notice','디스코드에서 아일랜드 입장하기를 누르거나 /아일랜드로 개인 링크를 받아 주세요.');
})();
