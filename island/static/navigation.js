const IslandNavigation = (() => {
  'use strict';
  const {PI, cos, sin, hypot, atan2} = Math;
  const turn = 2 * PI;
  const harbours = new WeakMap();
  const charts = new WeakMap();
  const obstaclesByChart = new WeakMap();
  const clearance = 1.6;
  const channelSpacing = 1.5;
  const maxBow = 2.4 * channelSpacing;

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
      // Scale only the island centres. Piers, hulls and shorelines stay at model scale.
      const site = {x:x*channelSpacing, z:z*channelSpacing, theme:(sites.length - 1) % 4};
      sites.push(site);
      harbours.set(site, {sites, outer:[], band:3});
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

  // Local x, z and heading. Only the first pair is tied alongside the pier.
  // The others lie at anchor in the open water in front of it (+z).
  const moorings = [
    [-1.69,2.94,-.21], [1.82,2.98,3.28], [-.19,5.77,1.71],
    [-4.76,2.46, .03], [4.66,1.57,3.21], [ 2.73,6.32,2.03],
    [-2.98,5.24,1.12], [-5.86,5.07,.36], [ 5.06,4.07,2.99],
    [-4.66,7.86, .84], [ .28,9.03,1.54], [ 5.95,6.82,-.39],
  ];

  const berthSpacing=2.9;
  function canAnchor(sites,x,z) {
    for (const site of sites) {
      if (site.theme<0) {
        if (hypot(x/11.5,z/9.3)<1.05) return false;
        continue;
      }
      const dx=x-site.x, dz=z-site.z;
      const {outer,band}=harbours.get(site);
      // Skip harbours beyond their furthest row plus one hull clearance.
      const extent=band*berthSpacing+3;
      if (dx < -extent || dx > extent || dz < -6.5 || dz > extent) continue;
      if (dx*dx+dz*dz<6.5**2) return false;
      // Reserve even vacant close-in berths, so a new arrival never displaces a ship.
      if (moorings.some(([a,b])=>(dx-a)**2+(dz-b)**2<2.6**2)) return false;
      if (outer.some(([a,b])=>(x-a)**2+(z-b)**2<2.4**2)) return false;
    }
    return !reefsFor(sites).some(s=>hypot(x-s.x,z-s.z)<s.r+clearance);
  }

  // Fill the sides and front of the gathering. Fixed offsets keep the boats
  // scattered at different headings without reshuffling them on every poll.
  function extendHarbour(site,harbour) {
    const band=harbour.band++;
    for (let row=1;row<=band;row++) {
      for (let col=-band;col<=band;col+=row===band?1:2*band) {
        const phase=col*31.17+row*17.31;
        const x=site.x+col*berthSpacing+.47*cos(phase);
        const z=site.z+row*berthSpacing+.46*sin(phase*1.63);
        if (canAnchor(harbour.sites,x,z)) harbour.outer.push([x,z,phase%turn]);
      }
    }
  }

  function berth(site,slot) {
    if (slot < moorings.length) {
      const [x,z,angle] = moorings[slot];
      return [site.x+x, site.z+z, angle];
    }
    const harbour = harbours.get(site);
    const index = slot - moorings.length;
    while (index >= harbour.outer.length) extendHarbour(site,harbour);
    return harbour.outer[index];
  }

  function approach(site,slot,point) {
    // Leave the pier before turning. The first two berths flank its posts.
    if (slot < 2) return [site.x + (slot ? 2.2 : -2.2), site.z + 5.02];
    return [point[0],point[1]];
  }

  function envelope({r,theme}) {
    if (r) return [r+clearance,r+clearance];
    return theme < 0 ? [11.5,9.3] : [4.6,4.38];
  }

  // Unlike through traffic, moored and yielding vessels can come close to
  // their own island. Guard the narrower shoreline and the pier separately.
  function harbourObstacles(sites) {
    if (obstaclesByChart.has(sites)) return obstaclesByChart.get(sites);
    const obstacles=[];
    for (const site of [...sites,...reefsFor(sites)]) {
      const {x,z}=site;
      if (site.r || site.theme<0) obstacles.push([x,z,...envelope(site)]);
      else obstacles.push([x,z,3.18,2.93],[x,z+3.1,1.47,1.23]);
    }
    obstaclesByChart.set(sites,obstacles);
    return obstacles;
  }

  function arrival(sites,to,slot) {
    return harbourRun(sites,to,slot,false);
  }

  function departure(sites,from,slot) {
    return harbourRun(sites,from,slot,true);
  }

  function harbourRun(sites,room,slot,outbound) {
    const site = sites[room];
    if (!room || !site || !Number.isInteger(slot) || slot<0) return null;
    const end = berth(site,slot), [x,z] = end;
    const inner = slot<2;
    const [tx,tz] = approach(site,slot,end);
    const side = slot%2 ? 1 : -1;
    // Departures fan out from the two sides of the pier through the fleet.
    // Arrivals favour starting inside the overview on their approach side.
    const direction = outbound
      ? PI/2 - (inner ? side*.46 : atan2(x-site.x,12))
      : atan2(tz-site.z,tx-site.x);
    const distances = outbound ? [12,10] : [10,8.5];
    const obstacles = harbourObstacles(sites).filter(([a,b,r])=>hypot(x-a,z-b)<r+distances[0]+1);
    let limitX = 0, limitZ = 18;
    if (!outbound) for (const s of sites) {
      limitX = Math.max(limitX,Math.abs(s.x)+4.2);
      limitZ = Math.max(limitZ,Math.abs(s.z)+6);
    }
    const lanes = [], steps = inner ? 4 : 8;
    for (let j=-steps;j<=steps;j++) {
      const angle = direction+side*j*PI/8;
      for (const distance of distances) {
        const a = x+distance*cos(angle), b = z+distance*sin(angle);
        // Prefer a shorter forward run over doubling back toward the island.
        const penalty = outbound
          ? Math.max(0,z+2-b)
          : Math.max(0,Math.abs(a)-limitX)+Math.max(0,Math.abs(b)-limitZ);
        lanes.push({a,b,score:penalty+(distances[0]-distance)*.65+Math.abs(j-(outbound?0:1))*.24});
      }
    }
    candidate: for (const {a,b} of lanes.sort((p,q)=>p.score-q.score)) {
      // Quadratic Bézier. The pier approach sets the final tangent. Outer
      // berths instead have room for a slight bend on alternating sides.
      const u = inner ? tx : x+.28*(a-x)-side*.05*(b-z);
      const v = inner ? tz : z+.28*(b-z)+side*.05*(a-x);
      const path = [outbound ? [x,z,0] : [a,b,0]];
      for (let i=1;i<=16;i++) {
        const t=outbound ? 1-i/16 : i/16, s=1-t;
        const px=s*s*a+2*s*t*u+t*t*x, pz=s*s*b+2*s*t*v+t*t*z;
        const [qx,qz,d] = path.at(-1);
        if (!clearLeg(path.at(-1),[px,pz],obstacles)) continue candidate;
        path.push([px,pz,d+hypot(px-qx,pz-qz)]);
      }
      return path;
    }
    return null;
  }

  // Test the whole chord in ellipse space, including the gap between samples.
  function clearLeg([u,v],[p,q],obstacles) {
    for (const [x,z,rx,rz] of obstacles) {
      const ax=(u-x)/rx, az=(v-z)/rz, dx=(p-u)/rx, dz=(q-v)/rz;
      const k=Math.max(0,Math.min(1,-(ax*dx+az*dz)/(dx*dx+dz*dz||1)));
      if ((ax+k*dx)**2+(az+k*dz)**2<1) return false;
    }
    return true;
  }

  function roundPassage(path,obstacles) {
    const clear=(a,b)=>clearLeg(a,b,obstacles);
    const mix=(a,b,t)=>t>=1-1e-10?b:[a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t];
    const dist=(a,b)=>hypot(b[0]-a[0],b[1]-a[1]);
    const dot=(a,b,c)=>(b[0]-a[0])*(c[0]-b[0])+(b[1]-a[1])*(c[1]-b[1]);

    // Some pier approaches point back along the route. Skip redundant turns
    // where there is a direct channel, retaining the intermediate island arcs.
    const corners=[];
    for (const p of path) {
      while (corners.length>1) {
        const a=corners.at(-2), b=corners.at(-1);
        if (dot(a,b,p)>.72*dist(a,b)*dist(b,p) || !clear(a,p)) break;
        corners.pop();
      }
      corners.push(p);
    }
    // Bow open-water legs gently seaward. Try the other side or reduce the
    // offset if another harbour occupies the preferred lane.
    const controls=[corners[0]];
    for (let i=1;i<corners.length;i++) {
      const a=corners[i-1], b=corners[i], length=dist(a,b);
      if (length>6) {
        const dx=(b[0]-a[0])/length, dz=(b[1]-a[1])/length;
        const bow=(a[0]*dz-a[1]*dx>=0?1:-1)*Math.min(maxBow,length*.085);
        for (const factor of [1,-1,.5,-.5]) {
          const p=[(a[0]+b[0])/2+dz*bow*factor,(a[1]+b[1])/2-dx*bow*factor];
          if (clear(a,p)&&clear(p,b)) {controls.push(p);break;}
        }
      }
      controls.push(b);
    }
    // Ease tight turns without pulling the approach through the pier.
    for (let pass=0;pass<3;pass++) for (let i=1;i<controls.length-1;i++) {
      const a=controls[i-1], b=controls[i], c=controls[i+1];
      if (dot(a,b,c)>.6*dist(a,b)*dist(b,c)) continue;
      const middle=mix(a,c,.5);
      for (const t of [.65,.35,.14]) {
        const p=mix(b,middle,t);
        if (clear(a,p)&&clear(p,c)) {controls[i]=p;break;}
      }
    }

    // Both the guide and the ship use this single arc-length table. Subdivide
    // quadratic Béziers only where the heading or chord error warrants it.
    const result=[path[0]];
    function add(p) {
      const last=result.at(-1), length=dist(last,p);
      if (length>1e-7) result.push([p[0],p[1],last[2]+length]);
    }
    function bend(a,b,c,depth=0) {
      const u=mix(a,b,.5), v=mix(b,c,.5), mid=mix(u,v,.5);
      if (depth<10 && (dot(a,b,c)<.996*dist(a,b)*dist(b,c) || dist(mix(a,c,.5),mid)>.012)) {
        return bend(a,u,mid,depth+1) && bend(mid,v,c,depth+1);
      }
      if (!clear(a,c)) return false;
      add(c);
      return true;
    }
    for (let i=1;i<controls.length-1;i++) {
      const a=controls[i-1], b=controls[i], c=controls[i+1];
      const da=dist(a,b), dc=dist(b,c), n=result.length;
      // Adjacent bends share a tangent. If a curve clips a shore, tighten
      // this bend alone until all its chords stay in navigable water.
      for (let t=.5;t>=.001;t*=.5) {
        const p=mix(b,a,Math.min(t*(i===1?2:1),t*2*dc/da));
        const q=mix(b,c,Math.min(t*(i===controls.length-2?2:1),t*2*da/dc));
        add(p);
        if (bend(p,b,q)) break;
        result.length=n;
      }
      if (result.length===n) add(b);
    }
    add(controls.at(-1));
    return result;
  }

  function passage(sites,from,departure,to,arrival) {
    if (!from || !to || !sites[from] || !sites[to] || departure < 0 || arrival < 0) return null;
    const start = berth(sites[from],departure), end = berth(sites[to],arrival);
    const a = approach(sites[from],departure,start), b = approach(sites[to],arrival,end);
    const detours = [], obstacles = [];
    // Safety ellipses do not overlap in either layout. Intersect the sailing
    // line once per island, replacing each blocked interval by a short arc.
    for (const obstacle of [...sites,...reefsFor(sites)]) {
      const {x,z} = obstacle, [rx,rz] = envelope(obstacle);
      // The control polygon never goes farther from the original leg than
      // one main-island radius plus the bow and the dock approach.
      const margin=rx+11.5+maxBow+3;
      if (x<Math.min(a[0],b[0])-margin || x>Math.max(a[0],b[0])+margin ||
          z<Math.min(a[1],b[1])-margin || z>Math.max(a[1],b[1])+margin) continue;
      if (obstacle.r) obstacles.push([x,z,obstacle.r+1.2,obstacle.r+1.2]);
      else if (obstacle.theme<0) obstacles.push([x,z,10.8,8.7]);
      else {
        const inner=obstacle===sites[from] || obstacle===sites[to];
        obstacles.push([x,z,inner?3.18:3.74,inner?2.93:3.56],[x,z+3.1,1.47,1.19]);
      }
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
    return roundPassage(path,obstacles);
  }

  return {sitesFor, reefsFor, berth, passage, arrival, departure, harbourObstacles, clearLeg};
})();
