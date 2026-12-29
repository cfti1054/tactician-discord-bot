import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import {runInNewContext} from 'node:vm';

const source = readFileSync(new URL('./static/navigation.js', import.meta.url), 'utf8');
const {sitesFor, berth, passage} = runInNewContext(source + '\nIslandNavigation');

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

function checkPath(sites, from, departure, to, arrival) {
  const path = passage(sites,from,departure,to,arrival);
  assert.ok(path && path.length >= 2);
  assert.deepEqual(path[0].slice(0,2),berth(sites[from],departure).slice(0,2));
  assert.deepEqual(path.at(-1).slice(0,2),berth(sites[to],arrival).slice(0,2));
  assert.equal(path[0][2],0);
  for (let i=1; i<path.length; i++) {
    const [x,z,d] = path[i-1], [u,v,total] = path[i];
    assert.ok(d < total && Math.abs(total-d-Math.hypot(u-x,v-z)) < 1e-8);
    for (const s of sites) {
      // Closest point on this leg, in the island's local coordinates.
      const [rx,rz] = s.theme < 0 ? [10.6,8.5] : [3,2.6];
      const ax=(x-s.x)/rx, az=(z-s.z)/rz, dx=(u-x)/rx, dz=(v-z)/rz;
      const t = Math.min(1,Math.max(0,-(ax*dx+az*dz)/(dx*dx+dz*dz)));
      assert.ok(Math.hypot(ax+t*dx,az+t*dz) >= 1);
    }
  }
}

test('all pier-to-pier routes clear the main island and channel islands', () => {
  for (const portrait of [false,true]) {
    const sites = sitesFor(6,portrait);
    for (let i=1; i<=6; i++) for (let j=1; j<=6; j++) {
      if (i===j) continue;
      for (let a=0; a<3; a++) for (let b=0; b<3; b++) checkPath(sites,i,a,j,b);
    }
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
