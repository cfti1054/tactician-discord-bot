import {Vector3} from 'three'

const {sin,cos,PI} = Math
const oak = [125,75,49], teak = [164,108,67], tar = [63,43,37], spar = [109,67,42]
const verdigris = [45,110,111], brass = [222,161,77], rope = [85,63,48]
const linen = [225,202,159], red = [166,57,43], glass = [51,83,92,255]

// Local X runs from the high stern to the flooded bow. The waterline and
// grounding rocks are level, while the timbers list to starboard.
function toSea({x,z,r,yaw}) {
  const scale = r/5.8, c = cos(yaw), s = sin(yaw)
  return ([u,y,v])=>[x+(c*u-s*v)*scale, y*scale, z+(s*u+c*v)*scale]
}

export function wreckShoals(site) {
  const place = toSea(site)
  function circle(u,v,size,seed) {
    const [x,,z] = place([u,0,v])
    return {x,z,r:size*site.r/5.8,seed}
  }
  return {
    rocks:[circle(-3.2,-1.22,1.87,30),circle(2.92,1.12,1.13,22)],
    hull:[circle(-3,-.38,.81),circle(-2,-.26,1.12),circle(-.84,-.13,1.33),
      circle(.47,.02,1.33),circle(1.7,.12,1.09),circle(2.77,.25,.76),circle(3.65,.33,.36)]
  }
}

