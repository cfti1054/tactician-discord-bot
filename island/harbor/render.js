import * as T from 'three'
import parts from './parts.json'
import port from './port.bin.gz'
import sea from './ocean.gz'

const {sin, cos, PI} = Math
const lamp = [-5.69, 1.86 + 5.51 * .86, 2.56]

async function unzip(bytes) {
  const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))
  return new Response(stream).arrayBuffer()
}

// blend.py exports an indexed mesh per part. Each vertex uses 6 bytes of position
// and 4 bytes of RGB + lamp mask. Share the decoded geometry with the ship guide.
function decode(bytes) {
  const view = new DataView(bytes), models = {}
  let at = 0
  for (const name of parts) {
    const count = view.getUint32(at, true), indices = view.getUint32(at + 4, true)
    at += 8
    const position = new Float32Array(count * 3), pigment = new Uint8Array(count * 4)
    for (let i = 0; i < count; i++, at += 10) {
      for (let j = 0; j < 3; j++) position[3*i+j] = view.getInt16(at + j*2, true) / 1600
      for (let j = 0; j < 4; j++) pigment[4*i+j] = view.getUint8(at + 6 + j)
    }
    const geo = new T.BufferGeometry()
    geo.setAttribute('position', new T.BufferAttribute(position, 3))
    geo.setAttribute('pigment', new T.BufferAttribute(pigment, 4, true))
    geo.setIndex(new T.BufferAttribute(new Uint16Array(bytes, at, indices), 1))
    at += indices * 2
    models[name] = geo
  }
  return models
}

let modelPromise
export function loadModels() {
  return modelPromise ??= unzip(port).then(decode)
}

