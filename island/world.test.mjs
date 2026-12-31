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
  assert.equal(empty.me.level, 14);
  assert.equal(empty.byId.size, 1);
  assert.throws(() => sync(world([], [])), /Missing viewer/);
});

test('live updates preserve channel sites, permanent IDs and occupied slots across reorders', () => {
  const first = sync(world(['a','b'], [user('1','a',1.99),user('2','a'),user('3','b')]));
  const next = sync(world(['b','a','c'], [user('2','a'),user('1','a',2),user('3','c')]), first);
  assert.equal(first.me.level, 1);
  assert.equal(next.me.level, 2);
  assert.equal(next.me.slot, first.me.slot);
  assert.equal(next.byId.get('2').slot, 1);
  assert.equal(next.indices.get('a'), 1);
  assert.equal(next.rooms[2].members.length, 0);
  assert.equal(next.rooms[3].members[0].id, '3');
  const changed = sync(world(['b','c'], [user('1','c',1000),user('3','c')]), next);
  assert.equal(changed.me.level, 20);
  assert.equal(changed.indices.has('a'), false);
  assert.equal(changed.indices.get('b'), 2);
  assert.equal(changed.byId.has('2'), false);
  assert.notEqual(changed.me.slot, changed.byId.get('3').slot);
});

test('the last two ships in a crowded room keep their original berths when other members leave', () => {
  const crew = Array.from({length:12}, (_,i) => user(String(12-i),'b'));
  const first = sync(world(['a','b'],crew));
  const next = sync(world(['b'],[user('1','b'),user('2','b')]),first);
  assert.equal(next.me.room,1);
  assert.equal(next.me.slot,11);
  assert.equal(next.byId.get('2').slot,10);
  const refill = sync(world(['b'],[user('3','b'),user('1','b'),user('2','b')]),next);
  assert.equal(refill.byId.get('3').slot,0);
  assert.equal(refill.me.slot,11);
});

test('new arrivals leave departing berths clear for one poll, including transfers between rooms', () => {
  const first = sync(world(['a','b'],[user('1','a'),user('2','a'),user('3','b')]));
  const next = sync(world(['a','b'],[user('3','a'),user('4','a'),user('1','b')]),first);
  assert.equal(next.byId.get('3').slot,2);
  assert.equal(next.byId.get('4').slot,3);
  assert.equal(next.me.slot,1);
  const refill = sync(world(['a','b'],[
    user('5','a'),user('6','b'),user('2','a'),user('1','b'),user('4','a'),user('3','a')
  ]),next);
  assert.deepEqual(Array.from(refill.rooms[1].members,m=>m.slot),[0,1,3,2]);
  assert.deepEqual(Array.from(refill.rooms[2].members,m=>m.slot),[0,1]);
});

test('a temporary island follows channel creation and deletion, even while empty', () => {
  const initial = sync(world([], [user('1',null)]));
  const created = sync(world(['temp'], [user('1',null)]), initial);
  assert.equal(created.rooms.length, 2);
  assert.equal(created.rooms[1].members.length, 0);
  const occupied = sync(world(['temp'], [user('1','temp'),user('2','temp')]), created);
  assert.equal(occupied.rooms[1].members.length, 2);
  const vacant = sync(world(['temp'], [user('1',null)]), occupied);
  assert.equal(vacant.indices.get('temp'), 1);
  assert.equal(vacant.rooms[1].members.length, 0);
  assert.equal(vacant.me.slot, -1);
  const deleted = sync(world([], [user('1',null)]), vacant);
  assert.equal(deleted.rooms.length, 1);
  assert.equal(deleted.indices.size, 0);
  assert.equal(deleted.byId.has('2'), false);
});

test('a same-name channel recreated between polls gets a fresh identity and berths', () => {
  const before = '123456789012345670', after = '123456789012345671';
  const snapshot = (id, members) => ({
    ...world([],members),
    channels:[channel('stable'), {id,name:'게임방'}],
  });
  const first = sync(snapshot(before, [user('2',before),user('1',before)]));
  assert.equal(first.me.slot, 1);
  const next = sync(snapshot(after, [user('1',after),user('2',before)]), first);
  assert.equal(next.indices.size, 2);
  assert.equal(next.indices.get('stable'), first.indices.get('stable'));
  assert.equal(next.indices.has(before), false);
  assert.equal(next.rooms[next.me.room].id, after);
  assert.equal(next.me.slot, 0);
  assert.equal(next.byId.has('2'), false);
});