// Emit directly into the existing reef batch, including the reflection pass.
export function wreckGeometry(site,face) {
  const place = toSea(site)
  const roll = .32, pitch = -.225
  function list([x,y,z]) {
    const h = y*cos(roll)-z*sin(roll)
    return place([x*cos(pitch)-h*sin(pitch), x*sin(pitch)+h*cos(pitch)-.09,
      y*sin(roll)+z*cos(roll)])
  }
  function quad(a,b,c,d,colour,tint=1) {
    face(list(a),list(b),list(c),colour,tint)
    face(list(a),list(c),list(d),colour,tint)
  }
  function beam(a,b,r,colour,end=r,n=5) {
    const axis = new Vector3().subVectors(new Vector3(...b),new Vector3(...a)).normalize()
    const u = new Vector3(0,1,0)
    if (Math.abs(axis.y)>.94) u.set(1,0,0)
    u.cross(axis).normalize()
    const v = new Vector3().crossVectors(axis,u)
    const ring = (p,radius,i)=> {
      const angle = (i+.5)*2*PI/n
      return p.map((value,k)=>value+radius*(u.getComponent(k)*cos(angle)+v.getComponent(k)*sin(angle)))
    }
    for(let i=0;i<n;i++) {
      const p = ring(a,r,i), q = ring(a,r,i+1), s = ring(b,end,i), t = ring(b,end,i+1)
      quad(p,q,t,s,colour)
      face(list(a),list(p),list(q),colour,.8)
      face(list(b),list(t),list(s),colour,1.12)
    }
  }
  function line(a,b,slack=.14) {
    let p=a
    for(let i=1;i<=6;i++) {
      const t=i/6, q=a.map((v,k)=>v+(b[k]-v)*t)
      q[1]-=slack*4*t*(1-t)
      beam(p,q,.019,rope,.019,3)
      p=q
    }
  }

  // Successive frames define the sheer, the ribs, and the ends of each
  // strake. Broken lengths expose the dark hold through a gap in the side.
  const frames = [
    [-3.84,.91,1.31],[-3.26,1.14,1.24],[-2.58,1.28,1.17],[-1.98,1.34,.72],
    [-1.26,1.39,.59],[-.54,1.43,.54],[.18,1.43,.51],[.91,1.39,.5],
    [1.62,1.27,.55],[2.36,1.09,.72],[3.06,.82,.93],[3.65,.45,1.19],[4.12,.03,1.47]
  ]
  function rib(i,t,side,out=0) {
    const [x,width,top]=frames[i]
    return [x*(.91+.09*t), -1.55+(top+1.55)*t, side*(width*(.31+.69*sin(t*1.66))+out)]
  }
  for (const side of [-1,1]) {
    for (let i=0;i<frames.length-1;i++) {
      const split=side===1?(i===4||i===5||i===7):(i===6||i===7)
      for(let k=0;k<11;k++) {
        if(split&&k>=(i===5?6:8))continue
        const a=k/11,b=(k+.97)/11
        const colour=k<4?tar:k===9?verdigris:k===10?teak:oak
        quad(rib(i,a,side),rib(i+1,a,side),rib(i+1,b,side),rib(i,b,side),
          colour,.88+.19*((i*7+k*13)%5)/4)
      }
      const top=split ? .68+.2*sin(i*3) : 1
      beam(rib(i,.35,side,.012),rib(i,top,side,.012),.066,tar,.056,4)
      if(!split){
        for(const h of [.59,.805,1])beam(rib(i,h,side,.02),rib(i+1,h,side,.02),
          h===1 ? .069 : .043,h===.805?brass:tar)
      }else{
        const [x,y,z]=rib(i,top,side)
        beam([x,y-.21,z],[x+.22*sin(i*5),y+.39,z+side*.17],.115,teak,.012,4)
      }
      if(i<3||i>8) {
        const a=rib(i,1,side), b=rib(i+1,1,side)
        const lift=([x,y,z])=>[x,y+.31,z]
        beam(a,lift(a),.047,brass)
        beam(lift(a),lift(b),.059,oak)
      }
    }
  }
  for(let i=0;i<frames.length-1;i++){
    const [x,w,h]=frames[i], [xx,ww,hh]=frames[i+1]
    const intact=i<3||i>=9
    for(let j=0;j<10;j++){
      if(!intact&&j>1&&j<8)continue
      const a=j*.2-1, b=a+.189
      quad([x,h-.06,w*a],[xx,hh-.06,ww*a],[xx,hh-.06,ww*b],[x,h-.06,w*b],teak,.78+.2*(j%3)/2)
    }
    if(!intact)beam([x,h-.13,-w],[x,h-.13,w*(i===5?.04:.93)],.083,spar,.069,4)
  }
  // Stern gallery, tarnished trim and a few panes left in the rear cabin.
  for(let j=0;j<11;j++){
    const a=j/11,b=(j+1)/11
    quad(rib(0,a,-1),rib(0,b,-1),rib(0,b,1),rib(0,a,1),j%2?oak:spar)
  }
  for(let j=0;j<5;j++){
    const z=-.82+j*.34
    quad([-3.86,.6,z],[-3.86,1.02,z],[-3.86,1.02,z+.26],[-3.86,.6,z+.26],j===1?glass:verdigris)
    beam([-3.9,.52,z],[-3.9,1.14,z],.039,brass)
  }
  for(const y of [.52,1.11,1.61])beam([-3.88,y,-.94],[-3.88,y,.94],.061,y>1?teak:brass)
  for(const side of [-1,1]){
    const port=[-3.29,.84,side*1.16]
    beam(port,[-3.29,.84,side*1.22],.18,brass,.18,9)
    beam([-3.29,.84,side*1.22],[-3.29,.84,side*1.24],.121,glass,.121,9)
  }
  // Salvage still caught behind the rail and one surviving stern light.
  for(const [x,z] of [[-3.41,-.49],[-2.87,-.24]]) {
    const cask=h=>[x,1.17+h,z]
    beam(cask(0),cask(.32),.212,teak,.26,9)
    beam(cask(.32),cask(.63),.26,oak,.212,9)
    for(const y of [.09,.47])beam(cask(y),cask(y+.07),.25,tar,.25,9)
  }
  const lamp=h=>[-3.83,h,.91]
  beam(lamp(1.58),lamp(1.86),.055,tar)
  beam(lamp(1.86),lamp(1.95),.17,brass)
  beam(lamp(1.95),lamp(2.25),.131,glass,.131,6)
  beam(lamp(2.25),lamp(2.46),.195,verdigris,.042,6)
  for(const v of [-1,1])beam([-3.83,1.94,.91+.132*v],[-3.83,2.26,.91+.132*v],.023,tar)

  // Barnacles and kelp cling to the planks just above the water.
  for(let i=0;i<33;i++) {
    const x=-3.62+2.09*i/32, z=1.025+.15*(x+3.62)+.053*sin(i*1.6)
    const y=.24*x+.33*z+.17+.076*cos(i*4.27)
    const size=.044+.027*sin(i*12.87)
    beam([x,y,z-.09],[x,y,z+.04],size*1.4,[174,158,121],size,5)
    if(i%3===0) {
      const p=[x,y+.08,z], q=[x+.09,y+.06,z], end=[x-.12*sin(i),y-.54,z+.047]
      face(list(p),list(q),list(end),[84,110,61])
    }
  }
  // A listing mainmast, splintered foremast and snapped bowsprit.
  const foot=[-.74,-.48,0], head=[-3.46,5.66,.06]
  const mast=t=>foot.map((v,i)=>v+t*(head[i]-v))
  beam(foot,head,.193,spar,.101,9)
  for(const t of [.3,.32,.72,.74,.88,.95]){
    beam(mast(t),mast(t+.015),.215-.075*t,t>.8?brass:rope,.215-.075*t,8)
  }
  beam(head,[-3.69,6.03,-.02],.084,teak,.005)
  beam([1.24,-.45,0],[2.33,2.29,.24],.161,spar,.092,8)
  beam([2.31,2.18,.24],[2.56,2.61,.31],.075,teak,.008)
  beam([1.5,1.6,-1.65],[3.31,.52,1.66],.092,oak,.067)
  beam([3.48,1.16,0],[5.13,1.94,.01],.127,spar,.071)
  line([4.03,.22,0],[5.11,1.9,0],.08)
  line(mast(.94),[2.26,2.14,.25],.24)
  line([2.31,2.16,.25],[4.87,1.84,0],.42)
  for(const side of [-1,1]){
    line(mast(.87),[-3.68,1.52,.89*side])
    line(mast(.74),[-.64,.31,1.37*side])
    line(mast(.64),[-1.93,.7,1.32*side])
  }
  // Ratlines leading towards the broken topmast.
  const shroud=(x,t)=>[x,.61,-1.36].map((v,k)=>v+(mast(.78)[k]-v)*t)
  for(const x of [-2.53,-1.17])beam(shroud(x,0),shroud(x,1),.026,rope,.025,4)
  for(let i=1;i<=9;i++)beam(shroud(-2.53,i*.084),shroud(-1.17,i*.084),.017,rope,.017,3)

  // A torn lateen sail still hangs from the sloping yard. The lower
  // strips split independently and the folds are modelled in both axes.
  const yard=t=>[-3.99+4.39*t,3.54+1.57*t,-.83+2.03*t]
  beam(yard(-.04),yard(1.07),.087,spar,.061,7)
  line(mast(.96),yard(1.03),.12)
  line(mast(.96),yard(-.03),.06)
  const torn=[.73,.9,.55,.64,.92,.88,.78,.56,.53,.69,.34,.48,.4,.29,.25,.09]
  const width=t=>.9+.1*cos(t*PI)
  function cloth(t,v) {
    const [x,y,z]=yard(t), fold=sin(t*PI*9)
    return [x+v*(1.27+.13*fold),y-3.28*v*width(t),
      z+.32*sin(PI*v)+.133*fold*(.44+v)+.23*v]
  }
  for(let i=0;i<torn.length;i++) {
    const a=i/torn.length,b=(i+1)/torn.length
    for(let j=0;j<12;j++) {
      const v=j/12
      if(v>=torn[i])continue
      const next=Math.min((j+1)/12,torn[i])
      const edge=Math.max(v,next-(next===torn[i] ? .065 : 0))
      const dye=i===0||j===1||j===2?red:linen
      const tint=.86+.14*cos(i*1.7)
      if((i===4&&j===4)||(i===8&&j===2)||(i===11&&j===3)){
        face(list(cloth(a,v)),list(cloth(b,v)),list(cloth(b,next)),dye,tint)
      }else{
        quad(cloth(a,v),cloth(b,v),cloth(b,next),cloth(a,edge),dye,tint)
      }
      if(next===torn[i]){
        const s=cloth(b,next)
        face(list(s),list(cloth(b-.022,next-.025)),
          list([s[0]+.22*cos(i),s[1]-.17-.1*sin(i*7),s[2]+.12]),dye,.76)
      }
    }
    if(i%2===0)beam(yard(a),cloth(a,.034),.027,rope)
  }
  // Stranded planks at the waterline.
  for(let i=0;i<7;i++){
    const u=sin(i*14)*2.4,v=1.97+.62*cos(i*7.3)
    const a=place([u,.025,v]),b=place([u+.43+.29*sin(i),.042,v+.29*sin(i*2)])
    const c=place([u+.39+.29*sin(i),.055,v+.29*sin(i*2)+.085]),d=place([u-.04,.041,v+.1])
    face(a,b,c,teak)
    face(a,c,d,oak)
  }
}
