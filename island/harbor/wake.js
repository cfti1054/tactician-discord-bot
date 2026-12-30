import * as T from 'three'

const lifetime = 0.9

// Sample the ground track at spatial intervals. Each disturbance stays at
// its own position, including after the ship turns, docks or leaves voice.
export function wakeHistory() {
  const sources = new WeakMap()
  const waves = []
  function record(ship, time) {
    const {wake, mesh, size} = ship
    const trip = ship.trip || ship.yielding
    if (!trip || !wake) return
    const {x,z} = mesh.position
    const last = sources.get(trip)
    if (!last || time-last.time>.25) {
      // Cap the sample density on long, accelerated crossings.
      const step = trip.path ? Math.max(.32,trip.path.at(-1)[2]/(trip.duration*30)) : .24
      sources.set(trip,{x,z,time,wake,step,next:step*.5})
      return
    }
    const dt = time-last.time
    if (dt<=0) return
    const dx = x-last.x, dz = z-last.z, length = Math.hypot(dx,dz)
    for (; last.next<=length; last.next+=last.step) {
      const u = last.next/length
      waves.push({
        x:last.x+u*dx, z:last.z+u*dz, born:last.time+u*dt,
        power:(last.wake+u*(wake-last.wake))*size/.79,
        tx:dx/length, tz:dz/length, speed:length/dt, step:last.step
      })
    }
    last.next-=length
    last.x=x; last.z=z; last.time=time; last.wake=wake
  }
  function active(time) {
    let n=0
    for (const wave of waves) if (time-wave.born<lifetime) waves[n++]=wave
    waves.length=n
    return waves
  }
  return {record,active}
}

// Wavelets travel out to both sides. Faster vessels produce a wider wake.
// As the waves spread, their crests broaden and the foam breaks apart.
const vertexShader = `
attribute vec4 source, motion;
uniform float tm;
varying vec2 st, sea;
varying vec3 wave;
void main(){
  float age=max(0.,tm-source.z);
  float speed=.82+min(1.52,.16*motion.z);
  float front=.29+speed*age/(1.+.25*age);
  float reach=motion.w*1.5+.18*age;
  vec2 local=(uv*2.-1.)*vec2(reach,front+.65);
  sea=source.xy+local.x*motion.xy+local.y*vec2(-motion.y,motion.x);
  st=vec2(uv.x*2.-1.,local.y);
  float fade=1.-smoothstep(.4,1.,age/${lifetime});
  float energy=source.w*motion.w/reach*exp(-.49*age)*fade;
  wave=vec3(age,front,energy);
  gl_Position=projectionMatrix*viewMatrix*vec4(sea.x,0.,sea.y,1.);
}`

const fragmentShader = `
uniform sampler2D grain;
uniform float tm;
varying vec2 st, sea;
varying vec3 wave;
void main(){
  float age=wave.x;
  float weight=wave.z*(.5+.5*cos(st.x*3.141593));
  vec2 chop=texture2D(grain,sea*.128+tm*vec2(.042,-.037)).rg-.5;
  float lateral=abs(st.y+(.18+.1*age)*chop.x);
  float offset=lateral-wave.y+.26*chop.y+.12*st.x*st.x;
  float phase=offset/(.125+.045*age);
  float front=exp(-phase*phase);
  float inside=smoothstep(.0,.55,-offset);
  float breakage=.86+.33*sin(sea.x*3.1+sea.y*2.5-tm*5.1)+chop.x;
  float swell=cos(phase*1.8)*exp(-abs(phase)*.23)*(1.-smoothstep(.0,2.4,phase));
  float churn=exp(-lateral*lateral/(.069+.22*age)-age*.95);
  float froth=(front*.8+churn*1.12+.16*inside)*exp(-.59*age);
  float lift=clamp(.86+1.45*chop.x+.6*chop.y,.25,1.35);
  gl_FragColor=weight*vec4(max(0.,swell)*lift,max(0.,-swell),froth*breakage,front+.45*inside);
}`

// A single additive pass combines all wakes. The ocean samples it for the
// reflection displacement, lit crests, dark troughs and foamy centreline.
export function wakeField({tm,grain}) {
  const history = wakeHistory()
  const target = new T.WebGLRenderTarget(1,1,{depthBuffer:false})
  const scene = new T.Scene(), plane = new T.PlaneGeometry(1,1)
  const mesh = new T.Mesh(new T.InstancedBufferGeometry(),new T.ShaderMaterial({
    uniforms:{tm,grain},vertexShader,fragmentShader,depthTest:false,depthWrite:false,
    side:T.DoubleSide,forceSinglePass:true,transparent:true,
    blending:T.CustomBlending,blendSrc:T.OneFactor,blendDst:T.OneFactor
  }))
  mesh.frustumCulled=false
  scene.add(mesh)
  let source, motion
  function render(gfx,camera,low) {
    const waves = history.active(tm.value)
    if (!waves.length) return false
    if (!source || source.count<waves.length) {
      const capacity = Math.max(128,2**Math.ceil(Math.log2(waves.length)))
      const buffer = () => new T.InstancedBufferAttribute(new Float32Array(4*capacity),4).setUsage(T.DynamicDrawUsage)
      source=buffer()
      motion=buffer()
      mesh.geometry.dispose()
      mesh.geometry=new T.InstancedBufferGeometry().copy(plane)
      mesh.geometry.setAttribute('source',source)
      mesh.geometry.setAttribute('motion',motion)
    }
    for (let i=0;i<waves.length;i++) {
      const w=waves[i]
      source.setXYZW(i,w.x,w.z,w.born,w.power)
      motion.setXYZW(i,w.tx,w.tz,w.speed,w.step)
    }
    mesh.geometry.instanceCount=waves.length
    source.needsUpdate=motion.needsUpdate=true
    const {width,height}=gfx.domElement
    const ratio=Math.min(1,(low?512:1024)/Math.max(width,height))
    target.setSize(Math.max(1,Math.round(width*ratio)),Math.max(1,Math.round(height*ratio)))
    gfx.setRenderTarget(target)
    gfx.render(scene,camera)
    gfx.setRenderTarget(null)
    return true
  }
  return {record:history.record,render,texture:target.texture}
}
