import * as T from 'three'
import {wreckGeometry, wreckShoals} from './wreck.js'

const {sin, cos, PI} = Math
const tau = 2 * PI
const basalt = [[142,139,136], [148,140,130], [134,137,143], [153,144,136]]

// Keep each outcrop independent of the number and order of islands.
function random(seed) {
  let state = seed | 0
  return (lo=0, hi=1) => {
    state = (Math.imul(1664525, state) + 1013904223) | 0
    return lo + (hi-lo) * (state >>> 0) / 4294967296
  }
}

// One broken sea stack, a lower shoulder on its lee side, and scattered skerries.
// Both the coast-distance texture and the visible rocks use this same placement.
function* stones(reefs) {
  for (const reef of reefs) {
    // Two small outcrops cradle the broken hull. They share its orientation.
    if (reef.wreck) {
      yield* stones(wreckShoals(reef).rocks)
      continue
    }
    const {x,z,r,seed} = reef
    const roll = random(Math.imul(seed, 2654435761))
    const axis = roll(0,tau)
    const colour = basalt[Math.floor(roll(0,basalt.length))]
    const height = roll(.51,1.01)
    function rock(angle, distance, width, rise) {
      return {
        x:x+r*distance*cos(angle), z:z+r*distance*sin(angle),
        radius:r*width, height:r*rise, colour, axis,
        detail:width>.22, seed:Math.floor(roll(0,2147483647))
      }
    }
    yield rock(axis+PI,roll(.09,.21),roll(.395,.485),height)
    yield rock(axis+roll(-.32,.32),roll(.33,.49),roll(.25,.36),height*roll(.38,.74))
    const chips = Math.floor(roll(1,6))
    const start = roll(0,tau)
    for (let i=0;i<chips;i++) {
      const angle = start+tau*(i+roll(-.16,.16))/chips
      const width = roll(.095,.228)
      yield rock(angle,roll(.61,.97-width),width,width*roll(.61,1.45))
    }
  }
}

export function reefFootprints(reefs) {
  const footprints = Array.from(stones(reefs), ({x,z,radius}) => ({x,z,r:radius*.84}))
  for (const reef of reefs) if (reef.wreck) footprints.push(...wreckShoals(reef).hull)
  return footprints
}

export function reefGeometry(reefs) {
  const xyz=[], rgba=[]
  function face(a,b,c,colour,shade=1) {
    xyz.push(...a,...b,...c)
    const [red,green,blue] = colour.map(v=>Math.min(255,Math.round(v*shade)))
    for(let i=0;i<3;i++) rgba.push(red,green,blue,colour[3]||0)
  }

  for (const reef of reefs) if (reef.wreck) wreckGeometry(reef,face)
  for (const {x,z,radius,height,colour,axis,seed,detail} of stones(reefs)) {
    const roll = random(seed)
    const n = detail ? 8 : 5
    const start = roll(0,tau)
    const tint = roll(.91,1.1)
    const lean = roll(-.21,.25)
    const slope = roll(-.165,.165)
    const moss = detail && roll()<.47
    // An inset between two close ridges cuts a deep vertical fracture in the cliff.
    const rim=[]
    function column(angle,width) {
      rim.push({u:cos(angle)*width, v:sin(angle)*width,
        rise:roll(-.064,.064), light:roll(.91,1.065)})
    }
    for(let i=0;i<n;i++) {
      const angle = start+tau*(i+roll(-.12,.12))/n
      if(detail && i===0) {
        column(angle-.105,.95)
        column(angle,.61)
        column(angle+.093,.92)
      } else column(angle,roll(.81,1))
    }
    // The tidal band stays close to sea level even on the tallest stacks.
    const tide = Math.min(.22,.094/height)
    const seam = roll(.39,.59)
    const layers = [
      [-.32,.94,.45], [0,1,.59], [tide,.96,.72],
      ...(detail ? [[seam,.81,.95], [seam+.035,.76,.66], [seam+.086,.875,1.02]] : []),
      [.83,.72,1.04], [1,roll(.39,.59),1.16]
    ]
    const point = (u,y,v) => [x+radius*(u*cos(axis)-v*sin(axis)), y*height,
      z+radius*(u*sin(axis)+v*cos(axis))]
    const lichen = [144,161,81]
    let lower
    for(const [level,width,light] of layers) {
      const upper = rim.map(({u,v,rise}) => {
        const w = width*roll(.96,1)
        const lift = Math.min(1.18,level*(1+rise+slope*u+.053*v))
        return point(u*w+Math.max(0,level)*lean,lift,.873*v*w)
      })
      if(lower)for(let i=0;i<rim.length;i++) {
        const j=(i+1)%rim.length
        const value = tint*light*rim[i].light
        face(lower[i],upper[i],upper[j],colour,value)
        face(lower[i],upper[j],lower[j],colour,value*roll(.945,1.025))
      }
      lower = upper
    }
    const summit = point(lean,1.035,0)
    for(let i=0;i<rim.length;i++) {
      face(summit,lower[(i+1)%rim.length],lower[i],
        moss && rim[i].v<.44 ? lichen : colour,tint*roll(1.08,1.21))
    }
    if(moss)for(let i=0;i<9;i++) {
      const a = i*2.4
      const u = .13*cos(a), v=.13*sin(a)
      face(point(lean+u*.52+v*.25,.968,v*.52-u*.25),
        point(lean+u*.52-v*.25,.968,v*.52+u*.25),
        point(lean+u+.055,roll(1.075,1.18),v),lichen,roll(.83,1.27))
    }
  }
  const mesh = new T.BufferGeometry()
  mesh.setAttribute('position',new T.Float32BufferAttribute(xyz,3))
  mesh.setAttribute('pigment',new T.Uint8BufferAttribute(rgba,4,true))
  return mesh
}
