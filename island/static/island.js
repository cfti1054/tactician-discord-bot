(()=>{
'use strict';
const {
  levels, ranks, tier, ship, makeMesh, resetSeed, viewMatrix,
  tau, sin, cos, mix, add, sub, mul, dot, unit, cross, up, polar, rotate,
  random, range, tint, rgb, tri, quad, block, pole, tube, cyl, rings,
  ivory, red, slate, iron, wood, plank, gold, grass, pine, rock
} = IslandModels;
const root=document.getElementById('mjb-islands');
const ui=name=>root.querySelector('#mi-'+name);
const canvas=ui('view'),overlay=ui('fx'),ctx=overlay.getContext('2d');
const clamp=(x,a=0,b=1)=>Math.min(b,Math.max(a,x));
const initial=[
  ['나',29,0,'#ff7444'],['하루',18,0,'#ffbb38'],['모카',67,0,'#bd81ff'],
  ['루나',138,1,'#e15265'],['별이',4,1,'#69c9ef'],['하늘',42,2,'#2fb7aa'],
  ['라온',220,2,'#ef80b3'],['두부',9,3,'#d5a55e'],['유리',530,3,'#7be1d7']
];
const themes=['야자 해변','요새','벚꽃 무대','눈꽃 숲'];
const startingRooms=[['수다방',0],['게임방',1],['음악방',2],['잠수방',3]];
const channelScale=.666;
const sites=[[-12.1,-7.55],[12.1,-7.55],[-12.1,7.67],[12.1,7.67],[0,13.82],[0,-14.15]];
const still=matchMedia('(prefers-reduced-motion: reduce)').matches;
const valid=(v,max)=>Number.isSafeInteger(v)&&v>=0&&v<=max;
function format(n){
  const minutes = Math.round(n*3600)/60;
  const hours = Math.floor(minutes/60), remainder = Math.floor(minutes%60);
  if(!hours && minutes>0 && minutes<1)return '1분 미만';
  return (hours || !remainder ? hours.toLocaleString('ko-KR')+'시간' : '') +
    (remainder ? (hours?' ':'')+remainder+'분' : '');
}
const embedded = new URLSearchParams(location.search).has('frame_id') ||
  location.hostname.endsWith('.discordsays.com');
const live = embedded || location.hash.length > 1;
let token = new URLSearchParams(location.hash.slice(1)).get('me') || '';
const demoKey = 'mjb.demo.v1';
function restore(){
  let s;
  try { s=JSON.parse(localStorage.getItem(demoKey)) } catch { /* Storage is optional. */ }
  const rooms=sites.map((site,i)=>{
    const r=s?.rooms?.[i];
    if(r===null)return null;
    if(typeof r?.name==='string'&&r.name.trim()&&valid(r.theme,3))
      return {name:r.name.slice(0,16),theme:r.theme};
    const base=startingRooms[i];
    return base?{name:base[0],theme:base[1]}:null;
  });
  const members=initial.map(([name,hours,room,color],i)=>{
    const m=s?.members?.[i];
    const target=m?m.room:room;
    const channel=valid(target,5)&&rooms[target]?target:-1;
    return {name,color,room:channel,hours:valid(m?.hours,1e8)?m.hours:hours,
      muted:channel>=0&&(m?!!m.muted:i===7||i===8),stream:channel>=0&&(m?!!m.stream:i===3)};
  });
  return {rooms,members,selected:valid(s?.selected,8)?s.selected:0,period:valid(s?.period,2)?s.period:0,
    paused:s?!!s.paused:still,serverHours:valid(s?.serverHours,1e9)?s.serverHours:946,lit:true};
}
let state=live ? {rooms:[],members:[{room:-1,hours:0}],selected:0,period:0,paused:still,serverHours:0} : restore();
const people=id=>state.members.map((v,i)=>v.room===id?i:-1).filter(i=>i>=0);
const selected=()=>state.members[state.selected];
const occupied=()=>state.rooms.map((room,i)=>room?i:-1).filter(i=>i>=0);
let seconds=0,focus=-1,orbit=0,pitch=.754,zoom=1,dirty=true,rebuild=true;
let route=null,hover=-1,animation=null;
const overview=()=>{focus=-1;zoom=1;pitch=.754;orbit=0;dirty=true;request()};
function save(){
  if(live)return;
  try { localStorage.setItem(demoKey,JSON.stringify(state)) } catch { /* Private browsing. */ }
}
function menu(el,options,value){
  // Keep native pickers open across polls when the choices haven't changed.
  const changed=el.length!==options.length||options.some(([key,label],i)=>
    el.options[i].value!==String(key)||el.options[i].textContent!==label);
  if(changed)el.replaceChildren(...options.map(([key,label])=>new Option(label,key)));
  el.value=String(value);
  if(el.selectedIndex<0)el.selectedIndex=0;
}
menu(ui('theme'),themes.map((t,i)=>[i,t]),0);
function showRoom(id){
  focus=id;zoom=1;orbit=.12;pitch=id===5 ? .91 : .685;dirty=true;
  if(id>=0)ui('channel').value=id;
  display(id<0?'본섬 · 서버 누적 '+format(state.serverHours)+' · '+serverStage():
    state.rooms[id].name+' · '+(people(id).map(i=>state.members[i].name).join(', ')||'지금은 비어 있어요.'));
}
function inspect(i,closeUp=true){
  state.selected=i;
  const m=selected();
  if(closeUp&&m.room>=0){focus=m.room;orbit=.09;pitch=m.room===5 ? .91 : .685;zoom=1}
  if(m.room<0)overview();
  ui('channel').value=live?m.room:occupied().find(id=>id!==m.room)??m.room;
  display();save();
}
function channelList(){
  const list=ui('list');list.replaceChildren();
  const action=(name,fn)=>{
    const b=document.createElement('button');b.type='button';b.className='btn btn-ghost';
    b.textContent=name;b.onclick=fn;return b;
  };
  for(const i of occupied()){
    const room=state.rooms[i],row=document.createElement('article'),line=document.createElement('div');
    line.className='mi-line';
    const title=document.createElement('strong');
    title.textContent=room.name+' · '+people(i).length+'명';
    const buttons=document.createElement('div');buttons.className='viz-controls';
    buttons.append(action('섬 보기',()=>showRoom(i)));
    if(!live&&occupied().length>1){
      const remove=action('삭제',()=>{
        const confirm=action('삭제 확정',()=>{
          if(route)return;
          for(const v of state.members)if(v.room===i){v.room=-1;v.muted=false;v.stream=false}
          state.rooms[i]=null;rebuild=true;overview();display(room.name+' 섬이 사라지고 정박한 배들이 퇴장했어요.');save();
        });
        buttons.replaceChildren(confirm,action('취소',channelList));
      });
      remove.disabled=!!route;buttons.append(remove);
    }
    line.append(title,buttons);
    const text=document.createElement('p');text.className='text-small';
    text.textContent=themes[room.theme]+' · '+(people(i).map(j=>state.members[j].name).join(', ')||'비어 있음');
    row.append(line,text);list.append(row);
  }
}
function serverStage(){return state.serverHours>=3000?'해양 왕국':state.serverHours>=1000?'무역 도시':'항구 마을'}
function display(note=''){
  const m=selected(),level=tier(m.hours),next=levels[level+1];
  const destination=Number(ui('channel').value);
  const ids=occupied(),online=state.members.filter(v=>v.room>=0).length;
  ui('population').textContent='채널 '+ids.length+'개 · 접속 '+online+'명';
  ui('open').disabled=ids.length===sites.length||!!route;
  if(ui('create').hidden)ui('open').textContent=ids.length===sites.length?'채널 6개 사용 중':'+ 채널 만들기';
  ui('member').disabled=!!route;
  menu(ui('member'),state.members.map((v,i)=>[i,v.name+' · '+(state.rooms[v.room]?.name||'미접속')]),state.selected);
  menu(ui('channel'),ids.map(i=>[i,state.rooms[i].name+' · '+people(i).length+'명']),ids.includes(destination)?destination:ids[0]);
  if(!live&&Number(ui('channel').value)===m.room&&ids.length>1)ui('channel').value=ids.find(id=>id!==m.room);
  ui('title').textContent=m.name+' · '+ranks[level]+'  Lv.'+(level+1);
  ui('level').textContent=format(m.hours)+(next?' · '+ranks[level+1]+'까지 '+format(next-m.hours):' · 최고 단계');
  const pct=next?Math.floor((m.hours-levels[level])/(next-levels[level])*100):100;
  ui('meter').setAttribute('aria-valuenow',pct);ui('meter').firstElementChild.style.width=pct+'%';
  const room=state.rooms[m.room];
  ui('news').textContent=note||(room?room.name+'에 정박 중 · '+(m.muted?'마이크 꺼짐':'마이크 켜짐')+(m.stream?' · 방송 중':''):live?'디스코드 음성 채널에 접속하면 내 배가 나타나요.':'접속할 음성 채널을 선택해 보세요.');
  ui('join').textContent=route?'항해 중':room?'채널 이동':'입장';
  ui('channel').disabled=!ids.length||!!route;
  ui('join').disabled=!!route||Number(ui('channel').value)===m.room;
  ui('leave').disabled=!!route||!room;
  ui('me').disabled=!!route;
  for(const control of root.querySelectorAll('[data-hours],#mi-mute,#mi-stream'))control.disabled=!!route||!room;
  ui('mute').textContent=m.muted?'마이크 켜기':'마이크 끄기';
  ui('stream').textContent=m.stream?'방송 끄기':'방송 켜기';
  ui('day').textContent=['노을 보기','밤 보기','낮 보기'][state.period];
  ui('motion').textContent=state.paused?'재생':'일시정지';
  channelList();dirty=true;request();
}
if(!live){
function toggleCreate(open){
  ui('create').hidden=!open;ui('open').textContent=open?'취소':'+ 채널 만들기';
  ui('open').setAttribute('aria-expanded',String(open));ui('error').textContent='';
  if(open)ui('name').focus();
}
ui('open').onclick=()=>toggleCreate(ui('create').hidden);
ui('create').onsubmit=e=>{
  e.preventDefault();
  const name=ui('name').value.trim(),id=state.rooms.indexOf(null);
  if(!name||state.rooms.some(r=>r?.name===name)){ui('error').textContent='비어 있지 않은 새 채널 이름을 입력해 주세요.';return}
  if(id<0||route)return;
  state.rooms[id]={name,theme:Number(ui('theme').value)};
  toggleCreate(false);ui('name').value='';overview();
  animation={id,start:seconds};rebuild=true;
  display(name+' 섬이 생겼어요. '+(selected().room<0?'입장':'채널 이동')+'을 누르면 이 섬으로 항해해요.');
  ui('channel').value=id;ui('join').disabled=false;save();
};

ui('channel').onchange=()=>{ui('join').disabled=Number(ui('channel').value)===selected().room};
ui('join').onclick=()=>moveTo(Number(ui('channel').value));
ui('leave').onclick=()=>moveTo(-1);
for(const [id,key] of [['mute','muted'],['stream','stream']])ui(id).onclick=()=>{
  selected()[key]=!selected()[key];display();save();
};
for(const b of root.querySelectorAll('[data-hours]'))b.onclick=()=>{
  const m=selected(),before=tier(m.hours),amount=Number(b.dataset.hours);
  m.hours+=amount;state.serverHours+=amount;
  const upgraded=tier(m.hours)>before;
  rebuild=true;
  if(upgraded){focus=m.room;orbit=0;pitch=m.room===5 ? .91 : .685;zoom=1;animation={ship:state.selected,start:seconds}}
  display((upgraded?'선박이 '+ranks[tier(m.hours)]+' 단계로 성장했어요. ':'')+state.rooms[m.room].name+'에서 보낸 '+format(amount)+'을 개인 선박과 본섬에 반영했어요.');
  save();
};
}
ui('member').onchange=()=>inspect(Number(ui('member').value),live);
ui('me').onclick=()=>inspect(0);
ui('map').onclick=()=>{overview();display('섬을 누르면 항구가 확대되고 배를 누르면 멤버의 선박을 볼 수 있어요.')};
ui('day').onclick=()=>{state.period=(state.period+1)%3;display();save()};
ui('motion').onclick=()=>{state.paused=!state.paused;if(state.paused){journeys.clear();if(route)arrive()}display();save()};
function stone(x,y,z,w,h,d,color=rock){
  const n=7,phase=range(0,1);
  const profile=Array.from({length:n},(_,i)=>[i*tau/n+phase,range(.83,1.21)]);
  const row=(s,t)=>profile.map(([a,r])=>[x+w*r*s*cos(a)+t*w*.11,y+h*(t+range(-.09,.09)),z+d*r*s*sin(a)]);
  const lo=row(.85,-.58),mid=row(1,.06),top=row(.67,.66);
  rings(lo,mid,tint(color,.77));rings(mid,top,color,.13);
  top.forEach((a,i)=>tri(a,[x,y+h*.81,z],top[(i+1)%n],tint(color,1.15)));
}
function fir(x,y,z,h){
  cyl(x,y,z,h*.66,h*.065,h*.035,wood,7);
  const shade=range(.77,1.07);
  for(let j=0;j<4;j++){
    const a=h*(.14+j*.179),r=h*(.253-.033*j);
    cyl(x,y+a,z,h*(.395-j*.012),r,0,tint(['#155447','#1f6c52','#358358','#58a265'][j],shade),8);
  }
}
function lamp(x,y,z,h=.69){
  cyl(x,y,z,h,.042,.037,iron,7);
  cyl(x,y+h,z,.065,.12,.11,iron,8);
  cyl(x,y+h+.06,z,.19,.073,.087,'#ffdd86',8,1);
  cyl(x,y+h+.25,z,.12,.133,.015,slate,8);
}
function fence(points,rails=true){
  points.forEach((p,i)=>{
    const [x,y,z]=p;
    cyl(x,y,z,.39,.051,.045,wood,6);cyl(x,y+.39,z,.045,.053,.05,plank,6);
    if(!i)return;
    const q=points[i-1];
    if(rails){
      for(const h of [.155,.32])tube(add(p,[0,h,0]),add(q,[0,h,0]),.029,plank,5);
    }else{
      let a=add(q,[0,.30,0]);
      for(let k=1;k<=7;k++){
        const f=k/7,b=[mix(q[0],x,f),mix(q[1],y,f)+.30-.115*sin(f*Math.PI),mix(q[2],z,f)];
        tube(a,b,.016,'#f2cf90',4);a=b;
      }
    }
  });
}
function box(x,y,z,r=.36){
  block([x,y+r/2,z],[r,r,r],wood);
  for(const i of [-1,1]){
    block([x,y+r/2,z+i*r*.5],[r*1.02,r*.13,.023],plank,0,0,.72);
    for(const s of [-1,1]){
      block([x+s*r*.45,y+r/2,z+i*r*.5],[r*.1,r,.026],plank);
      block([x,y+r/2+s*r*.45,z+i*r*.5],[r,r*.1,.026],plank);
    }
  }
}
function barrel(x,y,z){
  cyl(x,y,z,.43,.178,.177,wood,10);
  for(const h of [.05,.31])cyl(x,y+h,z,.055,.19,.19,slate,10);
  cyl(x,y+.426,z,.015,.156,.156,plank,10);
}
function cabin(x,y,z,s,angle,roof){
  const local=(a,b,c)=>add([x,y,z],rotate([a*s,b*s,c*s],angle));
  const piece=(a,b,c,w,h,d,color,tilt=0,mat=0)=>block(local(a,b,c),[w*s,h*s,d*s],color,angle,mat,tilt);
  piece(0,.09,0,1.93,.18,1.47,slate);
  piece(0,.63,0,1.79,1.04,1.34,ivory);
  for(const j of [-1,1]){
    tri(local(-.9,1.12,j*.67),local(.9,1.12,j*.67),local(0,1.86,j*.67),ivory);
    piece(j*.49,1.47,0,1.29,.126,1.71,roof,-j*.666);
    for(let k=-3;k<=3;k++)piece(j*.49,1.522,k*.246,1.32,.052,.035,tint(roof,1.15),-j*.666);
    for(const side of [-1,1]){
      piece(j*.5,1.44,side*.859,1.33,.098,.066,ivory,-j*.666);
      piece(j*.875,.63,side*.67,.082,1.07,.075,wood);
    }
    piece(j*.902,.68,0,.05,.48,.47,slate);
    piece(j*.93,.68,0,.018,.36,.34,'#ffd480',0,1);
    piece(j*.945,.68,0,.025,.37,.037,iron);
  }
  piece(0,1.9,0,.108,.093,1.81,tint(roof,.75));
  piece(.52,1.68,-.32,.246,.75,.236,'#995345');
  piece(.52,2.07,-.32,.32,.12,.31,slate);
  piece(-.38,.55,.688,.445,.88,.076,wood);
  piece(-.38,.54,.729,.342,.795,.027,'#215563');
  piece(-.26,.52,.756,.046,.048,.052,gold);
  piece(-.39,.15,.82,.59,.14,.29,plank);
  piece(.344,.71,.693,.56,.485,.063,slate);
  piece(.344,.71,.732,.448,.38,.039,'#ffd78b',0,1);
  piece(.344,.71,.756,.042,.41,.034,ivory);piece(.344,.71,.756,.463,.044,.034,ivory);
  piece(.344,.436,.778,.648,.073,.17,wood);
  for(let i=0;i<5;i++)piece(.135+.104*i,.51,.77,.08,.095,.074,i%2?red:grass);
  piece(0,1.42,.68,.26,.20,.04,slate);
  piece(0,1.42,.708,.17,.12,.04,gold,0,1);
}
const tower=[-1.55,1.16,5.45],beacon=add(tower,[0,3.84,0]);
function lighthouse(){
  const [x,y,z]=tower;
  const layer=(base,h,r,R,col,n=20,mat=0)=>cyl(x,y+base,z,h,r,R,col,n,mat);
  layer(0,.16,.96,.94,'#848481');
  layer(.16,.12,.875,.854,'#c6b69d');
  layer(.28,.21,.765,.759,slate);
  layer(.49,1.05,.726,.636,ivory);
  layer(1.54,.11,.66,.65,'#b63d2c');
  const turn=.38;
  const door=(h,r,w,height,depth,color,mat=0)=>block(add(tower,rotate([0,h,r],turn)),[w,height,depth],color,turn,mat);
  door(.814,.691,.456,.88,.11,wood);door(.8,.756,.339,.79,.046,'#1c4351');
  door(1.02,.789,.16,.19,.03,'#ffe498',1);door(.34,.865,.58,.145,.296,slate);
  layer(1.65,.672,.636,.579,red);
  layer(2.322,.79,.579,.51,ivory);
  for(const [h,a,r] of [[1.14,1.76,.66],[1.94,-.42,.615],[2.63,.68,.563],[2.7,3.54,.56],[2.64,-1.22,.56]]){
    for(const [w,d,col,m] of [[.215,0,slate,0],[.127,.033,'#fada92',1]]){
      block(add(tower,rotate([0,h,r+d],a)),[w,w*1.64,.064],col,a,m);
    }
  }
  layer(3.112,.195,.52,.777,slate);
  layer(3.307,.122,.828,.828,iron);
  layer(3.429,.045,.836,.836,ivory);
  for(let i=0;i<18;i++){
    const a=i*tau/18;
    const base=add(tower,polar(a,.787,3.46));
    tube(base,add(base,[0,.335,0]),.018,iron,5);
    for(const h of [3.64,3.80])tube(add(tower,polar(a,.787,h)),add(tower,polar(a+tau/18,.787,h)),.017,iron,5);
  }
  layer(3.474,.116,.508,.514,red);
  layer(3.59,.57,.434,.434,'#ffed9e',12,2);
  for(let i=0;i<10;i++){
    const p=add(tower,polar(i*tau/10,.45,3.55));
    tube(p,add(p,[0,.66,0]),.029,iron);
  }
  layer(4.16,.105,.55,.55,iron);
  layer(4.265,.33,.611,.171,red);
  layer(4.595,.086,.18,.091,iron);
  layer(4.68,.32,.033,.015,iron);
  layer(4.99,.084,.064,.03,gold);
}
function base(x,z,r,h,sand=false,snow=false){
  const n=26;
  const outline=Array.from({length:n},(_,i)=>[i*tau/n,range(.94,1.085)]);
  const row=(k,y)=>outline.map(([a,v])=>[x+k*v*r*cos(a),y,z+k*v*r*.81*sin(a)]);
  const beach=sand?'#f8d48c':snow?'#e4f2f8':'#8fbc54';
  const layers=[row(1.08,-.35),row(1.036,.14),row(.959,h*.79),row(.905,h),row(.61,h+.008)];
  const colors=['#526077',sand?'#c79c67':'#86818b',sand?'#ffe5a0':snow?'#beddeb':'#739e3e',beach];
  for(let i=0;i<4;i++)rings(layers[i],layers[i+1],colors[i]);
  layers[4].forEach((p,i)=>tri(p,[x,h+.01,z],layers[4][(i+1)%n],tint(beach,range(.963,1.035))));
  for(let i=0;i<13;i++){
    const a=i*tau/13;
    if(sin(a)>.59&&Math.abs(cos(a))<.53)continue;
    const w=range(.11,.23)*r;
    stone(x+cos(a)*r,.19,z+.80*sin(a)*r,w,range(.28,.77)*h,w*.9,sand?'#b1937d':snow?'#a7c9de':'#747687');
  }
}
function dock(x,z,h,wide){
  const length=wide?2.07:1.68;
  const count=wide?11:9;
  for(let i=0;i<count;i++){
    const step=length*i/count,top=h-(h-.29)*clamp(i/(count-4));
    block([x,top,z+step],[.72,.137,length/count*.95],tint(plank,range(.85,1.1)));
    if(i===1||i===count-1||i===count-4)for(const s of [-1,1])cyl(x+s*.324,-.04,z+step,top+.32,.06,.056,wood,6);
  }
  const end=z+length-.22;
  if(wide){
    for(let i=-6;i<=6;i++)block([x+i*.18,.309,end],[.171,.122,.6],tint(plank,range(.83,1.09)));
    for(const s of [-1,1])cyl(x+s*1.1,0,end,.58,.07,.07,wood);
  }
  lamp(x-.327,.29,end,.48);
}
function pennant(x,y,z,h,color){
  cyl(x,y,z,h,.035,.024,wood,6);
  tri([x,y+h,z],[x,y+h-.36,z],[x+.65,y+h-.16,z+.09],color);
  cyl(x,y+h,z,.09,.06,.03,gold);
}
function turret(x,y,z,height,roof){
  cyl(x,y,z,height,.409,.391,'#e5c49d',10);
  cyl(x,y+height-.12,z,.16,.47,.47,slate,10);
  cyl(x,y+height+.04,z,.68,.565,.052,roof,10);
  cyl(x,y+height+.718,z,.12,.065,.016,gold,7);
  for(const a of [0,1.5,3.1,4.6]){
    block(add([x,y+height*.63,z],rotate([0,0,.394],a)),[.13,.335,.034],slate,a);
    block(add([x,y+height*.63,z],rotate([0,0,.42],a)),[.083,.24,.023],gold,a,1);
  }
}
function peak(x,z,rx,rz,h,lean,shade){
  const n=21;
  const angles=Array.from({length:n},(_,i)=>[i*tau/n,range(.83,1.14)]);
  const levels=[[1,0],[.87,.24],[.59,.60],[.41,.75],[.33,.937],[.17,1]];
  const rows=levels.map(([radius,level])=>angles.map(([a,s])=>{
    const variation=level===0?0:range(-.042,.042);
    return [x+cos(a)*rx*s*radius+lean*level,1.1+h*(level+variation),z+sin(a)*rz*s*radius+.15*level];
  }));
  for(let j=0;j<rows.length-1;j++)for(let i=0;i<n;i++){
    const next=(i+1)%n;
    const color=j===3||((i*3)%7<2&&j===2)?'#797775':shade;
    const c=tint(color,range(.82,1.14));
    tri(rows[j][i],rows[j+1][i],rows[j][next],c);
    tri(rows[j][next],rows[j+1][i],rows[j+1][next],tint(c,range(.86,1.19)));
  }
  rows.at(-1).forEach((a,i)=>tri(a,[x+lean,1.12+h,z+.15],rows.at(-1)[(i+1)%n],tint('#9bad56',range(.85,1.1))));
}
function road(path,w){
  for(let i=1;i<path.length;i++){
    const [x,z]=path[i-1],[u,v]=path[i];
    const len=Math.hypot(u-x,v-z),a=Math.atan2(v-z,x-u);
    block([(x+u)/2,1.181,(z+v)/2],[len+w*.6,.04,w],'#ddbc83',a);
  }
}
function cascade(){
  const path=[[-1.52,4.72,-1.4,.49],[-1.64,3.66,-.08,.55],[-1.99,2.88,.74,.62],[-2.46,2.04,1.76,.56],[-2.66,1.224,2.48,.71],[-2.79,1.216,3.05,.86],[-2.33,1.216,3.8,.87],[-2.61,1.216,4.56,.87],[-3.49,1.216,5.03,.80],[-3.82,1.216,5.76,.85],[-3.86,1.216,6.49,.84],[-3.93,.04,6.7,.99]];
  const point=([x,y,z,w],t)=>[x+t*w,y,z];
  for(let j=1;j<path.length;j++){
    const a=path[j-1],b=path[j],fall=a[1]-b[1]>.35;
    for(let i=0;i<9;i++){
      const f=i/9-.5,g=f+1/9;
      const c=fall?(i%3?'#6ccad6':'#d2f6ee'):(i===0||i===8?'#86d3c7':'#39a9bf');
      quad(point(a,f),point(b,f),point(b,g),point(a,g),c);
    }
    if(j===4||j===11)for(let i=0;i<9;i++){
      stone(b[0]+range(-.48,.48),b[1]+.048,b[2]+range(0,.17),.124,.108,.125,'#c9fbf9');
    }
  }
  for(let i=0;i<9;i++)block([-3.38+i*.153,1.318,4.53],[.148,.102,.55],i%2?plank:wood);
  for(const s of [-1,1])fence([[-3.38,1.31,4.53+.246*s],[-2.77,1.31,4.53+.246*s],[-2.15,1.31,4.53+.246*s]]);
}
function hub(){
  const n=74;
  const coast=Array.from({length:n},(_,i)=>{
    const a=i*tau/n;
    return [a,1+.052*sin(a*3+.6)+.047*cos(a*5-.36)+.036*sin(9*a)+range(-.035,.035)];
  });
  const edge=(k,h,jitter)=>coast.map(([a,r])=>[9.1*k*r*cos(a),h+range(-jitter,jitter),7.47*k*r*sin(a)]);
  const bands=[edge(1.04,-.55,.07),edge(1,.17,.13),edge(.973,.83,.14),edge(.937,1.16,0),edge(.73,1.163,0),edge(.48,1.16,0)];
  const tones=['#4b5a67','#807f80','#8ea153','#9db957','#95b54e'];
  for(let j=0;j<bands.length-1;j++)rings(bands[j],bands[j+1],tones[j],j>2?.035:.105);
  bands.at(-1).forEach((v,i)=>tri(v,[0,1.16,0],bands.at(-1)[(i+1)%n],grass));
  for(const [a,r] of coast){
    const x=9.05*r*cos(a),z=7.47*r*sin(a);
    if(z>4&&(Math.abs(x-.22)<1.55||Math.abs(x+3.86)<.77))continue;
    const d=range(.28,.83);
    stone(x,.31,z,d,range(.51,1.41),d*.94,tint('#78787b',range(.84,1.19)));
    if(random()<.37)stone(x*1.073,.079,z*1.064,d*.62,.53,d*.65,'#63727a');
  }
  peak(-4.3,-1.74,3.65,3.42,3.18,-.62,'#61893f');
  peak(3.89,-1.99,3.39,3.6,3.66,.53,'#578344');
  peak(-.45,-2.08,4.77,4.02,5.17,-.09,'#507e4a');
  peak(1.31,-.37,2.68,2.21,2.89,.48,'#75a14e');
  peak(-2.85,-.18,2.56,2.45,2.66,-.41,'#689a43');
  road([[-6.83,2.17],[-5.82,3.33],[-4.64,3.38],[-3.38,4.54],[-2.1,4.53],[-.24,4.57],[1.74,4.54],[3.78,3.58],[5.18,2.55],[6.41,2.48],[7.14,1.36]],.36);
  road([[.24,4.57],[.24,6.44]],.59);
  road([[.24,4.56],[-.48,3.31],[-.22,2.22],[1.2,2.22],[2.49,3.32],[3.84,3.61]],.32);
  for(let i=0;i<165;i++){
    const a=i*2.4,r=range(.53,.92),x=8.22*r*cos(a),z=6.55*r*sin(a);
    if(z>1.49||Math.abs(x)<2&&z>-.6)continue;
    fir(x,1.13,z,range(.61,1.77));
  }
  for(const [x,z,h] of [[-7.3,1.58,1.44],[-6.64,2.79,1.12],[-5.92,4.11,1.17],[-5.41,4.65,1.5],[-4.78,4.96,.95],[-4.47,4.49,1.33],[-3.97,3.17,1.21],[-3.51,2.32,1.4],[-1.51,2.19,1.38],[-1.25,2.82,1.26],[-1.37,3.37,.83],[1.8,1.65,1.61],[2.74,1.41,1.14],[3.69,1.74,1.54],[4.71,1.79,1.28],[6.98,1.48,1.55],[6.43,3.06,1.19],[5.86,3.6,.97],[4.34,4.56,1.5],[3.74,4.97,1.06],[2.34,5.18,.89],[-2.37,5.68,.88]])fir(x,1.14,z,h);
  for(const [x,z,s,a,c] of [[-6.02,2.13,.78,.31,'#317d92'],[-4.62,2.27,.62,.09,'#cf5831'],[-1.53,3.98,.49,-.13,'#d58441'],[.53,3.33,.84,.096,'#b34634'],[1.82,3.63,.58,-.17,'#23768b'],[2.91,2.62,.67,-.34,'#d56b37'],[4.16,2.37,.66,-.21,'#b4402f'],[5.91,1.51,.85,.13,'#226d85'],[1.39,5.46,.74,.16,'#e14b2e'],[2.86,4.95,.62,-.27,'#c4802f']])cabin(x,1.17,z,s,a,c);
  for(let k=0;k<6;k++)block([5.05+.145*k,1.21,3.48-.133*k],[.106,.118,1.23],k%2?'#dcb547':'#6d9946',-.66);
  cascade();lighthouse();
  dock(.24,6.08,1.16,true);
  fence([[-2.37,1.16,6.08],[-1.67,1.16,6.25],[-.92,1.16,6.42],[-.24,1.16,6.47]],false);
  fence([[.88,1.16,6.39],[1.53,1.16,6.16],[2.34,1.16,6.07],[3.11,1.16,5.91]],false);
  for(const [x,z] of [[.79,6.09],[-.26,4.34],[-3.64,4.43],[3.28,3.53],[6.37,2.14],[-5.52,3.09]])lamp(x,1.17,z);
  box(-.48,1.17,5.47,.36);barrel(-.53,1.17,5.93);
  if(state.serverHours>=1000)turret(3.23,1.17,4.17,1.35,'#226c83');
  if(state.serverHours>=3000)turret(-4.28,1.17,3.81,1.77,red);
  pennant(.52,2.61,3.38,1.06,'#246ea2');
}
function palm(x,y,z,s){
  const tip=[x+.215*s,y+1.55*s,z-.12*s];
  pole([x,y,z],tip,.108*s,.068*s,wood);
  for(let i=0;i<9;i++){
    const a=i*tau/9,L=range(.61,1.06)*s,mid=add(tip,polar(a,L*.49,.20*s)),end=add(tip,polar(a,L,range(-.39,.12)*s));
    const v=polar(a+Math.PI/2,.198*s,-.09*s);
    for(const j of [-1,1]){
      const corner=add(mid,mul(v,j));
      tri(tip,corner,mid,i%2?'#50a34d':'#267950');tri(mid,corner,end,i%3?'#4d9d42':'#79b63f');
    }
  }
}
function sakura(x,y,z,h){
  cyl(x,y,z,h*.84,.083,.064,wood,7);
  for(let j=0;j<5;j++){
    const a=j*2.4;
    const p=add([x,y,z],polar(a,j===4?0:h*.258,h*(.8+j*.063)));
    tube([x,y+.34*h,z],p,.046,wood);
    stone(...p,h*.356,h*.31,h*.338,j%2?'#e990af':'#ffc2cf');
  }
}
function satellite(i){
  resetSeed(994+i*305);
  const room=state.rooms[i],[x,z]=sites[i],type=room.theme;
  const y=type===0 ? .53 : .78;
  base(x,z,2.04,y,type===0,type===3);
  dock(x,z+.965,y,type===1);
  if(type===0){
    palm(x-1.04,y,z-.39,1.13);
    palm(x+.94,y,z-.65,.88);
    cabin(x+.13,y,z-.23,.649,.14,'#139497');
    for(const s of [-1,1]){
      cyl(x+s*1.04,y,z+.57,.54,.026,.026,ivory,5);
      cyl(x+s*1.04,y+.54,z+.57,.225,.432,.042,s>0?red:gold,8);
      block([x+s*1.12,y+.07,z+.795],[.23,.084,.58],ivory,.31);
    }
  }else if(type===1){
    block([x,y+.635,z-.215],[2.05,1.27,1.28],'#d6bfa2');
    for(const s of [-1,1]){
      turret(x+s*.87,y,z+.36,1.59,'#405582');
      fir(x+s*1.42,y,z-.44,1.35);
    }
    turret(x,y+.78,z-.49,1.49,'#b64543');
    block([x,y+.44,z+.44],[.586,.878,.096],wood);
    for(let k=-2;k<=2;k++)block([x+k*.268,y+1.354,z+.335],[.15,.24,.205],ivory);
    pennant(x,y+3,z-.5,.64,red);
  }else if(type===2){
    sakura(x-1.07,y,z-.28,1.56);sakura(x+.97,y,z-.59,1.77);
    cyl(x,y,z,.247,.92,.92,wood,14);
    cyl(x,y+.247,z,.059,.97,.97,plank,14);
    for(const s of [-1,1]){
      block([x+s*.62,y+.644,z+.18],[.31,.73,.33],iron);
      for(const h of [.49,.81])tube([x+s*.62,y+h,z+.34],[x+s*.62,y+h,z+.381],.104,'#7597cd',9);
    }
    for(const s of [-1,1]){
      const h=s===1?1.44:1.24;
      tube([x+s*.245,y+.55,z+.11],[x+s*.245,y+h,z+.11],.046,'#812c67');
      tube([x+s*.245-.10,y+.539,z+.08],[x+s*.245-.10,y+.539,z+.184],.151,'#b63573',10);
    }
    tube([x-.245,y+1.24,z+.11],[x+.245,y+1.44,z+.11],.083,'#812c67');
  }else{
    cabin(x-.22,y,z-.18,.754,-.14,'#477d9a');
    for(const [a,b,h] of [[-1.22,-.35,1.56],[.67,-.77,1.83],[1.22,.22,1.37],[-.89,.68,.89]]){
      fir(x+a,y,z+b,h);
      cyl(x+a,y+.54*h,z+b,h*.48,.212*h,0,'#f4f8ff',8);
    }
  }
  lamp(x+.598,y,z+.965,.62);
  if(type===0||type===1){box(x-.63,y,z+.84,.31);barrel(x-1.29,y,z+.14)}
  if(type===1)pennant(x-1.42,y,z+.31,1.63,'#f0a22a');
}
let closeRoom=-1;
function ground(mesh){
  if(closeRoom<0)hub();
  for(const i of closeRoom<0?occupied():[closeRoom]){
    const first=mesh.length,[x,z]=sites[i];
    satellite(i);
    for(let index=first;index<mesh.length;index+=10){
      mesh[index]=mix(x,mesh[index],channelScale);
      mesh[index+1]*=channelScale;
      mesh[index+2]=mix(z,mesh[index+2],channelScale);
    }
  }
}
function gull(){
  for(const s of [-1,1]){
    tri([0,0,.08],[s*.26,.17,.03],[0,0,-.105],ivory);
    tri([s*.26,.17,.03],[s*.21,.12,-.087],[0,0,-.105],ivory);
    tri([s*.26,.17,.03],[s*.21,.12,-.087],[s*.47,.086,-.11],slate);
  }
}
let fleet=[];
const bird=makeMesh(gull);
const identity=[0,0,0,1];
let frameView,width=0,height=0,scale=1,targets=[],night=state.period;
function screen([x,y,z]){
  const m=frameView;
  return [(1+x*m[0]+y*m[4]+z*m[8]+m[12])*width/2,(1-x*m[1]-y*m[5]-z*m[9]-m[13])*height/2];
}
const berths=[[-1.31,2.57,.28],[1.39,2.67,-.25],[-2.90,1.14,1.08],[2.95,1.03,-1.02],[-2.86,-1.21,1.7],[2.86,-1.32,-1.7],[.04,4.14,.07],[-2.65,3.72,.25],[2.72,3.78,-.25]];
let slots=state.members.map((m,i)=>people(m.room).indexOf(i));
function berth(slot){
  if(slot<berths.length)return berths[slot];
  // Extra rows of moorings along the outer side of a busy harbour.
  const n=slot-berths.length;
  const angle=tau*((n*7)%16)/16;
  const radius=5.65+Math.floor(n/16)*1.8;
  return [radius*cos(angle),radius*sin(angle),Math.PI/2-angle];
}
function dockPoint(room,slot){
  const [x,z]=sites[room],b=berth(slot);
  return [x+b[0]*channelScale,z+b[1]*channelScale];
}
const dist=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);
function plan(from,to){
  const obstacles=[[0,0,10.76]];
  for(const i of occupied()){
    const [x,z]=sites[i];
    // Ignore islands far outside the sailing corridor.
    const dx=to[0]-from[0], dz=to[1]-from[1];
    const t=clamp(((x-from[0])*dx+(z-from[1])*dz)/(dx*dx+dz*dz||1));
    if(Math.hypot(from[0]+t*dx-x,from[1]+t*dz-z)>9)continue;
    obstacles.push([x,z,2.43*channelScale],[x,z+2*channelScale,.92*channelScale]);
  }
  const safe=(a,b)=>{
    const dx=b[0]-a[0],dz=b[1]-a[1];
    return obstacles.every(([x,z,r])=>{
      const f=clamp(((x-a[0])*dx+(z-a[1])*dz)/(dx*dx+dz*dz||1));
      return Math.hypot(a[0]+f*dx-x,a[1]+f*dz-z)>=r;
    });
  };
  const points=[from,to];
  for(const [x,z,r] of obstacles)for(let i=0;i<24;i++){
    const p=[x+(r+.15)*cos(i*tau/24),z+(r+.15)*sin(i*tau/24)];
    if(safe(p,p))points.push(p);
  }
  const costs=points.map(()=>Infinity),previous=[],seen=new Set();
  costs[0]=0;
  for(let j=0;j<points.length;j++){
    let current=-1;
    for(let k=0;k<points.length;k++)if(!seen.has(k)&&(current<0||costs[k]<costs[current]))current=k;
    if(current<=-1||current===1||!Number.isFinite(costs[current]))break;
    seen.add(current);
    points.forEach((p,k)=>{
      if(seen.has(k))return;
      const cost=costs[current]+dist(points[current],p);
      if(cost<costs[k]&&safe(points[current],p)){costs[k]=cost;previous[k]=current}
    });
  }
  const path=[to];
  for(let i=previous[1];i>0;i=previous[i])path.unshift(points[i]);
  path.unshift(from);return path;
}
function journey(from,toPoint,who,to,slot){
  const path=plan(from,toPoint),distances=[0];
  for(let i=1;i<path.length;i++)distances.push(distances[i-1]+dist(path[i-1],path[i]));
  return {who,to,slot,path,distances,time:seconds,length:clamp(distances.at(-1)/4.7,1.8,live?4:5.9)};
}
function moveTo(id){
  if(route)return;
  const m=selected(),old=m.room;
  if(old===id)return;
  const slot=berths.findIndex((_,j)=>!people(id).some(i=>slots[i]===j));
  const [x,z]=sites[id<0?old:id];
  const ocean=[x>0?17:-17,z+2];
  route=journey(old<0?ocean:dockPoint(old,slots[state.selected]),id<0?ocean:dockPoint(id,slot),state.selected,id,slot);
  ui('create').hidden=true;ui('open').setAttribute('aria-expanded','false');overview();
  if(state.paused)arrive();
  else display(m.name+' · '+(id<0?'음성 채널을 떠나 외해로 출항해요.':state.rooms[id].name+' 섬으로 항해 중이에요.'));
}
function arrive(){
  const {who,to,slot}=route,m=state.members[who];
  m.room=to;slots[who]=slot;
  if(to<0){m.muted=false;m.stream=false}
  route=null;
  animation={ship:who,start:seconds};
  display(m.name+' · '+(to<0?'음성 채널에서 퇴장했어요.':state.rooms[to].name+' 섬에 정박했어요.'));
  save();
}
function vesselsAtTime(){
  const vessels=[];
  for(const [id,m] of state.members.entries()){
    const trip=live?journeys.get(m.id):route;
    const sailing=trip?.who===id;
    if(!sailing&&m.room<0)continue;
    let x,z,angle;
    if(sailing){
      const {path,distances,time,length}=trip;
      const f=clamp((seconds-time)/length),traveled=distances.at(-1)*f*f*(3-2*f);
      let i=1;
      while(i<path.length-1&&distances[i]<traveled)i++;
      const a=path[i-1],b=path[i],k=(traveled-distances[i-1])/(distances[i]-distances[i-1]||1);
      x=mix(a[0],b[0],k);z=mix(a[1],b[1],k);
      angle=Math.atan2(b[1]-a[1],a[0]-b[0]);
      if(trip.to>=0){
        const turn=berth(trip.slot)[2]-angle;
        angle+=Math.atan2(sin(turn),cos(turn))*clamp((f-.81)/.19);
      }
    }else{
      [x,z]=dockPoint(m.room,slots[id]);angle=berth(slots[id])[2]+.047*sin(seconds+id);
    }
    const level=tier(m.hours);
    const size=(.662+Math.min(level,6)*.047)*channelScale;
    const y=channelScale*(.06+.038*sin(1.79*seconds+id)+(level===9 ? .45 : 0));
    vessels.push({id,x,z,size,sailing,angle,placement:[x,y,z,size]});
  }
  return vessels;
}
const vertex=`#version 300 es
layout(location=0) in vec3 point;
layout(location=1) in vec3 normal;
layout(location=2) in vec3 pigment;
layout(location=3) in float material;
uniform mat4 camera;
uniform vec4 pos;
uniform float angle;
uniform float mirror;
out vec3 P,N,C;
flat out float M;
void main(){
  float s=sin(angle),c=cos(angle);
  mat3 R=mat3(c,0.,-s,0.,1.,0.,s,0.,c);
  P=R*point*pos.w+pos.xyz;
  N=R*normal; C=pigment; M=material;
  gl_Position=camera*vec4(P.x,P.y*mirror,P.z,1.);
}`;
const fragment=`#version 300 es
precision highp float;
in vec3 P,N,C;
flat in float M;
uniform highp sampler2D shadowMap;
uniform highp sampler2D coastMap;
uniform sampler2D reflected;
uniform mat4 sunMatrix;
uniform vec2 resolution;
uniform vec3 coastView;
uniform vec3 lamp;
uniform vec3 eye;
uniform float clockTime,period,mirror,lit,rotation,theme;
out vec4 frag;
float hash(vec2 p){
  vec3 p3=fract(vec3(p.xyx)*.1031);
  p3+=dot(p3,p3.yzx+33.33);
  return fract((p3.x+p3.y)*p3.z);
}
float noise(vec2 p){
  vec2 i=floor(p),a=fract(p);a=a*a*(3.-2.*a);
  return mix(mix(hash(i),hash(i+vec2(1,0)),a.x),mix(hash(i+vec2(0,1)),hash(i+1.),a.x),a.y);
}
float occlusion(){
  vec3 p=(sunMatrix*vec4(P,1.)).xyz*.5+.5;
  float v=0.;
  for(int x=-1;x<=1;x++)for(int y=-1;y<=1;y++){
    v+=step(p.z-.0011,texture(shadowMap,p.xy+vec2(x,y)*.0013).r);
  }
  return v/9.;
}
vec3 sky(vec3 day,vec3 sunset,vec3 night){
  return mix(mix(day,sunset,min(period,1.)),night,max(period-1.,0.));
}
float shore(vec2 p){
  return 1.-step(.995,texture(coastMap,(p-coastView.xy)/coastView.z+.5).r);
}
void main(){
  if(mirror<0.&&P.y<0.)discard;
  float dusk=clamp(period,0.,1.),night=max(period-1.,0.);
  float sun=occlusion();
  vec2 delta=P.xz-lamp.xz;
  float dist=length(delta);
  float align=dot(delta/max(.001,dist),vec2(cos(rotation),sin(rotation)));
  float sweep=lit*smoothstep(.948,.997,align)*(1.-smoothstep(2.,10.,dist));
  if(M>2.5){
    vec2 p=P.xz;
    float t=clockTime;
    vec2 waves=p*(coastView.z<14.?1.5:1.);
    float n=noise(waves*vec2(.97,3.5)+vec2(.21*t,.38*t));
    float swirl=noise(waves*vec2(1.9,5.)-vec2(t*.48,t*.75));
    float wave=.65*n+.35*swirl;
    float swash=sin(t*1.85+noise(p)*5.);
    float detail=mix(.666,1.,1.-smoothstep(10.7,12.35,length(p)));
    float radius=(.22+swash*.06+wave*.13)*detail;
    float edge=0.,aqua=0.;
    for(int i=0;i<10;i++){
      float a=float(i)*.62832;
      vec2 dir=vec2(cos(a),sin(a));
      edge+=shore(p+dir*radius);
      aqua+=shore(p+dir*1.25*detail);
    }
    float bright=smoothstep(.72,.91,wave);
    float water=.5+.24*noise(p*.75)+.14*wave;
    vec3 deep=sky(vec3(.036,.302,.492),vec3(.16,.34,.48),vec3(.045,.113,.222));
    vec3 shallow=sky(vec3(.08,.788,.776),vec3(.36,.618,.648),vec3(.066,.32,.46));
    float shelf=.13+.56*smoothstep(0.,5.5,aqua+wave*1.7)+.22*noise(p*.63);
    vec3 color=mix(deep,shallow,shelf);
    color*=.70+water*.43+.12*wave;
    vec2 uv=gl_FragCoord.xy/resolution;
    float horizon=smoothstep(.6,1.,uv.y);
    float sunPath=exp(-pow(abs(uv.x-.76+.12*wave)*6.,2.))*horizon;
    color+=sky(vec3(.06,.105,.10),vec3(.38,.205,.083),vec3(.025,.06,.114))*horizon;
    color+=sky(vec3(.04,.08,.09),vec3(.52,.251,.06),vec3(.096,.14,.22))*sunPath;
    vec2 distort=vec2(n-.5,swirl-.5)*vec2(.035,.015);
    vec4 refl=texture(reflected,uv+distort);
    color=mix(color,refl.rgb,.32*refl.a);
    color*=.76+.24*sun;
    color+=vec3(1.,.70,.23)*sweep*.24;
    color+=bright*sky(vec3(.50,.73,.77),vec3(1.,.79,.46),vec3(.17,.32,.46))*(.27+sunPath);
    float foam=smoothstep(.92,3.45,edge+wave*2.4-1.21)*(.45+wave*.5);
    color=mix(color,sky(vec3(.79,.99,.935),vec3(.95,.88,.76),vec3(.30,.58,.74)),foam);
    color+=theme*.014;
    frag=vec4(color,1.);return;
  }
  vec3 norm=normalize(N);
  if(dot(norm,eye)<0.)norm=-norm;
  float key=max(0.,dot(norm,normalize(vec3(-.61,1.,.51))));
  float hemi=norm.y*.5+.5;
  vec3 ambient=sky(vec3(.54,.63,.737),vec3(.59,.48,.56),vec3(.28,.36,.57))*(.76+.36*hemi);
  vec3 direct=sky(vec3(.646,.546,.385),vec3(.97,.485,.19),vec3(.13,.18,.28))*sun*key;
  vec3 col=C*(ambient+direct);
  col*=mix(.76,1.,smoothstep(0.,.57,P.y));
  col+=C*vec3(1.,.72,.33)*(.31*sweep+.31*lit/(.69+dot(P-lamp,P-lamp)));
  if(M>.5)col=mix(C,C*vec3(1.23,1.10,.91),dusk);
  if(M>1.5)col=vec3(1.,.98,.70);
  frag=vec4(col,1.);
}`;
function renderer(){
  const gl=canvas.getContext('webgl2',{alpha:false,antialias:true});
  if(!gl)return null;
  function program(frag){
    const result=gl.createProgram();
    for(const [kind,src] of [[gl.VERTEX_SHADER,vertex],[gl.FRAGMENT_SHADER,frag]]){
      const sh=gl.createShader(kind);
      gl.shaderSource(sh,src);gl.compileShader(sh);
      if(!gl.getShaderParameter(sh,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(sh));
      gl.attachShader(result,sh);
    }
    gl.linkProgram(result);
    if(!gl.getProgramParameter(result,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(result));
    const names=['camera','mirror','pos','angle','shadowMap','coastMap','coastView','reflected','sunMatrix','resolution','lamp','eye','clockTime','period','lit','rotation','theme'];
    return Object.fromEntries([['program',result],...names.map(name=>[name,gl.getUniformLocation(result,name)])]);
  }
  const main=program(fragment);
  const depth=program(`#version 300 es
precision highp float;
void main(){}`);
  function upload(data){
    const vao=gl.createVertexArray(),buffer=gl.createBuffer();
    gl.bindVertexArray(vao);gl.bindBuffer(gl.ARRAY_BUFFER,buffer);
    gl.bufferData(gl.ARRAY_BUFFER,data,gl.STATIC_DRAW);
    [0,1,2,3].forEach((i)=>{gl.enableVertexAttribArray(i);gl.vertexAttribPointer(i,i===3?1:3,gl.FLOAT,false,40,i*12)});
    return {vao,buffer,count:data.length/10};
  }
  const water=upload(makeMesh(()=>quad([-350,0,-350],[-350,0,350],[350,0,350],[350,0,-350],ivory,3)));
  const vessels=[],seagull=upload(bird);
  function draw(program,obj,placement=identity,angle=0){
    gl.uniform4fv(program.pos,placement);gl.uniform1f(program.angle,angle);
    gl.bindVertexArray(obj.vao);gl.drawArrays(gl.TRIANGLES,0,obj.count);
  }
  function target(unit,side,color){
    const frame=gl.createFramebuffer();
    gl.bindFramebuffer(gl.FRAMEBUFFER,frame);
    const texture=gl.createTexture();
    gl.activeTexture(gl.TEXTURE0+unit);
    gl.bindTexture(gl.TEXTURE_2D,texture);
    const filter=color?gl.LINEAR:gl.NEAREST;
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,filter);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,filter);
    for(const axis of [gl.TEXTURE_WRAP_S,gl.TEXTURE_WRAP_T])gl.texParameteri(gl.TEXTURE_2D,axis,gl.CLAMP_TO_EDGE);
    if(color){
      gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA8,side,side,0,gl.RGBA,gl.UNSIGNED_BYTE,null);
      gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.COLOR_ATTACHMENT0,gl.TEXTURE_2D,texture,0);
      gl.bindRenderbuffer(gl.RENDERBUFFER,gl.createRenderbuffer());
      gl.renderbufferStorage(gl.RENDERBUFFER,gl.DEPTH_COMPONENT16,side,side);
      gl.framebufferRenderbuffer(gl.FRAMEBUFFER,gl.DEPTH_ATTACHMENT,gl.RENDERBUFFER,gl.getParameter(gl.RENDERBUFFER_BINDING));
    }else{
      gl.texImage2D(gl.TEXTURE_2D,0,gl.DEPTH_COMPONENT24,side,side,0,gl.DEPTH_COMPONENT,gl.UNSIGNED_INT,null);
      gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.DEPTH_ATTACHMENT,gl.TEXTURE_2D,texture,0);
      gl.drawBuffers([gl.NONE]);gl.readBuffer(gl.NONE);
    }
    if(gl.checkFramebufferStatus(gl.FRAMEBUFFER)!==gl.FRAMEBUFFER_COMPLETE)throw Error('framebuffer');
    return {frame,side,texture};
  }
  const sun=target(0,1024,false),coast=target(1,768,false),reflection=target(2,512,true);
  gl.enable(gl.DEPTH_TEST);
  gl.useProgram(main.program);
  gl.uniform1i(main.shadowMap,0);gl.uniform1i(main.coastMap,1);gl.uniform1i(main.reflected,2);
  gl.uniform3fv(main.lamp,beacon);
  gl.uniform1f(main.theme,matchMedia('(prefers-color-scheme:dark)').matches?0:1);
  function begin(frame){
    gl.bindFramebuffer(gl.FRAMEBUFFER,frame?.frame||null);
    gl.viewport(0,0,frame?.side||canvas.width,frame?.side||canvas.height);
    gl.clearColor(0,0,0,0);
    gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
  }
  let land=null;
  function update(data){
    if(land){gl.deleteVertexArray(land.vao);gl.deleteBuffer(land.buffer)}
    land=upload(data);
    for(const [i,member] of state.members.entries()){
      const level=tier(member.hours);
      if(vessels[i]?.level===level&&vessels[i].color===member.color)continue;
      if(vessels[i]){gl.deleteVertexArray(vessels[i].vao);gl.deleteBuffer(vessels[i].buffer)}
      fleet[i]=makeMesh(()=>ship(member));
      vessels[i]={...upload(fleet[i]),level,color:member.color};
    }
    while(vessels.length>state.members.length){
      const old=vessels.pop();
      gl.deleteVertexArray(old.vao);gl.deleteBuffer(old.buffer);
    }
    fleet.length=state.members.length;
    const [x,z]=sites[closeRoom]||[0,0],radius=closeRoom<0?Math.max(18,extent):6.3;
    const center=[x,0,z];
    const sunMatrix=viewMatrix(add(center,[-6.1,10,5.1]),center,radius,radius,radius*1.73);
    const coastMatrix=new Float32Array([1/radius,0,0,0,0,0,-.09,0,0,1/radius,0,0,-x/radius,-z/radius,0,1]);
    gl.useProgram(main.program);
    gl.uniform3f(main.coastView,x,z,2*radius);
    gl.uniformMatrix4fv(main.sunMatrix,false,sunMatrix);
    gl.useProgram(depth.program);gl.uniform1f(depth.mirror,1);
    for(const [frame,projection] of [[sun,sunMatrix],[coast,coastMatrix]]){
      begin(frame);gl.uniformMatrix4fv(depth.camera,false,projection);draw(depth,land);
    }
  }
  function render(direction,ships,gulls){
    gl.useProgram(main.program);
    gl.uniformMatrix4fv(main.camera,false,frameView);gl.uniform3fv(main.eye,direction);
    gl.uniform2f(main.resolution,canvas.width,canvas.height);
    gl.uniform1f(main.clockTime,seconds);gl.uniform1f(main.period,night);
    gl.uniform1f(main.lit,Number(closeRoom<0));gl.uniform1f(main.rotation,beamAngle());
    gl.activeTexture(gl.TEXTURE2);
    for(const reflecting of [true,false]){
      gl.bindTexture(gl.TEXTURE_2D,reflecting?null:reflection.texture);
      begin(reflecting?reflection:null);
      gl.uniform1f(main.mirror,reflecting?-1:1);
      draw(main,land);
      for(const v of ships)draw(main,vessels[v.id],v.placement,v.angle);
      if(!reflecting){
        for(const v of gulls)draw(main,seagull,v.placement,v.angle);
        draw(main,water);
      }
    }
  }
  return {render,update};
}
const beamAngle=()=>seconds*.685+.3;
let gpu;
try{gpu=renderer()}catch(e){console.error(e)}
let terrain;
const colorString=(c,k)=>'rgb('+c.map(v=>clamp(Math.round(v*k*255),0,255)).join(',')+')';
function fallback(direction,vessels,gulls){
  const top=['#398fb1','#986075','#152e55'],bottom=['#11617b','#244a62','#09182f'];
  const grad=ctx.createLinearGradient(0,0,0,height);
  grad.addColorStop(0,top[state.period]);grad.addColorStop(1,bottom[state.period]);
  ctx.fillStyle=grad;ctx.fillRect(0,0,width,height);
  const tris=[];
  function addMesh(data,pos=identity,rotation=0){
    for(let i=0;i<data.length;i+=30){
      const p=[0,10,20].map(offset=>add(pos.slice(0,3),mul(rotate(data.slice(i+offset,i+offset+3),rotation),pos[3])));
      if(p.every(v=>v[1]<0))continue;
      const n=rotate(data.slice(i+3,i+6),rotation),key=dot(n,[-.45,.79,.4])*Math.sign(dot(direction,n));
      const k=data[i+9]?1:(.68+.45*Math.max(key,0))*(1-night*.21);
      const shade=colorString(Array.from(data.slice(i+6,i+9)),k);
      tris.push({points:p.map(screen),distance:dot(direction,add(p[0],add(p[1],p[2]))),shade});
    }
  }
  addMesh(terrain);
  for(const v of vessels)addMesh(fleet[v.id],v.placement,v.angle);
  for(const v of gulls)addMesh(bird,v.placement,v.angle);
  tris.sort((a,b)=>a.distance-b.distance);
  for(const f of tris){
    ctx.beginPath();ctx.moveTo(...f.points[0]);ctx.lineTo(...f.points[1]);ctx.lineTo(...f.points[2]);ctx.closePath();
    ctx.fillStyle=f.shade;ctx.fill();ctx.lineWidth=.55;ctx.strokeStyle=f.shade;ctx.stroke();
  }
}
function glow(p,r,opacity){
  const [x,y]=screen(p),gradient=ctx.createRadialGradient(x,y,0,x,y,r);
  gradient.addColorStop(0,'rgba(255,250,187,'+opacity+')');
  gradient.addColorStop(.23,'rgba(255,201,89,'+opacity*.56+')');
  gradient.addColorStop(1,'rgba(255,154,33,0)');
  ctx.fillStyle=gradient;ctx.fillRect(x-r,y-r,2*r,2*r);
}
let visible=true,scheduled=false,previous=0,look=null,halfHeight=0;
let unitSize=1;
const screenAt=(x,y,z)=>screen([x,y,z]);
const labels=[];
function tag(label,x,y,active=false,small=false){
  ctx.font=(active?'650 ':'550 ')+(small?11:width<480?11:13)+'px system-ui,sans-serif';
  const padding=small?6:10,limit=width<480?Math.min(90,width*.25):149;
  let text=label;
  if(ctx.measureText(text).width>limit){
    const suffix=label.match(/  ·  [0-9]+$/)?.[0]||'';
    const chars=Array.from(text.slice(0,text.length-suffix.length));
    while(chars.length&&ctx.measureText(chars.join('')+'…'+suffix).width>limit)chars.pop();
    text=chars.join('')+'…'+suffix;
  }
  const w=ctx.measureText(text).width+padding*2,h=small?19:25;
  x=clamp(x,4+w/2,width-4-w/2);y=clamp(y,4+h/2,height-h/2-4);
  const overlaps=(a,b)=>labels.some(t=>Math.abs(a-t.x)<(w+t.w)/2+3&&Math.abs(b-t.y)<(h+t.h)/2+3);
  if(overlaps(x,y)){
    const offsets=small?[[0,24],[0,-28],[-w*.89,0],[w*.89,0],[0,53],[0,-54]]:[[0,-29],[0,29],[0,-58],[0,58]];
    const place=offsets.map(([dx,dy])=>[clamp(x+dx,4+w/2,width-4-w/2),clamp(y+dy,4+h/2,height-h/2-4)]).find(([a,b])=>!overlaps(a,b));
    if(!place&&!active)return null;
    if(place)[x,y]=place;
  }
  labels.push({x,y,w,h});
  ctx.fillStyle=active?'#ffe08b':night>1?'rgba(17,33,58,.94)':'rgba(16,45,66,.88)';
  ctx.beginPath();ctx.roundRect(x-w/2,y-h/2,w,h,h*.46);ctx.fill();
  ctx.fillStyle=active?'#432d19':'#f5fbff';
  ctx.textAlign='center';ctx.textBaseline='middle';ctx.fillText(text,x,y+.45);
  return {x,y,w,h};
}
function ring(x,z,r,color){
  ctx.strokeStyle=color;ctx.lineWidth=1.65;ctx.beginPath();
  for(let k=0;k<=48;k++)ctx.lineTo(...screenAt(x+r*cos(k*tau/48),.07,z+r*sin(k*tau/48)));
  ctx.stroke();
}
function lightBeam(){
  const start=screen(beacon),tip=screen(add(beacon,polar(beamAngle(),6.8,-2)));
  const light=ctx.createLinearGradient(...start,...tip);
  light.addColorStop(0,'rgba(255,237,155,'+(.22*night+.075)+')');light.addColorStop(1,'rgba(255,209,99,0)');
  const dx=tip[0]-start[0],dy=tip[1]-start[1];
  ctx.fillStyle=light;ctx.beginPath();ctx.moveTo(...start);
  ctx.lineTo(tip[0]-dy*.141,tip[1]+dx*.141);ctx.lineTo(tip[0]+dy*.141,tip[1]-dx*.141);ctx.fill();
  glow(beacon,1.12*unitSize,.48+.19*night);
}
function decoration(vessels){
  const compact=width<525;
  targets=[];labels.length=0;
  for(const trip of (live?journeys.values():[route].filter(Boolean))){
    ctx.save();ctx.setLineDash([4,6]);ctx.lineWidth=2;ctx.strokeStyle='#ffe896';ctx.beginPath();
    for(const [x,z] of trip.path)ctx.lineTo(...screenAt(x,.08,z));
    ctx.stroke();ctx.restore();
  }
  if(closeRoom<0)lightBeam();
  if(night>.36)for(const id of occupied()){
    const [x,z]=sites[id];glow([x-.33*channelScale,.96*channelScale,z+channelScale*(state.rooms[id].theme===1?2.82:2.43)],.63*unitSize*channelScale,night*.22);
  }
  for(const id of closeRoom<0?[-2,...occupied()]:[closeRoom]){
    const [x,z]=sites[id]||[0,0],center=screenAt(x,id<0?1.08:.57*channelScale,z);
    if(center[0]<-18||center[0]>width+18||center[1]<-24||center[1]>height+24)continue;
    targets.push({kind:'island',id,x:center[0],y:center[1],w:id<0?unitSize*16:Math.max(41,unitSize*4.25*channelScale),h:id<0?unitSize*10:Math.max(34,unitSize*3.5*channelScale)});
    if(focus!==-1&&focus!==id)continue;
    const name=id<0?'먼종별 본섬':state.rooms[id].name+'  ·  '+people(id).length;
    const mainLift=focus===-1&&state.rooms[5]?3.6:6.16;
    const lift=id<0?mainLift*unitSize:Math.max(25,(state.rooms[id].theme===1?3.09:2.38)*unitSize*channelScale);
    const label=tag(name,center[0],center[1]-lift-9,id===focus);
    if(label)targets.push({kind:'island',id,...label});
  }
  for(const v of vessels){
    const chosen=state.selected===v.id;
    const m=state.members[v.id];
    const [x,y]=screenAt(v.x,v.placement[1]+.61*v.size,v.z);
    const d=Math.max(focus===-1?16:32,unitSize*v.size*2);
    targets.push({kind:'boat',id:v.id,x,y,w:d,h:d});
    if(chosen||v.id===hover)ring(v.x,v.z,Math.max(6/unitSize,v.size*1.23),chosen?'#ffe27c':'#f2ffff');
    if(v.sailing){
      for(let i=0;i<16;i++){
        const t=(i/16+seconds*.89)%1;
        const wake=screen(add([v.x,.065,v.z],rotate([.65*v.size+t*.82,0,(i%2?1:-1)*(.14+t*.33)],v.angle)));
        ctx.fillStyle='rgba(234,255,255,'+(.78*(1-t))+')';ctx.beginPath();ctx.arc(...wake,.068*unitSize,0,tau);ctx.fill();
      }
    }
    const local=focus===m.room&&focus>=0;
    if(x<0||x>width||y<0||y>height)continue;
    if(chosen||v.id===hover||local){
      let name=m.name+(m.muted?' · 음소거':m.stream?' · 방송':'');
      if(m.stream&&m.muted)name=m.name+' · 방송 · 음소거';
      if(compact&&!local&&v.id!==hover)name=m.name;
      const beside=focus===-1&&m.room===5&&!v.sailing;
      const label=tag(name,beside?x+(x<width/2?-1:1)*(compact?32:80):x,beside?y:y+d*.44+13,chosen,true);
      if(label)targets.push({kind:'boat',id:v.id,...label});
    }
  }
  if(animation&&!state.paused){
    const f=clamp((seconds-animation.start)/1.28);
    const v=vessels.find(v=>v.id===animation.ship);
    const p=v?[v.x,v.z]:sites[animation.id];
    if(p){
      const r=v?.size||2*channelScale;
      ring(...p,r*(1+f*.7),'rgba(255,239,178,'+(1-f)+')');
      for(let j=0;j<20;j++){
        const a=j*2.396,q=screenAt(p[0]+r*cos(a),.6+f*(2+j%3),p[1]+r*sin(a));
        ctx.fillStyle='rgba(255,226,109,'+(1-f)+')';
        ctx.fillRect(q[0],q[1],3,3);
      }
    }
    if(f===1)animation=null;
  }
}
function frame(time){
  scheduled=false;
  if(!visible||!root.isConnected||!height||!width)return;
  const dt=Math.min(.25,(time-previous)*.001);
  if(!dirty&&dt<(gpu?1/30:1/9)){if(!state.paused)request();return}
  previous=time;
  if(!state.paused)seconds+=dt;
  if(route&&seconds-route.time>=route.length)arrive();
  for(const [id,trip] of journeys)if(seconds-trip.time>=trip.length)journeys.delete(id);
  const extra=state.rooms[4]||state.rooms[5];
  const map=focus===-1,main=focus===-2;
  const [x,z]=sites[focus]||[0,0];
  const at=map?[0,.8,0]:[x,main?1.88:1.1*channelScale,z+(main ? .48 : .97*channelScale)];
  const berthRadius=focus>=0 ? harbourSizes[focus] || 0 : 0;
  const size=map?Math.max(extra?13.86:10.63,16*height/width,extent*.77,extent*height/width)
    :main?Math.max(7.9,10.9*height/width)
    :channelScale*Math.max(4.61,5.55*height/width,berthRadius*.87,berthRadius*height/width);
  const speed=state.paused||!look?1:1-Math.exp(-dt*7);
  look=look?look.map((v,i)=>mix(v,at[i],speed)):at;
  halfHeight=mix(halfHeight,size/zoom,speed);night=mix(night,state.period,speed);
  const detail=focus>=0&&halfHeight<Math.max(5.4,size+.25)?focus:-1;
  if(rebuild||closeRoom!==detail){
    closeRoom=detail;
    terrain=makeMesh(ground);
    if(gpu)gpu.update(terrain);
    else fleet=state.members.map(m=>makeMesh(()=>ship(m)));
    rebuild=false;
  }
  unitSize=height/(2*halfHeight);
  const direction=[sin(orbit)*cos(pitch),sin(pitch),cos(orbit)*cos(pitch)];
  frameView=viewMatrix(add(look,direction),look,halfHeight*width/height,halfHeight,Math.max(45,extent+15));
  const ships=vesselsAtTime().filter(v=>closeRoom<0||state.members[v.id].room===closeRoom);
  const gulls=Array.from({length:closeRoom<0?5:0},(_,i)=>{
    const a=seconds*.15+i*.41+.92;
    return {placement:[cos(a)*4.94,3.23+i*.108+.13*sin(a*7),sin(a)*2.88-.38,.76+.15*cos(i)],angle:-a};
  });
  ctx.setTransform(scale,0,0,scale,0,0);ctx.clearRect(0,0,width,height);
  if(gpu)gpu.render(direction,ships,gulls);else fallback(direction,ships,gulls);
  decoration(ships);dirty=false;
  if(!state.paused)request();
}
function request(){if(!scheduled&&visible){scheduled=true;requestAnimationFrame(frame)}}
function resize(){
  width=canvas.clientWidth;height=canvas.clientHeight;
  scale=Math.min(devicePixelRatio||1,1.6);
  for(const el of [canvas,overlay]){el.width=Math.round(width*scale);el.height=Math.round(height*scale)}
  dirty=true;request();
}
function hit(event){
  const bounds=canvas.getBoundingClientRect();
  return targets.findLast(t=>Math.abs(event.clientX-bounds.left-t.x)<t.w/2&&Math.abs(event.clientY-bounds.top-t.y)<t.h/2);
}
let drag=null;
canvas.onpointerdown=e=>{
  if(!e.isPrimary||e.button!==0)return;
  drag={id:e.pointerId,x:e.clientX,y:e.clientY,angle:orbit,pitch,moved:false};
  canvas.setPointerCapture(e.pointerId);
};
canvas.onpointermove=e=>{
  if(e.pointerId!==drag?.id){
    const t=hit(e);hover=t?.kind==='boat'?t.id:-1;
    canvas.style.cursor=t?'zoom-in':'grab';dirty=true;request();return;
  }
  const dx=e.clientX-drag.x,dy=e.clientY-drag.y;
  if(Math.hypot(dx,dy)>5)drag.moved=true;
  if(drag.moved){
    orbit=drag.angle-dx*.008;pitch=clamp(drag.pitch+dy*.004,.34,1.18);
    dirty=true;request();
  }
};
canvas.onpointerup=e=>{
  if(e.pointerId!==drag?.id)return;
  const target=hit(e);
  if(!drag.moved&&!route){
    if(target?.kind==='boat')inspect(target.id);
    else if(target)showRoom(target.id);
    else overview();
  }
  drag=null;
};
canvas.onlostpointercapture=()=>{drag=null};
canvas.onpointerleave=()=>{hover=-1;dirty=true;request()};
canvas.addEventListener('wheel',event=>{
  if(event.ctrlKey||event.metaKey)return;
  if(focus===-1&&event.deltaY>0&&zoom===1)return;
  event.preventDefault();zoom=clamp(zoom*Math.exp(-event.deltaY*.001),.78,1.65);dirty=true;request();
},{passive:false});
new ResizeObserver(resize).observe(canvas);
new IntersectionObserver(entries=>{visible=entries[0].isIntersecting;if(visible){dirty=true;request()}}).observe(root);
// Keep island positions stable when Discord reorders, creates or deletes channels.
const journeys = new Map();
let harbourSizes = [];
let extent = 0;
function expandSites(count) {
  if (count > 6 && sites.length === 6) sites.push([16.6,0],[-16.6,0]);
  for (let ring = 0; sites.length < count; ring++) {
    const radius = 23 + 8 * ring;
    const capacity = Math.floor(Math.PI * radius / 8) * 2;
    for (let i = 0; i < capacity; i++) {
      const angle = tau * Math.floor(i/2) / capacity + (i%2)*Math.PI;
      const x = radius * cos(angle), z = radius * sin(angle);
      if (!sites.some(([sx, sz]) => Math.hypot(sx-x, sz-z) < 7.8)) sites.push([x, z]);
    }
  }
}

