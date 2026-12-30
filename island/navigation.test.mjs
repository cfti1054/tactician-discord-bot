import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import {runInNewContext} from 'node:vm';

const source = readFileSync(new URL('./static/navigation.js', import.meta.url), 'utf8');
const {sitesFor, reefsFor, berth, passage, arrival, departure, clearLeg, harbourObstacles} =
  runInNewContext(source + '\nIslandNavigation');

test('channel islands sit 50% farther from the main island without scaling the docks', () => {
  for (const portrait of [false, true]) {
    const sites = sitesFor(19,portrait);
    const [x,z] = (portrait ? [7.2,16.6] : [14,8.5]).map(d=>d*1.5);
    assert.deepEqual(Array.from(sites.slice(1,5), s => [s.x,s.z]), [[-x,-z],[x,-z],[-x,z],[x,z]]);
    const radius = site => Math.hypot(site.x,site.z);
    const firstRing=portrait ? 30.5 : 29;
    for (const site of sites.slice(5,7)) assert.equal(radius(site),1.5*(portrait ? 18 : 15.5));
    for (const site of sites.slice(7,19)) assert.ok(Math.abs(radius(site)-1.5*firstRing)<1e-8);
    assert.ok(Math.abs(radius(sites[19])-1.5*(firstRing+12))<1e-8);
    for (const site of sites.slice(1)) {
      const [a,b] = berth(site,0);
      assert.ok(Math.abs(a-site.x+1.69)<1e-8 && Math.abs(b-site.z-2.94)<1e-8);
    }
  }
});

test('adding new voice channels preserves occupied island positions', () => {
  for (const portrait of [false, true]) {
    const sites = sitesFor(100,portrait);
    assert.equal(sites.length,101);
    assert.deepEqual(sitesFor(0,portrait),sites.slice(0,1));
    assert.deepEqual(sitesFor(12,portrait),sites.slice(0,13));
    for (let i = 1; i < sites.length; i++) {
      const p = sites[i];
      assert.equal(p.theme,(i-1)%4);
      for (const other of sites.slice(0,i)) {
        assert.ok(Math.hypot(p.x-other.x,p.z-other.z) > 11.99);
      }
    }
  }
});

test('a twelve-boat gathering stays in front of the pier at varied depths and angles', () => {
  for (const portrait of [false,true]) {
    const sites = sitesFor(12,portrait);
    for (const site of sites.slice(1)) {
      const group = Array.from({length:12},(_,i)=>berth(site,i));
      const depths = group.map(([,z])=>z-site.z);
      assert.ok(Math.min(...depths)>0 && Math.max(...depths)-Math.min(...depths)>5);
      assert.ok(group.some(([x])=>x-site.x < -4) && group.some(([x])=>x-site.x > 4));
      assert.ok(group.some(([,,a])=>Math.abs(Math.cos(a))<.2));
      assert.ok(group.some(([,,a])=>Math.abs(Math.sin(a))<.2));
      for (const [i,[x,z]] of group.entries()) {
        for (const [u,v] of group.slice(0,i)) assert.ok(Math.hypot(x-u,z-v)>2.4);
      }
    }
  }
});

// Reserve room for the hull, not just a ship's centre point.
const hull = 1;
test('even the nearest rocks lie far beyond the last channel island in both orientations', () => {
  for (const portrait of [false,true]) for (const count of [0,1,4,6,7,12,18,32,100]) {
    const sites = sitesFor(count,portrait);
    const edge = Math.max(...sites.map(({x,z})=>Math.hypot(x,z)));
    const reefs = reefsFor(sites);
    assert.ok(reefs.length >= 4);
    for (const {x,z,r} of reefs) {
      assert.ok(Math.hypot(x,z)-r >= Math.max(34,edge+18), 'reef too close with '+count+' channels');
    }
  }
});

test('the outer sea adds distant outcrops while keeping the nearer groups', () => {
  const distances = reefsFor(sitesFor(4,false)).map(({x,z})=>Math.hypot(x,z));
  assert.ok(distances.filter(d=>d<65).length >= 2);
  assert.ok(distances.filter(d=>d>65).length >= 5);
  assert.ok(distances.some(d=>d>90));
});

test('each chart contains exactly one oriented shipwreck as voice channels change', () => {
  for (const portrait of [false,true]) for (const count of [0,4,12,100]) {
    const wrecks = reefsFor(sitesFor(count,portrait)).filter(site=>site.wreck);
    assert.equal(wrecks.length,1);
    assert.ok(Number.isFinite(wrecks[0].yaw));
  }
});

