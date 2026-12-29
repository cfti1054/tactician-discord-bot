import assert from 'node:assert/strict';
import {test} from 'node:test';
import {reefGeometry, reefFootprints} from './harbor/reef-mesh.js';

const wreck = {x:19,z:-72,r:5.8,seed:83,wreck:true,yaw:.52};

test('reef batches are repeatable, including an empty chart', () => {
  const a = {x:-5,z:3,r:1.5,seed:2}, b = {x:17,z:-8,r:.9,seed:91};
  for (const reefs of [[],[a],[a,b],[wreck],[a,wreck,b]]) {
    const first = reefGeometry(reefs), second = reefGeometry(reefs);
    for (const key of ['position','pigment']) {
      assert.deepEqual(first.getAttribute(key).array,second.getAttribute(key).array);
    }
    assert.deepEqual(reefFootprints(reefs),reefFootprints(reefs));
    if (!reefs.length) {
      assert.equal(first.attributes.position.count,0);
      assert.deepEqual(reefFootprints(reefs),[]);
    }
  }
  assert.deepEqual(reefFootprints([a,b]),[...reefFootprints([a]),...reefFootprints([b])]);
});

test('the shipwreck crosses the water surface and fits its charted footprint', () => {
  const footprints = reefFootprints([wreck]);
  assert.ok(footprints.length > 0);
  assert.notDeepEqual(footprints,reefFootprints([{...wreck,wreck:false}]));
  for (const {x,z,r} of footprints) {
    assert.ok(r > 0 && Math.hypot(x-wreck.x,z-wreck.z)+r <= wreck.r);
  }
  const {position,pigment} = reefGeometry([wreck]).attributes;
  const rotated = reefGeometry([{...wreck,yaw:wreck.yaw+Math.PI/2}]);
  assert.ok(position.array.some((v,i)=>v!==rotated.attributes.position.array[i]));
  assert.ok(pigment.normalized && pigment.array instanceof Uint8Array);
  assert.equal(pigment.itemSize,4);
  assert.equal(pigment.count,position.count);
  let below = false, above = false;
  for (let i=0; i<position.count; i++) {
    const x = position.getX(i), y = position.getY(i), z = position.getZ(i);
    assert.ok(Math.hypot(x-wreck.x,z-wreck.z) <= wreck.r && Number.isFinite(y));
    if (y < 0) below = true;
    if (y > 0) above = true;
  }
  assert.ok(above && below);
});

test('foam follows the actual waterline and mesh stays inside the navigation envelope', () => {
  for (let seed=0;seed<40;seed++) {
    const site = {x:seed-20,z:-seed/3,r:.85+(seed%12)*.1,seed};
    const rocks = reefFootprints([site]);
    const {position, pigment} = reefGeometry([site]).attributes;
    assert.ok(rocks.length > 1 && position.count > 0);
    assert.ok(pigment.normalized && pigment.array instanceof Uint8Array);
    assert.equal(pigment.itemSize,4);
    assert.equal(pigment.count,position.count);
    const waterline = [];
    let below = false, above = false;
    for (let i=0; i<position.count; i++) {
      const x = position.getX(i), y = position.getY(i), z = position.getZ(i);
      assert.ok(Math.hypot(x-site.x,z-site.z) <= site.r && Number.isFinite(y));
      assert.equal(pigment.getW(i),0);
      if (y < 0) below = true;
      if (y > 0) above = true;
      if (y === 0) waterline.push({x,z});
    }
    assert.ok(above && below);
    for (const {x,z,r} of rocks) {
      assert.ok(r > 0 && Math.hypot(x-site.x,z-site.z)+r <= site.r);
      assert.ok(waterline.some(p=>Math.abs(Math.hypot(p.x-x,p.z-z)-r) < r*.3));
    }
    for (const p of waterline) {
      assert.ok(rocks.some(({x,z,r})=>Math.hypot(p.x-x,p.z-z) <= r*1.3));
    }
  }
});
