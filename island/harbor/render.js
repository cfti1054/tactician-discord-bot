import * as T from 'three'
import {waterReflection} from './reflection.js'
import {channelLife} from './channel-life.js'
import {sailingCourses} from './courses.js'
import {upgradeLights} from './upgrade.js'
import {wakeField} from './wake.js'
import {swellField, swellVertex, exposureAt} from './swell.js'
import {reefGeometry, reefFootprints} from './reef-mesh.js'
import parts from './parts.json'
import accents from './ship-colors.json'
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
    if (name.startsWith('Ship')) {
      // Match the same paintable faces as the catalogue, once per hull.
      const source = parseInt(accents[Number(name.slice(4))-1].slice(1), 16)
      const mask = new Uint8Array(count)
      for (let i=0; i<count; i++) {
        const k=i*4
        mask[i] = ((pigment[k]<<16) | (pigment[k+1]<<8) | pigment[k+2]) === source
      }
      geo.setAttribute('accentMask', new T.BufferAttribute(mask, 1))
    }
    const Index = count > 65535 ? Uint32Array : Uint16Array
    const offset = at % Index.BYTES_PER_ELEMENT
    const next = at + indices * Index.BYTES_PER_ELEMENT
    const array = offset ? new Index(bytes.slice(at, next)) : new Index(bytes, at, indices)
    geo.setIndex(new T.BufferAttribute(array, 1))
    at = next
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
uniform float cloud,cover,waves;
uniform highp sampler2DShadow shades;
uniform sampler2D grain;
uniform mat4 light;
uniform vec3 beacon;
varying vec3 pos;
vec3 sky(vec3 d, vec3 r, vec3 n) {
  return mix(mix(d,r,min(1.,mood)),n,max(0.,mood-1.));
}
float shadow(vec3 p) {
  vec3 s=(light*vec4(p,1.)).xyz*.5+.5;
  if(any(lessThan(s,vec3(0.))) || any(greaterThan(s,vec3(1.))))return 1.;
  vec3 ref=vec3(s.xy,s.z-.00022);
  float amount=texture(shades,ref)*.32;
  // Four rotated bilinear taps around the central comparison.
  vec3 off=vec3(.00063,.00028,0.);
  amount+=.17*(texture(shades,ref+off)+texture(shades,ref-off));
  off=vec3(-off.y,off.x,0.);
  return amount+.17*(texture(shades,ref+off)+texture(shades,ref-off));
}
float beam(vec3 p) {
  vec2 offset=p.xz-beacon.xz;
  float d=length(offset);
  return smoothstep(.967,.998,dot(offset/max(.01,d),vec2(cos(tm*.64),sin(tm*.64))))*(1.-smoothstep(1.,12.,d));
}
`
const landVert=`
attribute vec4 pigment;
#ifdef SHIP
  attribute float accentMask;
#endif
#ifdef UPGRADE
  varying vec3 reveal;
#endif
#ifdef ARRIVING
  varying float opacity;
#endif
#ifdef CHANNEL
  varying vec2 harbour;
#endif
varying vec4 paint;
varying vec3 pos;
void main(){
  vec4 p=vec4(position,1.);
  #ifdef UPGRADE
    reveal=vec3(position.y-instanceColor.g,sign(instanceColor.b),abs(instanceColor.b)-1.);
  #endif
  #ifdef ARRIVING
    opacity=instanceColor.g;
  #endif
  #ifdef CHANNEL
    // Only the end-of-pier lens should be bright in full daylight.
    harbour=vec2(instanceColor.r,step(2.9,position.z)*step(.96,pigment.a));
  #endif
  #ifdef USE_INSTANCING
    p=instanceMatrix*p;
  #endif
  p=modelMatrix*p;
  pos=p.xyz; paint=pigment;
  #ifdef SHIP
    // One float holds all 24 RGB bits, leaving room for arrival and upgrade data.
    if(accentMask>.5 && instanceColor.r>=0.){
      paint.rgb=mod(floor(instanceColor.r/vec3(65536.,256.,1.)),256.)/255.;
    }
  #endif
  gl_Position=projectionMatrix*viewMatrix*p;
}`
const landFrag=common+`
#ifdef UPGRADE
  varying vec3 reveal;
#endif
#ifdef ARRIVING
  varying float opacity;
#endif
#ifdef CHANNEL
  varying vec2 harbour;