const common=`
uniform float tm,mood,sunrise;
uniform sampler2D shades,grain;
uniform mat4 light;
uniform vec3 beacon,cove;
varying vec3 pos;
vec3 sky(vec3 d, vec3 r, vec3 n) {
  return mix(mix(d,r,min(1.,mood)),n,max(0.,mood-1.));
}
float shadow(vec3 p) {
  vec3 s=(light*vec4(p,1.)).xyz*.5+.5;
  if(any(lessThan(s,vec3(0.))) || any(greaterThan(s,vec3(1.))))return 1.;
  vec2 uv=s.xy*2048.-.5,f=fract(uv);
  vec2 origin=(floor(uv)+.5)/2048.;
  vec4 z=vec4(texture2D(shades,origin).r,texture2D(shades,origin+vec2(1,0)/2048.).r,
   texture2D(shades,origin+vec2(0,1)/2048.).r,texture2D(shades,origin+vec2(1,1)/2048.).r);
  vec4 v=step(vec4(s.z-.00054),z);
  return mix(mix(v.x,v.y,f.x),mix(v.z,v.w,f.x),f.y);
}
float beam(vec3 p) {
  if(cove.z>0.)return 0.;
  vec2 offset=p.xz-beacon.xz;
  float d=length(offset);
  return smoothstep(.967,.998,dot(offset/max(.01,d),vec2(cos(tm*.64),sin(tm*.64))))*(1.-smoothstep(1.,12.,d));
}
`
const landVert=`
attribute vec4 pigment;
varying vec4 paint;
varying vec3 pos;
uniform float reflectPass;
void main(){
  vec4 p=vec4(position,1.);
  #ifdef USE_INSTANCING
    p=instanceMatrix*p;
  #endif
  p=modelMatrix*p;
  pos=p.xyz; paint=pigment;
  p.y*=reflectPass;
  gl_Position=projectionMatrix*viewMatrix*p;
}`
const landFrag=common+`
varying vec4 paint;
uniform float reflectPass;
void main(){
  if(pos.y<-.008) discard;
  vec3 N=normalize(cross(dFdx(pos),dFdy(pos)));
  if(reflectPass<0.)N*=-1.;
  float up=N.y*.5+.5;
  float diffuse=max(dot(N,normalize(vec3(-.54,1.,.39))),0.);
  float ao=shadow(pos+.013*N);
  vec3 bounce=sky(vec3(.50,.61,.727),vec3(.58,.47,.57),vec3(.27,.39,.62));
  vec3 direct=sky(vec3(.639,.531,.381),vec3(.938,.49,.203),vec3(.13,.21,.36));
  vec3 lightColor=bounce*(.78+.34*up)+direct*diffuse*ao;
  lightColor+=vec3(.013,.122,.126)*max(0.,1.-pos.y*.38)*(1.-up);
  lightColor+=vec3(.072,.035,.009)*(1.-up);
  vec3 color=paint.rgb*lightColor;
  color*=.77+.23*smoothstep(-.025,.45,pos.y);
  float lights=smoothstep(.47,1.95,mood);
  color+=vec3(.33,.206,.084)*lights*beam(pos);
  color=mix(color,vec3(1.,.878,.456),paint.a*lights);
  #ifdef CASCADE
    float flow=texture2D(grain,vec2(pos.x*.63,(pos.z-pos.y)*.15-tm*.38)).g;
    color=mix(color,paint.rgb*(.78+.44*flow),.63);
  #endif
  gl_FragColor=vec4(color,1.);
}`
const seaFrag=common+`
uniform sampler2D shore,mirror;
uniform vec2 resolution;
uniform float reflected;
uniform float shoreWidth;
void main(){
  vec2 p=pos.xz,uv=gl_FragCoord.xy/resolution;
  float t=tm*.032;
  vec4 swell=texture2D(grain,p*.034+vec2(.15,-.35)*t);
  vec4 wave=texture2D(grain,p*vec2(.084,.212)+vec2(-.35,.64)*t+.018*swell.gb);
  vec4 small=texture2D(grain,p*vec2(.166,.423)+vec2(-.1,-1.16)*t+.024*wave.rg);
  float d=texture2D(shore,(p-cove.xy)/shoreWidth+.5).r*11.59-1.2;
  d+=.112*(wave.g+small.b-1.)+.26*(swell.r-.5);
  float outside=cove.z*smoothstep(4.1,5.8,length(p-cove.xy));
  d=mix(d,11.,outside);
  float shoal=1.-smoothstep(-.8,4.9,d+.98*(swell.g-.47));
  float beach=1.-smoothstep(-.34,1.34,d);
  float ray=smoothstep(.32,1.,uv.y);
  vec3 deep=sky(vec3(.022,.304,.53),vec3(.101,.255,.426),vec3(.024,.071,.18));
  vec3 mid=sky(vec3(.017,.641,.786),vec3(.125,.522,.602),vec3(.042,.219,.361));
  vec3 clear=sky(vec3(.273,.919,.829),vec3(.41,.819,.75),vec3(.083,.434,.464));
  vec3 col=mix(deep,mid,clamp(.08+.26*swell.r+.18*ray+.62*shoal,0.,1.));
  col=mix(col,clear,.86*beach+.28*shoal);
  col*=.815+.199*swell.g+.11*wave.r+.075*small.r;
  float sun=mix(shadow(pos),1.,outside);
  float lightLine=exp(-pow(abs(uv.x-mix(.68,.27,sunrise)+.16*(wave.r-.5))*5.,2.))*ray;
  float caustic=small.a*wave.a+wave.a*.25;
  col+=vec3(.23,.23,.116)*caustic*shoal;
  col+=sky(vec3(.096,.168,.193),vec3(.57,.25,.11),vec3(.046,.14,.24))*ray;
  col+=sky(vec3(.17,.21,.159),vec3(.49,.29,.059),vec3(.078,.177,.289))*lightLine;
  vec2 distortion=vec2(wave.b-.5,small.g+wave.r-1.)*.057;
  vec4 ref=texture2D(mirror,uv+distortion);
  col=mix(col,ref.rgb,ref.a*reflected*.41);
  col*=.765+.235*sun;
  col+=vec3(.59,.39,.16)*beam(pos)*smoothstep(.68,1.78,mood);
  float flash=smoothstep(.718,.818,.51*wave.g+.38*small.b+.11*swell.b+.085*lightLine);
  col+=sky(vec3(.54,.73,.81),vec3(1.,.822,.541),vec3(.29,.51,.718))*(.63+lightLine)*flash;
  float wash=d-.099*sin(tm*1.69+swell.g*7.)-.21*(wave.r-.5);
  float rim=1.-smoothstep(.048,.174,abs(wash-.058));
  float curls=1.-smoothstep(.01,.12,abs(wash-.57-.16*sin(tm*1.92+p.x*.9+p.y*.8)));
  float foam=clamp(rim*(.47+.74*small.r)+curls*max(0.,wave.g-.37)+.46*caustic*beach,0.,1.);
  col=mix(col,sky(vec3(.895,1.,.983),vec3(.97,.899,.74),vec3(.311,.651,.756)),foam);
  gl_FragColor=vec4(col,1.);
}`
function mapTexture(data, size, format = T.RedFormat) {
  const tex = new T.DataTexture(data, size, size, format)
  tex.magFilter = tex.minFilter = T.LinearFilter
  if (format === T.RGBAFormat) tex.wrapS = tex.wrapT = T.RepeatWrapping
  tex.needsUpdate = true
  return tex
}

