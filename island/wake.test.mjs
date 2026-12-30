import assert from 'node:assert/strict';
import {test} from 'node:test';
import {wakeHistory} from './harbor/wake.js';

function vessel() {
  return {
    trip:{path:[[0,0,0],[8,0,8]],duration:2},
    mesh:{position:{x:0,z:0}},wake:1,size:.79,
  };
}

test('a turn leaves the old wake on the water and it fades away after docking', () => {
  const {record,active}=wakeHistory(), ship=vessel();
  record(ship,0);
  ship.mesh.position.x=1;
  record(ship,.1);
  const old=structuredClone(active(.1));
  assert.ok(old.length>1 && old.every(p=>p.tz===0 && p.z===0));
  ship.mesh.position.z=1;
  record(ship,.2);
  assert.deepEqual(active(.2).slice(0,old.length),old);
  assert.ok(active(.2).slice(old.length).every(p=>p.x===1 && p.tx===0));
  ship.wake=0;
  ship.trip=null;
  record(ship,.3);
  const count=active(.3).length;
  assert.ok(count>old.length);
  assert.equal(active(.9).length,count);
  assert.equal(active(1).length,count-old.length);
  assert.equal(active(1.1).length,0);
});

test('wake sampling is based on distance rather than frames', () => {
  function cross(fps) {
    const {record,active}=wakeHistory(), ship=vessel();
    // Finish the crossing before the first sample expires.
    const frames=.8*fps;
    for (let i=0;i<=frames;i++) {
      ship.mesh.position.x=8*i/frames;
      record(ship,i/fps);
    }
    return active(.8);
  }
  const low=cross(15), high=cross(120);
  assert.equal(low.length,25);
  assert.equal(low.length,high.length);
  low.forEach(({x,born},i)=>{
    assert.ok(Math.abs(x-high[i].x)<1e-6);
    assert.ok(Math.abs(born-high[i].born)<1e-6);
  });
});

test('a yielding vessel disturbs the water only while sliding aside and returning', () => {
  const {record,active}=wakeHistory(), ship=vessel();
  ship.trip=null;
  ship.yielding={};
  ship.wake=.24;
  record(ship,0);
  ship.mesh.position.z=.65;
  record(ship,.2);
  assert.ok(active(.2).length>0 && active(.2).every(w=>w.tz>0));
  assert.equal(active(1.2).length,0);
  record(ship,1.4);
  ship.mesh.position.z=0;
  record(ship,1.6);
  assert.ok(active(1.6).length>0 && active(1.6).every(w=>w.tz<0));
  assert.equal(active(2.6).length,0);
});

test('new routes, stationary ships and simultaneous sailings do not create spurious wakes', () => {
  const {record,active}=wakeHistory(), a=vessel(), b=vessel();
  b.mesh.position.x=50;
  for (const ship of [a,b]) {
    record(ship,0);
    record(ship,.1);
  }
  assert.equal(active(.1).length,0);
  a.mesh.position.z=1;
  b.mesh.position.z=-1;
  record(a,.2);
  record(b,.2);
  const waves=active(.2);
  assert.ok(waves.some(w=>w.x===0 && w.tz===1));
  assert.ok(waves.some(w=>w.x===50 && w.tz===-1));
  a.trip=vessel().trip;
  a.mesh.position.x=25;
  record(a,.3);
  assert.ok(active(.3).every(w=>w.x===0 || w.x===50));
});