function colorIndex(id, count) {
  let hash = 0;
  for (const digit of id) hash = (hash * 31 + Number(digit)) % 65521;
  return hash % count;
}

function syncWorld(world) {
  const previous = new Map(state.members.map((member, i) => [member.id, {...member, slot:slots[i]}]));
  const selectedId = selected().id;
  const channelIds = new Set(world.channels.map(c => c.id));
  const rooms = state.rooms.map(room => room && channelIds.has(room.id) ? room : null);
  if (focus >= 0 && !rooms[focus]) overview();
  const indexes = new Map();
  for (const channel of world.channels) {
    let index = rooms.findIndex(room => room?.id === channel.id);
    if (index === -1) index = rooms.indexOf(null);
    if (index === -1) index = rooms.length;
    rooms[index] = {id:channel.id, name:channel.name, theme:colorIndex(channel.id, themes.length)};
    indexes.set(channel.id, index);
  }
  expandSites(rooms.length);
  const members = world.members.map(m => ({
    id:m.id, name:m.name, stream:m.stream, muted:m.muted,
    room:indexes.get(m.channel_id) ?? -1, hours:m.seconds / 3600,
    color:m.id === world.self_id ? initial[0][3] : initial[1 + colorIndex(m.id, initial.length-1)][3]
  }));
  const self = members.findIndex(m => m.id === world.self_id);
  if (self < 0) throw new Error('Missing viewer');
  [members[0], members[self]] = [members[self], members[0]];
  const selectedIndex = Math.max(0, members.findIndex(m => m.id === selectedId));
  const next = {...state, rooms, members, selected:selectedIndex, serverHours:world.seconds / 3600};
  // Only geometry changes require rebuilding meshes and shadow maps.
  const geometry = s => JSON.stringify([
    s.serverHours >= 1000, s.serverHours >= 3000,
    s.rooms.map(r => r?.theme),
    s.members.map(m => [m.color, tier(m.hours)])
  ]);
  if (geometry(state) !== geometry(next)) rebuild = true;
  state = next;
  extent = Math.max(0, ...occupied().filter(i => i >= 6).map(i => Math.hypot(...sites[i])+4));
  const used = rooms.map(() => new Set());
  slots = members.map(m => {
    const old = previous.get(m.id);
    if (m.room < 0 || old?.room !== m.room) return -1;
    used[m.room].add(old.slot);
    return old.slot;
  });
  journeys.clear();
  harbourSizes = rooms.map(() => 0);
  for (const [i, member] of members.entries()) {
    const room = member.room;
    if (room < 0 || slots[i] >= 0) continue;
    let slot = 0;
    while (used[room].has(slot)) slot++;
    used[room].add(slot);
    slots[i] = slot;
    const old = previous.get(member.id);
    if (state.paused || !previous.has(world.self_id) || journeys.size >= 10) continue;
    const [x,z] = sites[room];
    const from = old?.room >= 0 ? dockPoint(old.room, old.slot) : [x*1.35, z*1.35];
    journeys.set(member.id, journey(from, dockPoint(room,slot), i, room, slot));
  }
  for (const [i, slot] of slots.entries()) {
    if (slot < berths.length) continue;
    const room = members[i].room;
    const [x,z] = berth(slot);
    harbourSizes[room] = Math.max(harbourSizes[room], Math.hypot(x,z)+1.6);
  }
  ui('mode').textContent = world.guild + ' · 실시간';
  ui('channel').disabled = !indexes.size;
  ui('visit').disabled = !indexes.size;
  display();
}