// Combine signed distance tiles with min(), so neighboring beaches merge without
// seams. Only runs on a layout change. Cap the map at 4 MiB even in busy guilds.
function shorelineMap(sites, tiles, previous) {
  let radius = 24
  for (const {x, z} of sites) radius = Math.max(radius, Math.abs(x) + 9, Math.abs(z) + 9)
  const width = 2 * Math.ceil(radius)
  const size = Math.min(2048, width * 16)
  const step = 16 * width / size
  if (previous?.image.width !== size) {
    previous?.dispose()
    previous = mapTexture(new Uint8Array(size * size), size)
  }
  const pixels = previous.image.data
  pixels.fill(255)
  for (const {x, z, theme} of sites) {
    const {data, width: n} = tiles[theme + 1].image
    const x0 = Math.round(size / 2 + (x * 16 - n / 2) / step)
    const y0 = Math.round(size / 2 + (z * 16 - n / 2) / step)
    const length = Math.round(n / step)
    for (let j = 0; j < length; j++) {
      const dest = (y0 + j) * size + x0
      const row = Math.floor((j + .5) * step) * n
      for (let i = 0; i < length; i++) {
        const sample = data[row + Math.floor((i + .5) * step)]
        pixels[dest+i] = Math.min(pixels[dest+i], sample)
      }
    }
  }
  previous.needsUpdate = true
  return {texture: previous, width}
}

const seaVertex = `
varying vec3 pos;
void main(){
  pos = vec3(position.x, 0., position.y);
  gl_Position = projectionMatrix * viewMatrix * vec4(pos, 1.);
}`

