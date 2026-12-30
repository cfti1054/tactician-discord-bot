import * as T from 'three'

// Small, depth-tested billboards in world space. One transparent pass covers all
// occupied islands. Empty berths do not allocate particles or wildlife.
const vertexShader = `
attribute vec3 origin;
attribute vec3 behaviour; // kind, phase, intensity
uniform float tm, mood, detail;
varying vec2 local;
varying vec4 tint;
varying float kind;
varying float flap;
void main() {
  kind=behaviour.x;
  float seed=behaviour.y;
  float power=behaviour.z;
  float night=smoothstep(.67,1.73,mood);
  float phase=seed*6.283185;
  local=uv*2.-1.;
  vec3 p=origin;
  float size=0.;
  float angle=0.;
  flap=0.;
  if (kind<.5) {
    // Oil flame behind the lantern bars. The halo is strongest at dusk.
    size=mix(1.19,2.08,power);
    tint=vec4(1.,.685,.205,(.48+.43*night)*power);
  } else if (kind<1.5) {
    // Smoke thins as it spreads downwind from the chimney.
    float age=fract(seed+tm*.333);
    p+=vec3(age*(.36+.21*sin(tm*1.21+age*5.)),1.43*age,-.19*age);
    size=.134+.84*age;
    tint=vec4(.94,.928,.88,(1.-night*.6)*(.18+.14*power)*sin(age*3.14159)*detail);
  } else if (kind<2.5) {
    float a=phase+tm*(.22+.09*seed);
    float radius=2.01+.48*sin(phase*5.+tm*.43);
    p+=vec3(radius*cos(a),1.67+sin(phase*8.+tm*1.32)*.46,1.89*sin(a));
    size=.411+.081*cos(phase);
    float pulse=.5+.5*sin(phase+tm*(2.1+seed));
    tint=vec4(1.,.922,.323,night*(.39+.61*pulse)*detail);
  } else {
    float a=phase+tm*.405;
    p+=vec3(2.78*cos(a),3.41+.24*sin(phase*11.+tm*1.42),1.94*sin(a));
    size=.515+.078*cos(phase*2.);
    angle=.24*sin(a);
    flap=.29*sin(tm*5.23+phase*7.);
    tint=vec4(.99,.986,.939,(1.-night)*detail);
  }
  vec4 view=modelViewMatrix*vec4(p,1.);
  float c=cos(angle),s=sin(angle);
  view.xy+=mat2(c,s,-s,c)*position.xy*size;
  if(kind<.5)view.z+=.245;
  gl_Position=projectionMatrix*view;
  if(tint.a<.008)gl_Position=vec4(2.,2.,2.,1.);
}`

const fragmentShader = `
varying vec2 local;
varying vec4 tint;
varying float kind;
varying float flap;
void main(){
  float r=dot(local,local);
  vec4 colour=tint;
  if(kind<.5){
    colour.rgb=mix(colour.rgb,vec3(1.,.962,.71),exp(-r*23.));
    colour.a*=.55*exp(-r*4.89)+.66*exp(-r*29.);
  }else if(kind<1.5){
    colour.a*=1.-smoothstep(0.,1.,r);
  }else if(kind<2.5){
    colour.a*=exp(-r*34.)+.35*exp(-r*3.86);
  }else{
    float x=abs(local.x);
    float edge=abs(local.y+.195-.235*sin(x*3.14)-flap*x);
    float aa=fwidth(local.y)*.55;
    colour.a*=1.-smoothstep(.105*(1.-x)-aa,.12+aa,edge);
  }
  gl_FragColor=colour;
}`

// Tops of the two cottage chimneys in world.py, after the house transforms.
const chimneys = [[.962,2.701,-.539], null, null, [-.195,3.182,-.115]]

export function channelLife(uniforms) {
  const mesh = new T.Mesh(new T.InstancedBufferGeometry(), new T.ShaderMaterial({
    vertexShader, fragmentShader, uniforms, transparent:true, depthWrite:false
  }))
  mesh.frustumCulled = false
  mesh.visible = false
  mesh.renderOrder = 4
  const quad = new T.PlaneGeometry(1,1)
  function populate(sites) {
    const coords=[], specs=[]
    sites.forEach(({x,z,theme,count,power},id) => {
      if(!id || !count)return
      const start = id*.618034
      function sprinkle(kind,n,[dx,y,dz]) {
        for(let j=0;j<n;j++) {
          coords.push(x+dx,y,z+dz)
          specs.push(kind,(start+j/n)%1,power)
        }
      }
      sprinkle(0,1,[.334,1.486,3.16])
      if(chimneys[theme])sprinkle(1,Math.min(10,5+count),chimneys[theme])
      sprinkle(2,Math.min(17,5+count*2),[0,0,0])
      sprinkle(3,Math.min(3,Math.ceil(count/2)),[0,0,0])
    })
    const geometry = new T.InstancedBufferGeometry().copy(quad)
    geometry.setAttribute('origin',new T.InstancedBufferAttribute(new Float32Array(coords),3))
    geometry.setAttribute('behaviour',new T.InstancedBufferAttribute(new Float32Array(specs),3))
    geometry.instanceCount = specs.length/3
    mesh.geometry.dispose()
    mesh.geometry = geometry
    mesh.visible = geometry.instanceCount>0
  }
  return {mesh,populate}
}