async function refresh() {
  if (document.hidden) {
    setTimeout(refresh, 5000);
    return;
  }
  const status = document.getElementById('mi-status');
  try {
    const res = await fetch('/api/v1/island/world', {
      headers:{'X-Island-Token':token}, cache:'no-store', signal:AbortSignal.timeout(12000)
    });
    if (res.status === 401 || res.status === 403) {
      root.hidden = true;
      status.hidden = false;
      status.textContent = embedded ? '활동을 다시 열거나 서버 역할을 확인해 주세요.' :
        '개인 링크가 만료되었거나 접근 권한이 없어요. 디스코드에서 /아일랜드를 다시 입력해 주세요.';
      return;
    }
    if (!res.ok) throw new Error('Unavailable');
    syncWorld(await res.json());
    status.hidden = true;
    if (root.hidden) {
      root.hidden = false;
      resize();
    }
  } catch {
    status.hidden = false;
    status.textContent = '실시간 지도에 연결할 수 없어요. 5초 후 다시 시도합니다.';
  }
  setTimeout(refresh, 5000);
}

window.addEventListener('hashchange', () => location.reload());
if (live) {
  for (const name of ['open','move','simulate']) ui(name).hidden = true;
  ui('destination').textContent = '음성 채널';
  ui('visit').hidden = false;
  ui('visit').onclick = () => showRoom(Number(ui('channel').value));
  if (embedded) {
    const status = document.getElementById('mi-status');
    status.textContent = '디스코드 계정을 확인하는 중…';
    async function connect() {
      let notice = '[SDK 파일] 활동 모듈을 불러올 수 없어요. 웹 서비스 빌드를 확인해 주세요.';
      try {
        const script = document.currentScript;
        const activityUrl = new URL(script.dataset.activitySrc || 'discord-activity.js', script.src);
        const {enterIsland} = await import(activityUrl.href);
        notice = '[입장] 디스코드 계정을 확인하지 못했어요.';
        token = await enterIsland();
      } catch (error) {
        status.textContent = (error?.notice || notice) + ' 디스코드에서 /아일랜드로 개인 링크를 받을 수 있어요. ';
        const retry = document.createElement('button');
        retry.className = 'btn';
        retry.textContent = '다시 시도';
        retry.onclick = () => location.reload();
        status.append(retry);
        return;
      }
      await refresh();
    }
    connect();
  } else if (/^[0-9.]+[A-Za-z0-9_-]+$/.test(token) && token.length <= 100) refresh();
  else document.getElementById('mi-status').textContent = '디스코드에서 /아일랜드 링크를 다시 받아 주세요.';
} else {
  document.getElementById('mi-status').hidden = true;
  root.hidden = false;
  resize();
  display();
}
})();
