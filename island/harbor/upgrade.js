import * as T from 'three'

// One water plane and a spiral of camera-facing glints per ship. The
// instance divisor lets them share one position and clock, even in a crowd.
const sprites = 41
const vertexShader = `
attribute vec4 vessel;
varying vec2 st;
varying vec3 light;
void main(){
  float id=mod(float(gl_InstanceID),${sprites}.);
  float size=vessel.z,p=vessel.w;
  st=uv*2.-1.;
  vec3 centre=vec3(vessel.x,.046,vessel.y);
  if(id<.5){
    centre.xz+=st*size*3.25;
    gl_Position=projectionMatrix*viewMatrix*vec4(centre,1.);
    light=vec3(p,0.,0.);
  }else{
    float seed=fract(id*.618034);
    float age=clamp((p-.42*seed)/.58,0.,1.);
    float theta=id*2.273+age*2.5;
    float r=.76+.68*fract(id*.431)+.42*sin(age*3.14159);
    centre+=size*vec3(r*cos(theta),age*(2.8+1.5*fract(id*.753)),r*sin(theta));
    vec4 v=viewMatrix*vec4(centre,1.);
    float pulse=sin(age*3.14159)*(.72+.28*cos(age*14.+id));
    v.xy+=st*size*(.09+.17*fract(id*.897))*(.5+pulse);
    gl_Position=projectionMatrix*v;
    light=vec3(p,pulse,1.+seed);
  }
}`
const fragmentShader = `
varying vec2 st;
varying vec3 light;
void main(){
  float p=light.x,r=length(st);
  if(r>1.)discard;
  if(light.z<.5){
    float d=r+.008*sin(st.x*21.+9.*p)*cos(st.y*19.-7.*p);
    float wave=d-.15-.81*(1.-(1.-p)*(1.-p));
    float ring=1.-smoothstep(.002,.019,abs(wave));
    float echo=1.-smoothstep(.0,.012,abs(wave+.12));
    float halo=exp(-260.*wave*wave)+.68*exp(-7.*d*d);
    float a=smoothstep(0.,.15,p)*(1.-smoothstep(.35,1.,p));
    gl_FragColor=vec4(vec3(.44,1.,.97),a*(.76*ring+.43*echo+.46*halo));
  }else{
    float rays=1.-smoothstep(.004,.032,abs(st.x*st.y));
    float star=rays*(1.-smoothstep(.05,.94,r))+.46*exp(-5.*r*r);
    vec3 tint=mix(vec3(.55,1.,1.),vec3(1.,.86,.47),step(1.7,light.z));
    gl_FragColor=vec4(tint,star*light.y);
  }
}`

export function upgradeLights() {
  const material = new T.ShaderMaterial({
    vertexShader, fragmentShader, transparent:true, depthWrite:false,
    blending:T.AdditiveBlending, side:T.DoubleSide, forceSinglePass:true
  })
  const mesh = new T.Mesh(new T.InstancedBufferGeometry(),material)
  mesh.layers.set(1)
  mesh.frustumCulled = mesh.visible = false
  mesh.renderOrder = 4
  let vessel
  function update(ships) {
    mesh.visible = ships.length>0
    if (!mesh.visible) return
    if (!vessel || vessel.count<ships.length) {
      const capacity = Math.max(4,2**Math.ceil(Math.log2(ships.length)))
      vessel = new T.InstancedBufferAttribute(new Float32Array(4*capacity),4,false,sprites)
      vessel.setUsage(T.DynamicDrawUsage)
      mesh.geometry.dispose()
      mesh.geometry = new T.InstancedBufferGeometry().copy(new T.PlaneGeometry())
      mesh.geometry.setAttribute('vessel',vessel)
    }
    let i = 0
    for (const {mesh,size,upgrade} of ships) {
      vessel.setXYZW(i++,mesh.position.x,mesh.position.z,size,upgrade.progress)
    }
    vessel.needsUpdate = true
    mesh.geometry.instanceCount = i*sprites
  }
  return {mesh,update}
}