test('surviving sites retain their theme when temporary channels close or change names', () => {
  const first = sync(world(['a','b','c','d'], [user('1','d')]));
  const smaller = world(['b','d'], [user('1','d')]);
  smaller.channels[1].name = '새 이름';
  const next = sync(smaller, first);
  assert.equal(next.rooms[next.me.room].name, '새 이름');
  for (const id of ['b','d']) {
    assert.equal(next.rooms[next.indices.get(id)].theme, first.rooms[first.indices.get(id)].theme);
  }
  const expanded = sync(world(['x','b','d','y'],[user('1','d')]),next);
  assert.equal(new Set(expanded.rooms.slice(1).map(room=>room.theme)).size,4);
});

test('ship levels unlock at the exact voice time thresholds up to 1,000 hours', () => {
  const {levels,ranks} = runInNewContext(source+'\nIslandModels');
  const thresholds = [0,2,5,10,20,50,70,100,150,200,270,350,420,500,550,600,700,800,900,1000];
  assert.deepEqual([...levels],thresholds);
  assert.equal(ranks.length,20);
  assert.equal(new Set(ranks).size,20);
  const update = (seconds,prev) => sync(world(['a'],[{...user('1','a'),seconds}]),prev);
  let state = update(0);
  assert.equal(state.me.level,1);
  for (const [i,hours] of thresholds.entries()) {
    if (!i) continue;
    state=update(hours*3600-1,state);
    assert.equal(state.me.level,i);
    state=update(hours*3600,state);
    assert.equal(state.me.level,i+1);
    assert.equal(state.me.slot,0);
    state=update(hours*3600+1,state);
    assert.equal(state.me.level,i+1);
  }
  assert.equal(update(9999*3600,state).me.level,20);
});

test('web build decodes all Blender islands, moving parts and twenty repaintable ships', async () => {
  const {loadModels} = await import('./static/harbor.js');
  const colours = JSON.parse(readFileSync(new URL('./harbor/ship-colors.json',import.meta.url),'utf8'));
  assert.equal(colours.length,20);
  const models = await loadModels();
  assert.equal(await loadModels(), models);
  assert.equal(Object.keys(models).filter(name=>name.startsWith('Ship')).length,20);
  for (const name of ['Port','Rotor','Falls','Cove0','Cove1','Cove2','Cove3',
    ...colours.map((_,i) => 'Ship' + (i+1))]) {
    const mesh = models[name];
    assert.ok(mesh?.isBufferGeometry, name);
    const count = mesh.getAttribute('position').count;
    assert.ok(count > 0);
    assert.equal(mesh.getAttribute('pigment').count, count);
    assert.ok(mesh.index.array instanceof (count > 65535 ? Uint32Array : Uint16Array), name);
    assert.equal(mesh.index.count % 3, 0);
    assert.ok(mesh.index.array.every(i => i < count));
    if (name.startsWith('Ship')) {
      const rgb = Buffer.from(colours[Number(name.slice(4))-1].slice(1),'hex');
      const paint = mesh.getAttribute('pigment').array;
      const mask = mesh.getAttribute('accentMask').array;
      assert.equal(mask.length,count);
      assert.ok(mask.includes(1) && mask.includes(0), name+' has an editable accent');
      assert.ok(mask.every((v,i) => Boolean(v) === rgb.every((c,j) => c === paint[i*4+j])),
        name+' repaints only its own accent');
      assert.ok(mesh.index.count/3 < 10000,name+' stays within the map triangle budget');
    }
    if (name.startsWith('Cove')) {
      const position = mesh.getAttribute('position'), paint = mesh.getAttribute('pigment');
      assert.ok(paint.array.some((v,i) => i%4===3 && v===255 && position.getZ(i>>2)>2.9),
        name + ' has a signal lantern at the pier');
    }
  }
  // Make sure indices beyond the 16-bit limit survive the trip through the web bundle.
  assert.ok(models.Port.index.array.some(i => i > 65535));
  const rgba = models.Port.getAttribute('pigment').array;
  const illumination = rgba.filter((_,i) => i % 4 === 3);
  assert.ok(illumination.includes(255), 'emitting panes');
  assert.ok(illumination.some(v => v > 0 && v < 255), 'baked light on nearby surfaces');
  assert.ok(illumination.every(v => v === 255 || v <= 224), 'separate glass and falloff ranges');
});
