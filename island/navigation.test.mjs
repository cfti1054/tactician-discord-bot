import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import {runInNewContext} from 'node:vm';

const source = readFileSync(new URL('./static/navigation.js', import.meta.url), 'utf8');
const {sitesFor, reefsFor, berth, passage} = runInNewContext(source + '\nIslandNavigation');

test('channel layouts preserve the demo and expand without moving occupied islands', () => {
  for (const portrait of [false, true]) {
    const sites = sitesFor(100,portrait);
    assert.equal(sites.length,101);
    assert.deepEqual(sitesFor(0,portrait),sites.slice(0,1));
    assert.deepEqual(sitesFor(12,portrait),sites.slice(0,13));
    const [x,z] = portrait ? [7.2,16.6] : [14,8.5];
    assert.deepEqual(Array.from(sites.slice(1,5), s => [s.x,s.z]), [[-x,-z],[x,-z],[-x,z],[x,z]]);
    for (let i = 1; i < sites.length; i++) {
      const p = sites[i];
      assert.equal(p.theme,(i-1)%4);
      for (const other of sites.slice(0,i)) {
        assert.ok(Math.hypot(p.x-other.x,p.z-other.z) > 11.99);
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

test('all pier-to-pier routes clear islands and offshore reefs', () => {
  for (const portrait of [false,true]) {
    const sites = sitesFor(6,portrait);
    for (let i=1; i<=6; i++) for (let j=1; j<=6; j++) {
      if (i===j) continue;
      for (let a=0; a<3; a++) for (let b=0; b<3; b++) checkPath(sites,i,a,j,b);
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
