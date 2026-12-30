import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import {runInNewContext} from 'node:vm';
import {upgradeLights} from './harbor/upgrade.js';

const source = ['models','world'].map(name =>
  readFileSync(new URL('./static/'+name+'.js',import.meta.url),'utf8')).join('\n');
const {nextUpgrade,advanceUpgrade,hullHeight,islandWorld} =
  runInNewContext(source+'\n({...IslandModels,islandWorld})');
const ship = (level,room=1) => ({level,room});

test('a live voice hour threshold triggers one reveal for each ship, including the viewer', () => {
  const snapshot = (seconds,prev) => islandWorld({
    channels:[{id:'a'}], self_id:'1', seconds:2*seconds,
    members:['1','2'].map(id=>({id,seconds,channel_id:'a'}))
  },prev);
  const before = snapshot(719999);
  const after = snapshot(720000,before);
  const repeat = snapshot(720005,after);
  for (const [id,user] of after.byId) {
    const effect = nextUpgrade(before.byId.get(id),user);
    assert.equal(effect.from,9);
    assert.equal(effect.to,10);
    assert.equal(advanceUpgrade(effect,20),false);
    assert.equal(advanceUpgrade(effect,21.2),false);
    assert.ok(effect.glow>.9 && hullHeight(0,effect)>hullHeight(0,null));
    assert.equal(nextUpgrade(user,repeat.byId.get(id),effect),effect);
    assert.equal(advanceUpgrade(effect,23),true);
    assert.equal(nextUpgrade(user,repeat.byId.get(id),null),null);
  }
});

test('first sight, re-entry, departure, lower totals and reduced motion skip the reveal', () => {
  assert.equal(nextUpgrade(undefined,ship(3)),null);
  assert.equal(nextUpgrade(ship(1,-1),ship(3)),null);
  assert.equal(nextUpgrade(ship(1),ship(3,-1)),null);
  assert.equal(nextUpgrade(ship(3),ship(2)),null);
  assert.equal(nextUpgrade(ship(1),ship(2),null,true),null);
  const jump = nextUpgrade(ship(8),ship(20,2));
  assert.equal(jump.from,8);
  assert.equal(jump.to,20);
});

test('all 19 upgrades sweep upwards and settle back at the same waterline', () => {
  for (let level=1;level<20;level++) {
    const effect = nextUpgrade(ship(level),ship(level+1));
    assert.ok(effect.cut<-.33);
    assert.equal(hullHeight(0,effect),.027);
    for (let i=0;i<26;i++) {
      const {cut} = effect;
      const y = hullHeight(0,effect);
      assert.equal(advanceUpgrade(effect,i/10),false);
      assert.ok(effect.cut>=cut && Math.abs(hullHeight(0,effect)-y)<.01);
      // Even at the crest of a wave the smallest hull reaches the water.
      assert.ok(hullHeight(.036,effect)<.22*.6);
    }
    assert.equal(advanceUpgrade(effect,2.6),true);
    assert.ok(effect.cut>3.26 && effect.glow<.001);
    for (const bob of [-.036,0,.036]) {
      assert.equal(hullHeight(bob,effect),hullHeight(bob,null));
      assert.equal(hullHeight(bob,null),.027+bob);
    }
  }
});

test('simultaneous ripples and sparks share a batch that follows ships and hides when idle', () => {
  const {mesh,update} = upgradeLights();
  assert.equal(mesh.visible,false);
  const active = Array.from({length:8},(_,i)=>({
    mesh:{position:{x:i,z:2*i}}, size:.75, upgrade:{progress:i/8}
  }));
  update(active.slice(0,1));
  const perShip = mesh.geometry.instanceCount;
  assert.ok(perShip>1 && mesh.visible && !mesh.material.depthWrite);
  update(active);
  const {vessel} = mesh.geometry.attributes;
  assert.equal(vessel.meshPerAttribute,perShip);
  assert.equal(mesh.geometry.instanceCount,perShip*8);
  assert.deepEqual([...vessel.array.slice(28,32)],[7,14,.75,.875]);
  active[7].mesh.position.x=9;
  update([active[7]]);
  assert.equal(vessel.getX(0),9);
  assert.equal(mesh.geometry.instanceCount,perShip);
  update([]);
  assert.equal(mesh.visible,false);
});
