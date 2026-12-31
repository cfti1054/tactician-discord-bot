// A directional spectrum in island units. The long swell, crossing sea and
// shorter wind waves travel at different speeds (deep-water dispersion).
// Length, direction from +Z in degrees, amplitude, initial phase.
const modes = [
  [14.7,  28, .067, 1.14], [11.2,   6, .059, 4.71],
  [ 9.6,  49, .048, 2.38], [ 8.1, -21, .041,  .62],
  [ 6.9,  19, .039, 5.92], [ 5.7,  66, .028, 3.15],
  [ 4.8, -38, .021, 2.65], [ 4.1,  32, .023,  .31],
  [ 3.5,   2, .018, 4.26], [2.92,  54, .013, 1.77],
  [2.46, -13, .011, 3.69], [1.91,  23, .008, 5.27]
]
const components = modes.map(([length, degrees, amplitude, phase]) => {
  const k = 2*Math.PI/length, angle = degrees*Math.PI/180
  return {kx:k*Math.sin(angle), kz:k*Math.cos(angle), omega:Math.sqrt(5.4*k), amplitude, phase}
})

export function swellField() {
  // Advance once per frame. Hulls and water vertices read the same phases.
  const spectrum = new Float32Array(4*components.length)
  function advance(t) {
    for (let i=0; i<components.length; i++) {
      const {kx,kz,omega,amplitude,phase} = components[i]
      spectrum[i*4] = kx
      spectrum[i*4+1] = kz
      spectrum[i*4+2] = (phase-t*omega)%(2*Math.PI)
      spectrum[i*4+3] = amplitude
    }
  }
  function sample(x,z,strength) {
    let y=0, dx=0, dz=0
    for (let i=0; i<spectrum.length; i+=4) {
      const phase = x*spectrum[i]+z*spectrum[i+1]+spectrum[i+2]
      const slope = spectrum[i+3]*Math.cos(phase)
      y += spectrum[i+3]*Math.sin(phase)
      dx += slope*spectrum[i]
      dz += slope*spectrum[i+1]
    }
    // Sharpen crests and broaden troughs, retaining a near-zero mean.
    const scale = strength*(1+1.6*y)
    return {height:strength*(y+.8*(y*y-.009)), dx:dx*scale, dz:dz*scale}
  }
  return {spectrum,advance,sample}
}

export const swellVertex = `
uniform vec4 spectrum[${components.length}];
uniform float waves;
uniform sampler2D shore;
uniform vec2 shoreWidth;
uniform vec4 grid;
uniform vec2 gridStep;
varying vec3 pos;
varying vec3 surface;
void main(){
  // Project a fixed vertex budget onto the part of the sea in view.
  vec2 right=vec2(viewMatrix[0][0],viewMatrix[2][0]);
  vec2 forward=vec2(-right.y,right.x);
  vec2 p=grid.xy+right*position.x*grid.z+forward*position.y*grid.w;
  surface=vec3(0.);
  if(waves>0.){
    float d=min(texture2D(shore,p/shoreWidth.x+.5).r,
                texture2D(shore,p/shoreWidth.y+.5).g)*11.59-1.2;
    float strength=waves*smoothstep(-.1,2.7,d);
    for(int i=0;i<${components.length};i++){
      vec4 s=spectrum[i];
      float phase=dot(p,s.xy)+s.z;
      // Suppress waves smaller than the projected grid at distant zooms.
      vec2 stepPhase=abs(vec2(dot(s.xy,right),dot(s.xy,forward)))*gridStep;
      float weight=1.-smoothstep(1.35,3.1,max(stepPhase.x,stepPhase.y));
      surface+=weight*s.w*vec3(sin(phase),cos(phase)*s.xy);
    }
    float y=surface.x;
    surface=strength*vec3(y+.8*(y*y-.009),surface.yz*(1.+1.6*y));
  }
  pos=vec3(p.x,surface.x,p.y);
  gl_Position=projectionMatrix*viewMatrix*vec4(pos,1.);
}`

// Match the GPU shoreline sampler at the centre of the hull. The packed
// island and reef distance fields use different world extents.
export function exposureAt(shore,x,z) {
  const {data,width:n} = shore.texture.image
  function distance(width,channel) {
    const u=Math.max(0,Math.min(n-1,(x/width+.5)*n-.5))
    const v=Math.max(0,Math.min(n-1,(z/width+.5)*n-.5))
    const i=Math.min(n-2,Math.floor(u)), j=Math.min(n-2,Math.floor(v))
    const a=u-i, b=v-j, k=(j*n+i)*2+channel, l=k+2*n
    return ((1-a)*data[k]+a*data[k+2])*(1-b)+((1-a)*data[l]+a*data[l+2])*b
  }
  const d=Math.min(distance(shore.width.x,0),distance(shore.width.y,1))*11.59/255-1.2
  const f=Math.min(1,Math.max(0,(d+.1)/2.8))
  return f*f*(3-2*f)
}
