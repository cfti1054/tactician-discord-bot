import * as T from 'three'

// One quad per remaining leg, plus a small beacon at the destination.
// Expand in screen pixels, then put the edges back on the water plane so
// piers, hills and hulls occlude the guide even at a low camera angle.
const vertexShader = `
uniform float pixel;
attribute vec4 ends;
attribute vec4 adjacent;
attribute vec4 stroke;
varying vec2 pen;
varying vec3 style;
vec2 screenDirection(vec2 leg){
  vec2 d=(viewMatrix*vec4(leg.x,0.,leg.y,0.)).xy;
  return d/max(length(d),.00001);
}
void main(){
  vec4 a=viewMatrix*vec4(ends.x,.026,ends.y,1.);
  vec4 b=viewMatrix*vec4(ends.z,.026,ends.w,1.);
  vec4 p=mix(a,b,uv.x);
  bool beacon=stroke.x<0.;
  vec2 offset;
  if(beacon){
    pen=(uv-.5)*32.;
    offset=pen;
  }else{
    // Both quads share the same screen-space miter, even as the map
    // rotates. Limit the extension on very tight, foreshortened turns.
    vec2 leg=screenDirection(ends.zw-ends.xy);
    vec2 other=screenDirection(mix(ends.xy-adjacent.xy,adjacent.zw-ends.zw,uv.x));
    vec2 joint=leg+other;
    pen=vec2(mix(stroke.x,stroke.y,uv.x),(uv.y-.5)*12.);
    offset=vec2(-joint.y,joint.x)*pen.y/max(.25,1.+dot(leg,other));
  }
  p.xy+=offset*pixel;
  p.z-=offset.y*pixel*viewMatrix[1][1]/viewMatrix[1][2];
  gl_Position=projectionMatrix*p;
  style=vec3(stroke.zw,beacon?1.:0.);
}`

const fragmentShader = `
uniform float tm,pixel;
varying vec2 pen;
varying vec3 style;
void main(){
  float own=style.x;
  float alpha;
  if(style.z>.5){
    float r=length(pen),ring=abs(r-7.4-.9*sin(5.*tm));
    alpha=.76*(1.-smoothstep(1.6,2.9,r))
         +.54*(1.-smoothstep(.15,1.45,ring))+.1*exp(-r*r*.025);
  }else{
    // Keep the phase tied to the continuous curve. The gradient ratio
    // converts world length to screen pixels, even with a tilted camera.
    float period=clamp(19.*pixel,.32,3.);
    float across=length(vec2(dFdx(pen.y),dFdy(pen.y)));
    float along=length(vec2(dFdx(pen.x),dFdy(pen.x)));
    float spacing=period*across/max(.00001,along);
    float radius=min(mix(2.15,2.65,own),spacing*.22);
    float phase=fract(pen.x/period-tm*.88)-.5;
    vec2 q=vec2(phase*spacing,pen.y)/max(.01,radius);
    q.x-=.63;

    // A round leading edge and two tangents meeting in a trailing tip.
    float d=(q.x<-.44 ? .898*abs(q.y)-.44*q.x : length(q))-1.;
    float aa=clamp(across*.6,.4,.9)/max(.01,radius);
    float drop=1.-smoothstep(-aa,aa,d);
    float rim=smoothstep(-.55,-.06,d);
    vec2 light=q-vec2(.32,.4);
    float glint=exp(-8.*dot(light,light));
    alpha=drop*(.38+.25*rim+.48*glint)+.08*exp(-3.*d*d);
  }
  gl_FragColor=vec4(vec3(1.),alpha*style.y);
}`

export function sailingCourses(tm) {
  const pixel = {value:1}
  const material = new T.ShaderMaterial({
    vertexShader, fragmentShader, uniforms:{tm,pixel}, transparent:true, depthWrite:false
  })
  const plane = new T.PlaneGeometry(1,1)
  const mesh = new T.Mesh(new T.InstancedBufferGeometry(),material)
  mesh.layers.set(1) // Omit guides from the mirror and shadow map.
  mesh.frustumCulled = mesh.visible = false
  mesh.renderOrder = 3
  let ends, adjacent, stroke

  function update(active, unitsPerPixel) {
    mesh.visible = active.length>0
    if (!mesh.visible) return
    pixel.value = unitsPerPixel
    let needed = 0
    for (const {course} of active) needed += course.path.length
    if (!ends || ends.count<needed) {
      const capacity = Math.max(16, 2**Math.ceil(Math.log2(needed)))
      const buffer = () => new T.InstancedBufferAttribute(new Float32Array(4*capacity),4).setUsage(T.DynamicDrawUsage)
      mesh.geometry.dispose()
      mesh.geometry = new T.InstancedBufferGeometry().copy(plane)
      mesh.geometry.setAttribute('ends', ends=buffer())
      mesh.geometry.setAttribute('adjacent', adjacent=buffer())
      mesh.geometry.setAttribute('stroke', stroke=buffer())
    }
    let count = 0
    for (const {course,own} of active) {
      const {path,from,to,alpha} = course
      const opacity = own ? alpha : alpha*.68
      for (let i=1;i<path.length;i++) {
        const [x,z,start] = path[i-1], [u,v,end] = path[i]
        if (start>=to) break
        if (end<=from) continue
        const lo = Math.max(start,from), hi = Math.min(end,to)
        const a = (lo-start)/(end-start), b = (hi-start)/(end-start)
        ends.setXYZW(count,x+(u-x)*a,z+(v-z)*a,x+(u-x)*b,z+(v-z)*b)
        const before = i>1 && start>from ? path[i-2] : path[i-1]
        const after = i+1<path.length && end<to ? path[i+1] : path[i]
        adjacent.setXYZW(count,before[0],before[1],after[0],after[1])
        stroke.setXYZW(count++,lo,hi,+own,opacity)
      }
      const [x,z,length] = path.at(-1)
      if (to>=length) {
        ends.setXYZW(count,x,z,x,z)
        stroke.setXYZW(count++,-1,-1,+own,opacity)
      }
    }
    mesh.geometry.instanceCount = count
    ends.needsUpdate = adjacent.needsUpdate = stroke.needsUpdate = true
  }
  return {mesh,update}
}
