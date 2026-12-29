const IslandNavigation = (() => {
  'use strict';
  const {PI, cos, sin, hypot, atan2} = Math;
  const turn = 2 * PI;
  const harbours = new WeakMap();
  const charts = new WeakMap();
  const clearance = 1.6;

  // The same chart drives the water, collision envelopes, and berth allocator.
  // Keep the channels' arrival lanes clear out to the tips of their approaches.
  function reefsFor(sites) {
    if (charts.has(sites)) return charts.get(sites);
    // Leave open sea beyond the outermost island as new channels appear.
    // Fixed bearings and staggered distances keep the shoals in loose groups.
    const edge = sites.reduce((d,s)=>Math.max(d,hypot(s.x,s.z)),0);
    const offshore = Math.max(37,edge+21,edge*1.45);
    const reefs = [
      [-2.67, 3, 1.92, 41], [-2.46, 0,  .94, 27],
      [-1.32, 4, 1.26, 16],
      [ -.86, 9, 1.35, 74], [ -.66, 0, 2.02, 61], [-.49, 5, .88, 32],
      [  .79, 2, 1.74, 45], [ 1.02, 5, 1.03, 87],
      [ 2.55, 0, 2.02, 38], [ 2.21, 9, 1.12, 11],
    ].map(([angle,offset,r,seed])=>{
      const d = offshore+offset;
      return {x:d*cos(angle),z:d*sin(angle),r,seed};
    });
    // At a low viewing angle the far edge of the screen is over three
    // times as distant. Break up the open water with staggered skerries.
    const scale = offshore/37;
    const distant = [
      [-3.08, 76, 2.1], [-2.93,104, 3.7], [-2.82,110, 1.5],
      [-2.67, 83, 3.4], [-2.56, 78, 1.5],
      [-2.36,104, 2.4], [-2.21, 96, 1.4], [-2.11,114, 3.1],
      [-1.86, 75, 2.3], [-1.67, 94, 3.6], [-1.59, 90, 1.4],
      [-1.31, 68, 2.2], [-1.19, 73, 1.3], [-1.06,108, 3.3],
      [ -.78, 81, 2.7], [ -.57,103, 1.5], [ -.48, 99, 3.2],
      [ -.21, 70, 1.9], [  .13,117, 3.4], [  .22,109, 2.1],
      [  .38, 83, 3.1], [  .50, 79, 1.4], [  .84,102, 2.6],
      [ 1.06, 69, 1.2], [ 1.18, 76, 3.3], [ 1.39, 98, 2.3],
      [ 1.72, 86, 2.7], [ 1.83, 80, 1.6], [ 2.05,115, 3.6],
      [ 2.22, 70, 2.2], [ 2.56, 98, 3.1], [ 2.65,104, 1.5],
      [ 2.87, 76, 2.9],
    ];
    for (const [i,[angle,d,r]] of distant.entries()) {
      reefs.push({x:d*scale*cos(angle),z:d*scale*sin(angle),r,seed:120+i,distant:true});
    }
    reefs.push({x:-30*scale,z:-66*scale,r:5.8,seed:201,distant:true,wreck:true,yaw:-.36});
    charts.set(sites,reefs);
    return reefs;
  }

  // Keep existing berths in place when the next channel appears.
  function sitesFor(count, portrait) {
    const sites = [{x:0, z:0, theme:-1}];
    const [dx, dz] = portrait ? [7.2, 16.6] : [14, 8.5];
    const inner = [[-dx,-dz], [dx,-dz], [-dx,dz], [dx,dz],
      ...(portrait ? [[-18,0], [18,0]] : [[0,-15.5], [0,15.5]])];
    function add(x,z) {
      const site = {x, z, theme:(sites.length - 1) % 4};
      sites.push(site);
      harbours.set(site, {sites, outer:[], radius:5.15, capacity:12});
    }
    for (const [x,z] of inner) {
      if (sites.length > count) return sites;
      add(x,z);
    }
    // Populate opposite quadrants first. Each ring has room for a full
    // harbour around every island, plus a navigable gap between harbours.
    for (let radius = portrait ? 30.5 : 29; sites.length <= count; radius += 12) {
      const capacity = Math.floor(PI * radius / 24) * 4;
      for (let i = 0; i < capacity && sites.length <= count; i++) {
        const quadrant = (portrait ? 1 : 0) + [0,2,1,3][i % 4];
        const angle = quadrant * PI / 2 + Math.floor(i / 4) * turn / capacity;
        add(radius * cos(angle), radius * sin(angle));
      }
    }
    return sites;
  }

  const docks = [
    [-1.69,2.94,-.21], [1.74,2.84,.31], [3.68,.83,1.09], [-3.68,.83,-1.09],
    [2.93,-2.16,-.94], [-2.93,-2.16,.94], [0,-3.56,0],
  ];
  function berth(site,slot) {
    if (slot < docks.length) {
      const [x,z,angle] = docks[slot];
      return [site.x+x, site.z+z, angle];
    }
    // Generate only occupied rows and cache them across animation frames.
    // A busy channel must not place a boat on land or in another harbour.
    const harbour = harbours.get(site);
    const index = slot - docks.length;
    while (index >= harbour.outer.length) {
      const {sites,outer,radius,capacity} = harbour;
      for (let i = 0; i < capacity; i++) {
        const angle = turn * (i + .5) / capacity;
        const x = site.x + radius*cos(angle), z = site.z + radius*sin(angle);
        const occupied = sites.some(s => s !== site && (s.theme < 0
          ? hypot(x/11.5, z/9.3) < 1
          : hypot(x-s.x, z-s.z) < 6.5));
        if (!occupied && !reefsFor(sites).some(s=>hypot(s.x-x,s.z-z)<s.r+clearance)) {
          outer.push([x,z,PI/2-angle]);
        }
      }
      harbour.capacity += 4;
      harbour.radius += 1.55;
    }
    return harbour.outer[index];
  }

  function approach(site,slot,point) {
    // Leave the pier before turning. The first two berths flank its posts.
    if (slot >= docks.length) return [point[0],point[1]];
    if (slot < 2) return [site.x + (slot ? 2.2 : -2.2), site.z + 5.02];
    const x = point[0]-site.x, z = point[1]-site.z;
    const factor = 5.15 / hypot(x,z);
    return [site.x + x*factor, site.z + z*factor];
  }

  function passage(sites,from,departure,to,arrival) {
    if (!from || !to || !sites[from] || !sites[to] || departure < 0 || arrival < 0) return null;
    const start = berth(sites[from],departure), end = berth(sites[to],arrival);
    const a = approach(sites[from],departure,start), b = approach(sites[to],arrival,end);
    const detours = [];
    // Safety ellipses do not overlap in either layout. Intersect the sailing
    // line once per island, replacing each blocked interval by a short arc.
    for (const {x,z,theme,r} of [...sites,...reefsFor(sites)]) {
      const rx = r ? r+clearance : theme < 0 ? 11.5 : 4.6;
      const rz = r ? r+clearance : theme < 0 ? 9.3 : 4.38;
      const ax = (a[0]-x)/rx, az = (a[1]-z)/rz;
      const dx = (b[0]-a[0])/rx, dz = (b[1]-a[1])/rz;
      const d2 = dx*dx + dz*dz;
      if (!d2) return null;
      const mid = -(ax*dx + az*dz)/d2;
      const depth = 1 - (ax+mid*dx)**2 - (az+mid*dz)**2;
      if (depth <= 0) continue;
      const half = Math.sqrt(depth/d2);
      const enter = mid-half, leave = mid+half;
      if (leave <= 0 || enter >= 1) continue;
      if (enter < 0 || leave > 1) return null;
      const angle = t => atan2(az + t*dz, ax + t*dx);
      const first = angle(enter), delta = angle(leave)-first;
      detours.push({enter, x, z, rx, rz, first, arc:atan2(sin(delta), cos(delta))});
    }
    const path = [[start[0], start[1], 0]];
    function add(x,z) {
      const [px,pz,total] = path.at(-1);
      const distance = hypot(x-px, z-pz);
      if (distance > 1e-7) path.push([x,z,total+distance]);
    }
    add(...a);
    for (const {x,z,rx,rz,first,arc} of detours.sort((p,q) => p.enter-q.enter)) {
      const steps = Math.ceil(Math.abs(arc) / (PI / 9));
      for (let i = 0; i <= steps; i++) {
        const angle = first + arc * i / steps;
        add(x + rx*cos(angle), z + rz*sin(angle));
      }
    }
    add(...b);
    add(end[0], end[1]);
    return path;
  }

  return {sitesFor, reefsFor, berth, passage};
})();