export async function makeRenderer(canvas) {
  const [models, terrain] = await Promise.all([loadModels(), unzip(sea)])
  const gfx = new T.WebGLRenderer({canvas, alpha: false, antialias: true, powerPreference: 'high-performance'})
  gfx.setClearColor(0x001122, 0)
  const scene = new T.Scene(), camera = new T.OrthographicCamera()
  const lights = new T.OrthographicCamera()
  const depth = new T.WebGLRenderTarget(2048, 2048, {depthTexture: new T.DepthTexture(2048, 2048)})
  const mirror = new T.WebGLRenderTarget(640, 448)
  let offset = 0
  const tiles = [576, 288, 288, 288, 288].map(n => {
    const tex = mapTexture(new Uint8Array(terrain, offset, n*n), n)
    offset += n*n
    return tex
  })
  const params = {
    cove: new T.Vector3(), tm: 0, mood: 0, sunrise: 0,
    shades: depth.depthTexture, mirror: mirror.texture,
    resolution: new T.Vector2(), beacon: new T.Vector3(...lamp), reflected: 0, reflectPass: 1,
    light: new T.Matrix4(), shore: tiles[0], shoreWidth: 36,
    grain: mapTexture(new Uint8Array(terrain, offset), 256, T.RGBAFormat)
  }
  const uniforms = Object.fromEntries(Object.entries(params).map(([k, value]) => [k, {value}]))
  function shader(vertexShader, fragmentShader, defines = {}) {
    return new T.ShaderMaterial({vertexShader, fragmentShader, uniforms, side: T.DoubleSide, defines})
  }
  const pigment = shader(landVert, landFrag)
  const home = new T.Group(), coves = new T.Group()
  const rotor = new T.Mesh(models.Rotor, pigment)
  rotor.position.set(4.765, 4.6, -.325)
  rotor.rotation.order = 'YXZ'
  rotor.rotation.y = -.11
  home.add(new T.Mesh(models.Port, pigment), rotor,
    new T.Mesh(models.Falls, shader(landVert, landFrag, {CASCADE: 1})))
  const closeUp = new T.Mesh(models.Cove0, pigment)
  const ocean = new T.Mesh(new T.PlaneGeometry(8192, 8192), shader(seaVertex, seaFrag))
  ocean.frustumCulled = false
  ocean.renderOrder = 3
  const shadow = new T.ShaderMaterial({
    vertexShader: `varying vec2 st; void main(){
      st = uv*2.-1.;
      gl_Position = projectionMatrix * modelViewMatrix * instanceMatrix * vec4(position, 1.);
    }`,
    fragmentShader: `varying vec2 st; void main(){gl_FragColor=vec4(.008,.077,.143,.54*max(0.,1.-dot(st,st)));}`,
    transparent: true, depthWrite: false, side: T.DoubleSide, forceSinglePass: true
  })
  const ships = new T.Group(), plane = new T.PlaneGeometry(3.59, 1.64)
  scene.add(home, coves, closeUp, ocean, ships)
  // Each player owns a transform. Only the shared batches enter the scene:
  // one draw for each occupied level and one for all contact shadows.
  const fleet = new Map(), batches = new Map()
  function vessel(level) {
    const mesh = new T.Mesh(models['Ship'+level], pigment), base = new T.Mesh(plane, shadow)
    base.rotation.x = -PI/2
    fleet.set(mesh, base)
    return {mesh, base}
  }
  function removeVessel({mesh}) {
    fleet.delete(mesh)
  }
  function append(object) {
    const geometry = object.geometry
    let batch = batches.get(geometry)
    if (!batch || batch.instanceMatrix.count < fleet.size) {
      if (batch) {
        ships.remove(batch)
        batch.dispose()
      }
      const capacity = Math.max(8, 2 ** Math.ceil(Math.log2(fleet.size)))
      batch = new T.InstancedMesh(geometry, object.material, capacity)
      batch.instanceMatrix.setUsage(T.DynamicDrawUsage)
      batch.frustumCulled = false
      batch.count = 0
      batches.set(geometry, batch)
      ships.add(batch)
    }
    object.updateMatrix()
    batch.setMatrixAt(batch.count++, object.matrix)
  }
  function updateFleet() {
    for (const batch of batches.values()) batch.count = 0
    for (const [mesh, base] of fleet) {
      if (!mesh.visible) continue
      append(mesh)
      if (base.visible) append(base)
    }
    for (const batch of batches.values()) {
      batch.visible = batch.count > 0
      if (batch.visible) batch.instanceMatrix.needsUpdate = true
    }
  }

  let sites = [], shore, previousKey = '', lastMove = 0
  const depthOnly = new T.MeshBasicMaterial({side: T.DoubleSide})
  function bakeShadows(radius) {
    lights.top = lights.right = radius
    lights.bottom = lights.left = -radius
    lights.near = 1
    lights.far = 2 * radius + 60
    lights.position.set(-27, 50, 19.5).setLength(radius + 35)
    lights.lookAt(0, 0, 0)
    lights.updateProjectionMatrix()
    lights.updateMatrixWorld()
    params.light.multiplyMatrices(lights.projectionMatrix, lights.matrixWorldInverse)
    home.visible = coves.visible = true
    closeUp.visible = ocean.visible = ships.visible = false
    scene.overrideMaterial = depthOnly
    gfx.setRenderTarget(depth)
    gfx.render(scene, lights)
    gfx.setRenderTarget(null)
    scene.overrideMaterial = null
    ocean.visible = ships.visible = true
  }
  function layout(next) {
    if (next.length === sites.length && next.every(({x, z, theme}, i) =>
      x === sites[i].x && z === sites[i].z && theme === sites[i].theme)) return
    sites = next.map(({x, z, theme}) => ({x, z, theme}))
    shore = shorelineMap(sites, tiles, shore?.texture)
    previousKey = ''
    // One instanced draw per island theme, even for servers with many channels.
    for (const child of coves.children) child.dispose()
    coves.clear()
    let radius = 25
    const matrix = new T.Matrix4()
    for (let theme = 0; theme < 4; theme++) {
      const group = sites.filter(s => s.theme === theme)
      if (!group.length) continue
      const batch = new T.InstancedMesh(models['Cove'+theme], pigment, group.length)
      group.forEach(({x, z}, i) => {
        batch.setMatrixAt(i, matrix.makeTranslation(x, 0, z))
        radius = Math.max(radius, Math.hypot(x, z) + 6)
      })
      coves.add(batch)
    }
    bakeShadows(radius)
  }

  let w = 1, h = 1
  function size(width, height, ratio) {
    w = width
    h = height
    gfx.setSize(Math.round(w * ratio), Math.round(h * ratio), false)
    params.resolution.set(canvas.width, canvas.height)
    previousKey = ''
  }
  function pose(c) {
    camera.top = c.span / 2
    camera.bottom = -camera.top
    camera.right = camera.top * w / h
    camera.left = -camera.right
    const distance = Math.max(60, camera.top / Math.max(.04, sin(c.pitch)) + 12)
    camera.far = distance * 2
    camera.position.set(c.x + distance * sin(c.yaw) * cos(c.pitch), c.y + distance * sin(c.pitch),
      c.z + distance * cos(c.yaw) * cos(c.pitch))
    camera.lookAt(c.x, c.y, c.z)
    camera.updateProjectionMatrix()
    camera.updateMatrixWorld()
  }

  function project(x, y, z) {
    const a = camera.matrixWorldInverse.elements, scale = h / (2 * camera.top)
    return [w*.5 + (x*a[0]+y*a[4]+z*a[8]+a[12])*scale,
      h*.5 - (x*a[1]+y*a[5]+z*a[9]+a[13])*scale]
  }

  function draw(t, c, mood, morning, low, focus = -1) {
    const target = focus > 0 && c.span < 19 ? sites[focus] : null
    home.visible = coves.visible = !target
    closeUp.visible = !!target
    if (target) {
      closeUp.geometry = models['Cove'+target.theme]
      closeUp.position.set(target.x, 0, target.z)
      params.cove.set(target.x, target.z, 1)
      uniforms.shore.value = tiles[target.theme + 1]
      uniforms.shoreWidth.value = 18
    } else {
      params.cove.set(0, 0, 0)
      uniforms.shore.value = shore.texture
      uniforms.shoreWidth.value = shore.width
    }
    uniforms.tm.value = t
    uniforms.mood.value = mood
    uniforms.sunrise.value = morning
    rotor.rotation.z = t * .42 + .32
    pose(c)
    updateFleet()

    // Reuse planar reflections while stationary, hiding them while the camera moves.
    const key = [c.x, c.y, c.z, c.pitch, c.yaw, c.span, mood, focus].map(n => n.toFixed(3)).join()
    if (previousKey !== key) {
      previousKey = key
      lastMove = t
      uniforms.reflected.value = 0
    }
    if (!low && t-lastMove > .18 && !uniforms.reflected.value) {
      uniforms.reflectPass.value = -1
      ocean.visible = ships.visible = false
      gfx.setRenderTarget(mirror)
      gfx.render(scene, camera)
      gfx.setRenderTarget(null)
      ocean.visible = ships.visible = true
      uniforms.reflectPass.value = 1
      uniforms.reflected.value = .01
    }
    if (uniforms.reflected.value)
      uniforms.reflected.value = low ? 0 : Math.min(1, uniforms.reflected.value + .088)
    gfx.render(scene, camera)
  }

  return {gfx, models, project, draw, size, layout, vessel, removeVessel, lamp}
}