test('offshore reefs are deterministic and leave room for islands and crowded berths', () => {
  for (const portrait of [false,true]) for (const count of [0,1,4,6,12,32,100]) {
    const sites = sitesFor(count,portrait);
    const reefs = reefsFor(sites);
    assert.deepEqual(reefs,reefsFor(sitesFor(count,portrait)));
    if (count <= 4) assert.ok(reefs.length > 0);
    for (const [i,reef] of reefs.entries()) {
      const {x,z,r,seed} = reef;
      assert.ok([x,z,r,seed].every(Number.isFinite) && r > 0);
      for (const other of reefs.slice(0,i)) {
        assert.ok(Math.hypot(x-other.x,z-other.z) > r+other.r+2*hull);
      }
      for (const site of sites) {
        const [rx,rz] = site.theme < 0 ? [10.6,8.5] : [3,2.6];
        assert.ok(Math.hypot((x-site.x)/(rx+r+hull),(z-site.z)/(rz+r+hull)) > 1);
      }
    }
    for (const site of sites.slice(1)) for (let slot=0; slot<32; slot++) {
      const [x,z] = berth(site,slot);
      for (const rock of reefs) assert.ok(Math.hypot(x-rock.x,z-rock.z) > rock.r+hull);
    }
  }
});

function checkPath(sites, from, departure, to, arrival) {
  const path = passage(sites,from,departure,to,arrival);
  assert.ok(path && path.length >= 2);
  assert.deepEqual(path[0].slice(0,2),berth(sites[from],departure).slice(0,2));
  assert.deepEqual(path.at(-1).slice(0,2),berth(sites[to],arrival).slice(0,2));
  checkLegs(sites,path);
  for (let i=2;i<path.length;i++) {
    const [x,z]=path[i-2], [a,b]=path[i-1], [u,v]=path[i];
    const turn=Math.atan2(b-z,a-x)-Math.atan2(v-b,u-a);
    assert.ok(Math.cos(turn)>Math.cos(Math.PI/30),'avoid heading jumps above six degrees');
  }
}

function checkLegs(sites,path) {
  assert.equal(path[0][2],0);
  const obstacles = [...sites,...reefsFor(sites)];
  for (let i=1; i<path.length; i++) {
    const [x,z,d] = path[i-1], [u,v,total] = path[i];
    assert.ok(d < total && Math.abs(total-d-Math.hypot(u-x,v-z)) < 1e-8);
    for (const s of obstacles) {
      // Check the closest point on the whole leg, including chords of a detour.
      const [rx,rz] = s.r ? [s.r+hull,s.r+hull] : s.theme < 0 ? [10.6,8.5] : [3,2.6];
      const ax=(x-s.x)/rx, az=(z-s.z)/rz, dx=(u-x)/rx, dz=(v-z)/rz;
      const t = Math.min(1,Math.max(0,-(ax*dx+az*dz)/(dx*dx+dz*dz)));
      assert.ok(Math.hypot(ax+t*dx,az+t*dz) >= 1);
    }
  }
}

test('new arrivals sail from open water to the assigned berth on a clear, gradual curve', () => {
  for (const portrait of [false,true]) for (const count of [1,4,6,12,100]) {
    const sites = sitesFor(count,portrait);
    for (const to of new Set([1,count])) {
      const starts = new Set();
      for (const slot of [0,1,2,3,4,5,6,7,8,12,22,39,68]) {
        const path = arrival(sites,to,slot);
        const [x,z] = berth(sites[to],slot);
        const [a,b] = path[0];
        assert.ok(Math.hypot(a-x,b-z)>=8);
        assert.deepEqual(path.at(-1).slice(0,2),berth(sites[to],slot).slice(0,2));
        checkLegs(sites,path);
        for (let i=2;i<path.length;i++) {
          const [u,v] = path[i-2], [p,q] = path[i-1], [r,s] = path[i];
          const turn = Math.atan2(q-v,p-u)-Math.atan2(s-q,r-p);
          assert.ok(Math.cos(turn)>.8, 'avoid abrupt changes in heading');
        }
        assert.ok(!starts.has(a+','+b));
        starts.add(a+','+b);
      }
    }
  }
  const sites = sitesFor(4,false);
  assert.deepEqual(arrival(sites,1,0),arrival(sites,1,0));
  assert.equal(arrival(sites,0,0),null);
  assert.equal(arrival(sites,5,0),null);
  assert.equal(arrival(sites,1,-1),null);
});

