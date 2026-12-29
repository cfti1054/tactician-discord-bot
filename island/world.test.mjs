import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import {runInNewContext} from 'node:vm';

const source = ['models', 'world'].map(name =>
  readFileSync(new URL('./static/' + name + '.js', import.meta.url), 'utf8')).join('\n');
const sync = runInNewContext(source + '\nislandWorld');
const channel = id => ({id, name:'room ' + id});
const user = (id, channel_id, hours=0) => ({id, name:'user ' + id, channel_id, seconds:hours*3600});
const world = (rooms, members) => ({guild:'Guild',self_id:'1',seconds:360000,channels:rooms.map(channel),members});

test('a viewer who is not in voice retains their ship level without occupying a berth', () => {
  const empty = sync(world([], [user('1', null, 500), user('2','missing')]));
  assert.equal(empty.rooms.length, 1);
  assert.equal(empty.me.slot, -1);
  assert.equal(empty.me.level, 9);
  assert.equal(empty.byId.size, 1);
  assert.throws(() => sync(world([], [])), /Missing viewer/);
});

test('live updates preserve channel sites, permanent IDs and occupied slots across reorders', () => {
  const first = sync(world(['a','b'], [user('1','a',4.99),user('2','a'),user('3','b')]));
  const next = sync(world(['b','a','c'], [user('2','a'),user('1','a',5),user('3','c')]), first);
  assert.equal(first.me.level, 1);
  assert.equal(next.me.level, 2);
  assert.equal(next.me.slot, first.me.slot);
  assert.equal(next.byId.get('2').slot, 1);
  assert.equal(next.indices.get('a'), 1);
  assert.equal(next.rooms[2].members.length, 0);
  assert.equal(next.rooms[3].members[0].id, '3');
  const changed = sync(world(['b','c'], [user('1','c',1000),user('3','c')]), next);
  assert.equal(changed.me.level, 10);
  assert.equal(changed.indices.has('a'), false);
  assert.equal(changed.indices.get('b'), 2);
  assert.equal(changed.byId.has('2'), false);
  assert.notEqual(changed.me.slot, changed.byId.get('3').slot);
});

test('web build decodes all Blender islands, moving parts and ten ship levels', async () => {
  const {loadModels} = await import('./static/harbor.js');
  const models = await loadModels();
  assert.equal(await loadModels(), models);
  for (const name of ['Port','Rotor','Falls','Cove0','Cove1','Cove2','Cove3',
    ...Array.from({length:10}, (_,i) => 'Ship' + (i+1))]) {
    const mesh = models[name];
    assert.ok(mesh?.isBufferGeometry, name);
    const count = mesh.getAttribute('position').count;
    assert.ok(count > 0);
    assert.equal(mesh.getAttribute('pigment').count, count);
    assert.equal(mesh.index.count % 3, 0);
    assert.ok(mesh.index.array.every(i => i < count));
  }
});