#endif
varying vec4 paint;
void main(){
  #ifdef SHIP
    if(pos.y<-.008-.48*waves) discard;
  #else
    if(pos.y<-.008) discard;
  #endif
  #ifdef UPGRADE
    // Complementary cuts keep the original sails above the moving light
    // and the new hull below it, including in the water reflection.
    float seam=reveal.x+.055*sin(4.*pos.x+3.*pos.z-tm*5.);
    if(seam*reveal.y<0.)discard;
  #endif
  vec3 N=normalize(cross(dFdx(pos),dFdy(pos)));
  // A continuous, world-anchored plaster, grass and slate grain. Mipmapped
  // noise preserves the relief in close-up without scintillation on the map.
  vec2 stoneUV=vec2(pos.x+.39*pos.z,pos.y+.63*pos.z-.11*pos.x);
  vec4 moss=texture2D(grain,stoneUV*.132);
  vec4 mineral=texture2D(grain,vec2(stoneUV.y,stoneUV.x)*.83);
  float plant=smoothstep(.018,.092,paint.g-max(paint.r*.82,paint.b));
  float weather=(moss.r-.5)*.34+(moss.g-.5)*.21+(mineral.b-.5)*.30;
  vec3 V=normalize(vec3(viewMatrix[0][2],viewMatrix[1][2],viewMatrix[2][2]));
  vec3 L=normalize(vec3(-.83,1.,.48));
  float sun=shadow(pos+.024*N);
  float up=N.y*.5+.5;
  float heightMask=smoothstep(.02,.64,pos.y);
  vec3 base=paint.rgb*(1.+weather*(.73+.67*plant));
  #if !defined(SHIP) && !defined(CASCADE)
    // Leave vertical walls, glazed windows and the waterline exposed.
    if(cover>0.){
      float slope=N.y+.35*(moss.r-.5)+.18*(mineral.b-.5);
      float settled=smoothstep(.17,.78,slope)*smoothstep(.02,.28,pos.y);
      float snow=settled*(1.-step(.96,paint.a))*smoothstep(.0,.84,cover+.48*(moss.g-.5));
      base=mix(base,vec3(.84,.93,1.)*(.92+.12*mineral.r),snow);
      plant*=1.-snow;
    }
  #endif
  vec3 jitter=vec3(mineral.rg,moss.b)-.5;
  N=normalize(N+jitter*(.21+.38*plant));
  float d=max(dot(L,N),0.);
  float edge=pow(1.-clamp(dot(V,N),0.,1.),3.);
  float sheen=pow(max(dot(N,normalize(V+L)),0.),26.);
  vec3 ambience=sky(vec3(.39,.545,.72),vec3(.575,.402,.535),vec3(.205,.305,.52));
  vec3 glow=sky(vec3(1.,.86,.61),vec3(1.25,.648,.226),vec3(.16,.30,.46));
  glow*=1.-.54*cloud;
  ambience=mix(ambience,ambience.bgr*vec3(.81,.98,1.3),cloud*.29);
  vec3 bounced=ambience*mix(.69,1.11,up);
  bounced+=vec3(.112,.084,.049)*(1.-up)+vec3(.005,.134,.15)*(1.-heightMask);
  vec3 color=base*sqrt(bounced*bounced+glow*glow*(d*sun));
  color+=vec3(.23,.27,.15)*plant*sun*(.3+edge)*max(paint.g-.17,0.);
  color+=glow*(sheen*.078+edge*.044)*sun;
  color*=mix(.75,1.,heightMask);
  float lights=smoothstep(.47,1.95,mood);
  #ifdef CHANNEL
    lights*=harbour.x;
  #else
    color+=vec3(.34,.197,.078)*lights*beam(pos);
  #endif
  vec3 glass=mix(vec3(.67,.83,.93),vec3(1.,.97,.75),smoothstep(.32,.82,moss.r));
  // A constant alpha of 1 identifies a light source. Other values store its
  // baked falloff on neighbouring walls, roof overhangs and ground.
  float pane=step(.96,paint.a);
  color+=lights*paint.a*vec3(.56,.267,.076)*(.51+base);
  color=mix(color,mix(color*glass,vec3(1.,.705+.156*moss.r,.24+.194*moss.g),lights),pane);
  #ifdef CHANNEL
    vec3 lens=mix(vec3(.148,.215,.235),vec3(1.3,1.03,.48),min(1.,harbour.x*1.56));
    color=mix(color,lens,harbour.y);
  #endif
  #ifdef CASCADE
    float flow=pos.z-pos.y;
    vec4 stream=texture2D(grain,vec2(pos.x*.84,flow*.085-tm*.206));
    vec4 ripples=texture2D(grain,vec2(pos.x*.27+.036*stream.g,flow*.244-tm*.33));
    float streak=smoothstep(.47,.78,stream.g+.41*(ripples.r-.5));
    float pool=smoothstep(.46,.86,paint.r);
    color=mix(color,sky(vec3(.235,.821,.849),vec3(.238,.609,.665),vec3(.025,.384,.535)),.35);
    color+=sky(vec3(.049,.093,.142),vec3(.117,.126,.126),vec3(.01,.075,.134))*ripples.b;
    color=mix(color,sky(vec3(.913,1.,.977),vec3(1.,.877,.747),vec3(.52,.79,.98)),clamp(.47*pool+.69*streak,0.,1.));
  #endif
  // Film-like shoulder for white walls; keep a cool tint in deep shadows.
  color=vec3(.027,.049,.071)+color*1.08;
  color=(color*(1.15+.43*color))/(1.17+.74*color*color);
  #ifdef UPGRADE
    float band=1.-smoothstep(.015,.29,abs(seam));
    color+=vec3(.10,.66,.78)*(.43*edge+.18+band)*reveal.z;
    color=mix(color,vec3(1.,1.,.92),band*band*min(1.,reveal.z*2.));
  #endif
  #ifdef ARRIVING
    gl_FragColor=vec4(color,opacity);
  #else
    gl_FragColor=vec4(color,1.);
  #endif
}`
const seaFrag=common+`
varying vec3 surface;
uniform float rain;
uniform sampler2D shore,mirror,wakes;
uniform bool disturbed;
uniform vec3 highlight;
uniform vec2 resolution;
uniform float mirrorZoom;
uniform vec2 shoreWidth;
// A pair of expanding capillary rings per impact. Jitter the position
// again each cycle and fade the rings before they reach the cell edge.
vec2 impact(vec2 p,float pixel){
  vec2 q=p*2.1;
  vec2 id=floor(q);
  vec3 seed=fract(vec3(id.xyx)*vec3(.1031,.1030,.0973));
  seed+=dot(seed,seed.yzx+33.33);
  seed=fract((seed.xxy+seed.yzz)*seed.zyx);
  float cycle=tm*(.86+.63*seed.z)+seed.x;
  float age=fract(cycle);
  vec2 centre=.21+.58*fract(seed.yz+floor(cycle)*vec2(.618,.382));
  vec2 delta=fract(q)-centre;
  float radius=length(delta);
  float phase=radius-.35*age;
  float fade=(1.-smoothstep(.13,.7,age))*(1.-smoothstep(.15,.21,radius));
  float width=.021+min(.05,pixel);
  float front=exp(-pow(abs(phase)/width,2.));
  float back=exp(-pow(abs(phase+.061)/width,2.));
  return delta/max(radius,.01)*(front-.58*back)*fade;
}
void main(){
  vec2 p=pos.xz,uv=gl_FragCoord.xy/resolution;
  float t=tm*.032;
  vec4 swell=texture2D(grain,p*.034+vec2(.15,-.35)*t);
  vec4 wave=texture2D(grain,p*vec2(.084,.212)+vec2(-.35,.64)*t+.018*swell.gb);
  vec4 small=texture2D(grain,p*vec2(.166,.423)+vec2(-.1,-1.16)*t+.024*wave.rg);
  vec2 coast=vec2(texture2D(shore,p/shoreWidth.x+.5).r,
                  texture2D(shore,p/shoreWidth.y+.5).g)*11.59-1.2;
  float d=min(coast.x,coast.y);
  // Reefs drop steeply into deep water. Leave the pale lagoon colour
  // for sandy bays instead of putting a bright halo around every rock.
  float shelf=(1.-smoothstep(.35,4.7,coast.y)) * smoothstep(.0,1.6,coast.x-coast.y);
  d+=.112*(wave.g+small.b-1.)+.26*(swell.r-.5);
  float shoal=1.-smoothstep(-.8,4.9,d+.98*(swell.g-.47));
  float beach=(1.-smoothstep(-.34,1.34,d))*(1.-.67*shelf);
  shoal*=1.-.49*shelf;
  float ray=smoothstep(.32,1.,uv.y);
  vec3 deep=sky(vec3(.018,.232,.405),vec3(.101,.255,.426),vec3(.024,.071,.18));
  vec3 mid=sky(vec3(.022,.594,.682),vec3(.125,.522,.602),vec3(.042,.219,.361));
  vec3 clear=sky(vec3(.394,.907,.818),vec3(.41,.819,.75),vec3(.083,.434,.464));
  vec3 col=mix(deep,mid,clamp(.08+.26*swell.r+.18*ray+.62*shoal,0.,1.));
  col=mix(col,clear,.86*beach+.28*shoal);
  col*=.815+.199*swell.g+.11*wave.r+.075*small.r;
  float sun=shadow(pos);
  float lightLine=exp(-pow(abs(uv.x-mix(.68,.27,sunrise)+.16*(wave.r-.5))*5.,2.))*ray;
  float caustic=small.a*wave.a+wave.a*.25;
  col+=vec3(.23,.23,.116)*caustic*shoal;
  col+=sky(vec3(.124,.195,.246),vec3(.57,.25,.11),vec3(.046,.14,.24))*ray;
  col+=sky(vec3(.17,.21,.159),vec3(.49,.29,.059),vec3(.078,.177,.289))*lightLine;
  vec2 distortion=vec2(wave.b-.5,small.g+wave.r-1.)*vec2(.029,.049);
  float crest=0., glint=0., fresnel=0.;
  if(waves>0.){
    float pixel=length(fwidth(p));
    vec2 windUV=vec2(.91*p.x-.41*p.y,.41*p.x+.91*p.y);
    vec2 grainUV=windUV*vec2(.16,.36)-tm*vec2(.008,.13)+.045*swell.gb+.014*wave.gb;
    vec2 capillary=texture2D(grain,grainUV).gb-.5;
    vec2 rough=.24*(wave.gb-.5)+.18*(small.rg-.5)+.15*capillary;
    if(rain>0. && pixel<.05){
      vec2 ring=impact(p,pixel)*rain*(1.-smoothstep(.012,.05,pixel));
      rough+=ring*.43;
      col+=vec3(.16,.22,.25)*length(ring);
    }
    vec2 slope=surface.yz+rough*waves;
    vec3 normal=normalize(vec3(-slope.x,1.,-slope.y));
    vec3 eye=vec3(viewMatrix[0][2],viewMatrix[1][2],viewMatrix[2][2]);
    vec3 reflected=reflect(-eye,normal);
    fresnel=pow(1.-clamp(dot(eye,normal),0.,1.),3.);
    float sunDot=max(0.,dot(reflected,normalize(vec3(-.83,1.,.48))));
    glint=pow(sunDot,96.)*(1.-.7*cloud);
    vec2 tilt=(mat3(viewMatrix)*vec3(slope.x,0.,slope.y)).xy;
    distortion+=clamp(.085*tilt,vec2(-.024),vec2(.024));
    float facing=dot(normal,vec3(-.77,0.,.64));
    col*=1.+facing*1.14+surface.x*.64-.18*waves;
    vec3 haze=sky(vec3(.52,.70,.79),vec3(.64,.45,.43),vec3(.14,.27,.42));
    col=mix(col,haze,waves*min(.74,.025+1.06*fresnel));
    // Only concentrated peaks overturn. The steeper face goes white
    // first and the aerated water disperses behind it.
    float peak=surface.x+.38*length(surface.yz)+waves*(.29*(wave.r-.5)+.13*(small.g-.5));
    crest=smoothstep(.165,.31,peak)*smoothstep(.02,.18,surface.x+.06);
  }
  vec4 trail=vec4(0.);
  if(disturbed){
    trail=texture2D(wakes,uv);
    float height=trail.r-trail.g;
    vec2 slope=vec2(dFdx(height),dFdy(height));
    distortion+=.093*slope+trail.a*vec2(small.b-.5,wave.g-.5)*.051;
  }
  // The reflection camera looks up from below the sea. Its extra margin
  // gives ripples real pixels to sample even at the edges of the viewport.
  vec2 mirrorUV=(uv+distortion-.5)*vec2(mirrorZoom,-mirrorZoom)+.5;
  vec4 ref=texture2D(mirror,mirrorUV);
  // The mirror is cleared to transparent black. Blended ships already
  // contribute premultiplied colour, so apply their opacity just once.
  float reflectivity=.49+waves*(.31*fresnel-.09);
  col=col*(1.-ref.a*reflectivity)+ref.rgb*reflectivity;
  col*=1.-cloud*vec3(.16,.13,.075);
  col*=.765+.235*sun;
  col+=vec3(.59,.39,.16)*beam(pos)*smoothstep(.68,1.78,mood);
  float flash=smoothstep(.718,.818,.51*wave.g+.38*small.b+.11*swell.b+.085*lightLine);
  col+=sky(vec3(.54,.73,.81),vec3(1.,.822,.541),vec3(.29,.51,.718))*((.63+lightLine)*flash*(1.-.76*waves)+glint);
  float surge=sin(tm*1.69+swell.g*7.+waves*(.42*p.x+.65*p.y+2.8*swell.r));
  float wash=d-(.099+.31*waves)*surge-.21*(wave.r-.5);
  float rim=1.-smoothstep(.048,.174,abs(wash-.058));
  float curls=1.-smoothstep(.01,.12,abs(wash-.57-.16*sin(tm*1.92+p.x*.9+p.y*.8)));
  float foam=clamp(rim*(.47+.74*small.r)+curls*max(0.,wave.g-.37)+.46*caustic*beach,0.,1.);
  if(disturbed){
    vec2 bubbles=texture2D(grain,p*.51+small.rg*.16+vec2(-.045,.061)*tm).ra;
    float froth=smoothstep(.32,.7,.4*small.b+.28*wave.r+.32*bubbles.x);
    col*=1.-.34*trail.g;
    col+=sky(vec3(.17,.32,.34),vec3(.29,.25,.25),vec3(.065,.17,.25))*trail.r;
    foam+=trail.b*(.11+.89*froth+.4*bubbles.y)+.38*trail.a*froth*small.a;
  }
  float lace=texture2D(grain,p*.229+vec2(.27,-.71)*t+.042*wave.rg).g;
  float breaker=abs(d-.42+.38*sin(tm*1.3+p.y*.67+swell.g*5.)-.26*wave.g);
  foam+=.36*(1.-smoothstep(.08,.31,breaker))*smoothstep(.36,.74,lace+.078*wave.a);
  if(waves>0.){
    vec4 bubbles=texture2D(grain,p*.53-vec2(.031,.069)*tm+.17*wave.rg);
    float froth=smoothstep(.29,.72,.53*lace+.27*small.g+.2*bubbles.b);
    foam+=waves*crest*(.09+.84*froth+.32*bubbles.a);
    float surf=1.-smoothstep(.08,.52,abs(wash-.48-.3*swell.g));
    foam+=waves*surf*froth*(.55+.38*surge);
  }
  foam=clamp(foam,0.,1.);
  col=mix(col,sky(vec3(.895,1.,.983),vec3(.97,.899,.74),vec3(.311,.651,.756)),foam);
  // Use the actual signed coast distance, so the light follows every inlet.
  if(highlight.z>0. && distance(p,highlight.xy)<4.72){
    float reach=.23+highlight.z*1.28;
    float halo=(1.-smoothstep(.05,reach,d))*smoothstep(-.24,.07,d);
    float line=1.-smoothstep(.024,.178,abs(d-.24));
    float swellLight=.86+.14*sin(2.4*tm+wave.r*2.);
    col+=highlight.z*swellLight*(halo*vec3(.12,.368,.306)+line*vec3(.32,.38,.27));
  }
  gl_FragColor=vec4(col,1.);
}`
function mapTexture(data, size, format = T.RedFormat) {
  const tex = new T.DataTexture(data, size, size, format)
  tex.magFilter = tex.minFilter = T.LinearFilter
  if (format === T.RGBAFormat) {
    tex.wrapS = tex.wrapT = T.RepeatWrapping
    tex.generateMipmaps = true
    tex.minFilter = T.LinearMipmapLinearFilter
  }
  tex.needsUpdate = true
  return tex
}

// The beach and reef layers use different world scales in the same 4 MiB
// texture. Extending the horizon must not downsample the island coastlines.
function shorelineMap(sites, reefs, tiles, previous) {
  let radius = 24
  for (const {x, z} of sites) radius = Math.max(radius, Math.abs(x) + 9, Math.abs(z) + 9)
  let reach = radius
  for (const {x, z, r} of reefs) reach = Math.max(reach, Math.max(Math.abs(x), Math.abs(z)) + r + 4)
  const reefWidth = 2 * Math.ceil(reach)
  const size = Math.min(1448, reefWidth * 16)
  const width = Math.max(size / 16, 2 * Math.ceil(radius))
  const step = 16 * width / size
  if (previous?.image.width !== size) {
    previous?.dispose()
    previous = mapTexture(new Uint8Array(2 * size * size), size, T.RGFormat)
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
        const index = (dest+i)*2
        pixels[index] = Math.min(pixels[index], sample)
      }
    }
  }
  // Write a narrow shelf around each individual boulder. The same wave
  // shader that breaks along island beaches now also foams on the rocks.
  const density = size/reefWidth
  for (const {x,z,r} of reefFootprints(reefs)) {
    const cx = size/2+x*density-.5, cz = size/2+z*density-.5
    const reach = (r+3.4)*density
    for (let j=Math.ceil(cz-reach); j<=cz+reach; j++) {
      for (let i=Math.ceil(cx-reach); i<=cx+reach; i++) {
        const distance = Math.sqrt((i-cx)**2+(j-cz)**2)/density-r
        const shelf = Math.max(0,Math.round(22*(1.2+distance*(1.95+Math.max(0,distance)*.5))))
        const index = 2*(j*size+i)+1
        if (shelf<pixels[index]) pixels[index]=shelf
      }
    }
  }
  previous.needsUpdate = true
  return {texture: previous, width: new T.Vector2(width, reefWidth)}
}

export async function makeRenderer(canvas) {
  const [models, terrain] = await Promise.all([loadModels(), unzip(sea)])
  const gfx = new T.WebGLRenderer({canvas, alpha: false, antialias: true, powerPreference: 'high-performance'})
  gfx.setClearColor(0x000000, 0)
  const scene = new T.Scene(), camera = new T.OrthographicCamera()
  const lights = new T.OrthographicCamera()
  const depth = new T.WebGLRenderTarget(2048, 2048, {depthTexture: new T.DepthTexture(2048, 2048)})
  depth.depthTexture.compareFunction = T.LessEqualCompare
  depth.depthTexture.magFilter = depth.depthTexture.minFilter = T.LinearFilter
  const mirror = waterReflection()
  camera.layers.enable(1)
  let offset = 0
  const tiles = [576, 288, 288, 288, 288].map(n => {
    const tex = mapTexture(new Uint8Array(terrain, offset, n*n), n)
    offset += n*n
    return tex
  })
  const swell = swellField()
  const params = {
    grid: new T.Vector4(), gridStep: new T.Vector2(), spectrum: swell.spectrum, rain: 0,
    tm: 0, mood: 0, sunrise: 0, cloud: 0, cover: 0, waves: 0,
    highlight: new T.Vector3(), detail:1,
    shades: depth.depthTexture, mirror: mirror.texture,
    resolution: new T.Vector2(), beacon: new T.Vector3(...lamp), mirrorZoom: mirror.zoom,
    light: new T.Matrix4(), shore: tiles[0], shoreWidth: new T.Vector2(36,36),
    grain: mapTexture(new Uint8Array(terrain, offset), 256, T.RGBAFormat)
  }
  const uniforms = Object.fromEntries(Object.entries(params).map(([k, value]) => [k, {value}]))
  const wakes = wakeField(uniforms)
  uniforms.wakes = {value:wakes.texture}
  uniforms.disturbed = {value:false}
  function shader(vertexShader, fragmentShader, defines = {}) {
    return new T.ShaderMaterial({vertexShader, fragmentShader, uniforms, side: T.DoubleSide, defines})
  }
  const pigment = shader(landVert, landFrag)
  const channel = shader(landVert, landFrag, {CHANNEL:1})
  const life = channelLife(uniforms)
  const courses = sailingCourses(uniforms.tm)
  const upgrades = upgradeLights()
  const painted = shader(landVert, landFrag, {SHIP:1})
  const upgrading = shader(landVert, landFrag, {SHIP:1, UPGRADE:1})
  const home = new T.Group(), coves = new T.Group()
  const rotor = new T.Mesh(models.Rotor, pigment)
  rotor.position.set(4.765, 4.6, -.325)
  rotor.rotation.order = 'YXZ'
  rotor.rotation.y = -.11
  home.add(new T.Mesh(models.Port, pigment), rotor,
    new T.Mesh(models.Falls, shader(landVert, landFrag, {CASCADE: 1})))
  const rocks = new T.Mesh(new T.BufferGeometry(), pigment)
  const flat = new T.PlaneGeometry(1,1)
  const grids = [new T.PlaneGeometry(1,1,176,128), new T.PlaneGeometry(1,1,96,72)]
  const ocean = new T.Mesh(flat, shader(swellVertex, seaFrag))
  ocean.layers.set(1)
  life.mesh.layers.set(1)
  ocean.frustumCulled = false
  ocean.renderOrder = 3
  // Draw only the nearest surface of a translucent vessel. Without this
  // depth pass, overlapping sails, planks and rigging look opaque too soon.
  const hullDepth = shader(landVert, `uniform float waves; varying vec3 pos; void main(){
    if(pos.y<-.008-.48*waves) discard;
    gl_FragColor=vec4(0.);
  }`)
  hullDepth.setValues({transparent:true, colorWrite:false, forceSinglePass:true})
  const arriving = shader(landVert, landFrag, {SHIP:1, ARRIVING:1})
  arriving.setValues({transparent:true, depthWrite:false, forceSinglePass:true})
  // Only the contact shadow follows the hull. Wakes stay in the water.
  const shadow = new T.ShaderMaterial({
    vertexShader: `varying vec2 st; varying float strength; void main(){
      strength=instanceColor.r;
      st=uv*2.-1.;
      gl_Position=projectionMatrix*modelViewMatrix*instanceMatrix*vec4(position,1.);
    }`,
    fragmentShader: `varying vec2 st; varying float strength; void main(){
      float shade=.54*strength*max(0.,1.-dot(st,st));
      gl_FragColor=vec4(.008,.077,.143,shade);
    }`,
    transparent: true, depthWrite: false, side: T.DoubleSide, forceSinglePass: true
  })
  const ships = new T.Group(), plane = new T.PlaneGeometry(3.59, 1.64)
  scene.add(home, coves, rocks, ocean, ships, life.mesh, courses.mesh, upgrades.mesh)
  // Parked ships still share one draw per level. The two extra passes are
  // used only for levels with active arrivals, never per individual ship.
  const fleet = new Set(), ink = new T.Color()
  const batches = new Map([painted,shadow,hullDepth,arriving,upgrading].map(m=>[m,new Map()]))
  function vessel(level) {
    const mesh = new T.Mesh(models['Ship'+level], painted), base = new T.Mesh(plane, shadow)
    base.rotation.x = -PI/2
    const ship = {mesh, base, opacity:1}
    fleet.add(ship)
    return ship
  }
  function removeVessel(ship) {
    fleet.delete(ship)
  }
  function append({geometry,matrix}, material, red, green=0, blue=0) {
    const group = batches.get(material)
    let batch = group.get(geometry)
    if (!batch || batch.instanceMatrix.count < fleet.size) {
      if (batch) {
        ships.remove(batch)
        batch.dispose()
      }
      const capacity = Math.max(8, 2 ** Math.ceil(Math.log2(fleet.size)))
      batch = new T.InstancedMesh(geometry, material, capacity)
      if (material === shadow) batch.layers.set(1)
      if (material === hullDepth) batch.renderOrder = 1
      if (material === arriving) batch.renderOrder = 2
      batch.instanceMatrix.setUsage(T.DynamicDrawUsage)
      batch.frustumCulled = false
      batch.count = 0
      group.set(geometry, batch)
      ships.add(batch)
    }
    if (red !== undefined) batch.setColorAt(batch.count, ink.setRGB(red,green,blue))
    batch.setMatrixAt(batch.count++, matrix)
  }
  const underway = [], changing = []
  function updateFleet() {
    underway.length = changing.length = 0
    for (const batch of ships.children) batch.count = 0
    for (const ship of fleet) {
      const {mesh,base,opacity,color=-1} = ship
      if (!mesh.visible || opacity<=0) continue
      if (ship.course) underway.push(ship)
      if (ship.wake) wakes.record(ship,uniforms.tm.value)
      mesh.updateMatrix()
      if (opacity<1) {
        append(mesh,hullDepth)
        append(mesh,arriving,color,opacity)
      } else if (ship.upgrade) {
        const {to,cut,glow} = ship.upgrade
        append(mesh,upgrading,color,cut,1+glow)
        append({geometry:models['Ship'+to],matrix:mesh.matrix},upgrading,color,cut,-1-glow)
        changing.push(ship)
      } else append(mesh,painted,color)
      if (base.visible) {
        base.updateMatrix()
        append(base,shadow,opacity)
      }
    }
    courses.update(underway,2*camera.top/h)
    upgrades.update(changing)
    for (const batch of ships.children) {
      batch.visible = batch.count > 0
      if (!batch.visible) continue
      batch.instanceMatrix.needsUpdate = true
      if (batch.instanceColor) batch.instanceColor.needsUpdate = true
    }
  }

  let sites = [], lastReefs, shore, wreck, islandRadius, nearWreck = false
  const depthOnly = new T.MeshBasicMaterial({side: T.DoubleSide})
  // Reuse the shadow map for the wreck close-up, without reducing the
  // resolution over the harbour or baking again as the camera orbits.
  function bakeShadows() {
    const radius = nearWreck ? 12 : islandRadius
    const centre = nearWreck ? new T.Vector3(wreck.x,0,wreck.z) : new T.Vector3()
    lights.top = lights.right = radius
    lights.bottom = lights.left = -radius
    lights.near = 1
    lights.far = 2 * radius + 60
    lights.position.set(-41.5, 50, 24).setLength(radius + 35).add(centre)
    lights.lookAt(centre)
    lights.updateProjectionMatrix()
    lights.updateMatrixWorld()
    params.light.multiplyMatrices(lights.projectionMatrix, lights.matrixWorldInverse)
    ships.visible = false
    scene.overrideMaterial = depthOnly
    gfx.setRenderTarget(depth)
    gfx.render(scene, lights)
    gfx.setRenderTarget(null)
    scene.overrideMaterial = null
    ships.visible = true
  }
  // Occupancy updates touch only the instance colours and effect buffers.
  // Topology changes also need new coastline and shadow maps.
  function occupancy(next) {
    const ink = new T.Color()
    for(let i=1;i<sites.length;i++){
      const site=sites[i], count=next[i].count || 0
      if(site.count===count)continue
      site.count=count
      site.power=count ? Math.min(1,.61+.13*Math.log2(count)) : 0
      site.batch.setColorAt(site.slot,ink.setRGB(site.power,0,0))
      site.batch.instanceColor.needsUpdate=true
    }
    life.populate(sites)
  }
  const noReefs = []
  function layout(next, reefs = noReefs) {
    // New rosters and upgraded ships can change reflections without moving
    // the camera or changing the number of people on any island.
    mirror.invalidate()
    if (lastReefs === reefs && next.length === sites.length && next.every(({x, z, theme}, i) =>
      x === sites[i].x && z === sites[i].z && theme === sites[i].theme)) {
      if(next.some((s,i)=>i && sites[i].count!==(s.count||0)))occupancy(next)
      return
    }
    sites = next.map(({x, z, theme}) => ({x, z, theme}))
    if (lastReefs !== reefs) {
      rocks.geometry.dispose()
      rocks.geometry = reefGeometry(reefs)
      rocks.visible = reefs.length > 0
      lastReefs = reefs
    }
    shore = shorelineMap(sites, reefs, tiles, shore?.texture)
    uniforms.shore.value = shore.texture
    uniforms.shoreWidth.value = shore.width
    // One instanced draw per island theme, even for servers with many channels.
    for (const child of coves.children) child.dispose()
    coves.clear()
    let radius = 25
    for (const {x,z,r,distant} of reefs) if (!distant) radius = Math.max(radius, Math.hypot(x,z)+r)
    const matrix = new T.Matrix4()
    for (let theme = 0; theme < 4; theme++) {
      const group = sites.filter(s => s.theme === theme)
      if (!group.length) continue
      const batch = new T.InstancedMesh(models['Cove'+theme], channel, group.length)
      group.forEach(({x, z}, i) => {
        group[i].batch=batch
        group[i].slot=i
        batch.setMatrixAt(i, matrix.makeTranslation(x, 0, z))
        radius = Math.max(radius, Math.hypot(x, z) + 6)
      })
      coves.add(batch)
    }
    islandRadius = radius
    wreck = reefs.find(reef=>reef.wreck)
    nearWreck = false
    bakeShadows()
    occupancy(next)
  }

  let w = 1, h = 1
  function size(width, height, ratio) {
    w = width
    h = height
    gfx.setSize(Math.round(w * ratio), Math.round(h * ratio), false)
    params.resolution.set(canvas.width, canvas.height)
    mirror.invalidate()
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

  function setWeather({cloud,cover,waves,rain},t=0) {
    if (cloud!==uniforms.cloud.value || cover!==uniforms.cover.value) mirror.invalidate()
    if (waves) swell.advance(t)
    uniforms.cloud.value = cloud
    uniforms.cover.value = cover
    uniforms.waves.value = waves
    uniforms.rain.value = rain
  }

  function surfaceAt(x,z) {
    return swell.sample(x,z,uniforms.waves.value*exposureAt(shore,x,z))
  }

  function draw(t, c, mood, morning, low, hover = -1, amount = 0) {
    const atWreck = !!wreck && Math.hypot(c.x-wreck.x,c.z-wreck.z)<8
    if (atWreck !== nearWreck) {
      nearWreck = atWreck
      bakeShadows()
      mirror.invalidate()
    }
    const lit = hover>0 ? sites[hover] : null
    params.highlight.set(lit?.x||0,lit?.z||0,lit?amount:0)
    uniforms.detail.value=Math.min(1,Math.max(0,(h/c.span-4)/9))
    uniforms.tm.value = t
    uniforms.mood.value = mood
    uniforms.sunrise.value = morning
    rotor.rotation.z = t * .42 + .32
    pose(c)
    const offset = c.y/Math.tan(c.pitch)
    params.grid.set(c.x-sin(c.yaw)*offset, c.z-cos(c.yaw)*offset,
      2*camera.right+.2, c.span/sin(c.pitch)+4)
    ocean.geometry = uniforms.waves.value ? grids[low ? 1 : 0] : flat
    const {widthSegments,heightSegments}=ocean.geometry.parameters
    params.gridStep.set(params.grid.z/widthSegments,params.grid.w/heightSegments)
    updateFleet()

    uniforms.disturbed.value = wakes.render(gfx,camera,low)
    mirror.render(gfx, scene, camera, t, mood, low)
    gfx.render(scene, camera)
  }

  return {gfx, models, project, draw, size, layout, vessel, removeVessel, setWeather, surfaceAt, lamp}
}