test('departures leave each berth on a clear bend toward open water', () => {
  for (const portrait of [false,true]) for (const count of [1,4,6,12,100]) {
    const sites=sitesFor(count,portrait), obstacles=harbourObstacles(sites);
    for (const from of new Set([1,count])) {
      const ends=new Set();
      for (const slot of [0,1,2,3,4,5,6,7,8,9,10,11,12,22,39,68]) {
        const path=departure(sites,from,slot);
        assert.ok(path?.length>2);
        const [x,z]=berth(sites[from],slot), [a,b]=path.at(-1);
        assert.deepEqual(path[0].slice(0,2),berth(sites[from],slot).slice(0,2));
        assert.ok(Math.hypot(a-x,b-z)>=9.99 && path.at(-1)[2]<13);
        assert.ok(b>z);
        if (count<=4 && slot<12) assert.ok(b>z+7);
        assert.ok(!ends.has(a+','+b));
        ends.add(a+','+b);
        checkLegs(sites,path);
        for (let i=1;i<path.length;i++) assert.ok(clearLeg(path[i-1],path[i],obstacles));
        for (let i=2;i<path.length;i++) {
          const [u,v]=path[i-2], [p,q]=path[i-1], [r,s]=path[i];
          assert.ok(Math.cos(Math.atan2(q-v,p-u)-Math.atan2(s-q,r-p))>.8);
        }
      }
    }
  }
  const sites=sitesFor(4,false);
  assert.equal(departure(sites,0,0),null);
  assert.equal(departure(sites,5,0),null);
  assert.equal(departure(sites,1,-1),null);
});

test('yielding ships can clear the lane without crossing a pier, island or reef', () => {
  const sites=sitesFor(4,false), obstacles=harbourObstacles(sites);
  assert.ok(!clearLeg(berth(sites[1],0),berth(sites[1],1),obstacles));
  assert.ok(clearLeg(berth(sites[1],0),berth(sites[1],6),obstacles));
  assert.ok(!clearLeg([-15,0],[15,0],obstacles));
  const {x,z}=reefsFor(sites)[0];
  assert.ok(!clearLeg([x-4,z],[x+4,z],obstacles));
});

test('the open channel between the southern islands follows a gentle bow', () => {
  for (const portrait of [false,true]) {
    const sites=sitesFor(4,portrait);
    const path=passage(sites,4,0,3,1);
    const [x,z]=path[0], [a,b]=path.at(-1);
    const span=Math.hypot(a-x,b-z);
    const offset=path.map(([u,v])=>Math.abs((u-x)*(b-z)-(v-z)*(a-x))/span);
    assert.ok(Math.max(...offset)>.035*span && Math.max(...offset)<.07*span);
    assert.ok(path.length>8);
    checkPath(sites,4,0,3,1);
    checkPath(sites,4,0,1,2);
  }
});

test('all pier-to-pier routes clear islands and offshore reefs', () => {
  for (const portrait of [false,true]) {
    const sites = sitesFor(6,portrait);
    for (let i=1; i<=6; i++) for (let j=1; j<=6; j++) {
      if (i===j) continue;
      for (let a=0; a<3; a++) for (let b=0; b<3; b++) checkPath(sites,i,a,j,b);
    }
  }
});

test('neighbouring crowds expand ahead of the piers without sharing anchorage', () => {
  for (const portrait of [false,true]) {
    const sites=sitesFor(6,portrait);
    const fleet=[];
    for (let slot=0;slot<48;slot++) for (const site of sites.slice(1)) {
      const [x,z]=berth(site,slot);
      assert.ok(z>site.z);
      for (const [u,v] of fleet) assert.ok((x-u)**2+(z-v)**2>=2.4**2);
      fleet.push([x,z]);
    }
    for (const [i,point] of fleet.entries()) {
      const site=sites[1+i%6];
      assert.deepEqual(Array.from(berth(site,Math.floor(i/6))).slice(0,2),point);
    }
  }
});

test('outer berths and inner piers have safe passages after layout changes', () => {
  for (const portrait of [false,true]) for (const count of [2,4,7,14,36,100]) {
    const sites = sitesFor(count,portrait);
    for (const slot of [0,1,4,7,12,24,39]) checkPath(sites,1,slot,count,39-slot);
  }
});

test('busy harbours have stable distinct berths and routes to distant channels', () => {
  const sites = sitesFor(100,false);
  const points = [];
  for (let i=0; i<48; i++) {
    const position = berth(sites[1],i);
    assert.ok(position.every(Number.isFinite));
    for (const [x,z] of points) assert.ok(Math.hypot(x-position[0],z-position[1]) > 1.3);
    points.push(position);
    checkPath(sites,1,i,100-i,i);
  }
  assert.equal(passage(sites,1,0,101,0),null);
});
